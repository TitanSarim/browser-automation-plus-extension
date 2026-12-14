"""Ingest profile/answers/policies/jobs and answer with grounded retrieval."""
from __future__ import annotations

import json
from typing import Any

from sqlmodel import Session, select

from .. import ollama_client
from ..config import CHROMA_PATH, RAG_TOP_K, is_dry_run
from ..models import Job, Profile
from . import store
from .policies import POLICY_DOCS
from .store import get_embedding_fn


def _profile_chunks(profile: Profile) -> list[tuple[str, str, dict]]:
    chunks: list[tuple[str, str, dict]] = []
    identity = (
        f"Candidate name: {profile.full_name}. Email: {profile.email}. Phone: {profile.phone}. "
        f"Location: {profile.location}. Current title: {profile.current_title}. "
        f"Experience years: {profile.experience_years}. LinkedIn: {profile.linkedin_url}. "
        f"Portfolio: {profile.portfolio_url}."
    )
    chunks.append(("profile_identity", identity, {"kind": "identity"}))

    if profile.skills.strip():
        chunks.append(
            (
                "profile_skills",
                f"Candidate skills: {profile.skills}",
                {"kind": "skills"},
            )
        )
    if profile.summary.strip():
        chunks.append(
            (
                "profile_summary",
                f"Candidate summary: {profile.summary}",
                {"kind": "summary"},
            )
        )

    extras = (
        f"Notice period: {profile.notice_period or 'not set'}. "
        f"Expected salary: {profile.expected_salary or 'not set'}. "
        f"Willing to relocate: {profile.willing_to_relocate}. "
        f"Work authorized: {profile.work_authorized}. "
        f"Needs sponsorship: {profile.needs_sponsorship}. "
        f"Default years answer: {profile.default_years or 'not set'}."
    )
    chunks.append(("profile_prefs", extras, {"kind": "preferences"}))
    return chunks


def _answer_chunks(profile: Profile) -> list[tuple[str, str, dict]]:
    chunks: list[tuple[str, str, dict]] = [
        (
            "answer_work_auth",
            f"Q: Are you authorized to work? A: {'Yes' if profile.work_authorized else 'No'}",
            {"kind": "qa"},
        ),
        (
            "answer_sponsorship",
            f"Q: Do you require visa sponsorship? A: {'Yes' if profile.needs_sponsorship else 'No'}",
            {"kind": "qa"},
        ),
        (
            "answer_relocate",
            f"Q: Are you willing to relocate? A: {'Yes' if profile.willing_to_relocate else 'No'}",
            {"kind": "qa"},
        ),
    ]
    if profile.default_years:
        chunks.append(
            (
                "answer_years",
                f"Q: How many years of experience? A: {profile.default_years}",
                {"kind": "qa"},
            )
        )
    if profile.notice_period:
        chunks.append(
            (
                "answer_notice",
                f"Q: What is your notice period? A: {profile.notice_period}",
                {"kind": "qa"},
            )
        )
    if profile.expected_salary:
        chunks.append(
            (
                "answer_salary",
                f"Q: What is your expected salary? A: {profile.expected_salary}",
                {"kind": "qa"},
            )
        )

    try:
        qa = json.loads(profile.qa_json or "[]")
    except json.JSONDecodeError:
        qa = []
    if isinstance(qa, list):
        for i, item in enumerate(qa):
            if not isinstance(item, dict):
                continue
            q = str(item.get("q") or item.get("question") or "").strip()
            a = str(item.get("a") or item.get("answer") or "").strip()
            if q and a:
                chunks.append((f"answer_custom_{i}", f"Q: {q} A: {a}", {"kind": "qa"}))
    return chunks


def ingest_all(session: Session) -> dict[str, Any]:
    from ..jobs.service import ensure_defaults

    ensure_defaults(session)
    profile = session.get(Profile, 1)
    assert profile is not None

    counts: dict[str, int] = {}

    p_chunks = _profile_chunks(profile)
    counts["profile"] = store.upsert_docs(
        "profile",
        [c[0] for c in p_chunks],
        [c[1] for c in p_chunks],
        [c[2] for c in p_chunks],
    )

    a_chunks = _answer_chunks(profile)
    counts["answers"] = store.upsert_docs(
        "answers",
        [c[0] for c in a_chunks],
        [c[1] for c in a_chunks],
        [c[2] for c in a_chunks],
    )

    counts["policies"] = store.upsert_docs(
        "policies",
        [p[0] for p in POLICY_DOCS],
        [p[1] for p in POLICY_DOCS],
        [{"kind": "policy"} for _ in POLICY_DOCS],
    )

    jobs = list(session.exec(select(Job).limit(200)).all())
    if jobs:
        ids, docs, metas = [], [], []
        for job in jobs:
            ids.append(f"job_{job.id}")
            docs.append(
                f"Applied/seen job: {job.title} at {job.company} ({job.location}). "
                f"Status: {job.status}. Source: {job.source}. Score: {job.match_score}. "
                f"Description excerpt: {(job.description or '')[:800]}"
            )
            metas.append(
                {
                    "kind": "application",
                    "job_id": str(job.id),
                    "status": job.status,
                    "source": job.source,
                }
            )
        counts["applications"] = store.upsert_docs("applications", ids, docs, metas)
    else:
        counts["applications"] = 0

    _, emb_name = get_embedding_fn()
    return {
        "ok": True,
        "upserted": counts,
        "totals": store.collection_counts(),
        "embedding": emb_name,
        "path": str(CHROMA_PATH),
        "dry_run": is_dry_run(),
    }


def retrieve(query: str, collections: list[str] | None = None, top_k: int | None = None) -> list[dict]:
    cols = collections or ["answers", "profile", "policies", "applications"]
    hits: list[dict] = []
    per = max(1, (top_k or RAG_TOP_K) // max(1, len(cols)) + 1)
    for col in cols:
        hits.extend(store.query_collection(col, query, n_results=per))
    # Prefer closer matches when distance present
    hits.sort(key=lambda h: (h.get("distance") is None, h.get("distance") or 0))
    return hits[: top_k or RAG_TOP_K]


def rag_status() -> dict[str, Any]:
    _, emb_name = get_embedding_fn()
    totals = store.collection_counts()
    return {
        "ok": True,
        "path": str(CHROMA_PATH),
        "embedding": emb_name,
        "collections": totals,
        "total_chunks": sum(totals.values()),
        "top_k": RAG_TOP_K,
    }


SYSTEM_GROUNDED = (
    "You are the Apply Control assistant for job applications. "
    "Answer ONLY using the CONTEXT below. If the answer is not in context, say "
    '"Not in profile — needs review." Do not invent experience. Be concise.'
)


def answer_with_rag(question: str, session: Session | None = None) -> dict[str, Any]:
    # Known factual fields do not need model inference or vector lookup.
    if session is not None:
        profile = session.get(Profile, 1)
        if profile:
            key = question.strip().lower().rstrip("?:* ")
            fields = {"email": "email", "email address": "email", "phone": "phone",
                      "phone number": "phone", "full name": "full_name",
                      "notice period": "notice_period", "linkedin url": "linkedin_url"}
            value = getattr(profile, fields[key], "") if key in fields else ""
            try:
                pairs = json.loads(profile.qa_json or "[]")
            except ValueError:
                pairs = []
            for pair in pairs:
                if isinstance(pair, dict) and str(pair.get("q") or pair.get("question") or "").strip().lower().rstrip("?:* ") == key:
                    value = pair.get("a") or pair.get("answer") or value
            if value:
                return {"ok": True, "answer": str(value), "sources": [], "method": "profile"}
    # Auto-ingest if empty so first smoke test works
    totals = store.collection_counts()
    if sum(totals.values()) == 0 and session is not None:
        ingest_all(session)

    hits = retrieve(question)
    context = "\n\n".join(
        f"[{h['collection']}] {h['document']}" for h in hits
    ) or "(no context retrieved)"

    prompt = (
        f"CONTEXT:\n{context}\n\n"
        f"QUESTION (e.g. Easy Apply form):\n{question}\n\n"
        "Answer for the form field:"
    )
    try:
        # Form fill must not block the browser agent for minutes — MiMo can be slow.
        reply = ollama_client.chat(prompt, system=SYSTEM_GROUNDED, timeout=45.0)
        return {
            "ok": True,
            "answer": reply.strip(),
            "sources": hits,
            "context_chars": len(context),
        }
    except ollama_client.OllamaError as exc:
        return {"ok": False, "error": str(exc), "sources": hits}

