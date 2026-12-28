from functools import lru_cache
from urllib.parse import quote_plus

from pydantic import SecretStr, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """App settings, read from environment variables and the .env file."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_NAME: str = "Backend Base"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"
    LOG_LEVEL: str = "INFO"

    POSTGRES_USER: str = "postgres"
    # Real password goes in .env only, never in code
    POSTGRES_PASSWORD: str = "postgres"
    POSTGRES_DB: str = "backend_base"
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432

    # Set DATABASE_URL directly to override the POSTGRES_* values (e.g. in tests)
    DATABASE_URL_OVERRIDE: str | None = None

    CORS_ORIGINS: str = ""

    # JWT: SECRET_KEY must be a long random string in every real environment
    SECRET_KEY: str = "change-me-in-env"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # Groq (AI for the voice assistant). The key goes in .env only. Without it the voice
    # endpoints answer 503, and everything else keeps working.
    GROQ_API_KEY: SecretStr | None = None
    GROQ_BASE_URL: str = "https://api.groq.com/openai/v1"
    GROQ_STT_MODEL: str = "whisper-large-v3-turbo"  # speech to text
    GROQ_CHAT_MODEL: str = "openai/gpt-oss-120b"  # the model that decides what to do (stage V.2)
    GROQ_TIMEOUT_SECONDS: float = 30
    VOICE_MAX_UPLOAD_MB: int = 25

    @computed_field  # type: ignore[prop-decorator]  # documented pydantic pattern mypy can't follow
    @property
    def DATABASE_URL(self) -> str:
        if self.DATABASE_URL_OVERRIDE:
            return self.DATABASE_URL_OVERRIDE
        return (
            # quote_plus so passwords with @ : / # etc. don't break the URL
            f"postgresql+psycopg://{quote_plus(self.POSTGRES_USER)}:{quote_plus(self.POSTGRES_PASSWORD)}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
