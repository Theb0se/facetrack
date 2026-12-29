"""SQLite database setup with WAL mode and foreign key enforcement."""

import os
from pathlib import Path
from typing import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

import app.config as config


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


def _build_sqlite_url(db_path: str) -> str:
    """Ensure the parent folder exists and return a SQLAlchemy SQLite URL."""
    resolved = Path(db_path).expanduser()
    resolved.parent.mkdir(parents=True, exist_ok=True)
    # Use POSIX slashes so the URL is valid on both Windows and Linux.
    return f"sqlite:///{resolved.as_posix()}"


def _configure_sqlite_connection(dbapi_connection, _connection_record) -> None:
    """Enable foreign keys (for CASCADE deletes) and WAL mode on every connection."""
    cursor = dbapi_connection.cursor()
    # SQLite disables foreign key constraints by default unless enabled per connection.
    cursor.execute("PRAGMA foreign_keys=ON;")
    # WAL (Write-Ahead Logging) improves read/write concurrency for web requests.
    cursor.execute("PRAGMA journal_mode=WAL;")
    cursor.execute("PRAGMA busy_timeout=5000;")
    cursor.close()


engine: Engine = create_engine(
    _build_sqlite_url(config.SQLITE_PATH),
    connect_args={"check_same_thread": False},
    pool_pre_ping=True,
)
event.listen(engine, "connect", _configure_sqlite_connection)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def init_db() -> None:
    """Create parent directory and all database tables if they do not exist."""
    db_path = Path(config.SQLITE_PATH).expanduser()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    # Import models so metadata registers both tables before create_all.
    from app import models  # noqa: F401

    Base.metadata.create_all(bind=engine)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a database session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
