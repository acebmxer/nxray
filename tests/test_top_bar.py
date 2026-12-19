"""The top bar's update badge, its "read N seconds ago" and its search box (#191)."""

from __future__ import annotations

import importlib
import pkgutil
import re
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

import app as app_package
from app.config import Settings
from app.db import open_db
from app.protocols import Protocol
from app.routes.search import settings_pages
from app.search import Entry, find, normalise, page_entries, setting_entries
from app.users import create_user
from tests.conftest import TEST_PASSWORD, TEST_USER, with_settings
from tests.test_page_reads import Clock
from tests.test_page_reads import reusing as reusing  # the client that reuses answers
from tests.test_page_reads import switch as switch  # its fake switch


def _offer(settings: Settings, *, version: str = "9.9.9", in_progress: bool = False) -> None:
    with open_db(settings.db_path) as conn:
        conn.execute("INSERT OR IGNORE INTO update_state (id) VALUES (1)")
        conn.execute(
            "UPDATE update_state SET available = 1, in_progress = ?, target_version = ? "
            "WHERE id = 1",
            (1 if in_progress else 0, version),
        )
        conn.commit()


def _sign_in(client: TestClient, name: str, password: str) -> TestClient:
    response = client.post("/login", data={"username": name, "password": password, "next": "/"})
    assert response.status_code == 303
    return client


# ---- the update badge ---------------------------------------------------------------


def test_an_admin_sees_the_update_badge_on_every_page(
    settings: Settings, make_client: Callable[[Settings], TestClient]
) -> None:
    client = _sign_in(
        make_client(with_settings(settings, enable_self_update=True)), TEST_USER, TEST_PASSWORD
    )
    _offer(settings)
    for path in ("/", "/ports", "/account", "/users"):
        page = client.get(path).text
        assert re.search(
            r'<a class="strip-update" href="/settings#updates"[^>]*>v9\.9\.9 available</a>', page
        )
    assert 'id="updates"' in client.get("/settings").text


def test_an_offer_without_a_version_says_so_in_general_words(
    settings: Settings, make_client: Callable[[Settings], TestClient]
) -> None:
    client = _sign_in(
        make_client(with_settings(settings, enable_self_update=True)), TEST_USER, TEST_PASSWORD
    )
    _offer(settings, version="")
    assert ">Update available</a>" in client.get("/").text


@pytest.mark.parametrize("why", ["nothing offered", "update off", "running", "not an admin"])
def test_the_update_badge_stays_away_unless_it_is_useful(
    settings: Settings, make_client: Callable[[Settings], TestClient], why: str
) -> None:
    custom = with_settings(settings, enable_self_update=why != "update off")
    client = make_client(custom)
    if why == "not an admin":
        with open_db(settings.db_path) as conn:
            create_user(conn, "olive", "olive-password-1", "olive-password-1", "operator")
        _sign_in(client, "olive", "olive-password-1")
    else:
        _sign_in(client, TEST_USER, TEST_PASSWORD)
    if why != "nothing offered":
        _offer(settings, in_progress=why == "running")
    assert "strip-update" not in client.get("/").text.replace(".strip-update", "")


# ---- how old the figures are ----------------------------------------------------------


def test_a_page_says_how_old_the_answers_it_shows_are(reusing: TestClient, switch) -> None:
    clock = Clock()
    reusing.app.state.page_reads._clock = clock  # type: ignore[attr-defined]
    first = reusing.get("/ports")
    assert 'data-read-age="0.0"' in first.text
    clock.now += 7
    # The lists it shares with the first page are seven seconds old; the rest is new.
    assert 'data-read-age="7.0"' in reusing.get("/neighbors").text
    assert re.search(r'data-server-now="\d+"', first.text)


def test_a_page_that_reads_nothing_from_the_switch_says_nothing(reusing: TestClient) -> None:
    for path in ("/users", "/account", "/settings"):
        assert "data-read-age" not in reusing.get(path).text


def test_the_stamp_is_drawn_from_the_age_and_moves() -> None:
    script = (
        __import__("pathlib").Path(app_package.__file__).parent / "static" / "live.js"
    ).read_text(encoding="utf-8")
    assert 'getAttribute("data-read-age")' in script
    assert '"Read " + ago + " ago"' in script
    assert "setInterval(" in script


# ---- the search box ---------------------------------------------------------------------


def test_every_page_has_the_search_box(logged_in: TestClient) -> None:
    page = logged_in.get("/account").text
    assert '<form method="get" action="/search" class="strip-search" role="search">' in page
    assert 'name="q" type="search"' in page


def test_search_needs_a_sign_in(client: TestClient) -> None:
    assert client.get("/search?q=ntp").status_code == 303


def test_search_finds_a_page_a_setting_and_a_command(logged_in: TestClient) -> None:
    page = logged_in.get("/search?q=ntp").text
    assert '<h2 class="card-title">Settings</h2>' in page
    assert re.search(r'<a href="/system-settings#[^"]+">[^<]*NTP', page, re.I)
    assert '<h2 class="card-title">Show commands</h2>' in page
    assert re.search(r'<a href="/commands\?line=show\+ntp[^"]*"><code>show ntp', page)
    pages = logged_in.get("/search?q=spanning").text
    assert '<a href="/spanning-tree">Spanning tree</a>' in pages


def test_search_reads_a_hyphen_as_a_space(logged_in: TestClient) -> None:
    for words in ("storm control", "storm-control", "STORM_CONTROL"):
        page = logged_in.get("/search", params={"q": words}).text
        assert "storm" in page.lower() and "Nothing found" not in page, words


def test_the_search_box_keeps_what_was_typed(logged_in: TestClient) -> None:
    page = logged_in.get("/search", params={"q": 'a "b"'}).text
    assert 'value="a &#34;b&#34;"' in page
    assert logged_in.get("/search").status_code == 200
    assert "Nothing found" in logged_in.get("/search?q=zzzqqqxx").text


def test_a_viewer_is_not_offered_admin_pages_or_commands(
    settings: Settings, make_client: Callable[[Settings], TestClient]
) -> None:
    client = make_client(settings)
    with open_db(settings.db_path) as conn:
        create_user(conn, "vera", "vera-password-1", "vera-password-1", "viewer")
    _sign_in(client, "vera", "vera-password-1")
    page = client.get("/search?q=users").text
    assert 'href="/users"' not in page
    assert 'card-title">Show commands' not in client.get("/search?q=ntp").text
    admin = _sign_in(make_client(settings), TEST_USER, TEST_PASSWORD)
    assert 'href="/users"' in admin.get("/search?q=users").text


# ---- the index --------------------------------------------------------------------------


def _every_protocol() -> list[Protocol]:
    found: dict[int, Protocol] = {}
    for module_info in pkgutil.walk_packages(app_package.__path__, "app."):
        module = importlib.import_module(module_info.name)
        for value in vars(module).values():
            if isinstance(value, Protocol):
                found[id(value)] = value
    return list(found.values())


def test_every_page_of_settings_is_in_the_search(logged_in: TestClient) -> None:
    """A page of settings added without its address would silently be left out of the
    search; the address is found from the page's own module."""
    indexed = {id(proto) for proto, _url in settings_pages()}
    left_out = [p.key for p in _every_protocol() if id(p) not in indexed]
    assert not left_out


def test_every_menu_page_is_in_the_search() -> None:
    titles = {e.url for e in page_entries() if e.kind == "page"}
    from app.navigation import NAV

    assert titles == {item.url for item in NAV}


def test_every_link_of_the_search_goes_to_a_page(logged_in: TestClient) -> None:
    urls = {e.url.split("#")[0] for e in page_entries()}
    urls |= {url for _proto, url in settings_pages()}
    for url in sorted(urls):
        assert logged_in.get(url).status_code in (200, 303), url


def test_find_ranks_the_title_first_and_takes_any_order() -> None:
    entries = [
        Entry(
            "setting",
            "Logging level",
            "System",
            "/a",
            normalise("Logging level ntp"),
            "logging level",
        ),
        Entry("setting", "NTP server", "System", "/b", normalise("NTP server"), "ntp server"),
        Entry("page", "NTP", "Monitor", "/c", normalise("NTP"), "ntp"),
    ]
    hits, total = find(entries, "ntp", "setting", 10)
    assert [h.url for h in hits] == ["/b", "/a"] and total == 2
    assert [h.url for h in find(entries, "level LOGGING", "setting", 10)[0]] == ["/a"]
    assert find(entries, "  ", "setting", 10) == ([], 0)
    assert find(entries, "ntp", "setting", 1)[1] == 2


def test_a_setting_is_found_by_the_words_of_its_line() -> None:
    from app.system_settings import SYSTEM_SETTINGS

    entries = setting_entries([(SYSTEM_SETTINGS, "/system-settings")])
    hits, _total = find(entries, "storm control", "setting", 5)
    assert hits and all(h.url.startswith("/system-settings#") for h in hits)
