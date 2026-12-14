"""ATS-style scoring — heuristic, no LLM. Higher score = apply first."""
from __future__ import annotations

import re

from .helpers import role_family

SENIORITY = {
    "junior", "mid", "senior", "lead", "principal", "staff",
    "architect", "head", "manager", "director",
}
_STOP = {
    "the", "and", "for", "with", "you", "our", "are", "will", "have",
    "this", "that", "job", "role", "team", "work", "developer", "engineer",
}


def _tokens(s: str) -> set[str]:
    return {
        t for t in re.split(r"[^a-z0-9+#.]+", (s or "").lower())
        if len(t) > 1 and t not in _STOP
    }


def _seniority(text: str) -> set[str]:
    return {w for w in SENIORITY if re.search(rf"\b{w}\b", text.lower())}


def score_job(job, profile, cv_roles: list[str] | None, target_titles: list[str]) -> tuple[int, str | None, str]:
    """Return (score 0-100, best_cv_role, reasons)."""
    title = job.title or ""
    desc = job.description or ""
    blob = f"{title} {desc}".lower()
    reasons: list[str] = []
    score = 0

    skills = [s.strip().lower() for s in (profile.skills or "").split(",") if s.strip()]
    if skills:
        matched = [s for s in skills if s and s in blob]
        if matched:
            score += min(45, round(45 * len(matched) / max(1, len(skills))))
            reasons.append("skills: " + ", ".join(matched[:6]))

    title_tokens = _tokens(title)
    target_tokens: set[str] = set()
    for t in target_titles:
        target_tokens |= _tokens(t)
    target_tokens |= _tokens(profile.current_title or "")
    overlap = title_tokens & target_tokens
    target_families = {role_family(c) for c in target_titles}
    job_family = role_family(title)
    if job_family in target_families:
        score += 40
        reasons.append(f"target role: {job_family.replace('_', ' ')}")
    elif overlap:
        score += min(30, 10 * len(overlap))
        reasons.append("title: " + ", ".join(sorted(overlap)[:4]))

    job_sen = _seniority(blob)
    prof_sen = _seniority(profile.current_title or "") | _seniority(" ".join(target_titles))
    if job_sen and prof_sen:
        if job_sen & prof_sen:
            score += 15
            reasons.append("seniority match")
        else:
            score -= 10
            reasons.append("seniority mismatch")

    best_cv = None
    if cv_roles:
        from .helpers import match_cv_role
        best_cv = match_cv_role(title, cv_roles)
        if best_cv:
            score += 10
            reasons.append(f"CV: {best_cv}")

    preference_blob = f" {getattr(job, 'country', '')} {getattr(job, 'location', '')} {blob} ".lower()
    if any(s in preference_blob for s in (" remote ", "worldwide", "work from anywhere", "fully remote")):
        score += 8
        reasons.append("remote")

    # Easy Apply is convenient but ATS fit still wins ranking.
    if getattr(job, "has_easy_apply", False):
        score += 3
        reasons.append("easy apply")

    score = max(0, min(100, score))
    return score, best_cv, "; ".join(reasons)
