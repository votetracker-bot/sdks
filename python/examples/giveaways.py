"""Run a giveaway and hand out the prizes from the winner webhooks."""

from __future__ import annotations

import asyncio
import os
from datetime import UTC, datetime, timedelta

from _app import already_granted, grant_reward, revoke_reward

from votetracker import AsyncVoteTracker
from votetracker.webhooks import (
    EventWinnerRerolledData,
    EventWinnerRerolledEvent,
    EventWinnersSelectedData,
    EventWinnersSelectedEvent,
    handle_event,
)


def timestamp(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


async def start_daily_giveaway(vt: AsyncVoteTracker) -> None:
    now = datetime.now(UTC)
    giveaway = await vt.giveaways.create(
        idempotency_key=f"daily-{now:%Y-%m-%d}",
        guild_id="610464532967456778",
        announcement_channel_id="763124809637953577",
        starts_at=timestamp(now),
        ends_at=timestamp(now + timedelta(days=1)),
        winner_count=3,
        prize_text="500 credits",
        external_reward={"kind": "currency", "amount": 500},
        activate=True,
    )
    print(giveaway["event_id"], giveaway["status"])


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


async def main() -> None:
    async with AsyncVoteTracker(
        api_key=os.environ["VT_API_KEY"], integration_id=os.environ["VT_INTEGRATION_ID"]
    ) as vt:
        await start_daily_giveaway(vt)


if __name__ == "__main__":
    asyncio.run(main())
