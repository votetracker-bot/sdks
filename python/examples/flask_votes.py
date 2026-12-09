"""Blocking variant: Flask, ``handle_event_sync`` and the AUTH_HEADER mode."""

from __future__ import annotations

import os

from _app import grant_coins_blocking
from flask import Flask

from votetracker.webhooks import VoteCreatedData, VoteCreatedEvent, handle_event_sync
from votetracker.webhooks.flask import votetracker_webhook


def on_vote(vote: VoteCreatedData, _: VoteCreatedEvent) -> None:
    grant_coins_blocking(vote["user_platform_id"], 100 * vote["weight"])


app = Flask(__name__)
app.add_url_rule(
    "/webhooks/votetracker",
    view_func=votetracker_webhook(
        handle_event_sync({"VOTE_CREATED": on_vote}), auth_header=os.environ["VT_FORWARD_TOKEN"]
    ),
    methods=["POST"],
)
