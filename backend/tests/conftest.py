"""Test fixtures.

The database URL is set before anything from the application is imported,
so the suite can never touch a development or production database.
"""
from __future__ import annotations

import os
import tempfile
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pytest

# SQLite by default, so the suite needs no services. Set
# ANNAM_TEST_DATABASE_URL to run the identical suite against PostgreSQL,
# which is what CI does before a release.
TEST_DB = Path(tempfile.gettempdir()) / "annam_test.db"
os.environ["DATABASE_URL"] = os.environ.get(
    "ANNAM_TEST_DATABASE_URL", f"sqlite:///{TEST_DB}"
)
os.environ["SECRET_KEY"] = "test-secret-key-not-for-production-use"
os.environ["ENVIRONMENT"] = "test"
os.environ["BCRYPT_ROUNDS"] = "4"  # the suite runs hundreds of hashes

from fastapi.testclient import TestClient  # noqa: E402

from app.db.base import Base  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models.enums import OrgKind, UserRole  # noqa: E402
from app.models.organization import Organization, User  # noqa: E402
from app.core.ratelimit import reset_all as reset_rate_limits  # noqa: E402
from app.core.security import hash_password  # noqa: E402

ALL_DAY = {d: ["00:00", "23:59"] for d in
           ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]}


@pytest.fixture(scope="session", autouse=True)
def _schema():
    if not os.environ.get("ANNAM_TEST_DATABASE_URL") and TEST_DB.exists():
        TEST_DB.unlink()
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)
    engine.dispose()
    if not os.environ.get("ANNAM_TEST_DATABASE_URL") and TEST_DB.exists():
        TEST_DB.unlink()


@pytest.fixture(autouse=True)
def _fresh_rate_limits():
    """Each test starts with an empty window.

    The limiter is real and is exercised by its own tests; without this the
    suite's many sign ups would trip it and mask unrelated failures.
    """
    reset_rate_limits()
    yield
    reset_rate_limits()


@pytest.fixture()
def db():
    session = SessionLocal()
    try:
        yield session
        session.rollback()
    finally:
        session.close()


@pytest.fixture()
def client():
    with TestClient(app) as test_client:
        yield test_client


def _register(client, email: str, kind: str, name: str,
              latitude: float = 18.52, longitude: float = 73.85, **extra) -> dict:
    payload = {
        "full_name": f"Owner of {name}",
        "email": email,
        "password": "Str0ngPass123",
        "organization": {
            "name": name, "kind": kind, "latitude": latitude,
            "longitude": longitude, "city": "Pune",
            "operating_hours": ALL_DAY,
            **extra,
        },
    }
    response = client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture()
def business(client):
    """A food business with a fresh tenant."""
    import uuid
    token = _register(
        client, f"biz-{uuid.uuid4().hex[:8]}@test.in", OrgKind.BUSINESS.value,
        f"Test Bakery {uuid.uuid4().hex[:4]}", storage_capacity_units=500,
    )
    token["headers"] = {"Authorization": f"Bearer {token['access_token']}"}
    return token


@pytest.fixture()
def other_business(client):
    import uuid
    token = _register(
        client, f"biz2-{uuid.uuid4().hex[:8]}@test.in", OrgKind.BUSINESS.value,
        f"Rival Bakery {uuid.uuid4().hex[:4]}",
    )
    token["headers"] = {"Authorization": f"Bearer {token['access_token']}"}
    return token


@pytest.fixture()
def ngo(client):
    import uuid
    token = _register(
        client, f"ngo-{uuid.uuid4().hex[:8]}@test.in", OrgKind.NGO.value,
        f"Test Kitchen {uuid.uuid4().hex[:4]}", latitude=18.53, longitude=73.86,
        daily_capacity_meals=200, has_own_transport=True, service_radius_km=20,
        accepted_categories=["bakery", "fruits_veg", "cooked_meals"],
    )
    token["headers"] = {"Authorization": f"Bearer {token['access_token']}"}
    return token


@pytest.fixture()
def cold_ngo(client):
    import uuid
    token = _register(
        client, f"cold-{uuid.uuid4().hex[:8]}@test.in", OrgKind.NGO.value,
        f"Cold Store NGO {uuid.uuid4().hex[:4]}", latitude=18.54, longitude=73.87,
        daily_capacity_meals=400, has_cold_storage=True, has_own_transport=True,
        service_radius_km=25,
    )
    token["headers"] = {"Authorization": f"Bearer {token['access_token']}"}
    return token


@pytest.fixture()
def tomorrow():
    return date.today() + timedelta(days=1)


@pytest.fixture()
def pickup_window():
    start = datetime.combine(date.today(), time(23, 0))
    return start, start + timedelta(minutes=59)
