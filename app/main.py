from pathlib import Path

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app.config import Settings, get_settings
from app.routers import auth, health

STATIC_DIR = Path(__file__).resolve().parents[1] / "static"
SESSION_COOKIE = "session"
SESSION_MAX_AGE = 14 * 24 * 60 * 60  # 14 days, in seconds


async def validation_error_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    # FastAPI echoes the rejected value in "input"; drop it so a password is never sent back.
    errors = [{k: v for k, v in error.items() if k != "input"} for error in exc.errors()]
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={"detail": jsonable_encoder(errors)},
    )


def create_app(settings: Settings) -> FastAPI:
    app = FastAPI(title="Project-Web")

    # Signed (not encrypted) cookie holding only {"user_id": ...}; see docs/decisions.md.
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.session_secret,
        session_cookie=SESSION_COOKIE,
        max_age=SESSION_MAX_AGE,
        same_site="lax",
        https_only=settings.env == "production",
    )
    app.add_exception_handler(RequestValidationError, validation_error_handler)

    app.include_router(health.router, prefix="/api")
    app.include_router(auth.router, prefix="/api")
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app


app = create_app(get_settings())
