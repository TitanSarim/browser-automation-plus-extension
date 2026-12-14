"""Probe LinkedIn Google/Bing site: search + recruiter posts."""
from __future__ import annotations

import httpx

from app.jobs import post_search, web_search
from app.jobs.discovery import fetch_jobs
from app.jobs.fetcher import HEADERS


def main() -> None:
    with httpx.Client(headers=HEADERS, timeout=25, follow_redirects=True) as c:
        q = 'site:linkedin.com/jobs/view "Software Engineer" "United Arab Emirates"'
        hits = web_search.search_web(q, client=c, days=7)
        print("web hits", len(hits), hits[0] if hits else None)
        cards = post_search.search_linkedin_jobs_google(
            "Software Engineer", "United Arab Emirates", client=c
        )
        print("li_google cards", len(cards))
        for x in cards[:3]:
            print(" ", (x.get("title") or "")[:70], (x.get("url") or "")[:90])
        posts = post_search.search_recruiter_posts(
            "Software Engineer",
            "United Arab Emirates",
            client=c,
            require_email=False,
        )
        print("li_posts cards", len(posts))
        for x in posts[:3]:
            print(
                " ",
                (x.get("title") or "")[:70],
                "|",
                x.get("recruiter_email"),
                "|",
                (x.get("url") or "")[:90],
            )

    print("--- fetch ---")
    print(fetch_jobs(phases=["li_google", "li_posts"]))


if __name__ == "__main__":
    main()
