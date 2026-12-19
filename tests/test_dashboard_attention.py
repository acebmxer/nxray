"""The Dashboard's one Needs attention box (#151): the switch's own alarms, a last
restart that was not a normal one, ports with new errors and links going up and
down, each line with a link to where it can be looked into."""

from __future__ import annotations

import copy
import dataclasses
import re
import time

import pytest
from fastapi.testclient import TestClient

from app import history
from app.dashboard_attention import (
    FLAP_RESETS,
    normal_restart,
    port_attention,
    restart_attention,
)
from app.db import init_db, open_db
from app.history import PORT_ERRORS, PORT_RESETS, recent_totals, record
from app.port_labels import set_label
from app.ports import parse_ports
from app.switch import (
    SystemInfo,
    last_reset_time,
    parse_environment,
    parse_identity,
    parse_resources,
    parse_version,
)
from tests.conftest import load_fixture
from tests.fake_switch import ADMIN_PASSWORD, FakeSwitch

PANIC = {
    "TABLE_reason": {
        "ROW_reason": {
            "slot": 0,
            "TABLE_rr": {
                "ROW_rr": [
                    {
                        "time": "1) At 306903 usecs after Sun Dec  6 06:16:55 2026\n",
                        "reason": "Kernel Panic",
                        "service": "",
                        "version": "9.3(16)",
                    },
                    {
                        "time": "2) At 74058 usecs after Sun Dec  6 02:33:06 2026\n",
                        "reason": "Reset Requested by CLI command reload",
                        "service": "",
                        "version": "9.3(16)",
                    },
                ]
            },
        }
    }
}


def _system(reason: str, when: str = "") -> SystemInfo:
    return SystemInfo("sw", "model", "9.3(16)", "1 minute", reason, when)


# ---- the last restart ----------------------------------------------------------------


def test_the_restart_time_is_read_as_the_switch_words_it() -> None:
    assert last_reset_time(PANIC) == "Sun Dec 6 06:16:55 2026"
    assert last_reset_time(load_fixture("show_system_reset-reason")) == "Mon Oct 26 23:16:53 2026"
    assert last_reset_time({}) == "" and last_reset_time(None) == ""
    info = parse_identity({}, {}, {}, {}, PANIC)
    assert (info.last_reset_reason, info.last_reset_time) == (
        "Kernel Panic",
        "Sun Dec 6 06:16:55 2026",
    )
    assert parse_version(load_fixture("show_version")).last_reset_time == "Mon Oct 26 23:16:53 2026"


@pytest.mark.parametrize(
    "reason",
    [
        "Reset Requested by CLI command reload",
        "Module PowerCycled",
        "Reset due to upgrade",
        "Disruptive upgrade",
        "",
    ],
)
def test_normal_restarts_need_no_attention(reason: str) -> None:
    assert normal_restart(reason)
    assert restart_attention(_system(reason, "Sun Dec 6 06:16:55 2026")) is None


@pytest.mark.parametrize("reason", ["Kernel Panic", "Watchdog Timeout", "Unknown"])
def test_any_other_restart_is_listed_with_when_it_happened(reason: str) -> None:
    line = restart_attention(_system(reason, "Sun Dec 6 06:16:55 2026"))
    assert line is not None
    assert line.words == (
        f"The switch last restarted because of {reason} on Sun Dec 6 06:16:55 2026 "
        "(the switch's clock), not a normal reload."
    )
    assert line.href == "/switch-admin/log"
    untimed = restart_attention(_system(reason))
    assert untimed is not None and "clock" not in untimed.words


# ---- the ports -----------------------------------------------------------------------


def _ports(**changes: dict[str, str]):
    interfaces = copy.deepcopy(load_fixture("show_interface"))
    for row in interfaces["TABLE_interface"]["ROW_interface"]:
        row.update(changes.get(row["interface"].replace("Ethernet1/", "e"), {}))
    return parse_ports(interfaces, {}, {})


def test_link_resets_are_read_from_the_interface_resets() -> None:
    ports = {port.name: port for port in _ports(e5={"eth_reset_cntr": "9"})}
    assert ports["Ethernet1/5"].link_resets == 9
    assert ports["Ethernet1/1"].link_resets == 0


def test_link_resets_are_stored_as_the_increase_since_the_last_sample() -> None:
    environment = parse_environment(load_fixture("show_environment"))
    resources = parse_resources(load_fixture("show_system_resources"))
    _, totals = history.build_rows(environment, resources, _ports(e5={"eth_reset_cntr": "2"}), {})
    assert totals["resets:Ethernet1/5"] == 2
    rows, totals = history.build_rows(
        environment, resources, _ports(e5={"eth_reset_cntr": "5"}), totals
    )
    assert [row for row in rows if row[0] == PORT_RESETS] == [(PORT_RESETS, "Ethernet1/5", 3.0)]
    # Cleared counters store nothing, and errors are still kept under the bare name.
    rows, totals = history.build_rows(
        environment, resources, _ports(e5={"eth_reset_cntr": "1"}), totals
    )
    assert PORT_RESETS not in {row[0] for row in rows}
    assert "Ethernet1/5" in totals


def test_ports_with_errors_or_a_flapping_link_get_a_line_each() -> None:
    ports = _ports(
        e5={
            "eth_crc": "7",
            "eth_inerr": "7",
            "eth_outdiscard": "3",
            "eth_link_flapped": "00:02:10",
        },
        e10={"desc": "Uplink"},
    )
    lines = port_attention(
        {"Ethernet1/5": 4.0, "Ethernet1/12": 0.0},
        {"Ethernet1/10": float(FLAP_RESETS), "Ethernet1/5": 6.0, "Ethernet1/7": 2.0},
        ports,
        {"Ethernet1/5": "NAS"},
    )
    assert [line.words for line in lines] == [
        "Ethernet1/5 (NAS): the link is going up and down, 6 link resets in the last hour "
        "(the last 00:02:10 ago).",
        "Ethernet1/5 (NAS): 4 new errors and discards in the last hour. Counted since the "
        "counters were last cleared: CRC errors 7, Output discards 3.",
        "Ethernet1/10 (Uplink): the link is going up and down, 3 link resets in the last hour.",
    ]
    assert lines[0].href == "/ports/detail?name=Ethernet1%2F5"
    assert lines[0].link_text == "Ethernet1/5"
    # Two resets can be one drop and return: not yet flapping. No new errors: no line.
    assert port_attention({}, {"Ethernet1/7": 2.0}, ports, {}) == []


def test_a_port_missing_from_the_reading_is_still_listed() -> None:
    lines = port_attention({"Ethernet1/9": 1.0}, {}, [], {})
    assert [line.words for line in lines] == [
        "Ethernet1/9: 1 new error or discard in the last hour."
    ]


def test_recent_totals_add_up_only_the_window(settings) -> None:
    now = 1_000_000.0
    init_db(settings.db_path)
    with open_db(settings.db_path) as conn:
        record(conn, 1, now - 4000, [(PORT_ERRORS, "Ethernet1/1", 50.0)])
        record(conn, 1, now - 1800, [(PORT_ERRORS, "Ethernet1/1", 2.0)])
        record(
            conn,
            1,
            now - 60,
            [(PORT_ERRORS, "Ethernet1/1", 3.0), (PORT_ERRORS, "Ethernet1/2", 1.0)],
        )
        record(conn, 2, now - 60, [(PORT_ERRORS, "Ethernet1/3", 9.0)])
        assert recent_totals(conn, 1, PORT_ERRORS, since=now - 3600, now=now) == {
            "Ethernet1/1": 5.0,
            "Ethernet1/2": 1.0,
        }


# ---- on the Dashboard ----------------------------------------------------------------


@pytest.fixture
def switch(logged_in: TestClient) -> FakeSwitch:
    fake = FakeSwitch()
    logged_in.app.state.nxapi_transport = fake.transport()  # type: ignore[attr-defined]
    csrf = re.search(r'name="csrf" value="([0-9a-f]+)"', logged_in.get("/switch").text)
    assert csrf
    response = logged_in.post(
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
    assert "NXray created the account" in response.text
    return fake


def _box(page: str) -> str:
    if "Needs attention" not in page:
        return ""
    return page.split("<strong>Needs attention</strong>")[1].split("</div>")[0]


def _switch_id(client: TestClient) -> int:
    with open_db(client.app.state.settings.db_path) as conn:  # type: ignore[attr-defined]
        return conn.execute("SELECT id FROM switch_connection").fetchone()[0]


def test_a_kernel_panic_is_listed_and_links_to_the_log(
    logged_in: TestClient, switch: FakeSwitch
) -> None:
    switch.bodies["show system reset-reason"] = PANIC
    box = _box(logged_in.get("/").text)
    assert "The switch last restarted because of Kernel Panic on Sun Dec 6 06:16:55 2026" in box
    assert '<a href="/switch-admin/log">Switch log</a>' in box
    # The refresh draws the same box.
    assert "Kernel Panic" in _box(logged_in.get("/live/dashboard").text)


def test_alarms_link_to_their_card(logged_in: TestClient, switch: FakeSwitch) -> None:
    body = copy.deepcopy(load_fixture("show_environment"))
    body["fandetails"]["TABLE_faninfo"]["ROW_faninfo"][2]["fanstatus"] = "Failure"
    switch.bodies["show environment"] = body
    page = logged_in.get("/").text
    assert 'Fan Fan3(sys_fan3) reports Failure. <a href="#fans">Fans</a>' in _box(page)
    assert '<section class="card" id="fans">' in page
    assert 'id="temperatures"' in page and 'id="power"' in page


def _one_supply_unplugged(mode: str) -> dict:
    """``show environment`` as cisco-25gb gave it with supply 2's cord out (#160)."""
    body = copy.deepcopy(load_fixture("show_environment"))
    row = body["powersup"]["TABLE_psinfo"]["ROW_psinfo"][1]
    row.update(ps_status="Shutdown", actual_out="    0 W", actual_input="    0 W")
    for fan in body["fandetails"]["TABLE_faninfo"]["ROW_faninfo"]:
        if fan["fanname"] == "Fan_in_PS2":
            fan["fanstatus"] = "Shutdown"
    body["powersup"]["power_summary"].update(ps_redun_mode=mode, ps_oper_mode="Non-Redundant")
    return body


def test_an_unplugged_supply_needs_attention_only_when_a_backup_is_expected(
    logged_in: TestClient, switch: FakeSwitch
) -> None:
    switch.bodies["show environment"] = _one_supply_unplugged("PS-Redundant")
    box = _box(logged_in.get("/").text)
    assert "Power supply 2 reports Shutdown." in box
    assert "Fan Fan_in_PS2 reports Shutdown." in box
    switch.bodies["show environment"] = _one_supply_unplugged("Combined")
    page = logged_in.get("/").text
    assert "Power supply 2 reports Shutdown." not in page
    assert "Fan_in_PS2 reports" not in page
    # The Power card still shows the supply as it is, and the mode it is set to.
    assert "Non-Redundant (set to Combined)" in page


def test_stored_errors_and_link_resets_list_the_port(
    logged_in: TestClient, switch: FakeSwitch
) -> None:
    switch_id = _switch_id(logged_in)
    now = time.time()
    with open_db(logged_in.app.state.settings.db_path) as conn:  # type: ignore[attr-defined]
        set_label(conn, switch_id, "Ethernet1/7", "Printer", "admin")
        record(conn, switch_id, now - 120, [(PORT_ERRORS, "Ethernet1/7", 12.0)])
        record(conn, switch_id, now - 60, [(PORT_RESETS, "Ethernet1/8", 4.0)])
        # Older than an hour: not listed.
        record(conn, switch_id, now - 7200, [(PORT_RESETS, "Ethernet1/9", 40.0)])
    box = _box(logged_in.get("/").text)
    assert "Ethernet1/7 (Printer): 12 new errors and discards in the last hour." in box
    assert '<a href="/ports/detail?name=Ethernet1%2F7">Ethernet1/7</a>' in box
    assert "Ethernet1/8: the link is going up and down, 4 link resets in the last hour." in box
    assert "Ethernet1/9" not in box


def test_the_all_clear_line_names_the_ports_only_with_history_on(
    logged_in: TestClient, switch: FakeSwitch, settings
) -> None:
    page = logged_in.get("/").text
    assert "Needs attention" not in page
    assert "The last restart was a normal one." in page
    assert "No port had new errors" not in page
    logged_in.app.state.settings = dataclasses.replace(settings, history_interval=60)  # type: ignore[attr-defined]
    page = logged_in.get("/").text
    assert "No port had new errors or went up and down in the last hour." in page


# ---- dismissing a line (#156) ----------------------------------------------------------


def _form_fields(page: str, label: str) -> dict[str, list[str]]:
    """The hidden fields of the Needs attention form whose button reads ``label``."""
    for form in page.split('<form method="post" action="/dashboard/attention"')[1:]:
        form = form.split("</form>")[0]
        if f">{label}</button>" in form:
            fields: dict[str, list[str]] = {}
            for name, value in re.findall(r'name="(\w+)" value="([^"]*)"', form):
                fields.setdefault(name, []).append(value.replace("&#39;", "'"))
            return fields
    raise AssertionError(f"no {label} button")


def _press(client: TestClient, page: str, label: str, index: int = 0):
    forms = [
        f
        for f in page.split('<form method="post" action="/dashboard/attention"')[1:]
        if f">{label}</button>" in f.split("</form>")[0]
    ]
    fields = _form_fields('<form method="post" action="/dashboard/attention"' + forms[index], label)
    return client.post("/dashboard/attention", data=fields)


def test_a_dismissed_restart_line_stays_hidden_until_another_restart(
    logged_in: TestClient, switch: FakeSwitch
) -> None:
    switch.bodies["show system reset-reason"] = PANIC
    page = logged_in.get("/?color=traffic").text
    assert "Kernel Panic" in _box(page)
    response = _press(logged_in, page, "Dismiss")
    assert response.status_code == 303
    assert response.headers["location"] == "/?color=traffic"
    page = logged_in.get("/").text
    assert "Needs attention" not in page
    assert "1 problem you dismissed is not over yet." in page
    # The all-clear words would be false: the restart was not a normal one.
    assert "The last restart was a normal one." not in page
    assert "Needs attention" not in logged_in.get("/live/dashboard").text
    # Another abnormal restart is a new problem.
    panic = copy.deepcopy(PANIC)
    rows = panic["TABLE_reason"]["ROW_reason"]["TABLE_rr"]["ROW_rr"]
    rows[0]["time"] = "1) At 1 usecs after Mon Dec  7 09:00:00 2026\n"
    switch.bodies["show system reset-reason"] = panic
    assert "Kernel Panic on Mon Dec 7 09:00:00 2026" in _box(logged_in.get("/").text)


def test_show_again_brings_back_what_was_dismissed(
    logged_in: TestClient, switch: FakeSwitch
) -> None:
    switch.bodies["show system reset-reason"] = PANIC
    _press(logged_in, logged_in.get("/").text, "Dismiss")
    _press(logged_in, logged_in.get("/").text, "Show again")
    assert "Kernel Panic" in _box(logged_in.get("/").text)


def test_dismissing_one_port_leaves_the_others(logged_in: TestClient, switch: FakeSwitch) -> None:
    switch_id = _switch_id(logged_in)
    now = time.time()
    with open_db(logged_in.app.state.settings.db_path) as conn:  # type: ignore[attr-defined]
        record(conn, switch_id, now - 120, [(PORT_ERRORS, "Ethernet1/7", 12.0)])
        record(conn, switch_id, now - 60, [(PORT_ERRORS, "Ethernet1/8", 3.0)])
    page = logged_in.get("/").text
    assert "Dismiss all" in page
    _press(logged_in, page, "Dismiss", index=0)
    page = logged_in.get("/").text
    box = _box(page)
    assert "Ethernet1/7" not in box and "Ethernet1/8: 3 new errors" in box
    assert "1 more line dismissed." in page
    # More errors on the dismissed port are the same problem: still hidden.
    with open_db(logged_in.app.state.settings.db_path) as conn:  # type: ignore[attr-defined]
        record(conn, switch_id, now - 30, [(PORT_ERRORS, "Ethernet1/7", 5.0)])
        record(conn, switch_id, now - 20, [(PORT_ERRORS, "Ethernet1/9", 1.0)])
    box = _box(logged_in.get("/").text)
    assert "Ethernet1/7" not in box and "Ethernet1/9: 1 new error or discard" in box
    _press(logged_in, logged_in.get("/").text, "Dismiss all")
    assert "Needs attention" not in logged_in.get("/").text


def test_a_dismissal_is_forgotten_once_the_problem_is_over(
    logged_in: TestClient, switch: FakeSwitch
) -> None:
    switch.bodies["show system reset-reason"] = PANIC
    _press(logged_in, logged_in.get("/").text, "Dismiss")
    del switch.bodies["show system reset-reason"]
    page = logged_in.get("/").text
    assert "The last restart was a normal one." in page
    with open_db(logged_in.app.state.settings.db_path) as conn:  # type: ignore[attr-defined]
        assert conn.execute("SELECT COUNT(*) FROM attention_dismissed").fetchone()[0] == 0
    # The same panic coming back shows again.
    switch.bodies["show system reset-reason"] = PANIC
    assert "Kernel Panic" in _box(logged_in.get("/").text)


def test_a_temperature_alarm_stays_dismissed_while_its_reading_moves() -> None:
    from app.dashboard_attention import environment_problem

    minor = "Temperature Intake is 61°C, at or above its minor limit of 60°C."
    assert environment_problem("temperature", minor) == environment_problem(
        "temperature", minor.replace("61", "63")
    )
    assert environment_problem("temperature", minor) != environment_problem(
        "temperature", "Temperature Intake is 71°C, at or above its major limit of 70°C."
    )


def test_dismissing_needs_the_form_token(logged_in: TestClient, switch: FakeSwitch) -> None:
    switch.bodies["show system reset-reason"] = PANIC
    page = logged_in.get("/").text
    fields = _form_fields(page, "Dismiss")
    fields["csrf"] = ["0" * 64]
    assert logged_in.post("/dashboard/attention", data=fields).status_code == 403
    assert "Kernel Panic" in _box(logged_in.get("/").text)


def test_dismissing_only_goes_back_to_the_dashboard(
    logged_in: TestClient, switch: FakeSwitch
) -> None:
    switch.bodies["show system reset-reason"] = PANIC
    fields = _form_fields(logged_in.get("/").text, "Dismiss")
    fields["back"] = ["https://example.com/"]
    assert logged_in.post("/dashboard/attention", data=fields).headers["location"] == "/"
