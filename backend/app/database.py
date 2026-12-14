"""SQLModel engine and session helpers."""
from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import text
from sqlmodel import Session, SQLModel, create_engine

from .config import DATABASE_URL

_is_sqlite = DATABASE_URL.startswith("sqlite")
_engine_kwargs: dict = {"echo": False, "pool_pre_ping": not _is_sqlite}
if _is_sqlite:
    from sqlalchemy.pool import NullPool

    _engine_kwargs["connect_args"] = {"check_same_thread": False, "timeout": 60}
    _engine_kwargs["poolclass"] = NullPool

engine = create_engine(DATABASE_URL, **_engine_kwargs)

if _is_sqlite:
    from sqlalchemy import event

    @event.listens_for(engine, "connect")
    def _sqlite_pragma(dbapi_conn, _connection_record):  # noqa: ANN001
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=60000")
        cursor.close()


# create_all does not ALTER existing tables — keep schema in sync for additive columns.
_ADDITIVE_COLUMNS: list[tuple[str, str, str]] = [
    # (table, column, postgres-style type; sqlite maps via _sqlite_type)
    ("jam_job_config", "source_order_json", "TEXT DEFAULT '[\"indeed\",\"linkedin\",\"bayt\",\"naukrigulf\",\"careers\"]'"),
    ("jam_job_config", "external_apply_enabled", "BOOLEAN DEFAULT TRUE"),
    ("jam_job_config", "careers_search_enabled", "BOOLEAN DEFAULT FALSE"),
    ("jam_job_config", "artifact_match_score", "INTEGER DEFAULT 65"),
    ("jam_profile", "cv_template", "TEXT DEFAULT 'executive'"),
    ("jam_profile", "cv_font", "TEXT DEFAULT 'helvetica'"),
    ("jam_profile", "cover_template", "TEXT DEFAULT 'classic_letter'"),
    ("jam_profile", "cover_font", "TEXT DEFAULT 'helvetica'"),
    ("jam_job", "apply_channel", "TEXT DEFAULT 'linkedin_easy'"),
    ("jam_job", "external_apply_url", "TEXT"),
    ("jam_job", "role_family", "TEXT DEFAULT 'software_engineering'"),
    ("jam_job", "tailored_resume_id", "INTEGER"),
    ("jam_job", "tailored_pdf_path", "TEXT"),
    ("jam_job", "cover_letter_pdf_path", "TEXT"),
    ("jam_job", "cover_letter_text", "TEXT"),
    ("jam_job", "artifact_prepared_at", "TIMESTAMP WITH TIME ZONE"),
    ("jam_job", "description_verified", "BOOLEAN DEFAULT FALSE NOT NULL"),
    ("jam_job", "description_checked_at", "TIMESTAMP WITH TIME ZONE"),
]


def _sqlite_type(coltype: str) -> str:
    t = coltype.upper()
    if "BOOLEAN" in t:
        return coltype.replace("BOOLEAN", "INTEGER").replace("TRUE", "1").replace("FALSE", "0")
    if "TIMESTAMP" in t:
        return "TEXT"
    return coltype


def _column_exists(conn, table: str, column: str) -> bool:
    if _is_sqlite:
        rows = conn.execute(text(f'PRAGMA table_info("{table}")')).mappings().all()
        return any(r["name"] == column for r in rows)
    return bool(
        conn.execute(
            text(
                """
                SELECT 1
                FROM information_schema.columns
                WHERE table_name = :table AND column_name = :column
                """
            ),
            {"table": table, "column": column},
        ).scalar()
    )


def _ensure_columns() -> None:
    with engine.begin() as conn:
        for table, column, coltype in _ADDITIVE_COLUMNS:
            if _column_exists(conn, table, column):
                continue
            ddl_type = _sqlite_type(coltype) if _is_sqlite else coltype
            conn.execute(text(f'ALTER TABLE "{table}" ADD COLUMN "{column}" {ddl_type}'))


def init_db() -> None:
    # Import models so metadata is registered.
    from . import models  # noqa: F401

    SQLModel.metadata.create_all(engine)
    _ensure_columns()


def get_session() -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session
