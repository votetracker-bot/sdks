from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient as AiohttpClient
from aiohttp.test_utils import TestServer
from fastapi import FastAPI
from flask import Flask
from starlette.applications import Starlette
from starlette.routing import Route
from starlette.testclient import TestClient as StarletteClient

from votetracker.webhooks import VerifiedDelivery, handle_event, handle_event_sync
from votetracker.webhooks import aiohttp as aiohttp_adapter
from votetracker.webhooks import flask as flask_adapter
from votetracker.webhooks import starlette as starlette_adapter

VECTOR: dict[str, Any] = json.loads(
    (Path(__file__).parents[2] / "fixtures" / "vectors" / "vote_created.json").read_text()
)
BODY: bytes = VECTOR["raw_body"].encode()
HEADERS: dict[str, str] = VECTOR["headers"]
SIGNATURE: dict[str, Any] = {"secret": VECTOR["secret"], "tolerance": 10**10}
PATH = "/webhooks/votetracker"


class Recorder:
    def __init__(self) -> None:
        self.deliveries: list[VerifiedDelivery] = []
        self.failure: Exception | None = None

    def sync(self, delivery: VerifiedDelivery) -> None:
        self.deliveries.append(delivery)
        if self.failure:
            raise self.failure

    async def asynchronous(self, delivery: VerifiedDelivery) -> None:
        self.sync(delivery)


Post = Any


@pytest.fixture
def recorder() -> Recorder:
    return Recorder()


def starlette_post(recorder: Recorder, auth: dict[str, Any]) -> Post:
    endpoint = starlette_adapter.votetracker_webhook(recorder.asynchronous, **auth)
    client = StarletteClient(
        Starlette(routes=[Route(PATH, endpoint, methods=["POST"])]),
        raise_server_exceptions=False,
    )

    async def post(body: bytes, headers: dict[str, str]) -> tuple[int, bytes]:
        response = client.post(PATH, content=body, headers=headers)
        return response.status_code, response.content

    return post


def fastapi_post(recorder: Recorder, auth: dict[str, Any]) -> Post:
    app = FastAPI()
    app.add_api_route(
        PATH, starlette_adapter.votetracker_webhook(recorder.asynchronous, **auth), methods=["POST"]
    )
    client = StarletteClient(app, raise_server_exceptions=False)

    async def post(body: bytes, headers: dict[str, str]) -> tuple[int, bytes]:
        response = client.post(PATH, content=body, headers=headers)
        return response.status_code, response.content

    return post


def aiohttp_post(recorder: Recorder, auth: dict[str, Any]) -> Post:
    app = web.Application()
    app.router.add_post(PATH, aiohttp_adapter.votetracker_webhook(recorder.asynchronous, **auth))

    async def post(body: bytes, headers: dict[str, str]) -> tuple[int, bytes]:
        async with AiohttpClient(TestServer(app)) as client:
            response = await client.post(PATH, data=body, headers=headers)
            return response.status, await response.read()

    return post


def flask_post(recorder: Recorder, auth: dict[str, Any]) -> Post:
    app = Flask(__name__)
    app.add_url_rule(
        PATH, view_func=flask_adapter.votetracker_webhook(recorder.sync, **auth), methods=["POST"]
    )

    async def post(body: bytes, headers: dict[str, str]) -> tuple[int, bytes]:
        response = app.test_client().post(PATH, data=body, headers=headers)
        return response.status_code, response.data

    return post


@pytest.fixture(params=[starlette_post, fastapi_post, aiohttp_post, flask_post])
def framework(request: pytest.FixtureRequest) -> Any:
    return request.param


async def test_verified_delivery_reaches_the_handler(framework: Any, recorder: Recorder) -> None:
    status, body = await framework(recorder, SIGNATURE)(BODY, HEADERS)

    assert (status, body) == (204, b"")
    [delivery] = recorder.deliveries
    assert delivery.event == json.loads(BODY)
    assert (delivery.delivery_id, delivery.attempt) == ("fix-vote_created", 1)


async def test_failed_verification_is_a_bare_401(framework: Any, recorder: Recorder) -> None:
    post = framework(recorder, SIGNATURE)

    assert await post(BODY + b" ", HEADERS) == (401, b"")
    assert await post(BODY, {}) == (401, b"")
    assert recorder.deliveries == []


async def test_stale_delivery_is_rejected_by_default(framework: Any, recorder: Recorder) -> None:
    status, _ = await framework(recorder, {"secret": VECTOR["secret"]})(BODY, HEADERS)

    assert status == 401


async def test_auth_header_mode(framework: Any, recorder: Recorder) -> None:
    post = framework(recorder, {"auth_header": "Bearer vt_tok", "auth_header_name": "X-My-Token"})

    assert await post(BODY, {"X-My-Token": "Bearer vt_tok"}) == (204, b"")
    assert await post(BODY, {"X-My-Token": "Bearer vt_wrong"}) == (401, b"")
    assert await post(BODY, {"Authorization": "Bearer vt_tok"}) == (401, b"")


async def test_handler_failure_is_a_500_so_the_forwarder_retries(
    framework: Any, recorder: Recorder
) -> None:
    recorder.failure = RuntimeError("database is down")
    status, _ = await framework(recorder, SIGNATURE)(BODY, HEADERS)

    assert status == 500


async def test_oversized_body_is_rejected(framework: Any, recorder: Recorder) -> None:
    status, _ = await framework(recorder, SIGNATURE)(b" " * (1024 * 1024 + 1), HEADERS)

    assert status == 413
    assert recorder.deliveries == []


@pytest.mark.parametrize("adapter", [starlette_adapter, aiohttp_adapter, flask_adapter])
def test_misconfiguration_fails_when_the_endpoint_is_built(adapter: Any) -> None:
    with pytest.raises(ValueError, match="empty"):
        adapter.votetracker_webhook(print, secret="")
    with pytest.raises(TypeError, match="exactly one"):
        adapter.votetracker_webhook(print)
    with pytest.raises(TypeError, match="exactly one"):
        adapter.votetracker_webhook(print, secret="s", auth_header="t")


async def test_dispatchers_plug_into_the_adapters() -> None:
    votes: list[str] = []
    app = Flask(__name__)
    app.add_url_rule(
        PATH,
        view_func=flask_adapter.votetracker_webhook(
            handle_event_sync({"VOTE_CREATED": lambda vote, _event: votes.append(vote["id"])}),
            **SIGNATURE,
        ),
        methods=["POST"],
    )
    endpoint = starlette_adapter.votetracker_webhook(
        handle_event({"VOTE_CREATED": lambda vote, _event: votes.append(vote["id"])}),
        **SIGNATURE,
    )
    starlette = StarletteClient(Starlette(routes=[Route(PATH, endpoint, methods=["POST"])]))

    assert app.test_client().post(PATH, data=BODY, headers=HEADERS).status_code == 204
    assert starlette.post(PATH, content=BODY, headers=HEADERS).status_code == 204
    assert votes == [json.loads(BODY)["data"]["id"]] * 2
