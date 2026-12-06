"""The "NXray on the switch" page (#125) against the fake switch: what the install tool's
``status`` says, and start, stop, restart, update and remove with the stored admin login."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.on_switch import OnSwitch, action_command, parse_status
from tests.fake_switch import FakeSwitch
from tests.stage_d_helpers import csrf, enable, set_up, sign_in_as, text

STATUS = """\
tool: 1
installed: yes
way: python
version: 0.4.0
running: yes
start-after-reload rule: yes
rule saved: yes
interface: Vlan1
address: 10.0.0.252/24
url: https://10.0.0.252:8443
nxapi vrf: default
package: present
data: /bootflash/nxray-switch/data
"""
TOOL = "run bash sudo sh /bootflash/nxray-switch/nxray-switch.sh"


def test_status_is_read() -> None:
    state = parse_status(STATUS)
    assert state == OnSwitch(
        installed=True,
        way="python",
        version="0.4.0",
        running=True,
        rule=True,
        rule_saved=True,
        interface="Vlan1",
        address="10.0.0.252/24",
        url="https://10.0.0.252:8443",
        nxapi_vrf="default",
        package=True,
    )
    assert parse_status("installed: no\ntool: 1\n") == OnSwitch(installed=False)
    assert parse_status("sh: 0: Can't open /bootflash/nxray-switch/nxray-switch.sh\n") is None


def test_commands_come_from_a_fixed_menu() -> None:
    assert action_command("stop") == f"{TOOL} stop"
    assert action_command("remove") == f"{TOOL} undo --yes"
    assert action_command("update") == f"{TOOL} update"
    assert action_command("update", "0.5.0-beta.1") == f"{TOOL} update --version 0.5.0-beta.1"
    for bad in ("0.5; reload", "latest", "1.2", "$(id)"):
        with pytest.raises(ValueError, match="not a version"):
            action_command("update", bad)
    with pytest.raises(ValueError, match="unknown action"):
        action_command("reload")


@pytest.fixture
def switch(logged_in: TestClient) -> FakeSwitch:
    return set_up(logged_in)


@pytest.fixture
def stored(logged_in: TestClient, switch: FakeSwitch, settings: Settings) -> FakeSwitch:
    enable(logged_in, settings, switch, "stored")
    return switch


def test_the_page_needs_the_stored_admin_login(logged_in: TestClient, switch: FakeSwitch) -> None:
    shown = text(logged_in.get("/on-switch").text)
    assert "stores the switch admin login" in shown or "stored" in shown
    assert switch.session_commands == []


def test_a_switch_without_the_tool_says_so(logged_in: TestClient, stored: FakeSwitch) -> None:
    shown = text(logged_in.get("/on-switch").text)
    assert "Not installed on this switch" in shown and "install tool is not on the switch" in shown
    assert stored.session_commands == [f"{TOOL} status"]


def test_an_install_is_shown(logged_in: TestClient, stored: FakeSwitch) -> None:
    stored.on_switch_output["status"] = STATUS
    shown = text(logged_in.get("/on-switch").text)
    assert "Python on the switch" in shown and "0.4.0" in shown
    assert "https://10.0.0.252:8443" in shown and "Vlan1" in shown
    assert "Starts after a reload yes" in shown
    assert "/on-switch/stop" in logged_in.get("/on-switch").text
    assert "/on-switch/start" not in logged_in.get("/on-switch").text  # it runs


def test_a_start_rule_that_is_not_saved_is_said(logged_in: TestClient, stored: FakeSwitch) -> None:
    stored.on_switch_output["status"] = STATUS.replace("rule saved: yes", "rule saved: no")
    shown = text(logged_in.get("/on-switch").text)
    assert "not in the startup configuration" in shown


def test_start_runs_the_tool(logged_in: TestClient, stored: FakeSwitch) -> None:
    stored.on_switch_output["status"] = STATUS.replace("running: yes", "running: no")
    stored.on_switch_output["start"] = "NXray is running\n"
    page = logged_in.post("/on-switch/start", data={"csrf": csrf(logged_in)})
    assert page.status_code == 200, text(page.text)
    assert f"{TOOL} start" in stored.session_commands
    assert "ended after" in text(page.text) and "NXray is running." in text(page.text)


def test_stop_asks_first(logged_in: TestClient, stored: FakeSwitch) -> None:
    stored.on_switch_output["status"] = STATUS
    stored.on_switch_output["stop"] = "NXray stopped\n"
    asked = logged_in.post("/on-switch/stop", data={"csrf": csrf(logged_in)})
    assert "Stop NXray on the switch." in text(asked.text)
    assert not any("stop" in c for c in stored.session_commands)
    done = logged_in.post(
        "/on-switch/stop", data={"csrf": csrf(logged_in), "confirm": "yes", "version": ""}
    )
    assert "NXray is stopped." in text(done.text)
    assert f"{TOOL} stop" in stored.session_commands


def test_update_takes_a_version_and_reports_the_tool(
    logged_in: TestClient, stored: FakeSwitch
) -> None:
    stored.on_switch_output["status"] = STATUS
    stored.on_switch_output["update"] = "Downloading NXray 0.5.0...\nUpdated to NXray 0.5.0.\n"
    token = csrf(logged_in)
    asked = logged_in.post("/on-switch/update", data={"csrf": token, "version": "v0.5.0"})
    assert "Update NXray on the switch to 0.5.0" in text(asked.text)
    done = logged_in.post(
        "/on-switch/update", data={"csrf": token, "version": "0.5.0", "confirm": "yes"}
    )
    assert "Updated to NXray 0.5.0." in text(done.text)
    assert f"{TOOL} update --version 0.5.0" in stored.session_commands


def test_a_wrong_version_is_refused_before_anything_runs(
    logged_in: TestClient, stored: FakeSwitch
) -> None:
    page = logged_in.post(
        "/on-switch/update",
        data={"csrf": csrf(logged_in), "version": "x; reload", "confirm": "yes"},
    )
    assert page.status_code == 400 and "is not a version" in text(page.text)
    assert stored.session_commands == [f"{TOOL} status"]  # the page was read, nothing else ran


def test_a_failed_action_shows_what_the_tool_said(
    logged_in: TestClient, stored: FakeSwitch
) -> None:
    stored.on_switch_output["status"] = STATUS
    stored.on_switch_output["update"] = (
        "Downloading NXray 0.5.0...\ncould not download https://example/nxray-switch.tgz\n"
    )
    page = logged_in.post(
        "/on-switch/update", data={"csrf": csrf(logged_in), "version": "0.5.0", "confirm": "yes"}
    )
    shown = text(page.text)
    assert "stopped after" in shown and "could not download" in shown


def test_remove_uses_the_tools_undo(logged_in: TestClient, stored: FakeSwitch) -> None:
    stored.on_switch_output["status"] = STATUS
    stored.on_switch_output["undo"] = "  ok    NXray is removed\n"
    page = logged_in.post(
        "/on-switch/remove", data={"csrf": csrf(logged_in), "confirm": "yes", "version": ""}
    )
    assert "NXray is removed from the switch." in text(page.text)
    assert f"{TOOL} undo --yes" in stored.session_commands


def test_only_an_admin_gets_in(logged_in: TestClient, stored: FakeSwitch) -> None:
    operator = sign_in_as(logged_in, "oscar", "operator")
    assert operator.get("/on-switch").status_code == 403
    token = csrf(operator)
    assert (
        operator.post("/on-switch/stop", data={"csrf": token, "confirm": "yes"}).status_code == 403
    )
    assert stored.session_commands == []


def test_a_post_needs_the_token(logged_in: TestClient, stored: FakeSwitch) -> None:
    page = logged_in.post("/on-switch/start", data={"csrf": "wrong"})
    assert page.status_code in (400, 403)
    assert stored.session_commands == []
