"""Stand-ins for your own code, so the examples type-check."""

from __future__ import annotations


async def already_credited(vote_id: str) -> bool:
    raise NotImplementedError


async def grant_coins(user_id: str, amount: int) -> None:
    raise NotImplementedError


async def already_granted(event_id: str, user_id: str) -> bool:
    raise NotImplementedError


async def grant_reward(user_id: str, reward: object) -> None:
    raise NotImplementedError


async def revoke_reward(user_id: str) -> None:
    raise NotImplementedError


async def grant_external_item(user_id: str, config: object) -> None:
    raise NotImplementedError


async def revoke_external_item(user_id: str, item_id: str) -> None:
    raise NotImplementedError


def grant_coins_blocking(user_id: str, amount: int) -> None:
    raise NotImplementedError
