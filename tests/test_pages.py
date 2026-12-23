from html.parser import HTMLParser

import pytest
from fastapi.testclient import TestClient


class FormParser(HTMLParser):
    """Collects the bits of a page the accessibility criteria talk about."""

    def __init__(self) -> None:
        super().__init__()
        self.label_for: set[str] = set()
        self.inputs: dict[str, dict[str, str | None]] = {}
        self.buttons: list[dict[str, str | None]] = []
        self.live_regions: list[dict[str, str | None]] = []
        self.html_lang: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = dict(attrs)
        if tag == "html":
            self.html_lang = a.get("lang")
        elif tag == "label" and a.get("for"):
            self.label_for.add(a["for"])
        elif tag == "input":
            self.inputs[a["id"]] = a
        elif tag == "button":
            self.buttons.append(a)
        if "aria-live" in a:
            self.live_regions.append(a)


def parse(client: TestClient, path: str) -> FormParser:
    response = client.get(path)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    parser = FormParser()
    parser.feed(response.text)
    return parser


@pytest.mark.parametrize(
    ("path", "fields"),
    [
        ("/register", {"email": "email", "password": "password", "confirm": "password"}),
        ("/login", {"email": "email", "password": "password"}),
    ],
)
def test_auth_pages_have_labelled_fields_a_button_and_a_live_region(
    client: TestClient, path: str, fields: dict[str, str]
) -> None:
    page = parse(client, path)

    assert page.html_lang == "en"
    assert set(page.inputs) == set(fields)
    for field_id, field_type in fields.items():
        assert page.inputs[field_id]["type"] == field_type
        assert field_id in page.label_for, f"<input id={field_id}> has no <label for>"
        assert page.inputs[field_id].get("autocomplete")
    assert any(b.get("type") == "submit" for b in page.buttons)
    assert any(r.get("aria-live") == "polite" for r in page.live_regions)


def test_protected_page_is_served_and_has_a_live_region(client: TestClient) -> None:
    page = parse(client, "/")

    assert any(r.get("aria-live") == "polite" for r in page.live_regions)


@pytest.mark.parametrize(
    "asset",
    ["/static/css/style.css", "/static/js/api.js", "/static/js/login.js",
     "/static/js/register.js", "/static/js/home.js"],
)
def test_static_assets_are_served(client: TestClient, asset: str) -> None:
    assert client.get(asset).status_code == 200


def test_fetch_sends_the_session_cookie(client: TestClient) -> None:
    assert 'credentials: "same-origin"' in client.get("/static/js/api.js").text


def test_css_has_visible_focus_styles(client: TestClient) -> None:
    assert ":focus-visible" in client.get("/static/css/style.css").text


def test_pages_are_not_in_the_api_docs(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]

    assert not {"/", "/login", "/register"} & set(paths)
