from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from typing import Any

import httpx2
import pytest

import votetracker
from votetracker import (
    APIConnectionError,
    APIError,
    AsyncVoteTracker,
    RateLimitInfo,
    Retry,
    VoteTracker,
    VoteTrackerError,
)

from .conftest import Harness, problem

PAGE: dict[str, Any] = {"items": [], "next_cursor": None, "has_next": False}
GIVEAWAY_BODY: dict[str, Any] = {
    "starts_at": "2026-08-06T18:00:00Z",
    "ends_at": "2026-08-07T18:00:00Z",
    "winner_count": 1,
    "prize_text": "500 credits",
    "external_reward": {"card_id": "holo"},
}

Call = Callable[[Any], Any]

OPERATIONS: list[tuple[Call, str, str, dict[str, str], Any]] = [
    (lambda vt: vt.ping(), "GET", "/api/v1/system/ping", {}, None),
    (
        lambda vt: vt.giveaways.list(status="ACTIVE", start_date="2026-01-01T00:00:00Z", limit=5),
        "GET",
        "/api/v1/integrations/int_1/events",
        {"status": "ACTIVE", "start_date": "2026-01-01T00:00:00Z", "limit": "5"},
        None,
    ),
    (lambda vt: vt.giveaways.get("e1"), "GET", "/api/v1/integrations/int_1/events/e1", {}, None),
    (
        lambda vt: vt.giveaways.create(guild_id="g1", activate=True, **GIVEAWAY_BODY),
        "POST",
        "/api/v1/integrations/int_1/events/giveaways",
        {},
        {"guild_id": "g1", "activate": True, **GIVEAWAY_BODY},
    ),
    (
        lambda vt: vt.giveaways.update("e1", **GIVEAWAY_BODY),
        "PUT",
        "/api/v1/integrations/int_1/events/e1",
        {},
        GIVEAWAY_BODY,
    ),
    (
        lambda vt: vt.giveaways.activate("e1"),
        "POST",
        "/api/v1/integrations/int_1/events/e1/activate",
        {},
        None,
    ),
    (
        lambda vt: vt.giveaways.cancel("e1", cancel_reason="sold out"),
        "POST",
        "/api/v1/integrations/int_1/events/e1/cancel",
        {},
        {"cancel_reason": "sold out"},
    ),
    (
        lambda vt: vt.giveaways.cancel("e1"),
        "POST",
        "/api/v1/integrations/int_1/events/e1/cancel",
        {},
        {"cancel_reason": None},
    ),
    (
        lambda vt: vt.giveaways.set_repeating("e1", True),
        "PUT",
        "/api/v1/integrations/int_1/events/e1/repeating",
        {},
        {"repeating": True},
    ),
    (
        lambda vt: vt.giveaways.reroll_winner("e1", "u1", reason="left the server"),
        "POST",
        "/api/v1/integrations/int_1/events/e1/winners/u1/reroll",
        {},
        {"reason": "left the server"},
    ),
    (
        lambda vt: vt.giveaways.reroll_all_winners("e1", reason="wrong prize"),
        "POST",
        "/api/v1/integrations/int_1/events/e1/winners/reroll",
        {},
        {"reason": "wrong prize"},
    ),
    (
        lambda vt: vt.votes.list(start_date="2026-08-01T00:00:00Z", cursor="c1"),
        "GET",
        "/api/v1/integrations/int_1/votes",
        {"start_date": "2026-08-01T00:00:00Z", "cursor": "c1"},
        None,
    ),
    (
        lambda vt: vt.votes.user_status("u1"),
        "GET",
        "/api/v1/integrations/int_1/votes/users/u1/status",
        {},
        None,
    ),
    (
        lambda vt: vt.votes.user_latest("u1"),
        "GET",
        "/api/v1/integrations/int_1/votes/users/u1/latest",
        {},
        None,
    ),
    (
        lambda vt: vt.purchases.list(status="PENDING_CLAIM", kind="DEVELOPER"),
        "GET",
        "/api/v1/integrations/int_1/purchases",
        {"status": "PENDING_CLAIM", "kind": "DEVELOPER"},
        None,
    ),
    (
        lambda vt: vt.purchases.get("pch_1"),
        "GET",
        "/api/v1/integrations/int_1/purchases/pch_1",
        {},
        None,
    ),
    (
        lambda vt: vt.purchases.deliver("pch_1"),
        "POST",
        "/api/v1/integrations/int_1/purchases/pch_1/deliver",
        {},
        None,
    ),
    (
        lambda vt: vt.purchases.refund("pch_1", reason="out of stock"),
        "POST",
        "/api/v1/integrations/int_1/purchases/pch_1/refund",
        {},
        {"reason": "out of stock"},
    ),
    (
        lambda vt: vt.purchases.refund("pch_1"),
        "POST",
        "/api/v1/integrations/int_1/purchases/pch_1/refund",
        {},
        None,
    ),
    (
        lambda vt: vt.request("GET", "/api/v1/system/ping", query={"a": 1}),
        "GET",
        "/api/v1/system/ping",
        {"a": "1"},
        None,
    ),
]


@pytest.mark.parametrize(("call", "method", "path", "query", "body"), OPERATIONS)
async def test_request_shape(
    harness: Harness, call: Call, method: str, path: str, query: dict[str, str], body: Any
) -> None:
    result = await harness.run(call(harness.client({"ok": True})))

    request = harness.requests[0]
    assert result == {"ok": True}
    assert (request.method, request.url.path, dict(request.url.params)) == (method, path, query)
    assert request.headers["authorization"] == "Bearer vtk_live_test"
    assert request.headers["user-agent"] == f"votetracker-python/{votetracker.__version__}"
    if body is None:
        assert request.content == b""
    else:
        assert harness.body() == body


async def test_empty_success_body_decodes_to_none(harness: Harness) -> None:
    vt = harness.client(httpx2.Response(204))

    assert await harness.run(vt.request("DELETE", "/api/v1/future")) is None


async def test_path_segments_are_escaped(harness: Harness) -> None:
    await harness.run(harness.client({}).giveaways.get("../votes?x=1"))

    assert harness.requests[0].url.raw_path == (
        b"/api/v1/integrations/int_1/events/..%2Fvotes%3Fx%3D1"
    )


async def test_idempotency_key_is_sent_as_header(harness: Harness) -> None:
    vt = harness.client({})
    await harness.run(
        vt.giveaways.create(idempotency_key="create-1", guild_id="g1", **GIVEAWAY_BODY)
    )

    assert harness.requests[0].headers["idempotency-key"] == "create-1"
    assert "idempotency_key" not in harness.body()


async def test_problem_response_becomes_api_error(harness: Harness) -> None:
    vt = harness.client(
        problem(
            402,
            type="https://developer.votetracker.bot/problems/premium-required",
            title="Payment Required",
            status=402,
            detail="Premium feature used without premium",
            error_code="PREMIUM_REQUIRED",
            trace_id="trace123",
        )
    )
    error: APIError = await harness.raises(lambda: vt.giveaways.get("e1"), APIError)

    assert error.status == 402
    assert error.error_code == "PREMIUM_REQUIRED"
    assert error.problem_type.endswith("/premium-required")
    assert error.detail == "Premium feature used without premium"
    assert error.trace_id == "trace123"
    assert "trace123" in str(error)
    assert isinstance(error, VoteTrackerError)


@pytest.mark.parametrize("content", [b"<html>Bad Gateway</html>", b'"Bad Gateway"', b""])
async def test_error_body_that_is_not_a_problem_document(harness: Harness, content: bytes) -> None:
    vt = harness.client(httpx2.Response(502, content=content), retry=False)
    error: APIError = await harness.raises(vt.ping, APIError)

    assert (error.status, error.error_code, error.detail) == (502, "REQUEST_FAILED", "HTTP 502")
    assert error.trace_id is None


RETRIES: list[tuple[str, Call, list[int | Exception], int]] = [
    ("429 on a write", lambda vt: vt.giveaways.activate("e1"), [429], 2),
    ("5xx on a read", lambda vt: vt.votes.list(), [500, 503], 3),
    ("5xx on a write", lambda vt: vt.giveaways.activate("e1"), [503], 1),
    ("4xx on a read", lambda vt: vt.giveaways.get("e1"), [404], 1),
    (
        "5xx on a keyed create",
        lambda vt: vt.giveaways.create(idempotency_key="k", guild_id="g1", **GIVEAWAY_BODY),
        [503],
        2,
    ),
    (
        "5xx on an unkeyed create",
        lambda vt: vt.giveaways.create(guild_id="g1", **GIVEAWAY_BODY),
        [503],
        1,
    ),
    ("5xx on deliver", lambda vt: vt.purchases.deliver("p1"), [500], 2),
    ("5xx on refund", lambda vt: vt.purchases.refund("p1"), [500], 2),
    ("network error on a read", lambda vt: vt.ping(), [httpx2.ConnectError("refused")], 2),
    (
        "network error on a write",
        lambda vt: vt.giveaways.activate("e1"),
        [httpx2.ReadTimeout("timed out")],
        1,
    ),
    (
        "5xx on a raw request marked idempotent",
        lambda vt: vt.request("PUT", "/x", json={}, idempotent=True),
        [500],
        2,
    ),
    ("5xx on a raw write", lambda vt: vt.request("POST", "/x"), [500], 1),
]


@pytest.mark.parametrize(
    ("call", "failures", "attempts"),
    [case[1:] for case in RETRIES],
    ids=[case[0] for case in RETRIES],
)
async def test_retry_matrix(
    harness: Harness, call: Call, failures: list[int | Exception], attempts: int
) -> None:
    script = [problem(item) if isinstance(item, int) else item for item in failures]
    vt = harness.client(*script, PAGE)
    try:
        await harness.run(call(vt))
    except VoteTrackerError:
        retried = False
    else:
        retried = True

    assert len(harness.requests) == attempts
    assert retried == (attempts > len(failures))
    assert len(harness.sleeps) == attempts - 1


async def test_attempt_budget_is_exhausted(harness: Harness) -> None:
    vt = harness.client(problem(500), problem(500), retry=Retry(max_attempts=2, base_delay=0.5))
    error: APIError = await harness.raises(vt.ping, APIError)

    assert error.status == 500
    assert len(harness.requests) == 2
    assert 0 <= harness.sleeps[0] <= 0.5


async def test_retry_false_makes_one_attempt(harness: Harness) -> None:
    vt = harness.client(problem(429), retry=False)
    await harness.raises(vt.ping, APIError)

    assert len(harness.requests) == 1


async def test_transport_failure_becomes_connection_error(harness: Harness) -> None:
    failure = httpx2.ConnectError("connection refused")
    vt = harness.client(failure, retry=False)
    error: APIConnectionError = await harness.raises(vt.ping, APIConnectionError)

    assert str(error) == "connection refused"
    assert error.__cause__ is failure


async def test_retry_after_seconds_are_honored(harness: Harness) -> None:
    vt = harness.client(problem(429, {"Retry-After": "7"}), {"status": "ok"})
    await harness.run(vt.ping())

    assert harness.sleeps == [7.0]


async def test_retry_after_http_date_is_clamped_to_max_delay(harness: Harness) -> None:
    later = format_datetime(datetime.now(UTC) + timedelta(hours=1), usegmt=True)
    vt = harness.client(
        problem(429, {"Retry-After": later}), {"status": "ok"}, retry=Retry(max_delay=3.0)
    )
    await harness.run(vt.ping())

    assert harness.sleeps == [3.0]


async def test_api_error_carries_retry_after(harness: Harness) -> None:
    vt = harness.client(problem(429, {"Retry-After": "12"}), retry=False)
    error: APIError = await harness.raises(vt.ping, APIError)

    assert error.retry_after == 12.0


async def test_last_rate_limit_tracks_responses(harness: Harness) -> None:
    limits = {"RateLimit-Limit": "120", "RateLimit-Remaining": "119", "RateLimit-Reset": "1s"}
    vt = harness.client(
        httpx2.Response(200, json={}, headers=limits),
        httpx2.Response(200, json={}, headers={**limits, "RateLimit-Limit": "100, 100;w=60"}),
    )
    assert vt.last_rate_limit is None

    await harness.run(vt.ping())
    await harness.run(vt.ping())

    assert vt.last_rate_limit == RateLimitInfo(limit=120, remaining=119, reset="1s")


async def test_rate_limit_is_captured_from_error_responses(harness: Harness) -> None:
    limits = {"RateLimit-Limit": "120", "RateLimit-Remaining": "0", "RateLimit-Reset": "1s"}
    vt = harness.client(problem(429, limits), retry=False)
    await harness.raises(vt.ping, APIError)

    assert vt.last_rate_limit == RateLimitInfo(limit=120, remaining=0, reset="1s")


@pytest.mark.parametrize("resource", ["giveaways", "votes", "purchases"])
async def test_iterate_threads_the_cursor(harness: Harness, resource: str) -> None:
    vt = harness.client(
        {"items": [{"n": 1}, {"n": 2}], "next_cursor": "c1", "has_next": True},
        {"items": [{"n": 3}], "next_cursor": None, "has_next": False},
    )
    items = await harness.collect(getattr(vt, resource).iterate(limit=2))

    assert items == [{"n": 1}, {"n": 2}, {"n": 3}]
    assert dict(harness.requests[0].url.params) == {"limit": "2"}
    assert dict(harness.requests[1].url.params) == {"limit": "2", "cursor": "c1"}


async def test_iterate_passes_filters(harness: Harness) -> None:
    vt = harness.client(PAGE)
    await harness.collect(vt.purchases.iterate(status="COMPLETED", kind="DEVELOPER"))

    assert dict(harness.requests[0].url.params) == {"status": "COMPLETED", "kind": "DEVELOPER"}


async def test_iterate_stops_when_the_cursor_repeats(harness: Harness) -> None:
    page = {"items": [{"n": 1}], "next_cursor": "same", "has_next": True}
    vt = harness.client(page, page, page)

    with pytest.raises(VoteTrackerError, match="same cursor twice"):
        await harness.collect(vt.giveaways.iterate())
    assert len(harness.requests) == 2


async def test_base_url_override(harness: Harness) -> None:
    vt = harness.client({}, base_url="https://proxy.example/vt/")
    await harness.run(vt.ping())

    assert str(harness.requests[0].url) == "https://proxy.example/vt/api/v1/system/ping"


@pytest.mark.parametrize("client", [VoteTracker, AsyncVoteTracker])
@pytest.mark.parametrize(
    ("options", "message"),
    [
        ({"api_key": "", "integration_id": "i"}, "api_key"),
        ({"api_key": "k", "integration_id": ""}, "integration_id"),
    ],
)
def test_missing_credentials_are_rejected(
    client: type[VoteTracker | AsyncVoteTracker], options: dict[str, Any], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        client(**options)


def test_max_attempts_below_one_is_rejected() -> None:
    with pytest.raises(ValueError, match="at least 1"):
        Retry(max_attempts=0)


def test_context_manager_closes_only_its_own_http_client() -> None:
    with VoteTracker(api_key="k", integration_id="i") as owned:
        pass
    assert owned._http.is_closed  # noqa: SLF001

    injected = httpx2.Client()
    with VoteTracker(api_key="k", integration_id="i", http_client=injected):
        pass
    assert not injected.is_closed
    injected.close()


async def test_async_context_manager_closes_only_its_own_http_client() -> None:
    async with AsyncVoteTracker(api_key="k", integration_id="i") as owned:
        pass
    assert owned._http.is_closed  # noqa: SLF001

    injected = httpx2.AsyncClient()
    async with AsyncVoteTracker(api_key="k", integration_id="i", http_client=injected):
        pass
    assert not injected.is_closed
    await injected.aclose()
