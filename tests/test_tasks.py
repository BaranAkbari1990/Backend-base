import uuid
from decimal import Decimal

from tests.test_api import API, login, register

TASKS = f"{API}/tasks"


async def user(client, email="ali@example.com"):
    """Registers a user and returns their auth headers."""
    await register(client, email=email)
    return await login(client, email=email)


# ---------- create ----------


async def test_create_task(client):
    headers = await user(client)
    r = await client.post(TASKS, json={"title": "  Buy milk  ", "description": "2 liters"}, headers=headers)
    assert r.status_code == 201, r.text
    task = r.json()

    uuid.UUID(task["id"])  # a real UUID string
    assert task["title"] == "Buy milk"  # spaces trimmed
    assert task["description"] == "2 liters"
    assert task["status"] == "todo"
    assert task["completed_at"] is None
    assert task["version"] == 1
    assert "deleted_at" not in task


async def test_new_tasks_go_to_the_end(client):
    headers = await user(client)
    first = (await client.post(TASKS, json={"title": "First"}, headers=headers)).json()
    second = (await client.post(TASKS, json={"title": "Second"}, headers=headers)).json()
    assert Decimal(second["position"]) > Decimal(first["position"])


async def test_client_cannot_set_server_fields(client):
    headers = await user(client)
    r = await client.post(
        TASKS,
        json={"title": "Sneaky", "status": "done", "owner_id": 999, "version": 50, "id": str(uuid.uuid4())},
        headers=headers,
    )
    task = r.json()
    assert (task["status"], task["version"]) == ("todo", 1)
    assert task["owner_id"] != 999


async def test_create_validation(client):
    headers = await user(client)
    cases = [
        {},  # no title
        {"title": "   "},  # only spaces = empty after trimming
        {"title": "x" * 201},
        {"title": "ok", "description": "x" * 10_001},
    ]
    for body in cases:
        r = await client.post(TASKS, json=body, headers=headers)
        assert r.status_code == 422, body
        assert r.json()["error"]["code"] == "validation_error"


async def test_create_needs_login(client):
    assert (await client.post(TASKS, json={"title": "x"})).status_code == 401


# ---------- get ----------


async def test_get_own_task(client):
    headers = await user(client)
    created = (await client.post(TASKS, json={"title": "Read"}, headers=headers)).json()
    r = await client.get(f"{TASKS}/{created['id']}", headers=headers)
    assert r.status_code == 200
    assert r.json() == created


async def test_someone_elses_task_looks_missing(client):
    ali = await user(client)
    sara = await user(client, email="sara@example.com")
    task = (await client.post(TASKS, json={"title": "Ali's secret"}, headers=ali)).json()

    r_other = await client.get(f"{TASKS}/{task['id']}", headers=sara)
    r_missing = await client.get(f"{TASKS}/{uuid.uuid4()}", headers=sara)
    # Same answer for "not yours" and "doesn't exist", so nobody can probe which ids exist
    assert r_other.status_code == r_missing.status_code == 404
    assert r_other.json()["error"]["code"] == r_missing.json()["error"]["code"] == "task_not_found"


async def test_get_with_invalid_id(client):
    headers = await user(client)
    r = await client.get(f"{TASKS}/not-a-uuid", headers=headers)
    assert r.status_code == 422
    assert r.json()["error"]["details"][0]["field"] == "task_id"
