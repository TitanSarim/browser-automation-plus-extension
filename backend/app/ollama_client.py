"""Thin Ollama HTTP client for the local mimo model."""
from __future__ import annotations

from typing import Any
import threading
import time

_inference_lock = threading.Lock()

import httpx

from .config import OLLAMA_HOST, OLLAMA_MODEL


class OllamaError(RuntimeError):
    pass


def health() -> dict[str, Any]:
    """Return Ollama reachability + whether the configured model is present."""
    try:
        with httpx.Client(timeout=5.0) as client:
            tags = client.get(f"{OLLAMA_HOST}/api/tags")
            tags.raise_for_status()
            models = [m.get("name", "") for m in tags.json().get("models", [])]
            exact = OLLAMA_MODEL in models
            prefix = any(
                m == OLLAMA_MODEL or m.startswith(f"{OLLAMA_MODEL.split(':')[0]}:")
                for m in models
            )
            return {
                "ok": True,
                "host": OLLAMA_HOST,
                "model": OLLAMA_MODEL,
                "model_present": exact,
                "models": models,
            }
    except Exception as exc:  # noqa: BLE001 — surface as health payload
        return {
            "ok": False,
            "host": OLLAMA_HOST,
            "model": OLLAMA_MODEL,
            "model_present": False,
            "models": [],
            "error": str(exc),
        }


def chat(
    prompt: str,
    system: str | None = None,
    model: str | None = None,
    *,
    timeout: float = 120.0,
    num_ctx: int = 4096,
) -> str:
    """Single-turn chat against Ollama /api/chat."""
    messages: list[dict[str, str]] = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    payload = {
        "model": model or OLLAMA_MODEL,
        "messages": messages,
        "stream": False,
        "think": False,
        "keep_alive": "10m",
        "options": {"num_ctx": num_ctx, "num_predict": 768, "temperature": 0.2},
    }
    acquired = False
    started = time.monotonic()
    try:
        if not _inference_lock.acquire(timeout=timeout):
            raise OllamaError("Local model busy; retry when the current job finishes")
        acquired = True
        with httpx.Client(timeout=max(1, timeout - (time.monotonic() - started))) as client:
            resp = client.post(f"{OLLAMA_HOST}/api/chat", json=payload)
            resp.raise_for_status()
            data = resp.json()
            answer = (data.get("message") or {}).get("content") or ""
            if not answer.strip():
                raise OllamaError("Ollama returned an empty answer")
            return answer
    except httpx.HTTPError as exc:
        raise OllamaError(f"Ollama chat failed: {exc}") from exc

    finally:
        if acquired:
            _inference_lock.release()
