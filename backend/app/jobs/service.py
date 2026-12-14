"""Job module helpers: profile/config seed + JSON field helpers."""
from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlmodel import Session, select

from .. import config as app_config
from ..models import JobConfig, Profile
from ..schemas import JobConfigOut, JobConfigUpdate, ProfileUpdate


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _loads(raw: str | None, default: list | dict | None = None):
    if default is None:
        default = []
    if not raw:
        return default
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return default


def _dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False)


def ensure_defaults(session: Session) -> None:
    if session.get(Profile, 1) is None:
        session.add(Profile(id=1, full_name="Muhammad Sarim"))
    if session.get(JobConfig, 1) is None:
        session.add(
            JobConfig(
                id=1,
                daily_apply_cap=app_config.DAILY_APPLY_CAP,
                daily_connect_cap=app_config.DAILY_CONNECT_CAP,
                max_messages_per_recruiter=app_config.MAX_MESSAGES_PER_RECRUITER,
                min_days_between_recruiter_msgs=app_config.MIN_DAYS_BETWEEN_RECRUITER_MSGS,
            )
        )
    session.commit()


def get_profile(session: Session) -> Profile:
    ensure_defaults(session)
    return session.get(Profile, 1)


def update_profile(session: Session, payload: ProfileUpdate) -> Profile:
    profile = get_profile(session)
    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(profile, key, value)
    profile.updated_at = _utcnow()
    session.add(profile)
    session.commit()
    session.refresh(profile)
    return profile


def get_config(session: Session) -> JobConfig:
    ensure_defaults(session)
    return session.get(JobConfig, 1)


def config_to_out(cfg: JobConfig) -> JobConfigOut:
    return JobConfigOut(
        titles=_loads(cfg.titles_json, []),
        countries=_loads(cfg.countries_json, []),
        sources=_loads(cfg.sources_json, []),
        easy_apply=cfg.easy_apply,
        email_recruiters=cfg.email_recruiters,
        daily_apply_cap=cfg.daily_apply_cap,
        daily_connect_cap=cfg.daily_connect_cap,
        max_messages_per_recruiter=cfg.max_messages_per_recruiter,
        min_days_between_recruiter_msgs=cfg.min_days_between_recruiter_msgs,
        automation_enabled=cfg.automation_enabled,
        min_match_score=cfg.min_match_score,
        artifact_match_score=cfg.artifact_match_score,
        fetch_hours=cfg.fetch_hours,
        strict_match=cfg.strict_match,
        exclude_keywords=_loads(cfg.exclude_keywords_json, []),
        dry_run=app_config.is_dry_run(),
        careers_search_enabled=bool(
            getattr(cfg, "careers_search_enabled", False)
        ),
    )


def update_config(session: Session, payload: JobConfigUpdate) -> JobConfigOut:
    cfg = get_config(session)
    data = payload.model_dump(exclude_unset=True)
    if "dry_run" in data:
        app_config.set_dry_run(bool(data.pop("dry_run")))
    mapping = {
        "titles": "titles_json",
        "countries": "countries_json",
        "sources": "sources_json",
        "exclude_keywords": "exclude_keywords_json",
    }
    for key, value in data.items():
        if key in mapping:
            setattr(cfg, mapping[key], _dumps(value))
        else:
            setattr(cfg, key, value)
    cfg.updated_at = _utcnow()
    session.add(cfg)
    session.commit()
    session.refresh(cfg)
    return config_to_out(cfg)


def list_jobs(
    session: Session,
    status: str | None = None,
    source: str | None = None,
    limit: int = 500,
):
    from ..models import Job

    stmt = select(Job).order_by(Job.match_score.desc(), Job.created_at.desc()).limit(limit)
    rows = list(session.exec(stmt).all())
    if status:
        wanted_status = {s.strip().lower() for s in status.split(",") if s.strip()}
        rows = [j for j in rows if (j.status or "").lower() in wanted_status]
    if source:
        wanted = {s.strip().lower() for s in source.split(",") if s.strip()}
        rows = [j for j in rows if (j.source or "").lower() in wanted]
    return rows


def job_stats(session: Session) -> dict:
    from collections import Counter

    from ..models import Job

    rows = list(session.exec(select(Job)).all())
    by_source = Counter((j.source or "unknown").lower() for j in rows)
    by_status = Counter((j.status or "unknown").lower() for j in rows)
    return {
        "ok": True,
        "total": len(rows),
        "by_source": dict(by_source),
        "by_status": dict(by_status),
    }


def clear_jobs(session: Session, sources: list[str] | None = None) -> dict:
    """Delete open jobs only. Applied/skipped stay, and are remembered for future dedupe."""
    from ..models import Job
    from . import seen as job_seen

    # Snapshot terminal jobs first so Clear & refetch cannot resurrect them.
    remembered = job_seen.remember_terminal_jobs(session)
    session.commit()

    rows = list(session.exec(select(Job)).all())
    if sources:
        wanted = {s.lower() for s in sources}
        rows = [j for j in rows if (j.source or "").lower() in wanted]

    keep = {"applied", "skipped"}
    n = 0
    kept = 0
    for j in rows:
        if (j.status or "").lower() in keep:
            kept += 1
            continue
        session.delete(j)
        n += 1
    session.commit()
    return {
        "ok": True,
        "deleted": n,
        "kept_terminal": kept,
        "remembered": remembered,
        "sources": sources or ["all"],
    }
