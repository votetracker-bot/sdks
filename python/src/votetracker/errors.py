from __future__ import annotations

from collections.abc import Mapping
from typing import Any


class VoteTrackerError(Exception):
    """Base class for every error this package raises."""


class APIConnectionError(VoteTrackerError):
    """The request produced no response: network failure or timeout.

    The transport exception is available as ``__cause__``.
    """


class APIError(VoteTrackerError):
    """A non-2xx API response.

    ``trace_id`` is part of the message so it lands in logs. Quoting it to VoteTracker
    support identifies the exact request.
    """

    status: int
    error_code: str
    """Stable machine-readable code, see ``votetracker.types.ErrorCode``. New values may appear."""
    problem_type: str
    detail: str
    trace_id: str | None
    retry_after: float | None
    """Seconds the server asked to wait, from the ``Retry-After`` header."""

    def __init__(
        self, status: int, problem: Mapping[str, Any], retry_after: float | None = None
    ) -> None:
        self.status = status
        self.error_code = problem.get("error_code") or "REQUEST_FAILED"
        self.problem_type = problem.get("type") or "about:blank"
        self.detail = problem.get("detail") or problem.get("title") or f"HTTP {status}"
        self.trace_id = problem.get("trace_id")
        self.retry_after = retry_after
        super().__init__(
            f"{self.detail} (trace_id={self.trace_id})" if self.trace_id else self.detail
        )
