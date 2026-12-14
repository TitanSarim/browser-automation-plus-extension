"""Read a single public job posting before application review."""
from __future__ import annotations

import json
import re
from urllib.parse import urlsplit

import httpx
from bs4 import BeautifulSoup


_DESCRIPTION_SELECTORS = (
    ".show-more-less-html__markup",
    "#jobDescriptionText",
    "#job_card .card-content > h2.h5 + .t-break",
    ".job-desc",
    "[itemprop=description]",
)


def _job_page(url: str) -> tuple[str, bool] | None:
    try:
        page = urlsplit(url)
        if page.scheme != "https" or page.port not in (None, 443) or page.username or page.password:
            return None
    except ValueError:
        return None
    host, path = page.hostname or "", page.path
    if host == "apply.workable.com":
        match = re.fullmatch(r"/([a-zA-Z0-9-]+)/j/([A-Za-z0-9]+)/?(?:apply/?)?", path)
        if match:
            company, code = match.groups()
            return f"https://apply.workable.com/api/v2/accounts/{company}/jobs/{code}", True
    if (host == "linkedin.com" or host.endswith(".linkedin.com")) and re.fullmatch(
        r"/jobs/view/(?:[^/]+-)?\d+/?", path
    ):
        return url, False
    if host in {"bayt.com", "www.bayt.com"} and re.search(r"/jobs/[^/]+-\d{5,}/?$", path):
        return url, False
    if host in {"naukrigulf.com", "www.naukrigulf.com"} and re.search(r"-jid-\d+/?$", path):
        return url, False
    if (host == "indeed.com" or host.endswith(".indeed.com")) and path == "/viewjob":
        return url, False
    return None


def _plain(fragment: str) -> str:
    return BeautifulSoup(fragment, "html.parser").get_text(" ", strip=True)


def _structured_postings(value):
    if isinstance(value, list):
        for item in value:
            yield from _structured_postings(item)
    if isinstance(value, dict):
        kind = value.get("@type", [])
        if kind == "JobPosting" or isinstance(kind, list) and "JobPosting" in kind:
            yield value
        yield from _structured_postings(value.get("@graph"))


def _description(html: str) -> str:
    page = BeautifulSoup(html, "html.parser")
    postings = []
    for script in page.select('script[type="application/ld+json"]'):
        try:
            postings.extend(_structured_postings(json.loads(script.get_text())))
        except ValueError:
            continue
    if len(postings) == 1 and isinstance(postings[0].get("description"), str):
        return _plain(postings[0]["description"])
    for selector in _DESCRIPTION_SELECTORS:
        sections = page.select(selector)
        if len(sections) == 1:
            return sections[0].get_text(" ", strip=True)
    return ""


def read_description(url: str) -> tuple[str, str]:
    page = _job_page(url)
    if not page:
        return "", "unsupported_job_page"
    target, workable = page
    try:
        response = httpx.get(target, timeout=12, follow_redirects=False)
        if response.status_code != 200:
            return "", f"job_page_http_{response.status_code}"
        if workable:
            data = response.json()
            if not isinstance(data, dict) or not isinstance(data.get("description"), str):
                return "", "job_description_missing"
            sections = (data.get(name) for name in ("description", "requirements", "benefits"))
            description = "\n\n".join(_plain(section) for section in sections if isinstance(section, str))
        else:
            description = _description(response.text)
    except (httpx.HTTPError, ValueError):
        return "", "job_page_unavailable"
    return (description, "") if len(description) >= 100 else ("", "job_description_missing")
