"""VLAN settings, IPv6 first-hop security policies, MLD snooping per VLAN and multicast VLAN
registration on the Switch-wide settings page (#166), and the VLAN access map actions that
gained ``drop log`` and ``redirect``."""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from app.acls import ACCESS_MAP, ACLS, parse_acl_config
from app.config import Settings
from app.protocols import Setting, build_change
from app.system_settings import SYSTEM_SETTINGS, build_system_settings_change, parse_system_settings
from app.system_settings_vlan import VLAN_SCOPES, vlan_instances
from tests.fake_switch import FakeSwitch
from tests.stage_d_helpers import enable, set_up, text

# The 33 commands issue #166 lists, as the issue writes them.
ISSUE_COMMANDS = """
action drop; action drop log; action forward; action redirect; device-role; hop-limit maximum;
hop-limit minimum; ipv6 dhcp guard; ipv6 mld snooping; ipv6 nd raguard; ipv6 snooping;
ipv6 snooping attach-policy; layer-2 multicast lookup; limit address-count;
mac packet-classify; managed-config-flag; mvr-group; mvr-suppress-query;
mvr-suppress-query vlan; mvr-vlan; other-config-flag; permit vlan; preference max;
preference min; remote-span; router-preference maximum; security-level; tracking disable;
tracking disable stale-lifetime; tracking enable; tracking enable reachable-lifetime;
trusted-port; untagged cos
"""

_SAMPLE = {
    "name": "n1",
    "text": "5",
    "vlan": "10",
    "vlans": "10,20-30",
    "ipv6": "2001:db8::1",
    "maddr6": "ff1e::1",
    "ipv4": "192.0.2.1",
    "port": "Ethernet1/1",
}
_OVERRIDE = {
    "mvr_group": {"group": "239.1.1.1", "mask": "", "count": "", "vlan": ""},
    "mld_group_timeout": {"minutes": "never"},
    "policy_tracking_enable": {"lifetime": "100"},
    "policy_tracking_disable": {"lifetime": "infinite"},
}
_IDENT = {
    "vlan_mode": {"vlan": "10"},
    "vlan_config": {"vlan": "10"},
    "fhs_snooping_policy": {"name": "p1"},
    "fhs_dhcp_guard_policy": {"name": "p1"},
    "fhs_ra_guard_policy": {"name": "p1"},
    "mvr_config": {},
}
_HEADER = {
    "vlan_mode": "vlan 10",
    "vlan_config": "vlan configuration 10",
    "fhs_snooping_policy": "ipv6 snooping policy p1",
    "fhs_dhcp_guard_policy": "ipv6 dhcp guard policy p1",
    "fhs_ra_guard_policy": "ipv6 nd raguard policy p1",
    "mvr_config": "mvr-config",
}
_CASES = [(scope, setting) for scope in VLAN_SCOPES for setting in scope.settings]


def _values(setting: Setting) -> dict[str, str]:
    values: dict[str, str] = {}
    for f in setting.fields:
        if f.kind == "choice":
            values[f.name] = f.choices[0]
        elif f.kind == "int":
            values[f.name] = str(f.minimum if f.minimum is not None else 1)
        else:
            values[f.name] = _SAMPLE[f.kind]
    return {**values, **_OVERRIDE.get(setting.key, {})}


def _lines(scope: str, setting: str, action: str = "set", **values: str) -> list[str]:
    return list(build_system_settings_change(scope, setting, action, _IDENT[scope], values).lines)


@pytest.mark.parametrize(("scope", "setting"), _CASES, ids=lambda x: getattr(x, "key", x))
def test_every_setting_builds_inside_its_place_and_can_be_removed(scope, setting) -> None:
    lines = _lines(scope.key, setting.key, **_values(setting))
    assert len(lines) == len(scope.enter) + 1
    assert all(line and "{" not in line and "[" not in line for line in lines), lines
    if setting.removable:
        undo = _lines(scope.key, setting.key, "remove", **_values(setting))[-1]
        assert undo.startswith("no ") != setting.line.startswith("no "), (setting.key, undo)


@pytest.mark.parametrize(("scope", "setting"), _CASES, ids=lambda x: getattr(x, "key", x))
def test_every_setting_reads_back_as_itself(scope, setting) -> None:
    line = _lines(scope.key, setting.key, **_values(setting))[-1]
    if line.startswith("no "):
        pytest.skip("a no line is a setting turned off")
    config = f"{_HEADER[scope.key]}\n  {line}\n"
    (place,) = vlan_instances(config)
    assert place.scope == scope.key and place.ident == _IDENT[scope.key]
    assert setting.key in place.values, (line, sorted(place.values))


def test_the_keys_are_unique_and_do_not_clash_with_the_page() -> None:
    keys = [(scope.key, s.key) for scope, s in _CASES]
    assert len(keys) == len(set(keys))
    assert {scope.key for scope in VLAN_SCOPES} <= {s.key for s in SYSTEM_SETTINGS.scopes}
    assert len({s.key for s in SYSTEM_SETTINGS.scopes}) == len(SYSTEM_SETTINGS.scopes)


def _spellings(setting: Setting) -> list[str]:
    """The lines of a setting with each choice written out (``action {action}`` is
    ``action forward``, ``action drop`` and ``action drop log``)."""
    lines = [" ".join(re.sub(r"\[|\]", " ", setting.line).split())]
    for f in setting.fields:
        if f.kind == "choice":
            lines = [
                line.replace("{" + f.name + "}", choice) for line in lines for choice in f.choices
            ]
    return lines


def _is_built(command: str) -> bool:
    lines = [
        spelled
        for scope in (*VLAN_SCOPES, ACCESS_MAP)
        for s in scope.settings
        for spelled in _spellings(s)
    ]
    return any(line.startswith(command) or f" {command} " in f" {line} " for line in lines)


@pytest.mark.parametrize(
    "command", [c.strip() for c in ISSUE_COMMANDS.replace("\n", " ").split(";") if c.strip()]
)
def test_every_command_of_the_issue_is_here(command: str) -> None:
    assert _is_built(command), command


def test_the_issue_has_33_commands() -> None:
    commands = [c.strip() for c in ISSUE_COMMANDS.replace("\n", " ").split(";") if c.strip()]
    assert len(commands) == 33 and len(set(commands)) == 33


def test_vlan_lines() -> None:
    assert _lines("vlan_mode", "vlan_remote_span") == ["vlan 10", "remote-span"]
    assert _lines("vlan_mode", "vlan_permit", vlans="20,30-40") == [
        "vlan 10",
        "permit vlan 20,30-40",
    ]
    assert _lines("vlan_mode", "vlan_permit", "remove", vlans="20") == [
        "vlan 10",
        "no permit vlan 20",
    ]
    assert _lines("vlan_mode", "vlan_packet_classify")[-1] == "mac packet-classify"
    change = build_system_settings_change(
        "vlan_mode", "vlan_remote_span", "set", {"vlan": "10"}, {}
    )
    assert "does not have makes that VLAN" in change.warning


def test_vlan_configuration_lines() -> None:
    assert _lines("vlan_config", "mld_snooping_on") == [
        "vlan configuration 10",
        "ipv6 mld snooping",
    ]
    assert _lines("vlan_config", "mld_snooping_off") == [
        "vlan configuration 10",
        "no ipv6 mld snooping",
    ]
    assert _lines("vlan_config", "fhs_snooping_attach", policy="") == [
        "vlan configuration 10",
        "ipv6 snooping",
    ]
    assert _lines("vlan_config", "fhs_dhcp_attach", policy="guard1")[-1] == (
        "ipv6 dhcp guard attach-policy guard1"
    )
    assert _lines("vlan_config", "fhs_ra_attach", "remove", policy="ra1")[-1] == (
        "no ipv6 nd raguard attach-policy ra1"
    )
    assert _lines("vlan_config", "l2_multicast_lookup")[-1] == "layer-2 multicast lookup mac"
    assert _lines("vlan_config", "vlan_untagged_cos", cos="5")[-1] == "untagged cos 5"
    assert _lines("vlan_config", "mld_group_timeout", minutes="never")[-1] == (
        "ipv6 mld snooping group-timeout never"
    )
    assert (
        _lines(
            "vlan_config",
            "mld_static_group",
            group="ff1e::1",
            source="2001:db8::1",
            interface="Ethernet1/2",
        )[-1]
        == "ipv6 mld snooping static-group ff1e::1 source 2001:db8::1 interface Ethernet1/2"
    )
    assert _lines("vlan_config", "mld_proxy_queries", seconds="")[-1] == (
        "ipv6 mld snooping proxy general-queries"
    )


def test_policy_lines() -> None:
    assert _lines("fhs_snooping_policy", "policy_trusted_port") == [
        "ipv6 snooping policy p1",
        "trusted-port",
    ]
    assert _lines("fhs_snooping_policy", "policy_tracking_enable", lifetime="600")[-1] == (
        "tracking enable reachable-lifetime 600"
    )
    assert _lines("fhs_snooping_policy", "policy_tracking_disable", lifetime="")[-1] == (
        "tracking disable"
    )
    assert _lines("fhs_snooping_policy", "policy_security_level", level="guard")[-1] == (
        "security-level guard"
    )
    assert _lines("fhs_dhcp_guard_policy", "policy_preference_max", value="200") == [
        "ipv6 dhcp guard policy p1",
        "preference max 200",
    ]
    assert _lines("fhs_ra_guard_policy", "policy_router_preference", level="high")[-1] == (
        "router-preference maximum high"
    )
    assert _lines("fhs_ra_guard_policy", "policy_managed_flag", "remove", state="on")[-1] == (
        "no managed-config-flag"
    )


def test_mvr_lines() -> None:
    assert _lines("mvr_config", "mvr_vlan", vlan="100") == ["mvr-config", "mvr-vlan 100"]
    assert _lines("mvr_config", "mvr_suppress_query", vlans="10,20")[-1] == (
        "mvr-suppress-query vlan 10,20"
    )


def test_values_are_checked_before_anything_is_sent() -> None:
    with pytest.raises(ValueError, match="1 to 86400"):
        _lines("fhs_snooping_policy", "policy_tracking_enable", lifetime="0")
    with pytest.raises(ValueError, match="number of seconds, or infinite"):
        _lines("fhs_snooping_policy", "policy_tracking_disable", lifetime="soon")
    with pytest.raises(ValueError, match="1 to 10080, or never"):
        _lines("vlan_config", "mld_group_timeout", minutes="0")
    with pytest.raises(ValueError, match="1 to 25"):
        _lines("vlan_config", "mld_lmq", value="30")
    with pytest.raises(ValueError, match="0 to 255"):
        _lines("fhs_dhcp_guard_policy", "policy_preference_max", value="300")
    with pytest.raises(ValueError, match="VLAN"):
        build_system_settings_change(
            "vlan_config", "l2_multicast_lookup", "set", {"vlan": "5000"}, {}
        )


def test_the_places_are_read_back_from_the_configuration() -> None:
    config = """\
hostname lab
vlan 10
  name sales
  remote-span
vlan 20
  name quiet
vlan configuration 10
  ipv6 mld snooping
  ipv6 mld snooping version 2
  ipv6 snooping attach-policy p1
  untagged cos 3
ipv6 snooping policy p1
  trusted-port
  security-level guard
ipv6 dhcp guard policy d1
  device-role server
ipv6 nd raguard policy r1
  hop-limit minimum 64
mvr-config
  mvr-vlan 100
"""
    places = {(p.scope, tuple(p.ident.items())): p for p in vlan_instances(config)}
    assert ("vlan_mode", (("vlan", "10"),)) in places  # VLAN 20 has nothing of this page set
    assert ("vlan_mode", (("vlan", "20"),)) not in places
    vlan = places[("vlan_config", (("vlan", "10"),))]
    assert vlan.values["mld_snooping_on"] == {} and vlan.values["mld_version"] == {"value": "2"}
    assert vlan.values["fhs_snooping_attach"] == {"policy": "p1"}
    assert vlan.values["vlan_untagged_cos"] == {"cos": "3"}
    assert places[("fhs_snooping_policy", (("name", "p1"),))].values["policy_security_level"] == {
        "level": "guard"
    }
    assert places[("fhs_dhcp_guard_policy", (("name", "d1"),))].values["policy_device_role"] == {
        "role": "server"
    }
    assert places[("fhs_ra_guard_policy", (("name", "r1"),))].values["policy_hop_limit_min"] == {
        "value": "64"
    }
    assert places[("mvr_config", ())].values["mvr_vlan"] == {"vlan": "100"}
    view = parse_system_settings(config)
    assert {i.scope for i in view.instances} >= {"vlan_config", "fhs_snooping_policy", "mvr_config"}
    assert vlan_instances(None) == ()


def test_a_vlan_access_map_can_drop_with_a_log_or_redirect() -> None:
    drop = build_change(
        ACLS, "access_map", "action", "set", {"name": "m1", "seq": "10"}, {"action": "drop log"}
    )
    assert drop.lines == ("vlan access-map m1 10", "action drop log")
    redirect = build_change(
        ACLS,
        "access_map",
        "action_redirect",
        "set",
        {"name": "m1", "seq": "10"},
        {"interface": "Ethernet1/5"},
    )
    assert redirect.lines == ("vlan access-map m1 10", "action redirect Ethernet1/5")
    config = parse_acl_config(
        "vlan access-map m1 10\n  match ip address web\n  action redirect Ethernet1/5\n"
        "vlan access-map m1 20\n  action drop log\n"
    )
    assert config.access_maps[("m1", "10")].action == "redirect Ethernet1/5"
    assert config.access_maps[("m1", "20")].action == "drop log"


@pytest.fixture
def switch(logged_in: TestClient) -> FakeSwitch:
    return set_up(logged_in)


def test_the_page_offers_the_new_places(
    logged_in: TestClient, switch: FakeSwitch, settings: Settings
) -> None:
    enable(logged_in, settings, switch, "broad")
    shown = text(logged_in.get("/system-settings").text)
    for expected in (
        "VLAN configuration",
        "IPv6 snooping policy",
        "DHCPv6 guard policy",
        "RA guard policy",
        "Multicast VLAN registration",
        "MLD snooping",
        "Classify packets by MAC address",
    ):
        assert expected in shown, expected
