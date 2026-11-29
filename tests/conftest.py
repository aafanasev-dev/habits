import os
import tempfile

_tmp = tempfile.mkdtemp()
# SQLite by default; set TEST_DATABASE_URL to run the suite against a throwaway PostgreSQL
# (never the real database: every test drops and recreates all tables).
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{_tmp}/test.db"
os.environ["DEV_LOGIN"] = "true"
os.environ["SECRET_KEY"] = "test-secret"
os.environ["GOOGLE_CLIENT_ID"] = "test-client-id"
os.environ["ADMIN_EMAILS"] = "admin@example.com"
os.environ["BASE_URL"] = "http://testserver"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import access  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


def allow(email: str) -> None:
    with SessionLocal() as db:
        access.allow(db, email)
        db.commit()


def login(email: str, allowed: bool = True) -> TestClient:
    if allowed:
        allow(email)
    client = TestClient(app)
    r = client.get("/auth/dev", params={"email": email}, follow_redirects=False)
    assert r.status_code == 303
    return client


@pytest.fixture
def alice() -> TestClient:
    return login("alice@example.com")


@pytest.fixture
def admin() -> TestClient:
    return login("admin@example.com", allowed=False)  # admins don't need the allow-list


@pytest.fixture
def bob() -> TestClient:
    return login("bob@example.com")
