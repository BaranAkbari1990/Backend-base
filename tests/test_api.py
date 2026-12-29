API = "/api/v1"


async def test_health(client):
    assert (await client.get(f"{API}/health")).json() == "ok"
