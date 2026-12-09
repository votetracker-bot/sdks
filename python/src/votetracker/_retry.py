from __future__ import annotations

import math
import random
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime


@dataclass(frozen=True, slots=True)
class Retry:
    """Retry policy.

    429 responses are always retried (the request was not executed). Network errors and 5xx
    are retried for reads, and for writes only when the call is idempotent.
    """

    max_attempts: int = 3
    """Total attempts including the first one."""
    base_delay: float = 0.25
    """Base of the exponential backoff, in seconds."""
    max_delay: float = 60.0
    """Ceiling for any single wait in seconds, including a server-sent ``Retry-After``."""

    def __post_init__(self) -> None:
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")

    def delay(
        self,
        attempt: int,
        *,
        idempotent: bool,
        status: int | None = None,
        retry_after: float | None = None,
    ) -> float | None:
        """Seconds to wait after a failed attempt, or None when the failure is final.

        ``status`` is None for a transport failure.
        """
        if attempt >= self.max_attempts:
            return None
        if status != 429 and not (idempotent and (status is None or status >= 500)):
            return None
        if retry_after is not None:
            return min(retry_after, self.max_delay)
        return random.uniform(0, min(self.base_delay * 2 ** (attempt - 1), self.max_delay))  # noqa: S311


@dataclass(frozen=True, slots=True)
class RateLimitInfo:
    """Rate limit state from the ``RateLimit-*`` headers of a response."""

    limit: int
    remaining: int
    reset: str
    """Raw reset value as sent by the API, for example ``"1s"``."""


def parse_retry_after(value: str | None, now: datetime) -> float | None:
    if value is None:
        return None
    try:
        seconds = float(value)
    except ValueError:
        try:
            date = parsedate_to_datetime(value)
        except ValueError:
            return None
        if date.tzinfo is None:
            date = date.replace(tzinfo=UTC)
        seconds = (date - now).total_seconds()
    return max(0.0, seconds) if math.isfinite(seconds) else None


def parse_rate_limit(headers: Mapping[str, str]) -> RateLimitInfo | None:
    try:
        return RateLimitInfo(
            limit=int(headers["RateLimit-Limit"]),
            remaining=int(headers["RateLimit-Remaining"]),
            reset=headers["RateLimit-Reset"],
        )
    except (KeyError, ValueError):
        return None
