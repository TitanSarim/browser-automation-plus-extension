#!/usr/bin/env python3
"""Keep Postgres + local resume/chroma storage under a size budget (default 3 GB).

Usage (from backend/):
  .\\.venv\\Scripts\\python.exe scripts\\cleanup_storage.py
  .\\.venv\\Scripts\\python.exe scripts\\cleanup_storage.py --max-gb 3 --dry-run
  .\\.venv\\Scripts\\python.exe scripts\\cleanup_storage.py --max-gb 3 --apply
"""
from __future__ import annotations

import argparse
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import text  # noqa: E402
from sqlmodel import Session, select  # noqa: E402

from app.config import CHROMA_DEFAULT, CVS_DIR, DATA_DIR, RESUMES_DIR  # noqa: E402
from app.database import engine  # noqa: E402
from app.models import Job, TailoredResume  # noqa: E402


def _dir_bytes(path: Path) -> int:
    if not path.exists():
        return 0
    total = 0
    for p in path.rglob("*"):
        if p.is_file():
            try:
                total += p.stat().st_size
            except OSError:
                pass
    return total


def _pg_size(conn) -> int:
    return int(conn.execute(text("SELECT pg_database_size(current_database())")).scalar() or 0)


def _fmt(n: int) -> str:
    gb = n / (1024**3)
    mb = n / (1024**2)
    if gb >= 1:
        return f"{gb:.2f} GB"
    return f"{mb:.1f} MB"


def cleanup(
    *,
    max_gb: float = 3.0,
    keep_days: int = 14,
    keep_applied_days: int = 45,
    dry_run: bool = True,
) -> dict:
    max_bytes = int(max_gb * 1024**3)
    cutoff = datetime.now(timezone.utc) - timedelta(days=keep_days)
    applied_cutoff = datetime.now(timezone.utc) - timedelta(days=keep_applied_days)
    report: dict = {"dry_run": dry_run, "actions": []}

    with engine.connect() as conn:
        db_before = _pg_size(conn)
    resumes_before = _dir_bytes(RESUMES_DIR)
    chroma_before = _dir_bytes(Path(CHROMA_DEFAULT))
    cvs_before = _dir_bytes(CVS_DIR)
    data_before = _dir_bytes(DATA_DIR)
    total_before = db_before + resumes_before + chroma_before

    report["before"] = {
        "postgres": _fmt(db_before),
        "resumes": _fmt(resumes_before),
        "chroma": _fmt(chroma_before),
        "cvs": _fmt(cvs_before),
        "data_dir": _fmt(data_before),
        "tracked_total": _fmt(total_before),
        "budget": _fmt(max_bytes),
    }

    deleted_jobs = 0
    deleted_resumes = 0
    deleted_files = 0

    with Session(engine) as session:
        # 1) Drop old rejected / failed / skipped jobs first.
        stale_statuses = ("skipped", "failed", "needs_review")
        stale = session.exec(
            select(Job).where(Job.status.in_(stale_statuses)).where(Job.created_at < cutoff)
        ).all()
        # 2) Drop old "new" jobs that never progressed.
        old_new = session.exec(
            select(Job).where(Job.status == "new").where(Job.created_at < cutoff)
        ).all()
        # 3) Very old applied rows (keep recent history).
        old_applied = session.exec(
            select(Job)
            .where(Job.status == "applied")
            .where(Job.applied_at != None)  # noqa: E711
            .where(Job.applied_at < applied_cutoff)
        ).all()

        victims = {j.id: j for j in (stale + old_new + old_applied)}
        report["actions"].append(
            {
                "delete_jobs_candidates": len(victims),
                "skipped_failed_review": len(stale),
                "old_new": len(old_new),
                "old_applied": len(old_applied),
            }
        )

        # Prefer deleting lowest scores first if still over budget after age filters.
        ordered = sorted(victims.values(), key=lambda j: (j.match_score or 0, j.created_at or cutoff))

        def _delete_job(job: Job) -> None:
            nonlocal deleted_jobs, deleted_resumes, deleted_files
            # Remove tailored resume rows + files
            trs = session.exec(
                select(TailoredResume).where(TailoredResume.job_id == job.id)
            ).all()
            for tr in trs:
                for path_str in (tr.pdf_path, tr.cover_letter_path):
                    if path_str:
                        p = Path(path_str)
                        if p.exists() and p.is_file():
                            if not dry_run:
                                p.unlink(missing_ok=True)
                            deleted_files += 1
                if not dry_run:
                    session.delete(tr)
                deleted_resumes += 1
            for path_str in (job.tailored_pdf_path, job.cover_letter_pdf_path):
                if path_str:
                    p = Path(path_str)
                    if p.exists() and p.is_file():
                        if not dry_run:
                            p.unlink(missing_ok=True)
                        deleted_files += 1
            if not dry_run:
                session.delete(job)
            deleted_jobs += 1

        for job in ordered:
            _delete_job(job)

        if not dry_run:
            session.commit()

        with engine.connect() as conn:
            db_mid = _pg_size(conn)
        mid_total = db_mid + _dir_bytes(RESUMES_DIR) + _dir_bytes(Path(CHROMA_DEFAULT))

        # If still over budget, delete more low-score idle jobs.
        if mid_total > max_bytes:
            with Session(engine) as session2:
                extras = session2.exec(
                    select(Job)
                    .where(Job.status.in_(("new", "skipped", "needs_review")))
                    .order_by(Job.match_score.asc(), Job.created_at.asc())
                    .limit(400)
                ).all()
                for job in extras:
                    _delete_job(job)
                if not dry_run:
                    session2.commit()
                report["actions"].append({"extra_low_score_deleted": len(extras)})

        # Orphan resume PDFs not referenced by any job.
        if RESUMES_DIR.exists():
            referenced: set[str] = set()
            with Session(engine) as session3:
                for j in session3.exec(select(Job)).all():
                    if j.tailored_pdf_path:
                        referenced.add(str(Path(j.tailored_pdf_path).resolve()).lower())
                    if j.cover_letter_pdf_path:
                        referenced.add(str(Path(j.cover_letter_pdf_path).resolve()).lower())
                for tr in session3.exec(select(TailoredResume)).all():
                    if tr.pdf_path:
                        referenced.add(str(Path(tr.pdf_path).resolve()).lower())
                    if tr.cover_letter_path:
                        referenced.add(str(Path(tr.cover_letter_path).resolve()).lower())
            for pdf in RESUMES_DIR.glob("*.pdf"):
                key = str(pdf.resolve()).lower()
                if key not in referenced and not pdf.name.startswith("_preview"):
                    if not dry_run:
                        pdf.unlink(missing_ok=True)
                    deleted_files += 1

        # Trim chroma if huge (safe: can re-ingest).
        chroma_path = Path(CHROMA_DEFAULT)
        if chroma_path.exists() and _dir_bytes(chroma_path) > int(0.75 * 1024**3):
            report["actions"].append(
                {
                    "chroma": "over_0.75GB",
                    "action": "purge_chroma" if not dry_run else "would_purge_chroma",
                }
            )
            if not dry_run:
                shutil.rmtree(chroma_path, ignore_errors=True)
                chroma_path.mkdir(parents=True, exist_ok=True)

    # VACUUM to reclaim Postgres space (Neon may still report allocated size).
    if not dry_run:
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            try:
                conn.execute(text("VACUUM (ANALYZE)"))
                report["actions"].append({"vacuum": "ok"})
            except Exception as exc:  # noqa: BLE001
                report["actions"].append({"vacuum": f"skipped: {exc}"})

    with engine.connect() as conn:
        db_after = _pg_size(conn)
    report["deleted"] = {
        "jobs": deleted_jobs,
        "tailored_rows": deleted_resumes,
        "files": deleted_files,
    }
    report["after"] = {
        "postgres": _fmt(db_after),
        "resumes": _fmt(_dir_bytes(RESUMES_DIR)),
        "chroma": _fmt(_dir_bytes(Path(CHROMA_DEFAULT))),
        "tracked_total": _fmt(
            db_after + _dir_bytes(RESUMES_DIR) + _dir_bytes(Path(CHROMA_DEFAULT))
        ),
    }
    report["within_budget"] = (
        db_after + _dir_bytes(RESUMES_DIR) + _dir_bytes(Path(CHROMA_DEFAULT))
    ) <= max_bytes
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Cleanup DB/resumes to stay under size budget")
    parser.add_argument("--max-gb", type=float, default=3.0)
    parser.add_argument("--keep-days", type=int, default=14)
    parser.add_argument("--keep-applied-days", type=int, default=45)
    parser.add_argument("--dry-run", action="store_true", help="Report only (default)")
    parser.add_argument("--apply", action="store_true", help="Actually delete")
    args = parser.parse_args()
    dry = not args.apply
    if args.dry_run:
        dry = True
    report = cleanup(
        max_gb=args.max_gb,
        keep_days=args.keep_days,
        keep_applied_days=args.keep_applied_days,
        dry_run=dry,
    )
    import json

    print(json.dumps(report, indent=2, default=str))
    return 0 if report.get("within_budget") or dry else 1


if __name__ == "__main__":
    raise SystemExit(main())
