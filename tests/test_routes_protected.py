"""Every route that is not deliberately public must require a session.

This walks the app's own route table rather than a hand-written list, so a
route added later is covered without anyone remembering to add it here.
"""

from __future__ import annotations

from collections.abc import Iterable

from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

# Public by design, each for a stated reason.
PUBLIC_PATHS = {
    "/healthz",  # container healthcheck, which has no session
    "/login",  # the way in
    "/logout",  # clearing a session must work even once it has expired
    # Opened by an API token, not a session: they answer 401 (or 404 for /metrics while it is
    # off) and tests/test_api_tokens.py checks that.
    "/metrics",
    "/api/v1/switches",
    "/api/v1/alerts",
}


def _collect(routes: Iterable[object], found: set[str]) -> None:
    """Walk the route tree, descending into included routers.

    Newer FastAPI releases wrap each include_router() call in a router object
    rather than flattening its routes into app.routes, so a single pass over
    app.routes can find no APIRoute at all. Descending keeps this working
    across both shapes.
    """
    for route in routes:
        if isinstance(route, APIRoute):
            if "GET" in route.methods:
                found.add(route.path)
            continue
        nested = getattr(route, "original_router", None) or getattr(route, "routes", None)
        if nested is not None:
            _collect(getattr(nested, "routes", nested), found)


def _app_get_routes(client: TestClient) -> list[str]:
    found: set[str] = set()
    _collect(getattr(client.app, "routes"), found)  # noqa: B009 - typed as plain ASGI
    return sorted(found)


def test_every_non_public_get_route_requires_login(client: TestClient) -> None:
    checked = 0
    for path in _app_get_routes(client):
        if path in PUBLIC_PATHS or "{" in path:
            continue
        response = client.get(path)
        assert response.status_code == 303, f"{path} did not redirect an anonymous caller"
        assert response.headers["location"].startswith("/login"), path
        checked += 1

    assert checked > 0, "no protected routes were exercised; the check is not working"


def test_dashboard_renders_once_logged_in(logged_in: TestClient) -> None:
    response = logged_in.get("/")
    assert response.status_code == 200
    assert "No switch connected yet" in response.text
    assert "Log out" in response.text


def test_anonymous_dashboard_redirect_preserves_destination(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 303
    assert response.headers["location"] == "/login?next=/"


def test_anonymous_redirect_keeps_the_query_string_encoded(client: TestClient) -> None:
    response = client.get("/config?a=1&b=2")
    assert response.status_code == 303
    assert response.headers["location"] == "/login?next=/config%3Fa%3D1%26b%3D2"
    # The login form carries the decoded address back, and safe_next keeps it.
    page = client.get(response.headers["location"])
    assert 'value="/config?a=1&amp;b=2"' in page.text
