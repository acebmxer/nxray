"""The dashboard with a connected switch, against a pretend switch."""

from __future__ import annotations

import copy
import re

import pytest
from fastapi.testclient import TestClient

from app.db import open_db
from app.port_labels import set_label
from tests.conftest import load_fixture
from tests.fake_switch import ADMIN_PASSWORD, FakeSwitch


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
    fake.requests.clear()
    return fake


def _environment(**sensor_changes: dict[str, str]) -> dict:
    body = copy.deepcopy(load_fixture("show_environment"))
    for row in body["TABLE_tempinfo"]["ROW_tempinfo"]:
        row.update(sensor_changes.get(row["sensor"], {}))
    return body


def _text(html: str) -> str:
    """The page as visible text, one space between words."""
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


def test_the_figures_come_from_one_request_and_the_ports_from_another(
    logged_in: TestClient, switch: FakeSwitch
) -> None:
    assert logged_in.get("/").status_code == 200
    assert switch.requests == [
        [
            "show hostname",
            "show inventory",
            "show module",
            "show system uptime",
            "show system reset-reason",
            "show environment",
            "show system resources",
            "show interface brief",
        ],
        # For the strip of ports and the traffic cards: every port (#148).
        ["show interface", "show interface status", "show interface transceiver"],
        # For the traffic cards: which ports make up each port-channel.
        ["show port-channel summary"],
    ]


def test_dashboard_shows_the_recorded_switch(logged_in: TestClient, switch: FakeSwitch) -> None:
    text = _text(logged_in.get("/").text)
    assert "Connected to nexus-lab as nxray." in text
    assert "Temperatures, fans and power supplies are all OK." in text
    # Switch
    assert "Nexus9000 C92160YC-X chassis" in text
    assert "9.3(16)" in text and "23 minutes" in text
    assert "Module PowerCycled" in text
    # Temperatures: sensor, now, minor, major
    assert "Intake 30°C 80°C 90°C OK" in text
    assert "Davos 57°C 90°C 110°C OK" in text
    # Fans
    assert "Fan speed: 50%" in text
    assert "Fan1(sys_fan1) NXA-FAN-30CFM-F back-to-front OK" in text
    # Power
    assert "1 NXA-PAC-650W-PE 43 W 24 W 650 W OK" in text
    assert "Total draw 126 W" in text
    assert "Mode PS-Redundant" in text
    # CPU, memory, ports (the strip's legend counts them, #148)
    assert "10.3%" in text and "40.5%" in text
    assert "Empty: nothing plugged in 54" in text
    assert "Needs attention" not in text


def _ports_card(page: str) -> str:
    return page.split('<h2 class="card-title">Ports</h2>')[1].split("</section>")[0]


def test_the_ports_are_drawn_as_a_strip_of_the_front_panel(
    logged_in: TestClient, switch: FakeSwitch
) -> None:
    """#148: every port in its place, standing in for the four counts."""
    path = logged_in.app.state.settings.db_path  # type: ignore[attr-defined]
    with open_db(path) as conn:
        switch_id = conn.execute("SELECT id FROM switch_connection").fetchone()[0]
        set_label(conn, switch_id, "Ethernet1/5", "NAS", "admin")
    card = _ports_card(logged_in.get("/").text)
    assert '<svg class="face face-compact"' in card
    assert card.count('<a class="face-port"') == 54
    # A port opens on the Ports page with its side panel, in the same colours.
    assert 'href="/ports?show=all&amp;color=state&amp;port=Ethernet1/1"' in card
    # Hovering names the port, its label, state and speed.
    assert "<title>Ethernet1/5 — NAS\n" in card
    assert '<a class="seg-on" href="/?color=state" aria-current="true">State</a>' in card
    assert 'href="/?color=traffic"' in card
    assert "Ethernet ports" not in card


def test_the_strip_can_be_coloured_by_load(logged_in: TestClient, switch: FakeSwitch) -> None:
    page = logged_in.get("/?color=traffic").text
    card = _ports_card(page)
    assert 'href="/ports?show=all&amp;color=traffic&amp;port=Ethernet1/1"' in card
    assert "Up, under 1 % of the link" in card and "50 % of the link or more" in card
    assert "as a share of the link's speed" in card
    # The refresh keeps the colours.
    assert 'data-live-url="/live/dashboard?color=traffic"' in page
    answer = logged_in.get("/live/dashboard?color=traffic").text
    assert "face-compact" in _ports_card(answer)
    assert "Up, under 1 % of the link" in _ports_card(answer)
    # Anything else is the State view.
    assert '<a class="seg-on" href="/?color=state"' in logged_in.get("/?color=vlan").text


def test_the_counts_stay_when_the_ports_cannot_be_read(
    logged_in: TestClient, switch: FakeSwitch
) -> None:
    switch.reject = {"show interface transceiver"}
    page = logged_in.get("/").text
    card = _text(_ports_card(page))
    assert "face-compact" not in page
    assert "Ethernet ports 54" in card and "No transceiver 54" in card
    assert "The switch did not answer" in _text(page)


def test_back_to_front_fans_explain_intake_and_exhaust(
    logged_in: TestClient, switch: FakeSwitch
) -> None:
    text = _text(logged_in.get("/").text)
    assert "Intake and Exhaust are the switch's own names for where two sensors sit" in text
    assert "blow back-to-front" in text
    assert "Exhaust can read a degree or two below Intake" in text


def test_the_intake_note_is_left_out_for_front_to_back_fans(
    logged_in: TestClient, switch: FakeSwitch
) -> None:
    body = _environment()
    for row in body["fandetails"]["TABLE_faninfo"]["ROW_faninfo"]:
        row["fandir"] = "front-to-back"
    switch.bodies["show environment"] = body
    text = _text(logged_in.get("/").text)
    assert "Fan1(sys_fan1) NXA-FAN-30CFM-F front-to-back OK" in text
    assert "Intake and Exhaust are the switch's own names" not in text


def test_hot_sensors_are_flagged(logged_in: TestClient, switch: FakeSwitch) -> None:
    switch.bodies["show environment"] = _environment(
        Exhaust={"curtemp": "55"},  # minor 50
        CPU={"curtemp": "101", "alarmstatus": "Major Alarm"},  # major 100
    )
    html = logged_in.get("/").text
    text = _text(html)
    assert "Needs attention" in text
    assert "Temperature Exhaust is 55°C, at or above its minor limit of 50°C." in text
    assert "Temperature CPU is 101°C, at or above its major limit of 100°C." in text
    assert "all OK" not in text
    assert 'badge badge-warn">Above minor' in html
    assert 'badge badge-crit">Above major' in html


def test_a_failed_power_supply_and_fan_are_flagged(
    logged_in: TestClient, switch: FakeSwitch
) -> None:
    body = load_fixture("show_environment")
    body["powersup"]["TABLE_psinfo"]["ROW_psinfo"][1]["ps_status"] = "Fail/Shutdown"
    body["fandetails"]["TABLE_faninfo"]["ROW_faninfo"][2]["fanstatus"] = "Failure"
    switch.bodies["show environment"] = body
    text = _text(logged_in.get("/").text)
    assert "Power supply 2 reports Fail/Shutdown." in text
    assert "Fan Fan3(sys_fan3) reports Failure." in text
    assert "650 W Fail/Shutdown" in text  # the switch's own word when not OK


def test_missing_sections_do_not_break_the_page(logged_in: TestClient, switch: FakeSwitch) -> None:
    switch.bodies["show environment"] = {}
    switch.bodies["show system resources"] = {}
    response = logged_in.get("/")
    assert response.status_code == 200
    text = _text(response.text)
    assert "The switch reported no temperature sensors." in text
    assert "The switch reported no fans." in text
    assert "The switch reported no power supplies." in text
    assert "CPU now unknown" in text


def test_a_rejected_show_command_is_reported(logged_in: TestClient, switch: FakeSwitch) -> None:
    switch.reject = {"show environment"}
    text = _text(logged_in.get("/").text)
    assert "The switch refused a command" in text
    assert "Go to the Switch page" in text


def test_the_strip_names_the_switch_once_the_dashboard_read_it(
    logged_in: TestClient, switch: FakeSwitch
) -> None:
    def strip() -> str:
        page = logged_in.get("/ports").text
        return page.split('<header class="strip">')[1].split("</header>")[0]

    assert "nexus-lab" in strip() and "192.0.2.10" in strip()
    assert "NX-OS" not in strip()
    logged_in.get("/")
    assert "<dt>Model</dt><dd>Nexus9000 C92160YC-X chassis</dd>" in strip()
    assert "<dt>NX-OS</dt><dd>9.3(16)</dd>" in strip()
