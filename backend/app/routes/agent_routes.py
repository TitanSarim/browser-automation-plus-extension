"""Agent bridge for the Chrome extension: heartbeat, page state, command queue."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from .. import agent_state as ag
from ..config import (
    DAILY_APPLY_CAP,
    DAILY_CONNECT_CAP,
    MAX_MESSAGES_PER_RECRUITER,
    is_dry_run,
)

router = APIRouter(prefix="/api/agent", tags=["agent"])


class HeartbeatIn(BaseModel):
    tab_url: str = ""
    host: str = ""
    title: str = ""


class PageStateIn(BaseModel):
    url: str = ""
    host: str = ""
    title: str = ""
    forms: list[dict[str, Any]] = Field(default_factory=list)
    buttons: list[str] = Field(default_factory=list)
    modal: str | None = None


class EventIn(BaseModel):
    level: str = "info"
    message: str
    data: dict[str, Any] = Field(default_factory=dict)


class EnqueueIn(BaseModel):
    action: str
    payload: dict[str, Any] = Field(default_factory=dict)


class AckIn(BaseModel):
    id: int
    result: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None


def _gates() -> dict[str, Any]:
    snap = ag.snapshot()
    dry = is_dry_run()
    return {
        "active_command_id": (snap.get("inflight") or {}).get("id"),
        "dry_run": dry,
        "kill_switch": snap["kill_switch"],
        "allow_submit": (not dry) and (not snap["kill_switch"]),
    }


@router.get("/status")
def agent_status():
    snap = ag.snapshot()
    return {
        "ok": True,
        **_gates(),
        **snap,
        "caps": {
            "daily_apply_cap": DAILY_APPLY_CAP,
            "daily_connect_cap": DAILY_CONNECT_CAP,
            "max_messages_per_recruiter": MAX_MESSAGES_PER_RECRUITER,
        },
        "control": "chrome_extension_dom",
    }


@router.post("/heartbeat")
def heartbeat(body: HeartbeatIn):
    ag.STATE["extension_connected"] = True
    ag.STATE["last_seen"] = ag.utcnow()
    ag.STATE["last_page"] = {"url": body.tab_url, "host": body.host, "title": body.title}
    # Do not claim commands here — only GET /commands/next may set inflight.
    return {"ok": True, **_gates()}


@router.post("/page-state")
def page_state(body: PageStateIn):
    ag.STATE["last_page"] = body.model_dump()
    ag.STATE["last_seen"] = ag.utcnow()
    ag.STATE["extension_connected"] = True
    return {"ok": True, **_gates()}


@router.post("/event")
def event(body: EventIn):
    ag.push_event(body.level, body.message, body.data)
    return {"ok": True}


@router.post("/kill")
def kill(enable: bool = True):
    ag.STATE["kill_switch"] = enable
    if enable:
        ag.clear_queue()
    ag.push_event("warn", f"kill_switch={'on' if enable else 'off'}")
    return {"ok": True, "kill_switch": enable}


@router.post("/commands")
def enqueue(body: EnqueueIn):
    allowed = {
        "observe",
        "navigate",
        "click",
        "fill",
        "easy_apply_step",
        "easy_apply_run",
        "indeed_apply_run",
        "external_apply_run",
        "board_apply_run",
        "board_discover",
        "li_posts_discover",
        "li_jobs_discover",
        "google_serp_discover",
        "profile_review",
        "stop",
    }
    if body.action not in allowed:
        return {"ok": False, "error": f"unknown action: {body.action}"}
    if body.action == "stop":
        n = ag.clear_queue()
        return {"ok": True, "dropped": n}
    cmd = ag.enqueue(body.action, body.payload)
    return {"ok": True, "command": cmd}


def _extension_version_ok(version: str) -> bool:
    """Accept 0.6.0 and any newer 0.6.x / 0.7+ poller (exact match previously stalled 0.6.1)."""
    try:
        parts = [int(p) for p in str(version or "").strip().split(".") if p != ""]
    except ValueError:
        return False
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:3]) >= (0, 6, 0)


@router.get("/commands/next")
def commands_next(version: str = ""):
    """Extension polls this (or receives command via heartbeat)."""
    if not _extension_version_ok(version):
        return {
            "ok": False,
            "command": None,
            "error": "Reload Apply Control Agent 0.6.0+",
            **_gates(),
        }
    if ag.snapshot()["kill_switch"]:
        return {"ok": True, **_gates(), "command": None}
    from sqlmodel import Session
    from ..database import engine
    from ..jobs.apply_queue import requeue_queued_jobs
    with Session(engine) as session:
        requeue_queued_jobs(session, limit=1, reset_agent_queue=False)
    cmd = ag.next_command()
    return {"ok": True, **_gates(), "command": cmd}


@router.post("/commands/ack")
def commands_ack(body: AckIn):
    return ag.ack(body.id, result=body.result, error=body.error)


@router.post("/commands/clear-inflight")
def clear_inflight():
    """Unstick a hung apply command (e.g. Dropbox careers tab never responding)."""
    stuck = ag.force_clear_inflight(reason="api_clear")
    if stuck:
        ag._sync_job_from_ack(  # noqa: SLF001
            stuck,
            result={"status": "needs_review", "reason": "inflight_cleared"},
            error="inflight_cleared",
        )
    return {"ok": True, "cleared": stuck}


@router.post("/easy-apply")
def queue_easy_apply(url: str | None = None, max_steps: int = 8):
    """Dashboard helper: optionally navigate, then run Easy Apply dry-run."""
    cmds = []
    if url:
        cmds.append(ag.enqueue("navigate", {"url": url}))
    cmds.append(ag.enqueue("easy_apply_run", {"max_steps": max_steps}))
    return {"ok": True, "commands": cmds, **_gates()}


class ProfileReviewIn(BaseModel):
    board: str = ""
    page_text: str = ""
    fields: dict[str, Any] = Field(default_factory=dict)
    url: str = ""


@router.post("/profile-review")
def profile_review(body: ProfileReviewIn):
    """Compare scraped Bayt/Naukrigulf profile text against jam_profile."""
    from sqlmodel import Session

    from ..database import engine
    from ..jobs import service

    with Session(engine) as session:
        profile = service.get_profile(session)
    expected = {
        "full_name": profile.full_name,
        "email": profile.email,
        "phone": profile.phone,
        "location": profile.location,
        "current_title": profile.current_title,
        "skills": profile.skills,
        "summary": (profile.summary or "")[:240],
        "experience_years": profile.experience_years,
        "notice_period": profile.notice_period,
        "expected_salary": profile.expected_salary,
    }
    blob = (body.page_text or "").lower()
    missing = []
    present = []
    for key, value in expected.items():
        v = (value or "").strip()
        if not v:
            continue
        # Check first token / email / phone fragment
        token = v.split(",")[0].strip()[:32]
        if token and token.lower() in blob:
            present.append(key)
        else:
            missing.append({"field": key, "expected": v})
    status = "ok" if not missing else "needs_update"
    ag.push_event(
        "info",
        f"profile_review {body.board or 'board'}: {status}",
        {"missing": missing, "present": present, "url": body.url},
    )
    return {
        "ok": True,
        "board": body.board,
        "status": status,
        "missing": missing,
        "present": present,
        "suggested_fills": {m["field"]: m["expected"] for m in missing},
        **_gates(),
    }
