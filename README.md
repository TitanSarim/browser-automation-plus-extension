# Job Automation Browser Model

Local Ollama-driven discovery, CV generation, and sequential application pipeline with RAG and a React dashboard.

**Primary model:** `qwen3:8b`
**Current repair priorities:** see [FIX_PLAN.md](./FIX_PLAN.md). The older phase checklist in PLAN.md is historical.

## Stack

- `backend/` — FastAPI + SQLModel + Postgres + Ollama client
- `frontend/` — React + Vite + TypeScript Job dashboard

## Setup

### 1. Env

```powershell
copy .env.example .env
# or reuse secrets from .env.reference.local (already merged into .env if Phase 0 ran)
```

Keep `JOBS_DRY_RUN=true` until the first dry end-to-end passes.

### 2. Backend

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python run.py
```

API: http://127.0.0.1:8030
Docs: http://127.0.0.1:8030/docs
Health: http://127.0.0.1:8030/api/health

### 3. Frontend

```powershell
cd frontend
npm install
npm run dev
```

UI: http://127.0.0.1:5173

## Phase status

- Phase 0: monorepo, Ollama health, Job models, Targets/Profile UI
- Phase 1: Chroma RAG (`/api/rag/*`) + Knowledge page
- Phase 2 (scaffold): Chrome MV3 extension in `extension/` + `/api/agent/*`

### Load the Chrome extension

1. Open `chrome://extensions`
2. Enable **Developer mode**
3. **Load unpacked** → select `extension/`
4. Keep API running on `http://127.0.0.1:8030`
5. Open LinkedIn or Indeed — Agent page should show heartbeats

Browser control is **extension DOM only** (no Playwright / Selenium / PyAutoGUI).

## Reliability update — December 2026

Required extension: **0.6.0**. Reload it and refresh job tabs. Older pollers cannot claim commands.

Start paused with `python run.py --paused --dry-run`. This dashboard can use port 5174 (`npm run dev -- --port 5174`) when another project occupies 5173.

Discovery selects one random source/title/country, keeps at most five cards, and persists a 3–7 minute cooldown. HTTP failures back off for one hour. Manual searches use the same pacing. Existing source preferences are preserved.

Jobs remain in a database backlog. One application is dispatched, with navigation and apply bound to a worker tab. States: new → prepared → queued → applying → applied / dry_run_ready / needs_review. Only visible confirmation marks Applied. Unknown submissions are not repeated blindly. Pre-form failures have bounded retries. Outcomes persist in jam_application_event and /api/jobs/{id}/application-events.

The scheduler checks every 20 seconds when enabled; discovery has its own cooldown. Dry-run fills forms and uploads the assigned CV but stops before final submission.

Qwen3 8B was installed and tested on this laptop (24 GB RAM, RTX 5060 Laptop 8 GB VRAM). Factual-answer smoke timings: 10.7 seconds cold and 0.5 seconds warm; MiMo took 13.2 seconds; installed Qwen14B returned HTTP 500. These are smoke tests, not comprehensive quality benchmarks. [Model reference](https://ollama.com/library/qwen3).

Inference is serialized with a 4096-token context and bounded output. Generated summaries reach the default LaTeX CV. Unsupported numeric claims are rejected with one correction attempt. Review generated text for nonnumeric embellishment before live use. GPT provider settings are no longer used by the application.

Checks: Python unittest discovery in backend/tests; `node --test extension/tests/bridge.test.cjs`; `npm run build` in frontend. Generate synthetic PDFs with backend/scripts/smoke_artifacts.py.

Real-site verification is separate from unit testing. Platform verification, login walls, unsupported ATS controls, and hiring posts without application links remain explicit blockers. Recruiter messaging and marketing are separate later modules.

Select **Original CV (two pages)** in profile preferences to preview the supplied
CV with tighter spacing and use it for jobs outside the Gulf. To rebuild it from the original, install PyMuPDF
and run `python backend/scripts/compact_reference_cv.py`. The cover letter is
still generated for the selected job.

The **GULF** LaTeX template is selected automatically for jobs in Saudi Arabia,
the UAE, Qatar, Kuwait, Oman, and Bahrain. It uses the reference CV's orange
headings, portrait and Century Gothic font when the reference files are available.
The job's title, summary and relevant skills are populated from the job and
candidate profile. For other locations, the app uses the saved CV preference.
The template is in `backend/app/jobs/templates/GULF.tex` and can also be selected
for a preview. Previously submitted documents are retained.

Indeed verification stops the job before form interaction. Bayt can recognize
an existing application. Bayt and Naukrigulf open an application only when the
page identifies a separate dialog; otherwise they record that Apply could submit
immediately. Tests for those gates are in `extension/tests/board-dry-run.test.cjs`.

When a form stalls, the backend records the browser outcome, then asks local
Ollama for a next check. The dashboard shows a predefined instruction based on
that choice. Diagnosis has an eight-second budget and cannot issue browser
commands. Verification prompts and controls that may submit immediately get
an explicit handoff without waiting for the model.
