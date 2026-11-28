# ruff: noqa: E402
import os
from pathlib import Path
from tempfile import TemporaryDirectory

os.environ.setdefault("PAYGUARD_DEMO", "1")
_test_dir = TemporaryDirectory(prefix="payguard-tests-")
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_test_dir.name, "payguard-test.db")).replace("\\", "/")
os.environ["PAYGUARD_BROKER"] = ""

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.database import SessionLocal, engine
from app.main import app
from app.models import Organization, User
from app.security import PASSWORDS
from app.seed import DEMO_PASSWORD, install_demo


@pytest.fixture(scope="session", autouse=True)
def database():
    command.upgrade(Config("alembic.ini"), "head")
    install_demo(history=1)
    with SessionLocal() as db:
        org = Organization(name="Isolated Fictional Organization", settings={"currency": "INR"})
        db.add(org)
        db.flush()
        db.add(
            User(
                org_id=org.id,
                email="other@payguard.demo",
                name="Other Fictional Auditor",
                role="auditor",
                password_hash=PASSWORDS.hash(DEMO_PASSWORD),
            )
        )
        db.commit()
    yield
    engine.dispose()


@pytest.fixture
def client():
    with TestClient(app, headers={"X-PayGuard": "1"}) as test:
        yield test


def authenticated(role):
    web = TestClient(app, headers={"X-PayGuard": "1"})
    response = web.post("/api/v1/auth/login", json={"email": f"{role}@payguard.demo", "password": DEMO_PASSWORD})
    assert response.status_code == 200, response.text
    return web
