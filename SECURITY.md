# Security Policy

## Supported versions

This project is under active development. Security fixes are applied on the default branch; please pull latest before reporting duplicates.

## What to report

Please report privately if you find issues such as:

- Local API reachable without intended binding / missing auth when exposed beyond localhost
- Path traversal or arbitrary file read/write under `data/`
- Extension message handlers that execute untrusted remote payloads
- Credential or CV leakage into logs, events, or third-party endpoints
- Ways to disable dry-run / kill-switch without user action

## What not to report as a vulnerability

- Job boards blocking scrapers, Cloudflare, or captchas (expected)
- Rate limits / IP bans from aggressive discovery (configure softer limits)
- Model hallucination in generated CV / cover text (user must review)

## How to report

Email the maintainer listed on the GitHub profile / repository, or open a **private** security advisory on GitHub if enabled for this repo.

Include:

1. Impact summary
2. Steps to reproduce (local setup OK)
3. Affected paths / commit if known
4. Whether a fix is already suggested

We aim to acknowledge reports within a few days. Please give us time to patch before public disclosure.

## Hardening tips for operators

- Bind the API to `127.0.0.1` only (`API_HOST=127.0.0.1`)
- Keep `JOBS_DRY_RUN=true` until trusted
- Do not reverse-proxy the API to the public internet without authentication
- Treat `data/`, `.env`, and DB files as sensitive
- Reload the extension after updates so old content scripts cannot run stale command handlers
