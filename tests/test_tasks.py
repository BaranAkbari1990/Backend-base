import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import update

from app.models.task import Task, TaskStatus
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


# ---------- list ----------


async def make_tasks(client, headers, *titles):
    return [(await client.post(TASKS, json={"title": t}, headers=headers)).json() for t in titles]


async def test_list_my_tasks_in_order(client):
    headers = await user(client)
    created = await make_tasks(client, headers, "A", "B", "C")

    r = await client.get(TASKS, headers=headers)
    assert r.status_code == 200
    page = r.json()
    assert [t["title"] for t in page["items"]] == ["A", "B", "C"]  # by position
    assert page["items"] == created
    assert (page["total"], page["skip"], page["limit"]) == (3, 0, 20)


async def test_list_shows_only_my_tasks(client):
    ali = await user(client)
    sara = await user(client, email="sara@example.com")
    await make_tasks(client, ali, "Ali 1", "Ali 2")
    await make_tasks(client, sara, "Sara 1")

    page = (await client.get(TASKS, headers=sara)).json()
    assert [t["title"] for t in page["items"]] == ["Sara 1"]
    assert page["total"] == 1


async def test_list_empty(client):
    headers = await user(client)
    assert (await client.get(TASKS, headers=headers)).json() == {"items": [], "total": 0, "skip": 0, "limit": 20}


async def test_list_pages(client):
    headers = await user(client)
    await make_tasks(client, headers, "1", "2", "3", "4", "5")

    first = (await client.get(TASKS, params={"limit": 2}, headers=headers)).json()
    second = (await client.get(TASKS, params={"skip": 2, "limit": 2}, headers=headers)).json()
    last = (await client.get(TASKS, params={"skip": 4, "limit": 2}, headers=headers)).json()

    assert [t["title"] for t in first["items"]] == ["1", "2"]
    assert [t["title"] for t in second["items"]] == ["3", "4"]
    assert [t["title"] for t in last["items"]] == ["5"]
    assert first["total"] == second["total"] == last["total"] == 5  # total counts all, not just this page


async def test_list_filter_by_status(client, db):
    headers = await user(client)
    a, b, c = await make_tasks(client, headers, "A", "B", "C")
    # No API to change status until piece 1.5, so set it straight in the database
    await db.execute(update(Task).where(Task.id == uuid.UUID(b["id"])).values(status=TaskStatus.DONE))
    await db.commit()

    todo = (await client.get(TASKS, params={"status": "todo"}, headers=headers)).json()
    done = (await client.get(TASKS, params={"status": "done"}, headers=headers)).json()
    assert [t["title"] for t in todo["items"]] == ["A", "C"]
    assert todo["total"] == 2
    assert [t["title"] for t in done["items"]] == ["B"]
    assert done["total"] == 1


async def test_list_hides_deleted_tasks(client, db):
    headers = await user(client)
    a, b = await make_tasks(client, headers, "Keep", "Gone")
    # No delete endpoint until piece 1.4, so soft-delete straight in the database
    await db.execute(update(Task).where(Task.id == uuid.UUID(b["id"])).values(deleted_at=datetime.now(UTC)))
    await db.commit()

    page = (await client.get(TASKS, headers=headers)).json()
    assert [t["title"] for t in page["items"]] == ["Keep"]
    assert page["total"] == 1


async def test_list_bad_params(client):
    headers = await user(client)
    for params in ({"status": "finished"}, {"limit": 0}, {"limit": 101}, {"skip": -1}):
        r = await client.get(TASKS, params=params, headers=headers)
        assert r.status_code == 422, params
        assert r.json()["error"]["code"] == "validation_error"


async def test_list_needs_login(client):
    assert (await client.get(TASKS)).status_code == 401
