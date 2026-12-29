"""Pytest fixtures providing an isolated temporary SQLite database and authenticated client."""

import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

# Configure test environment before importing app modules.
os.environ["ADMIN_USERNAME"] = "testadmin"
os.environ["ADMIN_PASSWORD"] = "testpass123"
os.environ["SECRET_KEY"] = "test-secret-key-for-pytest-only"
os.environ["APP_TIMEZONE"] = "Asia/Kolkata"
os.environ["SESSION_COOKIE_SECURE"] = "false"

import app.config as config  # noqa: E402
import app.database as database  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def client(tmp_path: Path):
    """Yield a TestClient backed by a fresh SQLite DB inside tmp_path."""
    db_file = tmp_path / "nested" / "test_attendance.db"
    config.SQLITE_PATH = str(db_file)
    config.ADMIN_USERNAME = "testadmin"
    config.ADMIN_PASSWORD = "testpass123"
    config.SECRET_KEY = "test-secret-key-for-pytest-only"
    config.APP_TIMEZONE = "Asia/Kolkata"
    config.SESSION_COOKIE_SECURE = False

    db_file.parent.mkdir(parents=True, exist_ok=True)
    test_engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
    )
    event.listen(test_engine, "connect", database._configure_sqlite_connection)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

    # Swap module-level engine/session so lifespan init_db and routes use the test DB.
    original_engine = database.engine
    original_session = database.SessionLocal
    database.engine = test_engine
    database.SessionLocal = TestingSessionLocal

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[database.get_db] = override_get_db
    database.Base.metadata.create_all(bind=test_engine)

    with TestClient(app, follow_redirects=False) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    test_engine.dispose()
    database.engine = original_engine
    database.SessionLocal = original_session


def get_csrf_and_login(client: TestClient, username: str = "testadmin", password: str = "testpass123"):
    """Helper to fetch /login CSRF token, sign in, and return the active CSRF token."""
    login_page = client.get("/login")
    assert login_page.status_code == 200
    csrf_token = client.cookies.get(config.CSRF_COOKIE_NAME)
    assert csrf_token
    resp = client.post(
        "/login",
        data={"username": username, "password": password, "csrf_token": csrf_token},
    )
    return resp, csrf_token


def make_descriptor(base_value: float = 0.0) -> list[float]:
    """Generate a deterministic 128-d test descriptor."""
    return [round(base_value + (i * 0.001), 6) for i in range(128)]
