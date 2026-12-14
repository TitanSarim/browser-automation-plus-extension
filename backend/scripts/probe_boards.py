"""Probe Indeed / Bayt / Naukrigulf discovery adapters."""
from __future__ import annotations

import httpx

from app.jobs.fetcher import HEADERS
from app.jobs.source_search import (
    DDG_HTML,
    _RESULT,
    _real_url,
    search_bayt,
    search_indeed,
    search_naukrigulf,
)

QUERIES = [
    ("indeed", 'site:indeed.com "Software Engineer" "United Arab Emirates" (job OR vacancy)'),
    ("bayt", 'site:bayt.com "Software Engineer" "United Arab Emirates" (job OR vacancy OR hiring)'),
    ("naukrigulf", 'site:naukrigulf.com "Software Engineer" "United Arab Emirates" (job OR vacancy OR hiring)'),
    ("indeed_ae", 'site:ae.indeed.com "Software Engineer" Dubai'),
    ("bayt_jobs", 'site:bayt.com/en/ "software engineer" jobs UAE'),
]


def main() -> None:
    with httpx.Client(headers=HEADERS, timeout=45, follow_redirects=True) as client:
        for name, q in QUERIES:
            r = client.post(DDG_HTML, data={"q": q})
            matches = list(_RESULT.finditer(r.text))
            print(f"=== {name} status={r.status_code} matches={len(matches)} len={len(r.text)}")
            if "result__a" not in r.text:
                print("  NO result__a — html head:", r.text[:400].replace("\n", " "))
            for m in matches[:4]:
                print(" ", _real_url(m.group("url"))[:140])

        print("--- adapters ---")
        title, loc = "Software Engineer", "United Arab Emirates"
        for name, fn in (
            ("indeed", search_indeed),
            ("bayt", search_bayt),
            ("naukrigulf", search_naukrigulf),
        ):
            cards = fn(title, loc, client=client)
            print(name, "cards", len(cards))
            for c in cards[:3]:
                print(" ", (c.get("title") or "")[:70], "|", (c.get("url") or "")[:110])

        # Also try Saudi / Remote markets
        for loc in ("Saudi Arabia", "Remote - United States", "United Arab Emirates"):
            cards = search_indeed("Backend Developer", loc, client=client)
            print(f"indeed[{loc}] -> {len(cards)}")


if __name__ == "__main__":
    main()
