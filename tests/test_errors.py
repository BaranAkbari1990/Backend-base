"""Every error, whatever caused it, comes back as {"error": {code, message, details, request_id}}."""

from httpx import ASGITransport, AsyncClient

from app.db.session import get_db
from app.main import app
from tests.test_api import API, login, register


def assert_error_shape(r, status: int, code: str):
    assert r.status_code == status, r.text
    body = r.json()
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message", "details", "request_id"}
    assert body["error"]["code"] == code
    return body["error"]


async def test_app_error(client):
    await register(client)
    headers = await login(client)
    missing = "01a2bd14-0000-7000-8000-000000000000"
    err = assert_error_shape(await client.get(f"{API}/tasks/{missing}", headers=headers), 404, "task_not_found")
    assert err["message"] == f"Task {missing} does not exist"
    assert err["details"] == []


async def test_conflict_has_specific_code(client):
    await register(client)
    r = await client.post(f"{API}/auth/register", json={"email": "ali@example.com", "password": "secret123"})
    assert_error_shape(r, 409, "email_taken")


async def test_validation_error_lists_each_field(client):
    r = await client.post(f"{API}/auth/register", json={"email": "bad", "password": "short"})
    err = assert_error_shape(r, 422, "validation_error")
    fields = {d["field"] for d in err["details"]}
    assert fields == {"email", "password"}  # "body." prefix is dropped
    assert all(d["issue"] for d in err["details"])


async def test_query_param_validation(client):
    await register(client)
    headers = await login(client)
    r = await client.get(f"{API}/tasks", params={"limit": 1000}, headers=headers)
    err = assert_error_shape(r, 422, "validation_error")
    assert err["details"][0]["field"] == "limit"


async def test_missing_token_keeps_www_authenticate_header(client):
    r = await client.get(f"{API}/auth/me")
    assert_error_shape(r, 401, "unauthorized")
    assert r.headers["www-authenticate"] == "Bearer"


async def test_bad_token_code(client):
    r = await client.get(f"{API}/auth/me", headers={"Authorization": "Bearer nope"})
    assert_error_shape(r, 401, "invalid_token")


async def test_unknown_route_and_wrong_method(client):
    assert_error_shape(await client.get(f"{API}/no-such-route"), 404, "not_found")
    assert_error_shape(await client.put(f"{API}/health"), 405, "method_not_allowed")


async def test_unexpected_error_hides_internals(client):
    async def broken_db():
        raise RuntimeError("password=hunter2 leaked in a stack trace")
        yield  # pragma: no cover  (makes this a generator, like the real get_db)

    app.dependency_overrides[get_db] = broken_db  # the client fixture clears overrides afterwards

    # Starlette re-raises crashes after answering (so servers can log them);
    # raise_app_exceptions=False lets the test see the response the client would get.
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        r = await c.get(f"{API}/health")

    err = assert_error_shape(r, 500, "internal_error")
    assert "hunter2" not in r.text
    assert err["message"] == "Something went wrong on our side"


async def test_health_says_503_when_database_is_down(client):
    from sqlalchemy.exc import OperationalError

    class DeadSession:
        async def execute(self, *args, **kwargs):
            raise OperationalError("SELECT 1", {}, ConnectionRefusedError("connection refused"))

    async def dead_db():
        yield DeadSession()

    app.dependency_overrides[get_db] = dead_db
    r = await client.get(f"{API}/health")
    err = assert_error_shape(r, 503, "database_unreachable")
    assert "connection refused" not in r.text  # the cause is logged, not sent to the client
    assert err["request_id"] == r.headers["x-request-id"]
