"""Automatic config backups and the notice for a change made outside NXray (#185):
the schedule, the comparison with the configuration NXray knew, and the pages, the
Dashboard line and the alert that follow from them."""

from __future__ import annotations

import html
import re
import sqlite3
import time

import pytest
from fastapi.testclient import TestClient

from app import display_time, history
from app.alerts import AlertRules, load_rules, parse_rules, save_rules
from app.config import Settings
from app.config_auto import (
    SCHEDULED_BY,
    Schedule,
    accept_changes,
    backup_due,
    check_running,
    hour_words,
    last_slot,
    mark_nxray_change,
    outside_change,
    parse_schedule,
    save_schedule,
    schedule_words,
)
from app.db import init_db, open_db
from tests.fake_switch import ADMIN_PASSWORD, FakeSwitch

DAY = 86400


@pytest.fixture(autouse=True)
def _database(settings: Settings) -> None:
    init_db(settings.db_path)


# Monday 2026-12-14 00:00 UTC.
MONDAY = 1_797_206_400


# ---- the schedule ----------------------------------------------------------------


def test_a_daily_backup_is_due_at_its_hour_each_day() -> None:
    schedule = Schedule("daily", hour=2)
    assert last_slot(schedule, MONDAY + 3 * 3600) == MONDAY + 2 * 3600
    # Before the hour, the one of the day before is the last.
    assert last_slot(schedule, MONDAY + 3600) == MONDAY - DAY + 2 * 3600


def test_a_weekly_backup_is_due_on_its_weekday() -> None:
    wednesday = Schedule("weekly", hour=4, weekday=2)
    assert last_slot(wednesday, MONDAY + 5 * 3600) == MONDAY - 5 * DAY + 4 * 3600
    assert last_slot(wednesday, MONDAY + 2 * DAY + 3 * 3600) == MONDAY - 5 * DAY + 4 * 3600
    assert last_slot(wednesday, MONDAY + 2 * DAY + 5 * 3600) == MONDAY + 2 * DAY + 4 * 3600
    monday = Schedule("weekly", hour=1, weekday=0)
    assert last_slot(monday, MONDAY + 2 * 3600) == MONDAY + 3600


def test_the_hour_is_on_the_chosen_time_zone_clock() -> None:
    display_time.set_zone("America/New_York")  # UTC-5 in December
    assert last_slot(Schedule("daily", hour=2), MONDAY + 12 * 3600) == MONDAY + 7 * 3600


def test_an_off_schedule_has_no_slot() -> None:
    assert last_slot(Schedule(), MONDAY) is None


def test_the_schedule_is_typed_and_checked() -> None:
    assert parse_schedule({"frequency": "weekly", "hour": "23", "weekday": "6", "keep": "5"}) == (
        Schedule("weekly", 23, 6, 5)
    )
    for bad in (
        {"frequency": "hourly"},
        {"frequency": "daily", "hour": "24"},
        {"frequency": "daily", "hour": "x"},
        {"frequency": "weekly", "weekday": "7"},
        {"frequency": "daily", "keep": "0"},
        {"frequency": "daily", "keep": "101"},
    ):
        with pytest.raises(ValueError):
            parse_schedule(bad)


def test_the_schedule_in_words_follows_the_clock_format() -> None:
    assert schedule_words(Schedule()) == "off"
    assert schedule_words(Schedule("daily", 2, keep=7)) == "every day at 02:00, keeping 7"
    display_time.set_clock_format("12")
    assert hour_words(0) == "12:00 AM" and hour_words(13) == "1:00 PM"
    assert schedule_words(Schedule("weekly", 14, 4, 3)) == "every Friday at 2:00 PM, keeping 3"


def test_a_backup_is_due_until_one_is_taken_after_the_slot(settings: Settings) -> None:
    from app.config_tools import store_backup

    with open_db(settings.db_path) as conn:
        assert not backup_due(conn, 1, MONDAY + 3 * 3600)  # no schedule
        save_schedule(conn, 1, Schedule("daily", 2))
        assert backup_due(conn, 1, MONDAY + 3 * 3600)
        # A backup by hand does not count.
        store_backup(conn, 1, config="x", created_by="admin", switch="s", now=MONDAY + 3 * 3600)
        assert backup_due(conn, 1, MONDAY + 4 * 3600)
        store_backup(
            conn, 1, config="x", created_by=SCHEDULED_BY, switch="s", now=MONDAY + 4 * 3600
        )
        assert not backup_due(conn, 1, MONDAY + 5 * 3600)
        assert backup_due(conn, 1, MONDAY + DAY + 3 * 3600)  # tomorrow's slot has passed


# ---- the comparison with the configuration NXray knew ------------------------------

BASE = "hostname lab\ninterface Ethernet1/1\n  description a\n"
CHANGED = "hostname lab\ninterface Ethernet1/1\n  description b\n"
STAMPED = "!Time: Sun Nov  1 10:00:00 2026\n" + BASE


def _check(settings: Settings, config: str, at: float):
    with open_db(settings.db_path) as conn:
        return check_running(conn, 1, config, at)


def test_the_first_read_is_the_configuration_nxray_knows(settings: Settings) -> None:
    assert _check(settings, BASE, 100) is None
    assert _check(settings, STAMPED, 160) is None  # the time line is not a change


def test_a_difference_nobody_explains_counts_on_the_second_read(settings: Settings) -> None:
    _check(settings, BASE, 100)
    assert _check(settings, CHANGED, 160) is None  # suspected only
    found = _check(settings, CHANGED, 220)
    assert found is not None
    assert (found.since, found.removed, found.added) == (160, 1, 1)
    # It stays open, with the moment it was first seen.
    again = _check(settings, CHANGED, 280)
    assert again is not None and again.since == 160
    with open_db(settings.db_path) as conn:
        assert outside_change(conn, 1) == again


def test_undoing_the_change_closes_the_notice(settings: Settings) -> None:
    _check(settings, BASE, 100)
    _check(settings, CHANGED, 160)
    assert _check(settings, CHANGED, 220) is not None
    assert _check(settings, BASE, 280) is None
    with open_db(settings.db_path) as conn:
        assert outside_change(conn, 1) is None


def test_a_change_through_nxray_is_not_an_outside_change(settings: Settings) -> None:
    _check(settings, BASE, 100)
    with open_db(settings.db_path) as conn:
        mark_nxray_change(conn, 1, 130)
    assert _check(settings, CHANGED, 160) is None
    # It is the configuration NXray knows now: nothing follows.
    assert _check(settings, CHANGED, 220) is None
    with open_db(settings.db_path) as conn:
        assert outside_change(conn, 1) is None


def test_a_change_noted_just_after_the_read_that_saw_it_is_still_nxrays(
    settings: Settings,
) -> None:
    """NXray writes a change down after the switch took it, so a read can land between."""
    _check(settings, BASE, 100)
    assert _check(settings, CHANGED, 160) is None  # suspected
    with open_db(settings.db_path) as conn:
        mark_nxray_change(conn, 1, 170)
    assert _check(settings, CHANGED, 220) is None
    with open_db(settings.db_path) as conn:
        assert outside_change(conn, 1) is None


def test_a_change_through_nxray_does_not_hide_one_already_open(settings: Settings) -> None:
    _check(settings, BASE, 100)
    _check(settings, CHANGED, 160)
    assert _check(settings, CHANGED, 220) is not None
    with open_db(settings.db_path) as conn:
        mark_nxray_change(conn, 1, 230)
    assert _check(settings, CHANGED + "hostname x\n", 280) is not None


def test_accepting_takes_the_running_configuration_as_known(settings: Settings) -> None:
    _check(settings, BASE, 100)
    _check(settings, CHANGED, 160)
    assert _check(settings, CHANGED, 220) is not None
    with open_db(settings.db_path) as conn:
        accept_changes(conn, 1, CHANGED, 230)
        assert outside_change(conn, 1) is None
    assert _check(settings, CHANGED, 280) is None


# ---- the sampler and the pages, against the pretend switch -------------------------


def _csrf(client: TestClient, path: str = "/config") -> str:
    match = re.search(r'name="csrf" value="([0-9a-f]+)"', client.get(path).text)
    assert match, f"no csrf field on {path}"
    return match.group(1)


def _text(page: str) -> str:
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", page)))


def _db(settings: Settings, sql: str) -> list[tuple]:
    conn = sqlite3.connect(settings.db_path)
    rows = conn.execute(sql).fetchall()
    conn.commit()
    conn.close()
    return rows


@pytest.fixture
def enabled(logged_in: TestClient, settings: Settings) -> FakeSwitch:
    """A switch set up, with NXray's role allowing configuration reads and checkpoints."""
    fake = FakeSwitch()
    logged_in.app.state.nxapi_transport = fake.transport()  # type: ignore[attr-defined]
    logged_in.app.state.ssh_opener = fake.ssh_opener()  # type: ignore[attr-defined]
    logged_in.post(
        "/switch/setup",
        data={
            "csrf": _csrf(logged_in, "/switch"),
            "host": "192.0.2.10",
            "port": "443",
            "admin_user": "admin",
            "admin_password": ADMIN_PASSWORD,
            "account_name": "nxray",
            "confirm_save": "yes",
        },
    )
    logged_in.post(
        "/switch/enable-changes",
        data={
            "csrf": _csrf(logged_in, "/switch"),
            "admin_user": "admin",
            "admin_password": ADMIN_PASSWORD,
            "ssh_port": "22",
            "confirm_save": "yes",
        },
    )
    _db(settings, "UPDATE switch_connection SET paused_until = NULL")
    fake.requests.clear()
    return fake


def _sampler(settings: Settings, fake: FakeSwitch) -> history.Sampler:
    return history.Sampler(settings, fake.transport, background_alerts=False)


def test_a_scheduled_backup_is_taken_with_its_checkpoint_and_old_ones_go(
    logged_in: TestClient, enabled: FakeSwitch, settings: Settings
) -> None:
    sampler = _sampler(settings, enabled)
    with open_db(settings.db_path) as conn:
        save_schedule(conn, 1, Schedule("daily", 2, keep=2))
    # A backup by hand is never deleted to make room.
    logged_in.post("/config/backup", data={"csrf": _csrf(logged_in), "note": "mine"})
    for day in range(3):
        assert sampler.sample_once(MONDAY + day * DAY + 3 * 3600) is None
        # Nothing more that day.
        assert sampler.sample_once(MONDAY + day * DAY + 4 * 3600) is None
    rows = _db(settings, "SELECT id, created_by, note, checkpoint FROM config_backups ORDER BY id")
    assert rows == [
        (1, "admin", "mine", "nxray-1"),
        (3, SCHEDULED_BY, "Scheduled backup", "nxray-3"),
        (4, SCHEDULED_BY, "Scheduled backup", "nxray-4"),
    ]
    assert set(enabled.checkpoints) == {"nxray-1", "nxray-3", "nxray-4"}


def test_a_scheduled_backup_without_the_checkpoint_role_is_still_kept(
    enabled: FakeSwitch, settings: Settings
) -> None:
    _db(settings, "UPDATE switch_connection SET role_version = 12")  # no checkpoint rule yet
    with open_db(settings.db_path) as conn:
        save_schedule(conn, 1, Schedule("daily", 2))
    _sampler(settings, enabled).sample_once(MONDAY + 3 * 3600)
    assert _db(settings, "SELECT created_by, checkpoint FROM config_backups") == [
        (SCHEDULED_BY, "")
    ]
    assert enabled.checkpoints == {}


def test_no_schedule_takes_no_backup(enabled: FakeSwitch, settings: Settings) -> None:
    _sampler(settings, enabled).sample_once(MONDAY + 3 * 3600)
    assert _db(settings, "SELECT COUNT(*) FROM config_backups") == [(0,)]


def test_a_change_made_outside_nxray_shows_on_the_dashboard_and_the_config_page(
    logged_in: TestClient, enabled: FakeSwitch, settings: Settings
) -> None:
    sampler = _sampler(settings, enabled)
    now = time.time()
    sampler.sample_once(now)
    assert "outside NXray" not in _text(logged_in.get("/").text)
    enabled.hostname = "changed-by-someone"
    sampler.sample_once(now + 60)
    assert "outside NXray" not in _text(logged_in.get("/").text)  # suspected only
    sampler.sample_once(now + 120)
    dashboard = logged_in.get("/")
    assert "The switch's configuration was changed outside NXray" in _text(dashboard.text)
    assert "1 line removed, 1 line added" in _text(dashboard.text)
    assert "/config?a=known&amp;b=running#compare" in dashboard.text
    page = _text(logged_in.get("/config").text)
    assert "Changed outside NXray" in page
    compared = _text(logged_in.get("/config?a=known&b=running").text)
    assert "From the configuration NXray last knew to the running configuration" in compared
    assert "- hostname nexus-lab" in compared and "+ hostname changed-by-someone" in compared


def test_accepting_the_change_removes_the_notice(
    logged_in: TestClient, enabled: FakeSwitch, settings: Settings
) -> None:
    sampler = _sampler(settings, enabled)
    now = time.time()
    sampler.sample_once(now)
    enabled.hostname = "changed-by-someone"
    sampler.sample_once(now + 60)
    sampler.sample_once(now + 120)
    done = logged_in.post("/config/accept", data={"csrf": _csrf(logged_in)})
    assert "NXray takes the running configuration as the one it knows" in _text(done.text)
    assert "outside NXray" not in _text(logged_in.get("/").text)
    assert "Changed outside NXray" not in _text(logged_in.get("/config").text)


def test_a_viewer_does_not_see_the_notice(
    logged_in: TestClient, enabled: FakeSwitch, settings: Settings
) -> None:
    sampler = _sampler(settings, enabled)
    now = time.time()
    sampler.sample_once(now)
    enabled.hostname = "changed-by-someone"
    sampler.sample_once(now + 60)
    sampler.sample_once(now + 120)
    _db(settings, "UPDATE users SET role = 'viewer'")
    assert "outside NXray" not in _text(logged_in.get("/").text)


def test_a_change_through_nxray_is_written_down_and_raises_no_notice(
    logged_in: TestClient, enabled: FakeSwitch, settings: Settings
) -> None:
    sampler = _sampler(settings, enabled)
    now = time.time()
    sampler.sample_once(now)
    enabled.hostname = "changed-by-nxray"
    # What every change through NXray does once the switch took it.
    logged_in.post("/config/backup", data={"csrf": _csrf(logged_in), "note": ""})
    assert _db(settings, "SELECT nxray_change_at > 0 FROM config_watch") == [(1,)]
    sampler.sample_once(now + 60)
    sampler.sample_once(now + 120)
    assert "outside NXray" not in _text(logged_in.get("/").text)
    assert _db(settings, "SELECT outside_since FROM config_watch") == [(None,)]


def test_a_change_to_nxrays_own_settings_is_not_a_change_to_the_switch(
    logged_in: TestClient, enabled: FakeSwitch, settings: Settings
) -> None:
    before = _db(settings, "SELECT nxray_change_at FROM config_watch")
    logged_in.post(
        "/config/schedule", data={"csrf": _csrf(logged_in), "frequency": "off", "keep": "14"}
    )
    assert _db(settings, "SELECT nxray_change_at FROM config_watch") == before


def test_the_schedule_is_saved_on_the_config_page(
    logged_in: TestClient, enabled: FakeSwitch, settings: Settings
) -> None:
    done = logged_in.post(
        "/config/schedule",
        data={
            "csrf": _csrf(logged_in),
            "frequency": "weekly",
            "hour": "3",
            "weekday": "6",
            "keep": "9",
        },
    )
    assert "automatic backups are every Sunday at 03:00, keeping 9" in _text(done.text)
    assert _db(settings, "SELECT frequency, hour, weekday, keep FROM backup_schedule") == [
        ("weekly", 3, 6, 9)
    ]
    assert "Set automatic backups to every Sunday" in _text(logged_in.get("/activity").text)
    bad = logged_in.post(
        "/config/schedule", data={"csrf": _csrf(logged_in), "frequency": "daily", "keep": "0"}
    )
    assert bad.status_code == 400
    assert "Not saved: The number of backups to keep must be a whole number" in _text(bad.text)


def test_the_schedule_and_accept_are_for_admins_only(
    logged_in: TestClient, enabled: FakeSwitch, settings: Settings
) -> None:
    token = _csrf(logged_in)
    _db(settings, "UPDATE users SET role = 'operator'")
    for url in ("/config/schedule", "/config/accept"):
        assert logged_in.post(url, data={"csrf": token}).status_code == 403


# ---- the alert -----------------------------------------------------------------------


def test_the_alert_rule_is_off_until_ticked(settings: Settings) -> None:
    with open_db(settings.db_path) as conn:
        assert load_rules(conn).config_changes is False
        rules = parse_rules({"config_changes": "yes"})
        assert rules.config_changes
        save_rules(conn, rules)
        assert load_rules(conn).config_changes is True
        assert AlertRules().config_changes is False


def test_an_outside_change_is_an_alert_once_and_resolved_when_it_ends(
    enabled: FakeSwitch, settings: Settings
) -> None:
    with open_db(settings.db_path) as conn:
        save_rules(conn, AlertRules(config_changes=True))
    sampler = _sampler(settings, enabled)
    now = time.time()
    sampler.sample_once(now)
    enabled.hostname = "changed-by-someone"
    sampler.sample_once(now + 60)
    assert _db(settings, "SELECT key FROM alert_open") == []
    sampler.sample_once(now + 120)
    rows = _db(settings, "SELECT key, message FROM alert_open")
    assert [key for key, _ in rows] == ["config"]
    assert "changed outside NXray" in rows[0][1]
    sampler.sample_once(now + 180)  # still the same one
    assert _db(settings, "SELECT COUNT(*) FROM alert_log WHERE kind = 'problem'") == [(1,)]
    enabled.hostname = "nexus-lab"
    sampler.sample_once(now + 240)
    assert _db(settings, "SELECT COUNT(*) FROM alert_open") == [(0,)]
    assert _db(settings, "SELECT COUNT(*) FROM alert_log WHERE kind = 'resolved'") == [(1,)]


def test_an_outside_change_is_not_an_alert_while_the_rule_is_off(
    enabled: FakeSwitch, settings: Settings
) -> None:
    sampler = _sampler(settings, enabled)
    now = time.time()
    sampler.sample_once(now)
    enabled.hostname = "changed-by-someone"
    sampler.sample_once(now + 60)
    sampler.sample_once(now + 120)
    assert _db(settings, "SELECT COUNT(*) FROM alert_open") == [(0,)]


def test_forgetting_the_switch_forgets_its_schedule_and_what_it_knew(
    enabled: FakeSwitch, settings: Settings
) -> None:
    from app.switch_connection import delete_connection

    with open_db(settings.db_path) as conn:
        save_schedule(conn, 1, Schedule("daily"))
    _sampler(settings, enabled).sample_once(MONDAY)
    assert _db(settings, "SELECT COUNT(*) FROM config_watch") == [(1,)]
    with open_db(settings.db_path) as conn:
        delete_connection(conn, 1)
    assert _db(settings, "SELECT COUNT(*) FROM config_watch") == [(0,)]
    assert _db(settings, "SELECT COUNT(*) FROM backup_schedule") == [(0,)]
