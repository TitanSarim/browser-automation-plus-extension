import httpx

URLS = [
    "https://www.indeed.com/rss?q=Software+Engineer&l=Dubai",
    "https://ae.indeed.com/rss?q=Software+Engineer&l=Dubai",
    "https://www.bayt.com/en/uae/jobs/software-engineer-jobs/?page_num=1",
]

H = {
    "User-Agent": "Mozilla/5.0 (compatible; ApplyControl/0.5; +http://127.0.0.1)",
    "Accept": "application/rss+xml, application/xml, text/xml, text/html, */*",
}


def main() -> None:
    with httpx.Client(headers=H, timeout=20, follow_redirects=True) as c:
        for u in URLS:
            try:
                r = c.get(u)
                print(r.status_code, len(r.text), u)
                print("  ", r.text[:180].replace("\n", " "))
            except Exception as e:
                print("FAIL", type(e).__name__, u, str(e)[:100])


if __name__ == "__main__":
    main()
