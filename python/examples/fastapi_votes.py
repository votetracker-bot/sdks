"""Reward voters as they vote, with FastAPI. Serve it with ``uvicorn fastapi_votes:app``."""

from __future__ import annotations

import os

from _app import already_credited, grant_coins
from fastapi import FastAPI

from votetracker.webhooks import VoteCreatedData, VoteCreatedEvent, handle_event
from votetracker.webhooks.starlette import votetracker_webhook


async def on_vote(vote: VoteCreatedData, event: VoteCreatedEvent) -> None:
    # Deliveries can repeat. The vote id is the same in retries and in the votes API.
    if await already_credited(vote["id"]):
        return
    await grant_coins(vote["user_platform_id"], 100 * vote["weight"])
    print(f"{vote['user_platform_id']} voted at {event['occurred_at']}")


app = FastAPI()
app.add_api_route(
    "/webhooks/votetracker",
    votetracker_webhook(
        handle_event({"VOTE_CREATED": on_vote}), secret=os.environ["VT_SIGNING_SECRET"]
    ),
    methods=["POST"],
)
