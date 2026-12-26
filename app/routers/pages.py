"""HTML pages. They are public files; the data behind them is protected by the API
(the protected page asks GET /api/auth/me and sends anonymous visitors to /login).

Every page answers GET and HEAD (issue #28)."""

from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse

STATIC_DIR = Path(__file__).resolve().parents[2] / "static"
GET_AND_HEAD = ["GET", "HEAD"]

router = APIRouter(include_in_schema=False)


def _page(name: str) -> FileResponse:
    return FileResponse(STATIC_DIR / name, media_type="text/html")


@router.api_route("/", methods=GET_AND_HEAD)
def home() -> FileResponse:
    return _page("index.html")


@router.api_route("/login", methods=GET_AND_HEAD)
def login_page() -> FileResponse:
    return _page("login.html")


@router.api_route("/register", methods=GET_AND_HEAD)
def register_page() -> FileResponse:
    return _page("register.html")


@router.api_route("/favicon.ico", methods=GET_AND_HEAD)
def favicon() -> FileResponse:
    # Browsers and Swagger UI ask for /favicon.ico directly; serve the SVG icon (issue #30).
    return FileResponse(STATIC_DIR / "favicon.svg", media_type="image/svg+xml")
