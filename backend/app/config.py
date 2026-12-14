"""Central configuration loaded from environment / .env file."""
from __future__ import annotations

import os
import re
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BASE_DIR.parent
DATA_DIR = ROOT_DIR / "data"
BIN_DIR = DATA_DIR / "bin"
UPLOADS_DIR = DATA_DIR / "uploads"
CVS_DIR = DATA_DIR / "cvs"
RESUMES_DIR = DATA_DIR / "resumes"
CHROMA_DEFAULT = DATA_DIR / "chroma"

for path in (DATA_DIR, BIN_DIR, UPLOADS_DIR, CVS_DIR, RESUMES_DIR, CHROMA_DEFAULT):
    path.mkdir(parents=True, exist_ok=True)

# Prefer project-root .env; fall back to reference file for local bootstrap.
load_dotenv(ROOT_DIR / ".env")
if not os.getenv("DATABASE_URL"):
    load_dotenv(ROOT_DIR / ".env.reference.local")

_DEFAULT_DB = "postgresql+psycopg2://postgres:postgres@localhost:5432/job_automation"
_raw = os.getenv("DATABASE_URL", _DEFAULT_DB).strip()
_raw = _raw.replace("+asyncpg", "+psycopg2")
if _raw.startswith("postgresql://"):
    _raw = _raw.replace("postgresql://", "postgresql+psycopg2://", 1)
DATABASE_URL = _raw

OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen3:8b")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "nomic-embed-text")

GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")
GOOGLE_CSE_ID = os.getenv("GOOGLE_CSE_ID", "")

BROWSER_WINDOW_TITLE = os.getenv("BROWSER_WINDOW_TITLE", "LinkedIn")
SCHEDULER_INTERVAL = int(os.getenv("SCHEDULER_INTERVAL", "30"))
FOCUS_DELAY = float(os.getenv("FOCUS_DELAY", "2.0"))
OPEN_FEED = os.getenv("OPEN_FEED", "true").lower() in ("1", "true", "yes")
LINKEDIN_URL = os.getenv("LINKEDIN_URL", "https://www.linkedin.com/feed/")
PAGE_LOAD_DELAY = float(os.getenv("PAGE_LOAD_DELAY", "6.0"))
MATCH_CONFIDENCE = float(os.getenv("MATCH_CONFIDENCE", "0.7"))
CHROME_SCRAPING_ENABLED = os.getenv("CHROME_SCRAPING_ENABLED", "false").lower() in (
    "1",
    "true",
    "yes",
)
CHROME_SCRAPE_DELAY = float(os.getenv("CHROME_SCRAPE_DELAY", "6"))

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")
TELEGRAM_ENABLED = os.getenv("TELEGRAM_ENABLED", "false").lower() in ("1", "true", "yes")

SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASS = os.getenv("SMTP_PASS", "")
FROM_EMAIL = os.getenv("FROM_EMAIL", SMTP_USER)
FROM_NAME = os.getenv("FROM_NAME", "")

# Safety: default dry-run ON for this new project until validated.
# Runtime UI can override via set_dry_run() without restarting the server.
JOBS_DRY_RUN = os.getenv("JOBS_DRY_RUN", "true").lower() in ("1", "true", "yes")
_DRY_RUN_OVERRIDE: bool | None = None
JOBS_CYCLE_MINUTES = int(os.getenv("JOBS_CYCLE_MINUTES", "15"))


def is_dry_run() -> bool:
    """Effective dry-run flag (UI override wins over .env)."""
    if _DRY_RUN_OVERRIDE is not None:
        return _DRY_RUN_OVERRIDE
    return JOBS_DRY_RUN


def set_dry_run(value: bool) -> bool:
    """Toggle dry-run at runtime. Returns the new effective value."""
    global _DRY_RUN_OVERRIDE
    _DRY_RUN_OVERRIDE = bool(value)
    return _DRY_RUN_OVERRIDE
DAILY_APPLY_CAP = int(os.getenv("DAILY_APPLY_CAP", "20"))
DAILY_CONNECT_CAP = int(os.getenv("DAILY_CONNECT_CAP", "10"))
MAX_MESSAGES_PER_RECRUITER = int(os.getenv("MAX_MESSAGES_PER_RECRUITER", "2"))
MIN_DAYS_BETWEEN_RECRUITER_MSGS = int(os.getenv("MIN_DAYS_BETWEEN_RECRUITER_MSGS", "7"))

VECTOR_DB = os.getenv("VECTOR_DB", "chroma")
CHROMA_PATH = Path(os.getenv("CHROMA_PATH", str(CHROMA_DEFAULT)))
RAG_TOP_K = int(os.getenv("RAG_TOP_K", "6"))

API_HOST = os.getenv("API_HOST", "127.0.0.1")
API_PORT = int(os.getenv("API_PORT", "8030"))
_cors = os.getenv("CORS_ORIGINS", "http://127.0.0.1:5173,http://localhost:5173")
CORS_ORIGINS = [o.strip() for o in re.split(r"[,;]", _cors) if o.strip()]
