"""Durable applied/discarded job memory that survives Clear & refetch."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlmodel import Session, select

from ..models import Job, JobSeen
from . import helpers


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def remember_job(
    session: Session,
    job: Job | None = None,
    *,
    status: str,
    reason: str = "",
    card: dict[str, Any] | None = None,
) -> JobSeen | None:
    """Upsert a seen record from a Job row or a raw discovery card."""
    if job is None and not card:
        return None
    title = (job.title if job else card.get("title")) or ""
    company = (job.company if job else card.get("company")) or ""
    url = (job.url if job else card.get("url")) or ""
    source = ((job.source if job else card.get("source")) or "").lower()
    source_job_id = (job.source_job_id if job else card.get("job_id")) or ""
    if not source_job_id:
        source_job_id = helpers.linkedin_job_id_from_url(url)
    norm = (job.normalized_url if job else "") or helpers.normalize_job_url(url)
    fp = (job.fingerprint if job else "") or helpers.job_fingerprint(title, company, "")
    tc = helpers.title_company_key(title, company)

    row = None
    if source_job_id:
        row = session.exec(
            select(JobSeen).where(
                JobSeen.source == source,
                JobSeen.source_job_id == str(source_job_id),
            )
        ).first()
    if row is None and norm:
        row = session.exec(select(JobSeen).where(JobSeen.normalized_url == norm)).first()
    if row is None and fp:
        row = session.exec(select(JobSeen).where(JobSeen.fingerprint == fp)).first()
    if row is None and tc and tc != "|":
        row = session.exec(select(JobSeen).where(JobSeen.title_company_key == tc)).first()

    if row is None:
        row = JobSeen()
    row.source = source
    row.source_job_id = str(source_job_id or "")
    row.url = url
    row.normalized_url = norm
    row.fingerprint = fp
    row.title_company_key = tc
    row.title = title[:200]
    row.company = company[:160]
    # Never downgrade applied → skipped.
    if row.status == "applied" and status in {"skipped", "discarded"}:
        pass
    else:
        row.status = status
    if reason:
        row.reason = reason[:400]
    row.updated_at = _utcnow()
    session.add(row)
    return row


def remember_terminal_jobs(session: Session) -> int:
    """Snapshot current applied/skipped jobs into durable memory."""
    n = 0
    rows = session.exec(
        select(Job).where(Job.status.in_(("applied", "skipped", "failed")))
    ).all()
    for job in rows:
        status = "applied" if job.status == "applied" else "skipped"
        remember_job(session, job, status=status, reason=job.error or job.status)
        n += 1
    return n


def load_seen_sets(session: Session) -> dict[str, set[str]]:
    rows = list(session.exec(select(JobSeen)).all())
    return {
        "urls": {r.url for r in rows if r.url},
        "norms": {r.normalized_url for r in rows if r.normalized_url},
        "fps": {r.fingerprint for r in rows if r.fingerprint},
        "tc": {r.title_company_key for r in rows if r.title_company_key and r.title_company_key != "|"},
        "source_ids": {
            f"{(r.source or '').lower()}::{r.source_job_id}"
            for r in rows
            if r.source_job_id
        },
    }


def is_seen_card(card: dict[str, Any], seen: dict[str, set[str]]) -> bool:
    url = card.get("url") or ""
    title = card.get("title") or ""
    company = card.get("company") or ""
    source = (card.get("source") or "").lower()
    job_id = str(card.get("job_id") or helpers.linkedin_job_id_from_url(url) or "")
    norm = helpers.normalize_job_url(url)
    fp = helpers.job_fingerprint(title, company, "")
    tc = helpers.title_company_key(title, company)
    if url and url in seen["urls"]:
        return True
    if norm and norm in seen["norms"]:
        return True
    if fp and fp in seen["fps"]:
        return True
    if tc and tc != "|" and tc in seen["tc"]:
        return True
    if job_id and f"{source}::{job_id}" in seen["source_ids"]:
        return True
    # Cross-source LinkedIn id match (linkedin / li_google).
    if job_id and (
        f"linkedin::{job_id}" in seen["source_ids"]
        or f"li_google::{job_id}" in seen["source_ids"]
    ):
        return True
    return False
