"""Fulfill developer shop items, on aiohttp (the server discord.py bots already ship)."""

from __future__ import annotations

import os

from _app import grant_external_item, revoke_external_item
from aiohttp import web

from votetracker import AsyncVoteTracker
from votetracker.webhooks import (
    PurchaseCreatedData,
    PurchaseCreatedEvent,
    PurchaseRefundedData,
    PurchaseRefundedEvent,
    handle_event,
)
from votetracker.webhooks.aiohttp import votetracker_webhook

vt = AsyncVoteTracker(
    api_key=os.environ["VT_API_KEY"], integration_id=os.environ["VT_INTEGRATION_ID"]
)


async def on_purchase(purchase: PurchaseCreatedData, _: PurchaseCreatedEvent) -> None:
    if not purchase["requires_fulfillment"]:
        return
    try:
        await grant_external_item(
            purchase["buyer"]["user_platform_id"], purchase["item"].get("external_config")
        )
        await vt.purchases.deliver(purchase["purchase_id"])
    except Exception:
        await vt.purchases.refund(purchase["purchase_id"], reason="fulfillment failed")


async def on_refund(purchase: PurchaseRefundedData, _: PurchaseRefundedEvent) -> None:
    await revoke_external_item(purchase["buyer"]["user_platform_id"], purchase["item"]["public_id"])


app = web.Application()
app.router.add_post(
    "/webhooks/votetracker",
    votetracker_webhook(
        handle_event({"PURCHASE_CREATED": on_purchase, "PURCHASE_REFUNDED": on_refund}),
        secret=os.environ["VT_SIGNING_SECRET"],
    ),
)

if __name__ == "__main__":
    web.run_app(app, port=3000)
