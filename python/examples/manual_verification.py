"""Any other framework: verify the raw body yourself, then narrow the event."""

from __future__ import annotations

import os
from collections.abc import Mapping

from votetracker.webhooks import WebhookVerificationError, is_known_event, verify_delivery


def receive(raw_body: bytes, headers: Mapping[str, str]) -> int:
    """Returns the HTTP status to answer with."""
    try:
        delivery = verify_delivery(raw_body, headers, secret=os.environ["VT_SIGNING_SECRET"])
    except WebhookVerificationError:
        return 401

    event = delivery.event
    if not is_known_event(event):
        print(f"unmodeled event {event['event_type']}")
    elif event["event_type"] == "VOTE_CREATED":
        print(f"vote {event['data']['id']}, attempt {delivery.attempt}")
    elif event["event_type"] == "EVENT_WINNERS_SELECTED":
        print([winner["user_platform_id"] for winner in event["data"]["winners"]])
    return 204
