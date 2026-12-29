import uuid
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.core.exceptions import ConflictError
from app.models.task import Task
from app.repositories.task import TaskRepository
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


async def test_list_filter_by_status(client):
    headers = await user(client)
    a, b, c = await make_tasks(client, headers, "A", "B", "C")
    await client.post(f"{TASKS}/{b['id']}/complete", headers=headers)

    todo = (await client.get(TASKS, params={"status": "todo"}, headers=headers)).json()
    done = (await client.get(TASKS, params={"status": "done"}, headers=headers)).json()
    assert [t["title"] for t in todo["items"]] == ["A", "C"]
    assert todo["total"] == 2
    assert [t["title"] for t in done["items"]] == ["B"]
    assert done["total"] == 1


async def test_list_hides_deleted_tasks(client):
    headers = await user(client)
    a, b = await make_tasks(client, headers, "Keep", "Gone")
    await client.delete(f"{TASKS}/{b['id']}", headers=headers)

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


# ---------- update (PATCH) ----------


async def test_update_only_changes_what_was_sent(client):
    headers = await user(client)
    [task] = await make_tasks(client, headers, "Old title")
    await client.patch(f"{TASKS}/{task['id']}", json={"description": "notes", "version": 1}, headers=headers)

    r = await client.patch(f"{TASKS}/{task['id']}", json={"title": "  New title  ", "version": 2}, headers=headers)
    assert r.status_code == 200, r.text
    updated = r.json()
    assert updated["title"] == "New title"  # trimmed, like on create
    assert updated["description"] == "notes"  # not sent, so kept
    assert updated["version"] == 3  # +1 per change
    assert updated["position"] == task["position"]


async def test_update_null_clears_description(client):
    headers = await user(client)
    task = (await client.post(TASKS, json={"title": "T", "description": "notes"}, headers=headers)).json()
    r = await client.patch(f"{TASKS}/{task['id']}", json={"description": None, "version": 1}, headers=headers)
    assert r.json()["description"] is None


async def test_update_with_old_version_is_409(client):
    """Phone and laptop both load version 1; the phone saves first; the laptop must not overwrite it."""
    headers = await user(client)
    [task] = await make_tasks(client, headers, "Shared")

    phone = await client.patch(f"{TASKS}/{task['id']}", json={"title": "From phone", "version": 1}, headers=headers)
    laptop = await client.patch(f"{TASKS}/{task['id']}", json={"title": "From laptop", "version": 1}, headers=headers)

    assert phone.status_code == 200
    assert laptop.status_code == 409
    assert laptop.json()["error"]["code"] == "version_conflict"
    current = (await client.get(f"{TASKS}/{task['id']}", headers=headers)).json()
    assert (current["title"], current["version"]) == ("From phone", 2)  # phone's change survived


async def test_update_race_in_the_database_is_409_too(client, db):
    """Both requests pass the version check, then save at the same moment: the database catches it."""
    headers = await user(client)
    [task] = await make_tasks(client, headers, "Race")
    repo = TaskRepository(db)
    slow = await repo.get(uuid.UUID(task["id"]))  # request A has loaded version 1 ...
    assert slow is not None

    # ... request B saves first (version becomes 2) ...
    await client.patch(f"{TASKS}/{task['id']}", json={"title": "B wins", "version": 1}, headers=headers)

    # ... then A saves its copy of version 1: UPDATE ... WHERE version = 1 matches nothing
    with pytest.raises(ConflictError) as err:
        await repo.update(slow, {"title": "A loses"})
    assert err.value.code == "version_conflict"
    current = (await client.get(f"{TASKS}/{task['id']}", headers=headers)).json()
    assert current["title"] == "B wins"


async def test_update_validation(client):
    headers = await user(client)
    [task] = await make_tasks(client, headers, "T")
    url = f"{TASKS}/{task['id']}"
    bad_bodies = [
        {"title": "x"},  # no version
        {"title": None, "version": 1},  # a task must have a title
        {"title": "   ", "version": 1},
        {"title": "x" * 201, "version": 1},
        {"status": "done", "version": 1},  # status has its own endpoints
        {"owner_id": 2, "version": 1},
        {"title": "x", "version": 0},
    ]
    for body in bad_bodies:
        r = await client.patch(url, json=body, headers=headers)
        assert r.status_code == 422, body
    assert (await client.get(url, headers=headers)).json()["version"] == 1  # nothing changed


async def test_update_someone_elses_task_is_404(client):
    ali = await user(client)
    sara = await user(client, email="sara@example.com")
    [task] = await make_tasks(client, ali, "Ali's")
    r = await client.patch(f"{TASKS}/{task['id']}", json={"title": "Hacked", "version": 1}, headers=sara)
    assert r.status_code == 404
    assert (await client.get(f"{TASKS}/{task['id']}", headers=ali)).json()["title"] == "Ali's"


# ---------- delete ----------


async def test_delete_task(client):
    headers = await user(client)
    [task] = await make_tasks(client, headers, "Bye")
    url = f"{TASKS}/{task['id']}"

    r = await client.delete(url, headers=headers)
    assert r.status_code == 204
    assert r.content == b""  # 204 = success with no body

    # From now on it's gone everywhere
    assert (await client.get(url, headers=headers)).status_code == 404
    assert (await client.patch(url, json={"title": "x", "version": 2}, headers=headers)).status_code == 404
    assert (await client.delete(url, headers=headers)).status_code == 404  # deleting twice
    assert (await client.get(TASKS, headers=headers)).json()["total"] == 0


async def test_delete_is_soft_the_row_stays(client, db):
    headers = await user(client)
    [task] = await make_tasks(client, headers, "Recoverable")
    await client.delete(f"{TASKS}/{task['id']}", headers=headers)

    # Read the table directly, without the repository's "not deleted" filter
    row = (await db.execute(select(Task).where(Task.id == uuid.UUID(task["id"])))).scalar_one()
    assert row.title == "Recoverable"
    assert row.deleted_at is not None


async def test_delete_someone_elses_task_is_404(client):
    ali = await user(client)
    sara = await user(client, email="sara@example.com")
    [task] = await make_tasks(client, ali, "Ali's")
    assert (await client.delete(f"{TASKS}/{task['id']}", headers=sara)).status_code == 404
    assert (await client.get(f"{TASKS}/{task['id']}", headers=ali)).status_code == 200  # still there


async def test_new_task_position_ignores_deleted_ones(client):
    headers = await user(client)
    first, second = await make_tasks(client, headers, "1", "2")
    await client.delete(f"{TASKS}/{second['id']}", headers=headers)
    [third] = await make_tasks(client, headers, "3")
    assert Decimal(third["position"]) == Decimal(first["position"]) + 1


async def test_soft_delete_refuses_models_without_deleted_at(db):
    from app.models.user import User
    from app.repositories.user import UserRepository

    with pytest.raises(TypeError):
        await UserRepository(db).soft_delete(User(email="x@example.com", hashed_password="x"))


# ---------- complete / reopen ----------


async def test_complete_task(client):
    headers = await user(client)
    [task] = await make_tasks(client, headers, "Finish me")

    r = await client.post(f"{TASKS}/{task['id']}/complete", headers=headers)
    assert r.status_code == 200, r.text
    done = r.json()
    assert done["status"] == "done"
    assert done["completed_at"] is not None
    assert done["version"] == 2
    assert done["title"] == "Finish me"  # nothing else touched


async def test_complete_twice_changes_nothing(client):
    headers = await user(client)
    [task] = await make_tasks(client, headers, "Double click")
    first = (await client.post(f"{TASKS}/{task['id']}/complete", headers=headers)).json()
    second = await client.post(f"{TASKS}/{task['id']}/complete", headers=headers)

    assert second.status_code == 200  # not an error
    assert second.json()["completed_at"] == first["completed_at"]  # original time kept
    assert second.json()["version"] == first["version"]  # no change, no new version


async def test_reopen_task(client):
    headers = await user(client)
    [task] = await make_tasks(client, headers, "Oops, not done")
    await client.post(f"{TASKS}/{task['id']}/complete", headers=headers)

    r = await client.post(f"{TASKS}/{task['id']}/reopen", headers=headers)
    assert r.status_code == 200
    reopened = r.json()
    assert reopened["status"] == "todo"
    assert reopened["completed_at"] is None
    assert reopened["version"] == 3


async def test_reopen_open_task_changes_nothing(client):
    headers = await user(client)
    [task] = await make_tasks(client, headers, "Still open")
    r = await client.post(f"{TASKS}/{task['id']}/reopen", headers=headers)
    assert r.status_code == 200
    assert (r.json()["status"], r.json()["version"]) == ("todo", 1)


async def test_complete_bumps_version_so_old_edits_conflict(client):
    """Completing counts as a change: an edit based on the version before it gets a 409."""
    headers = await user(client)
    [task] = await make_tasks(client, headers, "Edited elsewhere")
    await client.post(f"{TASKS}/{task['id']}/complete", headers=headers)
    r = await client.patch(f"{TASKS}/{task['id']}", json={"title": "Stale edit", "version": 1}, headers=headers)
    assert r.status_code == 409


async def test_complete_and_reopen_are_404_for_others_and_deleted(client):
    ali = await user(client)
    sara = await user(client, email="sara@example.com")
    mine, gone = await make_tasks(client, ali, "Ali's", "Deleted")
    await client.delete(f"{TASKS}/{gone['id']}", headers=ali)

    for action in ("complete", "reopen"):
        assert (await client.post(f"{TASKS}/{mine['id']}/{action}", headers=sara)).status_code == 404
        assert (await client.post(f"{TASKS}/{gone['id']}/{action}", headers=ali)).status_code == 404
    assert (await client.get(f"{TASKS}/{mine['id']}", headers=ali)).json()["status"] == "todo"  # Sara changed nothing
