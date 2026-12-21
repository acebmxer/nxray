"""The NetBox settings and the small NetBox client (#198), against a pretend NetBox."""

from __future__ import annotations

import sqlite3

import httpx
import pytest

from app.config import Settings
from app.db import init_db, open_db
from app.netbox import (
    BATCH,
    NetBoxClient,
    NetBoxError,
    NetBoxSettingsError,
    check_connection,
    clean_url,
    load_netbox_settings,
    netbox_token,
    save_netbox_settings,
    slugify,
)
from tests.fake_netbox import TOKEN, FakeNetBox

KEY = "test-secret-key-not-for-production"
URL = "https://netbox.example.com"


def _conn(settings: Settings) -> sqlite3.Connection:
    init_db(settings.db_path)
    return sqlite3.connect(settings.db_path)


def _form(**fields: str) -> dict[str, str]:
    return {"url": URL, "token": TOKEN, "verify_tls": "on", **fields}


def _client(netbox: FakeNetBox, token: str = TOKEN) -> NetBoxClient:
    return NetBoxClient(URL, token, transport=netbox.transport())


# ---- the settings -------------------------------------------------------------------


def test_nothing_is_set_up_to_begin_with(settings: Settings) -> None:
    init_db(settings.db_path)
    with open_db(settings.db_path) as conn:
        found = load_netbox_settings(conn)
    assert not found.configured and found.frequency == "off" and found.interval == 0
    assert found.verify_tls and not found.create_devices


def test_saved_settings_come_back_and_the_token_is_stored_encrypted(settings: Settings) -> None:
    init_db(settings.db_path)
    with open_db(settings.db_path) as conn:
        saved = save_netbox_settings(
            conn,
            KEY,
            _form(create_devices="on", site="Home lab", role="Switch", frequency="daily"),
        )
        stored = conn.execute("SELECT token_encrypted FROM netbox_settings").fetchone()[0]
        assert netbox_token(conn, KEY) == TOKEN
    assert saved.configured and saved.url == URL and saved.interval == 86400
    assert saved.create_devices and saved.site == "Home lab" and saved.role == "Switch"
    assert stored and TOKEN not in stored


def test_the_token_is_unreadable_with_another_secret_key(settings: Settings) -> None:
    init_db(settings.db_path)
    with open_db(settings.db_path) as conn:
        save_netbox_settings(conn, KEY, _form())
        assert netbox_token(conn, "another-secret-key") == ""


def test_an_empty_token_keeps_the_one_there_is(settings: Settings) -> None:
    init_db(settings.db_path)
    with open_db(settings.db_path) as conn:
        save_netbox_settings(conn, KEY, _form())
        save_netbox_settings(conn, KEY, _form(token="", frequency="hourly"))
        assert netbox_token(conn, KEY) == TOKEN
        assert load_netbox_settings(conn).frequency == "hourly"


def test_a_first_save_needs_a_token(settings: Settings) -> None:
    init_db(settings.db_path)
    with open_db(settings.db_path) as conn:
        with pytest.raises(NetBoxSettingsError, match="token"):
            save_netbox_settings(conn, KEY, _form(token=""))
        assert not load_netbox_settings(conn).configured


def test_an_empty_address_turns_it_off_and_forgets_the_token(settings: Settings) -> None:
    init_db(settings.db_path)
    with open_db(settings.db_path) as conn:
        save_netbox_settings(conn, KEY, _form(frequency="daily"))
        off = save_netbox_settings(conn, KEY, {"url": ""})
        assert not off.configured and off.frequency == "off" and not off.has_token
        assert netbox_token(conn, KEY) == ""


@pytest.mark.parametrize(
    ("form", "words"),
    [
        ({"create_devices": "on", "site": "", "role": "Switch"}, "site"),
        ({"create_devices": "on", "site": "Lab", "role": ""}, "role"),
        ({"frequency": "weekly"}, "how often"),
        ({"token": "has a space"}, "token"),
        ({"site": "x" * 101}, "site"),
        ({"url": "ftp://netbox"}, "https://"),
    ],
)
def test_a_form_that_cannot_be_kept_is_refused_and_nothing_is_stored(
    settings: Settings, form: dict[str, str], words: str
) -> None:
    init_db(settings.db_path)
    with open_db(settings.db_path) as conn:
        with pytest.raises(NetBoxSettingsError, match=words):
            save_netbox_settings(conn, KEY, _form(**form))
        assert not load_netbox_settings(conn).configured


@pytest.mark.parametrize(
    ("typed", "kept"),
    [
        ("https://netbox.example.com", URL),
        ("  https://netbox.example.com/  ", URL),
        ("https://netbox.example.com/api/", URL),
        ("http://10.0.0.5:8000", "http://10.0.0.5:8000"),
        ("https://example.com/netbox/", "https://example.com/netbox"),
    ],
)
def test_the_address_is_kept_without_a_trailing_slash_or_api(typed: str, kept: str) -> None:
    assert clean_url(typed) == kept


@pytest.mark.parametrize(
    "typed",
    [
        "",
        "netbox.example.com",
        "https://user:pass@netbox.example.com",
        "https://netbox.example.com/?a=1",
        "https://netbox.example.com/#x",
        "https://netbox.example.com:abc",
        "https://netbox .example.com",
    ],
)
def test_an_address_that_is_not_a_plain_web_address_is_refused(typed: str) -> None:
    with pytest.raises(NetBoxSettingsError):
        clean_url(typed)


def test_slugs_hold_only_what_netbox_allows() -> None:
    assert slugify("N9K-C92160YC-X") == "n9k-c92160yc-x"
    assert slugify("  Home Lab!  ") == "home-lab"
    assert slugify("???") == "item"


# ---- the client ---------------------------------------------------------------------


def test_the_connection_check_names_the_version() -> None:
    with _client(FakeNetBox()) as nb:
        assert check_connection(nb) == "Connected to NetBox 4.2.5."


def test_an_old_style_token_is_sent_as_token_and_a_new_one_as_bearer() -> None:
    seen: list[str] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers["authorization"])
        return httpx.Response(200, json={"netbox-version": "4.5.0"})

    for token in ("abc123", "nbt_key.secret"):
        with NetBoxClient(URL, token, transport=httpx.MockTransport(answer)) as nb:
            nb.version()
    assert seen == ["Token abc123", "Bearer nbt_key.secret"]


def test_a_refused_token_is_explained_and_never_shown() -> None:
    with (
        _client(FakeNetBox(), token="a-wrong-token-value") as nb,
        pytest.raises(NetBoxError) as caught,
    ):
        nb.version()
    assert "refused the API token" in str(caught.value)
    assert "a-wrong-token-value" not in str(caught.value)


def test_an_address_that_is_not_netbox_is_explained() -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html>hello</html>")

    with (
        NetBoxClient(URL, TOKEN, transport=httpx.MockTransport(answer)) as nb,
        pytest.raises(NetBoxError, match="did not answer like NetBox"),
    ):
        nb.version()


def test_a_redirect_names_where_it_goes() -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        return httpx.Response(301, headers={"location": "https://netbox.example.com/"})

    with (
        NetBoxClient(URL, TOKEN, transport=httpx.MockTransport(answer)) as nb,
        pytest.raises(NetBoxError, match="redirect to https://netbox.example.com/"),
    ):
        nb.version()


def test_a_missing_page_points_at_the_address() -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, text="nope")

    with (
        NetBoxClient(URL, TOKEN, transport=httpx.MockTransport(answer)) as nb,
        pytest.raises(NetBoxError, match="Check the NetBox address"),
    ):
        nb.version()


def test_netbox_down_is_a_sentence() -> None:
    with (
        _client(FakeNetBox(reachable=False)) as nb,
        pytest.raises(NetBoxError, match="Cannot reach NetBox"),
    ):
        nb.version()


def test_a_certificate_problem_says_how_to_get_past_it() -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("[SSL: CERTIFICATE_VERIFY_FAILED] self-signed", request=request)

    with (
        NetBoxClient(URL, TOKEN, transport=httpx.MockTransport(answer)) as nb,
        pytest.raises(NetBoxError, match="Untick Check NetBox's certificate"),
    ):
        nb.version()


def test_netboxs_own_reason_for_a_bad_request_is_shown() -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json=[{"name": ["This field is required."]}, {}])

    with (
        NetBoxClient(URL, TOKEN, transport=httpx.MockTransport(answer)) as nb,
        pytest.raises(NetBoxError, match="name: This field is required."),
    ):
        nb.create("/dcim/interfaces/", [{"x": 1}])


def test_a_long_list_is_read_page_by_page() -> None:
    netbox = FakeNetBox()
    for number in range(1, 1201):
        netbox.add("/ipam/vlans/", vid=number, name=f"v{number}")
    with _client(netbox) as nb:
        found = nb.get_all("/ipam/vlans/")
    assert len(found) == 1200
    assert len([r for r in netbox.requests if r[0] == "GET"]) == 3


def test_a_big_bulk_write_is_sent_in_batches() -> None:
    netbox = FakeNetBox()
    items = [{"vid": n, "name": f"v{n}"} for n in range(1, BATCH * 2 + 6)]
    with _client(netbox) as nb:
        made = nb.create("/ipam/vlans/", items)
    assert len(made) == len(items) and len(netbox.writes()) == 3
    assert all(len(body) <= BATCH for _, _, body in netbox.writes())


def test_the_client_has_no_way_to_delete() -> None:
    assert not [name for name in dir(NetBoxClient) if "delete" in name or "remove" in name]
