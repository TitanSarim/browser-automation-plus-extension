"""Job module API: profile, targets/config, jobs list, discovery."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlmodel import Session

from .. import agent_state as ag
from ..database import get_session
from ..jobs import discovery, service
from ..schemas import JobConfigOut, JobConfigUpdate, ProfileUpdate

router = APIRouter(prefix="/api/jobs", tags=["jobs"])

BOARD_CHANNELS = {"bayt", "naukrigulf"}
PROFILE_URLS = {
    "bayt": "https://www.bayt.com/en/myworkspace-j/",
    "naukrigulf": "https://www.naukrigulf.com/mnjuser/profile",
}


@router.get("/profile")
def read_profile(session: Session = Depends(get_session)):
    return service.get_profile(session)


@router.put("/profile")
def write_profile(payload: ProfileUpdate, session: Session = Depends(get_session)):
    return service.update_profile(session, payload)


@router.get("/config", response_model=JobConfigOut)
def read_config(session: Session = Depends(get_session)):
    return service.config_to_out(service.get_config(session))


@router.put("/config", response_model=JobConfigOut)
def write_config(payload: JobConfigUpdate, session: Session = Depends(get_session)):
    return service.update_config(session, payload)


@router.get("/list")
def jobs_list(
    status: str | None = None,
    source: str | None = None,
    session: Session = Depends(get_session),
):
    return service.list_jobs(session, status=status, source=source)


@router.get("/stats")
def jobs_stats(session: Session = Depends(get_session)):
    return service.job_stats(session)


@router.post("/clear")
def clear_jobs(sources: str | None = None, session: Session = Depends(get_session)):
    """Delete jobs. Optional sources=indeed,linkedin,bayt,naukrigulf."""
    source_list = [p.strip() for p in (sources or "").split(",") if p.strip()] or None
    return service.clear_jobs(session, sources=source_list)


@router.post("/fetch")
def fetch_jobs(phases: str | None = None, force: bool = True):
    """Start discovery. phases=indeed,linkedin,li_google,li_posts,bayt,naukrigulf,careers.

    UI Discover always uses force=True so every selected source is searched
    (not a single random board with a long cooldown).
    """
    phase_list = [p.strip() for p in (phases or "").split(",") if p.strip()] or None
    return discovery.start_fetch_async(phases=phase_list, force=force)


@router.post("/ingest-cards")
def ingest_cards(body: dict):
    """Extension posts scraped Indeed/Bayt/Naukrigulf job cards here."""
    cards = body.get("cards") if isinstance(body, dict) else None
    if not isinstance(cards, list):
        return {"ok": False, "error": "cards[] required"}
    country = body.get("country") if isinstance(body, dict) else None
    return discovery.ingest_cards(cards, country=country)


@router.post("/discover-url")
def discover_url(body: dict):
    """Queue extension scrape for one search-results URL."""
    url = (body or {}).get("url") if isinstance(body, dict) else None
    board = (body or {}).get("board") if isinstance(body, dict) else None
    country = (body or {}).get("country") if isinstance(body, dict) else None
    return discovery.queue_discover_url(str(url or ""), board=board, country=country)


@router.get("/fetch/progress")
def fetch_progress():
    return discovery.progress()


@router.post("/cycle")
def start_cycle(job_id: int | None = None):
    from ..jobs import scheduler

    return scheduler.start_cycle_async(job_id)


@router.get("/cycle/status")
def cycle_status():
    from ..jobs import scheduler

    return scheduler.cycle_status()


@router.post("/drain-apply")
def drain_apply(limit: int = 40, session: Session = Depends(get_session)):
    """Re-dispatch browser apply for all status=queued jobs (no new fetch)."""
    from ..jobs import apply_queue
    from ..schemas import JobConfigUpdate

    # Keep automation on; do not start a discover cycle here.
    service.update_config(session, JobConfigUpdate(automation_enabled=True))
    return apply_queue.requeue_queued_jobs(
        session, limit=max(1, min(limit, 80)), reset_agent_queue=False
    )


@router.post("/apply-mode")
def apply_mode(body: dict, session: Session = Depends(get_session)):
    """Toggle dry-run + automation. When applying is enabled, start a full cycle now."""
    from .. import config as app_config
    from ..jobs import scheduler
    from ..schemas import JobConfigUpdate

    enabled = bool((body or {}).get("enabled"))
    if "dry_run" in (body or {}):
        app_config.set_dry_run(bool(body.get("dry_run")))

    cfg = service.update_config(session, JobConfigUpdate(automation_enabled=enabled))
    started = False
    error = None
    if enabled:
        res = scheduler.start_cycle_async()
        started = bool(res.get("started") or res.get("ok"))
        error = res.get("error")
    return {
        "ok": True,
        "enabled": enabled,
        "automation_enabled": cfg.automation_enabled,
        "dry_run": app_config.is_dry_run(),
        "cycle_started": started,
        "error": error,
        "allow_submit": (not app_config.is_dry_run()),
    }


@router.post("/profile-review/queue")
def queue_profile_review(board: str):
    """Open Bayt/Naukrigulf profile page and run DOM profile review."""
    board = (board or "").strip().lower()
    url = PROFILE_URLS.get(board)
    if not url:
        return {"ok": False, "error": "board must be bayt or naukrigulf"}
    cmds = [
        ag.enqueue("navigate", {"url": url}),
        ag.enqueue("profile_review", {"board": board}),
    ]
    return {"ok": True, "board": board, "url": url, "commands": cmds}


@router.post("/{job_id}/review")
def review_job(job_id: int):
    """Reviewer agent: check profile/experience fit before CV prep."""
    from ..jobs import reviewer

    return reviewer.review_job(job_id, persist=True, force=True)


def _job_pdf_response(path_str: str | None, kind: str) -> FileResponse:
    if not path_str:
        raise HTTPException(404, f"{kind} not prepared")
    path = Path(path_str)
    if not path.exists() or not path.is_file():
        raise HTTPException(404, f"{kind} file missing")
    return FileResponse(
        path,
        media_type="application/pdf",
        filename=path.name,
        content_disposition_type="inline",
        headers={
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/{job_id}/cv")
def job_cv(job_id: int, session: Session = Depends(get_session)):
    """Open tailored CV PDF for a prepared job."""
    from ..models import Job

    job = session.get(Job, job_id)
    if not job:
        raise HTTPException(404, "job not found")
    return _job_pdf_response(job.tailored_pdf_path, "CV")


@router.get("/{job_id}/cover")
def job_cover(job_id: int, session: Session = Depends(get_session)):
    """Open cover-letter PDF for a prepared job."""
    from ..models import Job

    job = session.get(Job, job_id)
    if not job:
        raise HTTPException(404, "job not found")
    return _job_pdf_response(job.cover_letter_pdf_path, "cover letter")


@router.get("/{job_id}/cover-text")
def job_cover_text(job_id: int, session: Session = Depends(get_session)):
    """Return prepared cover-letter plaintext for SmartApply 'Enter text' fields."""
    from ..models import Job

    job = session.get(Job, job_id)
    if not job:
        raise HTTPException(404, "job not found")
    text = (job.cover_letter_text or "").strip()
    return {
        "ok": bool(text),
        "job_id": job_id,
        "company": job.company or "",
        "title": job.title or "",
        "text": text,
    }


@router.post("/{job_id}/artifacts")
def prepare_artifacts(job_id: int, force: bool = False):
    from ..jobs import artifacts

    return artifacts.ensure_job_artifacts(job_id, force=force, auto_apply=not force)


@router.post("/{job_id}/queue-apply")
def queue_apply(job_id: int, session: Session = Depends(get_session)):
    """Review → prepare artifacts (if score high enough) → queue browser apply."""
    from datetime import datetime, timezone

    from ..jobs import apply_queue, artifacts, cv_templates, reviewer
    from ..models import Job, Profile

    job = session.get(Job, job_id)
    if not job:
        return {"ok": False, "error": "job not found"}

    if job.status in {"applied", "applying", "queued"}:
        return {"ok": True, "job_id": job_id, "status": job.status, "commands": []}
    verdict = reviewer.review_job(job_id, persist=True, force=True)
    session.refresh(job)
    if not verdict.get("approved"):
        return {
            "ok": False,
            "error": f"Reviewer rejected: {verdict.get('reason')}",
            "review": verdict,
            "job_id": job_id,
            "status": job.status,
        }

    art = None
    cfg = service.get_config(session)
    profile = session.get(Profile, 1)
    template = cv_templates.job_cv_template(profile.cv_template if profile else None, job.country, job.location)
    if (job.match_score >= (cfg.artifact_match_score or 65) or not job.tailored_pdf_path
            or template == cv_templates.GULF_TEMPLATE):
        art = artifacts.ensure_job_artifacts(job_id, skip_review=True, auto_apply=False)
        session.refresh(job)
        if art and not art.get("ok"):
            return {
                "ok": False,
                "error": art.get("error") or "prepare failed",
                "review": verdict,
                "artifacts": art,
                "job_id": job_id,
            }

    cmds = []
    if not apply_queue.resolve_apply_plan(job):
        return {"ok": False, "error": "no apply URL / channel for job", "job_id": job_id}

    job.status = "queued"
    job.last_application_at = datetime.now(timezone.utc)
    session.add(job)
    session.commit()
    return {
        "ok": True,
        "commands": cmds,
        "job_id": job_id,
        "url": job.external_apply_url or job.url,
        "artifacts": art,
        "match_score": job.match_score,
        "plan": apply_queue.resolve_apply_plan(job),
    }


@router.post("/{job_id}/mark-applied")
def mark_applied(job_id: int, session: Session = Depends(get_session)):
    """Record an application the user already completed."""
    from datetime import datetime, timezone

    from sqlalchemy import update
    from ..models import ApplicationEvent, Job

    now = datetime.now(timezone.utc)
    changed = session.execute(
        update(Job)
        .where(Job.id == job_id, Job.status.not_in(("applied", "queued", "applying")))
        .values(status="applied", applied_at=now, last_application_at=now, error=None)
        .returning(Job.id)
    ).scalar_one_or_none()
    if changed is not None:
        session.add(ApplicationEvent(job_id=job_id, command_id="", action="manual_mark_applied",
                                     status="applied", reason="User marked the job as applied."))
        job = session.get(Job, job_id)
        if job is not None:
            from ..jobs import seen as job_seen

            job_seen.remember_job(session, job, status="applied", reason="manual_mark_applied")
        session.commit()
    else:
        job = session.get(Job, job_id)
        if job is None:
            return {"ok": False, "error": "Job not found."}
        if job.status != "applied":
            return {"ok": False, "error": "This job is queued or being handled by the agent."}
    return {"ok": True, "status": "applied"}


@router.post("/{job_id}/discard")
def discard_job(job_id: int, session: Session = Depends(get_session)):
    """Manually discard an unrelated job (status=skipped)."""
    from datetime import datetime, timezone

    from sqlalchemy import update
    from ..models import ApplicationEvent, Job

    job = session.get(Job, job_id)
    if job is None:
        return {"ok": False, "error": "Job not found."}
    if job.status in {"applied", "queued", "applying"}:
        return {"ok": False, "error": "Cannot discard a job that is applied or in progress."}

    session.execute(
        update(Job)
        .where(Job.id == job_id)
        .values(
            status="skipped",
            error="discarded by user",
            last_application_at=datetime.now(timezone.utc),
        )
    )
    session.add(
        ApplicationEvent(
            job_id=job_id,
            command_id="",
            action="manual_discard",
            status="skipped",
            reason="User discarded this job as unrelated.",
        )
    )
    job = session.get(Job, job_id)
    if job is not None:
        from ..jobs import seen as job_seen

        job.status = "skipped"
        job.error = "discarded by user"
        job_seen.remember_job(
            session, job, status="skipped", reason="discarded by user"
        )
    session.commit()
    return {"ok": True, "status": "skipped"}


@router.get("/{job_id}/application-events")
def application_events(job_id: int, session: Session = Depends(get_session)):
    from ..models import ApplicationEvent
    from sqlmodel import select
    return session.exec(select(ApplicationEvent).where(ApplicationEvent.job_id == job_id)
        .order_by(ApplicationEvent.created_at.desc()).limit(50)).all()
