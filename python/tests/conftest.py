from __future__ import annotations

import inspect
import json
from collections.abc import AsyncIterator, Callable, Iterator
from typing import Any, Literal

import httpx2
import pytest

from votetracker import AsyncVoteTracker, VoteTracker

Scripted = httpx2.Response | Exception


def problem(status: int, headers: dict[str, str] | None = None, /, **body: Any) -> httpx2.Response:
    return httpx2.Response(status, json=body, headers=headers)


class Harness:
    """Runs the same scenario against the sync or the async client over a scripted transport."""

    def __init__(self, kind: Literal["sync", "async"], monkeypatch: pytest.MonkeyPatch) -> None:
        self.kind = kind
        self.requests: list[httpx2.Request] = []
        self.sleeps: list[float] = []
        self._script: list[Scripted] = []
        self.transport = httpx2.MockTransport(self._respond)

        async def fake_async_sleep(delay: float) -> None:
            self.sleeps.append(delay)

        monkeypatch.setattr("votetracker._client.time.sleep", self.sleeps.append)
        monkeypatch.setattr("votetracker._client.asyncio.sleep", fake_async_sleep)

    def _respond(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        scripted = self._script.pop(0)
        if isinstance(scripted, Exception):
            raise scripted
        return scripted

    def client(self, *script: Scripted | dict[str, Any], **options: Any) -> Any:
        self._script = [
            httpx2.Response(200, json=item) if isinstance(item, dict) else item for item in script
        ]
        options = {"api_key": "vtk_live_test", "integration_id": "int_1", **options}
        if self.kind == "sync":
            return VoteTracker(**options, http_client=httpx2.Client(transport=self.transport))
        return AsyncVoteTracker(**options, http_client=httpx2.AsyncClient(transport=self.transport))

    @staticmethod
    async def run(result: Any) -> Any:
        return await result if inspect.isawaitable(result) else result

    @staticmethod
    async def collect(items: Iterator[Any] | AsyncIterator[Any]) -> list[Any]:
        if isinstance(items, AsyncIterator):
            return [item async for item in items]
        return list(items)

    async def raises(self, call: Callable[[], Any], error: type[Exception]) -> Any:
        with pytest.raises(error) as caught:
            await self.run(call())
        return caught.value

    def body(self, index: int = 0) -> Any:
        return json.loads(self.requests[index].content)


@pytest.fixture(params=["sync", "async"])
def harness(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> Harness:
    return Harness(request.param, monkeypatch)
