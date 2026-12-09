"""Official Python SDK for the VoteTracker API and webhook forwarding."""

from typing import TYPE_CHECKING

from ._retry import RateLimitInfo, Retry
from ._version import __version__
from .errors import APIConnectionError, APIError, VoteTrackerError

if TYPE_CHECKING:
    from ._client import AsyncVoteTracker, VoteTracker

__all__ = [
    "APIConnectionError",
    "APIError",
    "AsyncVoteTracker",
    "RateLimitInfo",
    "Retry",
    "VoteTracker",
    "VoteTrackerError",
    "__version__",
]


def __getattr__(name: str) -> object:
    # The clients load on first use, so importing votetracker.webhooks does not import httpx2.
    if name in {"AsyncVoteTracker", "VoteTracker"}:
        from . import _client  # noqa: PLC0415

        return getattr(_client, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
