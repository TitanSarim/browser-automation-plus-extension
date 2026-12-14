"""FastAPI application entrypoint."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlmodel import Session

from .config import CORS_ORIGINS, OLLAMA_MODEL, is_dry_run
from .database import engine, init_db
from .jobs import service
from .routes import agent_routes, cv_routes, health, jobs_routes, rag_routes


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    with Session(engine) as session:
        service.ensure_defaults(session)
        from .jobs.apply_queue import recover_interrupted_jobs
        recover_interrupted_jobs(session)
    try:
        from .jobs.scheduler import start_apscheduler

        start_apscheduler()
    except Exception:
        pass
    yield


app = FastAPI(
    title="Job Automation Browser Model",
    version="0.1.0",
    description="Local Ollama-driven job module control plane",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(jobs_routes.router)
app.include_router(cv_routes.router)
app.include_router(rag_routes.router)
app.include_router(agent_routes.router)


@app.get("/")
def root():
    return {
        "name": "Job Automation Browser Model",
        "module": "jobs",
        "model": OLLAMA_MODEL,
        "dry_run": is_dry_run(),
        "docs": "/docs",
    }
