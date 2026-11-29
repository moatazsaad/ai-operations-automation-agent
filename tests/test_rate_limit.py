"""Verifies the per-IP rate limiting that replaced the browser-side API
key as the control on public endpoints.

Two things are checked:
  1. the real app's public endpoints serve normal traffic and never 5xx
     from the limiter
  2. the limiter wiring (key function, 429 handler, response shape) is
     correct - exercised on a throwaway app with a deliberately tiny
     limit, so the suite doesn't have to fire 120 real requests

The limiter keeps counters in process memory, so it's reset around each
test to keep them independent.
"""

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from slowapi.errors import RateLimitExceeded

from app.main import app
from app.security import limiter, rate_limit_exceeded_handler

# conftest's autouse reset_rate_limiter fixture clears the counters
# around every test, so these don't interfere with each other.


def test_normal_traffic_is_not_throttled():
    from tests.conftest import OPERATOR_PASSWORD, OPERATOR_USERNAME

    client = TestClient(app)
    client.post(
        "/auth/login",
        json={"username": OPERATOR_USERNAME, "password": OPERATOR_PASSWORD},
    )

    for _ in range(5):
        assert client.get("/api/metrics/low-stock-items").status_code == 200


def test_repeated_failed_logins_are_eventually_throttled():
    """Brute-forcing the login endpoint must hit a limit, not run forever."""
    client = TestClient(app)

    statuses = [
        client.post("/auth/login", json={"username": "nobody", "password": "wrong"}).status_code
        for _ in range(15)
    ]

    assert 429 in statuses
    assert statuses[0] == 401  # the limit kicks in after real attempts, not immediately


def test_limiter_returns_429_once_the_limit_is_exceeded():
    tiny_app = FastAPI()
    tiny_app.state.limiter = limiter
    tiny_app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)

    @tiny_app.get("/limited")
    @limiter.limit("3/minute")
    def limited(request: Request):
        return {"ok": True}

    client = TestClient(tiny_app)
    statuses = [client.get("/limited").status_code for _ in range(5)]

    assert statuses == [200, 200, 200, 429, 429]


def test_rate_limited_response_carries_retry_after():
    tiny_app = FastAPI()
    tiny_app.state.limiter = limiter
    tiny_app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)

    @tiny_app.get("/limited")
    @limiter.limit("1/minute")
    def limited(request: Request):
        return {"ok": True}

    client = TestClient(tiny_app)
    client.get("/limited")
    throttled = client.get("/limited")

    assert throttled.status_code == 429
    assert "retry-after" in {header.lower() for header in throttled.headers}
