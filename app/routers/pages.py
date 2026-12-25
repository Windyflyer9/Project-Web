"""HTML pages. They are public files; the data behind them is protected by the API
(the protected page asks GET /api/auth/me and sends anonymous visitors to /login)."""

from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse

STATIC_DIR = Path(__file__).resolve().parents[2] / "static"

router = APIRouter(include_in_schema=False)


def _page(name: str) -> FileResponse:
    return FileResponse(STATIC_DIR / name, media_type="text/html")


@router.get("/")
def home() -> FileResponse:
    return _page("index.html")


@router.get("/login")
def login_page() -> FileResponse:
    return _page("login.html")


@router.get("/register")
def register_page() -> FileResponse:
    return _page("register.html")
