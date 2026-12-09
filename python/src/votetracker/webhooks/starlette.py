"""Webhook endpoint for Starlette and FastAPI."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Unpack, overload

from starlette.requests import Request
from starlette.responses import Response

from ._verify import (
    DEFAULT_TOLERANCE,
    MAX_BODY_BYTES,
    VerifiedDelivery,
    WebhookAuth,
    WebhookVerificationError,
    authenticate,
    validate_auth,
)

Handler = Callable[[VerifiedDelivery], Awaitable[None]]
Endpoint = Callable[[Request], Awaitable[Response]]


@overload
def votetracker_webhook(
    handler: Handler, *, secret: str, tolerance: int = DEFAULT_TOLERANCE
) -> Endpoint: ...
@overload
def votetracker_webhook(
    handler: Handler, *, auth_header: str, auth_header_name: str = "Authorization"
) -> Endpoint: ...
def votetracker_webhook(handler: Handler, **auth: Unpack[WebhookAuth]) -> Endpoint:
    """Builds an endpoint that verifies each delivery and passes it to ``handler``.

    Mount it for POST: ``Route(path, endpoint, methods=["POST"])`` in Starlette,
    ``app.add_api_route(path, endpoint, methods=["POST"])`` in FastAPI.

    Responds 204 on success, 401 when verification fails and 413 above 1 MiB. An exception
    from ``handler`` becomes the framework's 500, which makes the forwarder retry.
    """
    validate_auth(auth)

    async def endpoint(request: Request) -> Response:
        body = bytearray()
        async for chunk in request.stream():
            body += chunk
            if len(body) > MAX_BODY_BYTES:
                return Response(status_code=413)
        try:
            delivery = authenticate(bytes(body), request.headers, auth)
        except WebhookVerificationError:
            return Response(status_code=401)
        await handler(delivery)
        return Response(status_code=204)

    return endpoint
