"""Per-request context: request_id, access log and the last-resort 500 handler.

A plain ASGI middleware rather than Starlette's BaseHTTPMiddleware, which runs
the endpoint in a separate task and can lose context variables (request_id).
"""

import json
import re
import time
import uuid

import structlog
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from travelapp.core.errors import INTERNAL_ERROR_BODY
from travelapp.core.logging import get_logger

REQUEST_ID_HEADER = "x-request-id"
# Accept an upstream ID (e.g. from Cloudflare or the frontend) only if it is
# short and plain, so it cannot forge log lines or bloat logs.
_SAFE_REQUEST_ID = re.compile(r"[A-Za-z0-9-]{1,64}")

log = get_logger(__name__)


def _request_id_from(scope: Scope) -> str:
    for name, value in scope["headers"]:
        if name == REQUEST_ID_HEADER.encode():
            candidate: str = value.decode("latin-1")
            if _SAFE_REQUEST_ID.fullmatch(candidate):
                return candidate
            break
    return str(uuid.uuid4())


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = _request_id_from(scope)
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)

        started = time.perf_counter()
        response_status = 500
        response_started = False

        async def send_with_request_id(message: Message) -> None:
            nonlocal response_status, response_started
            if message["type"] == "http.response.start":
                response_started = True
                response_status = message["status"]
                headers = list(message.get("headers", []))
                headers.append((REQUEST_ID_HEADER.encode(), request_id.encode()))
                message = {**message, "headers": headers}
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        except Exception:
            # Full traceback in the server log only; the client gets a generic body.
            log.exception("unhandled_exception")
            if response_started:
                raise
            await self._send_internal_error(send_with_request_id)
        finally:
            log.info(
                "request",
                method=scope["method"],
                path=scope["path"],  # path only: query strings may carry tokens
                status=response_status,
                duration_ms=round((time.perf_counter() - started) * 1000, 2),
            )
            structlog.contextvars.clear_contextvars()

    @staticmethod
    async def _send_internal_error(send: Send) -> None:
        body = json.dumps(INTERNAL_ERROR_BODY).encode()
        await send(
            {
                "type": "http.response.start",
                "status": 500,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})
