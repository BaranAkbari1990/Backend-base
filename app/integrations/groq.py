"""A small client for Groq's API (https://console.groq.com/docs).

Groq speaks the same HTTP API as OpenAI, so this is plain httpx: no SDK to learn.
Every failure becomes one of our AppErrors, so the API answers with a clean error, never a 500:

    no API key           -> 503 ai_not_configured
    Groq says "slow down" -> 429 ai_rate_limited (the free tier has small limits)
    Groq says "bad file"  -> 422 invalid_audio
    timeout / Groq down   -> 503 ai_unavailable
"""

import logging
from typing import Any

import httpx

from app.core.config import Settings, settings
from app.core.exceptions import ServiceUnavailableError, TooManyRequestsError, UnprocessableError

logger = logging.getLogger(__name__)

# One shared connection pool for the whole app (opening a new TLS connection per request is slow).
_http_client: httpx.AsyncClient | None = None


def get_http_client() -> httpx.AsyncClient:
    global _http_client
    if _http_client is None:
        _http_client = httpx.AsyncClient(timeout=settings.GROQ_TIMEOUT_SECONDS)
    return _http_client


async def close_http_client() -> None:
    global _http_client
    if _http_client is not None:
        await _http_client.aclose()
        _http_client = None


class GroqClient:
    def __init__(self, http: httpx.AsyncClient, config: Settings = settings):
        self.http = http
        self.config = config

    def _headers(self) -> dict[str, str]:
        if self.config.GROQ_API_KEY is None or not self.config.GROQ_API_KEY.get_secret_value():
            raise ServiceUnavailableError(
                "The voice assistant is off: GROQ_API_KEY is not set on the server.", code="ai_not_configured"
            )
        # get_secret_value(): the key is a SecretStr, so it never shows up in logs or error messages by accident
        return {"Authorization": f"Bearer {self.config.GROQ_API_KEY.get_secret_value()}"}

    async def _post(
        self,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        data: dict[str, str] | None = None,
        files: dict[str, tuple[str, bytes]] | None = None,
    ) -> httpx.Response:
        url = f"{self.config.GROQ_BASE_URL}{path}"
        try:
            response = await self.http.post(url, headers=self._headers(), json=json, data=data, files=files)
        except httpx.HTTPError as exc:  # timeout, no internet, DNS, ...
            logger.warning("Groq request failed: %s", type(exc).__name__)
            raise ServiceUnavailableError(
                "The AI service can't be reached. Try again later.", code="ai_unavailable"
            ) from exc

        if response.status_code == 429:
            retry_after = response.headers.get("retry-after")
            error = TooManyRequestsError(
                "The AI service's free limit is used up for now. Try again in a little while.", code="ai_rate_limited"
            )
            if retry_after:
                error.headers = {"Retry-After": retry_after}  # tell the client how long to wait
            raise error
        if response.status_code >= 400:
            # Log Groq's reason for us; the client gets a short, safe message
            logger.warning("Groq answered %s on %s: %s", response.status_code, path, response.text[:500])
            if response.status_code in (400, 413, 422):
                raise UnprocessableError("The AI service could not use this input.", code="invalid_audio")
            raise ServiceUnavailableError("The AI service had a problem. Try again later.", code="ai_unavailable")
        return response

    async def transcribe(self, audio: bytes, filename: str, language: str | None = None) -> str:
        """Speech to text with Whisper. language (e.g. "fa", "en") is optional: Whisper can guess it."""
        data = {"model": self.config.GROQ_STT_MODEL, "response_format": "json"}
        if language:
            data["language"] = language
        response = await self._post("/audio/transcriptions", files={"file": (filename, audio)}, data=data)
        text: str = response.json()["text"]
        return text.strip()
