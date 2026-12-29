import uuid

from tests.test_api import API
from tests.test_tasks import TASKS

GROUPS = f"{API}/task-groups"


async def test_group_crud(client):
    r = await client.post(GROUPS, json={"name": "Work", "color": "#1a2b3c"})
    assert r.status_code == 201, r.text
    group = r.json()
    assert (group["name"], group["description"], group["color"]) == ("Work", None, "#1a2b3c")
    url = f"{GROUPS}/{group['id']}"

    assert (await client.get(GROUPS)).json() == [group]
    assert (await client.get(url)).json() == group
    assert (await client.patch(url, json={"name": "Job"})).json()["name"] == "Job"

    assert (await client.delete(url)).status_code == 204
    assert (await client.get(GROUPS)).json() == []


async def test_deleting_a_group_keeps_its_tasks(client):
    group = (await client.post(GROUPS, json={"name": "Work"})).json()
    task = (await client.post(TASKS, json={"title": "Report", "group_id": group["id"]})).json()
    assert task["group_id"] == group["id"]

    await client.delete(f"{GROUPS}/{group['id']}")
    assert (await client.get(f"{TASKS}/{task['id']}")).json()["group_id"] is None


async def test_missing_group_is_404(client):
    r = await client.get(f"{GROUPS}/{uuid.uuid4()}")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "task_group_not_found"


async def test_group_validation(client):
    for body in ({}, {"name": " "}, {"name": "x", "color": "red"}):
        assert (await client.post(GROUPS, json=body)).status_code == 422, body
