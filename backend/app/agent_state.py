"""In-memory agent/extension bridge state + command queue."""
from __future__ import annotations

import secrets
import threading
from datetime import datetime, timezone
from typing import Any

_lock = threading.Lock()


STATE: dict[str, Any] = {
    "extension_connected": False,
    "last_seen": None,
    "last_page": None,
    "kill_switch": False,
    "events": [],
    "queue": [],  # pending commands
    "inflight": None,
    "history": [],  # recent acked commands
}


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def push_event(level: str, message: str, data: dict | None = None) -> None:
    with _lock:
        STATE["events"] = (
            [
                {
                    "at": utcnow(),
                    "level": level,
                    "message": message,
                    "data": data or {},
                }
            ]
            + STATE["events"]
        )[:120]


_APPLY_ACTIONS = {
    "indeed_apply_run",
    "external_apply_run",
    "easy_apply_run",
    "board_apply_run",
    "easy_apply_step",
}


def _make_cmd(action: str, payload: dict | None = None) -> dict:
    return {
        "id": secrets.randbelow(2**52),
        "action": action,
        "payload": payload or {},
        "created_at": utcnow(),
        "status": "queued",
    }


def enqueue(action: str, payload: dict | None = None) -> dict:
    cmd = _make_cmd(action, payload)
    with _lock:
        STATE["queue"].append(cmd)
    push_event("info", f"queued:{action}", {"id": cmd["id"]})
    return cmd


def enqueue_application(actions: list[tuple[str, dict]]) -> list[dict]:
    """Reserve exactly one application, with navigation and apply indivisible."""
    with _lock:
        commands = [*STATE["queue"], *([STATE["inflight"]] if STATE["inflight"] else [])]
        if STATE["kill_switch"] or any(c["action"] in _APPLY_ACTIONS or
                (c.get("payload") or {}).get("job_id") for c in commands):
            return []
        batch = [_make_cmd(action, payload) for action, payload in actions]
        STATE["queue"][0:0] = batch
    return batch


def enqueue_front(action: str, payload: dict | None = None) -> dict:
    """Queue ahead of discovery, preserving call order when used in a batch."""
    cmd = _make_cmd(action, payload)
    with _lock:
        # Append after any other front-priority cmds that are already waiting
        # and are apply-related / navigate, so navigate stays before apply.
        idx = 0
        for i, existing in enumerate(STATE["queue"]):
            act = (existing.get("action") or "").lower()
            if act in _APPLY_ACTIONS or act == "navigate":
                idx = i + 1
            else:
                break
        STATE["queue"].insert(idx, cmd)
    push_event("info", f"queued_front:{action}", {"id": cmd["id"]})
    return cmd


def _stale_inflight_seconds() -> float | None:
    inflight = STATE.get("inflight")
    if not inflight:
        return None
    started = inflight.get("started_at") or inflight.get("created_at")
    if not started:
        return None
    try:
        started_dt = datetime.fromisoformat(str(started).replace("Z", "+00:00"))
        if started_dt.tzinfo is None:
            started_dt = started_dt.replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - started_dt).total_seconds()
    except Exception:  # noqa: BLE001
        return None


def next_command() -> dict | None:
    stale_meta: dict[str, Any] | None = None
    with _lock:
        if STATE["kill_switch"]:
            return None
        # Auto-fail hung commands so a stuck Dropbox/careers tab cannot block the drain.
        age = _stale_inflight_seconds()
        if STATE["inflight"] and age is not None and age > 660:
            stuck = STATE["inflight"]
            STATE["inflight"] = None
            jid = (stuck.get("payload") or {}).get("job_id")
            STATE["queue"] = [c for c in STATE["queue"] if not jid or (c.get("payload") or {}).get("job_id") != jid]
            stale_meta = {
                "id": stuck.get("id"),
                "action": stuck.get("action"),
                "age_s": int(age),
                "payload": stuck.get("payload") or {},
            }
        elif STATE["inflight"]:
            return STATE["inflight"]
        if not STATE["queue"]:
            cmd = None
        else:
            cmd = STATE["queue"].pop(0)
            cmd["status"] = "inflight"
            cmd["started_at"] = utcnow()
            STATE["inflight"] = cmd
    if stale_meta:
        push_event(
            "warn",
            f"stale_inflight_cleared:{stale_meta.get('action')}",
            {"id": stale_meta.get("id"), "age_s": stale_meta.get("age_s")},
        )
        # Best-effort job status update (no matching inflight for ack()).
        try:
            _sync_job_from_ack(
                {
                    "id": stale_meta.get("id"),
                    "action": stale_meta.get("action"),
                    "payload": stale_meta.get("payload") or {},
                },
                error="command_timeout",
            )
        except Exception:  # noqa: BLE001
            pass
    return cmd


def ack(command_id: int, result: dict | None = None, error: str | None = None) -> dict:
    with _lock:
        inflight = STATE["inflight"]
        if not inflight or inflight.get("id") != command_id:
            # allow ack of stale ids without erroring hard
            return {"ok": False, "error": "no matching inflight command"}
        inflight["status"] = "error" if error else "done"
        inflight["finished_at"] = utcnow()
        inflight["result"] = result or {}
        inflight["error"] = error or ""
        STATE["history"] = [inflight] + STATE["history"]
        STATE["history"] = STATE["history"][:50]
        STATE["inflight"] = None
        if error and inflight["action"] == "navigate":
            jid = (inflight.get("payload") or {}).get("job_id")
            STATE["queue"] = [c for c in STATE["queue"] if not jid or (c.get("payload") or {}).get("job_id") != jid]
    push_event(
        "error" if error else "info",
        f"ack:{inflight['action']}",
        {"id": command_id, "error": error, "result": result or {}},
    )
    _sync_job_from_ack(inflight, result=result, error=error)
    return {"ok": True, "command": inflight}


def _sync_job_from_ack(
    cmd: dict, *, result: dict | None = None, error: str | None = None
) -> None:
    """Map extension apply results onto Job.status so Applied / Needs review update."""
    action = (cmd.get("action") or "").lower()
    if action not in {
        "navigate",
        "easy_apply_run",
        "indeed_apply_run",
        "board_apply_run",
        "external_apply_run",
    }:
        return
    if action == "navigate" and not error:
        return
    payload = cmd.get("payload") or {}
    job_id = payload.get("job_id")
    if not job_id:
        return
    try:
        from datetime import datetime, timezone

        from sqlmodel import Session

        from .database import engine
        from .jobs import apply_recovery
        from .models import Job, ApplicationEvent

        result = result or {}
        status_raw = str(result.get("status") or "").lower()
        page_title = str((result.get("state") or {}).get("title") or "").lower()
        if any(marker in page_title for marker in ("just a moment", "security verification", "verify you are human")):
            status_raw = "needs_review"
            result = {**result, "reason": "platform_verification_required"}
        with Session(engine) as session:
            job = session.get(Job, int(job_id))
            if not job:
                return
            if job.status == "applied":
                return
            if error:
                error = error.removeprefix("Error: ")
                error = "command_timeout" if error.startswith("command_timeout_") else error
                retryable = action == "navigate" and "navigation_timeout" in str(error)
                retryable = retryable or "content script inject failed" in str(error)
                job.status = "queued" if retryable and job.application_attempts < 3 else "needs_review"
                job.error = ("retry_wait: " if job.status == "queued" else "") + str(error)[:450]
            elif status_raw in {"applied", "submitted", "success"}:
                job.status = "applied"
                if result.get("reason") != "already_applied":
                    job.applied_at = datetime.now(timezone.utc)
                job.error = None
                try:
                    from .jobs import seen as job_seen

                    job_seen.remember_job(
                        session,
                        job,
                        status="applied",
                        reason=str(result.get("reason") or "applied"),
                    )
                except Exception:  # noqa: BLE001
                    pass
            elif status_raw in {"ready_to_submit", "dry_run", "dry_run_blocks_submit"}:
                # Form filled; waiting for live submit or dry-run stop.
                job.status = "dry_run_ready"
                job.error = status_raw
            elif status_raw in {"pending_smartapply_tab"}:
                # Background is following the SmartApply tab — keep queued.
                job.status = "needs_review"
                job.error = "smartapply_handoff_incomplete"
            elif status_raw in {"needs_review", "failed", "stopped", "error"}:
                job.status = "needs_review"
                job.error = str(result.get("reason") or status_raw)[:500]
            else:
                job.status = "needs_review"
                job.error = status_raw[:500] or "empty_application_result"
            job.last_application_at = datetime.now(timezone.utc)
            reason = job.error or str(result.get("reason") or "")
            review = job.status == "needs_review"
            guidance = apply_recovery.handoff(reason) if review else None
            if guidance:
                job.error = f"{reason}: {guidance}"
            session.add(job)
            event = ApplicationEvent(job_id=job.id, command_id=str(cmd.get("id", "")),
                action=action, status=job.status, reason=reason)
            session.add(event)
            session.flush()
            event_id = event.id
            session.commit()
        if review and event_id is not None and not guidance:
            steps = result.get("log")
            apply_recovery.advise(event_id, reason, action, min(len(steps), 20) if isinstance(steps, list) else 0)
    except Exception as exc:  # noqa: BLE001
        push_event("warn", "job_status_sync_failed", {"job_id": job_id, "error": str(exc)})


def clear_queue() -> int:
    with _lock:
        n = len(STATE["queue"])
        interrupted = [*STATE["queue"], *([STATE["inflight"]] if STATE["inflight"] else [])]
        STATE["queue"].clear()
        STATE["inflight"] = None
    for cmd in interrupted:
        _sync_job_from_ack(cmd, error="queue_stopped: verify outcome before retry")
    push_event("warn", "queue cleared", {"dropped": n})
    return n


def force_clear_inflight(*, reason: str = "forced") -> dict | None:
    """Drop a stuck inflight command so polling can continue."""
    with _lock:
        stuck = STATE.get("inflight")
        STATE["inflight"] = None
    if stuck:
        push_event(
            "warn",
            f"inflight_forced_clear:{stuck.get('action')}",
            {"id": stuck.get("id"), "reason": reason, "job_id": (stuck.get("payload") or {}).get("job_id")},
        )
    return stuck


def snapshot() -> dict[str, Any]:
    with _lock:
        return {
            "extension_connected": bool(STATE["last_seen"] and
                (datetime.now(timezone.utc) - datetime.fromisoformat(STATE["last_seen"])).total_seconds() < 30),
            "last_seen": STATE["last_seen"],
            "last_page": STATE["last_page"],
            "kill_switch": STATE["kill_switch"],
            "queue_length": len(STATE["queue"]),
            "inflight": STATE["inflight"],
            "events": STATE["events"][:25],
            "history": STATE["history"][:10],
        }
