from __future__ import annotations

from datetime import UTC, datetime

import pytest

from votetracker import RateLimitInfo, Retry
from votetracker._retry import parse_rate_limit, parse_retry_after

NOW = datetime(2026, 8, 10, 12, 0, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, None),
        ("0", 0.0),
        ("1.5", 1.5),
        ("-3", 0.0),
        ("Mon, 10 Aug 2026 12:00:30 GMT", 30.0),
        ("Mon, 10 Aug 2026 11:59:00 GMT", 0.0),
        ("Mon, 10 Aug 2026 12:00:30 -0000", 30.0),
        ("soon", None),
        ("nan", None),
        ("inf", None),
        ("", None),
    ],
)
def test_parse_retry_after(value: str | None, expected: float | None) -> None:
    assert parse_retry_after(value, NOW) == expected


@pytest.mark.parametrize(
    ("headers", "expected"),
    [
        (
            {"RateLimit-Limit": "120", "RateLimit-Remaining": "7", "RateLimit-Reset": "1s"},
            RateLimitInfo(limit=120, remaining=7, reset="1s"),
        ),
        ({"RateLimit-Limit": "120", "RateLimit-Remaining": "7"}, None),
        ({"RateLimit-Limit": "1e3", "RateLimit-Remaining": "7", "RateLimit-Reset": "1s"}, None),
        ({}, None),
    ],
)
def test_parse_rate_limit(headers: dict[str, str], expected: RateLimitInfo | None) -> None:
    assert parse_rate_limit(headers) == expected


def test_backoff_grows_exponentially_with_full_jitter(monkeypatch: pytest.MonkeyPatch) -> None:
    def ceiling(_low: float, high: float) -> float:
        return high

    monkeypatch.setattr("votetracker._retry.random.uniform", ceiling)
    retry = Retry(max_attempts=6, base_delay=1.0, max_delay=5.0)

    delays = [retry.delay(attempt, idempotent=True, status=500) for attempt in range(1, 7)]

    assert delays == [1.0, 2.0, 4.0, 5.0, 5.0, None]


def test_retry_after_overrides_backoff_up_to_max_delay() -> None:
    retry = Retry(max_delay=10.0)

    assert retry.delay(1, idempotent=False, status=429, retry_after=4.0) == 4.0
    assert retry.delay(1, idempotent=False, status=429, retry_after=3600.0) == 10.0
