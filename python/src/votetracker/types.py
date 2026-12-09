"""Public names for the API models.

The models are ``TypedDict`` classes generated from the OpenAPI spec: plain dictionaries at
runtime, with wire field names. Timestamps are ISO-8601 strings.
"""

from typing import Literal, TypeAlias

from ._generated.models import (
    ComponentMessage,
    MessageActionRowComponent,
    MessageContainerComponent,
    MessageContainerSeparatorItem,
    MessageContainerTextItem,
    MessageLinkButton,
    MessageMediaGalleryComponent,
    MessageMediaGalleryItem,
    MessageSectionComponent,
    MessageThumbnailAccessory,
    ProblemResponse,
)
from ._generated.models import Components as MessageComponent
from ._generated.models import EventRoleEntryMultiplier as RoleEntryMultiplier
from ._generated.models import IntegrationEventCreateRequest as CreateGiveawayRequest
from ._generated.models import IntegrationEventPageView as GiveawayPage
from ._generated.models import IntegrationEventUpdateRequest as UpdateGiveawayRequest
from ._generated.models import IntegrationEventView as Giveaway
from ._generated.models import IntegrationEventWinnerView as GiveawayWinner
from ._generated.models import IntegrationPurchaseBuyerView as PurchaseBuyer
from ._generated.models import IntegrationPurchaseItemView as PurchaseItem
from ._generated.models import IntegrationPurchasePageView as PurchasePage
from ._generated.models import IntegrationPurchaseView as Purchase
from ._generated.models import IntegrationUserLatestVoteView as LatestVote
from ._generated.models import IntegrationUserVoteStatusView as VoteStatus
from ._generated.models import IntegrationVotePageView as VotePage
from ._generated.models import IntegrationVoteView as Vote
from ._generated.models import Items as ContainerItem
from ._generated.models import PingResponse as Ping

GiveawayStatus: TypeAlias = Literal[
    "DRAFT", "SCHEDULED", "ACTIVE", "COMPLETING", "COMPLETED", "CANCELLED"
]
PurchaseStatus: TypeAlias = Literal["PROCESSING", "PENDING_CLAIM", "COMPLETED", "FAILED"]
ShopItemKind: TypeAlias = Literal[
    "ROLE_PERMANENT", "ROLE_TEMP", "STREAK_FREEZE", "GIVEAWAY_ENTRIES", "CUSTOM", "DEVELOPER"
]
ErrorCode: TypeAlias = Literal[
    "UNAUTHORIZED",
    "FORBIDDEN",
    "BAD_REQUEST",
    "NOT_FOUND",
    "RATE_LIMIT_EXCEEDED",
    "PREMIUM_REQUIRED",
    "CONFLICT",
    "SERVICE_UNAVAILABLE",
    "INTERNAL_ERROR",
    "REQUEST_FAILED",
]

__all__ = [
    "ComponentMessage",
    "ContainerItem",
    "CreateGiveawayRequest",
    "ErrorCode",
    "Giveaway",
    "GiveawayPage",
    "GiveawayStatus",
    "GiveawayWinner",
    "LatestVote",
    "MessageActionRowComponent",
    "MessageComponent",
    "MessageContainerComponent",
    "MessageContainerSeparatorItem",
    "MessageContainerTextItem",
    "MessageLinkButton",
    "MessageMediaGalleryComponent",
    "MessageMediaGalleryItem",
    "MessageSectionComponent",
    "MessageThumbnailAccessory",
    "Ping",
    "ProblemResponse",
    "Purchase",
    "PurchaseBuyer",
    "PurchaseItem",
    "PurchasePage",
    "PurchaseStatus",
    "RoleEntryMultiplier",
    "ShopItemKind",
    "UpdateGiveawayRequest",
    "Vote",
    "VotePage",
    "VoteStatus",
]
