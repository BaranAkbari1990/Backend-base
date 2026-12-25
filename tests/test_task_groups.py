import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import update

from app.core.exceptions import ConflictError
from app.models.task import Task
from app.models.task_group import TaskGroup
from app.models.user import User
from app.schemas.task_group import TaskGroupCreate
from app.services.task_group import TaskGroupService
from tests.test_api import API
from tests.test_tasks import TASKS, user

GROUPS = f"{API}/task-groups"


async def put_in_group(db, task_id: str, group_id: str) -> None:
    """Moving tasks into a group has no endpoint yet (stage 2.3), so the tests do it in the database."""
    await db.execute(update(Task).where(Task.id == uuid.UUID(task_id)).values(group_id=uuid.UUID(group_id)))
    await db.commit()


# ---------- create ----------


async def test_create_group(client):
    headers = await user(client)
    r = await client.post(GROUPS, json={"name": "  Work  ", "color": "#1A2b3c"}, headers=headers)
    assert r.status_code == 201, r.text
    group = r.json()

    uuid.UUID(group["id"])
    assert group["name"] == "Work"  # spaces trimmed
    assert group["color"] == "#1A2b3c"
    assert group["description"] is None
    assert group["is_archived"] is False
    assert group["version"] == 1
    assert group["task_count"] == 0
    assert "deleted_at" not in group


async def test_new_groups_go_to_the_end(client):
    headers = await user(client)
    first = (await client.post(GROUPS, json={"name": "A"}, headers=headers)).json()
    second = (await client.post(GROUPS, json={"name": "B"}, headers=headers)).json()
    assert Decimal(second["position"]) > Decimal(first["position"])


async def test_create_group_validation(client):
    headers = await user(client)
    cases = [
        ({}, "name"),
        ({"name": "   "}, "name"),
        ({"name": "x" * 101}, "name"),
        ({"name": "ok", "color": "red"}, "color"),
        ({"name": "ok", "color": "#12345"}, "color"),
        ({"name": "ok", "description": "x" * 1001}, "description"),
    ]
    for body, field in cases:
        r = await client.post(GROUPS, json=body, headers=headers)
        assert r.status_code == 422, body
        assert r.json()["error"]["details"][0]["field"] == field, body


async def test_group_name_must_be_unique_per_user(client):
    ali = await user(client)
    assert (await client.post(GROUPS, json={"name": "Work"}, headers=ali)).status_code == 201

    r = await client.post(GROUPS, json={"name": "Work"}, headers=ali)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "task_group_name_taken"

    # Another user may use the same name
    sara = await user(client, email="sara@example.com")
    assert (await client.post(GROUPS, json={"name": "Work"}, headers=sara)).status_code == 201


async def test_name_freed_by_soft_delete(client, db):
    headers = await user(client)
    group = (await client.post(GROUPS, json={"name": "Work"}, headers=headers)).json()
    # No delete endpoint yet (stage 2.4): soft-delete directly
    await db.execute(
        update(TaskGroup).where(TaskGroup.id == uuid.UUID(group["id"])).values(deleted_at=datetime.now(UTC))
    )
    await db.commit()

    assert (await client.get(f"{GROUPS}/{group['id']}", headers=headers)).status_code == 404
    assert (await client.post(GROUPS, json={"name": "Work"}, headers=headers)).status_code == 201


async def test_database_unique_index_is_a_409_not_a_500(client, db):
    """If two requests race past the name check, the database index still stops the second one."""
    headers = await user(client)
    group = (await client.post(GROUPS, json={"name": "Work"}, headers=headers)).json()

    owner = await db.get(User, group["owner_id"])
    service = TaskGroupService(db)

    async def no_check(owner_id: int, name: str) -> bool:
        return False  # pretend the check ran before the other request committed

    service.repo.name_taken = no_check  # type: ignore[method-assign]

    try:
        await service.create(TaskGroupCreate(name="Work"), owner)
    except ConflictError as exc:
        assert exc.code == "conflict"
    else:
        raise AssertionError("expected a ConflictError")


# ---------- read ----------


async def test_get_group_and_task_count(client, db):
    headers = await user(client)
    group = (await client.post(GROUPS, json={"name": "Home"}, headers=headers)).json()
    t1 = (await client.post(TASKS, json={"title": "Clean"}, headers=headers)).json()
    t2 = (await client.post(TASKS, json={"title": "Cook"}, headers=headers)).json()
    await client.post(TASKS, json={"title": "Not in the group"}, headers=headers)
    await put_in_group(db, t1["id"], group["id"])
    await put_in_group(db, t2["id"], group["id"])

    r = await client.get(f"{GROUPS}/{group['id']}", headers=headers)
    assert r.status_code == 200
    assert r.json()["task_count"] == 2

    # Tasks now show which group they are in
    assert (await client.get(f"{TASKS}/{t1['id']}", headers=headers)).json()["group_id"] == group["id"]

    # A deleted task no longer counts
    await client.delete(f"{TASKS}/{t2['id']}", headers=headers)
    assert (await client.get(f"{GROUPS}/{group['id']}", headers=headers)).json()["task_count"] == 1


async def test_get_missing_or_someone_elses_group_is_404(client):
    ali = await user(client)
    group = (await client.post(GROUPS, json={"name": "Private"}, headers=ali)).json()
    sara = await user(client, email="sara@example.com")

    for group_id, headers in [(group["id"], sara), (str(uuid.uuid4()), ali)]:
        r = await client.get(f"{GROUPS}/{group_id}", headers=headers)
        assert r.status_code == 404
        assert r.json()["error"]["code"] == "task_group_not_found"


async def test_groups_need_login(client):
    assert (await client.get(GROUPS)).status_code == 401
    assert (await client.post(GROUPS, json={"name": "x"})).status_code == 401


# ---------- list ----------


async def test_list_groups_in_order_with_counts(client, db):
    headers = await user(client)
    a = (await client.post(GROUPS, json={"name": "A"}, headers=headers)).json()
    await client.post(GROUPS, json={"name": "B"}, headers=headers)
    task = (await client.post(TASKS, json={"title": "In A"}, headers=headers)).json()
    await put_in_group(db, task["id"], a["id"])

    page = (await client.get(GROUPS, headers=headers)).json()
    assert page["total"] == 2
    assert [(g["name"], g["task_count"]) for g in page["items"]] == [("A", 1), ("B", 0)]


async def test_list_groups_pagination_and_privacy(client):
    ali = await user(client)
    for name in ["A", "B", "C"]:
        await client.post(GROUPS, json={"name": name}, headers=ali)
    sara = await user(client, email="sara@example.com")
    await client.post(GROUPS, json={"name": "Sara's"}, headers=sara)

    page = (await client.get(GROUPS, params={"skip": 1, "limit": 1}, headers=ali)).json()
    assert page["total"] == 3
    assert [g["name"] for g in page["items"]] == ["B"]

    assert [g["name"] for g in (await client.get(GROUPS, headers=sara)).json()["items"]] == ["Sara's"]
