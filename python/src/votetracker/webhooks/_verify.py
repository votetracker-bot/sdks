from __future__ import annotations

import hashlib
import hmac
import json
import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal, TypeAlias, TypedDict, Unpack, cast, overload

from ..errors import VoteTrackerError
from .events import WebhookEvent

VerificationFailureReason: TypeAlias = Literal[
    "missing_header",
    "bad_signature",
    "bad_auth_header",
    "timestamp_out_of_tolerance",
    "invalid_payload",
]

DEFAULT_TOLERANCE = 300
MAX_BODY_BYTES = 1024 * 1024


class WebhookVerificationError(VoteTrackerError):
    """A delivery that is not authentic. Answer it with 401, the forwarder does not retry those."""

    reason: VerificationFailureReason

    def __init__(self, reason: VerificationFailureReason, message: str) -> None:
        super().__init__(message)
        self.reason = reason


@dataclass(frozen=True, slots=True)
class VerifiedDelivery:
    event: WebhookEvent
    delivery_id: str | None
    """``X-VT-Delivery-Id``, the same across the attempts of one delivery."""
    attempt: int | None
    """``X-VT-Attempt``, 1 for the first attempt."""


class WebhookAuth(TypedDict, total=False):
    secret: str
    tolerance: int
    auth_header: str
    auth_header_name: str


def validate_auth(auth: WebhookAuth) -> None:
    if ("secret" in auth) == ("auth_header" in auth):
        raise TypeError("pass exactly one of secret or auth_header")
    if not auth.get("secret", auth.get("auth_header")):
        raise ValueError("the webhook secret or auth header value is empty")


def authenticate(
    raw_body: bytes | str,
    headers: Mapping[str, str],
    auth: WebhookAuth,
    now: float | None = None,
) -> VerifiedDelivery:
    validate_auth(auth)
    body = raw_body.encode() if isinstance(raw_body, str) else raw_body
    lowered = {name.lower(): value for name, value in headers.items()}

    if "secret" in auth:
        _verify_signature(
            body,
            lowered,
            auth["secret"],
            auth.get("tolerance", DEFAULT_TOLERANCE),
            time.time() if now is None else now,
        )
    elif "auth_header" in auth:
        name = auth.get("auth_header_name", "Authorization")
        received = lowered.get(name.lower())
        if received is None:
            raise WebhookVerificationError("missing_header", f"Missing {name} header")
        if not verify_auth_header(received, auth["auth_header"]):
            raise WebhookVerificationError("bad_auth_header", "Auth header does not match")

    attempt = lowered.get("x-vt-attempt", "")
    return VerifiedDelivery(
        event=_parse_envelope(body),
        delivery_id=lowered.get("x-vt-delivery-id"),
        attempt=int(attempt) if _is_digits(attempt) else None,
    )


@overload
def verify_delivery(
    raw_body: bytes | str,
    headers: Mapping[str, str],
    *,
    secret: str,
    tolerance: int = DEFAULT_TOLERANCE,
    now: float | None = None,
) -> VerifiedDelivery: ...
@overload
def verify_delivery(
    raw_body: bytes | str,
    headers: Mapping[str, str],
    *,
    auth_header: str,
    auth_header_name: str = "Authorization",
) -> VerifiedDelivery: ...
def verify_delivery(
    raw_body: bytes | str,
    headers: Mapping[str, str],
    *,
    now: float | None = None,
    **auth: Unpack[WebhookAuth],
) -> VerifiedDelivery:
    """Authenticates a forwarding delivery and returns its event.

    Pass ``secret`` for SIGNATURE mode: hex HMAC-SHA256 over ``{timestamp}.{raw_body}``.
    Pass ``auth_header`` for AUTH_HEADER mode, which carries no timestamp and so has no
    replay protection.

    Args:
        raw_body: The request body exactly as received. A parsed and re-serialized body
            breaks the signature.
        headers: Request headers, matched case-insensitively.
        secret: The signing secret of the forwarding target.
        tolerance: Largest accepted difference in seconds between the delivery timestamp and
            now, in both directions.
        now: Current unix time, for tests.
        auth_header: The generated token, with or without its ``Bearer`` prefix.
        auth_header_name: The header carrying the token.

    Raises:
        WebhookVerificationError: The delivery is not authentic or not a forwarding envelope.
    """
    return authenticate(raw_body, headers, auth, now)


def verify_auth_header(received: str | None, expected: str) -> bool:
    """Compares an AUTH_HEADER token in constant time.

    VoteTracker generates the value as ``Bearer vt_...`` and people copy it with or without
    the prefix, so both forms match on either side.
    """
    if received is None or not expected:
        return False
    return _equal(received, expected) or _equal(
        received.removeprefix("Bearer "), expected.removeprefix("Bearer ")
    )


def _verify_signature(
    body: bytes, headers: Mapping[str, str], secret: str, tolerance: int, now: float
) -> None:
    signature = headers.get("x-vt-signature")
    timestamp = headers.get("x-vt-timestamp")
    if signature is None or timestamp is None:
        raise WebhookVerificationError(
            "missing_header", "Missing X-VT-Signature or X-VT-Timestamp header"
        )
    if not _is_digits(timestamp):
        raise WebhookVerificationError(
            "timestamp_out_of_tolerance", "X-VT-Timestamp is not a unix timestamp"
        )
    if abs(now - int(timestamp)) > tolerance:
        raise WebhookVerificationError(
            "timestamp_out_of_tolerance",
            f"Delivery timestamp {timestamp} outside tolerance of {tolerance}s",
        )
    expected = hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256)
    try:
        provided = bytes.fromhex(signature)
    except ValueError:
        provided = b""
    if not hmac.compare_digest(provided, expected.digest()):
        raise WebhookVerificationError("bad_signature", "Signature does not match the body")


def _parse_envelope(body: bytes) -> WebhookEvent:
    try:
        payload = json.loads(body.decode())
    except (ValueError, RecursionError):
        raise WebhookVerificationError(
            "invalid_payload", "Delivery body is not valid JSON"
        ) from None
    envelope = cast("dict[str, object]", payload) if isinstance(payload, dict) else {}
    if not (
        isinstance(envelope.get("event_type"), str) and isinstance(envelope.get("occurred_at"), str)
    ):
        raise WebhookVerificationError(
            "invalid_payload", "Delivery body is not a forwarding envelope"
        )
    return cast("WebhookEvent", envelope)


def _is_digits(value: str) -> bool:
    # str.isdigit alone accepts other Unicode digits, which int() then parses or rejects.
    return value.isascii() and value.isdigit()


def _equal(left: str, right: str) -> bool:
    # surrogatepass: aiohttp decodes undecodable header bytes to lone surrogates.
    return hmac.compare_digest(
        left.encode("utf-8", "surrogatepass"), right.encode("utf-8", "surrogatepass")
    )
