API = "/api/v1"


def make_user(client, email="ali@example.com"):
    r = client.post(f"{API}/users", json={"email": email, "full_name": "Ali", "password": "secret123"})
    assert r.status_code == 201, r.text
    return r.json()


def test_health(client):
    assert client.get(f"{API}/health").json() == {"status": "ok", "database": "ok"}


def test_user_crud(client):
    user = make_user(client)
    assert "password" not in user and "hashed_password" not in user

    assert client.post(f"{API}/users", json={"email": user["email"], "password": "secret123"}).status_code == 409
    assert client.get(f"{API}/users/{user['id']}").json()["email"] == user["email"]

    page = client.get(f"{API}/users").json()
    assert page["total"] == 1 and len(page["items"]) == 1

    r = client.patch(f"{API}/users/{user['id']}", json={"full_name": "Ali Rezaei"})
    assert r.json()["full_name"] == "Ali Rezaei"

    assert client.delete(f"{API}/users/{user['id']}").status_code == 204
    assert client.get(f"{API}/users/{user['id']}").status_code == 404


def test_item_crud(client):
    user = make_user(client)
    r = client.post(f"{API}/items", json={"title": "Book", "price": "12.50", "owner_id": user["id"]})
    assert r.status_code == 201, r.text
    item = r.json()

    assert client.post(f"{API}/items", json={"title": "X", "owner_id": 999}).status_code == 404
    assert client.get(f"{API}/items", params={"owner_id": user["id"]}).json()["total"] == 1

    r = client.patch(f"{API}/items/{item['id']}", json={"price": "20"})
    assert r.json()["price"] == "20.00"

    assert client.delete(f"{API}/items/{item['id']}").status_code == 204
    assert client.get(f"{API}/items/{item['id']}").status_code == 404


def test_validation(client):
    assert client.post(f"{API}/users", json={"email": "bad", "password": "short"}).status_code == 422
