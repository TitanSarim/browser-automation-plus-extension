"""Public web search helpers (Google CSE → Bing → DuckDuckGo)."""
from __future__ import annotations

import html
import re
from urllib.parse import parse_qs, quote_plus, unquote, urlparse

import httpx

from ..config import GOOGLE_API_KEY, GOOGLE_CSE_ID

GOOGLE_CSE = "https://www.googleapis.com/customsearch/v1"
DDG_HTML = "https://html.duckduckgo.com/html/"
BING_HTML = "https://www.bing.com/search"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

_DDG_RESULT = re.compile(
    r'result__a"[^>]*href="(?P<url>[^"]+)".*?>(?P<title>.*?)</a>.*?'
    r'result__snippet[^>]*>(?P<snippet>.*?)</',
    re.S,
)
_BING_RESULT = re.compile(
    r'<li class="b_algo".*?<h2[^>]*>\s*<a[^>]+href="(?P<url>[^"]+)"[^>]*>(?P<title>.*?)</a>'
    r'.*?(?:<p>|b_caption).*?>(?P<snippet>.*?)</(?:p|div)>',
    re.S | re.I,
)


def google_available() -> bool:
    return bool(GOOGLE_API_KEY and GOOGLE_CSE_ID)


def _clean(value: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", value or ""))).strip()


def _real_url(value: str) -> str:
    value = html.unescape(value or "")
    if "uddg=" in value:
        query = parse_qs(urlparse(value if value.startswith("http") else "https:" + value).query)
        return unquote(query.get("uddg", [value])[0])
    # Bing wraps through bing.com/ck/a?...&u=a1<base64>
    if "bing.com/ck/" in value and ("u=a1" in value or "u=a1" in html.unescape(value)):
        try:
            q = parse_qs(urlparse(value).query)
            raw = unquote(q.get("u", [""])[0])
            if raw.startswith("a1"):
                import base64

                payload = raw[2:]
                pad = "=" * (-len(payload) % 4)
                decoded = base64.urlsafe_b64decode(payload + pad).decode("utf-8", "ignore")
                if decoded.startswith("http"):
                    return decoded
        except Exception:  # noqa: BLE001
            pass
    return value


def search_google(query: str, *, client: httpx.Client, num: int = 10, days: int | None = 7) -> list[dict]:
    if not google_available():
        return []
    params: dict = {"key": GOOGLE_API_KEY, "cx": GOOGLE_CSE_ID, "q": query, "num": min(num, 10)}
    if days:
        params["dateRestrict"] = f"d{int(days)}"
    try:
        r = client.get(GOOGLE_CSE, params=params, timeout=20.0)
    except Exception:
        return []
    if r.status_code != 200:
        return []
    out = []
    for item in r.json().get("items") or []:
        out.append(
            {
                "title": _clean(item.get("title") or ""),
                "url": item.get("link") or "",
                "snippet": _clean(item.get("snippet") or ""),
                "provider": "google",
            }
        )
    return out


def search_bing(query: str, *, client: httpx.Client, days: int | None = 7) -> list[dict]:
    # ez1=day ez2=week ez3=month
    freshness = "ez1" if days and days <= 1 else ("ez2" if days and days <= 7 else "ez3")
    params = {
        "q": query,
        "setlang": "en",
        "count": "20",
        "filters": f'ex1:"{freshness}"',
    }
    try:
        r = client.get(BING_HTML, params=params, headers=HEADERS, timeout=20.0)
    except Exception:
        return []
    if r.status_code != 200:
        return []
    out = []
    for m in _BING_RESULT.finditer(r.text):
        url = _real_url(m.group("url"))
        title = _clean(m.group("title"))
        snippet = _clean(m.group("snippet"))
        if not url.startswith("http"):
            continue
        out.append({"title": title, "url": url, "snippet": snippet, "provider": "bing"})
    # Fallback simpler anchor scrape if regex misses redesigned markup
    if not out:
        for m in re.finditer(r'<h2[^>]*>\s*<a[^>]+href="(https?://[^"]+)"[^>]*>(.*?)</a>', r.text, re.S | re.I):
            url = _real_url(m.group(1))
            title = _clean(m.group(2))
            if "bing.com" in url or "microsoft.com" in url:
                continue
            out.append({"title": title, "url": url, "snippet": "", "provider": "bing"})
            if len(out) >= 20:
                break
    return out


def search_ddg(query: str, *, client: httpx.Client) -> list[dict]:
    try:
        r = client.post(DDG_HTML, data={"q": query}, headers=HEADERS, timeout=10.0)
    except Exception:
        return []
    if r.status_code != 200:
        return []
    out = []
    for m in _DDG_RESULT.finditer(r.text):
        out.append(
            {
                "title": _clean(m.group("title")),
                "url": _real_url(m.group("url")),
                "snippet": _clean(m.group("snippet")),
                "provider": "duckduckgo",
            }
        )
    return out


def _query_site_token(query: str) -> str | None:
    m = re.search(r"site:([^\s]+)", query or "", re.I)
    if not m:
        return None
    return m.group(1).strip().strip('"').lower()


def _hits_match_site(hits: list[dict], site: str | None) -> list[dict]:
    if not site:
        return hits
    needle = site.split("/")[0]
    kept = [h for h in hits if needle in (h.get("url") or "").lower()]
    return kept


def search_web(query: str, *, client: httpx.Client, days: int | None = 7, num: int = 10) -> list[dict]:
    """Prefer Google CSE, then Bing, then DDG.

    When the query uses site:, discard provider results that ignore the site
    filter (Bing consent/junk pages are a common false positive).
    """
    site = _query_site_token(query)
    hits = _hits_match_site(search_google(query, client=client, num=num, days=days), site)
    if hits:
        return hits
    hits = _hits_match_site(search_bing(query, client=client, days=days), site)
    if hits:
        return hits
    return _hits_match_site(search_ddg(query, client=client), site)


def build_site_query(site: str, title: str, location: str, *, extras: str = "") -> str:
    remote = ""
    loc = (location or "").strip()
    title = (title or "").strip() or "Software Engineer"
    if loc.lower().startswith("remote"):
        remote = ' "remote"'
    bits = [f"site:{site}", f'"{title}"']
    if loc:
        bits.append(f'"{loc}"')
    if remote:
        bits.append(remote.strip())
    if extras:
        bits.append(extras)
    return " ".join(bits)
