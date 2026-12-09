"""Webhook view for Flask."""

from __future__ import annotations

from collections.abc import Callable
from typing import Unpack, overload

from flask import Response, request

from ._verify import (
    DEFAULT_TOLERANCE,
    MAX_BODY_BYTES,
    VerifiedDelivery,
    WebhookAuth,
    WebhookVerificationError,
    authenticate,
    validate_auth,
)

Handler = Callable[[VerifiedDelivery], None]
View = Callable[[], Response]


@overload
def votetracker_webhook(
    handler: Handler, *, secret: str, tolerance: int = DEFAULT_TOLERANCE
) -> View: ...
@overload
def votetracker_webhook(
    handler: Handler, *, auth_header: str, auth_header_name: str = "Authorization"
) -> View: ...
def votetracker_webhook(handler: Handler, **auth: Unpack[WebhookAuth]) -> View:
    """Builds a view that verifies each delivery and passes it to ``handler``.

    Mount it with ``app.add_url_rule(path, view_func=view, methods=["POST"])``.

    Responds 204 on success, 401 when verification fails and 413 above 1 MiB. An exception
    from ``handler`` becomes a 500, which makes the forwarder retry.
    """
    validate_auth(auth)

    def votetracker_webhook_view() -> Response:
        request.max_content_length = MAX_BODY_BYTES
        try:
            delivery = authenticate(request.get_data(), dict(request.headers), auth)
        except WebhookVerificationError:
            return Response(status=401)
        handler(delivery)
        return Response(status=204)

    return votetracker_webhook_view
