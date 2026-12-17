"""Security behaviour: throttling, headers, and the production guard."""
from __future__ import annotations

import uuid

import pytest

from app.core.config import settings
from app.core.ratelimit import SlidingWindowLimiter, login_limiter, reset_all


@pytest.fixture(autouse=True)
def _clean():
    reset_all()
    yield
    reset_all()


# ------------------------------------------------------------ the limiter

def test_limiter_allows_up_to_the_limit():
    limiter = SlidingWindowLimiter(limit=3, window_seconds=60)
    assert [limiter.check("a")[0] for _ in range(3)] == [True, True, True]


def test_limiter_blocks_past_the_limit():
    limiter = SlidingWindowLimiter(limit=3, window_seconds=60)
    for _ in range(3):
        limiter.check("a")
    allowed, retry_after = limiter.check("a")
    assert allowed is False
    assert retry_after > 0


def test_limiter_is_per_client():
    limiter = SlidingWindowLimiter(limit=1, window_seconds=60)
    assert limiter.check("a")[0] is True
    assert limiter.check("b")[0] is True
    assert limiter.check("a")[0] is False


def test_limiter_window_expires():
    limiter = SlidingWindowLimiter(limit=1, window_seconds=0.05)
    assert limiter.check("a")[0] is True
    import time
    time.sleep(0.08)
    assert limiter.check("a")[0] is True


def test_limiter_prunes_stale_keys():
    limiter = SlidingWindowLimiter(limit=1, window_seconds=0.01)
    for index in range(50):
        limiter.check(f"client-{index}")
    import time
    time.sleep(0.03)
    limiter.prune(max_keys=10)
    assert len(limiter._hits) <= 10


# --------------------------------------------------------------- endpoints

def test_repeated_bad_logins_are_throttled(client):
    payload = {"email": "nobody@test.in", "password": "WrongPass123"}
    codes = [client.post("/api/v1/auth/login", json=payload).status_code
             for _ in range(login_limiter.limit + 3)]
    assert 429 in codes, codes
    throttled = client.post("/api/v1/auth/login", json=payload)
    assert throttled.status_code == 429
    assert "Retry-After" in throttled.headers
    assert "Too many attempts" in throttled.json()["detail"]


def test_throttling_does_not_block_other_endpoints(client, business):
    payload = {"email": "nobody@test.in", "password": "WrongPass123"}
    for _ in range(login_limiter.limit + 2):
        client.post("/api/v1/auth/login", json=payload)
    # The dashboard must keep working while sign in is throttled.
    assert client.get("/api/v1/analytics/impact",
                      headers=business["headers"]).status_code == 200


def test_registration_is_throttled(client):
    codes = []
    for index in range(8):
        codes.append(client.post("/api/v1/auth/register", json={
            "full_name": "Spam Account",
            "email": f"spam-{uuid.uuid4().hex[:8]}@test.in",
            "password": "Str0ngPass123",
            "organization": {"name": f"Spam {index}", "kind": "business"},
        }).status_code)
    assert 429 in codes, codes


# ----------------------------------------------------------------- headers

@pytest.mark.parametrize("header,expected", [
    ("X-Content-Type-Options", "nosniff"),
    ("X-Frame-Options", "DENY"),
    ("Referrer-Policy", "strict-origin-when-cross-origin"),
])
def test_security_headers_are_present(client, header, expected):
    response = client.get("/api/v1/health")
    assert response.headers.get(header) == expected


def test_hsts_is_not_sent_in_development(client):
    assert "Strict-Transport-Security" not in client.get("/api/v1/health").headers


def test_every_response_carries_a_request_id(client):
    assert client.get("/api/v1/health").headers.get("X-Request-Id")


# -------------------------------------------------------- production guard

def test_production_refuses_the_default_secret(monkeypatch):
    from app.main import INSECURE_DEFAULT_SECRET, on_startup
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "secret_key", INSECURE_DEFAULT_SECRET)
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        on_startup()


def test_production_refuses_a_short_secret(monkeypatch):
    from app.main import on_startup
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "secret_key", "too-short")
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        on_startup()


def test_production_refuses_wildcard_cors(monkeypatch):
    from app.main import on_startup
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "secret_key", "x" * 48)
    monkeypatch.setattr(settings, "cors_origins", ["*"])
    with pytest.raises(RuntimeError, match="CORS_ORIGINS"):
        on_startup()


def test_production_starts_with_a_real_secret(monkeypatch):
    from app.main import on_startup
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "secret_key", "x" * 48)
    monkeypatch.setattr(settings, "cors_origins", ["https://annam.example.com"])
    on_startup()  # must not raise
