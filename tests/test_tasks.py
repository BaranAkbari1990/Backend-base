import uuid

from tests.test_api import API

TASKS = f"{API}/tasks"


async def test_task_crud(client):
    assert (await client.get(TASKS)).json() == []

    r = await client.post(TASKS, json={"title": "  Buy milk  "})
    assert r.status_code == 201, r.text
    task = r.json()
    assert (task["title"], task["description"], task["status"], task["group_id"]) == ("Buy milk", None, "todo", None)
    url = f"{TASKS}/{task['id']}"

    second = (await client.post(TASKS, json={"title": "Second"})).json()
    assert (await client.get(TASKS)).json() == [task, second]
    assert (await client.get(url)).json() == task

    r = await client.patch(url, json={"status": "done"})
    assert r.status_code == 200, r.text
    saved = (await client.get(url)).json()
    assert saved["status"] == r.json()["status"] == "done"
    assert saved["title"] == r.json()["title"] == "Buy milk"  # not sent, so not changed

    assert (await client.delete(url)).status_code == 204
    assert (await client.get(TASKS)).json() == [second]


async def test_missing_task_is_404(client):
    url = f"{TASKS}/{uuid.uuid4()}"
    for r in (await client.get(url), await client.patch(url, json={"title": "x"}), await client.delete(url)):
        assert r.status_code == 404
        assert r.json()["error"]["code"] == "task_not_found"


async def test_task_validation(client):
    for body in ({}, {"title": "   "}, {"title": "x" * 201}, {"title": "x", "status": "dnoe"}):
        assert (await client.post(TASKS, json=body)).status_code == 422, body

    task = (await client.post(TASKS, json={"title": "x"})).json()
    for change in ({"title": ""}, {"status": "dnoe"}):
        assert (await client.patch(f"{TASKS}/{task['id']}", json=change)).status_code == 422, change
