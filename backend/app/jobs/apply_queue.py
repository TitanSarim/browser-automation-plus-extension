"""Shared helpers to enqueue browser apply actions for a prepared job."""
from __future__ import annotations

from typing import Any
import threading

_dispatch_lock = threading.Lock()

from sqlmodel import Session, select

from .. import agent_state as ag
from ..models import Job

BOARD_URLS = {
    "bayt": "https://www.bayt.com/en/myworkspace-j/",
    "naukrigulf": "https://www.naukrigulf.com/mnjuser/profile",
}

_DISCOVERY_ACTIONS = {
    "board_discover",
    "li_posts_discover",
    "li_jobs_discover",
    "google_serp_discover",
}


def _looks_like_fake_indeed_url(url: str) -> bool:
    """Reject placeholder / smoke-test Indeed links that will never open a real job."""
    u = (url or "").lower()
    if "abcdef" in u:
        return True
    # Sequential hex placeholders like f1e2d3c4b5a67890
    import re

    m = re.search(r"[?&]jk=([0-9a-f]{16})", u)
    if not m:
        return False
    jk = m.group(1)
    if jk in {"890abcdef0123456", "f1e2d3c4b5a67890", "0123456789abcdef"}:
        return True
    # Strictly ascending nibble pairs are almost never real Indeed keys.
    pairs = [jk[i : i + 2] for i in range(0, 16, 2)]
    if pairs == sorted(pairs) and len(set(pairs)) == 8:
        return True
    return False


def resolve_apply_plan(job: Job) -> dict[str, Any] | None:
    """Decide how to apply a job from source/channel/url."""
    channel = (job.apply_channel or "").lower()
    source = (job.source or "").lower()
    url = (job.external_apply_url or job.url or "").strip()
    if (not url.startswith(("https://", "http://")) or source == "li_posts"
            or channel in {"linkedin_post", "email", "recruiter_email", "email_recruiter"}
            or "linkedin.com/posts/" in (job.url or "").lower()
            or "linkedin.com/feed/update/" in (job.url or "").lower()):
        return None
    if _looks_like_fake_indeed_url(url):
        return None

    board = source if source in BOARD_URLS else (channel if channel in BOARD_URLS else None)
    if board:
        return {"kind": "board", "board": board, "url": url}

    host = url.lower()
    if "linkedin.com/jobs" in host or channel in ("linkedin_easy", "linkedin"):
        return {"kind": "linkedin_easy", "url": url}
    if "indeed.com" in host or channel == "indeed" or source == "indeed":
        return {"kind": "indeed", "url": url}
    if channel == "external_careers" or source == "careers" or not job.has_easy_apply:
        return {"kind": "external", "url": url}
    if job.has_easy_apply:
        return {"kind": "linkedin_easy", "url": url}
    return {"kind": "external", "url": url}


def enqueue_apply(
    job: Job,
    *,
    reviewed_boards: set[str] | None = None,
    max_steps: int = 12,
) -> list[dict]:
    """Enqueue navigate + apply commands. Returns command dicts."""
    plan = resolve_apply_plan(job)
    if not plan:
        return []
    kind = plan["kind"]
    url = plan["url"]
    if job.status == "applied":
        return []
    actions = {"board": "board_apply_run", "linkedin_easy": "easy_apply_run",
               "indeed": "indeed_apply_run",
               "external": "external_apply_run"}
    payload = {"max_steps": max_steps, "job_id": job.id, "url": url}
    if kind == "board":
        payload["board"] = plan["board"]
    return ag.enqueue_application([
        ("navigate", {"url": url, "job_id": job.id}),
        (actions[kind], payload),
    ])


def clear_discovery_commands() -> int:
    """Drop pending discovery scrapes (and their preceding navigates) so apply is not starved."""
    dropped = 0
    with ag._lock:  # noqa: SLF001 — intentional drain of in-memory queue
        q = ag.STATE["queue"]
        kept: list[dict] = []
        i = 0
        while i < len(q):
            cmd = q[i]
            act = (cmd.get("action") or "").lower()
            nxt = q[i + 1] if i + 1 < len(q) else None
            nxt_act = ((nxt or {}).get("action") or "").lower()
            if act in _DISCOVERY_ACTIONS:
                dropped += 1
                i += 1
                continue
            if act == "navigate" and nxt_act in _DISCOVERY_ACTIONS:
                dropped += 2
                i += 2
                continue
            kept.append(cmd)
            i += 1
        ag.STATE["queue"] = kept
    if dropped:
        ag.push_event("warn", "discovery_commands_cleared", {"dropped": dropped})
    return dropped


def job_ids_in_agent_queue() -> set[int]:
    """Job ids that already have apply commands pending or inflight."""
    ids: set[int] = set()
    with ag._lock:  # noqa: SLF001
        cmds = list(ag.STATE["queue"])
        if ag.STATE["inflight"]:
            cmds = [ag.STATE["inflight"], *cmds]
    for cmd in cmds:
        act = (cmd.get("action") or "").lower()
        if act not in ag._APPLY_ACTIONS and act != "navigate":  # noqa: SLF001
            continue
        jid = (cmd.get("payload") or {}).get("job_id")
        if jid is None:
            continue
        try:
            ids.add(int(jid))
        except (TypeError, ValueError):
            continue
    return ids


def _requeue_queued_jobs(
    session: Session,
    *,
    limit: int = 40,
    max_steps: int = 12,
    reset_agent_queue: bool = True,
) -> dict[str, Any]:
    """
    Re-dispatch browser apply for jobs stuck in status=queued with no agent commands.
    Backend restarts wipe the in-memory command queue — this restores it.
    """
    # A cycle must never erase work owned by the extension.
    from pathlib import Path
    from datetime import datetime, timezone
    from . import cv_templates
    from .service import get_config
    if ag.snapshot()["kill_switch"] or job_ids_in_agent_queue():
        return {"ok": True, "dispatched": 0, "reason": "agent_busy"}
    cfg = get_config(session)
    today = datetime.now(timezone.utc).date()
    applied = session.exec(select(Job).where(Job.status == "applied")).all()
    if sum(bool(j.applied_at and j.applied_at.date() == today) for j in applied) >= cfg.daily_apply_cap:
        return {"ok": True, "dispatched": 0, "reason": "daily_cap"}
    jobs = session.exec(select(Job).where(Job.status == "queued").order_by(Job.created_at)).all()
    for job in jobs:
        if not resolve_apply_plan(job):
            job.status, job.error = "skipped", "no_direct_application_form"
            session.commit()
            continue
        if (job.error or "").startswith("retry_wait:") and job.last_application_at:
            stamp = job.last_application_at.replace(tzinfo=timezone.utc) if job.last_application_at.tzinfo is None else job.last_application_at
            if (datetime.now(timezone.utc) - stamp).total_seconds() < 60 * max(1, job.application_attempts):
                continue
        if not job.tailored_pdf_path or not Path(job.tailored_pdf_path).is_file():
            job.status, job.error = "needs_review", "prepared_cv_missing"
            session.add(job)
            session.commit()
            continue
        if (cv_templates.job_cv_template(None, job.country, job.location) == cv_templates.GULF_TEMPLATE
                and not cv_templates.is_gulf_pdf(Path(job.tailored_pdf_path))):
            job.status, job.error = "prepared", "gulf_cv_needs_preparation"
            session.add(job)
            session.commit()
            continue
        # Persist ownership before browser dispatch. A crash becomes a visible
        # uncertain outcome instead of a blind duplicate application.
        job.status = "applying"
        job.application_attempts += 1
        job.last_application_at = datetime.now(timezone.utc)
        job.error = None
        session.add(job)
        session.commit()
        cmds = enqueue_apply(job, max_steps=max_steps)
        if not cmds:
            job.status, job.error = "queued", "waiting_for_agent"
            session.add(job)
            session.commit()
            return {"ok": True, "dispatched": 0}
        return {"ok": True, "dispatched": 1, "job_id": job.id, "queued_jobs": len(jobs)}
    return {"ok": True, "dispatched": 0, "queued_jobs": len(jobs)}


def recover_interrupted_jobs(session: Session) -> int:
    jobs = session.exec(select(Job).where(Job.status == "applying")).all()
    for job in jobs:
        job.status = "needs_review"
        job.error = "backend_restarted: verify application outcome before retry"
        session.add(job)
    session.commit()
    return len(jobs)


def requeue_queued_jobs(session: Session, **kwargs) -> dict[str, Any]:
    if not _dispatch_lock.acquire(blocking=False):
        return {"ok": True, "dispatched": 0, "reason": "dispatch_busy"}
    try:
        return _requeue_queued_jobs(session, **kwargs)
    finally:
        _dispatch_lock.release()
