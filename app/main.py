from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app.config import Settings, get_settings
from app.errors import register_error_handlers
from app.routers import auth, health, pages
from app.routers.pages import STATIC_DIR
from app.security import SecurityHeadersMiddleware

SESSION_COOKIE = "session"
SESSION_MAX_AGE = 14 * 24 * 60 * 60  # 14 days, in seconds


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
    app.add_middleware(SecurityHeadersMiddleware, hsts=settings.env == "production")
    register_error_handlers(app)

    app.include_router(health.router, prefix="/api")
    app.include_router(auth.router, prefix="/api")
    app.include_router(pages.router)
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app


app = create_app(get_settings())
