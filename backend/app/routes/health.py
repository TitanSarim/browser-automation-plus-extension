"""Health + Ollama smoke routes."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter
from sqlalchemy import text

from .. import ollama_client
from ..config import is_dry_run
from ..database import engine
from ..schemas import HealthOut, OllamaTestRequest

router = APIRouter(tags=["health"])


@router.get("/api/health", response_model=HealthOut)
def health() -> HealthOut:
    db_payload = {"ok": False, "error": None}
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            db_payload = {"ok": True, "error": None}
    except Exception as exc:  # noqa: BLE001
        db_payload = {"ok": False, "error": str(exc)}

    ollama = ollama_client.health()
    status = "ok" if db_payload["ok"] and ollama.get("ok") else "degraded"
    return HealthOut(
        status=status,
        dry_run=is_dry_run(),
        database=db_payload,
        ollama=ollama,
        timestamp=datetime.now(timezone.utc),
    )


@router.post("/api/ollama/test")
def ollama_test(body: OllamaTestRequest) -> dict:
    try:
        reply = ollama_client.chat(
            body.prompt,
            system="You are a concise assistant for a job-application control plane.",
        )
        return {"ok": True, "reply": reply}
    except ollama_client.OllamaError as exc:
        return {"ok": False, "error": str(exc)}
