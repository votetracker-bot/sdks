"""Forwarding webhook payloads, written from the forwarding guide.

https://developer.votetracker.bot/docs/forwarding

Field names are the wire names. ``external_reward``, ``external_config`` and ``query`` are
user data and arrive verbatim. Event types this version does not model are typed as
:class:`UnknownEvent`.
"""

from __future__ import annotations

from typing import Any, Literal, NotRequired, TypeAlias, TypedDict, TypeGuard, get_args

ProjectType: TypeAlias = Literal["BOT", "GAME", "SERVER"]


class WebhookWinner(TypedDict):
    user_platform_id: str
    """Id on the voting platform: Discord snowflake for BOT and SERVER, Roblox id for GAME."""
    rank: int
    """1 is the top winner. A reroll replaces the winner at the same rank."""
    entries_at_draw: int
    discord_id: NotRequired[str | None]
    """Discord snowflake to ping, DM or grant roles to.

    Equals ``user_platform_id`` for BOT and SERVER projects. For GAME projects it is the linked
    Discord account, null or absent when the voter never linked one.
    """
    user_name: NotRequired[str | None]


class _GiveawayData(TypedDict):
    event_id: str
    guild_id: str
    type: str
    prize_text: str
    project_platform_id: str
    project_type: ProjectType
    project_name: NotRequired[str | None]


class VoteCreatedData(TypedDict):
    id: str
    """Canonical vote id, the same in forwarding retries and the votes API. Dedupe on it."""
    vote_type: str
    """``VOTE_CREATE`` or ``WEBHOOK_TEST`` today."""
    user_platform_id: str
    project_platform_id: str
    project_type: ProjectType
    project_name: NotRequired[str | None]
    weight: int
    vote_expires_at: NotRequired[str | None]
    streak_current: NotRequired[int | None]
    is_test: bool
    query: NotRequired[dict[str, str]]
    """Query parameters from the vote link. Present only when the vote carried any."""


class VoteCreatedEvent(TypedDict):
    event_type: Literal["VOTE_CREATED"]
    occurred_at: str
    data: VoteCreatedData


class EventCreatedData(_GiveawayData):
    starts_at: str
    ends_at: str
    winner_count: int
    base_entries_per_vote: int
    external_reward: NotRequired[Any]
    """Owner-defined reward payload. Absent when not configured."""
    prize_image_url: NotRequired[str | None]
    is_test: bool


class EventCreatedEvent(TypedDict):
    event_type: Literal["EVENT_CREATED"]
    occurred_at: str
    data: EventCreatedData


class EventActivatedData(_GiveawayData):
    starts_at: str
    ends_at: str
    winner_count: int
    base_entries_per_vote: int
    is_test: bool


class EventActivatedEvent(TypedDict):
    event_type: Literal["EVENT_ACTIVATED"]
    occurred_at: str
    data: EventActivatedData


class EventCancelledData(_GiveawayData):
    cancel_reason: NotRequired[str | None]
    cancelled_at: str
    is_test: bool


class EventCancelledEvent(TypedDict):
    event_type: Literal["EVENT_CANCELLED"]
    occurred_at: str
    data: EventCancelledData


class EventCompletedData(_GiveawayData):
    ended_at: str
    is_test: bool
    total_entries: int
    winners: list[WebhookWinner]


class EventCompletedEvent(TypedDict):
    event_type: Literal["EVENT_COMPLETED"]
    occurred_at: str
    data: EventCompletedData


class EventWinnersSelectedData(_GiveawayData):
    total_entries: int
    winners: list[WebhookWinner]
    external_reward: NotRequired[Any]
    """Owner-defined reward payload. Absent when not configured."""
    selected_at: str
    is_test: bool


class EventWinnersSelectedEvent(TypedDict):
    event_type: Literal["EVENT_WINNERS_SELECTED"]
    occurred_at: str
    data: EventWinnersSelectedData


class WinnerReroll(TypedDict):
    rank: int
    previous_winner: WebhookWinner
    new_winner: WebhookWinner


class EventWinnerRerolledData(_GiveawayData):
    total_entries: int
    rerolls: list[WinnerReroll]
    """Revoke each ``previous_winner``'s reward and grant it to the matching ``new_winner``."""
    winners: list[WebhookWinner]
    """Full winner list after the reroll."""
    reason: NotRequired[str | None]
    external_reward: NotRequired[Any]
    rerolled_at: str


class EventWinnerRerolledEvent(TypedDict):
    event_type: Literal["EVENT_WINNER_REROLLED"]
    occurred_at: str
    data: EventWinnerRerolledData


class WebhookBuyer(TypedDict):
    user_platform_id: str


class WebhookCurrency(TypedDict):
    name: str
    emoji: NotRequired[str | None]


class PurchaseCreatedItem(TypedDict):
    public_id: str
    name: str
    kind: str
    external_config: NotRequired[dict[str, Any] | None]
    """Developer-defined fulfillment config. Absent when none was set."""


class PurchaseCreatedData(TypedDict):
    purchase_id: str
    item: PurchaseCreatedItem
    buyer: WebhookBuyer
    price_paid: int
    currency: WebhookCurrency
    guild_id: str
    requires_fulfillment: bool
    fulfill_deadline_at: NotRequired[str | None]
    """When the automatic refund runs. Present only on purchases that require fulfillment."""
    purchased_at: str


class PurchaseCreatedEvent(TypedDict):
    event_type: Literal["PURCHASE_CREATED"]
    occurred_at: str
    data: PurchaseCreatedData


class PurchaseRefundedItem(TypedDict):
    public_id: str
    name: str


class PurchaseRefundedData(TypedDict):
    purchase_id: str
    item: PurchaseRefundedItem
    buyer: WebhookBuyer
    price_refunded: int
    reason: str
    """``FULFILLMENT_TIMEOUT``, ``DEVELOPER_REFUND`` or ``ROLE_GRANT_BLOCKED`` today."""
    guild_id: str
    refunded_at: str


class PurchaseRefundedEvent(TypedDict):
    event_type: Literal["PURCHASE_REFUNDED"]
    occurred_at: str
    data: PurchaseRefundedData


class WebhookTestData(TypedDict):
    delivery_id: str


class WebhookTestEvent(TypedDict):
    event_type: Literal["WEBHOOK_TEST"]
    occurred_at: str
    data: WebhookTestData


class UnknownEvent(TypedDict):
    """An event type this SDK version does not model."""

    event_type: str
    occurred_at: str
    data: Any


KnownWebhookEvent: TypeAlias = (
    VoteCreatedEvent
    | EventCreatedEvent
    | EventActivatedEvent
    | EventCancelledEvent
    | EventCompletedEvent
    | EventWinnersSelectedEvent
    | EventWinnerRerolledEvent
    | PurchaseCreatedEvent
    | PurchaseRefundedEvent
    | WebhookTestEvent
)
WebhookEvent: TypeAlias = KnownWebhookEvent | UnknownEvent

KnownEventType: TypeAlias = Literal[
    "VOTE_CREATED",
    "EVENT_CREATED",
    "EVENT_ACTIVATED",
    "EVENT_CANCELLED",
    "EVENT_COMPLETED",
    "EVENT_WINNERS_SELECTED",
    "EVENT_WINNER_REROLLED",
    "PURCHASE_CREATED",
    "PURCHASE_REFUNDED",
    "WEBHOOK_TEST",
]
KNOWN_EVENT_TYPES: frozenset[str] = frozenset(get_args(KnownEventType))


def is_known_event(event: WebhookEvent) -> TypeGuard[KnownWebhookEvent]:
    """Narrows away :class:`UnknownEvent`, so a match on ``event_type`` types ``data``."""
    return event["event_type"] in KNOWN_EVENT_TYPES
