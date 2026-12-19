"""API tokens, /metrics and the JSON API (issue #188)."""

from __future__ import annotations

import dataclasses
import re
import time

import pytest
from fastapi.testclient import TestClient

from app import api_tokens, history
from app.alerts import update_open
from app.api_tokens import TokenError
from app.config import Settings
from app.db import open_db
from app.metrics import Snapshot, SnapshotStore
from app.ports import parse_ports
from app.switch import parse_environment, parse_resources
from tests.conftest import TEST_PASSWORD, load_fixture, with_settings
from tests.fake_switch import ADMIN_PASSWORD, FakeSwitch


def _csrf(client: TestClient) -> str:
    match = re.search(r'name="csrf" value="([0-9a-f]+)"', client.get("/account").text)
    assert match
    return match.group(1)


def _make_token(client: TestClient, name: str = "Grafana") -> str:
    response = client.post(
        "/account/tokens/create",
        data={"csrf": _csrf(client), "name": name, "current_password": TEST_PASSWORD},
    )
    assert response.status_code == 200
    match = re.search(r'id="new-token">(nxr_[A-Za-z0-9_-]+)<', response.text)
    assert match, response.text
    return match.group(1)


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def switch(logged_in: TestClient) -> FakeSwitch:
    fake = FakeSwitch()
    logged_in.app.state.nxapi_transport = fake.transport()  # type: ignore[attr-defined]
    csrf = re.search(r'name="csrf" value="([0-9a-f]+)"', logged_in.get("/switch").text)
    assert csrf
    logged_in.post(
        "/switch/setup",
        data={
            "csrf": csrf.group(1),
            "host": "192.0.2.10",
            "port": "443",
            "admin_user": "admin",
            "admin_password": ADMIN_PASSWORD,
            "account_name": "nxray",
            "confirm_save": "yes",
        },
    )
    fake.requests.clear()
    return fake


# ---- the tokens ----


def test_a_token_is_stored_as_a_hash_and_found_by_it(logged_in: TestClient, settings) -> None:
    with open_db(settings.db_path) as conn:
        token, record = api_tokens.create_token(conn, 1, "  Home   Assistant ")
        assert record.name == "Home Assistant" and record.hint == token[-4:]
        assert token.startswith("nxr_")
        stored = conn.execute("SELECT token_hash FROM api_tokens").fetchone()[0]
        assert token not in stored and len(stored) == 64
        assert api_tokens.account_for_token(conn, token, now=100.0).id == 1
        assert api_tokens.account_for_token(conn, token + "x") is None
        assert api_tokens.list_tokens(conn, 1)[0].last_used_at == 100.0
        # A second use inside the minute does not write again.
        api_tokens.account_for_token(conn, token, now=130.0)
        assert api_tokens.list_tokens(conn, 1)[0].last_used_at == 100.0
        api_tokens.account_for_token(conn, token, now=170.0)
        assert api_tokens.list_tokens(conn, 1)[0].last_used_at == 170.0


def test_token_names_and_the_limit(logged_in: TestClient, settings) -> None:
    with open_db(settings.db_path) as conn:
        for bad in ("", "   ", "x" * 41, "a\x07b"):
            with pytest.raises(TokenError):
                api_tokens.create_token(conn, 1, bad)
        for index in range(api_tokens.MAX_TOKENS):
            api_tokens.create_token(conn, 1, f"t{index}")
        with pytest.raises(TokenError, match="Revoke one first"):
            api_tokens.create_token(conn, 1, "one too many")


def test_bearer_header_parsing() -> None:
    assert api_tokens.bearer_token("Bearer nxr_abc") == "nxr_abc"
    assert api_tokens.bearer_token("bearer nxr_abc") == "nxr_abc"
    for header in (None, "", "Bearer", "Bearer abc", "Basic nxr_abc", "nxr_abc"):
        assert api_tokens.bearer_token(header) is None


def test_the_account_page_makes_shows_once_and_revokes(logged_in: TestClient) -> None:
    created = logged_in.post(
        "/account/tokens/create",
        data={"csrf": _csrf(logged_in), "name": "Grafana", "current_password": TEST_PASSWORD},
    )
    assert created.headers["cache-control"] == "no-store"
    token = re.search(r'id="new-token">(nxr_[^<]+)<', created.text).group(1)  # type: ignore[union-attr]
    page = logged_in.get("/account")
    assert "Grafana" in page.text and token not in page.text
    assert f'<td class="mono">{token[-4:]}</td>' in page.text
    token_id = re.search(r'name="token_id" value="(\d+)"', page.text).group(1)  # type: ignore[union-attr]
    revoked = logged_in.post(
        "/account/tokens/revoke", data={"csrf": _csrf(logged_in), "token_id": token_id}
    )
    assert "is revoked" in revoked.text
    assert "You have no API tokens." in logged_in.get("/account").text
    assert logged_in.get("/api/v1/alerts", headers=_bearer(token)).status_code == 401
    # The activity log names the token, never the token.
    log = logged_in.get("/activity").text
    assert "Made the API token" in log and token not in log


def test_making_a_token_needs_the_password_and_the_csrf_token(logged_in: TestClient) -> None:
    wrong = logged_in.post(
        "/account/tokens/create",
        data={"csrf": _csrf(logged_in), "name": "x", "current_password": "nope-nope-nope"},
    )
    assert wrong.status_code == 400 and "not right" in wrong.text
    forged = logged_in.post(
        "/account/tokens/create",
        data={"csrf": "bad", "name": "x", "current_password": TEST_PASSWORD},
    )
    assert forged.status_code == 403
    assert "You have no API tokens." in logged_in.get("/account").text


def test_one_account_cannot_revoke_anothers_token(logged_in: TestClient, settings) -> None:
    with open_db(settings.db_path) as conn:
        conn.execute(
            "INSERT INTO users (username, password_hash, role, created_at) "
            "VALUES ('bob', 'x', 'viewer', 0)"
        )
        conn.commit()
        _, record = api_tokens.create_token(conn, 2, "bobs")
    response = logged_in.post(
        "/account/tokens/revoke", data={"csrf": _csrf(logged_in), "token_id": str(record.id)}
    )
    assert response.status_code == 404
    with open_db(settings.db_path) as conn:
        assert len(api_tokens.list_tokens(conn, 2)) == 1


def test_a_token_stops_with_its_account(logged_in: TestClient, settings) -> None:
    token = _make_token(logged_in)
    headers = _bearer(token)
    assert logged_in.get("/api/v1/alerts", headers=headers).status_code == 200
    with open_db(settings.db_path) as conn:
        conn.execute("UPDATE users SET disabled = 1")
        conn.commit()
    assert logged_in.get("/api/v1/alerts", headers=headers).status_code == 401
    with open_db(settings.db_path) as conn:
        conn.execute("UPDATE users SET disabled = 0")
        conn.commit()
        assert logged_in.get("/api/v1/alerts", headers=headers).status_code == 200
        conn.execute("DELETE FROM users")
        conn.commit()
        assert conn.execute("SELECT COUNT(*) FROM api_tokens").fetchone()[0] == 0


def test_a_token_opens_the_api_only(logged_in: TestClient) -> None:
    token = _make_token(logged_in)
    anonymous = logged_in
    anonymous.cookies.clear()
    headers = _bearer(token)
    # No page, no CSV, no form takes a token.
    for path in ("/", "/ports", "/ports.csv", "/account", "/activity.csv"):
        assert anonymous.get(path, headers=headers).status_code == 303
    assert anonymous.post("/account/tokens/revoke", headers=headers, data={}).status_code in (
        303,
        403,
    )
    # And a sign-in opens no API route.
    assert anonymous.get("/api/v1/alerts").status_code == 401
    assert anonymous.get("/api/v1/alerts").headers["www-authenticate"] == "Bearer"


def test_a_viewers_token_reads(logged_in: TestClient, settings) -> None:
    token = _make_token(logged_in)
    with open_db(settings.db_path) as conn:
        conn.execute("UPDATE users SET role = 'viewer'")
        conn.commit()
    assert logged_in.get("/api/v1/switches", headers=_bearer(token)).status_code == 200
    # It cannot change anything: the API has no route that does.
    for method in ("post", "put", "delete", "patch"):
        response = getattr(logged_in, method)("/api/v1/switches", headers=_bearer(token))
        assert response.status_code == 405


# ---- /metrics and the JSON API ----


def test_metrics_do_not_exist_unless_turned_on(logged_in: TestClient) -> None:
    token = _make_token(logged_in)
    assert logged_in.get("/metrics", headers=_bearer(token)).status_code == 404
    assert logged_in.get("/metrics").status_code == 404


def test_metrics_need_a_token(settings: Settings, make_client) -> None:
    client = make_client(with_settings(settings, enable_metrics=True))
    assert client.get("/metrics").status_code == 401
    assert client.get("/metrics", headers=_bearer("nxr_nope")).status_code == 401
    assert client.get("/metrics", headers={"Authorization": "Basic abc"}).status_code == 401


def test_metrics_and_the_api_report_the_latest_sample(
    settings: Settings, make_client, switch: FakeSwitch, logged_in: TestClient
) -> None:
    on = with_settings(settings, enable_metrics=True)
    client = make_client(on)
    client.post("/login", data={"username": "admin", "password": TEST_PASSWORD, "next": "/"})
    client.app.state.nxapi_transport = switch.transport()  # type: ignore[attr-defined]
    token = _make_token(client)
    headers = _bearer(token)

    empty = client.get("/metrics", headers=headers)
    assert empty.status_code == 200 and "nxray_cpu_used_percent" not in empty.text
    assert 'nxray_alerts_open{switch="nexus-lab (192.0.2.10)"} 0' in empty.text

    sampler = history.Sampler(
        on,
        lambda: switch.transport(),
        snapshots=client.app.state.snapshots,  # type: ignore[attr-defined]
    )
    assert sampler.sample_once() is None
    response = client.get("/metrics", headers=headers)
    assert response.headers["content-type"] == "text/plain; version=0.0.4; charset=utf-8"
    assert response.headers["cache-control"] == "no-store"
    text = response.text
    for name in (
        "nxray_info",
        "nxray_cpu_used_percent",
        "nxray_memory_used_percent",
        "nxray_power_draw_watts",
        "nxray_fan_speed_percent",
        "nxray_temperature_celsius",
        "nxray_port_up",
        "nxray_port_admin_up",
        "nxray_port_receive_bytes_total",
        "nxray_port_transmit_bytes_total",
        "nxray_port_errors_total",
        "nxray_port_link_resets_total",
        "nxray_switch_last_sample_timestamp_seconds",
    ):
        assert text.count(f"# TYPE {name} ") == 1, name
    assert 'nxray_port_up{switch="nexus-lab (192.0.2.10)",port="Ethernet1/1"} 0' in text
    assert "# TYPE nxray_port_errors_total counter" in text
    assert "# TYPE nxray_port_up gauge" in text

    figures = client.get("/api/v1/switches", headers=headers).json()["switches"]
    assert len(figures) == 1
    one = figures[0]
    assert one["host"] == "192.0.2.10" and one["alerts_open"] == 0
    assert one["cpu_used_percent"] is not None and one["temperatures"]
    ports = client.get(f"/api/v1/switches/{one['id']}/ports", headers=headers).json()
    assert len(ports["ports"]) == 54 and ports["sampled_at"] == one["sampled_at"]
    assert client.get("/api/v1/switches/99/ports", headers=headers).status_code == 404


def test_open_alerts_are_counted_and_listed(
    settings: Settings, make_client, switch: FakeSwitch, logged_in: TestClient
) -> None:
    client = make_client(with_settings(settings, enable_metrics=True))
    client.post("/login", data={"username": "admin", "password": TEST_PASSWORD, "next": "/"})
    headers = _bearer(_make_token(client))
    with open_db(settings.db_path) as conn:
        switch_id = conn.execute("SELECT id FROM switch_connection").fetchone()[0]
        update_open(conn, switch_id, 1000.0, {"cpu": "CPU is at 99%"})
    text = client.get("/metrics", headers=headers).text
    assert 'nxray_alerts_open{switch="nexus-lab (192.0.2.10)"} 1' in text
    listed = client.get("/api/v1/alerts", headers=headers).json()["alerts"]
    assert listed == [
        {
            "switch_id": switch_id,
            "switch": "nexus-lab (192.0.2.10)",
            "key": "cpu",
            "since": 1000.0,
            "message": "CPU is at 99%",
        }
    ]


def test_an_old_sample_gives_no_figures() -> None:
    environment = parse_environment(load_fixture("show_environment"))
    resources = parse_resources(load_fixture("show_system_resources"))
    ports = tuple(parse_ports(load_fixture("show_interface"), {}, {}))
    store = SnapshotStore()
    store.put(1, Snapshot(1000.0, environment, resources, ports))
    assert store.get(1, 1100.0, 180) is not None
    assert store.get(1, 1200.0, 180) is None
    assert store.get(2, 1100.0, 180) is None
    store.forget_except([2])
    assert store.get(1, 1100.0, 180) is None


def test_label_values_are_escaped() -> None:
    from app.metrics import SwitchFigures, render_prometheus

    text = render_prometheus("1", [SwitchFigures(1, 'a"b\\c\nd', "h", None, 2)])
    assert 'nxray_alerts_open{switch="a\\"b\\\\c\\nd"} 2' in text


def test_the_sample_time_is_in_the_metrics(
    settings: Settings, make_client, switch: FakeSwitch, logged_in: TestClient
) -> None:
    on = dataclasses.replace(settings, enable_metrics=True)
    client = make_client(on)
    client.post("/login", data={"username": "admin", "password": TEST_PASSWORD, "next": "/"})
    headers = _bearer(_make_token(client))
    before = time.time()
    history.Sampler(
        on,
        lambda: switch.transport(),
        snapshots=client.app.state.snapshots,  # type: ignore[attr-defined]
    ).sample_once()
    line = next(
        item
        for item in client.get("/metrics", headers=headers).text.splitlines()
        if item.startswith("nxray_switch_last_sample_timestamp_seconds{")
    )
    assert float(line.rsplit(" ", 1)[1]) >= before
