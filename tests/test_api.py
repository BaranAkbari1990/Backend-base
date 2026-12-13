from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import settings
from app.core.security import create_access_token

API = "/api/v1"


def register(client, email="ali@example.com", password="secret123"):
    r = client.post(f"{API}/auth/register", json={"email": email, "full_name": "Ali", "password": password})
    assert r.status_code == 201, r.text
    return r.json()


def login(client, email="ali@example.com", password="secret123"):
    r = client.post(f"{API}/auth/login", data={"username": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_health(client):
    assert client.get(f"{API}/health").json() == {"status": "ok", "database": "ok"}


# ---------- auth ----------

def test_register_login_me(client):
    user = register(client)
    assert "password" not in user and "hashed_password" not in user
    assert client.post(f"{API}/auth/register", json={"email": user["email"], "password": "secret123"}).status_code == 409

    headers = login(client)
    me = client.get(f"{API}/auth/me", headers=headers)
    assert me.status_code == 200 and me.json()["email"] == user["email"]


def test_login_wrong_credentials(client):
    register(client)
    bad_pw = client.post(f"{API}/auth/login", data={"username": "ali@example.com", "password": "wrong-pass"})
    no_user = client.post(f"{API}/auth/login", data={"username": "nobody@example.com", "password": "secret123"})
    assert bad_pw.status_code == no_user.status_code == 401
    assert bad_pw.json() == no_user.json()  # same message, so emails can't be probed


def test_protected_routes_need_token(client):
    assert client.get(f"{API}/auth/me").status_code == 401
    assert client.get(f"{API}/users").status_code == 401
    assert client.post(f"{API}/items", json={"title": "X"}).status_code == 401
    bad = {"Authorization": "Bearer not-a-real-token"}
    assert client.get(f"{API}/auth/me", headers=bad).status_code == 401


def test_expired_and_forged_tokens(client):
    user = register(client)
    expired = create_access_token(user["id"], expires_minutes=-1)
    assert client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401

    forged = jwt.encode(
        {"sub": str(user["id"]), "type": "access", "exp": datetime.now(UTC) + timedelta(hours=1)},
        "a-different-secret-key-that-is-long-enough-123",
        algorithm=settings.JWT_ALGORITHM,
    )
    assert client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401


def test_inactive_user_cannot_login(client):
    user = register(client)
    headers = login(client)
    client.patch(f"{API}/users/{user['id']}", json={"is_active": False}, headers=headers)
    r = client.post(f"{API}/auth/login", data={"username": "ali@example.com", "password": "secret123"})
    assert r.status_code == 401
    assert client.get(f"{API}/auth/me", headers=headers).status_code == 401  # old token stops working too


# ---------- users ----------

def test_user_crud(client):
    user = register(client)
    other = register(client, email="sara@example.com")
    headers = login(client)

    assert client.get(f"{API}/users/{user['id']}", headers=headers).json()["email"] == user["email"]
    assert client.get(f"{API}/users", headers=headers).json()["total"] == 2

    r = client.patch(f"{API}/users/{user['id']}", json={"full_name": "Ali Rezaei"}, headers=headers)
    assert r.json()["full_name"] == "Ali Rezaei"

    # can't change or delete someone else
    assert client.patch(f"{API}/users/{other['id']}", json={"full_name": "x"}, headers=headers).status_code == 403
    assert client.delete(f"{API}/users/{other['id']}", headers=headers).status_code == 403

    # password change: old one stops working, new one works
    client.patch(f"{API}/users/{user['id']}", json={"password": "newsecret123"}, headers=headers)
    assert client.post(f"{API}/auth/login", data={"username": user["email"], "password": "secret123"}).status_code == 401
    login(client, password="newsecret123")

    assert client.delete(f"{API}/users/{user['id']}", headers=headers).status_code == 204
    assert client.get(f"{API}/auth/me", headers=headers).status_code == 401  # deleted user's token is dead


# ---------- items ----------

def test_item_crud(client):
    user = register(client)
    headers = login(client)

    r = client.post(f"{API}/items", json={"title": "Book", "price": "12.50"}, headers=headers)
    assert r.status_code == 201, r.text
    item = r.json()
    assert item["owner_id"] == user["id"]  # owner comes from the token

    assert client.get(f"{API}/items", params={"owner_id": user["id"]}, headers=headers).json()["total"] == 1

    r = client.patch(f"{API}/items/{item['id']}", json={"price": "20"}, headers=headers)
    assert r.json()["price"] == "20.00"

    assert client.delete(f"{API}/items/{item['id']}", headers=headers).status_code == 204
    assert client.get(f"{API}/items/{item['id']}", headers=headers).status_code == 404


def test_cannot_change_others_items(client):
    register(client)
    register(client, email="sara@example.com")
    ali, sara = login(client), login(client, email="sara@example.com")

    item = client.post(f"{API}/items", json={"title": "Ali's book"}, headers=ali).json()
    assert client.get(f"{API}/items/{item['id']}", headers=sara).status_code == 200  # can read
    assert client.patch(f"{API}/items/{item['id']}", json={"title": "mine"}, headers=sara).status_code == 403
    assert client.delete(f"{API}/items/{item['id']}", headers=sara).status_code == 403


def test_validation(client):
    assert client.post(f"{API}/auth/register", json={"email": "bad", "password": "short"}).status_code == 422
