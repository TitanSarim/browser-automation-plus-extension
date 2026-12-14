"""One-job-at-a-time preparation and application pump."""
from __future__ import annotations
import threading
from datetime import datetime, timedelta, timezone
from sqlmodel import Session, select
from ..database import engine
from ..models import Cv, Job
from ..config import JOBS_CYCLE_MINUTES, is_dry_run
from .. import agent_state as ag
from . import apply_queue, artifacts, ats, discovery, helpers, job_details, reviewer
from .service import get_config, get_profile

CYCLE = {"running": False, "message": "idle", "last_run": None, "queued": 0,
         "prepared": 0, "rejected": 0, "redispatched": 0, "skipped_discover": False}
_cycle_lock = threading.Lock()
_scheduler = None

def cycle_status():
    return {**CYCLE, "dry_run": is_dry_run(), "interval_minutes": JOBS_CYCLE_MINUTES}

def _shortlist(job, cfg):
    return (apply_queue.resolve_apply_plan(job) and
            helpers.is_relevant_title(job.title, helpers.loads(cfg.exclude_keywords_json)) and
            job.match_score >= max(30, cfg.min_match_score - 12))


def _prepare_description(session, job, cfg):
    if job.description_verified:
        return True
    CYCLE["message"] = f"reading_job_description:{job.id}"
    job.description_checked_at = datetime.now(timezone.utc)
    session.add(job)
    session.commit()
    description, error = job_details.read_description(job.url)
    session.refresh(job)
    if job.status != "new":
        return False
    if error:
        job.error = f"job_description_unavailable: {error}"
    else:
        job.description = description
        job.description_verified = True
        profile = get_profile(session)
        roles = list(session.exec(select(Cv.role)).all())
        job.match_score, job.matched_cv_role, job.match_reasons = ats.score_job(
            job, profile, roles, helpers.loads(cfg.titles_json)
        )
        job.error = None
    session.add(job)
    session.commit()
    return not error


def _run_cycle(requested_job_id=None):
    try:
        if ag.snapshot()["kill_switch"]:
            return {"ok": True, "reason": "kill_switch"}
        with Session(engine) as session:
            drain = apply_queue.requeue_queued_jobs(session, reset_agent_queue=False, limit=1)
            CYCLE["redispatched"] = drain.get("dispatched", 0)
            if drain.get("dispatched") or apply_queue.job_ids_in_agent_queue():
                CYCLE["message"] = "applying_one_job"
                return drain
            if drain.get("reason") == "daily_cap":
                CYCLE["message"] = "daily_cap"
                return drain
            cfg = get_config(session)
            if requested_job_id is not None:
                job = session.get(Job, requested_job_id)
                if not job or job.status not in {"new", "prepared"} or not _shortlist(job, cfg):
                    return {"ok": False, "error": "Job is unavailable or outside the application shortlist"}
            else:
                retry_after = datetime.now(timezone.utc) - timedelta(hours=24)
                recently_read = session.exec(select(Job.id).where(
                    Job.description_checked_at >= datetime.now(timezone.utc) - timedelta(minutes=3)
                ).limit(1)).first()
                candidates = session.exec(select(Job).where(
                    (Job.status == "prepared") |
                    ((Job.status == "new") & ((Job.description_checked_at == None) |  # noqa: E711
                     (Job.description_checked_at < retry_after) | Job.description_verified))
                ).order_by(Job.match_score.desc(), Job.created_at.desc()))
                job = next((candidate for candidate in candidates if _shortlist(candidate, cfg) and
                            (candidate.status == "prepared" or candidate.description_verified or not recently_read)), None)
            is_new = job is not None and job.status == "new"
            if is_new and not _prepare_description(session, job, cfg):
                CYCLE["message"] = f"job_description_unavailable:{job.id}"
                return {"ok": False, "job_id": job.id, "error": job.error}
            job_id = job.id if job else None
        if job_id is None:
            CYCLE["message"] = "discovery"
            return discovery.fetch_jobs()
        if is_new:
            CYCLE["message"] = f"reviewing_job:{job_id}"
            verdict = reviewer.review_job(job_id, persist=True, force=True)
            if not verdict.get("ok") or not verdict.get("approved"):
                CYCLE["rejected"] = int(bool(verdict.get("ok")))
                CYCLE["message"] = f"reviewer_stopped_job:{job_id}"
                if not verdict.get("ok"):
                    with Session(engine) as session:
                        job = session.get(Job, job_id)
                        if job and job.status == "new":
                            job.status, job.error = "needs_review", verdict.get("error") or "reviewer_failed"
                            session.commit()
                return verdict
        CYCLE["message"] = f"preparing_job:{job_id}"
        result = artifacts.ensure_job_artifacts(job_id, auto_apply=False, skip_review=is_new)
        if not result.get("ok"):
            with Session(engine) as session:
                job = session.get(Job, job_id)
                if job and job.status != "skipped":
                    job.status, job.error = "needs_review", str(result.get("error", "artifact_failed"))[:500]
                    session.add(job)
                    session.commit()
            return result
        with Session(engine) as session:
            job = session.get(Job, job_id)
            if job and job.status in {"new", "prepared"}:
                job.status, job.error = "queued", None
                session.add(job)
                session.commit()
            CYCLE["prepared"] = 1
            result = apply_queue.requeue_queued_jobs(session, reset_agent_queue=False, limit=1)
            CYCLE["queued"] = result.get("dispatched", 0)
            CYCLE["message"] = f"applying_job:{job_id}"
            return result
    except Exception as exc:
        CYCLE["message"] = f"failed: {exc}"
        ag.push_event("error", "cycle_failed", {"error": str(exc)})
        return {"ok": False, "error": str(exc)}
    finally:
        CYCLE.update(running=False, last_run=datetime.now(timezone.utc).isoformat())
        _cycle_lock.release()

def _reserve():
    if not _cycle_lock.acquire(blocking=False):
        return False
    CYCLE.update(running=True, queued=0, prepared=0, rejected=0, redispatched=0)
    return True

def run_cycle():
    if not _reserve():
        return {"ok": False, "error": "cycle already running"}
    return _run_cycle()

def start_cycle_async(job_id=None):
    if not _reserve():
        return {"ok": False, "error": "cycle already running"}
    threading.Thread(target=_run_cycle, args=(job_id,), daemon=True).start()
    return {"ok": True, "started": True}

def start_apscheduler():
    global _scheduler
    from apscheduler.schedulers.background import BackgroundScheduler
    if _scheduler:
        return _scheduler
    _scheduler = BackgroundScheduler()
    def tick():
        with Session(engine) as session:
            if not get_config(session).automation_enabled:
                return
        start_cycle_async()
    _scheduler.add_job(tick, "interval", seconds=20, id="jobs_cycle", max_instances=1)
    _scheduler.start()
    return _scheduler
