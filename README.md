# Apply Control

[![GitHub](https://img.shields.io/badge/GitHub-TitanSarim%2Fbrowser--automation--plus--extension-181717?logo=github)](https://github.com/TitanSarim/browser-automation-plus-extension)

**Local-first job discovery and application assistant** — discover roles from LinkedIn, Indeed, Bayt, and Naukrigulf, match them to your profile with a local LLM, generate tailored CVs / cover letters, and drive applications through your own logged-in Chrome session.

> Browser automation uses a **Chrome MV3 extension (DOM only)** — no Selenium, Playwright, or desktop input simulation.

---

## Why this exists

Most “auto-apply” tools ship your résumé and credentials to a SaaS. Apply Control keeps inference and your documents on your machine (Ollama + optional Chroma RAG), while the extension acts only in tabs you already use.

| You control | The tool helps with |
|---|---|
| Chrome login sessions | Multi-board discovery (Indeed / LinkedIn / Bayt / Naukrigulf / Google SERP) |
| Dry-run vs live submit | Country / location filtering (e.g. KSA-only) |
| Daily apply caps | CV matching, cover text, form fill via local models |
| Which sources & titles | Queue, review, discard, and apply history |

---

## Architecture

```text
┌─────────────────┐     HTTP      ┌──────────────────────┐
│  React dashboard │ ◄──────────► │  FastAPI backend     │
│  (Vite :5173)    │              │  (:8030)             │
└─────────────────┘              │  • Jobs / scheduler   │
                                 │  • Agent command queue│
                                 │  • Ollama + RAG       │
                                 └──────────▲───────────┘
                                            │ poll / ack
                                 ┌──────────┴───────────┐
                                 │ Chrome extension     │
                                 │ Apply Control Agent  │
                                 │ (content scripts)    │
                                 └──────────────────────┘
```

| Piece | Path | Role |
|---|---|---|
| Backend | `backend/` | FastAPI, SQLModel, discovery, apply queue, artifacts |
| Frontend | `frontend/` | Jobs, profile, agent status, knowledge / RAG UI |
| Extension | `extension/` | Navigate, scrape boards, SmartApply / Easy Apply DOM flows |
| Data | `data/` (gitignored) | CVs, uploads, Chroma, local SQLite if configured |

---

## Features

- **Multi-source discovery** — Indeed (incl. regional hosts like `sa.indeed.com`), LinkedIn (guest API + logged-in scrape), Bayt, Naukrigulf, LinkedIn Google SERP / recruiter posts
- **Geo filtering** — hard country gate so a KSA-only config does not keep Dubai / UAE leakage
- **Local LLM** — Ollama (`qwen3:8b` by default) for matching, answers, and stall diagnosis
- **RAG** — Chroma-backed knowledge over your materials (`/api/rag/*`)
- **Artifact pipeline** — role-matched CV PDF + cover letter; Gulf LaTeX template when relevant
- **Safe apply path** — dry-run mode, daily caps, kill switch, needs-review handoff for captchas / CF / unsupported ATS
- **Durable memory** — applied / discarded jobs remembered across “clear” so the same posting is not re-fetched forever

---

## Requirements

- **OS:** Windows, macOS, or Linux (developed primarily on Windows)
- **Python** 3.11+ (3.12 recommended)
- **Node.js** 20+
- **Google Chrome** (or Chromium) for the extension
- **[Ollama](https://ollama.com/)** with a chat model + embedding model, e.g.:

```bash
ollama pull qwen3:8b
ollama pull nomic-embed-text
```

- **Database:** SQLite (simple) or PostgreSQL

Optional: Google Custom Search API key + CSE ID for better web discovery; SMTP / Telegram for notifications.

---

## Quick start

### 1. Clone and configure

```bash
git clone https://github.com/TitanSarim/browser-automation-plus-extension.git
cd browser-automation-plus-extension
cp .env.example .env
```

Minimal `.env` for local SQLite:

```env
DATABASE_URL=sqlite:///./data/jam.db
OLLAMA_HOST=http://127.0.0.1:11434
OLLAMA_MODEL=qwen3:8b
EMBEDDING_MODEL=nomic-embed-text
JOBS_DRY_RUN=true
API_HOST=127.0.0.1
API_PORT=8030
CORS_ORIGINS=http://127.0.0.1:5173,http://localhost:5173
```

Keep **`JOBS_DRY_RUN=true`** until you have watched a full dry run and trust the fills.

### 2. Backend

```bash
cd backend
python -m venv .venv

# Windows
.\.venv\Scripts\activate
# macOS / Linux
# source .venv/bin/activate

pip install -r requirements.txt
python run.py
# safer first boot:
# python run.py --paused --dry-run
```

- API: http://127.0.0.1:8030  
- OpenAPI docs: http://127.0.0.1:8030/docs  
- Health: http://127.0.0.1:8030/api/health  

### 3. Frontend

```bash
cd frontend
npm install
npm run dev
```

UI: http://127.0.0.1:5173  

### 4. Chrome extension

1. Open `chrome://extensions`
2. Enable **Developer mode**
3. **Load unpacked** → select the `extension/` folder
4. Pin **Apply Control Agent**
5. Keep the API on `:8030`, then open LinkedIn / Indeed — the Agent page should show heartbeats

After pulling updates, **Reload** the extension and refresh job tabs (current extension version: **0.6.1**).

---

## Typical workflow

1. Fill **Profile** (experience, preferences, CV uploads).
2. Set **titles**, **countries** (e.g. Saudi Arabia only), and **sources**.
3. Click **Discover** (force burst across selected sources).
4. Review the backlog — discard mismatches; prepare artifacts.
5. With dry-run on, let the agent fill forms without submitting.
6. When ready, set `JOBS_DRY_RUN=false` (or disable dry-run in UI) and keep daily caps conservative.

Job states roughly follow:

`new → prepared → queued → applying → applied | dry_run_ready | needs_review | skipped`

---

## Configuration reference

See [`.env.example`](./.env.example) for the full list. Important knobs:

| Variable | Purpose |
|---|---|
| `JOBS_DRY_RUN` | Stop before final submit |
| `DAILY_APPLY_CAP` | Hard daily application limit |
| `JOBS_CYCLE_MINUTES` | Scheduler cadence |
| `OLLAMA_MODEL` | Local chat model |
| `GOOGLE_API_KEY` / `GOOGLE_CSE_ID` | Optional CSE for web search |
| `TELEGRAM_*` / `SMTP_*` | Optional alerts / recruiter email |

Dashboard kill switch / pause stops the agent from claiming browser commands.

---

## Development

```bash
# Backend unit tests
cd backend
python -m unittest discover -s tests -v

# Extension tests
cd extension
node --test tests/*.cjs

# Frontend build
cd frontend
npm run build
```

Useful scripts (under `backend/scripts/` when present): smoke PDF artifacts, CV compaction helpers.

Internal notes: [`FIX_PLAN.md`](./FIX_PLAN.md) (active repair notes), [`PLAN.md`](./PLAN.md) (historical phases).

---

## Project layout

```text
├── backend/           # FastAPI app, jobs, agent queue, templates
├── frontend/          # React + Vite dashboard
├── extension/         # Chrome MV3 “Apply Control Agent”
├── data/              # Runtime data (gitignored)
├── .env.example       # Safe defaults template
├── CONTRIBUTING.md
├── SECURITY.md
└── LICENSE
```

---

## Responsible use

- Respect each site’s **Terms of Service** and robots / rate limits. This project is for **personal, supervised** use of accounts you own.
- Prefer **dry-run**, low daily caps, and human review of generated text before live submit.
- Captchas, Cloudflare checks, login walls, and unsupported ATS flows are intentional stop points — pass them yourself; do not try to bypass security checks.
- Do not use this to spam recruiters or mass-apply with fabricated claims. Local models can embellish; **you** are responsible for accuracy.

---

## Privacy

- Résumés, profile data, and vectors live under `data/` and your database — **never commit** `.env`, CVs, or DB files.
- The extension talks to `127.0.0.1:8030` by default; do not expose the API to the public internet without auth.
- Optional Telegram / SMTP only send what you configure.

---

## Roadmap ideas (contributions welcome)

- Stronger ATS adapters (Greenhouse / Lever / Workday) with explicit allowlists
- Better LinkedIn rate-limit / 429 backoff UX
- Packaged one-click dev bootstrap (Docker Compose for API + Postgres)
- macOS / Linux extension install docs and CI matrix
- Pluggable LLM backends beyond Ollama

See [CONTRIBUTING.md](./CONTRIBUTING.md).

---

## License

MIT — see [LICENSE](./LICENSE).

---

## Disclaimer

Apply Control is provided **as-is**, without warranty. Job platforms change frequently; scrapers and apply flows can break overnight. Use at your own risk and keep a human in the loop for every live application.
