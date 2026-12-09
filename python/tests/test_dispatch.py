from __future__ import annotations

from typing import Any

from votetracker.webhooks import (
    UnknownEvent,
    VerifiedDelivery,
    VoteCreatedData,
    VoteCreatedEvent,
    WebhookEvent,
    handle_event,
    handle_event_sync,
)

VOTE: Any = {
    "event_type": "VOTE_CREATED",
    "occurred_at": "2026-02-25T18:30:00Z",
    "data": {"id": "vt_vote_1", "weight": 2},
}
NEW: Any = {"event_type": "EVENT_SOMETHING_NEW", "occurred_at": "2026-02-27T12:00:00Z", "data": 1}


def delivery(event: WebhookEvent) -> VerifiedDelivery:
    return VerifiedDelivery(event=event, delivery_id="d1", attempt=1)


async def test_async_callback_receives_data_and_event() -> None:
    seen: list[tuple[VoteCreatedData, VoteCreatedEvent]] = []

    async def on_vote(vote: VoteCreatedData, event: VoteCreatedEvent) -> None:
        seen.append((vote, event))

    await handle_event({"VOTE_CREATED": on_vote})(delivery(VOTE))

    assert seen == [(VOTE["data"], VOTE)]


async def test_plain_callback_works_in_the_async_dispatcher() -> None:
    seen: list[str] = []

    await handle_event({"VOTE_CREATED": lambda vote, _event: seen.append(vote["id"])})(
        delivery(VOTE)
    )

    assert seen == ["vt_vote_1"]


async def test_events_without_a_callback_are_ignored() -> None:
    seen: list[object] = []
    handle = handle_event({"EVENT_CREATED": lambda giveaway, _event: seen.append(giveaway)})

    await handle(delivery(VOTE))
    await handle(delivery(NEW))

    assert seen == []


async def test_on_unknown_receives_unmodeled_events() -> None:
    seen: list[UnknownEvent] = []

    async def on_unknown(event: UnknownEvent) -> None:
        seen.append(event)

    handle = handle_event({}, on_unknown=on_unknown)
    await handle(delivery(NEW))
    await handle(delivery(VOTE))

    assert seen == [NEW]


def test_sync_dispatcher() -> None:
    seen: list[object] = []
    handle = handle_event_sync(
        {"VOTE_CREATED": lambda vote, event: seen.append((vote["weight"], event["occurred_at"]))},
        on_unknown=lambda event: seen.append(event["event_type"]),
    )

    handle(delivery(VOTE))
    handle(delivery(NEW))

    assert seen == [(2, "2026-02-25T18:30:00Z"), "EVENT_SOMETHING_NEW"]
