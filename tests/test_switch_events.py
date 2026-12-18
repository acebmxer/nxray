"""What changed on the switch since anyone last looked (#186): the comparison of two
reads, the stored lines, the sampler's part, the Changes page and the Dashboard card."""

from __future__ import annotations

import html
import re
import time

import pytest
from fastapi.testclient import TestClient

from app import history
from app.config import Settings
from app.db import init_db, open_db
from app.neighbors import MacEntry
from app.switch_connection import delete_connection
from app.switch_events import (
    ADDRESS,
    CHANNEL,
    FEATURE,
    KEEP_DAYS,
    LINK,
    MAC_LINES_PER_READ,
    NEIGHBOR,
    RESTART,
    Reading,
    State,
    address_events,
    compare,
    count_since,
    dashboard_changes,
    last_visit,
    list_events,
    mark_visited,
    purge,
    watch,
)
from tests.fake_switch import ADMIN_PASSWORD, FakeSwitch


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


def _title(name: str) -> str:
    return name


def _words(events) -> list[str]:
    return [e.words for e in events]


def _text(page: str) -> str:
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", page)))


def _mac(mac: str, port: str, vlan: str = "10", kind: str = "dynamic") -> MacEntry:
    return MacEntry(mac=mac, vlan=vlan, kind=kind, port=port)


# ---- the comparison ---------------------------------------------------------------


def test_a_link_going_down_or_up_is_a_change() -> None:
    old = State(links={"Ethernet1/1": True, "Ethernet1/2": False, "Ethernet1/3": True})
    new = State(links={"Ethernet1/1": False, "Ethernet1/2": True, "Ethernet1/3": True})
    events = compare(old, new, lambda name: f"{name} (NAS)")
    assert _words(events) == ["Ethernet1/1 (NAS) went down.", "Ethernet1/2 (NAS) went up."]
    assert {e.kind for e in events} == {LINK}
    assert events[0].href == "/ports/detail?name=Ethernet1%2F1"
    assert events[0].port == "Ethernet1/1"


def test_a_port_that_is_new_is_not_a_link_change() -> None:
    old = State(links={"Ethernet1/1": True})
    new = State(links={"Ethernet1/1": True, "Ethernet1/2": False, "Ethernet1/3": True})
    assert compare(old, new, _title) == []


def test_a_restart_is_found_from_the_reason_and_time() -> None:
    old = State(restart="Reset Requested by CLI command reload | Sun Dec 6 06:16:55 2026")
    new = State(restart="Kernel Panic | Mon Dec 7 01:02:03 2026")
    (event,) = compare(old, new, _title)
    assert event.kind == RESTART
    assert event.words == (
        "The switch restarted at Mon Dec 7 01:02:03 2026 (the switch's clock): Kernel Panic."
    )
    assert event.href == "/switch-admin/log"
    # No restart reason known before or now: nothing to compare.
    assert compare(State(), new, _title) == []
    assert compare(old, State(), _title) == []
    assert compare(old, old, _title) == []


def test_port_channel_members_gained_lost_created_and_removed() -> None:
    old = State(channels={"port-channel1": ("Ethernet1/1",), "port-channel2": ("Ethernet1/5",)})
    new = State(
        channels={
            "port-channel1": ("Ethernet1/1", "Ethernet1/2"),
            "port-channel3": ("Ethernet1/7", "Ethernet1/8"),
        }
    )
    events = compare(old, new, _title)
    assert _words(events) == [
        "port-channel1 gained Ethernet1/2.",
        "port-channel2 was removed (it had Ethernet1/5).",
        "port-channel3 was created with Ethernet1/7, Ethernet1/8.",
    ]
    assert {e.kind for e in events} == {CHANNEL}
    lost = compare(
        State(channels={"port-channel1": ("Ethernet1/1", "Ethernet1/2")}),
        State(channels={"port-channel1": ("Ethernet1/2", "Ethernet1/3")}),
        _title,
    )
    assert _words(lost) == ["port-channel1 gained Ethernet1/3 and lost Ethernet1/1."]


def test_neighbors_added_changed_and_lost() -> None:
    a = ("CDP", "Ethernet1/47", "core", "Ethernet1/1")
    b = ("CDP", "Ethernet1/48", "ap-1", "eth0")
    c = ("CDP", "Ethernet1/48", "ap-2", "eth0")
    d = ("LLDP", "Ethernet1/10", "nas", "eth1")
    e = ("LLDP", "Ethernet1/11", "printer", "p1")
    events = compare(State(neighbors=(a, b, e)), State(neighbors=(a, c, d)), _title)
    assert _words(events) == [
        "A LLDP neighbor appeared on Ethernet1/10: nas (eth1).",
        "The LLDP neighbor printer (p1) on Ethernet1/11 is gone.",
        "The CDP neighbor on Ethernet1/48 changed from ap-1 (eth0) to ap-2 (eth0).",
    ]
    assert {ev.kind for ev in events} == {NEIGHBOR}
    assert all(ev.href.startswith("/ports/detail") for ev in events)


def test_neighbors_that_could_not_be_read_are_not_a_change() -> None:
    a = ("CDP", "Ethernet1/47", "core", "Ethernet1/1")
    assert compare(State(neighbors=(a,)), State(neighbors=None), _title) == []
    assert compare(State(neighbors=None), State(neighbors=(a,)), _title) == []


def test_a_feature_turned_on_or_off() -> None:
    old = State(features={"lldp": False, "bgp": True, "vpc": False})
    new = State(features={"lldp": True, "bgp": False, "vpc": False, "ospf": True})
    events = compare(old, new, _title)
    assert _words(events) == ["Feature bgp was turned off.", "Feature lldp was turned on."]
    assert {e.kind for e in events} == {FEATURE}
    assert events[1].href == "/features#feature-lldp"


def test_the_state_survives_being_stored() -> None:
    state = State(
        links={"Ethernet1/1": True},
        features={"lldp": False},
        channels={"port-channel1": ("Ethernet1/1", "Ethernet1/2")},
        neighbors=(("CDP", "Ethernet1/1", "core", "Ethernet1/9"),),
        restart="a | b",
    )
    assert State.from_json(state.to_json()) == state
    unknown = State(neighbors=None)
    assert State.from_json(unknown.to_json()) == unknown


# ---- the address table --------------------------------------------------------------


def test_an_address_is_new_once_and_moved_when_the_port_changes() -> None:
    known = {("aabbccddee01", "10"): "Ethernet1/1", ("aabbccddee02", "10"): "Ethernet1/2"}
    table = [
        _mac("aa:bb:cc:dd:ee:01", "Ethernet1/1"),  # as before
        _mac("aa:bb:cc:dd:ee:02", "Ethernet1/9"),  # moved
        _mac("aa:bb:cc:dd:ee:03", "Ethernet1/3"),  # new
        _mac("aa:bb:cc:dd:ee:04", "sup-eth1(R)"),  # the switch itself
    ]
    events, seen = address_events(known, table, _title)
    assert _words(events) == [
        "aa:bb:cc:dd:ee:02 moved from Ethernet1/2 to Ethernet1/9 in VLAN 10.",
        "New device aa:bb:cc:dd:ee:03 seen on Ethernet1/3 in VLAN 10.",
    ]
    assert {e.kind for e in events} == {ADDRESS}
    assert seen[("aabbccddee03", "10")] == "Ethernet1/3"
    assert seen[("aabbccddee02", "10")] == "Ethernet1/9"
    # An address that aged out is still known, on the port it was on.
    assert seen[("aabbccddee01", "10")] == "Ethernet1/1"
    # Come back to the same port later: no change.
    assert address_events(seen, table[:1], _title)[0] == []


def test_a_flood_of_new_addresses_is_summed_up() -> None:
    table = [_mac(f"aa:bb:cc:00:{n // 256:02x}:{n % 256:02x}", "Ethernet1/1") for n in range(30)]
    events, seen = address_events({}, table, _title)
    assert len(events) == MAC_LINES_PER_READ + 1
    assert (
        events[-1].words == f"{30 - MAC_LINES_PER_READ} more addresses were new or on another port."
    )
    assert len(seen) == 30


# ---- storing -----------------------------------------------------------------------


def _read(links, macs, **state) -> Reading:
    return Reading(State(links=links, **state), macs, {"Ethernet1/1": "uplink"})


def test_the_first_read_only_records_and_the_next_stores_what_differs(settings: Settings) -> None:
    init_db(settings.db_path)
    with open_db(settings.db_path) as conn:
        first = _read({"Ethernet1/1": True}, [_mac("aa:bb:cc:dd:ee:01", "Ethernet1/1")])
        assert watch(conn, 1, first, {}, 1000.0) == []
        assert list_events(conn, 1) == []
        second = _read(
            {"Ethernet1/1": False},
            [_mac("aa:bb:cc:dd:ee:01", "Ethernet1/1"), _mac("aa:bb:cc:dd:ee:02", "Ethernet1/2")],
        )
        found = watch(conn, 1, second, {"Ethernet1/1": "Core"}, 1060.0)
        assert _words(found) == [
            "Ethernet1/1 (Core) went down.",
            "New device aa:bb:cc:dd:ee:02 seen on Ethernet1/2 in VLAN 10.",
        ]
        stored = list_events(conn, 1)
        assert [e.words for e in stored] == list(reversed(_words(found)))
        assert stored[0].at == 1060.0
        # Nothing else changed, so a third read stores nothing more.
        assert watch(conn, 1, second, {}, 1120.0) == []
        assert len(list_events(conn, 1)) == 2
        # Another switch has its own lines and its own first read.
        assert list_events(conn, 2) == []


def test_a_read_that_could_not_give_a_part_keeps_what_was_known(settings: Settings) -> None:
    init_db(settings.db_path)
    core = ("CDP", "Ethernet1/47", "core", "Ethernet1/1")
    with open_db(settings.db_path) as conn:
        watch(
            conn,
            1,
            _read({}, [_mac("aa:bb:cc:dd:ee:01", "Ethernet1/1")], neighbors=(core,)),
            {},
            1.0,
        )
        # The neighbor lists and the address table failed this time.
        assert watch(conn, 1, Reading(State(neighbors=None), None), {}, 2.0) == []
        # Next time both are back and unchanged: still nothing.
        again = _read({}, [_mac("aa:bb:cc:dd:ee:01", "Ethernet1/1")], neighbors=(core,))
        assert watch(conn, 1, again, {}, 3.0) == []


def test_filters_and_the_purge(settings: Settings) -> None:
    init_db(settings.db_path)
    now = 10 * 86400.0 * 10
    with open_db(settings.db_path) as conn:
        for at, kind, words in (
            (now - 40 * 86400, LINK, "Ethernet1/9 went down."),
            (now - 3600, LINK, "Ethernet1/1 went up."),
            (now - 60, FEATURE, "Feature 100%_x was turned on."),
        ):
            conn.execute(
                "INSERT INTO switch_events (switch_id, at, kind, words) VALUES (1, ?, ?, ?)",
                (at, kind, words),
            )
        conn.execute("INSERT INTO known_macs VALUES (1, 'a', '1', 'p', ?)", (now - 40 * 86400,))
        conn.execute("INSERT INTO known_macs VALUES (1, 'b', '1', 'p', ?)", (now - 5,))
        conn.commit()
        assert len(list_events(conn, 1)) == 3
        assert [e.kind for e in list_events(conn, 1, kind=FEATURE)] == [FEATURE]
        assert len(list_events(conn, 1, since=now - 7200)) == 2
        assert len(list_events(conn, 1, search="ethernet1/1")) == 1  # any case, a prefix
        assert len(list_events(conn, 1, search="0%_")) == 1  # wildcards are taken literally
        assert purge(conn, now) == 1
        assert len(list_events(conn, 1)) == 2
        assert [r[0] for r in conn.execute("SELECT mac FROM known_macs")] == ["b"]
    assert KEEP_DAYS == 30


def test_last_visit_and_the_dashboard_list(settings: Settings) -> None:
    init_db(settings.db_path)
    now = time.time()
    with open_db(settings.db_path) as conn:
        conn.execute(
            "INSERT INTO users (username, password_hash, role, created_at) "
            "VALUES ('a', 'x', 'admin', 0)"
        )
        user = conn.execute("SELECT id FROM users WHERE username = 'a'").fetchone()["id"]
        for n in range(7):
            conn.execute(
                "INSERT INTO switch_events (switch_id, at, kind, words) VALUES (1, ?, ?, ?)",
                (now - 100 + n, LINK, f"line {n}"),
            )
        conn.execute(
            "INSERT INTO switch_events (switch_id, at, kind, words) VALUES (1, ?, ?, 'old')",
            (now - 8 * 86400, LINK),
        )
        conn.commit()
        assert last_visit(conn, user, 1) == 0.0
        recent, new = dashboard_changes(conn, user, 1)
        assert [e.words for e in recent] == [f"line {n}" for n in range(6, 1, -1)]
        assert new == 0  # never visited: nothing is "since"
        mark_visited(conn, user, 1, now - 98.5)
        assert last_visit(conn, user, 1) == now - 98.5
        assert count_since(conn, 1, now - 98.5) == 5
        assert dashboard_changes(conn, user, 1)[1] == 5
        assert dashboard_changes(conn, None, 1)[1] == 0


# ---- the sampler -------------------------------------------------------------------


def test_the_sampler_finds_a_link_that_changed_between_two_samples(
    settings: Settings, switch: FakeSwitch
) -> None:
    sampler = history.Sampler(settings, switch.transport)
    assert sampler.sample_once(now=1000.0) is None
    with open_db(settings.db_path) as conn:
        assert list_events(conn, 1) == []  # the first read only records
        row = conn.execute("SELECT state FROM events_state WHERE switch_id = 1").fetchone()
        state = State.from_json(row["state"])
        assert state.links and state.features and state.restart
        name = next(iter(state.links))
        flipped = State(
            {**state.links, name: not state.links[name]},
            state.features,
            state.channels,
            state.neighbors,
            state.restart,
        )
        conn.execute("UPDATE events_state SET state = ?", (flipped.to_json(),))
        conn.commit()
    assert sampler.sample_once(now=1060.0) is None
    with open_db(settings.db_path) as conn:
        (event,) = list_events(conn, 1)
    assert event.kind == LINK
    assert name in event.words
    assert event.at == 1060.0


def test_a_switch_that_refuses_the_read_costs_the_sample_nothing(
    settings: Settings, switch: FakeSwitch, monkeypatch
) -> None:
    def refuse(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(history, "read_events", refuse)
    sampler = history.Sampler(settings, switch.transport)
    assert sampler.sample_once() is None
    with open_db(settings.db_path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM history").fetchone()[0] > 0


def test_forgetting_a_switch_forgets_its_changes(settings: Settings, switch: FakeSwitch) -> None:
    history.Sampler(settings, switch.transport).sample_once()
    with open_db(settings.db_path) as conn:
        conn.execute(
            "INSERT INTO switch_events (switch_id, at, kind, words) VALUES (1, 1, 'link', 'x')"
        )
        conn.commit()
        assert conn.execute("SELECT COUNT(*) FROM events_state").fetchone()[0] == 1
        assert delete_connection(conn, 1)
        for table in ("switch_events", "events_state", "known_macs", "events_seen"):
            assert conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0  # noqa: S608


# ---- the pages -----------------------------------------------------------------------


def _fill(settings: Settings) -> float:
    now = time.time()
    with open_db(settings.db_path) as conn:
        for at, kind, words, href in (
            (now - 7200, LINK, "Ethernet1/1 went down.", "/ports/detail?name=Ethernet1%2F1"),
            (now - 3600, FEATURE, "Feature lldp was turned on.", "/features#feature-lldp"),
            (now - 60, RESTART, "The switch restarted: Kernel Panic.", "/switch-admin/log"),
        ):
            conn.execute(
                "INSERT INTO switch_events (switch_id, at, kind, words, href) "
                "VALUES (1, ?, ?, ?, ?)",
                (at, kind, words, href),
            )
        conn.commit()
    return now


def test_the_changes_page_lists_filters_and_marks_what_is_new(
    settings: Settings, switch: FakeSwitch, logged_in: TestClient
) -> None:
    now = _fill(settings)
    page = logged_in.get("/changes")
    assert page.status_code == 200
    text = _text(page.text)
    assert (
        text.index("The switch restarted")
        < text.index("Feature lldp was")
        < text.index("Ethernet1/1 went down.")
    )
    assert 'href="/features#feature-lldp"' in page.text
    # The first visit has nothing to compare with: nothing is marked.
    assert "New</span>" not in page.text
    assert "3 changes" in text
    # A line found after that visit is marked on the next one.
    with open_db(settings.db_path) as conn:
        conn.execute(
            "INSERT INTO switch_events (switch_id, at, kind, words) "
            "VALUES (1, ?, 'link', 'Ethernet1/2 went up.')",
            (now + 5,),
        )
        conn.commit()
    marked = logged_in.get("/changes").text
    assert marked.count("New</span>") == 1
    assert re.search(r"Ethernet1/2 went up\.\s*<span class=\"badge badge-warn\">New", marked)
    # Since the visit before that one only the new line counts; the one just made
    # came after it (the line is dated a few seconds ahead).
    since = logged_in.get("/changes?when=visit").text
    assert "Ethernet1/2 went up." in since
    assert "Kernel Panic" not in since
    # And once that is seen too, nothing is new.
    with open_db(settings.db_path) as conn:
        mark_visited(conn, 1, 1, now + 10)
    assert "No change matches." in logged_in.get("/changes?when=visit").text
    assert "Feature lldp was" not in logged_in.get("/changes?kind=link").text
    assert "Feature lldp was" in logged_in.get("/changes?kind=feature").text
    assert "Ethernet1/1 went down." not in logged_in.get("/changes?when=1h").text
    assert "Kernel Panic" in logged_in.get("/changes?search=panic").text
    # Anything else is ignored, not an error.
    assert logged_in.get("/changes?kind=nope&when=never").status_code == 200


def test_the_changes_page_needs_a_signed_in_account(client: TestClient) -> None:
    assert client.get("/changes").status_code == 303


def test_the_changes_page_without_a_switch(logged_in: TestClient) -> None:
    assert "No switch is set up yet." in logged_in.get("/changes").text


def test_the_dashboard_lists_the_newest_changes(
    settings: Settings, switch: FakeSwitch, logged_in: TestClient
) -> None:
    assert "Recent changes" not in logged_in.get("/").text
    _fill(settings)
    page = logged_in.get("/")
    assert "Recent changes" in page.text
    assert "The switch restarted: Kernel Panic." in page.text
    assert 'href="/changes"' in page.text
    assert "since you last looked" not in page.text
    logged_in.get("/changes")
    with open_db(settings.db_path) as conn:
        conn.execute(
            "INSERT INTO switch_events (switch_id, at, kind, words) "
            "VALUES (1, ?, 'link', 'Ethernet1/2 went up.')",
            (time.time() + 5,),
        )
        conn.commit()
    assert "1 new since you last looked" in logged_in.get("/").text
    assert "1 new since you last looked" in logged_in.get("/live/dashboard").text
