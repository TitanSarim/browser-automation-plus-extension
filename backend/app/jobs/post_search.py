"""Discover LinkedIn Jobs via site: search + recruiter posts (not Jobs board).

Many recruiters never open a LinkedIn Job — they post in the feed:
  "we're hiring a Software Engineer — send CV to hr@…"
Those posts are indexed by Google/Bing, so we search:
  site:linkedin.com/jobs "Software Engineer" "Saudi Arabia"
  site:linkedin.com/posts "Software Engineer" hiring …
"""
from __future__ import annotations

import re
from urllib.parse import quote_plus

import httpx

from . import helpers, web_search

_JOB_VIEW = re.compile(r"linkedin\.com/jobs/view/(\d+)", re.I)
_JOB_COLLECTION = re.compile(r"linkedin\.com/jobs/", re.I)
_POST_URL = re.compile(r"linkedin\.com/(posts|feed/update|pulse)/", re.I)


def _company_from_title(title: str) -> tuple[str, str]:
    cleaned = re.sub(r"\s*[|–-]\s*LinkedIn.*$", "", title or "", flags=re.I).strip()
    parts = re.split(r"\s+[|–-]\s+", cleaned)
    if len(parts) >= 2:
        return parts[0].strip()[:160], parts[-1].strip()[:120]
    return cleaned[:160], "LinkedIn"


def search_linkedin_jobs_google(
    title: str,
    location: str,
    *,
    client: httpx.Client,
    days: int = 7,
) -> list[dict]:
    """Latest LinkedIn job listings via site:linkedin.com/jobs …"""
    market = helpers.remote_search_market(location) or location
    query = (
        f'site:linkedin.com/jobs/view "{title}" "{market}" '
        f'(hiring OR "job" OR vacancy OR "easy apply")'
    )
    hits = web_search.search_web(query, client=client, days=days, num=10)
    cards = []
    seen: set[str] = set()
    for hit in hits:
        url = hit.get("url") or ""
        m = _JOB_VIEW.search(url)
        if not m:
            # Accept collection URLs only if snippet looks like a role
            if not _JOB_COLLECTION.search(url):
                continue
            job_id = ""
        else:
            job_id = m.group(1)
            url = f"https://www.linkedin.com/jobs/view/{job_id}"
        if url in seen:
            continue
        seen.add(url)
        raw_title = hit.get("title") or title
        parsed_title, company = _company_from_title(raw_title)
        if len(parsed_title) < 4:
            parsed_title = title
        snippet = hit.get("snippet") or ""
        # Geo is enforced at persist time from snippet/title when available.
        cards.append(
            {
                "job_id": job_id,
                "url": url,
                "title": parsed_title,
                "company": company,
                "location": location,
                "description": snippet,
                "has_easy_apply": True,
                "source": "li_google",
                "apply_channel": "linkedin_easy",
                "recruiter_email": helpers.extract_email(f"{snippet} {raw_title}"),
            }
        )
    return cards


def search_recruiter_posts(
    title: str,
    location: str,
    *,
    client: httpx.Client,
    require_email: bool = False,
    days: int = 14,
) -> list[dict]:
    """Recruiter hiring posts on LinkedIn (feed), not formal Jobs listings."""
    market = helpers.remote_search_market(location) or location
    query = (
        f'site:linkedin.com/posts "{title}" "{market}" '
        f'("we are hiring" OR "we\'re hiring" OR hiring OR vacancy OR "job opening" '
        f'OR "looking for" OR "open role") '
        f'("send CV" OR "send resume" OR "apply at" OR "DM me" OR email OR @ OR "apply now")'
    )
    hits = web_search.search_web(query, client=client, days=days, num=10)
    cards = []
    seen: set[str] = set()
    for hit in hits:
        url = (hit.get("url") or "").split("?")[0]
        if not url or url in seen:
            continue
        if "linkedin.com" not in url:
            continue
        # Prefer real posts; allow /feed/update/ too
        if not (_POST_URL.search(url) or "/posts/" in url or "/feed/update/" in url):
            # Some CSE results wrap activity URNs under /in/…/recent-activity/
            if "/jobs/" in url:
                continue
        seen.add(url)
        raw_title = hit.get("title") or f"Hiring: {title}"
        snippet = hit.get("snippet") or ""
        email = helpers.extract_email(f"{snippet} {raw_title}")
        if require_email and not email:
            continue
        parsed_title, company = _company_from_title(raw_title)
        if len(parsed_title) < 6:
            parsed_title = f"{title} (recruiter post)"
        cards.append(
            {
                "job_id": "",
                "url": url,
                "title": parsed_title[:160],
                "company": company if company != "LinkedIn" else "Recruiter post",
                "location": location,
                "description": snippet,
                "has_easy_apply": False,
                "source": "li_posts",
                "apply_channel": "linkedin_post",
                "recruiter_email": email,
                "external_apply_url": url,
            }
        )
    return cards


def linkedin_content_search_url(title: str, location: str = "") -> str:
    """Logged-in LinkedIn content search URL for the extension to scrape."""
    keywords = f'"{title}" hiring'
    if location and not str(location).lower().startswith("remote"):
        keywords = f"{keywords} {location}"
    return (
        "https://www.linkedin.com/search/results/content/?"
        f"keywords={quote_plus(keywords)}&origin=GLOBAL_SEARCH_HEADER&sortBy=%22date_posted%22"
    )


def linkedin_jobs_search_url(title: str, location: str) -> str:
    market = helpers.remote_search_market(location) or location
    return (
        "https://www.linkedin.com/jobs/search/?"
        f"keywords={quote_plus(title)}&location={quote_plus(market)}&sortBy=DD&f_TPR=r604800"
    )


def google_linkedin_jobs_url(title: str, location: str, *, days: int = 7) -> str:
    """Google SERP the extension opens: site:linkedin.com/jobs/view … (past week)."""
    market = helpers.remote_search_market(location) or location
    q = f'site:linkedin.com/jobs/view "{title}" "{market}"'
    tbs = "qdr:d" if days <= 1 else ("qdr:w" if days <= 7 else "qdr:m")
    return f"https://www.google.com/search?q={quote_plus(q)}&hl=en&tbs={tbs}&num=20"


def google_linkedin_posts_url(title: str, location: str, *, days: int = 14) -> str:
    """Google SERP for recruiter posts: site:linkedin.com/posts …"""
    market = helpers.remote_search_market(location) or location
    q = (
        f'site:linkedin.com/posts "{title}" "{market}" '
        f'("we are hiring" OR "we\'re hiring" OR hiring OR "looking for") '
        f'("send CV" OR "send resume" OR "DM me" OR email OR apply)'
    )
    tbs = "qdr:w" if days <= 7 else "qdr:m"
    return f"https://www.google.com/search?q={quote_plus(q)}&hl=en&tbs={tbs}&num=20"


def google_indeed_jobs_url(title: str, location: str, *, days: int = 14) -> str:
    """Google SERP for Indeed jobs — used when sa.indeed.com Cloudflare blocks DOM scrape."""
    from .source_search import _LOC

    row = _LOC.get(location) or {}
    host = row.get("indeed_host") or "www.indeed.com"
    market = row.get("indeed") or helpers.remote_search_market(location) or location
    # Prefer regional host + viewjob so Google returns posting URLs with jk=,
    # not Indeed search landing pages or Google chrome links.
    q = f'site:{host}/viewjob "{title}" "{market}"'
    tbs = "qdr:w" if days <= 7 else "qdr:m"
    return f"https://www.google.com/search?q={quote_plus(q)}&hl=en&tbs={tbs}&num=20"
