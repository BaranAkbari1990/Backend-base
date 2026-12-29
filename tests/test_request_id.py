import json
import logging

from httpx import ASGITransport, AsyncClient

from app.core.logging import JsonFormatter, RequestIdFilter, request_id_var
from app.db.session import get_db
from app.main import app
from tests.test_api import API


async def test_every_response_has_a_request_id(client):
    r = await client.get(f"{API}/health")
    assert len(r.headers["x-request-id"]) == 36  # a fresh UUID


async def test_each_request_gets_a_different_id(client):
    a = await client.get(f"{API}/health")
    b = await client.get(f"{API}/health")
    assert a.headers["x-request-id"] != b.headers["x-request-id"]


async def test_error_body_and_header_share_the_id(client):
    r = await client.get(f"{API}/no-such-route")
    assert r.json()["error"]["request_id"] == r.headers["x-request-id"]
    assert r.headers.get_list("x-request-id") == [r.headers["x-request-id"]]  # not added twice


async def test_caller_id_is_reused_only_if_valid(client):
    r = await client.get(f"{API}/health", headers={"X-Request-ID": "abc-123"})
    assert r.headers["x-request-id"] == "abc-123"

    r = await client.get(f"{API}/health", headers={"X-Request-ID": "bad id\nwith newline"})
    assert r.headers["x-request-id"] != "bad id\nwith newline"


async def test_500_has_request_id_too(client):
    async def broken_db():
        raise RuntimeError("boom")
        yield  # pragma: no cover

    app.dependency_overrides[get_db] = broken_db
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        r = await c.get(f"{API}/health")
    assert r.status_code == 500
    assert r.json()["error"]["request_id"] == r.headers["x-request-id"]


async def test_one_access_log_line_per_request(client, caplog):
    caplog.set_level(logging.INFO, logger="app.request")
    r = await client.get(f"{API}/health")

    [record] = [rec for rec in caplog.records if rec.name == "app.request"]
    assert (record.method, record.path, record.status) == ("GET", f"{API}/health", 200)
    assert record.duration_ms >= 0
    assert r.headers["x-request-id"]


def test_log_line_is_json_with_request_id():
    record = logging.LogRecord("app.test", logging.INFO, __file__, 1, "hello %s", ("world",), None)
    record.status = 200  # what extra={"status": 200} does
    token = request_id_var.set("req-42")
    try:
        RequestIdFilter().filter(record)
    finally:
        request_id_var.reset(token)

    line = json.loads(JsonFormatter().format(record))
    assert line["message"] == "hello world"
    assert line["level"] == "INFO"
    assert line["request_id"] == "req-42"
    assert line["status"] == 200
    assert line["time"].endswith("+00:00")
