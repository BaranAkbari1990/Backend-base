"""Gives every request an id, returns it in the X-Request-ID header and logs one line per request."""

import logging
import re
import time
import uuid

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.logging import request_id_var

HEADER = "X-Request-ID"
logger = logging.getLogger("app.request")

# A caller (another service, a load balancer) may send its own id so one id follows the
# request across services. Accept it only if it looks like an id, so nobody can inject
# junk or huge values into our logs.
_VALID_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


class RequestIdMiddleware:
    """Plain ASGI middleware: it wraps the whole app, like an envelope around each request."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":  # e.g. lifespan startup/shutdown events
            await self.app(scope, receive, send)
            return

        incoming = dict(scope["headers"]).get(HEADER.lower().encode(), b"").decode("latin-1")
        request_id = incoming if _VALID_ID.match(incoming) else str(uuid.uuid7())

        # request.state.request_id in endpoints and error handlers
        scope.setdefault("state", {})["request_id"] = request_id
        # For log lines. Not reset afterwards on purpose: each request runs in its own task with
        # its own copy, and the 500 handler (which runs after this returns) still needs it.
        request_id_var.set(request_id)

        status = 500  # if the app crashes before answering, that's what the client gets
        start = time.perf_counter()

        async def send_with_header(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = message.setdefault("headers", [])
                if not any(name.lower() == HEADER.lower().encode() for name, _ in headers):
                    headers.append((HEADER.encode(), request_id.encode()))
            await send(message)

        try:
            await self.app(scope, receive, send_with_header)
        finally:
            logger.info(
                "%s %s %s",
                scope["method"],
                scope["path"],
                status,
                extra={
                    "method": scope["method"],
                    "path": scope["path"],
                    "status": status,
                    "duration_ms": round((time.perf_counter() - start) * 1000, 1),
                },
            )
