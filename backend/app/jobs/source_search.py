"""Board search URL builders + careers discovery via public ATS/remote APIs."""
from __future__ import annotations

import html
import re
from urllib.parse import parse_qs, quote_plus, unquote, urlparse

import httpx

from .helpers import remote_search_market

DDG_HTML = "https://html.duckduckgo.com/html/"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}
_RESULT = re.compile(
    r'result__a"[^>]*href="(?P<url>[^"]+)".*?>(?P<title>.*?)</a>.*?result__snippet[^>]*>(?P<snippet>.*?)</',
    re.S,
)

# Maps dashboard country labels → query params / URL slugs / Indeed host.
_LOC = {
    "Saudi Arabia": {
        "indeed": "Saudi Arabia",
        "indeed_host": "sa.indeed.com",
        "bayt": "saudi-arabia",
        "naukrigulf": "saudi-arabia",
        "naukrigulf_q": "Saudi Arabia",
    },
    "United Arab Emirates": {
        "indeed": "United Arab Emirates",
        "indeed_host": "ae.indeed.com",
        "bayt": "uae",
        "naukrigulf": "uae",
        "naukrigulf_q": "UAE",
    },
    "Qatar": {
        "indeed": "Qatar",
        "indeed_host": "qa.indeed.com",
        "bayt": "qatar",
        "naukrigulf": "qatar",
        "naukrigulf_q": "Qatar",
    },
    "Bahrain": {
        "indeed": "Bahrain",
        "indeed_host": "bh.indeed.com",
        "bayt": "bahrain",
        "naukrigulf": "bahrain",
        "naukrigulf_q": "Bahrain",
    },
    "Ireland": {
        "indeed": "Ireland",
        "indeed_host": "ie.indeed.com",
        "bayt": "ireland",
        "naukrigulf": "ireland",
        "naukrigulf_q": "Ireland",
    },
    "Remote - Europe": {
        "indeed": "Europe",
        "indeed_host": "www.indeed.com",
        "bayt": "international",
        "naukrigulf": "uae",
        "naukrigulf_q": "UAE",
    },
    "Remote - United Kingdom": {
        "indeed": "United Kingdom",
        "indeed_host": "uk.indeed.com",
        "bayt": "international",
        "naukrigulf": "uae",
        "naukrigulf_q": "UAE",
    },
    "Remote - Australia": {
        "indeed": "Australia",
        "indeed_host": "au.indeed.com",
        "bayt": "international",
        "naukrigulf": "uae",
        "naukrigulf_q": "UAE",
    },
    "Remote - Canada": {
        "indeed": "Canada",
        "indeed_host": "ca.indeed.com",
        "bayt": "international",
        "naukrigulf": "uae",
        "naukrigulf_q": "UAE",
    },
    "Remote - United States": {
        "indeed": "United States",
        "indeed_host": "www.indeed.com",
        "bayt": "international",
        "naukrigulf": "uae",
        "naukrigulf_q": "UAE",
    },
    "Remote": {
        "indeed": "Remote",
        "indeed_host": "www.indeed.com",
        "bayt": "international",
        "naukrigulf": "uae",
        "naukrigulf_q": "UAE",
    },
}

# Public Greenhouse board tokens (no auth). Filtered by title keywords at query time.
GREENHOUSE_BOARDS = (
    "stripe",
    "datadog",
    "cloudflare",
    "gitlab",
    "hashicorp",
    "notion",
    "figma",
    "airbnb",
    "dropbox",
    "shopify",
    "twilio",
    "snowflake",
    "openai",
    "anthropic",
    "revolut",
    "wise",
    "careem",
    "talabat",
)


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return s or "software-engineer"


def _loc_bits(location: str, board: str) -> str:
    remote = remote_search_market(location)
    if remote and board == "indeed":
        return remote
    row = _LOC.get(location) or {}
    if board in row:
        return row[board]
    if board == "indeed":
        return location
    if board == "bayt":
        return "international"
    return "uae"


def search_url(board: str, title: str, location: str) -> str:
    """Public search URL the logged-in Chrome extension should open."""
    board = (board or "").lower()
    title = (title or "Software Engineer").strip()
    loc = _loc_bits(location, board)
    if board == "indeed":
        row = _LOC.get(location) or {}
        host = row.get("indeed_host") or "www.indeed.com"
        return f"https://{host}/jobs?q={quote_plus(title)}&l={quote_plus(loc)}"
    if board == "bayt":
        # Keyword path works well for Gulf markets; ?q= also works on /jobs/
        return f"https://www.bayt.com/en/{loc}/jobs/{_slug(title)}-jobs/"
    if board == "naukrigulf":
        row = _LOC.get(location) or {}
        q_loc = row.get("naukrigulf_q") or loc.replace("-", " ")
        # jobs-search returns richer -jid- anchors than some category pages
        slug = _slug(title)
        loc_slug = _slug(q_loc)
        # English host + SEO path avoids arabic.naukrigulf.com redirects that
        # return unrelated local-language cards for generic titles.
        return (
            f"https://www.naukrigulf.com/{slug}-jobs-in-{loc_slug}"
            f"?Keywords={quote_plus(title)}&Location={quote_plus(q_loc)}"
        )
    if board == "linkedin":
        return (
            "https://www.linkedin.com/jobs/search/?"
            f"keywords={quote_plus(title)}&location={quote_plus(location)}"
        )
    return ""


def _clean(value: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", value or ""))).strip()


def _real_url(value: str) -> str:
    if "uddg=" in value:
        query = parse_qs(urlparse(value if value.startswith("http") else "https:" + value).query)
        return unquote(query.get("uddg", [value])[0])
    return value


def _company_from_title(title: str, label: str) -> tuple[str, str]:
    cleaned = re.sub(rf"\s*[|–-]\s*{re.escape(label)}.*$", "", title, flags=re.I).strip()
    parts = re.split(r"\s+[|–-]\s+", cleaned)
    if len(parts) >= 2:
        return parts[0].strip(), parts[-1].strip()
    return cleaned, label


def _ddg_site_jobs(
    *,
    site: str,
    source: str,
    apply_channel: str,
    label: str,
    title: str,
    location: str,
    client: httpx.Client,
    has_easy_apply: bool = True,
) -> list[dict]:
    """Fallback only — often blocked/timeout from this host."""
    remote_market = remote_search_market(location)
    market = remote_market or location
    remote_clause = ' "remote"' if remote_market else ""
    query = f'site:{site} "{title}" "{market}"{remote_clause} (job OR vacancy OR hiring)'
    try:
        response = client.post(DDG_HTML, data={"q": query}, headers=HEADERS, timeout=8.0)
    except Exception:
        return []
    if response.status_code != 200:
        return []
    cards = []
    for match in _RESULT.finditer(response.text):
        url = _real_url(match.group("url"))
        if site not in url:
            continue
        raw_title = _clean(match.group("title"))
        parsed_title, company = _company_from_title(raw_title, label)
        snippet = _clean(match.group("snippet"))
        cards.append({
            "job_id": "",
            "url": url,
            "title": parsed_title,
            "company": company,
            "location": location,
            "description": snippet,
            "has_easy_apply": has_easy_apply,
            "source": source,
            "apply_channel": apply_channel,
        })
    return cards


def search_indeed(title: str, location: str, *, client: httpx.Client) -> list[dict]:
    """Find Indeed jobs via web search (bypasses sa.indeed.com Cloudflare walls).

    Prefer the regional host (sa.indeed.com for KSA) so Dubai/ae.indeed.com
    results do not leak into a Saudi-only search.
    """
    from . import web_search
    from .helpers import location_matches_country

    row = _LOC.get(location) or {}
    host = row.get("indeed_host") or "www.indeed.com"
    market = row.get("indeed") or location
    queries = [
        f'site:{host} (viewjob OR /rc/clk) "{title}" "{market}"',
        f'site:indeed.com/viewjob "{title}" "{market}"',
    ]
    cards: list[dict] = []
    seen: set[str] = set()
    jk_re = re.compile(r"[?&]jk=([a-f0-9]+)", re.I)
    for query in queries:
        hits = web_search.search_web(query, client=client, days=14, num=10)
        for hit in hits:
            raw_url = hit.get("url") or ""
            try:
                from urllib.parse import urlparse as _up0

                raw_host = (_up0(raw_url).hostname or "").lower()
            except Exception:  # noqa: BLE001
                raw_host = ""
            if not (raw_host == "indeed.com" or raw_host.endswith(".indeed.com")):
                continue
            snippet = hit.get("snippet") or ""
            raw_title = hit.get("title") or title
            # Geo-check against the *original* URL + snippet before rewriting host.
            if not location_matches_country(
                location=f"{snippet} {raw_title}",
                country="",
                url=raw_url,
                target_country=location,
            ):
                continue
            m = jk_re.search(raw_url)
            if not m:
                continue
            # Keep regional host when present; otherwise pin to configured market host.
            try:
                from urllib.parse import urlparse as _up

                hit_host = (_up(raw_url).hostname or "").lower()
            except Exception:  # noqa: BLE001
                hit_host = ""
            if hit_host.endswith("indeed.com") and hit_host not in {
                "www.indeed.com",
                "indeed.com",
            }:
                use_host = hit_host
            else:
                use_host = host
            if m:
                url = f"https://{use_host}/viewjob?jk={m.group(1)}"
            else:
                url = raw_url.split("#")[0]
            if url in seen:
                continue
            # Re-check after host pin (drops ae.indeed.com when target is KSA).
            if not location_matches_country(
                location=snippet,
                country="",
                url=url,
                target_country=location,
            ):
                continue
            seen.add(url)
            parsed_title, company = _company_from_title(raw_title, "Indeed")
            cards.append(
                {
                    "job_id": m.group(1) if m else "",
                    "url": url,
                    "title": parsed_title if len(parsed_title) >= 6 else title,
                    "company": company,
                    "location": market,
                    "description": snippet,
                    "has_easy_apply": True,
                    "source": "indeed",
                    "apply_channel": "indeed",
                }
            )
        if len(cards) >= 8:
            break
    if cards:
        return cards
    # Last resort: legacy DDG HTML (often empty from this host).
    return _ddg_site_jobs(
        site=host if host.endswith("indeed.com") else "indeed.com",
        source="indeed",
        apply_channel="indeed",
        label="Indeed",
        title=title,
        location=location,
        client=client,
    )


def search_bayt(title: str, location: str, *, client: httpx.Client) -> list[dict]:
    return _ddg_site_jobs(
        site="bayt.com",
        source="bayt",
        apply_channel="bayt",
        label="Bayt",
        title=title,
        location=location,
        client=client,
    )


def search_naukrigulf(title: str, location: str, *, client: httpx.Client) -> list[dict]:
    return _ddg_site_jobs(
        site="naukrigulf.com",
        source="naukrigulf",
        apply_channel="naukrigulf",
        label="Naukrigulf",
        title=title,
        location=location,
        client=client,
    )


def _title_tokens(title: str) -> list[str]:
    stop = {"and", "or", "the", "for", "with", "in", "of", "a", "an", "to"}
    return [
        t
        for t in re.findall(r"[a-z0-9+#/.]+", (title or "").lower())
        if t not in stop and len(t) > 1
    ]


def _title_matches(job_title: str, want: str) -> bool:
    tokens = _title_tokens(want)
    if not tokens:
        return True
    blob = (job_title or "").lower()
    # Require at least half the meaningful tokens (min 1)
    hits = sum(1 for t in tokens if t in blob)
    need = max(1, (len(tokens) + 1) // 2)
    return hits >= need


def _market_hint(location: str) -> str:
    remote = remote_search_market(location)
    return (remote or location or "").lower()


def _careers_from_remoteok(title: str, location: str, *, client: httpx.Client) -> list[dict]:
    try:
        r = client.get("https://remoteok.com/api", headers=HEADERS, timeout=15.0)
    except Exception:
        return []
    if r.status_code != 200:
        return []
    cards = []
    try:
        rows = r.json()
    except Exception:
        return []
    for row in rows:
        if not isinstance(row, dict) or not row.get("id") or not row.get("position"):
            continue
        job_title = str(row.get("position") or "")
        if not _title_matches(job_title, title):
            continue
        loc = str(row.get("location") or "Remote")
        market = _market_hint(location)
        if market and "remote" not in market:
            # Keep remote roles for non-remote markets too — careers ATS often remote-friendly
            pass
        url = str(row.get("url") or row.get("apply_url") or "")
        if url and not url.startswith("http"):
            url = "https://remoteok.com" + url
        if not url:
            continue
        cards.append({
            "job_id": str(row.get("id") or ""),
            "url": url,
            "title": job_title,
            "company": str(row.get("company") or "RemoteOK"),
            "location": loc or location,
            "description": _clean(str(row.get("description") or ""))[:1200],
            "has_easy_apply": False,
            "source": "careers",
            "apply_channel": "external_careers",
            "external_apply_url": url,
        })
        if len(cards) >= 25:
            break
    return cards


def _careers_from_remotive(title: str, location: str, *, client: httpx.Client) -> list[dict]:
    try:
        r = client.get(
            "https://remotive.com/api/remote-jobs",
            params={"category": "software-dev", "limit": 50},
            headers=HEADERS,
            timeout=15.0,
        )
    except Exception:
        return []
    if r.status_code != 200:
        return []
    try:
        jobs = (r.json() or {}).get("jobs") or []
    except Exception:
        return []
    cards = []
    for row in jobs:
        job_title = str(row.get("title") or "")
        if not _title_matches(job_title, title):
            continue
        url = str(row.get("url") or "")
        if not url:
            continue
        cards.append({
            "job_id": str(row.get("id") or ""),
            "url": url,
            "title": job_title,
            "company": str(row.get("company_name") or "Remotive"),
            "location": str(row.get("candidate_required_location") or "Remote"),
            "description": _clean(str(row.get("description") or ""))[:1200],
            "has_easy_apply": False,
            "source": "careers",
            "apply_channel": "external_careers",
            "external_apply_url": url,
        })
        if len(cards) >= 25:
            break
    return cards


def _careers_from_greenhouse(title: str, location: str, *, client: httpx.Client) -> list[dict]:
    cards: list[dict] = []
    market = _market_hint(location)
    for board in GREENHOUSE_BOARDS:
        if len(cards) >= 40:
            break
        try:
            r = client.get(
                f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs",
                headers=HEADERS,
                timeout=10.0,
            )
        except Exception:
            continue
        if r.status_code != 200:
            continue
        try:
            jobs = (r.json() or {}).get("jobs") or []
        except Exception:
            continue
        for job in jobs:
            job_title = str(job.get("title") or "")
            if not _title_matches(job_title, title):
                continue
            loc_name = ""
            locs = job.get("location") or {}
            if isinstance(locs, dict):
                loc_name = str(locs.get("name") or "")
            # Soft location preference: prefer matching market when specified
            if market and "remote" not in market and loc_name:
                low = loc_name.lower()
                if not any(
                    part in low
                    for part in (
                        market,
                        "remote",
                        "worldwide",
                        "anywhere",
                        "saudi",
                        "uae",
                        "dubai",
                        "qatar",
                        "bahrain",
                        "ireland",
                        "europe",
                        "emea",
                    )
                ):
                    # still allow — many GH boards are global
                    pass
            job_id = str(job.get("id") or "")
            url = str(job.get("absolute_url") or "")
            if not url and job_id:
                url = f"https://boards.greenhouse.io/{board}/jobs/{job_id}"
            if not url:
                continue
            cards.append({
                "job_id": job_id,
                "url": url,
                "title": job_title,
                "company": board.replace("-", " ").title(),
                "location": loc_name or location,
                "description": "",
                "has_easy_apply": False,
                "source": "careers",
                "apply_channel": "external_careers",
                "external_apply_url": url,
            })
            if len(cards) >= 40:
                break
    return cards


def search_careers(title: str, location: str, *, client: httpx.Client) -> list[dict]:
    """Company/ATS career openings via public APIs (DDG is unreliable from servers)."""
    seen: set[str] = set()
    out: list[dict] = []
    for producer in (
        _careers_from_greenhouse,
        _careers_from_remotive,
        _careers_from_remoteok,
    ):
        try:
            cards = producer(title, location, client=client)
        except Exception:
            cards = []
        for c in cards:
            url = (c.get("url") or "").split("?")[0]
            if not url or url in seen:
                continue
            seen.add(url)
            out.append(c)
            if len(out) >= 50:
                return out
    return out
