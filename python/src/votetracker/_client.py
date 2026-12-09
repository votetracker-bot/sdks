from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator, Mapping
from datetime import UTC, datetime
from functools import cached_property
from typing import Any, Generic, Literal, Protocol, Self, TypedDict, TypeVar, Unpack, cast

import httpx2

from . import _operations as ops
from ._operations import Operation, Query
from ._retry import RateLimitInfo, Retry, parse_rate_limit, parse_retry_after
from ._version import __version__
from .errors import APIConnectionError, APIError, VoteTrackerError
from .types import (
    CreateGiveawayRequest,
    Giveaway,
    GiveawayPage,
    GiveawayStatus,
    LatestVote,
    Ping,
    Purchase,
    PurchasePage,
    PurchaseStatus,
    ShopItemKind,
    UpdateGiveawayRequest,
    Vote,
    VotePage,
    VoteStatus,
)

T = TypeVar("T")
HttpT = TypeVar("HttpT", bound=httpx2.Client | httpx2.AsyncClient)

DEFAULT_BASE_URL = "https://developer.votetracker.bot"
DEFAULT_RETRY = Retry()


class _Page(TypedDict, Generic[T]):
    items: list[T]
    next_cursor: str | None
    has_next: bool


class _Send(Protocol):
    def __call__(self, op: Operation[T], /) -> T: ...


class _AsyncSend(Protocol):
    async def __call__(self, op: Operation[T], /) -> T: ...


SendT = TypeVar("SendT", bound=_Send | _AsyncSend)


def _next_cursor(page: _Page[Any], previous: str | None) -> str | None:
    cursor = page["next_cursor"] if page["has_next"] else None
    # A server that never moves the cursor would turn iteration into an endless request loop.
    if cursor is not None and cursor == previous:
        raise VoteTrackerError("Pagination stopped: the API returned the same cursor twice")
    return cursor


def _paginate(fetch: Callable[[str | None], _Page[T]]) -> Iterator[T]:
    cursor = None
    while True:
        page = fetch(cursor)
        yield from page["items"]
        cursor = _next_cursor(page, cursor)
        if cursor is None:
            return


async def _paginate_async(fetch: Callable[[str | None], Awaitable[_Page[T]]]) -> AsyncIterator[T]:
    cursor = None
    while True:
        page = await fetch(cursor)
        for item in page["items"]:
            yield item
        cursor = _next_cursor(page, cursor)
        if cursor is None:
            return


def _problem(response: httpx2.Response) -> dict[str, Any]:
    try:
        body = response.json()
    except ValueError:
        return {}
    return cast("dict[str, Any]", body) if isinstance(body, dict) else {}


class _BaseClient(Generic[HttpT]):
    _http_class: type[HttpT]
    _http: HttpT

    integration_id: str
    last_rate_limit: RateLimitInfo | None
    """Rate limit state from the most recent response that carried ``RateLimit-*`` headers."""

    def __init__(
        self,
        *,
        api_key: str,
        integration_id: str,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float | None = 30.0,
        retry: Retry | Literal[False] = DEFAULT_RETRY,
        http_client: HttpT | None = None,
    ) -> None:
        """
        Args:
            api_key: API key from the dashboard, ``vtk_live_...``.
            integration_id: The integration the key belongs to, part of every request path.
            base_url: Override for proxies and testing.
            timeout: Seconds for each attempt, ``None`` to wait forever.
            retry: Retry policy, ``False`` for a single attempt.
            http_client: An httpx2 client to send through, for custom transports, proxies or
                connection limits. It is not closed with this client.
        """
        if not api_key:
            raise ValueError("api_key is required")
        if not integration_id:
            raise ValueError("integration_id is required")
        self.integration_id = integration_id
        self.last_rate_limit = None
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._retry = Retry(max_attempts=1) if retry is False else retry
        self._headers = {
            "Authorization": f"Bearer {api_key}",
            "User-Agent": f"votetracker-python/{__version__}",
        }
        self._owns_http = http_client is None
        self._http = http_client or self._http_class()

    def _build(self, op: Operation[Any]) -> httpx2.Request:
        return self._http.build_request(
            op.method,
            self._base_url + op.path,
            params=op.query,
            json=op.json,
            headers={**self._headers, **(op.headers or {})},
            timeout=self._timeout,
        )

    def _parse(self, response: httpx2.Response) -> Any:
        if rate_limit := parse_rate_limit(response.headers):
            self.last_rate_limit = rate_limit
        if response.is_success:
            return response.json() if response.content else None
        raise APIError(
            response.status_code,
            _problem(response),
            parse_retry_after(response.headers.get("Retry-After"), datetime.now(UTC)),
        )

    def _retry_delay(
        self, error: httpx2.TransportError | APIError, attempt: int, op: Operation[Any]
    ) -> float:
        """Seconds to wait before the next attempt. Raises when the failure is final."""
        if isinstance(error, APIError):
            delay = self._retry.delay(
                attempt,
                idempotent=op.idempotent,
                status=error.status,
                retry_after=error.retry_after,
            )
            if delay is None:
                raise error
        else:
            delay = self._retry.delay(attempt, idempotent=op.idempotent)
            if delay is None:
                raise APIConnectionError(str(error) or type(error).__name__) from error
        return delay


def _raw_operation(
    method: str,
    path: str,
    *,
    query: Query | None,
    json: object | None,
    headers: Mapping[str, str] | None,
    idempotent: bool | None,
) -> Operation[Any]:
    return Operation(
        method,
        path,
        idempotent=method.upper() == "GET" if idempotent is None else idempotent,
        query=query,
        json=json,
        headers=headers,
    )


class _Resource(Generic[SendT]):
    def __init__(self, send: SendT, integration_id: str) -> None:
        self._send = send
        self._id = integration_id


class Giveaways(_Resource[_Send]):
    def list(
        self,
        *,
        status: GiveawayStatus | None = None,
        start_date: str | None = None,
        cursor: str | None = None,
        limit: int | None = None,
    ) -> GiveawayPage:
        """One page of giveaways, newest first.

        Args:
            start_date: ISO-8601 lower bound on creation time. The full history when omitted.
        """
        return self._send(
            ops.list_integration_events(
                self._id, status=status, start_date=start_date, cursor=cursor, limit=limit
            )
        )

    def iterate(
        self,
        *,
        status: GiveawayStatus | None = None,
        start_date: str | None = None,
        limit: int | None = None,
    ) -> Iterator[Giveaway]:
        """Every giveaway across pages, newest first. ``limit`` is the page size."""
        return _paginate(
            lambda cursor: self.list(
                status=status, start_date=start_date, cursor=cursor, limit=limit
            )
        )

    def get(self, event_id: str) -> Giveaway:
        return self._send(ops.get_integration_event(self._id, event_id))

    def create(
        self, *, idempotency_key: str | None = None, **body: Unpack[CreateGiveawayRequest]
    ) -> Giveaway:
        """Creates a giveaway, as a draft unless ``activate`` is true.

        Args:
            idempotency_key: Makes retries safe: a replay returns the giveaway created first
                instead of a duplicate. 1 to 128 characters.
        """
        return self._send(ops.create_integration_giveaway(self._id, body, idempotency_key))

    def update(self, event_id: str, **body: Unpack[UpdateGiveawayRequest]) -> Giveaway:
        """Replaces the configuration of a draft.

        Omitted fields are cleared, ``external_reward`` included, so send the complete
        desired state.
        """
        return self._send(ops.update_integration_giveaway(self._id, event_id, body))

    def activate(self, event_id: str) -> Giveaway:
        return self._send(ops.activate_integration_giveaway(self._id, event_id))

    def cancel(self, event_id: str, *, cancel_reason: str | None = None) -> Giveaway:
        """Cancels a giveaway. ``cancel_reason`` is required while it is active."""
        return self._send(ops.cancel_integration_giveaway(self._id, event_id, cancel_reason))

    def set_repeating(self, event_id: str, repeating: bool) -> Giveaway:
        return self._send(ops.set_integration_giveaway_repeating(self._id, event_id, repeating))

    def reroll_winner(self, event_id: str, user_platform_id: str, *, reason: str) -> Giveaway:
        return self._send(
            ops.reroll_integration_giveaway_winner(self._id, event_id, user_platform_id, reason)
        )

    def reroll_all_winners(self, event_id: str, *, reason: str) -> Giveaway:
        return self._send(ops.reroll_integration_giveaway_winners(self._id, event_id, reason))


class Votes(_Resource[_Send]):
    def list(
        self,
        *,
        start_date: str | None = None,
        cursor: str | None = None,
        limit: int | None = None,
    ) -> VotePage:
        """One page of votes, oldest first.

        Args:
            start_date: ISO-8601 lower bound, at most 7 days in the past, which is also the
                default. Use webhook forwarding for older history.
        """
        return self._send(
            ops.list_integration_votes(self._id, start_date=start_date, cursor=cursor, limit=limit)
        )

    def iterate(self, *, start_date: str | None = None, limit: int | None = None) -> Iterator[Vote]:
        """Every vote across pages, oldest first. ``limit`` is the page size."""
        return _paginate(
            lambda cursor: self.list(start_date=start_date, cursor=cursor, limit=limit)
        )

    def user_status(self, user_platform_id: str) -> VoteStatus:
        return self._send(ops.get_integration_user_vote_status(self._id, user_platform_id))

    def user_latest(self, user_platform_id: str) -> LatestVote:
        return self._send(ops.get_integration_user_latest_vote(self._id, user_platform_id))


class Purchases(_Resource[_Send]):
    """Shop purchases. Reads need ``purchases:read``, deliver and refund ``purchases:write``."""

    def list(
        self,
        *,
        status: PurchaseStatus | None = None,
        kind: ShopItemKind | None = None,
        cursor: str | None = None,
        limit: int | None = None,
    ) -> PurchasePage:
        """One page of purchases, newest first."""
        return self._send(
            ops.list_integration_purchases(
                self._id, status=status, kind=kind, cursor=cursor, limit=limit
            )
        )

    def iterate(
        self,
        *,
        status: PurchaseStatus | None = None,
        kind: ShopItemKind | None = None,
        limit: int | None = None,
    ) -> Iterator[Purchase]:
        """Every purchase across pages, newest first. ``limit`` is the page size."""
        return _paginate(
            lambda cursor: self.list(status=status, kind=kind, cursor=cursor, limit=limit)
        )

    def get(self, purchase_id: str) -> Purchase:
        return self._send(ops.get_integration_purchase(self._id, purchase_id))

    def deliver(self, purchase_id: str) -> Purchase:
        """Marks the purchase delivered.

        Idempotent: repeating it after a successful delivery returns the purchase unchanged.
        409 ``purchase_already_refunded`` if it was refunded first, ``purchase_not_pending``
        while it is still processing, ``purchase_not_developer_item`` if the item does not
        require external fulfillment.
        """
        return self._send(ops.deliver_integration_purchase(self._id, purchase_id))

    def refund(self, purchase_id: str, *, reason: str | None = None) -> Purchase:
        """Refunds the purchase.

        Idempotent: repeating it after a successful refund returns the purchase unchanged.
        409 ``purchase_already_delivered`` if it was delivered first, ``purchase_not_pending``
        while it is still processing, ``purchase_not_developer_item`` if the item does not
        require external fulfillment.
        """
        return self._send(ops.refund_integration_purchase(self._id, purchase_id, reason))


class VoteTracker(_BaseClient[httpx2.Client]):
    """Synchronous client for the VoteTracker API."""

    _http_class = httpx2.Client

    @cached_property
    def giveaways(self) -> Giveaways:
        return Giveaways(self._send, self.integration_id)

    @cached_property
    def votes(self) -> Votes:
        return Votes(self._send, self.integration_id)

    @cached_property
    def purchases(self) -> Purchases:
        return Purchases(self._send, self.integration_id)

    def ping(self) -> Ping:
        return self._send(ops.ping_integration_api())

    def request(
        self,
        method: str,
        path: str,
        *,
        query: Query | None = None,
        json: object | None = None,
        headers: Mapping[str, str] | None = None,
        idempotent: bool | None = None,
    ) -> Any:
        """Sends a request this SDK does not wrap and returns the decoded JSON body.

        Auth, retries and error mapping apply as for every other call.

        Args:
            path: Path below the base URL, for example ``/api/v1/system/ping``.
            idempotent: Whether a retry after a 5xx or a network error is safe. Defaults to
                true for GET only.
        """
        return self._send(
            _raw_operation(
                method, path, query=query, json=json, headers=headers, idempotent=idempotent
            )
        )

    def close(self) -> None:
        if self._owns_http:
            self._http.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _send(self, op: Operation[T]) -> T:
        request = self._build(op)
        attempt = 0
        while True:
            attempt += 1
            try:
                return cast("T", self._parse(self._http.send(request)))
            except (httpx2.TransportError, APIError) as error:
                delay = self._retry_delay(error, attempt, op)
            time.sleep(delay)


class AsyncGiveaways(_Resource[_AsyncSend]):
    async def list(
        self,
        *,
        status: GiveawayStatus | None = None,
        start_date: str | None = None,
        cursor: str | None = None,
        limit: int | None = None,
    ) -> GiveawayPage:
        """One page of giveaways, newest first.

        Args:
            start_date: ISO-8601 lower bound on creation time. The full history when omitted.
        """
        return await self._send(
            ops.list_integration_events(
                self._id, status=status, start_date=start_date, cursor=cursor, limit=limit
            )
        )

    def iterate(
        self,
        *,
        status: GiveawayStatus | None = None,
        start_date: str | None = None,
        limit: int | None = None,
    ) -> AsyncIterator[Giveaway]:
        """Every giveaway across pages, newest first. ``limit`` is the page size."""
        return _paginate_async(
            lambda cursor: self.list(
                status=status, start_date=start_date, cursor=cursor, limit=limit
            )
        )

    async def get(self, event_id: str) -> Giveaway:
        return await self._send(ops.get_integration_event(self._id, event_id))

    async def create(
        self, *, idempotency_key: str | None = None, **body: Unpack[CreateGiveawayRequest]
    ) -> Giveaway:
        """Creates a giveaway, as a draft unless ``activate`` is true.

        Args:
            idempotency_key: Makes retries safe: a replay returns the giveaway created first
                instead of a duplicate. 1 to 128 characters.
        """
        return await self._send(ops.create_integration_giveaway(self._id, body, idempotency_key))

    async def update(self, event_id: str, **body: Unpack[UpdateGiveawayRequest]) -> Giveaway:
        """Replaces the configuration of a draft.

        Omitted fields are cleared, ``external_reward`` included, so send the complete
        desired state.
        """
        return await self._send(ops.update_integration_giveaway(self._id, event_id, body))

    async def activate(self, event_id: str) -> Giveaway:
        return await self._send(ops.activate_integration_giveaway(self._id, event_id))

    async def cancel(self, event_id: str, *, cancel_reason: str | None = None) -> Giveaway:
        """Cancels a giveaway. ``cancel_reason`` is required while it is active."""
        return await self._send(ops.cancel_integration_giveaway(self._id, event_id, cancel_reason))

    async def set_repeating(self, event_id: str, repeating: bool) -> Giveaway:
        return await self._send(
            ops.set_integration_giveaway_repeating(self._id, event_id, repeating)
        )

    async def reroll_winner(self, event_id: str, user_platform_id: str, *, reason: str) -> Giveaway:
        return await self._send(
            ops.reroll_integration_giveaway_winner(self._id, event_id, user_platform_id, reason)
        )

    async def reroll_all_winners(self, event_id: str, *, reason: str) -> Giveaway:
        return await self._send(ops.reroll_integration_giveaway_winners(self._id, event_id, reason))


class AsyncVotes(_Resource[_AsyncSend]):
    async def list(
        self,
        *,
        start_date: str | None = None,
        cursor: str | None = None,
        limit: int | None = None,
    ) -> VotePage:
        """One page of votes, oldest first.

        Args:
            start_date: ISO-8601 lower bound, at most 7 days in the past, which is also the
                default. Use webhook forwarding for older history.
        """
        return await self._send(
            ops.list_integration_votes(self._id, start_date=start_date, cursor=cursor, limit=limit)
        )

    def iterate(
        self, *, start_date: str | None = None, limit: int | None = None
    ) -> AsyncIterator[Vote]:
        """Every vote across pages, oldest first. ``limit`` is the page size."""
        return _paginate_async(
            lambda cursor: self.list(start_date=start_date, cursor=cursor, limit=limit)
        )

    async def user_status(self, user_platform_id: str) -> VoteStatus:
        return await self._send(ops.get_integration_user_vote_status(self._id, user_platform_id))

    async def user_latest(self, user_platform_id: str) -> LatestVote:
        return await self._send(ops.get_integration_user_latest_vote(self._id, user_platform_id))


class AsyncPurchases(_Resource[_AsyncSend]):
    """Shop purchases. Reads need ``purchases:read``, deliver and refund ``purchases:write``."""

    async def list(
        self,
        *,
        status: PurchaseStatus | None = None,
        kind: ShopItemKind | None = None,
        cursor: str | None = None,
        limit: int | None = None,
    ) -> PurchasePage:
        """One page of purchases, newest first."""
        return await self._send(
            ops.list_integration_purchases(
                self._id, status=status, kind=kind, cursor=cursor, limit=limit
            )
        )

    def iterate(
        self,
        *,
        status: PurchaseStatus | None = None,
        kind: ShopItemKind | None = None,
        limit: int | None = None,
    ) -> AsyncIterator[Purchase]:
        """Every purchase across pages, newest first. ``limit`` is the page size."""
        return _paginate_async(
            lambda cursor: self.list(status=status, kind=kind, cursor=cursor, limit=limit)
        )

    async def get(self, purchase_id: str) -> Purchase:
        return await self._send(ops.get_integration_purchase(self._id, purchase_id))

    async def deliver(self, purchase_id: str) -> Purchase:
        """Marks the purchase delivered.

        Idempotent: repeating it after a successful delivery returns the purchase unchanged.
        409 ``purchase_already_refunded`` if it was refunded first, ``purchase_not_pending``
        while it is still processing, ``purchase_not_developer_item`` if the item does not
        require external fulfillment.
        """
        return await self._send(ops.deliver_integration_purchase(self._id, purchase_id))

    async def refund(self, purchase_id: str, *, reason: str | None = None) -> Purchase:
        """Refunds the purchase.

        Idempotent: repeating it after a successful refund returns the purchase unchanged.
        409 ``purchase_already_delivered`` if it was delivered first, ``purchase_not_pending``
        while it is still processing, ``purchase_not_developer_item`` if the item does not
        require external fulfillment.
        """
        return await self._send(ops.refund_integration_purchase(self._id, purchase_id, reason))


class AsyncVoteTracker(_BaseClient[httpx2.AsyncClient]):
    """Asynchronous client for the VoteTracker API, for asyncio."""

    _http_class = httpx2.AsyncClient

    @cached_property
    def giveaways(self) -> AsyncGiveaways:
        return AsyncGiveaways(self._send, self.integration_id)

    @cached_property
    def votes(self) -> AsyncVotes:
        return AsyncVotes(self._send, self.integration_id)

    @cached_property
    def purchases(self) -> AsyncPurchases:
        return AsyncPurchases(self._send, self.integration_id)

    async def ping(self) -> Ping:
        return await self._send(ops.ping_integration_api())

    async def request(
        self,
        method: str,
        path: str,
        *,
        query: Query | None = None,
        json: object | None = None,
        headers: Mapping[str, str] | None = None,
        idempotent: bool | None = None,
    ) -> Any:
        """See :meth:`VoteTracker.request`."""
        return await self._send(
            _raw_operation(
                method, path, query=query, json=json, headers=headers, idempotent=idempotent
            )
        )

    async def aclose(self) -> None:
        if self._owns_http:
            await self._http.aclose()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    async def _send(self, op: Operation[T]) -> T:
        request = self._build(op)
        attempt = 0
        while True:
            attempt += 1
            try:
                return cast("T", self._parse(await self._http.send(request)))
            except (httpx2.TransportError, APIError) as error:
                delay = self._retry_delay(error, attempt, op)
            await asyncio.sleep(delay)
