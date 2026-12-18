"""Multi-source discovery. LinkedIn is server-side; Indeed/Bayt/Naukrigulf use the extension."""
from __future__ import annotations

import json
import random
import re
import threading
import time
from typing import Any

import httpx
from sqlmodel import Session, select

from .. import agent_state as ag
from ..config import DATA_DIR
from ..database import engine
from ..models import Cv, Job
from . import ats, fetcher, helpers, post_search, source_search
from .fetcher import HEADERS
from .service import get_config, get_profile

PROGRESS: dict[str, Any] = {
    "running": False,
    "message": "idle",
    "found": 0,
    "added": 0,
    "phase": "",
    "mode": "",
    "queued_searches": 0,
}
_LOCK = threading.Lock()

SOURCE_PRIORITY = (
    "indeed",
    "linkedin",
    "li_google",
    "li_posts",
    "bayt",
    "naukrigulf",
    "careers",
)
ALL_SOURCES = set(SOURCE_PRIORITY)
# These boards block datacenter scrapers (403/captcha). Use logged-in Chrome DOM.
BROWSER_BOARDS = {"indeed", "bayt", "naukrigulf"}
# Google SERP + LinkedIn content scrapes run in the logged-in Chrome extension.
EXTENSION_SEARCH_PHASES = {"li_google", "li_posts"}
MAX_CARDS_BURST = 20
MAX_CARDS_SLOW = 8
_JUNK_TITLES = re.compile(
    r"^(close|relevance|date|language|fresher|category|location|nationality|"
    r"recent search|sort by|next|previous|home|jobs|search|login|register|"
    r"acknowledge|find jobs|review changes|all locations|dubai|abu dhabi|"
    r"riyadh|qatar|bahrain|uae|ksa|apply|save|easy apply|filters?|"
    r"images|videos|short videos|forums|maps|news|shopping|any time|"
    r"past hour|past 24 hours|past week|past month|past year|verbatim|"
    r"ai mode|finance|tools)$",
    re.I,
)


def progress() -> dict[str, Any]:
    return dict(PROGRESS)


def _pacing_path():
    return DATA_DIR / "discovery_pacing.json"


def _load_pacing() -> dict[str, Any]:
    try:
        return json.loads(_pacing_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_pacing(state: dict[str, Any]) -> None:
    path = _pacing_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state), encoding="utf-8")


def clear_cooldown() -> None:
    """Allow an immediate Discover from the UI."""
    _save_pacing({"next_at": 0})


def _persist_card(
    session,
    card,
    country,
    profile,
    titles,
    cv_roles,
    excludes,
    existing,
    existing_norm,
    existing_fp,
    existing_tc,
    existing_source_ids,
    seen_memory,
    cfg,
):
    from . import seen as job_seen

    title = (card.get("title") or "").strip()
    if not title or len(title) < 6 or _JUNK_TITLES.match(title):
        return False
    url = card.get("url") or ""
    if not url:
        return False
    source = (card.get("source") or "").lower()
    job_id = str(card.get("job_id") or helpers.linkedin_job_id_from_url(url) or "")
    if source == "indeed" and not job_id:
        mjk = re.search(r"[?&](?:jk|vjk)=([a-f0-9]+)", url or "", re.I)
        if mjk:
            job_id = mjk.group(1)
    if job_id and not card.get("job_id"):
        card = {**card, "job_id": job_id}
    # Reject Google chrome / Indeed search landing pages scraped as "jobs".
    try:
        from urllib.parse import urlparse as _urlparse

        host = (_urlparse(url).hostname or "").lower()
    except Exception:  # noqa: BLE001
        host = ""
    if source == "indeed":
        if not (host == "indeed.com" or host.endswith(".indeed.com")):
            return False
        if not (
            job_id
            or re.search(r"[?&](?:jk|vjk)=", url or "", re.I)
            or re.search(r"/(viewjob|rc/clk|pagead/clk|jobs/view)", url or "", re.I)
        ):
            return False
    if source in {"linkedin", "li_google", "li_posts"} and host and not host.endswith("linkedin.com"):
        return False
    card_location = card.get("location") or ""
    # Hard geo gate: never keep Dubai/UAE/etc. when the search country is KSA.
    # Do NOT pass the search country into `country=` — that would pollute the blob
    # and let Dubai cards pass because "Saudi Arabia" appears from the search label.
    if not helpers.location_matches_country(
        location=card_location,
        country=str(card.get("country") or ""),
        url=url,
        target_country=country or "",
    ):
        return False
    norm = helpers.normalize_job_url(url)
    fp = helpers.job_fingerprint(title, card.get("company") or "", card_location)
    tc = helpers.title_company_key(title, card.get("company") or "")
    source_key = f"{source}::{job_id}" if job_id else ""

    if job_seen.is_seen_card(card, seen_memory):
        return False
    if url in existing or (norm and norm in existing_norm) or (fp and fp in existing_fp):
        return False
    if tc and tc != "|" and tc in existing_tc:
        return False
    if source_key and source_key in existing_source_ids:
        return False
    if job_id and (
        f"linkedin::{job_id}" in existing_source_ids
        or f"li_google::{job_id}" in existing_source_ids
    ):
        return False

    # Browser board scrapes: only hard-block excludes. LinkedIn keeps full ATS relevance.
    if source in BROWSER_BOARDS:
        if helpers.is_blocked_title(title, excludes):
            return False
        if cfg.strict_match and not helpers.is_relevant_title(title, excludes):
            targets = [str(t).strip().lower() for t in (titles or []) if str(t).strip()]
            title_l = title.lower()
            if not any(t in title_l for t in targets if len(t) >= 6):
                return False
        # Bayt/Naukrigulf detail URLs must look like real postings
        if source == "bayt" and not re.search(r"/jobs/[^/?#]*-\d{5,}/?$", url or "", re.I):
            return False
        if source == "naukrigulf" and not (
            re.search(r"-jid-\d+", url or "", re.I) or re.search(r"/job-listings-", url or "", re.I)
        ):
            return False
    elif cfg.strict_match and not helpers.is_relevant_title(title, excludes):
        return False

    class _Tmp:
        pass

    tmp = _Tmp()
    tmp.title = title
    tmp.description = card.get("description") or ""
    tmp.country = country
    tmp.location = card.get("location") or ""
    tmp.has_easy_apply = bool(card.get("has_easy_apply"))

    score, best_cv, reasons = ats.score_job(tmp, profile, cv_roles, titles)

    job = Job(
        title=title,
        company=card.get("company") or "",
        location=card.get("location") or "",
        country=country,
        url=url,
        normalized_url=norm,
        fingerprint=fp,
        source_job_id=job_id,
        source=card.get("source") or "linkedin",
        description=card.get("description") or "",
        has_easy_apply=bool(card.get("has_easy_apply")),
        apply_channel=card.get("apply_channel") or (
            "indeed" if card.get("source") == "indeed" else "linkedin_easy"
        ),
        external_apply_url=card.get("external_apply_url"),
        recruiter_email=card.get("recruiter_email"),
        matched_cv_role=best_cv,
        match_score=score,
        match_reasons=reasons,
        role_family=helpers.role_family(title),
        status="new",
    )
    session.add(job)
    existing.add(url)
    if norm:
        existing_norm.add(norm)
    if fp:
        existing_fp.add(fp)
    if tc and tc != "|":
        existing_tc.add(tc)
    if source_key:
        existing_source_ids.add(source_key)
    return True


def ingest_cards(cards: list[dict[str, Any]], *, country: str | None = None) -> dict[str, Any]:
    """Persist cards scraped by the extension (Indeed / Bayt / Naukrigulf)."""
    from . import seen as job_seen

    cards = cards[:MAX_CARDS_BURST]
    if not cards:
        return {"ok": True, "found": 0, "added": 0}
    with Session(engine) as session:
        cfg = get_config(session)
        profile = get_profile(session)
        titles = helpers.loads(cfg.titles_json)
        excludes = helpers.loads(cfg.exclude_keywords_json)
        cv_roles = [c.role for c in session.exec(select(Cv)).all()]
        existing_jobs = list(session.exec(select(Job)).all())
        existing = {j.url for j in existing_jobs if j.url}
        existing_norm = {j.normalized_url for j in existing_jobs if j.normalized_url}
        existing_fp = {j.fingerprint for j in existing_jobs if j.fingerprint}
        existing_tc = {
            helpers.title_company_key(j.title or "", j.company or "")
            for j in existing_jobs
            if (j.title or "").strip()
        }
        existing_source_ids = {
            f"{(j.source or '').lower()}::{j.source_job_id}"
            for j in existing_jobs
            if j.source_job_id
        }
        seen_memory = job_seen.load_seen_sets(session)

        found = len(cards)
        added = 0
        skipped = 0
        for c in cards:
            loc_country = country or c.get("country") or c.get("location") or ""
            before = len(existing)
            if _persist_card(
                session,
                c,
                loc_country,
                profile,
                titles,
                cv_roles,
                excludes,
                existing,
                existing_norm,
                existing_fp,
                existing_tc,
                existing_source_ids,
                seen_memory,
                cfg,
            ):
                added += 1
            else:
                skipped += 1
                # Keep in-memory seen sets in sync within this batch.
                _ = before  # noqa: F841
        session.commit()
        PROGRESS["found"] = int(PROGRESS.get("found") or 0) + found
        PROGRESS["added"] = int(PROGRESS.get("added") or 0) + added
        PROGRESS["message"] = f"extension ingest +{added}/{found} (skip {skipped})"
        ag.push_event(
            "info",
            "ingest_cards",
            {"found": found, "added": added, "skipped": skipped},
        )
        return {"ok": True, "found": found, "added": added, "skipped": skipped}


def queue_discover_url(url: str, *, board: str | None = None, country: str | None = None) -> dict[str, Any]:
    """Queue navigate + scrape for one SERP URL (e.g. sa.indeed.com search)."""
    url = (url or "").strip()
    if not url.startswith("http"):
        return {"ok": False, "error": "url required"}
    host = url.lower()
    if not board:
        if "indeed.com" in host:
            board = "indeed"
        elif "bayt.com" in host:
            board = "bayt"
        elif "naukrigulf.com" in host:
            board = "naukrigulf"
        else:
            return {"ok": False, "error": "unsupported board host"}
    return fetch_jobs([board], search_url=url, force=True)


def _enqueue_board_search(
    phase: str,
    title: str,
    country: str,
    *,
    search_url: str | None = None,
    max_cards: int = MAX_CARDS_BURST,
) -> None:
    if phase == "li_posts":
        url = post_search.linkedin_content_search_url(title, country)
        action = "li_posts_discover"
    elif phase == "li_google":
        url = post_search.google_linkedin_jobs_url(title, country)
        action = "google_serp_discover"
    elif phase == "linkedin":
        # Logged-in Jobs search in Chrome — guest API alone often returns duplicates.
        url = search_url or post_search.linkedin_jobs_search_url(title, country)
        action = "li_jobs_discover"
    else:
        url = search_url or source_search.search_url(phase, title, country)
        action = "board_discover"
    payload = {
        "url": url,
        "search_url": url,
        "board": phase,
        "mode": phase,
        "title": title,
        "country": country,
        "location": country,
        "max_cards": max_cards,
    }
    ag.enqueue("navigate", {"url": url})
    ag.enqueue(action, payload)


def _run_server_search(phase: str, title: str, country: str, cfg) -> dict[str, Any]:
    if phase == "linkedin":
        cards = fetcher.search(
            title,
            country,
            easy_apply=cfg.easy_apply,
            hours=cfg.fetch_hours or 168,
            max_cards=MAX_CARDS_BURST,
        )
        # Also try without Easy-Apply / time filters when the market is thin.
        if len(cards) < 8:
            extra = fetcher.search(
                title,
                country,
                easy_apply=False,
                hours=None,
                max_cards=MAX_CARDS_BURST,
            )
            seen = {c.get("job_id") or c.get("url") for c in cards}
            for c in extra:
                key = c.get("job_id") or c.get("url")
                if key and key not in seen:
                    cards.append(c)
                    seen.add(key)
    elif phase == "li_google":
        with httpx.Client(headers=HEADERS, timeout=30, follow_redirects=True) as client:
            cards = post_search.search_linkedin_jobs_google(
                title, country, client=client, days=14
            )
    elif phase == "li_posts":
        with httpx.Client(headers=HEADERS, timeout=30, follow_redirects=True) as client:
            cards = post_search.search_recruiter_posts(
                title, country, client=client, require_email=False, days=21
            )
    elif phase == "careers":
        with httpx.Client(headers=HEADERS, timeout=30, follow_redirects=True) as client:
            cards = source_search.search_careers(title, country, client=client)[:MAX_CARDS_BURST]
    elif phase == "indeed":
        # Web-search fallback when sa.indeed.com Cloudflare blocks the extension scrape.
        with httpx.Client(headers=HEADERS, timeout=30, follow_redirects=True) as client:
            cards = source_search.search_indeed(title, country, client=client)[:MAX_CARDS_BURST]
    else:
        return {"ok": False, "error": f"not a server phase: {phase}"}
    return ingest_cards(cards[:MAX_CARDS_BURST], country=country)


def fetch_jobs(
    phases: list[str] | None = None,
    *,
    search_url: str | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Discover jobs.

    - force=True (UI Discover / Clear&refetch): one search per selected source,
      ignores cooldown, higher card limit.
    - force=False (background cycle): one random search + cooldown.
    """
    from .apply_queue import clear_discovery_commands, job_ids_in_agent_queue

    if not _LOCK.acquire(blocking=False):
        return {"ok": False, "error": "already running"}
    try:
        if ag.snapshot()["kill_switch"]:
            return {"ok": True, "reason": "kill_switch", "added": 0}

        # Background discovery must not steal an active apply.
        if not force and job_ids_in_agent_queue():
            return {"ok": True, "reason": "application_active", "added": 0}
        snap = ag.snapshot()
        if not force and (snap["queue_length"] or snap["inflight"]):
            return {"ok": True, "reason": "browser_busy", "added": 0}

        now = time.time()
        state = _load_pacing()
        if not force and now < float(state.get("next_at") or 0):
            PROGRESS.update(message="cooldown", next_search_at=state["next_at"])
            return {"ok": True, "reason": "cooldown", "next_search_at": state["next_at"]}

        with Session(engine) as session:
            cfg = get_config(session)
            titles = helpers.loads(cfg.titles_json) or ["Software Engineer"]
            countries = helpers.loads(cfg.countries_json) or ["United Arab Emirates"]
            sources = [p for p in (phases or helpers.loads(cfg.sources_json)) if p in ALL_SOURCES]
            if not cfg.careers_search_enabled:
                sources = [p for p in sources if p != "careers"]
            if not titles or not countries or not sources:
                return {"ok": False, "error": "configure titles, countries and sources"}

            # Prefer source priority order for UI bursts.
            sources = [p for p in SOURCE_PRIORITY if p in sources] or sources

            if force:
                clear_discovery_commands()
                max_cards = MAX_CARDS_BURST
                plans: list[tuple[str, str, str]] = []
                # Board SERPs should search software titles, not "Team Lead"
                # (Naukrigulf/Bayt otherwise return unrelated Gulf roles).
                board_titles = [
                    t for t in titles if helpers.is_relevant_title(t, helpers.loads(cfg.exclude_keywords_json))
                ] or titles
                for i, phase in enumerate(sources):
                    pool = board_titles if phase in BROWSER_BOARDS or phase == "indeed" else titles
                    title = pool[i % len(pool)]
                    country = countries[i % len(countries)]
                    plans.append((phase, title, country))
                # Extra title×country coverage for LinkedIn jobs + posts + Google LI.
                li_phases = [p for p in sources if p in {"linkedin", "li_google", "li_posts"}]
                seed_titles = titles[:6] or titles
                for j, phase in enumerate(li_phases * 2):
                    title = seed_titles[j % len(seed_titles)]
                    country = countries[j % len(countries)]
                    plans.append((phase, title, country))
                # Second pass for other boards.
                primary = [p for p in sources if p in {"indeed", "bayt", "naukrigulf"}]
                for j, phase in enumerate(primary):
                    title = board_titles[(j + 1) % len(board_titles)]
                    country = countries[(j + 1) % len(countries)]
                    plans.append((phase, title, country))
                # De-dupe exact plans while keeping order.
                seen_plans: set[tuple[str, str, str]] = set()
                uniq: list[tuple[str, str, str]] = []
                for plan in plans:
                    if plan in seen_plans:
                        continue
                    seen_plans.add(plan)
                    uniq.append(plan)
                plans = uniq
            else:
                max_cards = MAX_CARDS_SLOW
                choices = [(p, t, c) for p in sources for t in titles for c in countries]
                alternatives = [x for x in choices if list(x) != state.get("last")]
                phase, title, country = random.choice(alternatives or choices)
                plans = [(phase, title, country)]

            queued = 0
            server_added = 0
            server_found = 0
            PROGRESS.update(
                running=True,
                phase=plans[0][0] if plans else "",
                message=f"discovering {len(plans)} search(es)",
                found=0,
                added=0,
                queued_searches=0,
            )

            for idx, (phase, title, country) in enumerate(plans):
                PROGRESS.update(phase=phase, message=f"{phase}: {title} / {country}")
                try:
                    if phase == "careers":
                        result = _run_server_search(phase, title, country, cfg)
                        server_found += int(result.get("found") or 0)
                        server_added += int(result.get("added") or 0)
                    elif phase == "linkedin":
                        # Guest API first (fast), then always queue logged-in Jobs scrape.
                        try:
                            result = _run_server_search(phase, title, country, cfg)
                            server_found += int(result.get("found") or 0)
                            server_added += int(result.get("added") or 0)
                        except Exception as guest_exc:  # noqa: BLE001
                            ag.push_event(
                                "warn",
                                "linkedin_guest_failed",
                                {"error": str(guest_exc)[:180], "title": title, "country": country},
                            )
                        _enqueue_board_search(
                            phase, title, country, max_cards=max_cards
                        )
                        queued += 1
                    elif phase in {"li_google", "li_posts"}:
                        # Server web-search first, then extension scrape as a second pass.
                        try:
                            result = _run_server_search(phase, title, country, cfg)
                            server_found += int(result.get("found") or 0)
                            server_added += int(result.get("added") or 0)
                        except Exception as web_exc:  # noqa: BLE001
                            ag.push_event(
                                "warn",
                                f"{phase}_server_failed",
                                {"error": str(web_exc)[:180], "title": title, "country": country},
                            )
                        _enqueue_board_search(
                            phase, title, country, max_cards=max_cards
                        )
                        queued += 1
                    elif phase == "indeed":
                        # 1) Google SERP → Indeed links (survives Cloudflare on sa.indeed.com)
                        # 2) Direct board scrape (when CF already passed in Chrome)
                        try:
                            result = _run_server_search(phase, title, country, cfg)
                            server_found += int(result.get("found") or 0)
                            server_added += int(result.get("added") or 0)
                        except Exception as indeed_exc:  # noqa: BLE001
                            ag.push_event(
                                "warn",
                                "indeed_server_failed",
                                {"error": str(indeed_exc)[:180], "title": title, "country": country},
                            )
                        g_url = post_search.google_indeed_jobs_url(title, country)
                        ag.enqueue("navigate", {"url": g_url})
                        ag.enqueue(
                            "google_serp_discover",
                            {
                                "url": g_url,
                                "search_url": g_url,
                                "board": "indeed",
                                "mode": "indeed",
                                "title": title,
                                "country": country,
                                "location": country,
                                "max_cards": max_cards,
                            },
                        )
                        queued += 1
                        url_override = search_url if (search_url and idx == 0) else None
                        _enqueue_board_search(
                            phase,
                            title,
                            country,
                            search_url=url_override,
                            max_cards=max_cards,
                        )
                        queued += 1
                    else:
                        url_override = search_url if (search_url and idx == 0) else None
                        _enqueue_board_search(
                            phase,
                            title,
                            country,
                            search_url=url_override,
                            max_cards=max_cards,
                        )
                        queued += 1
                except Exception as plan_exc:  # noqa: BLE001
                    ag.push_event(
                        "warn",
                        "discover_plan_failed",
                        {"phase": phase, "error": str(plan_exc)[:180]},
                    )
                    continue

            cooldown = 45 if force else random.uniform(120, 240)
            next_at = now + cooldown
            last = list(plans[-1]) if plans else state.get("last")
            _save_pacing({"next_at": next_at, "last": last, "force": bool(force)})
            PROGRESS.update(
                queued_searches=queued,
                mode="extension" if queued else "server",
                found=server_found,
                added=server_added,
                message=(
                    f"queued {queued} board search(es); server +{server_added}/{server_found}"
                    if queued
                    else f"server batch +{server_added}/{server_found}"
                ),
                next_search_at=next_at,
            )
            return {
                "ok": True,
                "queued_searches": queued,
                "server_found": server_found,
                "server_added": server_added,
                "plans": [{"phase": p, "title": t, "country": c} for p, t, c in plans],
                "next_search_at": next_at,
                "force": force,
            }
    except Exception as exc:  # noqa: BLE001
        state = {"next_at": time.time() + (120 if force else 3600), "error": str(exc)[:200]}
        _save_pacing(state)
        PROGRESS.update(message="discovery_paused", error=str(exc), next_search_at=state["next_at"])
        return {"ok": False, "error": str(exc), "next_search_at": state["next_at"]}
    finally:
        PROGRESS["running"] = False
        _LOCK.release()


def start_fetch_async(
    phases: list[str] | None = None,
    *,
    force: bool = True,
) -> dict[str, Any]:
    """UI Discover always force=True so every selected source is searched."""
    if PROGRESS.get("running"):
        return {"ok": False, "error": "already running"}
    clear_cooldown()
    threading.Thread(
        target=fetch_jobs,
        kwargs={"phases": phases, "force": force},
        daemon=True,
    ).start()
    return {"ok": True, "started": True, "force": force}
