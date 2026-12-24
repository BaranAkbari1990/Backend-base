"""Structured logging: every log line is one JSON object, and carries the request_id.

    {"time": "2026-12-25T09:30:00.123Z", "level": "INFO", "logger": "app.request",
     "message": "GET /api/v1/health 200", "request_id": "0194...", "status": 200, ...}

One JSON object per line is easy for log tools (Loki, Datadog, CloudWatch, grep + jq)
to search: "show every line with request_id = X".
"""

import json
import logging
import sys
from contextvars import ContextVar
from datetime import UTC, datetime

# The id of the request being handled right now. A ContextVar is like a global variable,
# but each request (each asyncio task) sees its own value, so requests never mix.
request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

# Attributes every LogRecord has; anything else was passed with extra={...}
_STANDARD_ATTRS = set(vars(logging.LogRecord("", 0, "", 0, "", None, None))) | {"message", "asctime"}
# uvicorn adds a copy of each message with terminal color codes; useless in JSON
_SKIP_ATTRS = _STANDARD_ATTRS | {"color_message"}


class RequestIdFilter(logging.Filter):
    """Stamps the current request_id onto every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        line = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        # extra={...} fields (method, status, duration_ms, request_id, ...)
        line |= {k: v for k, v in vars(record).items() if k not in _SKIP_ATTRS}
        if record.exc_info:
            line["exception"] = self.formatException(record.exc_info)
        return json.dumps(line, default=str)


def setup_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    handler.addFilter(RequestIdFilter())

    root = logging.getLogger()
    root.handlers = [handler]  # replace, so calling this twice doesn't print every line twice
    root.setLevel(level.upper())

    # Uvicorn installs its own plain-text handlers; send its lines through ours instead
    for name in ("uvicorn", "uvicorn.error"):
        logging.getLogger(name).handlers = []
        logging.getLogger(name).propagate = True
    # Our middleware writes one access line per request (with request_id), so turn off
    # uvicorn's own access log to avoid two lines per request.
    logging.getLogger("uvicorn.access").disabled = True
