import httpx

URLS = [
    "https://www.indeed.com/jobs?q=Software+Engineer&l=Dubai",
    "https://ae.indeed.com/jobs?q=Software+Engineer&l=Dubai",
    "https://www.bayt.com/en/uae/jobs/software-engineer-jobs/",
    "https://www.naukrigulf.com/software-engineer-jobs-in-uae",
    "https://html.duckduckgo.com/html/",
]

H = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}


def main() -> None:
    with httpx.Client(headers=H, timeout=25, follow_redirects=True) as c:
        for u in URLS:
            try:
                if "duckduckgo" in u:
                    r = c.post(u, data={"q": "site:indeed.com software engineer dubai"})
                else:
                    r = c.get(u)
                print(r.status_code, len(r.text), u[:80])
                low = r.text.lower()
                print(
                    "  markers:",
                    "jobmap" in low,
                    "jobtitle" in low,
                    "data-jk" in low,
                    "bayt" in low,
                    "naukri" in low,
                    "captcha" in low,
                    "cf-challenge" in low,
                )
            except Exception as e:
                print("FAIL", type(e).__name__, u[:80], str(e)[:100])


if __name__ == "__main__":
    main()
