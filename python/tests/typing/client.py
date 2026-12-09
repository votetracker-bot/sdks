"""Static expectations, checked by mypy and pyright. Never executed."""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterator
from typing import Any, assert_type

from votetracker import AsyncVoteTracker, RateLimitInfo, VoteTracker
from votetracker.types import (
    Giveaway,
    GiveawayPage,
    LatestVote,
    MessageComponent,
    MessageContainerTextItem,
    Ping,
    Purchase,
    PurchasePage,
    UpdateGiveawayRequest,
    Vote,
    VotePage,
    VoteStatus,
)


def sync_client(vt: VoteTracker) -> None:
    assert_type(vt.ping(), Ping)
    assert_type(vt.giveaways.list(status="ACTIVE"), GiveawayPage)
    assert_type(vt.giveaways.iterate(), Iterator[Giveaway])
    assert_type(vt.giveaways.get("e1"), Giveaway)
    assert_type(vt.votes.list(), VotePage)
    assert_type(vt.votes.iterate(), Iterator[Vote])
    assert_type(vt.votes.user_status("u1"), VoteStatus)
    assert_type(vt.votes.user_latest("u1"), LatestVote)
    assert_type(vt.purchases.list(kind="DEVELOPER"), PurchasePage)
    assert_type(vt.purchases.iterate(), Iterator[Purchase])
    assert_type(vt.purchases.deliver("p1"), Purchase)
    assert_type(vt.request("GET", "/api/v1/system/ping"), Any)
    assert_type(vt.last_rate_limit, RateLimitInfo | None)

    vt.giveaways.list(status="NOPE")  # type: ignore[arg-type]  # pyright: ignore[reportArgumentType]
    vt.purchases.list(kind="NOPE")  # type: ignore[arg-type]  # pyright: ignore[reportArgumentType]


async def async_client(vt: AsyncVoteTracker) -> None:
    assert_type(await vt.ping(), Ping)
    assert_type(await vt.giveaways.list(), GiveawayPage)
    assert_type(vt.giveaways.iterate(), AsyncIterator[Giveaway])
    assert_type(await vt.votes.user_status("u1"), VoteStatus)
    assert_type(vt.votes.iterate(), AsyncIterator[Vote])
    assert_type(await vt.purchases.refund("p1", reason="r"), Purchase)
    assert_type(vt.purchases.iterate(), AsyncIterator[Purchase])


def giveaway_fields(giveaway: Giveaway, page: GiveawayPage) -> None:
    assert_type(giveaway["event_id"], str)
    assert_type(giveaway["winner_count"], int)
    assert_type(page["next_cursor"], str | None)
    assert_type(page["items"], list[Giveaway])


def request_bodies(vt: VoteTracker) -> None:
    components: list[MessageComponent] = [
        {
            "type": "CONTAINER",
            "accent_color": 0x5865F2,
            "items": [
                {"type": "TEXT", "content": "A giveaway started"},
                {"type": "SEPARATOR", "spacing": "SMALL"},
                {
                    "type": "SECTION",
                    "texts": ["Vote to enter"],
                    "accessory": {"type": "LINK", "label": "Vote", "url": "https://top.gg"},
                },
            ],
        },
        {
            "type": "ACTION_ROW",
            "buttons": [{"type": "LINK", "label": "Vote", "url": "https://top.gg"}],
        },
    ]
    vt.giveaways.create(
        idempotency_key="daily-2026-08-10",
        guild_id="610464532967456778",
        starts_at="2026-08-06T18:00:00Z",
        ends_at="2026-08-07T18:00:00Z",
        winner_count=1,
        prize_text="500 credits",
        external_reward={"kind": "currency", "amount": 500},
        message={"components": components},
    )
    draft: UpdateGiveawayRequest = {
        "starts_at": "2026-08-06T18:00:00Z",
        "ends_at": "2026-08-07T18:00:00Z",
        "winner_count": 1,
        "prize_text": "500 credits",
    }
    vt.giveaways.update("e1", **draft)

    # Rejected: a giveaway without prize_text.
    vt.giveaways.create(guild_id="1", starts_at="", ends_at="", winner_count=1)  # type: ignore[call-arg]  # pyright: ignore[reportCallIssue]
    # Rejected: activate on update, it exists on create only.
    vt.giveaways.update("e1", activate=True, **draft)  # type: ignore[call-arg]  # pyright: ignore[reportCallIssue]
    # Rejected: a text item without content.
    text: MessageContainerTextItem = {"type": "TEXT"}  # type: ignore[typeddict-item]  # pyright: ignore[reportAssignmentType]
    print(text)
