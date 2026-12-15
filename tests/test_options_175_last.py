"""The last options of issue #175 that had no page: the IPv6 DHCP relay options and the subnet
selection address of an interface, starting and ending maintenance mode, and the EEM actions
``collect`` and ``eem test``.

The lines come from the switch's own command list and syntax help (cisco-25gb, NX-OS 9.3(16),
read 2026-12-15); none was typed on a switch."""

from __future__ import annotations

import pytest

from app.dhcp_security import NEEDS_MORE_THAN_LIMITED, build_dhcp_change, parse_dhcp
from app.eem import build_eem_change
from app.maintenance import START_OPTIONS, build_maintenance_change, parse_maintenance
from app.routes.security import dhcp_needs
from app.switch_connection import ROLE_BROAD, ROLE_LIMITED, ROLE_STORED


def _dhcp(scope: str, setting: str, action: str = "set", ident=None, **values: str) -> tuple:
    return build_dhcp_change(scope, setting, action, ident or {}, values).lines


def test_the_ipv6_relay_options_are_sent_as_the_switch_lists_them() -> None:
    assert _dhcp("switch", "relay6_option79") == ("ipv6 dhcp relay option79",)
    assert _dhcp("switch", "relay6_option_vpn") == ("ipv6 dhcp relay option vpn",)
    assert _dhcp("switch", "relay6_option_cisco") == ("ipv6 dhcp relay option type cisco",)
    assert _dhcp("switch", "relay6_source_interface", source="Vlan10") == (
        "ipv6 dhcp relay source-interface Vlan10",
    )
    assert _dhcp("switch", "relay6_source_interface", "remove") == (
        "no ipv6 dhcp relay source-interface",
    )
    assert _dhcp("switch", "relay6_option79", "remove") == ("no ipv6 dhcp relay option79",)


def test_the_subnet_selection_address_is_set_and_removed_on_an_interface() -> None:
    place = {"interface": "Vlan10"}
    assert _dhcp("relay", "subnet_selection", ident=place, subnet="192.0.2.1") == (
        "interface Vlan10",
        "ip dhcp relay subnet-selection 192.0.2.1",
    )
    assert _dhcp("relay", "subnet_selection", "remove", ident=place) == (
        "interface Vlan10",
        "no ip dhcp relay subnet-selection",
    )
    with pytest.raises(ValueError):
        _dhcp("relay", "subnet_selection", ident=place, subnet="not an address")


def test_the_relay_lines_are_read_back() -> None:
    config = (
        "ip dhcp relay\nipv6 dhcp relay option79\nipv6 dhcp relay source-interface Vlan10\n"
        "interface Vlan10\n  ip dhcp relay address 192.0.2.53\n"
        "  ip dhcp relay subnet-selection 192.0.2.1\n"
        "interface Vlan20\n  ip dhcp relay subnet-selection 198.51.100.1\n"
    )
    view = parse_dhcp([], config)
    switch = view.of("switch")[0]
    assert switch.values["relay6_option79"] == {}
    assert switch.values["relay6_source_interface"] == {"source": "Vlan10"}
    relays = {i.ident["interface"]: i for i in view.of("relay")}
    assert relays["Vlan10"].values["subnet_selection"] == {"subnet": "192.0.2.1"}
    assert relays["Vlan20"].values["subnet_selection"] == {"subnet": "198.51.100.1"}


class _Connection:
    def __init__(self, role_mode: str) -> None:
        self.role_mode = role_mode


@pytest.mark.parametrize("setting", sorted(NEEDS_MORE_THAN_LIMITED))
def test_the_limited_role_is_refused_before_the_switch_is_asked(setting: str) -> None:
    assert "no rule" in dhcp_needs(_Connection(ROLE_LIMITED), "switch", setting)
    assert dhcp_needs(_Connection(ROLE_BROAD), "switch", setting) == ""
    assert dhcp_needs(_Connection(ROLE_STORED), "switch", setting) == ""


def test_a_line_the_limited_role_has_a_rule_for_is_not_refused() -> None:
    assert dhcp_needs(_Connection(ROLE_LIMITED), "switch", "relay6") == ""


@pytest.mark.parametrize("how", START_OPTIONS)
def test_maintenance_mode_is_started_with_non_interactive(how: str) -> None:
    change = build_maintenance_change("mode", "start", "set", {}, {"how": how})
    assert change.lines == (f"system mode maintenance {how}",)
    assert "out of the network" in change.warning


def test_maintenance_mode_is_ended_with_the_no_form() -> None:
    change = build_maintenance_change("mode", "start", "remove", {}, {})
    assert change.lines == ("no system mode maintenance",)


def test_maintenance_mode_cannot_be_started_without_non_interactive() -> None:
    with pytest.raises(ValueError):
        build_maintenance_change("mode", "start", "set", {}, {"how": "shutdown"})


def test_the_page_offers_to_end_maintenance_mode_while_the_switch_is_in_it() -> None:
    now = parse_maintenance("System Mode: Maintenance\n", None, None, None, None, None, None)
    assert "start" in now.instances[0].values
    normal = parse_maintenance("System Mode: Normal\n", None, None, None, None, None, None)
    assert "start" not in normal.instances[0].values


def test_the_eem_collect_and_test_actions_are_built() -> None:
    def line(setting: str, **values: str) -> str:
        return build_eem_change(
            "applet", setting, "set", {"applet": "T1"}, {"label": "1.0", **values}
        ).lines[-1]

    assert line("collect", yaml="debug.yaml", component="bgp") == (
        "action 1.0 collect debug.yaml bgp"
    )
    assert line("collect", yaml="debug.yaml", rate="60", purge="300", component="bgp") == (
        "action 1.0 collect debug.yaml rate-limit 60 purge-time 300 bgp"
    )
    assert line("collect_disable") == "action 1.0 collect disable"
    assert line("eem_test", param="7") == "action 1.0 eem test 7"
    with pytest.raises(ValueError):
        line("collect", yaml="debug.yaml", rate="70000", component="bgp")
