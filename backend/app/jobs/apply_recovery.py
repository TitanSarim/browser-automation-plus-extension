"""Classify stalled applications without giving the model browser control."""
from __future__ import annotations

import json
import threading

from sqlmodel import Session, select

from .. import ollama_client
from ..database import engine
from ..models import ApplicationEvent, Job


_slot = threading.BoundedSemaphore(1)

_HANDOFFS = {
    "platform_verification_required": "Complete the site's verification in Chrome, then retry this job.",
    "apply_may_submit_without_review": "The Apply button may submit immediately. Use a posting with a separate review step for dry-run testing.",
    "login_required": "Sign in to the job board in Chrome, then retry this job.",
    "submission_unconfirmed": "Check the board's application history before retrying this job.",
}

_NEXT_STEPS = {
    "inspect_form": "Inspect the current application form and resolve any required unanswered fields before retrying.",
    "inspect_resume": "Check whether the application form accepts the assigned CV before retrying.",
    "inspect_page": "Check that the assigned job tab is still open and shows the application before retrying.",
    "check_history": "Check the board's application history before retrying this job.",
}

_STALLS = {
    "apply_button_not_found": ("inspect_page",),
    "board_application_form_not_opened": ("inspect_page",),
    "easy_apply_modal_not_found": ("inspect_page",),
    "application_step_not_loaded": ("inspect_page", "inspect_form"),
    "smartapply_blank_or_loading": ("inspect_page",),
    "smartapply_handoff_incomplete": ("inspect_page",),
    "resume_selection_failed": ("inspect_resume", "inspect_form"),
    "assigned_cv_upload_failed": ("inspect_resume",),
    "assigned_cv_upload_not_confirmed": ("inspect_resume",),
    "assigned_cv_not_verified": ("inspect_resume",),
    "required_fields_unanswered": ("inspect_form", "inspect_resume"),
    "missing_answers": ("inspect_form",),
    "continue_disabled": ("inspect_form", "inspect_resume"),
    "next_disabled": ("inspect_form", "inspect_resume"),
    "submit_disabled": ("inspect_form", "inspect_resume"),
    "form_not_advancing": ("inspect_form", "inspect_page"),
    "no_next_or_submit": ("inspect_form", "inspect_page"),
    "max_steps": ("inspect_form", "inspect_page", "check_history"),
    "command_timeout": ("check_history",),
}


def handoff(reason: str) -> str | None:
    return _HANDOFFS.get(reason)


def advise(event_id: int, reason: str, action: str, step_count: int) -> None:
    """Queue at most one local diagnosis. A busy model never delays the application queue."""
    reason = reason.partition(":")[0]
    choices = _STALLS.get(reason)
    if not choices:
        return
    if not _slot.acquire(blocking=False):
        _save_advice(event_id, choices[0], "fallback")
        return

    def diagnose() -> None:
        choice, method = choices[0], "fallback"
        try:
            payload = {"stall": reason, "action": action, "completed_steps": step_count, "choices": choices}
            reply = ollama_client.chat(
                json.dumps(payload),
                system="Select the safest next check for this stalled job application. Return only one of the listed choice IDs. You cannot take browser actions.",
                timeout=8.0,
            ).strip().lower()
            if reply in choices:
                choice, method = reply, "ollama"
        except (ollama_client.OllamaError, ValueError):
            pass
        finally:
            try:
                _save_advice(event_id, choice, method)
            finally:
                _slot.release()

    worker = threading.Thread(target=diagnose, name="application-recovery", daemon=True)
    try:
        worker.start()
    except RuntimeError:
        _slot.release()
        _save_advice(event_id, choices[0], "fallback")


def _save_advice(event_id: int, choice: str, method: str) -> None:
    with Session(engine) as session:
        event = session.get(ApplicationEvent, event_id)
        if not event:
            return
        job = session.get(Job, event.job_id)
        latest_id = session.exec(select(ApplicationEvent.id).where(ApplicationEvent.job_id == event.job_id)
                                 .order_by(ApplicationEvent.id.desc()).limit(1)).first()
        if not job or job.status != "needs_review" or job.error != event.reason or latest_id != event_id:
            return
        advice = _NEXT_STEPS[choice]
        job.error = f"{event.reason}: {advice}"
        session.add(job)
        session.add(ApplicationEvent(job_id=job.id, command_id=event.command_id,
                                     action="recovery_advice", status=job.status, reason=f"{method}: {advice}"))
        session.commit()
