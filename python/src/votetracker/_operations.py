"""One request builder per OpenAPI operationId, shared by the sync and async clients."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Generic, TypeVar
from urllib.parse import quote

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
    VotePage,
    VoteStatus,
)

T = TypeVar("T")

Query = Mapping[str, str | int]


@dataclass(frozen=True, slots=True)
class Operation(Generic[T]):
    """A request description. ``T`` is the type of the decoded response body."""

    method: str
    path: str
    idempotent: bool
    """Whether a retry after a 5xx or a transport failure is safe."""
    query: Query | None = None
    json: object | None = None
    headers: Mapping[str, str] | None = None


def _path(integration_id: str, *segments: str) -> str:
    quoted = (quote(segment, safe="") for segment in (integration_id, *segments))
    return "/api/v1/integrations/" + "/".join(quoted)


def _query(**params: str | int | None) -> Query:
    return {name: value for name, value in params.items() if value is not None}


def ping_integration_api() -> Operation[Ping]:
    return Operation("GET", "/api/v1/system/ping", idempotent=True)


def list_integration_events(
    integration_id: str,
    *,
    status: GiveawayStatus | None,
    start_date: str | None,
    cursor: str | None,
    limit: int | None,
) -> Operation[GiveawayPage]:
    return Operation(
        "GET",
        _path(integration_id, "events"),
        idempotent=True,
        query=_query(status=status, start_date=start_date, cursor=cursor, limit=limit),
    )


def get_integration_event(integration_id: str, event_id: str) -> Operation[Giveaway]:
    return Operation("GET", _path(integration_id, "events", event_id), idempotent=True)


def create_integration_giveaway(
    integration_id: str, body: CreateGiveawayRequest, idempotency_key: str | None
) -> Operation[Giveaway]:
    return Operation(
        "POST",
        _path(integration_id, "events", "giveaways"),
        idempotent=idempotency_key is not None,
        json=body,
        headers=None if idempotency_key is None else {"Idempotency-Key": idempotency_key},
    )


def update_integration_giveaway(
    integration_id: str, event_id: str, body: UpdateGiveawayRequest
) -> Operation[Giveaway]:
    return Operation("PUT", _path(integration_id, "events", event_id), idempotent=False, json=body)


def activate_integration_giveaway(integration_id: str, event_id: str) -> Operation[Giveaway]:
    return Operation(
        "POST", _path(integration_id, "events", event_id, "activate"), idempotent=False
    )


def cancel_integration_giveaway(
    integration_id: str, event_id: str, cancel_reason: str | None
) -> Operation[Giveaway]:
    return Operation(
        "POST",
        _path(integration_id, "events", event_id, "cancel"),
        idempotent=False,
        json={"cancel_reason": cancel_reason},
    )


def set_integration_giveaway_repeating(
    integration_id: str, event_id: str, repeating: bool
) -> Operation[Giveaway]:
    return Operation(
        "PUT",
        _path(integration_id, "events", event_id, "repeating"),
        idempotent=False,
        json={"repeating": repeating},
    )


def reroll_integration_giveaway_winner(
    integration_id: str, event_id: str, user_platform_id: str, reason: str
) -> Operation[Giveaway]:
    return Operation(
        "POST",
        _path(integration_id, "events", event_id, "winners", user_platform_id, "reroll"),
        idempotent=False,
        json={"reason": reason},
    )


def reroll_integration_giveaway_winners(
    integration_id: str, event_id: str, reason: str
) -> Operation[Giveaway]:
    return Operation(
        "POST",
        _path(integration_id, "events", event_id, "winners", "reroll"),
        idempotent=False,
        json={"reason": reason},
    )


def list_integration_votes(
    integration_id: str, *, start_date: str | None, cursor: str | None, limit: int | None
) -> Operation[VotePage]:
    return Operation(
        "GET",
        _path(integration_id, "votes"),
        idempotent=True,
        query=_query(start_date=start_date, cursor=cursor, limit=limit),
    )


def get_integration_user_vote_status(
    integration_id: str, user_platform_id: str
) -> Operation[VoteStatus]:
    return Operation(
        "GET",
        _path(integration_id, "votes", "users", user_platform_id, "status"),
        idempotent=True,
    )


def get_integration_user_latest_vote(
    integration_id: str, user_platform_id: str
) -> Operation[LatestVote]:
    return Operation(
        "GET",
        _path(integration_id, "votes", "users", user_platform_id, "latest"),
        idempotent=True,
    )


def list_integration_purchases(
    integration_id: str,
    *,
    status: PurchaseStatus | None,
    kind: ShopItemKind | None,
    cursor: str | None,
    limit: int | None,
) -> Operation[PurchasePage]:
    return Operation(
        "GET",
        _path(integration_id, "purchases"),
        idempotent=True,
        query=_query(status=status, kind=kind, cursor=cursor, limit=limit),
    )


def get_integration_purchase(integration_id: str, purchase_id: str) -> Operation[Purchase]:
    return Operation("GET", _path(integration_id, "purchases", purchase_id), idempotent=True)


def deliver_integration_purchase(integration_id: str, purchase_id: str) -> Operation[Purchase]:
    return Operation(
        "POST", _path(integration_id, "purchases", purchase_id, "deliver"), idempotent=True
    )


def refund_integration_purchase(
    integration_id: str, purchase_id: str, reason: str | None
) -> Operation[Purchase]:
    return Operation(
        "POST",
        _path(integration_id, "purchases", purchase_id, "refund"),
        idempotent=True,
        json=None if reason is None else {"reason": reason},
    )
