"""Voice endpoints. Groq is never really called: a fake transport plays its part.

httpx.MockTransport hands every outgoing request to a function we write, and sends back
whatever that function returns. So the real GroqClient code runs, but offline and for free.
"""

from collections.abc import Callable

import httpx
import pytest

from app.api.deps import get_groq
from app.core.config import Settings, settings
from app.integrations.groq import GroqClient
from app.main import app
from tests.test_api import API
from tests.test_tasks import user

TRANSCRIBE = f"{API}/voice/transcribe"
AUDIO = {"file": ("note.m4a", b"fake audio bytes", "audio/m4a")}


def fake_groq(
    handler: Callable[[httpx.Request], httpx.Response], api_key: str | None = "test-key"
) -> list[httpx.Request]:
    """Makes the API use a Groq that answers with `handler`. Returns the list of requests it received."""
    seen: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    config = Settings(GROQ_API_KEY=api_key)
    http = httpx.AsyncClient(transport=httpx.MockTransport(record))
    app.dependency_overrides[get_groq] = lambda: GroqClient(http, config)
    return seen


async def test_transcribe(client):
    seen = fake_groq(lambda request: httpx.Response(200, json={"text": "  Buy milk tomorrow  "}))
    headers = await user(client)

    r = await client.post(TRANSCRIBE, files=AUDIO, params={"language": "en"}, headers=headers)
    assert r.status_code == 200, r.text
    assert r.json() == {"text": "Buy milk tomorrow"}

    [request] = seen
    assert request.url == "https://api.groq.com/openai/v1/audio/transcriptions"
    assert request.headers["authorization"] == "Bearer test-key"
    body = request.content
    assert b"whisper-large-v3-turbo" in body and b"fake audio bytes" in body
    assert b'name="language"' in body and b"en" in body


async def test_transcribe_needs_login(client):
    seen = fake_groq(lambda request: httpx.Response(200, json={"text": "x"}))
    assert (await client.post(TRANSCRIBE, files=AUDIO)).status_code == 401
    assert seen == []  # Groq was never called


async def test_transcribe_checks_the_file(client, monkeypatch: pytest.MonkeyPatch):
    seen = fake_groq(lambda request: httpx.Response(200, json={"text": "x"}))
    headers = await user(client)

    r = await client.post(TRANSCRIBE, files={"file": ("notes.txt", b"hello", "text/plain")}, headers=headers)
    assert r.status_code == 422
    assert r.json()["error"]["details"][0]["field"] == "file"

    r = await client.post(TRANSCRIBE, files={"file": ("empty.mp3", b"", "audio/mpeg")}, headers=headers)
    assert r.status_code == 422

    r = await client.post(TRANSCRIBE, files=AUDIO, params={"language": "persian"}, headers=headers)
    assert r.status_code == 422

    monkeypatch.setattr(settings, "VOICE_MAX_UPLOAD_MB", 0)  # now every non-empty file is too big
    r = await client.post(TRANSCRIBE, files=AUDIO, headers=headers)
    assert r.status_code == 413
    assert r.json()["error"]["code"] == "payload_too_large"

    assert seen == []  # bad files never reach Groq


async def test_transcribe_without_api_key_is_503(client):
    seen = fake_groq(lambda request: httpx.Response(200, json={"text": "x"}), api_key=None)
    headers = await user(client)
    r = await client.post(TRANSCRIBE, files=AUDIO, headers=headers)
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "ai_not_configured"
    assert seen == []


@pytest.mark.parametrize(
    ("groq_status", "status", "code"),
    [
        (429, 429, "ai_rate_limited"),  # free limit used up
        (400, 422, "invalid_audio"),  # Groq could not read the file
        (500, 503, "ai_unavailable"),  # Groq is having a bad day
        (401, 503, "ai_unavailable"),  # our key is wrong: the client can't fix that, so not a 401 for them
    ],
)
async def test_groq_errors_become_clean_errors(client, groq_status, status, code):
    fake_groq(
        lambda request: httpx.Response(groq_status, json={"error": {"message": "nope"}}, headers={"retry-after": "7"})
    )
    headers = await user(client)
    r = await client.post(TRANSCRIBE, files=AUDIO, headers=headers)
    assert r.status_code == status
    assert r.json()["error"]["code"] == code
    assert "nope" not in r.text  # Groq's own message stays in our logs, not in the answer
    if status == 429:
        assert r.headers["retry-after"] == "7"


async def test_groq_unreachable_is_503(client):
    def no_network(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("timed out", request=request)

    fake_groq(no_network)
    headers = await user(client)
    r = await client.post(TRANSCRIBE, files=AUDIO, headers=headers)
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "ai_unavailable"


def test_api_key_never_shows_in_settings_output():
    config = Settings(GROQ_API_KEY="super-secret")
    assert "super-secret" not in repr(config) and "super-secret" not in str(config.model_dump())
