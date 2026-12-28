from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import setup_logging
from app.core.request_id import RequestIdMiddleware
from app.db.session import engine
from app.integrations.groq import close_http_client
from app.schemas.common import ErrorResponse


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield  # the app runs here
    await engine.dispose()  # on shutdown, close every pooled DB connection cleanly
    await close_http_client()  # and the connections to Groq


def create_app() -> FastAPI:
    setup_logging(settings.LOG_LEVEL)

    # No debug=True here on purpose: in debug mode Starlette sends the full traceback to the
    # client instead of our error handler. Tracebacks go to the server log instead.
    app = FastAPI(title=settings.APP_NAME, version="0.1.0", lifespan=lifespan)

    if settings.cors_origins_list:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins_list,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    # Added last, so it is the outermost layer: every request gets an id before anything else runs
    app.add_middleware(RequestIdMiddleware)

    register_exception_handlers(app)
    app.include_router(
        api_router,
        prefix=settings.API_V1_PREFIX,
        # Shown in /docs on every route: errors always come in the ErrorResponse shape
        responses={
            422: {"model": ErrorResponse, "description": "Validation error"},
            "default": {"model": ErrorResponse, "description": "Any other error"},
        },
    )

    @app.get("/", include_in_schema=False)
    def root() -> dict[str, str]:
        return {"message": f"{settings.APP_NAME} is running", "docs": "/docs"}

    return app


app = create_app()
