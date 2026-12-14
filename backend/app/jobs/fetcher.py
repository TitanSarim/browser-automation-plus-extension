"""LinkedIn public guest job search (no login, no extension, no webdriver)."""
from __future__ import annotations

import html
import re

import httpx

from .helpers import location_matches_country, remote_search_market

GUEST_SEARCH = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"[ \t]+")


def _clean(s: str) -> str:
    s = html.unescape(_TAG_RE.sub(" ", s or ""))
    return _WS_RE.sub(" ", s).strip()


def parse_cards(html_text: str) -> list[dict]:
    cards = []
    for block in html_text.split("<li>"):
        urn = re.search(r'data-entity-urn="urn:li:jobPosting:(\d+)"', block)
        if not urn:
            continue
        job_id = urn.group(1)
        link = re.search(r'href="(https://[^"]*?/jobs/view/[^"?]+)', block)
        title = re.search(r'base-search-card__title">(.*?)</h3>', block, re.S)
        company = re.search(r'base-search-card__subtitle">.*?>(.*?)</a>', block, re.S)
        loc = re.search(r'job-search-card__location">(.*?)</span>', block, re.S)
        if not title:
            continue
        cards.append(
            {
                "job_id": job_id,
                "url": link.group(1) if link else f"https://www.linkedin.com/jobs/view/{job_id}",
                "title": _clean(title.group(1)),
                "company": _clean(company.group(1)) if company else "",
                "location": _clean(loc.group(1)) if loc else "",
                "has_easy_apply": "Easy Apply" in block,
                "source": "linkedin",
            }
        )
    return cards


def search(
    title: str,
    location: str,
    easy_apply: bool = True,
    hours: int | None = None,
    client: httpx.Client | None = None,
    *,
    max_cards: int = 25,
) -> list[dict]:
    remote_market = remote_search_market(location)
    base_params: dict = {
        "keywords": title,
        "location": remote_market if remote_market else location,
        "sortBy": "DD",
    }
    if remote_market:
        base_params["f_WT"] = "2"
    if easy_apply:
        base_params["f_AL"] = "true"
    if hours:
        base_params["f_TPR"] = f"r{int(hours) * 3600}"

    import time

    owns = client is None
    client = client or httpx.Client(headers=HEADERS, timeout=30, follow_redirects=True)
    try:
        cards: list[dict] = []
        seen: set[str] = set()
        # Paginate gently — LinkedIn guest API rate-limits aggressive start offsets.
        for idx, start in enumerate((0, 10, 20)):
            if len(cards) >= max_cards:
                break
            if idx:
                time.sleep(1.2)
            params = {**base_params, "start": start}
            try:
                r = client.get(GUEST_SEARCH, params=params)
                if r.status_code == 429:
                    break
                r.raise_for_status()
            except httpx.HTTPError:
                break
            page = parse_cards(r.text)
            if not page:
                break
            for c in page:
                key = c.get("job_id") or c.get("url") or ""
                if not key or key in seen:
                    continue
                if not location_matches_country(
                    location=c.get("location") or "",
                    country="",
                    url=c.get("url") or "",
                    target_country=location,
                ):
                    continue
                seen.add(key)
                if easy_apply:
                    c["has_easy_apply"] = True
                cards.append(c)
                if len(cards) >= max_cards:
                    break
            if len(page) < 5:
                break
        # Fallback: Easy Apply filter can be empty for some markets.
        if not cards and easy_apply:
            return search(
                title,
                location,
                easy_apply=False,
                hours=hours,
                client=client,
                max_cards=max_cards,
            )
        return cards[:max_cards]
    finally:
        if owns:
            client.close()
