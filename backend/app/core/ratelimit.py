"""A small in process rate limiter for the endpoints worth protecting.

Sign in and passcode endpoints are the ones an attacker hammers, so they
get a sliding window per client address. Everything else is unlimited,
because throttling a shop's own dashboard would be user hostile.

This is deliberately in memory. It protects a single instance, which is
what a pilot runs. Behind more than one process it would need Redis, and
that is written down in docs/limitations.md rather than implied away.
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from typing import Deque, Dict, Optional, Tuple


class SlidingWindowLimiter:
    def __init__(self, limit: int, window_seconds: float) -> None:
        self.limit = limit
        self.window = window_seconds
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str) -> Tuple[bool, float]:
        """Returns (allowed, seconds until a slot frees up)."""
        now = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and now - hits[0] > self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                return False, max(0.0, self.window - (now - hits[0]))
            hits.append(now)
            return True, 0.0

    def reset(self, key: Optional[str] = None) -> None:
        with self._lock:
            if key is None:
                self._hits.clear()
            else:
                self._hits.pop(key, None)

    def prune(self, max_keys: int = 10_000) -> None:
        """Stop the table growing without bound under a spray of addresses."""
        now = time.monotonic()
        with self._lock:
            if len(self._hits) <= max_keys:
                return
            stale = [
                key for key, hits in self._hits.items()
                if not hits or now - hits[-1] > self.window
            ]
            for key in stale:
                self._hits.pop(key, None)


# Sign in: enough for a person who mistypes, far too few to guess a password.
login_limiter = SlidingWindowLimiter(limit=10, window_seconds=60.0)
# Passcodes cost an email, so they are tighter.
otp_limiter = SlidingWindowLimiter(limit=5, window_seconds=300.0)
# Account creation, to stop a script filling the database.
register_limiter = SlidingWindowLimiter(limit=5, window_seconds=600.0)

LIMITED_PATHS = {
    "/api/v1/auth/login": login_limiter,
    "/api/v1/auth/otp/request": otp_limiter,
    "/api/v1/auth/otp/verify": otp_limiter,
    "/api/v1/auth/register": register_limiter,
}


def client_key(request) -> str:
    """Prefer the proxy's forwarded address, since a deployment sits behind one."""
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def reset_all() -> None:
    for limiter in (login_limiter, otp_limiter, register_limiter):
        limiter.reset()
