"""Errors and how they become HTTP responses.

Every error leaves the API in one shape (see ErrorResponse in schemas/common.py):

    {"error": {"code": "...", "message": "...", "details": [...], "request_id": "..."}}

Services raise AppError subclasses. The handlers at the bottom turn those, FastAPI's own
validation errors, HTTP errors (unknown route, missing token) and unexpected crashes into
that shape, so a client only ever needs one way to read an error.
"""

import logging
from collections.abc import Mapping

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.schemas.common import ErrorBody, ErrorDetail, ErrorResponse

logger = logging.getLogger(__name__)


class AppError(Exception):
    """Base class for errors the app raises on purpose.

    `code` is a short snake_case id that clients can rely on. Each subclass has a general
    default; pass a more specific one when it helps: NotFoundError("...", code="item_not_found").
    """

    status_code = status.HTTP_400_BAD_REQUEST
    code = "bad_request"
    headers: dict[str, str] | None = None

    def __init__(self, message: str, *, code: str | None = None, details: list[ErrorDetail] | None = None):
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        self.details = details or []


class NotFoundError(AppError):
    status_code = status.HTTP_404_NOT_FOUND
    code = "not_found"


class ConflictError(AppError):
    status_code = status.HTTP_409_CONFLICT
    code = "conflict"


class UnprocessableError(AppError):
    """The request has the right shape, but what it points to is wrong (e.g. ids that don't exist)."""

    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    code = "validation_error"


class PayloadTooLargeError(AppError):
    status_code = status.HTTP_413_CONTENT_TOO_LARGE
    code = "payload_too_large"


class TooManyRequestsError(AppError):
    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    code = "too_many_requests"


class UnauthorizedError(AppError):
    """Not logged in, or the token is invalid."""

    status_code = status.HTTP_401_UNAUTHORIZED
    code = "unauthorized"
    headers = {"WWW-Authenticate": "Bearer"}


class ForbiddenError(AppError):
    """Logged in, but not allowed to do this."""

    status_code = status.HTTP_403_FORBIDDEN
    code = "forbidden"


class ServiceUnavailableError(AppError):
    """We are fine, but something we depend on (e.g. the database) is not. Try again later."""

    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    code = "service_unavailable"


# ---------- turning errors into responses ----------

# Codes for errors FastAPI/Starlette raise themselves (unknown route, missing token, ...)
_HTTP_CODES = {
    400: "bad_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
}


def error_response(
    request: Request,
    status_code: int,
    code: str,
    message: str,
    details: list[ErrorDetail] | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    request_id = getattr(request.state, "request_id", None)  # set by RequestIdMiddleware
    body = ErrorResponse(error=ErrorBody(code=code, message=message, details=details or [], request_id=request_id))
    all_headers = dict(headers or {})
    if request_id:
        # Also as a header: 500 responses are built outside the middleware that adds it
        all_headers["X-Request-ID"] = request_id
    return JSONResponse(status_code=status_code, content=body.model_dump(), headers=all_headers)


def _log_rejected(request: Request, status_code: int, code: str, details: list[ErrorDetail]) -> None:
    """Writes why a request was refused, so a 4xx can be explained from the logs alone.

    Only the error code and the field names/issues: never the request body, so no passwords or files.
    """
    reasons = "; ".join(f"{d.field}: {d.issue}" for d in details)
    logger.info(
        "Rejected %s %s -> %s %s%s",
        request.method,
        request.url.path,
        status_code,
        code,
        f" ({reasons})" if reasons else "",
    )


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    _log_rejected(request, exc.status_code, exc.code, exc.details)
    return error_response(request, exc.status_code, exc.code, exc.message, exc.details, exc.headers)


async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    details = []
    for err in exc.errors():
        # loc looks like ("body", "email") or ("query", "limit"): drop where it came from
        loc = [str(part) for part in err["loc"]]
        if loc and loc[0] in ("body", "query", "path", "header", "cookie"):
            loc = loc[1:]
        details.append(ErrorDetail(field=".".join(loc) or "body", issue=err["msg"]))
    _log_rejected(request, status.HTTP_422_UNPROCESSABLE_CONTENT, "validation_error", details)
    return error_response(
        request, status.HTTP_422_UNPROCESSABLE_CONTENT, "validation_error", "Request is not valid", details
    )


async def http_error_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = _HTTP_CODES.get(exc.status_code, "http_error")
    return error_response(request, exc.status_code, code, str(exc.detail), headers=exc.headers)


async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    # A bug, not a user mistake: log everything, tell the client nothing internal
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return error_response(
        request, status.HTTP_500_INTERNAL_SERVER_ERROR, "internal_error", "Something went wrong on our side"
    )


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, app_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, validation_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(StarletteHTTPException, http_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, unhandled_error_handler)
