# Job Automation Browser Model — Plan & Checklist

> Historical roadmap. Current repair findings and priorities are in FIX_PLAN.md; current operation and model selection are documented in README.md.

Focus: **Job module first**. Post and Marketing modules are deferred.

Local model: `mimo-v2.6:9b-q4_K_M` via Ollama.

Reference project: `E:\linkedin-automation`  
Reference env (secrets, do not commit): `.env.reference.local`

---

## Goals

1. Browser control via a **Chrome extension** (content script DOM: querySelector, fill, click) — no webdriver.
2. RAG + vector DB so the local model answers and acts from your profile, CVs, answer bank, and policies.
3. Job applications on LinkedIn / Indeed, plus recruiter connect → wait for accept → message, with **patience limits** (no spam).
4. React Vite dashboard to control targets (countries multi-select, titles, caps, dry-run).

### Modules (later)

| Module | Scope | Status |
|--------|--------|--------|
| **Job** | Profile, CVs, search, apply, recruiter outreach | **In progress** |
| Post | LinkedIn / platform posts | Deferred |
| Marketing | Product marketing automation | Deferred |

---

## Architecture

```
React Vite Dashboard
        │ HTTP
FastAPI / Python backend  (127.0.0.1)
        ├── Ollama (mimo-v2.6:9b)   ← planning, form answers, message drafts
        ├── RAG + Vector DB         ← CV, profile, Q&A, past apps, policies
        ├── Job orchestration       ← search → rank → apply → connect → follow-up
        └── Postgres (+ Chroma/Qdrant)
                ▲
                │ WS / HTTP (localhost only)
Chrome extension (MV3)
        ├── content script          ← real DOM on LinkedIn / Indeed tabs
        ├── background service      ← queues jobs, talks to FastAPI
        └── popup / options         ← connect status, dry-run indicator
```

**Reuse from `linkedin-automation` (data/logic only):** Job / Profile / Cv / JobConfig concepts, country+title targeting, ATS scoring ideas, artifact cache ideas, dry-run, email/Telegram patterns.  
**Do not reuse** that project’s PyAutoGUI / OCR / cursor-driver browser stack.

**New here:** Ollama brain, RAG, React dashboard, Chrome extension DOM agent, recruiter patience state machine.

### Browser control decision (locked)

**Chosen approach: Chrome extension content script (DOM control).**

| Allowed | Forbidden |
|---------|-----------|
| MV3 Chrome extension in your normal logged-in Chrome | Playwright, Selenium, Puppeteer |
| Content script: `querySelector`, fill inputs, `.click()`, scroll | CDP / webdriver attaching to Chrome |
| Background talks to local FastAPI + Ollama | Injecting automation that sets `navigator.webdriver` |
| Host permissions for LinkedIn + Indeed only | Bypassing captcha / login / access controls |

**Why:** Extension code runs as part of the page session. LinkedIn sees a normal browser with your real login — not a driven automation browser. This is **not** the existing `linkedin-automation` mouse/OCR approach.

**Agent loop:**

1. Backend / Ollama decides next high-level step (e.g. “open Easy Apply”, “answer question X”).
2. Extension content script executes against the **real DOM** and returns structured page state (forms, buttons, labels, errors).
3. Backend verifies result, applies RAG for answers, patience rules, dry-run gates.
4. Repeat until applied / needs_review / failed.

**Monorepo layout (when built):**

```
extension/                 # Chrome MV3
  manifest.json
  background.js            # or .ts → build
  content/
    linkedin.js            # Easy Apply, connect, message
    indeed.js              # apply flow
  shared/
    dom.js                 # safe fill/click helpers
    bridge.js              # postMessage ↔ background ↔ API
backend/                   # FastAPI + Ollama + RAG
frontend/                  # React Vite dashboard
```

---

## Environment (from `.env.reference.local`)

Copy real values from `.env.reference.local` into a local `.env` (never commit `.env`).  
New project also needs Ollama + RAG keys below.

### Database

| Variable | Purpose | Reference note |
|----------|---------|----------------|
| `DATABASE_URL` | Postgres connection | Neon URL in reference; can keep Neon or use local Postgres |

### AI providers (legacy + new)

| Variable | Purpose | Reference note |
|----------|---------|----------------|
| `OPENROUTER_API_KEY` | Cloud LLM fallback | Present in reference |
| `OPENROUTER_MODEL` | e.g. `openai/gpt-4o-mini` | Optional fallback |
| `OPENAI_API_KEY` | Resume / image helpers | Present in reference |
| `OPENAI_RESUME_MODEL` | e.g. `gpt-4o-mini` | Present in reference |
| `OLLAMA_HOST` | Local Ollama API | **New** — default `http://127.0.0.1:11434` |
| `OLLAMA_MODEL` | Primary brain | **New** — `mimo-v2.6:9b-q4_K_M` |
| `EMBEDDING_MODEL` | Vectors for RAG | **New** — e.g. `nomic-embed-text` |

### Browser / LinkedIn automation

| Variable | Purpose | Reference value pattern |
|----------|---------|-------------------------|
| `BROWSER_WINDOW_TITLE` | Window focus title | `LinkedIn` |
| `SCHEDULER_INTERVAL` | Scheduler tick (seconds) | `30` |
| `FOCUS_DELAY` | Delay after focus | `2.0` |
| `OPEN_FEED` | Open feed before actions | `true` |
| `LINKEDIN_URL` | Feed URL | `https://www.linkedin.com/feed/` |
| `PAGE_LOAD_DELAY` | Wait after navigation | `6.0` |
| `MATCH_CONFIDENCE` | Template match threshold | `0.7` |
| `CHROME_SCRAPING_ENABLED` | Logged-in Chrome collector | `true` in reference |
| `CHROME_SCRAPE_DELAY` | Delay between scrapes | `6` |
| `CHATGPT_URL` | Optional ChatGPT UI automation | conversation URL in reference |

### Images (Post module later; keep for parity)

| Variable | Purpose |
|----------|---------|
| `IMAGE_PROVIDER` | `openai` / `diagram` / `pollinations` / `auto` |
| `IMAGE_SIZE` | e.g. `1536x1024` |
| `IMAGE_QUALITY` | e.g. `high` |

### Telegram

| Variable | Purpose |
|----------|---------|
| `TELEGRAM_BOT_TOKEN` | Bot token |
| `TELEGRAM_CHAT_ID` | Chat / user id |
| `TELEGRAM_ENABLED` | `true` / `false` |

### SMTP (recruiter email)

| Variable | Purpose |
|----------|---------|
| `SMTP_HOST` | e.g. `smtp.gmail.com` |
| `SMTP_PORT` | e.g. `587` |
| `SMTP_USER` | Gmail address |
| `SMTP_PASS` | App password |
| `FROM_EMAIL` | From address |
| `FROM_NAME` | e.g. `Muhammad Sarim` |

### Job automation safety

| Variable | Purpose | Recommended for v1 |
|----------|---------|---------------------|
| `JOBS_DRY_RUN` | No real apply/email when `true` | Start **`true`** until dashboard + RAG look correct (reference currently `false`) |
| `JOBS_CYCLE_MINUTES` | Auto cycle interval | `15` |
| `DAILY_APPLY_CAP` | Max applies / day | **New** — e.g. `20` |
| `DAILY_CONNECT_CAP` | Max connection requests / day | **New** — e.g. `10` |
| `MAX_MESSAGES_PER_RECRUITER` | Hard ceiling | **New** — e.g. `2` |
| `MIN_DAYS_BETWEEN_RECRUITER_MSGS` | Patience gap | **New** — e.g. `7` |

### Vector / RAG

| Variable | Purpose | Default suggestion |
|----------|---------|--------------------|
| `VECTOR_DB` | `chroma` or `qdrant` | `chroma` |
| `CHROMA_PATH` | Local persist dir | `./data/chroma` |
| `RAG_TOP_K` | Chunks injected per call | `6` |

---

## Job module checklist

### Phase 0 — Project scaffold

- [x] Create monorepo: `backend/` (FastAPI) + `frontend/` (React Vite + TypeScript)
- [x] Wire Ollama client to `mimo-v2.6:9b-q4_K_M`
- [x] Postgres bootstrap (reuse Job / Profile / Cv / JobConfig concepts)
- [x] `.env` from `.env.reference.local` + new Ollama/RAG vars
- [x] Health endpoint: DB + Ollama reachable
- [x] Keep `JOBS_DRY_RUN=true` until first dry end-to-end passes

### Phase 1 — RAG + vector DB

- [x] Vector store (default Chroma)
- [x] Ingest collections:
  - [x] Master profile / skills / summary
  - [x] Answer bank (visa, salary, notice, years, custom Q&A)
  - [x] Past applications (when jobs exist)
  - [x] Soft policies (truthfulness, patience, dry-run, safety, extension-only)
- [x] Embedding: Ollama if `EMBEDDING_MODEL` available, else Chroma default MiniLM
- [x] Retrieve-then-prompt helper (`/api/rag/answer`)
- [x] Smoke test UI on Knowledge / RAG page
- [ ] CV file text extraction into profile collection (next pass)

### Phase 2 — Chrome extension DOM agent (locked approach)

- [x] Scaffold `extension/` MV3: manifest, background, content scripts, popup
- [x] Host permissions: `linkedin.com`, `indeed.com`, `bayt.com`, `naukrigulf.com` (+ localhost API)
- [x] Bayt + Naukrigulf: profile review + board apply via logged-in DOM session
- [x] Bridge: content script ↔ background ↔ FastAPI (`/api/agent/...`)
- [x] DOM helpers: `query`, `readForm`, `fill`, `clickText`, page-state serializer (v0)
- [x] Command queue (`/api/agent/commands`) + extension poller
- [x] Human-like delays + Easy Apply dry-run step machine (stops before Submit)
- [x] LinkedIn Easy Apply modal automation (dry-run)
- [ ] Indeed apply form automation (stop on verification walls)
- [x] Fail-safe: dry-run flag + kill switch API/dashboard
- [x] Never use Playwright / Selenium / Puppeteer / PyAutoGUI for LinkedIn or Indeed
- [x] Load unpacked extension steps in README

### Phase 3 — Job config + profile (dashboard data)

- [x] Profile CRUD
- [ ] CV upload + role mapping
- [x] Targets UI:
  - [x] Countries multi-select (ordered priority)
  - [x] Job titles multi-select
  - [x] Sources: LinkedIn, Indeed, Bayt, Naukrigulf
  - [x] Easy Apply, min match score, fetch hours, daily apply cap
- [x] Seed defaults from reference `JobConfig`

### Phase 4 — Discovery + ranking

- [x] Port LinkedIn guest search adapter
- [ ] Indeed search adapter
- [x] Normalize URL + fingerprint dedupe
- [x] Local ATS score vs profile skills (heuristic; no LLM per job)
- [x] Persist jobs with status: `new | queued | applied | connected | messaged | skipped | failed`
- [x] Dashboard job table + Discover / Queue apply

### Phase 5 — Apply pipeline

- [ ] Match CV / generate artifacts only above score threshold
- [ ] LinkedIn Easy Apply via **extension DOM** + answer-bank RAG
- [ ] Indeed apply via **extension DOM** (stop on verification walls; no captcha bypass)
- [ ] Issue log on unknown form questions (DOM snapshot + optional tab screenshot)
- [ ] Idempotency: never double-apply same URL / fingerprint

### Phase 6 — Recruiter connect + patience messaging

- [ ] Model: `RecruiterContact` (profile URL, name, company, connection_status, message_count, last_message_at, next_allowed_at)
- [ ] Flow:
  1. After apply (or from job), find recruiter
  2. Send connection request (optional short note from Ollama + RAG)
  3. Detect accept
  4. Send **one** intro message after accept
  5. Optional follow-up only if patience rules allow
- [ ] Patience limits:
  - [ ] Max connection notes / day
  - [ ] Max messages per recruiter (e.g. 1 intro + 1 follow-up)
  - [ ] Min days between messages (e.g. 5–7)
  - [ ] Cool-down if no reply; never chase
  - [ ] Global daily outreach cap
- [ ] Audit log for every outreach attempt (like `EmailOutreachLog`)

### Phase 7 — React Vite Job dashboard

- [ ] Shell with Job sidebar: Profile, CVs, Targets, Jobs, Outreach, Agent
- [ ] **Targets** — countries, titles, sources, caps, dry-run
- [ ] **Profile & CVs** — edit profile, upload CVs, answer bank
- [ ] **Jobs** — list, scores, status, apply/skip, live progress
- [ ] **Outreach** — connections, message queue, patience timers
- [ ] **Agent** — extension online/offline, run/stop, live DOM action log
- [ ] Optional NL query box: “remote backend UK last 24h” → orchestrator

### Phase 8 — Safety + validation

- [ ] Default dry-run on (extension must not click final Submit when dry-run)
- [ ] Unit tests: ATS, dedupe, patience rules, RAG retrieval
- [ ] E2E dry run: fetch → rank → prepare CV → extension walks form without submit → fake connect
- [ ] Rate limits + human-like delays between extension DOM actions

---

## Suggested build order

1. Scaffold + Ollama health *(Phase 0 — done)*  
2. RAG ingest of profile / CVs / answer bank  
3. Job config API + React Targets / Profile pages *(partially done)*  
4. Discovery + ranking  
5. **Chrome extension** DOM bridge + Easy Apply dry-run  
6. Recruiter patience state machine (extension connect/message)  
7. Live mode behind toggles  

---

## Defaults (unless you override)

| Choice | Default |
|--------|---------|
| Browser stack | **Chrome MV3 extension + content-script DOM** (no Playwright / Selenium / PyAutoGUI) |
| Vector DB | Chroma |
| Database | Same Neon `DATABASE_URL` from `.env.reference.local` (tables prefixed `jam_`) |
| Patience | Max 2 msgs/recruiter, 7 days apart, 10 connects/day |
| Dry run | `JOBS_DRY_RUN=true` until validated |

---

## Security notes

- `.env.reference.local` and `.env` contain live secrets (DB, OpenRouter, OpenAI, Telegram, SMTP). **Do not commit them.**
- Prefer rotating any keys that were pasted into chat or shared repos.
- Never bypass captchas, login walls, or access controls.

---

## Next step

Reload extension **v0.4.0**. Use **Jobs → Run full cycle** (Indeed → LinkedIn → careers, ATS-ranked queue).  
Prepare CV/cover letters are humanized via Ollama. External careers stop on login walls; no auto account creation.  
Still ahead: richer master-profile import from reference CVs, Indeed verification-wall handling, recruiter connect patience flow.
