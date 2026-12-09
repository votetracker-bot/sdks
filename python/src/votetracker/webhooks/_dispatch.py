from __future__ import annotations

import inspect
from collections.abc import Awaitable, Callable
from typing import Any, Generic, TypedDict, TypeVar, cast

from ._verify import VerifiedDelivery
from .events import (
    EventActivatedData,
    EventActivatedEvent,
    EventCancelledData,
    EventCancelledEvent,
    EventCompletedData,
    EventCompletedEvent,
    EventCreatedData,
    EventCreatedEvent,
    EventWinnerRerolledData,
    EventWinnerRerolledEvent,
    EventWinnersSelectedData,
    EventWinnersSelectedEvent,
    PurchaseCreatedData,
    PurchaseCreatedEvent,
    PurchaseRefundedData,
    PurchaseRefundedEvent,
    UnknownEvent,
    VoteCreatedData,
    VoteCreatedEvent,
    WebhookEvent,
    WebhookTestData,
    WebhookTestEvent,
    is_known_event,
)

R = TypeVar("R")


class EventHandlers(TypedDict, Generic[R], total=False):
    """Callbacks by event type. Each receives the event's ``data`` and the whole event."""

    VOTE_CREATED: Callable[[VoteCreatedData, VoteCreatedEvent], R]
    EVENT_CREATED: Callable[[EventCreatedData, EventCreatedEvent], R]
    EVENT_ACTIVATED: Callable[[EventActivatedData, EventActivatedEvent], R]
    EVENT_CANCELLED: Callable[[EventCancelledData, EventCancelledEvent], R]
    EVENT_COMPLETED: Callable[[EventCompletedData, EventCompletedEvent], R]
    EVENT_WINNERS_SELECTED: Callable[[EventWinnersSelectedData, EventWinnersSelectedEvent], R]
    EVENT_WINNER_REROLLED: Callable[[EventWinnerRerolledData, EventWinnerRerolledEvent], R]
    PURCHASE_CREATED: Callable[[PurchaseCreatedData, PurchaseCreatedEvent], R]
    PURCHASE_REFUNDED: Callable[[PurchaseRefundedData, PurchaseRefundedEvent], R]
    WEBHOOK_TEST: Callable[[WebhookTestData, WebhookTestEvent], R]


def _dispatch(
    handlers: EventHandlers[R], on_unknown: Callable[[UnknownEvent], R] | None, event: WebhookEvent
) -> R | None:
    if not is_known_event(event):
        return on_unknown(cast("UnknownEvent", event)) if on_unknown else None
    handler = cast("Callable[[Any, Any], R] | None", handlers.get(event["event_type"]))
    return handler(event["data"], event) if handler else None


def handle_event(
    handlers: EventHandlers[Awaitable[None] | None],
    *,
    on_unknown: Callable[[UnknownEvent], Awaitable[None] | None] | None = None,
) -> Callable[[VerifiedDelivery], Awaitable[None]]:
    """Builds an async handler that routes each delivery to the callback for its event type.

    Callbacks may be plain or async functions. Event types without a callback are ignored.

    Args:
        on_unknown: Called for event types this SDK version does not model.
    """

    async def handle(delivery: VerifiedDelivery) -> None:
        result = _dispatch(handlers, on_unknown, delivery.event)
        if inspect.isawaitable(result):
            await result

    return handle


def handle_event_sync(
    handlers: EventHandlers[None],
    *,
    on_unknown: Callable[[UnknownEvent], None] | None = None,
) -> Callable[[VerifiedDelivery], None]:
    """The blocking counterpart of :func:`handle_event`, for WSGI frameworks like Flask."""

    def handle(delivery: VerifiedDelivery) -> None:
        _dispatch(handlers, on_unknown, delivery.event)

    return handle
