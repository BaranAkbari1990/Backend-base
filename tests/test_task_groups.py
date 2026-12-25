import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import event, update
from sqlalchemy.orm import Session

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
    """Moving an existing task into a group has no endpoint yet (stages 2.5 and 2.6), so tests do it in the database."""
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

    async def no_check(owner_id: int, name: str, exclude_id: uuid.UUID | None = None) -> bool:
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


# ---------- update ----------


async def test_update_group_only_changes_what_was_sent(client):
    headers = await user(client)
    group = (await client.post(GROUPS, json={"name": "Work", "color": "#000000"}, headers=headers)).json()
    url = f"{GROUPS}/{group['id']}"

    r = await client.patch(url, json={"name": "  Job  ", "description": "office", "version": 1}, headers=headers)
    assert r.status_code == 200, r.text
    updated = r.json()
    assert updated["name"] == "Job"  # trimmed
    assert updated["description"] == "office"
    assert updated["color"] == "#000000"  # not sent, so kept
    assert updated["version"] == 2
    assert updated["position"] == group["position"]

    # null clears the optional fields
    r = await client.patch(url, json={"color": None, "description": None, "version": 2}, headers=headers)
    assert (r.json()["color"], r.json()["description"]) == (None, None)


async def test_archive_and_unarchive_group(client):
    headers = await user(client)
    group = (await client.post(GROUPS, json={"name": "Old"}, headers=headers)).json()
    url = f"{GROUPS}/{group['id']}"

    archived = (await client.patch(url, json={"is_archived": True, "version": 1}, headers=headers)).json()
    assert (archived["is_archived"], archived["version"]) == (True, 2)
    # Archived groups still show up in the list (only deleted ones disappear)
    assert [g["is_archived"] for g in (await client.get(GROUPS, headers=headers)).json()["items"]] == [True]

    back = (await client.patch(url, json={"is_archived": False, "version": 2}, headers=headers)).json()
    assert back["is_archived"] is False


async def test_update_group_with_old_version_is_409(client):
    headers = await user(client)
    group = (await client.post(GROUPS, json={"name": "Shared"}, headers=headers)).json()
    url = f"{GROUPS}/{group['id']}"

    phone = await client.patch(url, json={"name": "From phone", "version": 1}, headers=headers)
    laptop = await client.patch(url, json={"name": "From laptop", "version": 1}, headers=headers)
    assert phone.status_code == 200
    assert laptop.status_code == 409
    assert laptop.json()["error"]["code"] == "version_conflict"
    assert (await client.get(url, headers=headers)).json()["name"] == "From phone"


async def test_rename_group_to_a_taken_name_is_409(client):
    headers = await user(client)
    await client.post(GROUPS, json={"name": "Work"}, headers=headers)
    home = (await client.post(GROUPS, json={"name": "Home"}, headers=headers)).json()
    url = f"{GROUPS}/{home['id']}"

    r = await client.patch(url, json={"name": "Work", "version": 1}, headers=headers)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "task_group_name_taken"

    # Keeping its own name is not a clash
    assert (await client.patch(url, json={"name": "Home", "version": 1}, headers=headers)).status_code == 200


async def test_update_group_validation(client):
    headers = await user(client)
    group = (await client.post(GROUPS, json={"name": "G"}, headers=headers)).json()
    url = f"{GROUPS}/{group['id']}"
    bad_bodies = [
        {"name": "x"},  # no version
        {"name": None, "version": 1},
        {"name": "   ", "version": 1},
        {"is_archived": None, "version": 1},
        {"color": "blue", "version": 1},
        {"position": 5, "version": 1},  # not editable here
        {"owner_id": 2, "version": 1},
        {"name": "x", "version": 0},
    ]
    for body in bad_bodies:
        r = await client.patch(url, json=body, headers=headers)
        assert r.status_code == 422, body
    assert (await client.get(url, headers=headers)).json()["version"] == 1  # nothing changed


async def test_update_someone_elses_group_is_404(client):
    ali = await user(client)
    group = (await client.post(GROUPS, json={"name": "Ali's"}, headers=ali)).json()
    sara = await user(client, email="sara@example.com")
    r = await client.patch(f"{GROUPS}/{group['id']}", json={"name": "Hacked", "version": 1}, headers=sara)
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "task_group_not_found"


# ---------- tasks inside a group ----------


async def test_create_task_in_a_group(client):
    headers = await user(client)
    group = (await client.post(GROUPS, json={"name": "Work"}, headers=headers)).json()

    r = await client.post(TASKS, json={"title": "Report", "group_id": group["id"]}, headers=headers)
    assert r.status_code == 201, r.text
    assert r.json()["group_id"] == group["id"]
    assert (await client.get(f"{GROUPS}/{group['id']}", headers=headers)).json()["task_count"] == 1

    # Left out: the task goes to the inbox
    inbox = (await client.post(TASKS, json={"title": "Loose"}, headers=headers)).json()
    assert inbox["group_id"] is None


async def test_each_group_has_its_own_order(client):
    headers = await user(client)
    work = (await client.post(GROUPS, json={"name": "Work"}, headers=headers)).json()
    home = (await client.post(GROUPS, json={"name": "Home"}, headers=headers)).json()

    async def add(title, group):
        body = {"title": title} | ({"group_id": group["id"]} if group else {})
        return Decimal((await client.post(TASKS, json=body, headers=headers)).json()["position"])

    assert await add("w1", work) == 1
    assert await add("i1", None) == 1  # the inbox counts on its own
    assert await add("h1", home) == 1
    assert await add("w2", work) == 2
    assert await add("i2", None) == 2


async def test_create_task_in_bad_group(client):
    ali = await user(client)
    group = (await client.post(GROUPS, json={"name": "Ali's"}, headers=ali)).json()
    sara = await user(client, email="sara@example.com")

    for group_id, headers in [(group["id"], sara), (str(uuid.uuid4()), ali)]:
        r = await client.post(TASKS, json={"title": "T", "group_id": group_id}, headers=headers)
        assert r.status_code == 404
        assert r.json()["error"]["code"] == "task_group_not_found"

    r = await client.post(TASKS, json={"title": "T", "group_id": "not-a-uuid"}, headers=ali)
    assert r.status_code == 422
    for headers in [ali, sara]:
        assert (await client.get(TASKS, headers=headers)).json()["total"] == 0  # nothing was created


async def test_archived_group_takes_no_new_tasks(client):
    headers = await user(client)
    group = (await client.post(GROUPS, json={"name": "Old"}, headers=headers)).json()
    await client.patch(f"{GROUPS}/{group['id']}", json={"is_archived": True, "version": 1}, headers=headers)

    r = await client.post(TASKS, json={"title": "T", "group_id": group["id"]}, headers=headers)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "task_group_archived"

    await client.patch(f"{GROUPS}/{group['id']}", json={"is_archived": False, "version": 2}, headers=headers)
    r = await client.post(TASKS, json={"title": "T", "group_id": group["id"]}, headers=headers)
    assert r.status_code == 201


async def test_list_group_tasks(client):
    headers = await user(client)
    work = (await client.post(GROUPS, json={"name": "Work"}, headers=headers)).json()
    url = f"{GROUPS}/{work['id']}/tasks"
    for title in ["a", "b", "c"]:
        await client.post(TASKS, json={"title": title, "group_id": work["id"]}, headers=headers)
    await client.post(TASKS, json={"title": "inbox"}, headers=headers)

    page = (await client.get(url, headers=headers)).json()
    assert page["total"] == 3
    assert [t["title"] for t in page["items"]] == ["a", "b", "c"]  # in order, no inbox task

    # pagination, status filter and deleted tasks work like GET /tasks
    page = (await client.get(url, params={"skip": 1, "limit": 1}, headers=headers)).json()
    assert [t["title"] for t in page["items"]] == ["b"]
    a, b, _ = (await client.get(url, headers=headers)).json()["items"]
    await client.post(f"{TASKS}/{a['id']}/complete", headers=headers)
    await client.delete(f"{TASKS}/{b['id']}", headers=headers)
    done = (await client.get(url, params={"status": "done"}, headers=headers)).json()
    assert [t["title"] for t in done["items"]] == ["a"]
    assert (await client.get(url, headers=headers)).json()["total"] == 2


async def test_list_tasks_of_missing_or_someone_elses_group_is_404(client):
    ali = await user(client)
    group = (await client.post(GROUPS, json={"name": "Ali's"}, headers=ali)).json()
    sara = await user(client, email="sara@example.com")

    for group_id, headers in [(group["id"], sara), (str(uuid.uuid4()), ali)]:
        r = await client.get(f"{GROUPS}/{group_id}/tasks", headers=headers)
        assert r.status_code == 404
        assert r.json()["error"]["code"] == "task_group_not_found"


# ---------- delete ----------


async def make_group_with_tasks(client, headers, name, *titles):
    group = (await client.post(GROUPS, json={"name": name}, headers=headers)).json()
    for title in titles:
        await client.post(TASKS, json={"title": title, "group_id": group["id"]}, headers=headers)
    return group


async def test_delete_empty_group(client):
    headers = await user(client)
    group = (await client.post(GROUPS, json={"name": "Empty"}, headers=headers)).json()

    r = await client.delete(f"{GROUPS}/{group['id']}", headers=headers)
    assert r.status_code == 204
    assert (await client.get(f"{GROUPS}/{group['id']}", headers=headers)).status_code == 404
    assert (await client.get(GROUPS, headers=headers)).json()["total"] == 0
    # The name can be used again
    assert (await client.post(GROUPS, json={"name": "Empty"}, headers=headers)).status_code == 201


async def test_delete_group_with_tasks_needs_on_tasks(client):
    headers = await user(client)
    group = await make_group_with_tasks(client, headers, "Work", "a", "b")

    r = await client.delete(f"{GROUPS}/{group['id']}", headers=headers)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "task_group_not_empty"
    # Nothing changed
    assert (await client.get(f"{GROUPS}/{group['id']}/tasks", headers=headers)).json()["total"] == 2


async def test_delete_group_unassign_moves_tasks_to_the_inbox_end(client):
    headers = await user(client)
    await client.post(TASKS, json={"title": "inbox 1"}, headers=headers)
    group = await make_group_with_tasks(client, headers, "Work", "a", "b")

    r = await client.delete(f"{GROUPS}/{group['id']}", params={"on_tasks": "unassign"}, headers=headers)
    assert r.status_code == 204

    tasks = (await client.get(TASKS, headers=headers)).json()["items"]
    assert [(t["title"], t["group_id"]) for t in tasks] == [("inbox 1", None), ("a", None), ("b", None)]
    positions = [Decimal(t["position"]) for t in tasks]
    assert positions == sorted(positions) and len(set(positions)) == 3  # no clashes with inbox tasks


async def test_delete_group_and_its_tasks(client):
    headers = await user(client)
    await client.post(TASKS, json={"title": "inbox"}, headers=headers)
    group = await make_group_with_tasks(client, headers, "Work", "a", "b")

    r = await client.delete(f"{GROUPS}/{group['id']}", params={"on_tasks": "delete"}, headers=headers)
    assert r.status_code == 204
    assert [t["title"] for t in (await client.get(TASKS, headers=headers)).json()["items"]] == ["inbox"]


async def test_delete_group_bad_requests(client):
    ali = await user(client)
    group = await make_group_with_tasks(client, ali, "Ali's", "a")
    sara = await user(client, email="sara@example.com")

    r = await client.delete(f"{GROUPS}/{group['id']}", params={"on_tasks": "delete"}, headers=sara)
    assert r.status_code == 404  # someone else's group
    r = await client.delete(f"{GROUPS}/{group['id']}", params={"on_tasks": "keep"}, headers=ali)
    assert r.status_code == 422  # not a valid choice
    r = await client.delete(f"{GROUPS}/{uuid.uuid4()}", headers=ali)
    assert r.status_code == 404
    assert (await client.get(f"{GROUPS}/{group['id']}/tasks", headers=ali)).json()["total"] == 1  # untouched


# ---------- add many tasks to a group ----------


async def add_to_group(client, headers, group, task_ids):
    return await client.post(f"{GROUPS}/{group['id']}/tasks", json={"task_ids": task_ids}, headers=headers)


async def titles_in(client, headers, group):
    page = (await client.get(f"{GROUPS}/{group['id']}/tasks", params={"limit": 100}, headers=headers)).json()
    return [t["title"] for t in page["items"]]


async def test_add_tasks_to_group(client):
    headers = await user(client)
    work = await make_group_with_tasks(client, headers, "Work", "already here")
    home = await make_group_with_tasks(client, headers, "Home", "from home")
    inbox = [(await client.post(TASKS, json={"title": t}, headers=headers)).json() for t in ["x", "y"]]
    from_home = (await client.get(f"{GROUPS}/{home['id']}/tasks", headers=headers)).json()["items"][0]
    already = (await client.get(f"{GROUPS}/{work['id']}/tasks", headers=headers)).json()["items"][0]

    ids = [inbox[1]["id"], already["id"], from_home["id"], inbox[0]["id"], inbox[1]["id"]]  # y repeated
    r = await add_to_group(client, headers, work, ids)
    assert r.status_code == 200, r.text
    assert [t["title"] for t in r.json()] == ["y", "already here", "from home", "x"]  # repeat dropped
    assert all(t["group_id"] == work["id"] for t in r.json())

    # The one already here kept its place; the rest joined the end in the order sent
    assert await titles_in(client, headers, work) == ["already here", "y", "from home", "x"]
    assert await titles_in(client, headers, home) == []


async def test_add_tasks_is_all_or_nothing(client):
    ali = await user(client)
    group = (await client.post(GROUPS, json={"name": "Work"}, headers=ali)).json()
    good = (await client.post(TASKS, json={"title": "good"}, headers=ali)).json()
    deleted = (await client.post(TASKS, json={"title": "deleted"}, headers=ali)).json()
    await client.delete(f"{TASKS}/{deleted['id']}", headers=ali)
    sara = await user(client, email="sara@example.com")
    saras = (await client.post(TASKS, json={"title": "sara's"}, headers=sara)).json()
    missing = str(uuid.uuid4())

    r = await add_to_group(client, ali, group, [good["id"], missing, deleted["id"], saras["id"]])
    assert r.status_code == 422
    error = r.json()["error"]
    assert error["code"] == "validation_error"
    assert [d["field"] for d in error["details"]] == ["task_ids[1]", "task_ids[2]", "task_ids[3]"]

    # Not even the good one moved
    assert (await client.get(f"{TASKS}/{good['id']}", headers=ali)).json()["group_id"] is None
    assert (await client.get(f"{TASKS}/{saras['id']}", headers=sara)).json()["group_id"] is None


async def test_add_tasks_bad_requests(client):
    headers = await user(client)
    group = (await client.post(GROUPS, json={"name": "Work"}, headers=headers)).json()
    task = (await client.post(TASKS, json={"title": "t"}, headers=headers)).json()

    for body in [{}, {"task_ids": []}, {"task_ids": ["nope"]}, {"task_ids": [str(uuid.uuid4())] * 101}]:
        r = await client.post(f"{GROUPS}/{group['id']}/tasks", json=body, headers=headers)
        assert r.status_code == 422, body

    r = await add_to_group(client, headers, {"id": str(uuid.uuid4())}, [task["id"]])
    assert r.status_code == 404

    await client.patch(f"{GROUPS}/{group['id']}", json={"is_archived": True, "version": 1}, headers=headers)
    r = await add_to_group(client, headers, group, [task["id"]])
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "task_group_archived"


async def test_move_50_tasks_between_groups_in_one_transaction(client):
    """The spec's acceptance test: 50 tasks move in one commit, and the source group keeps a correct order."""
    headers = await user(client)
    source = await make_group_with_tasks(client, headers, "Source", *[f"t{i:02}" for i in range(60)])
    target = await make_group_with_tasks(client, headers, "Target", "first")
    tasks = (await client.get(f"{GROUPS}/{source['id']}/tasks", params={"limit": 100}, headers=headers)).json()
    moving = [t["id"] for t in tasks["items"] if int(t["title"][1:]) % 6 != 0]  # every task but t00, t06, ...
    assert len(moving) == 50

    commits = []
    listener = lambda session: commits.append(session)  # noqa: E731
    event.listen(Session, "after_commit", listener)
    try:
        r = await add_to_group(client, headers, target, moving)
    finally:
        event.remove(Session, "after_commit", listener)
    assert r.status_code == 200, r.text
    assert len(commits) == 1  # all 50 tasks were saved in a single transaction

    target_titles = await titles_in(client, headers, target)
    assert target_titles == ["first"] + [f"t{i:02}" for i in range(60) if i % 6 != 0]
    # The 10 left behind are still in their original order
    assert await titles_in(client, headers, source) == [f"t{i:02}" for i in range(0, 60, 6)]


# ---------- move one task ----------


async def move(client, headers, task, **body):
    return await client.post(f"{TASKS}/{task['id']}/move", json=body, headers=headers)


async def inbox_titles(client, headers):
    tasks = (await client.get(TASKS, params={"limit": 100}, headers=headers)).json()["items"]
    return [t["title"] for t in tasks if t["group_id"] is None]


async def test_move_inside_the_same_list(client):
    headers = await user(client)
    a, b, c = [(await client.post(TASKS, json={"title": t}, headers=headers)).json() for t in "abc"]

    r = await move(client, headers, c, after_task_id=a["id"])  # between a (1) and b (2)
    assert r.status_code == 200, r.text
    assert Decimal(r.json()["position"]) == Decimal("1.5")
    assert r.json()["version"] == 2
    assert await inbox_titles(client, headers) == ["a", "c", "b"]

    await move(client, headers, a, after_task_id=b["id"])  # to the bottom
    assert await inbox_titles(client, headers) == ["c", "b", "a"]

    await move(client, headers, b)  # no after_task_id: to the top
    assert await inbox_titles(client, headers) == ["b", "c", "a"]


async def test_move_to_another_group_and_back_to_the_inbox(client):
    headers = await user(client)
    work = await make_group_with_tasks(client, headers, "Work", "w1", "w2")
    w1, w2 = (await client.get(f"{GROUPS}/{work['id']}/tasks", headers=headers)).json()["items"]
    task = (await client.post(TASKS, json={"title": "x"}, headers=headers)).json()

    r = await move(client, headers, task, group_id=work["id"], after_task_id=w1["id"])
    assert r.json()["group_id"] == work["id"]
    assert await titles_in(client, headers, work) == ["w1", "x", "w2"]
    assert await inbox_titles(client, headers) == []

    # group_id null = the inbox
    r = await move(client, headers, w2, group_id=None)
    assert r.json()["group_id"] is None
    assert await titles_in(client, headers, work) == ["w1", "x"]
    assert await inbox_titles(client, headers) == ["w2"]


async def test_move_renumbers_when_there_is_no_room(client, db):
    headers = await user(client)
    a, b, c = [(await client.post(TASKS, json={"title": t}, headers=headers)).json() for t in "abc"]
    # Squeeze a and b so close together that nothing fits between them
    await db.execute(update(Task).where(Task.id == uuid.UUID(b["id"])).values(position=Decimal("1.0000001")))
    await db.commit()

    r = await move(client, headers, c, after_task_id=a["id"])
    assert r.status_code == 200, r.text
    tasks = (await client.get(TASKS, headers=headers)).json()["items"]
    assert [(t["title"], Decimal(t["position"])) for t in tasks] == [
        ("a", Decimal(1)),
        ("c", Decimal(2)),
        ("b", Decimal(3)),
    ]


async def test_many_moves_into_the_same_gap_keep_the_order(client):
    """Each move halves the gap; once it gets too small the list is renumbered, and the order is never wrong."""
    headers = await user(client)
    a, b = [(await client.post(TASKS, json={"title": t}, headers=headers)).json() for t in "ab"]
    expected = ["a", "b"]
    for i in range(30):
        task = (await client.post(TASKS, json={"title": f"n{i}"}, headers=headers)).json()
        r = await move(client, headers, task, after_task_id=a["id"])  # always right after a
        assert r.status_code == 200, r.text
        expected.insert(1, f"n{i}")
    assert await inbox_titles(client, headers) == expected


async def test_move_bad_requests(client):
    ali = await user(client)
    work = await make_group_with_tasks(client, ali, "Work", "in work")
    in_work = (await client.get(f"{GROUPS}/{work['id']}/tasks", headers=ali)).json()["items"][0]
    task = (await client.post(TASKS, json={"title": "t"}, headers=ali)).json()
    sara = await user(client, email="sara@example.com")
    saras = (await client.post(TASKS, json={"title": "sara's"}, headers=sara)).json()

    bad_after = [task["id"], str(uuid.uuid4()), saras["id"], in_work["id"]]  # itself, missing, not mine, other list
    for after_id in bad_after:
        r = await move(client, ali, task, after_task_id=after_id)
        assert r.status_code == 422, after_id
        assert r.json()["error"]["details"][0]["field"] == "after_task_id"

    assert (await move(client, ali, task, group_id=str(uuid.uuid4()))).status_code == 404
    assert (await move(client, sara, task)).status_code == 404  # not her task
    assert (await move(client, ali, task, position=5)).status_code == 422  # unknown field

    await client.patch(f"{GROUPS}/{work['id']}", json={"is_archived": True, "version": 1}, headers=ali)
    r = await move(client, ali, task, group_id=work["id"])
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "task_group_archived"
    # Reordering inside an archived group is still fine: no new task joins it
    assert (await move(client, ali, in_work)).status_code == 200

    assert (await client.get(f"{TASKS}/{task['id']}", headers=ali)).json()["version"] == 1  # never changed
