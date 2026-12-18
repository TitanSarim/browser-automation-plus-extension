"""Pure helpers: URL normalize, fingerprints, title relevance, remote markets."""
from __future__ import annotations

import hashlib
import json
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_EMAIL_BLOCKLIST = (
    "noreply",
    "no-reply",
    "donotreply",
    "linkedin.com",
    "example.com",
    "sentry",
    "@sentry",
)


def extract_email(text: str) -> str | None:
    """Return the first plausible recruiter email found in text, or None."""
    for m in EMAIL_RE.findall(text or ""):
        low = m.lower()
        if any(b in low for b in _EMAIL_BLOCKLIST):
            continue
        return m
    return None


TECH_TOKENS = {
    "developer", "java", "node", "nodejs", "node.js", "backend",
    "back-end", "back end", "frontend", "front-end", "full stack", "fullstack",
    "full-stack", "software", "programmer", ".net", "dotnet", "dot net",
    "c#", "c sharp", "csharp", "asp.net", "aspnet", "python", "react",
    "angular", "vue", "spring", "microservice", "sde", "tech lead",
    "golang", "go lang", "go developer", "rust", "php", "typescript", "javascript", "android", "ios",
    "data engineer", "ml engineer", "ai engineer", "platform engineer",
    "cloud engineer", "integration engineer", "solutions architect",
    "elt", "etl", "forward deployed",
}

NONTECH_TOKENS = {
    "account", "payable", "receivable", "human resource", " hr ", "recruit",
    "housekeep", "hospitality", "restaurant", "chef", "sales", "marketing",
    "nurse", "driver", "cashier", "waiter", "civil", "mechanical", "electrical",
}

HARD_EXCLUDED = (re.compile(r"(?i)(?:^|\W)dev\s*ops(?:\W|$)"),)

REMOTE_MARKETS = {
    "Remote - Europe": "Europe",
    "Remote - United Kingdom": "United Kingdom",
    "Remote - Australia": "Australia",
    "Remote - Canada": "Canada",
    "Remote - United States": "United States",
    "Remote": "Worldwide",
}

# Aliases used to enforce "selected countries only" on ingest.
COUNTRY_ALIASES: dict[str, tuple[str, ...]] = {
    "Saudi Arabia": (
        "saudi arabia",
        "saudi",
        "ksa",
        "riyadh",
        "jeddah",
        "dammam",
        "khobar",
        "al khobar",
        "dhahran",
        "neom",
        "makkah",
        "mecca",
        "madinah",
        "medina",
        "jubail",
        "yanbu",
        "tabuk",
        "abha",
        "eastern province",
        "riyadh region",
        "kingdom of saudi",
        "sa.indeed.com",
    ),
    "United Arab Emirates": (
        "united arab emirates",
        "u.a.e",
        "uae",
        "dubai",
        "abu dhabi",
        "sharjah",
        "ajman",
        "ras al",
        "fujairah",
        "umm al",
        "ae.indeed.com",
    ),
    "Qatar": ("qatar", "doha", "lusail", "qa.indeed.com"),
    "Bahrain": ("bahrain", "manama", "riffa", "muharraq", "bh.indeed.com"),
    "Ireland": ("ireland", "dublin", "cork", "ie.indeed.com"),
    "United Kingdom": ("united kingdom", "uk", "london", "manchester", "uk.indeed.com"),
    "United States": ("united states", "usa", "u.s.", "new york", "california", "texas"),
    "Canada": ("canada", "toronto", "vancouver", "montreal"),
    "Australia": ("australia", "sydney", "melbourne"),
}


def location_matches_country(
    *,
    location: str = "",
    country: str = "",
    url: str = "",
    target_country: str = "",
) -> bool:
    """Return True when a job belongs to the searched/configured country.

    Rejects cross-Gulf leakage (e.g. Dubai results when target is Saudi Arabia).
    Important: callers must pass only the *job's* location/country into
    location/country — never the search country's label (that pollutes the blob).
    """
    target = (target_country or "").strip() or (country or "").strip()
    if not target:
        return True
    if target.startswith("Remote"):
        return True

    loc = (location or "").strip().lower()
    ctry = (country or "").strip().lower()
    url_l = (url or "").strip().lower()
    aliases = COUNTRY_ALIASES.get(target) or (target.lower(),)

    def _hits(alias_list: tuple[str, ...] | list[str], text: str) -> bool:
        return any(a in text for a in alias_list)

    # Bare "Remote" / "Worldwide" is not a country signal — trust the search country.
    if loc in {"remote", "worldwide", "global", "anywhere"} and not ctry:
        loc = ""

    # Foreign Indeed/board host always wins over ambiguous location text.
    for other, other_aliases in COUNTRY_ALIASES.items():
        if other == target:
            continue
        host_aliases = tuple(a for a in other_aliases if "indeed.com" in a)
        if host_aliases and _hits(host_aliases, url_l):
            return False

    # URL path signals (e.g. naukrigulf …-jobs-in-dubai…) beat a search-country label
    # that scrapers stamp onto every card.
    url_foreign = False
    url_target = _hits(aliases, url_l)
    for other, other_aliases in COUNTRY_ALIASES.items():
        if other == target:
            continue
        # Ignore very short aliases in URLs (avoid "uk" false positives).
        url_aliases = tuple(a for a in other_aliases if len(a) >= 4)
        if url_aliases and _hits(url_aliases, url_l):
            url_foreign = True
            break
    if url_foreign and not url_target:
        return False

    # Explicit foreign market tokens in location/country with no target tokens → reject.
    loc_country_blob = f"{loc} {ctry}".strip()
    for other, other_aliases in COUNTRY_ALIASES.items():
        if other == target:
            continue
        if _hits(other_aliases, loc_country_blob) and not _hits(aliases, loc_country_blob):
            return False

    # If location text exists, require a target alias hit (empty location trusts search).
    if loc:
        if _hits(aliases, loc_country_blob):
            return True
        # Allow sa.indeed.com URL to confirm KSA when location text is noisy but not foreign.
        return _hits(aliases, url_l)

    # URL-only geo signal (e.g. ae.indeed.com with blank location).
    if any(_hits(oa, url_l) for oa in COUNTRY_ALIASES.values()):
        return _hits(aliases, url_l)

    return True


def loads(raw: str | None, default=None):
    if default is None:
        default = []
    if not raw:
        return default
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return default


def remote_search_market(location: str) -> str | None:
    return REMOTE_MARKETS.get(location)


def linkedin_job_id_from_url(url: str) -> str:
    """Extract numeric job id from LinkedIn view URLs (slug-id or bare id)."""
    if not url:
        return ""
    m = re.search(r"/jobs/view/(?:[^/?#]*-)?(\d{6,})", url, re.I)
    if m:
        return m.group(1)
    m = re.search(r"[?&]currentJobId=(\d{6,})", url, re.I)
    return m.group(1) if m else ""


def normalize_job_url(url: str) -> str:
    if not url:
        return ""
    parts = urlsplit(url.strip())
    host = parts.netloc.lower()
    path = re.sub(r"/+$", "", parts.path)
    # LinkedIn job view → canonical www + numeric id (ignore locale host / slug / tracking).
    li_id = linkedin_job_id_from_url(url)
    if li_id and "linkedin.com" in host:
        return f"https://www.linkedin.com/jobs/view/{li_id}"
    # Indeed jk= is the real identity.
    if "indeed.com" in host:
        qmap = dict(parse_qsl(parts.query, keep_blank_values=True))
        jk = qmap.get("jk") or ""
        if jk:
            # Keep regional host but stable path/query
            return urlunsplit((parts.scheme, host, "/viewjob", urlencode({"jk": jk}), ""))
    # drop tracking query params
    q = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if not k.lower().startswith("trk")
        and k.lower() not in {"refid", "trackingid", "lipi", "lici"}
    ]
    return urlunsplit((parts.scheme, host, path, urlencode(q), ""))


def title_company_key(title: str, company: str) -> str:
    """Stable identity ignoring location / URL churn across boards."""
    t = re.sub(r"\s+", " ", (title or "").strip().lower())
    c = re.sub(r"\s+", " ", (company or "").strip().lower())
    # Drop common LinkedIn suffix noise
    t = re.sub(r"\s*\(.*?nationals? only.*?\)\s*", " ", t, flags=re.I).strip()
    c = re.sub(
        r"\b(l\.?l\.?c\.?|ltd\.?|limited|inc\.?|corp\.?|co\.?|gmbh|pvt\.?|private|group|technologies|technology|tech)\b\.?",
        " ",
        c,
        flags=re.I,
    )
    c = re.sub(r"\s+", " ", c).strip(" ,.-")
    return f"{t}|{c}"


def job_fingerprint(title: str, company: str, location: str = "") -> str:
    # Prefer title+company so the same role is not re-ingested when location text changes.
    key = title_company_key(title, company)
    if not key.strip("|"):
        key = f"{(title or '').strip().lower()}|{(location or '').strip().lower()}"
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:20]


def role_family(title: str) -> str:
    t = (title or "").lower()
    if any(x in t for x in (".net", "c#", "csharp", "asp.net")):
        return "dotnet"
    if any(x in t for x in ("frontend", "front-end", "react", "angular", "vue")):
        return "frontend"
    if any(x in t for x in ("backend", "back-end", "api", "java", "python", "node", "golang", "go lang", "go developer", "rust")):
        return "backend"
    if any(x in t for x in ("full stack", "fullstack", "full-stack")):
        return "fullstack"
    if "ai" in t or "machine learning" in t or "ml " in t:
        return "ai"
    if "architect" in t:
        return "architect"
    return "software_engineering"


def match_cv_role(title: str, cv_roles: list[str]) -> str | None:
    if not cv_roles:
        return None
    t = (title or "").lower()
    for role in cv_roles:
        if role and role.lower() in t:
            return role
    # family fallback
    family = role_family(title)
    for role in cv_roles:
        if role_family(role) == family:
            return role
    return cv_roles[0] if cv_roles else None


def artifact_cache_key(title: str, description: str, skills: str) -> str:
    raw = f"{role_family(title)}|{(skills or '').lower()}|{len(description or '')}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:24]


def is_remote_job(job) -> bool:
    blob = f"{getattr(job, 'country', '')} {getattr(job, 'location', '')} {getattr(job, 'title', '')}".lower()
    return "remote" in blob


def is_blocked_title(title: str, extra_excludes: list[str] | None = None) -> bool:
    """Hard blocks only (DevOps + configured excludes)."""
    t = f" {(title or '').lower()} "
    if any(p.search(title or "") for p in HARD_EXCLUDED):
        return True
    for ex in extra_excludes or []:
        if ex.strip() and ex.strip().lower() in t:
            return True
    return False


def is_relevant_title(title: str, extra_excludes: list[str] | None = None) -> bool:
    t = f" {(title or '').lower()} "
    if is_blocked_title(title, extra_excludes):
        return False
    if any(tok in t for tok in NONTECH_TOKENS) and not any(tok in t for tok in TECH_TOKENS):
        return False
    arabic_tech = ("مطور", "مبرمج", "برمجيات", "فول ستاك", "فولستاك", "خلفية", "واجهة")
    return (
        any(tok in t for tok in TECH_TOKENS)
        or "engineer" in t
        or "developer" in t
        or any(tok in (title or "") for tok in arabic_tech)
    )
