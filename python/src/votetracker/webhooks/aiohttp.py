"""Webhook request handler for aiohttp."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Unpack, overload

from aiohttp import web

from ._verify import (
    DEFAULT_TOLERANCE,
    VerifiedDelivery,
    WebhookAuth,
    WebhookVerificationError,
    authenticate,
    validate_auth,
)

Handler = Callable[[VerifiedDelivery], Awaitable[None]]
RequestHandler = Callable[[web.Request], Awaitable[web.Response]]


@overload
def votetracker_webhook(
    handler: Handler, *, secret: str, tolerance: int = DEFAULT_TOLERANCE
) -> RequestHandler: ...
@overload
def votetracker_webhook(
    handler: Handler, *, auth_header: str, auth_header_name: str = "Authorization"
) -> RequestHandler: ...
def votetracker_webhook(handler: Handler, **auth: Unpack[WebhookAuth]) -> RequestHandler:
    """Builds a request handler that verifies each delivery and passes it to ``handler``.

    Mount it with ``app.router.add_post(path, request_handler)``.

    Responds 204 on success and 401 when verification fails. The body limit is the
    application's ``client_max_size``, 1 MiB by default. An exception from ``handler`` becomes
    a 500, which makes the forwarder retry.
    """
    validate_auth(auth)

    async def request_handler(request: web.Request) -> web.Response:
        try:
            delivery = authenticate(await request.read(), request.headers, auth)
        except WebhookVerificationError:
            return web.Response(status=401)
        await handler(delivery)
        return web.Response(status=204)

    return request_handler
