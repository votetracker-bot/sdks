"""Static expectations, checked by mypy and pyright. Never executed."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any, assert_type

from votetracker.webhooks import (
    EventWinnersSelectedData,
    UnknownEvent,
    VerifiedDelivery,
    VoteCreatedData,
    VoteCreatedEvent,
    WebhookEvent,
    WebhookWinner,
    handle_event,
    handle_event_sync,
    is_known_event,
    verify_delivery,
)
from votetracker.webhooks import flask as flask_adapter
from votetracker.webhooks import starlette as starlette_adapter


def narrowing(event: WebhookEvent) -> None:
    assert_type(event["occurred_at"], str)
    if not is_known_event(event):
        return
    if event["event_type"] == "VOTE_CREATED":
        assert_type(event["data"], VoteCreatedData)
        assert_type(event["data"]["weight"], int)
    elif event["event_type"] == "EVENT_WINNERS_SELECTED":
        assert_type(event["data"]["winners"], list[WebhookWinner])
    elif event["event_type"] == "PURCHASE_CREATED":
        assert_type(event["data"]["item"].get("external_config"), dict[str, Any] | None)


async def on_vote(vote: VoteCreatedData, event: VoteCreatedEvent) -> None:
    assert_type(vote.get("query"), dict[str, str] | None)
    assert_type(event["occurred_at"], str)


def on_winners(giveaway: EventWinnersSelectedData, _event: object) -> None:
    assert_type(giveaway["winners"], list[WebhookWinner])


async def on_unknown(event: UnknownEvent) -> None:
    assert_type(event["event_type"], str)


def dispatchers() -> None:
    mixed = handle_event(
        {"VOTE_CREATED": on_vote, "EVENT_WINNERS_SELECTED": on_winners}, on_unknown=on_unknown
    )
    assert_type(mixed, Callable[[VerifiedDelivery], Awaitable[None]])
    assert_type(
        handle_event_sync({"EVENT_WINNERS_SELECTED": on_winners}),
        Callable[[VerifiedDelivery], None],
    )
    handle_event({"PURCHASE_CREATED": lambda purchase, _event: print(purchase["purchase_id"])})

    # Rejected: a VOTE_CREATED handler registered for EVENT_CREATED.
    handle_event({"EVENT_CREATED": on_vote})  # type: ignore[typeddict-item]  # pyright: ignore[reportArgumentType]
    # Rejected: an async handler in the blocking dispatcher.
    handle_event_sync({"VOTE_CREATED": on_vote})  # type: ignore[typeddict-item]  # pyright: ignore[reportArgumentType]
    # Rejected: an event type that does not exist.
    handle_event({"VOTE_DELETED": on_vote})  # type: ignore[typeddict-unknown-key]  # pyright: ignore[reportArgumentType]


def verification(body: bytes, headers: dict[str, str]) -> None:
    assert_type(verify_delivery(body, headers, secret="s"), VerifiedDelivery)
    assert_type(
        verify_delivery(body, headers, secret="s", tolerance=60, now=1.0).attempt, int | None
    )
    verify_delivery(body, headers, auth_header="t", auth_header_name="X-My-Token")

    verify_delivery(body, headers)  # type: ignore[call-overload]  # pyright: ignore[reportCallIssue]
    verify_delivery(body, headers, secret="s", auth_header="t")  # type: ignore[call-overload]  # pyright: ignore[reportCallIssue]
    verify_delivery(body, headers, auth_header="t", tolerance=60)  # type: ignore[call-overload]  # pyright: ignore[reportCallIssue]


def adapters() -> None:
    starlette_adapter.votetracker_webhook(handle_event({}), secret="s")
    flask_adapter.votetracker_webhook(handle_event_sync({}), auth_header="t")

    # Rejected: an adapter without a secret or auth header.
    starlette_adapter.votetracker_webhook(handle_event({}))  # type: ignore[call-overload]  # pyright: ignore[reportCallIssue]
    # Rejected: the async dispatcher in a blocking framework.
    flask_adapter.votetracker_webhook(handle_event({}), secret="s")  # type: ignore[arg-type]  # pyright: ignore[reportArgumentType]
