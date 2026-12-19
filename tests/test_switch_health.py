"""The Health check (#190): each check on its own, the stored totals, the Dashboard's line,
and the page end to end against the fake switch."""

from __future__ import annotations

import dataclasses

import pytest
from fastapi.testclient import TestClient

from app.dashboard_attention import health_attention
from app.db import init_db, open_db
from app.ports import Port, Transceiver
from app.switch_admin import NtpPeer
from app.switch_health import (
    FAIL,
    PASS,
    REFRESH_SECONDS,
    UNKNOWN,
    WARNING,
    Reading,
    admin_accounts,
    load_summary,
    refresh_due,
    run_checks,
    store_summary,
    summarize,
)
from app.users import User
from tests.fake_switch import FakeSwitch
from tests.test_switch_admin_page import switch  # noqa: F401  (a fixture)

GOOD_CONFIG = """\
feature nxapi
banner motd #Authorised use only#
logging server 192.0.2.50 5 use-vrf management
ntp server 192.0.2.60 use-vrf management
snmp-server community Xk9-site-ro group network-operator
spanning-tree vlan 1-3967 priority 4096
"""


def _port(name: str, *, up: bool = False, admin_up: bool = False, vlan: str = "99") -> Port:
    return Port(
        name=name, description="", up=up, admin_up=admin_up, reason="", speed="", vlan=vlan,
        mode="access", mtu="", hardware="", mac="", last_flap="",
        transceiver=Transceiver(present=False), in_bits_per_second=0, out_bits_per_second=0,
        in_bytes=0, out_bytes=0, in_packets=0, out_packets=0,
    )  # fmt: skip


def _peer(*, synced: bool) -> NtpPeer:
    return NtpPeer("192.0.2.60", "management", synced, "2", "377", "64", "0.5")


def _good() -> Reading:
    return Reading(
        running=GOOD_CONFIG,
        startup=GOOD_CONFIG,
        ntp=[_peer(synced=True)],
        features={"telnetServer": False},
        ports=[_port("Ethernet1/1", up=True, admin_up=True), _port("Ethernet1/2")],
        admins=[("root", True)],
    )


def _status(reading: Reading) -> dict[str, str]:
    return {check.key: check.status for check in run_checks(reading)}


def _with_config(*lines: str, drop: str = "") -> Reading:
    config = "".join(
        f"{line}\n" for line in GOOD_CONFIG.splitlines() if not (drop and line.startswith(drop))
    )
    return dataclasses.replace(_good(), running=config + "".join(f"{line}\n" for line in lines))


def test_a_healthy_switch_passes_every_check() -> None:
    checks = run_checks(_good())
    assert len(checks) == 10
    assert {check.status for check in checks} == {PASS}


def test_every_check_has_a_reason_and_a_page_to_fix_it() -> None:
    for check in run_checks(_good()):
        assert check.why
        assert check.href.startswith("/")
        assert check.link_text


def test_ntp_not_set_fails_and_set_but_not_followed_warns() -> None:
    bare = dataclasses.replace(_with_config(drop="ntp server"), ntp=[])
    assert _status(bare)["ntp"] == FAIL
    waiting = dataclasses.replace(_good(), ntp=[_peer(synced=False)])
    assert _status(waiting)["ntp"] == WARNING


def test_ntp_is_unknown_when_nothing_can_be_read() -> None:
    blind = Reading(running=None, ntp=None)
    assert _status(blind)["ntp"] == UNKNOWN


def test_a_logging_server_is_needed() -> None:
    assert _status(_with_config(drop="logging server"))["logging"] == WARNING


def test_telnet_on_fails_whichever_way_it_is_read() -> None:
    assert _status(dataclasses.replace(_good(), features={"telnetServer": True}))["telnet"] == FAIL
    by_config = dataclasses.replace(_with_config("feature telnet"), features=None)
    assert _status(by_config)["telnet"] == FAIL
    unread = Reading(running=None, features=None)
    assert _status(unread)["telnet"] == UNKNOWN


@pytest.mark.parametrize("name", ["public", "PRIVATE", "cisco"])
def test_a_default_snmp_community_fails(name: str) -> None:
    reading = _with_config(f"snmp-server community {name} group network-operator")
    assert _status(reading)["snmp"] == FAIL


def test_a_community_that_can_write_warns_and_none_at_all_passes() -> None:
    writable = _with_config("snmp-server community Qz7-site-rw group network-admin")
    assert _status(writable)["snmp"] == WARNING
    assert _status(_with_config(drop="snmp-server"))["snmp"] == PASS


def test_unsaved_configuration_warns() -> None:
    reading = dataclasses.replace(_good(), startup=GOOD_CONFIG.replace("5 use-vrf", "4 use-vrf"))
    assert _status(reading)["saved"] == WARNING
    assert _status(dataclasses.replace(_good(), startup=None))["saved"] == UNKNOWN


def test_a_missing_banner_warns() -> None:
    assert _status(_with_config(drop="banner"))["banner"] == WARNING


def test_password_strength_check_off_fails() -> None:
    assert _status(_with_config("no password strength-check"))["passwords"] == FAIL


def test_unused_ports_must_be_shut_and_out_of_vlan_1() -> None:
    left_on = dataclasses.replace(_good(), ports=[_port("Ethernet1/2", admin_up=True)])
    checks = {c.key: c for c in run_checks(left_on)}
    assert checks["ports"].status == WARNING
    assert "Ethernet1/2" in checks["ports"].found
    unparked = dataclasses.replace(_good(), ports=[_port("Ethernet1/3", vlan="1")])
    assert _status(unparked)["ports"] == WARNING
    assert _status(dataclasses.replace(_good(), ports=None))["ports"] == UNKNOWN


def test_a_port_in_use_is_not_unused() -> None:
    busy = dataclasses.replace(
        _good(), ports=[_port("Ethernet1/1", up=True, admin_up=True, vlan="1")]
    )
    assert _status(busy)["ports"] == PASS


def test_no_spanning_tree_priority_warns() -> None:
    assert _status(_with_config(drop="spanning-tree"))["stp"] == WARNING


def test_an_admin_without_two_factor_warns() -> None:
    reading = dataclasses.replace(_good(), admins=[("root", True), ("boss", False)])
    checks = {c.key: c for c in run_checks(reading)}
    assert checks["two_factor"].status == WARNING
    assert "boss" in checks["two_factor"].found


def test_only_admins_that_can_sign_in_count() -> None:
    def user(name: str, role: str, *, disabled: bool = False, totp: bool = False) -> User:
        return User(1, name, "x", role, disabled, 0.0, totp_enabled=totp)

    users = [user("a", "admin", totp=True), user("b", "viewer"), user("c", "admin", disabled=True)]
    assert admin_accounts(users) == [("a", True)]


def test_the_summary_counts_and_names_what_fails(tmp_path) -> None:  # noqa: ANN001
    reading = _with_config("no password strength-check", drop="banner")
    reading = dataclasses.replace(reading, features={"telnetServer": True}, startup=reading.running)
    summary = summarize(run_checks(reading), 100.0)
    assert (summary.failing, summary.warning, summary.unknown) == (2, 1, 0)
    assert summary.failed_titles == ("Telnet is off", "Passwords must be strong")
    db = tmp_path / "n.db"
    init_db(db)
    with open_db(db) as conn:
        assert load_summary(conn, 1) is None
        assert refresh_due(conn, 1, 100.0)
        store_summary(conn, 1, summary)
        assert load_summary(conn, 1) == summary
        assert not refresh_due(conn, 1, 100.0 + REFRESH_SECONDS - 1)
        assert refresh_due(conn, 1, 100.0 + REFRESH_SECONDS)
        line = health_attention(conn, 1)
        assert line is not None
        assert line.href == "/health-check"
        assert "2 health checks fail" in line.words
        store_summary(conn, 1, summarize(run_checks(_good()), 200.0))
        assert health_attention(conn, 1) is None


def test_the_page_lists_every_check_and_stores_the_totals(
    logged_in: TestClient,
    switch: FakeSwitch,  # noqa: F811
) -> None:
    response = logged_in.get("/health-check")
    assert response.status_code == 200
    for title in (
        "NTP is set and the clock follows it",
        "A logging server is set",
        "Telnet is off",
        "SNMP communities are not default or open",
        "The configuration is saved",
        "A login banner is set",
        "Passwords must be strong",
        "Unused ports are shut down and parked",
        "A spanning-tree root is chosen",
        "Every NXray admin uses two-factor sign-in",
    ):
        assert title in response.text
    assert 'href="/spanning-tree"' in response.text
    with open_db(logged_in.app.state.settings.db_path) as conn:  # type: ignore[attr-defined]
        assert load_summary(conn, 1) is not None


def test_the_page_changes_nothing_on_the_switch(
    logged_in: TestClient,
    switch: FakeSwitch,  # noqa: F811
) -> None:
    logged_in.get("/health-check")
    sent = [str(request) for request in switch.requests]
    assert sent
    assert not any("configure" in text or "conf t" in text for text in sent)


def test_the_menu_links_to_the_page(logged_in: TestClient) -> None:
    assert 'href="/health-check"' in logged_in.get("/").text
