from __future__ import annotations

import hashlib
import hmac
import json
from pathlib import Path
from typing import Any, get_type_hints

import pytest

from votetracker import VoteTrackerError
from votetracker.webhooks import (
    KNOWN_EVENT_TYPES,
    VerifiedDelivery,
    WebhookVerificationError,
    events,
    is_known_event,
    verify_auth_header,
    verify_delivery,
)

VECTORS: dict[str, dict[str, Any]] = {
    path.stem: json.loads(path.read_text())
    for path in sorted((Path(__file__).parents[2] / "fixtures" / "vectors").glob("*.json"))
}
EVENT_CREATED = VECTORS["event_created"]

TEST_BODY = json.dumps(
    {"event_type": "WEBHOOK_TEST", "occurred_at": "2026-01-01T00:00:00Z", "data": {}}
)
GENERATED_TOKEN = "Bearer vt_0123456789abcdef"


def verify(vector: dict[str, Any], **overrides: Any) -> VerifiedDelivery:
    options = {
        "raw_body": vector["raw_body"],
        "headers": vector["headers"],
        "secret": vector["secret"],
        "now": vector["timestamp"],
        **overrides,
    }
    return verify_delivery(options.pop("raw_body"), options.pop("headers"), **options)


def reason_of(**overrides: Any) -> str:
    with pytest.raises(WebhookVerificationError) as caught:
        verify(EVENT_CREATED, **overrides)
    return caught.value.reason


def sign(body: bytes, secret: str, timestamp: int) -> dict[str, str]:
    digest = hmac.new(secret.encode(), f"{timestamp}.".encode() + body, hashlib.sha256)
    return {"X-VT-Signature": digest.hexdigest(), "X-VT-Timestamp": str(timestamp)}


def test_fixtures_are_present() -> None:
    assert len(VECTORS) == 11


@pytest.mark.parametrize("name", VECTORS)
def test_accepts_shared_vector(name: str) -> None:
    vector = VECTORS[name]
    delivery = verify(vector)

    assert delivery.event == json.loads(vector["raw_body"])
    assert delivery.delivery_id == f"fix-{name}"
    assert delivery.attempt == 1


@pytest.mark.parametrize("name", [name for name in VECTORS if name != "unknown_event"])
def test_event_types_match_the_shared_vectors(name: str) -> None:
    event = verify(VECTORS[name]).event
    assert is_known_event(event)

    words = event["event_type"].title().replace("_", "")
    for payload, model in (
        (event, getattr(events, f"{words}Event")),
        (event["data"], getattr(events, f"{words}Data")),
    ):
        assert model.__required_keys__ <= payload.keys() <= get_type_hints(model).keys()


def test_unknown_event_types_are_returned_not_rejected() -> None:
    event = verify(VECTORS["unknown_event"]).event

    assert event["event_type"] == "EVENT_SOMETHING_NEW"
    assert event["event_type"] not in KNOWN_EVENT_TYPES
    assert not is_known_event(event)
    assert event["data"] == {"event_id": "evt_pub_1234567890", "shiny": True}


def test_user_data_keys_arrive_verbatim() -> None:
    vote: Any = verify(VECTORS["vote_created"]).event["data"]
    purchase: Any = verify(VECTORS["purchase_created"]).event["data"]

    assert vote["query"] == {"guild_id": "811261515891474442", "source": "vote-command"}
    assert purchase["item"]["external_config"] == {"role_id": "1470745867945513004"}


def test_accepts_bytes_and_mixed_case_header_names() -> None:
    headers = {name.upper(): value for name, value in EVENT_CREATED["headers"].items()}
    delivery = verify(EVENT_CREATED, raw_body=EVENT_CREATED["raw_body"].encode(), headers=headers)

    assert delivery.event["event_type"] == "EVENT_CREATED"


def test_accepts_uppercase_hex_signature() -> None:
    headers = EVENT_CREATED["headers"] | {
        "x-vt-signature": EVENT_CREATED["signature"].upper(),
    }
    assert verify(EVENT_CREATED, headers=headers).attempt == 1


def test_delivery_metadata_is_optional() -> None:
    headers = sign(TEST_BODY.encode(), "s3cret", 1785950000) | {"X-VT-Attempt": "two"}
    delivery = verify_delivery(TEST_BODY, headers, secret="s3cret", now=1785950000)

    assert (delivery.delivery_id, delivery.attempt) == (None, None)


def test_rejects_tampered_body() -> None:
    tampered = EVENT_CREATED["raw_body"].replace('"winner_count":1', '"winner_count":100')
    assert tampered != EVENT_CREATED["raw_body"]
    assert reason_of(raw_body=tampered) == "bad_signature"


def test_rejects_wrong_secret() -> None:
    assert reason_of(secret="not-the-secret") == "bad_signature"


@pytest.mark.parametrize("signature", ["abcd", "zz", "", "é" * 64, "\udcff" * 64])
def test_rejects_malformed_signature(signature: str) -> None:
    headers = EVENT_CREATED["headers"] | {"x-vt-signature": signature}
    assert reason_of(headers=headers) == "bad_signature"


@pytest.mark.parametrize("offset", [301, -301])
def test_rejects_timestamp_outside_tolerance(offset: int) -> None:
    assert reason_of(now=EVENT_CREATED["timestamp"] + offset) == "timestamp_out_of_tolerance"


@pytest.mark.parametrize("offset", [300, -300])
def test_accepts_timestamp_at_the_tolerance_edge(offset: int) -> None:
    assert verify(EVENT_CREATED, now=EVENT_CREATED["timestamp"] + offset).attempt == 1


def test_tolerance_is_configurable() -> None:
    assert reason_of(now=EVENT_CREATED["timestamp"] + 11, tolerance=10) == (
        "timestamp_out_of_tolerance"
    )


@pytest.mark.parametrize("timestamp", ["", "soon", "1785950000.5", "-1785950000", "١٧٨٥٩٥٠٠٠٠"])
def test_rejects_timestamp_that_is_not_ascii_digits(timestamp: str) -> None:
    headers = EVENT_CREATED["headers"] | {"x-vt-timestamp": timestamp}
    assert reason_of(headers=headers) == "timestamp_out_of_tolerance"


@pytest.mark.parametrize("missing", ["x-vt-signature", "x-vt-timestamp"])
def test_rejects_missing_signature_headers(missing: str) -> None:
    headers = {k: v for k, v in EVENT_CREATED["headers"].items() if k != missing}
    assert reason_of(headers=headers) == "missing_header"


def test_rejects_bytes_prepended_to_the_signed_body() -> None:
    headers = sign(TEST_BODY.encode(), "s3cret", 1785950000)

    with pytest.raises(WebhookVerificationError) as caught:
        verify_delivery(
            b"\xef\xbb\xbf" + TEST_BODY.encode(), headers, secret="s3cret", now=1785950000
        )
    assert caught.value.reason == "bad_signature"


@pytest.mark.parametrize(
    "body",
    [
        b"not json",
        b"\xff\xfe",
        b"\xef\xbb\xbf{}",
        b"[]",
        b"null",
        b"{}",
        b'{"event_type": 1, "occurred_at": "2026-01-01T00:00:00Z"}',
        b'{"event_type": "WEBHOOK_TEST"}',
        b"[" * 100_000,
    ],
    ids=[
        "garbage",
        "not utf-8",
        "byte order mark",
        "array",
        "null",
        "empty object",
        "event_type not a string",
        "no occurred_at",
        "nesting bomb",
    ],
)
def test_authentic_body_that_is_not_an_envelope(body: bytes) -> None:
    headers = sign(body, "s3cret", 1785950000)

    with pytest.raises(WebhookVerificationError) as caught:
        verify_delivery(body, headers, secret="s3cret", now=1785950000)
    assert caught.value.reason == "invalid_payload"


def test_forged_body_is_rejected_before_it_is_parsed() -> None:
    headers = sign(b"{}", "s3cret", 1785950000)

    with pytest.raises(WebhookVerificationError) as caught:
        verify_delivery(b"not json", headers, secret="s3cret", now=1785950000)
    assert caught.value.reason == "bad_signature"


@pytest.mark.parametrize("configured", [GENERATED_TOKEN, "vt_0123456789abcdef"])
@pytest.mark.parametrize("received", [GENERATED_TOKEN, "vt_0123456789abcdef"])
def test_auth_header_matches_with_or_without_bearer_prefix(configured: str, received: str) -> None:
    delivery = verify_delivery(TEST_BODY, {"Authorization": received}, auth_header=configured)

    assert delivery.event["event_type"] == "WEBHOOK_TEST"


@pytest.mark.parametrize("wrong", ["Bearer vt_wrong", "vt_wrong", "", "\udcff"])
def test_auth_header_rejects_wrong_token(wrong: str) -> None:
    with pytest.raises(WebhookVerificationError) as caught:
        verify_delivery(TEST_BODY, {"authorization": wrong}, auth_header=GENERATED_TOKEN)
    assert caught.value.reason == "bad_auth_header"


def test_auth_header_custom_name() -> None:
    delivery = verify_delivery(
        TEST_BODY, {"x-my-token": "tok"}, auth_header="tok", auth_header_name="X-My-Token"
    )
    assert delivery.event["event_type"] == "WEBHOOK_TEST"

    with pytest.raises(WebhookVerificationError) as caught:
        verify_delivery(
            TEST_BODY, {"authorization": "tok"}, auth_header="tok", auth_header_name="X-My-Token"
        )
    assert caught.value.reason == "missing_header"


def test_auth_header_mode_ignores_signature_headers() -> None:
    headers = {"authorization": "tok", "x-vt-signature": "00", "x-vt-timestamp": "1"}

    assert verify_delivery(TEST_BODY, headers, auth_header="tok").event["data"] == {}


def test_verify_auth_header() -> None:
    assert verify_auth_header("tok", "tok")
    assert not verify_auth_header("tok", "other")
    assert not verify_auth_header(None, "tok")
    assert not verify_auth_header("", "")


def test_empty_secret_or_token_is_a_configuration_error() -> None:
    with pytest.raises(ValueError, match="empty"):
        verify_delivery(TEST_BODY, {}, secret="")
    with pytest.raises(ValueError, match="empty"):
        verify_delivery(TEST_BODY, {"authorization": ""}, auth_header="")


def test_exactly_one_auth_mode_is_required() -> None:
    both: Any = {"secret": "s3cret", "auth_header": "tok"}
    neither: Any = {}

    with pytest.raises(TypeError, match="exactly one"):
        verify_delivery(TEST_BODY, {"authorization": "tok"}, **both)
    with pytest.raises(TypeError, match="exactly one"):
        verify_delivery(TEST_BODY, {}, **neither)


def test_verification_error_is_a_votetracker_error() -> None:
    assert issubclass(WebhookVerificationError, VoteTrackerError)
