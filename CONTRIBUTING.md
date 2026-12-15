# Contributing to Apply Control

Thanks for helping improve a local-first job application tool. Short PRs with a clear problem statement are easiest to review.

## Before you start

1. Search existing issues / PRs for duplicates.
2. For larger changes (new boards, auth, remote API exposure), open an issue first.
3. Never commit secrets, résumés, `.env`, or database files.

## Dev setup

Follow the [Quick start](./README.md#quick-start) in the README. Use:

```bash
python run.py --paused --dry-run
```

until your change is validated against a dry run.

### Extension changes

- Bump `extension/manifest.json` version when behavior changes.
- Keep content-script `VERSION` strings in sync with the background poller version query when relevant.
- After editing, **Reload** the unpacked extension and refresh target tabs.

## Coding guidelines

- **Backend:** prefer small, typed helpers; keep discovery geo filters strict; do not weaken dry-run / kill-switch / daily caps.
- **Extension:** DOM-only; no webdriver; treat captchas / Cloudflare / login walls as `needs_review`, not something to bypass.
- **Frontend:** match existing layout patterns; avoid drive-by refactors.
- Do not add telemetry that phones home personal job data.

## Tests

```bash
# Backend
cd backend && python -m unittest discover -s tests -v

# Extension
cd extension && node --test tests/*.cjs

# Frontend typecheck/build
cd frontend && npm run build
```

Add or update tests when you change board scrapers, URL normalization, or apply gates.

## Pull requests

- One concern per PR when possible.
- Describe **what** changed and **how you verified** (dry-run board, unit test, screenshot optional).
- Call out ToS / rate-limit risk if you touch scraping aggressiveness.
- Update README or `.env.example` when you add user-facing config.

## Reporting security issues

Please do **not** open a public issue for vulnerabilities that could exfiltrate CVs or take over the local agent API. See [SECURITY.md](./SECURITY.md).
