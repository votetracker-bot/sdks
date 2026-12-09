# votetracker

Official Python SDK for the [VoteTracker](https://votetracker.bot) public API and webhook forwarding.

React to votes in real time, run giveaways from your own code, and hand out rewards automatically from typed, verified webhooks.

- One runtime dependency (`httpx2`). The webhook module needs only the standard library.
- A blocking client and an asyncio client with the same methods.
- Fully typed for mypy and pyright. Models are generated from the published OpenAPI spec, so the client matches the API exactly.

## Install

```sh
pip install votetracker
```

Python 3.11 or newer.

## Setup

Everything is configured in the [dashboard](https://votetracker.bot/dashboard/api):

1. Create an API key with the scopes you need (`votes:read`, `events:read`, and `events:write` for giveaway writes, `purchases:read` and `purchases:write` for developer shop item fulfillment).
2. To receive webhooks, add a forwarding target: your publicly reachable endpoint URL, the auth mode (SIGNATURE recommended), and the event types you want. Copy the signing secret or token when it is shown. It appears once.

## Quick start: reward voters as they vote

Every vote reaches your endpoint as a signed `VOTE_CREATED` delivery. With FastAPI:

```python
import os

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
```

`handle_event` calls each callback with the event's `data`, typed for that event, and the whole event (with `event_type` and `occurred_at`) as the second argument. Callbacks can be plain or async functions.

Payloads are plain dictionaries with the field names of the wire format, so the [forwarding guide](https://developer.votetracker.bot/docs/forwarding) reads one to one. The types are `TypedDict` classes: your editor completes the keys and your type checker catches typos, and nothing is validated at runtime, so a field or event type added later never breaks a deployed bot.

## Run giveaways and hand out the prizes

Attach any JSON you like as `external_reward`. VoteTracker stores it, never shows it in Discord, and echoes it back verbatim when winners are drawn, so your bot knows exactly what to grant.

```python
import os
from datetime import UTC, datetime, timedelta

from votetracker import AsyncVoteTracker

vt = AsyncVoteTracker(
    api_key=os.environ["VT_API_KEY"],  # needs events:write for writes
    integration_id="your-integration-id",
)


def timestamp(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


now = datetime.now(UTC)
await vt.giveaways.create(
    idempotency_key=f"daily-{now:%Y-%m-%d}",  # makes retries safe
    guild_id="610464532967456778",
    announcement_channel_id="763124809637953577",
    starts_at=timestamp(now),
    ends_at=timestamp(now + timedelta(days=1)),
    winner_count=3,
    prize_text="500 credits",
    external_reward={"kind": "currency", "amount": 500},
    activate=True,
)
```

Then grant on `EVENT_WINNERS_SELECTED`, and follow rerolls so the right people keep the prize:

```python
from votetracker.webhooks import (
    EventWinnerRerolledData,
    EventWinnerRerolledEvent,
    EventWinnersSelectedData,
    EventWinnersSelectedEvent,
    handle_event,
)


async def on_winners(giveaway: EventWinnersSelectedData, _: EventWinnersSelectedEvent) -> None:
    for winner in giveaway["winners"]:
        if await already_granted(giveaway["event_id"], winner["user_platform_id"]):
            continue
        discord_id = winner.get("discord_id") or winner["user_platform_id"]
        await grant_reward(discord_id, giveaway.get("external_reward"))


async def on_reroll(giveaway: EventWinnerRerolledData, _: EventWinnerRerolledEvent) -> None:
    for reroll in giveaway["rerolls"]:
        await revoke_reward(reroll["previous_winner"]["user_platform_id"])
        await grant_reward(
            reroll["new_winner"]["user_platform_id"], giveaway.get("external_reward")
        )


handler = handle_event({"EVENT_WINNERS_SELECTED": on_winners, "EVENT_WINNER_REROLLED": on_reroll})
```

For `GAME` projects `user_platform_id` is the Roblox id and `discord_id` is the linked Discord account (null when the voter never linked one). Act on Discord through `discord_id`.

## Fulfill developer shop items

Every shop purchase arrives as `PURCHASE_CREATED`, and the ones with `requires_fulfillment` are yours to resolve. Fulfill the item yourself, then call `deliver`. If fulfillment does not happen before `fulfill_deadline_at`, VoteTracker refunds the purchase automatically and sends `PURCHASE_REFUNDED`.

```python
from votetracker.webhooks import (
    PurchaseCreatedData,
    PurchaseCreatedEvent,
    PurchaseRefundedData,
    PurchaseRefundedEvent,
    handle_event,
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


handler = handle_event({"PURCHASE_CREATED": on_purchase, "PURCHASE_REFUNDED": on_refund})
```

`deliver` is idempotent, so call it again freely once fulfillment succeeded. Both `deliver` and `refund` raise a 409 `APIError` when the purchase was already resolved the other way (`purchase_already_refunded`, `purchase_already_delivered`) or when the item does not require external fulfillment (`purchase_not_developer_item`).

## Webhook events

| Event | Fires when | Key fields |
|---|---|---|
| `VOTE_CREATED` | someone votes | `id`, `user_platform_id`, `weight`, `query`, `is_test` |
| `EVENT_CREATED` | a giveaway is announced | `event_id`, `prize_text`, `external_reward`, `prize_image_url` |
| `EVENT_ACTIVATED` | a giveaway announcement is (re)published | `event_id`, `starts_at`, `ends_at`, `winner_count` |
| `EVENT_COMPLETED` | a giveaway ends | `event_id`, `total_entries`, `winners` |
| `EVENT_WINNERS_SELECTED` | winners are drawn | `winners`, `external_reward`, `selected_at` |
| `EVENT_WINNER_REROLLED` | a winner is replaced | `rerolls`, `winners`, `reason` |
| `EVENT_CANCELLED` | a giveaway is cancelled | `event_id`, `cancel_reason`, `cancelled_at` |
| `PURCHASE_CREATED` | someone buys a shop item | `purchase_id`, `item`, `buyer`, `requires_fulfillment`, `fulfill_deadline_at` |
| `PURCHASE_REFUNDED` | a purchase is refunded | `purchase_id`, `price_refunded`, `reason` |
| `WEBHOOK_TEST` | you send a test from the dashboard | `delivery_id` |

The adapters respond for you: `204` on success, `401` when verification fails (VoteTracker does not retry forged requests), `500` when your handler raises, so the delivery is retried with backoff. Only mark work done after it succeeded.

New event types never break an old SDK. Events without a callback are ignored, and `handle_event(..., on_unknown=...)` sees anything this version does not model.

Prefer handling the event yourself? Narrow with `is_known_event` first, then branch on `event_type`:

```python
from votetracker.webhooks import is_known_event

event = delivery.event
if not is_known_event(event):
    print(f"unmodeled event {event['event_type']}")
elif event["event_type"] == "EVENT_WINNERS_SELECTED":
    print([winner["user_platform_id"] for winner in event["data"]["winners"]])
```

## Both forwarding auth modes

Pick the mode in your forwarding configuration and pass the matching argument.

```python
# SIGNATURE (recommended): HMAC over the body, with replay protection.
votetracker_webhook(handler, secret=os.environ["VT_SIGNING_SECRET"])

# AUTH_HEADER: VoteTracker sends the generated "Bearer vt_..." value in the
# Authorization header, or in the header name you configured. Your configured
# value matches with or without the Bearer prefix.
votetracker_webhook(handler, auth_header=os.environ["VT_FORWARD_TOKEN"])
votetracker_webhook(handler, auth_header=token, auth_header_name="X-My-Token")
```

AUTH_HEADER carries no timestamp and therefore no replay protection. Prefer SIGNATURE when you can.

## Framework adapters

Each adapter module exports `votetracker_webhook` with the same arguments. The frameworks are not dependencies of this package. An adapter imports its framework, which your app already has installed.

Starlette (the FastAPI variant is in the quick start):

```python
from starlette.applications import Starlette
from starlette.routing import Route

from votetracker.webhooks.starlette import votetracker_webhook

endpoint = votetracker_webhook(handler, secret=secret)
app = Starlette(routes=[Route("/webhooks/votetracker", endpoint, methods=["POST"])])
```

aiohttp, which discord.py bots already ship:

```python
from aiohttp import web

from votetracker.webhooks.aiohttp import votetracker_webhook

app = web.Application()
app.router.add_post("/webhooks/votetracker", votetracker_webhook(handler, secret=secret))
```

Flask is blocking, so it pairs with `handle_event_sync` and plain callbacks:

```python
from flask import Flask

from votetracker.webhooks import handle_event_sync
from votetracker.webhooks.flask import votetracker_webhook

app = Flask(__name__)
app.add_url_rule(
    "/webhooks/votetracker",
    view_func=votetracker_webhook(handle_event_sync({"VOTE_CREATED": on_vote}), secret=secret),
    methods=["POST"],
)
```

Any other framework: give `verify_delivery` the raw body and the headers.

```python
from votetracker.webhooks import WebhookVerificationError, verify_delivery

try:
    delivery = verify_delivery(raw_body, headers, secret=os.environ["VT_SIGNING_SECRET"])
except WebhookVerificationError:
    ...  # answer 401
delivery.event, delivery.delivery_id, delivery.attempt
```

`raw_body` must be the bytes exactly as received. A body that was parsed and serialized again no longer matches the signature.

## The rest of the API

```python
vt.giveaways.list(status="ACTIVE")
vt.giveaways.get(event_id)
vt.giveaways.update(event_id, **body)  # drafts only, full replace
vt.giveaways.activate(event_id)
vt.giveaways.cancel(event_id, cancel_reason="...")
vt.giveaways.set_repeating(event_id, True)
vt.giveaways.reroll_winner(event_id, user_platform_id, reason="...")
vt.giveaways.reroll_all_winners(event_id, reason="...")

vt.votes.list(start_date="2026-08-01T00:00:00Z")  # last 7 days
vt.votes.user_status(user_platform_id)
vt.votes.user_latest(user_platform_id)

vt.purchases.list(status="PENDING_CLAIM")
vt.purchases.get(purchase_id)
vt.purchases.deliver(purchase_id)  # idempotent
vt.purchases.refund(purchase_id, reason="...")

vt.ping()
```

Cursor pagination is handled by the iterators (giveaways and purchases newest first, votes oldest first, matching how the API pages):

```python
for giveaway in vt.giveaways.iterate(status="COMPLETED"):
    ...
for vote in vt.votes.iterate(start_date=start_date):
    ...
for purchase in vt.purchases.iterate(status="COMPLETED"):
    ...
```

`update` replaces the whole configuration: omitted fields are cleared, including `external_reward`. Send the complete desired state, not a patch.

Responses are dictionaries typed by the classes in `votetracker.types` (`Giveaway`, `Vote`, `Purchase`, the message component types and so on). Timestamps are ISO-8601 strings in UTC.

## Sync and async

`VoteTracker` blocks, `AsyncVoteTracker` is for asyncio. Both take the same arguments and have the same methods. On the async client every call is awaited and the iterators are used with `async for`.

```python
from votetracker import AsyncVoteTracker, VoteTracker

with VoteTracker(api_key=api_key, integration_id=integration_id) as vt:
    status = vt.votes.user_status("223456683337318402")
    print(status["has_voted"], status["next_vote_at"])

async with AsyncVoteTracker(api_key=api_key, integration_id=integration_id) as vt:
    status = await vt.votes.user_status("223456683337318402")
    async for vote in vt.votes.iterate():
        print(vote["voter_platform_id"], vote["weight"])
```

A long-lived bot can skip the context manager, keep one client for its lifetime and call `close()` (or `await vt.aclose()`) on shutdown.

## Errors and retries

Non-2xx responses raise `APIError` with `status`, a stable `error_code`, `detail` and `trace_id`. Quote the `trace_id` in support requests, it identifies the exact call. Network failures and timeouts raise `APIConnectionError`. Both derive from `VoteTrackerError`.

```python
from votetracker import APIError

try:
    vt.giveaways.set_repeating(event_id, True)
except APIError as error:
    if error.error_code != "PREMIUM_REQUIRED":
        raise
    # feature gate, not a bug
```

Retries are on by default and correctness-first: `429` is always retried honoring `Retry-After` (the request was not executed), network errors and `5xx` are retried for reads, and for writes only when the call is idempotent (`deliver`, `refund`, and `create` with an `idempotency_key`). Turn them off with `retry=False` or tune them with `retry=Retry(max_attempts=5)`. `vt.last_rate_limit` holds the latest `RateLimit-*` headers.

## Notes

- `vt.request(method, path, ...)` sends a call the SDK does not wrap yet, with the same auth, retries and errors.
- Pass `http_client=httpx2.Client(...)` (or `httpx2.AsyncClient`) for proxies, custom transports or connection limits.
- One naming quirk inherited from the API: the votes list calls the voter `voter_platform_id`, webhooks and the per-user endpoints say `user_platform_id`. Same identifier.
- Runnable versions of the snippets above are in [examples](https://github.com/votetracker-bot/sdks/tree/master/python/examples).

## Documentation

- [API reference](https://developer.votetracker.bot/docs)
- [Giveaways guide](https://developer.votetracker.bot/docs/giveaways)
- [Shop economy guide](https://developer.votetracker.bot/docs/economy)
- [Webhook forwarding guide](https://developer.votetracker.bot/docs/forwarding)
- [Support server](https://votetracker.bot/support)

## License

MIT
