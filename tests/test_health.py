"""The health endpoint must work without a session; the healthcheck depends on it."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app import __version__


def test_healthz_is_reachable_without_logging_in(client: TestClient) -> None:
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_healthz_does_not_reveal_the_version(client: TestClient) -> None:
    # Anyone who can reach NXray can call this; the version would let a scan
    # pick out installs of a release with a known problem (#136).
    assert __version__ not in client.get("/healthz").text


def test_api_docs_are_not_exposed(client: TestClient) -> None:
    # This app stands in front of a switch; the unauthenticated FastAPI docs
    # stay off until there is a reason to expose them.
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404, f"{path} should not be served"


def test_static_files_are_served(client: TestClient) -> None:
    assert client.get("/static/style.css").status_code == 200
    assert client.get("/static/favicon.svg").status_code == 200
