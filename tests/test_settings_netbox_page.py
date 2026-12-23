"""The NetBox card on the Settings page (#198): saving, testing the connection and Sync now,
end to end against the fake switch and a pretend NetBox."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import Settings
from app.db import open_db
from app.netbox import load_netbox_settings, netbox_token
from app.netbox_sync import load_results
from tests import test_switch_admin_page as admin_page
from tests.fake_netbox import TOKEN, FakeNetBox
from tests.fake_switch import FakeSwitch

switch = admin_page.switch
_csrf = admin_page._csrf  # noqa: SLF001
_text = admin_page._text  # noqa: SLF001

KEY = "test-secret-key-not-for-production"
URL = "https://netbox.example.com"


def _save(client: TestClient, **form: str):
    return client.post(
        "/settings/netbox",
        data={
            "csrf": _csrf(client, "/settings"),
            "url": URL,
            "token": TOKEN,
            "verify_tls": "on",
            "create_devices": "on",
            "site": "Home lab",
            "role": "Switch",
            "frequency": "off",
            **form,
        },
    )


def _post(client: TestClient, path: str):
    return client.post(path, data={"csrf": _csrf(client, "/settings")})


def _netbox(client: TestClient, **kwargs) -> FakeNetBox:
    netbox = FakeNetBox(**kwargs)
    client.app.state.netbox_transport = netbox.transport()  # type: ignore[attr-defined]
    return netbox


def test_the_card_is_on_the_page_and_never_shows_the_token(logged_in: TestClient) -> None:
    page = logged_in.get("/settings").text
    assert 'id="netbox"' in page and "NetBox address" in page
    assert "/settings/netbox/test" not in page and "/settings/netbox/sync" not in page
    _save(logged_in)
    page = logged_in.get("/settings").text
    assert TOKEN not in page and URL in page
    assert "/settings/netbox/test" in page and "/settings/netbox/sync" in page


def test_saving_keeps_the_settings_and_the_token_encrypted(
    logged_in: TestClient, settings: Settings
) -> None:
    response = _save(logged_in, frequency="hourly")
    assert response.status_code == 200 and "Saved." in _text(response.text)
    with open_db(settings.db_path) as conn:
        saved = load_netbox_settings(conn)
        assert netbox_token(conn, KEY) == TOKEN
    assert saved.configured and saved.frequency == "hourly" and saved.create_devices
    assert TOKEN not in response.text


def test_a_bad_form_is_refused_with_the_reason_and_nothing_is_kept(
    logged_in: TestClient, settings: Settings
) -> None:
    response = _save(logged_in, url="ftp://nope")
    assert response.status_code == 400 and "must start with https://" in _text(response.text)
    response = _save(logged_in, site="")
    assert response.status_code == 400 and "name the site and the device role" in _text(
        response.text
    )
    with open_db(settings.db_path) as conn:
        assert not load_netbox_settings(conn).configured


def test_an_empty_address_turns_it_off(logged_in: TestClient, settings: Settings) -> None:
    _save(logged_in)
    response = _save(logged_in, url="")
    assert "does not use NetBox" in _text(response.text)
    with open_db(settings.db_path) as conn:
        assert not load_netbox_settings(conn).configured


def test_the_connection_test_says_which_netbox_it_found(logged_in: TestClient) -> None:
    _netbox(logged_in)
    _save(logged_in)
    response = _post(logged_in, "/settings/netbox/test")
    assert response.status_code == 200 and "Connected to NetBox 4.2.5." in _text(response.text)


def test_the_connection_test_with_a_wrong_token_says_so(logged_in: TestClient) -> None:
    _netbox(logged_in, token="a-different-token")
    _save(logged_in)
    response = _post(logged_in, "/settings/netbox/test")
    assert response.status_code == 502
    assert "refused the API token" in _text(response.text) and TOKEN not in response.text


def test_the_buttons_need_the_settings_first(logged_in: TestClient) -> None:
    for path in ("/settings/netbox/test", "/settings/netbox/sync"):
        response = _post(logged_in, path)
        assert response.status_code == 400 and "Save NetBox's address" in _text(response.text)


def test_sync_now_copies_the_switch_and_shows_what_it_did(
    logged_in: TestClient, switch: FakeSwitch, settings: Settings
) -> None:
    netbox = _netbox(logged_in)
    _save(logged_in)
    response = _post(logged_in, "/settings/netbox/sync")
    assert response.status_code == 200
    text = _text(response.text)
    assert "Synced 1 switch(es) into NetBox." in text
    assert "Interfaces:" in text and "VLANs:" in text and "Last sync" in text
    assert netbox.objects["/dcim/devices/"][0]["name"] == switch.hostname
    with open_db(settings.db_path) as conn:
        assert load_results(conn)[1].ok


def test_sync_now_that_found_a_problem_says_so(logged_in: TestClient, switch: FakeSwitch) -> None:
    _netbox(logged_in)
    _save(logged_in, create_devices="", site="", role="")
    response = _post(logged_in, "/settings/netbox/sync")
    text = _text(response.text)
    assert "did not sync cleanly" in text and "no device named" in text


def test_sync_now_is_recorded_in_the_activity_log(
    logged_in: TestClient, switch: FakeSwitch
) -> None:
    _netbox(logged_in)
    _save(logged_in)
    _post(logged_in, "/settings/netbox/sync")
    text = _text(logged_in.get("/activity").text)
    assert "Set the NetBox sync" in text and "Synced 1 switch(es) into NetBox" in text
    assert TOKEN not in text


def test_sync_now_with_no_switch_says_so(logged_in: TestClient) -> None:
    _netbox(logged_in)
    _save(logged_in)
    response = _post(logged_in, "/settings/netbox/sync")
    assert response.status_code == 400 and "No switch is set up" in _text(response.text)


def test_the_top_bar_search_finds_the_card(logged_in: TestClient) -> None:
    page = logged_in.get("/search", params={"q": "netbox"}).text
    assert "/settings#netbox" in page
