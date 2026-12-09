"""Database setup, connection configuration, and session management for RoleFlow.

Supports two modes seamlessly:
1. Local development: defaults to SQLite (`backend/roleflow.db`) when `DATABASE_URL` is unset.
2. Production / Vercel: reads `DATABASE_URL` (PostgreSQL via Neon, Supabase, etc.) so user
   records, profiles, and applications persist across serverless invocations and redeploys.
"""

import os
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import text
from sqlmodel import Session, SQLModel, create_engine

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(dotenv_path=BASE_DIR.parent / ".env.local")
load_dotenv(dotenv_path=BASE_DIR / ".env")


def _resolve_database_url() -> str:
    """Resolve the SQLAlchemy database URL safely for local or Vercel environments."""
    raw_url = os.getenv("DATABASE_URL", "").strip()

    # On Vercel, local SQLite files live on ephemeral storage and disappear between
    # deployments/cold starts. Require a hosted database (PostgreSQL) on Vercel.
    if os.getenv("VERCEL") and (not raw_url or raw_url.startswith("sqlite")):
        raise RuntimeError(
            "DATABASE_URL must point to a hosted PostgreSQL database (such as Neon or Supabase) "
            "when running on Vercel. Ephemeral SQLite files cannot persist user records in serverless."
        )

    if not raw_url:
        sqlite_path = BASE_DIR / "roleflow.db"
        return f"sqlite:///{sqlite_path}"

    # Normalize standard Postgres connection strings to use the installed psycopg (v3) driver.
    if raw_url.startswith("postgres://"):
        return raw_url.replace("postgres://", "postgresql+psycopg://", 1)
    if raw_url.startswith("postgresql://"):
        return raw_url.replace("postgresql://", "postgresql+psycopg://", 1)
    return raw_url


DATABASE_URL = _resolve_database_url()
IS_SQLITE = DATABASE_URL.startswith("sqlite")

engine_kwargs: dict = {"echo": False}
if IS_SQLITE:
    # Required for SQLite when used with FastAPI across worker threads.
    engine_kwargs["connect_args"] = {"check_same_thread": False}
else:
    # `pool_pre_ping` automatically recovers dropped connections in serverless Postgres.
    engine_kwargs["pool_pre_ping"] = True

engine = create_engine(DATABASE_URL, **engine_kwargs)


def _ensure_sqlite_columns() -> None:
    """Safely add new columns to existing local SQLite tables on startup."""
    if not IS_SQLITE:
        return

    expected_columns: dict[str, list[tuple[str, str]]] = {
        "userprofile": [
            ("user_id", "INTEGER REFERENCES users(id)"),
            ("projects_json", "TEXT DEFAULT '[]'"),
            ("experiences_json", "TEXT DEFAULT '[]'"),
        ],
        "jobapplication": [
            ("user_id", "INTEGER REFERENCES users(id)"),
            ("ats_resume_score", "INTEGER DEFAULT 0"),
            ("ats_matched_keywords_json", "TEXT DEFAULT '[]'"),
            ("ats_audit_notes_json", "TEXT DEFAULT '[]'"),
            ("tailored_resume_json", "TEXT DEFAULT '{}'"),
        ],
    }

    with engine.begin() as conn:
        for table_name, additions in expected_columns.items():
            existing = {
                row[1]
                for row in conn.execute(text(f"PRAGMA table_info({table_name})")).fetchall()
            }
            if not existing:
                continue
            for col_name, col_def in additions:
                if col_name not in existing:
                    conn.execute(
                        text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def}")
                    )


def _ensure_postgresql_columns() -> None:
    """Safely add profile JSON columns to existing PostgreSQL databases."""
    if IS_SQLITE:
        return

    with engine.begin() as conn:
        conn.execute(
            text(
                "ALTER TABLE userprofile "
                "ADD COLUMN IF NOT EXISTS experiences_json TEXT NOT NULL DEFAULT '[]'"
            )
        )


def create_db_and_tables() -> None:
    """Create tables and ensure profile JSON columns exist on supported databases."""
    SQLModel.metadata.create_all(engine)
    _ensure_sqlite_columns()
    _ensure_postgresql_columns()


def get_session():
    """Yield a database session per request and close it automatically afterward."""
    with Session(engine) as session:
        yield session
