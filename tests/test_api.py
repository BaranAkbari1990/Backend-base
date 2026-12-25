from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import settings
from app.core.security import create_access_token

API = "/api/v1"


async def register(client, email="ali@example.com", password="secret123"):
    r = await client.post(f"{API}/auth/register", json={"email": email, "full_name": "Ali", "password": password})
    assert r.status_code == 201, r.text
    return r.json()


async def login(client, email="ali@example.com", password="secret123"):
    r = await client.post(f"{API}/auth/login", data={"username": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def test_health(client):
    assert (await client.get(f"{API}/health")).json() == {"status": "ok", "database": "ok"}


# ---------- auth ----------


async def test_register_login_me(client):
    user = await register(client)
    assert "password" not in user and "hashed_password" not in user
    r = await client.post(f"{API}/auth/register", json={"email": user["email"], "password": "secret123"})
    assert r.status_code == 409

    headers = await login(client)
    me = await client.get(f"{API}/auth/me", headers=headers)
    assert me.status_code == 200 and me.json()["email"] == user["email"]


async def test_login_wrong_credentials(client):
    await register(client)
    bad_pw = await client.post(f"{API}/auth/login", data={"username": "ali@example.com", "password": "wrong-pass"})
    no_user = await client.post(f"{API}/auth/login", data={"username": "nobody@example.com", "password": "secret123"})
    assert bad_pw.status_code == no_user.status_code == 401
    # same code and message, so emails can't be probed (request_id differs per request, as it should)
    for key in ("code", "message", "details"):
        assert bad_pw.json()["error"][key] == no_user.json()["error"][key]


async def test_protected_routes_need_token(client):
    assert (await client.get(f"{API}/auth/me")).status_code == 401
    assert (await client.get(f"{API}/users")).status_code == 401
    assert (await client.post(f"{API}/items", json={"title": "X"})).status_code == 401
    bad = {"Authorization": "Bearer not-a-real-token"}
    assert (await client.get(f"{API}/auth/me", headers=bad)).status_code == 401


async def test_expired_and_forged_tokens(client):
    user = await register(client)
    expired = create_access_token(user["id"], expires_minutes=-1)
    r = await client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert r.status_code == 401

    forged = jwt.encode(
        {"sub": str(user["id"]), "type": "access", "exp": datetime.now(UTC) + timedelta(hours=1)},
        "a-different-secret-key-that-is-long-enough-123",
        algorithm=settings.JWT_ALGORITHM,
    )
    r = await client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {forged}"})
    assert r.status_code == 401


async def test_inactive_user_cannot_login(client):
    user = await register(client)
    headers = await login(client)
    await client.patch(f"{API}/users/{user['id']}", json={"is_active": False}, headers=headers)
    r = await client.post(f"{API}/auth/login", data={"username": "ali@example.com", "password": "secret123"})
    assert r.status_code == 401
    assert (await client.get(f"{API}/auth/me", headers=headers)).status_code == 401  # old token stops working too


# ---------- users ----------


async def test_user_crud(client):
    user = await register(client)
    other = await register(client, email="sara@example.com")
    headers = await login(client)

    assert (await client.get(f"{API}/users/{user['id']}", headers=headers)).json()["email"] == user["email"]
    assert (await client.get(f"{API}/users", headers=headers)).json()["total"] == 2

    r = await client.patch(f"{API}/users/{user['id']}", json={"full_name": "Ali Rezaei"}, headers=headers)
    assert r.json()["full_name"] == "Ali Rezaei"

    # can't change or delete someone else
    r = await client.patch(f"{API}/users/{other['id']}", json={"full_name": "x"}, headers=headers)
    assert r.status_code == 403
    assert (await client.delete(f"{API}/users/{other['id']}", headers=headers)).status_code == 403

    # password change: old one stops working, new one works
    await client.patch(f"{API}/users/{user['id']}", json={"password": "newsecret123"}, headers=headers)
    r = await client.post(f"{API}/auth/login", data={"username": user["email"], "password": "secret123"})
    assert r.status_code == 401
    await login(client, password="newsecret123")

    assert (await client.delete(f"{API}/users/{user['id']}", headers=headers)).status_code == 204
    assert (await client.get(f"{API}/auth/me", headers=headers)).status_code == 401  # deleted user's token is dead


async def test_deleting_user_deletes_their_items(client):
    user = await register(client)
    await register(client, email="sara@example.com")
    ali, sara = await login(client), await login(client, email="sara@example.com")

    item = (await client.post(f"{API}/items", json={"title": "Book"}, headers=ali)).json()
    assert (await client.delete(f"{API}/users/{user['id']}", headers=ali)).status_code == 204
    assert (await client.get(f"{API}/items/{item['id']}", headers=sara)).status_code == 404


# ---------- items ----------


async def test_item_crud(client):
    user = await register(client)
    headers = await login(client)

    r = await client.post(f"{API}/items", json={"title": "Book", "price": "12.50"}, headers=headers)
    assert r.status_code == 201, r.text
    item = r.json()
    assert item["owner_id"] == user["id"]  # owner comes from the token

    r = await client.get(f"{API}/items", params={"owner_id": user["id"]}, headers=headers)
    assert r.json()["total"] == 1

    r = await client.patch(f"{API}/items/{item['id']}", json={"price": "20"}, headers=headers)
    assert r.json()["price"] == "20.00"

    assert (await client.delete(f"{API}/items/{item['id']}", headers=headers)).status_code == 204
    assert (await client.get(f"{API}/items/{item['id']}", headers=headers)).status_code == 404


async def test_cannot_change_others_items(client):
    await register(client)
    await register(client, email="sara@example.com")
    ali, sara = await login(client), await login(client, email="sara@example.com")

    item = (await client.post(f"{API}/items", json={"title": "Ali's book"}, headers=ali)).json()
    assert (await client.get(f"{API}/items/{item['id']}", headers=sara)).status_code == 200  # can read
    r = await client.patch(f"{API}/items/{item['id']}", json={"title": "mine"}, headers=sara)
    assert r.status_code == 403
    assert (await client.delete(f"{API}/items/{item['id']}", headers=sara)).status_code == 403


async def test_validation(client):
    r = await client.post(f"{API}/auth/register", json={"email": "bad", "password": "short"})
    assert r.status_code == 422
