"""The Interface settings page (#164): the interface lines of Ethernet ports, port-channels,
sub-interfaces, mgmt0 and port profiles that no other page sends."""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.interface_settings import (
    INTERFACE_SETTINGS,
    ROWS,
    SCOPES,
    build_interface_settings_change,
    interface_places,
    parse_interface_settings,
)
from app.protocols import Setting
from tests.fake_switch import FakeSwitch
from tests.stage_d_helpers import config_requests, csrf, enable, set_up, sign_in_as, text

# The 178 commands issue #164 lists, as the issue writes them.
ISSUE_COMMANDS = """
autostate;bandwidth inherit;beacon;buffer-boost;carrier-delay;carrier-delay msec;chassis associate;
delay down;delay down milliseconds;delay up;delay up milliseconds;dfe-tuning-delay;
encapsulation dot1q;errdisable port detect;ingress-mtu;inherit port-profile;
ip arp delete-adj-on-mac-delete;ip arp gratuitous;ip arp refresh-adj-on-mac-delete;
ip arp timeout;ip arp unnum-svi-dup-ip-detection;ip directed-broadcast;ip drop-glean;ip forward;
ip igmp host-proxy;ip igmp query-timeout;ip igmp state-limit;ip igmp suppress;
ip load-sharing per-packet;ip local-proxy-arp;ip local-proxy-arp no-hw-flooding;
ip port-unreachable;ip proxy-arp;ip redirects;ip unnumbered;ip unreachables;ip verify unicast;
ipv6 dhcp guard;ipv6 forward;ipv6 icmp mld;ipv6 icmp unreachables;ipv6 link-local use-bia;
ipv6 mld access-group;ipv6 mld group-timeout;ipv6 mld immediate-leave;ipv6 mld join-group;
ipv6 mld last-member-query-count;ipv6 mld last-member-query-response-time;
ipv6 mld querier-timeout;ipv6 mld query-interval;ipv6 mld query-max-response-time;
ipv6 mld query-timeout;ipv6 mld report-link-local-groups;ipv6 mld report-policy;
ipv6 mld robustness-variable;ipv6 mld startup-query-count;ipv6 mld startup-query-interval;
ipv6 mld state-limit;ipv6 mld static-oif;ipv6 mld version;ipv6 nd dad;ipv6 nd dadns-discover;
ipv6 nd delete-adj-on-mac-delete;ipv6 nd hop-limit;ipv6 nd local-proxy;ipv6 nd mac-extract;
ipv6 nd managed-config-flag;ipv6 nd mtu;ipv6 nd ns-interval;ipv6 nd other-config-flag;
ipv6 nd prefix;ipv6 nd ra;ipv6 nd ra-interval;ipv6 nd ra-lifetime;ipv6 nd raguard;
ipv6 nd reachable-time;ipv6 nd redirects;ipv6 nd retrans-timer;ipv6 nd route;
ipv6 nd router-preference;ipv6 nd suppress-ra;ipv6 redirects;ipv6 snooping;
ipv6 snooping attach-policy;ipv6 unreachables;ipv6 verify unicast;
l2protocol tunnel allow-double-tag;l2protocol tunnel cdp;l2protocol tunnel drop-threshold;
l2protocol tunnel lacp;l2protocol tunnel lldp;l2protocol tunnel shutdown-threshold;
l2protocol tunnel stp;l2protocol tunnel stp-bridge;l2protocol tunnel vtp;
lacp graceful-convergence;lacp max-bundle;lacp mode delay;lacp suspend-individual;
lacp vpc-convergence;link active-jitter-management;link debounce;link debounce link-up;
link debounce time;link dfe adaptive-tuning;link loopback;link mac-up timer;
link max-bringup timer;link transmit reset-skip;lldp dcbx version;
lldp tlv-set management-address;lldp tlv-set vlan;logging event port;mac packet-classify;
mac-address ipv6-extract;max-ports;mdix;mdix auto;media-type;media-type auto;media-type rj45;
media-type sfp;medium broadcast;medium p2p;mode tap-aggregation;mode tap-aggregation vlan;
mpls port access-group;mvr-group;mvr-type receiver;mvr-type source;mvr-vlan;negotiate auto;
negotiate auto 25000;port-channel bfd destination;port-channel bfd start;
port-channel bfd track-member-link;port-channel port hash-distribution;
port-channel port load-defer;port-type;power efficient-ethernet auto;
power efficient-ethernet sleep;qos-mode pipe;shutdown force;shutdown lan;site-of-origin;
snmp trap link-status;spanning-tree bridge-domain;spanning-tree lc-issu;speed auto;
speed auto 100;speed auto 2500;speed-group;state enabled;storm-control-cpu arp;
storm-control-cpu arp rate;switchport autostate exclude;switchport block multicast;
switchport block unicast;switchport dot1q ethertype;switchport host;switchport isolated;
switchport mac-learn disable;switchport monitor ingress;switchport priority extend;
switchport trunk allow-multi-tag;switchport virtual-ethernet-bridge;switchport vlan mapping;
switchport voice vlan;threshold percentage down;threshold percentage up;threshold weight down;
threshold weight up;timestamp egress id;timestamp ingress id;ttag;ttag-marker enable;
unidirectional send-only;untagged cos
"""

# Left out here, with the reason: the switch lists them for tracked objects (the Tracked objects
# page has them), or they are lines of a port profile that the Switch-wide settings page already
# sent (#163). The lines only a VLAN interface or the NVE interface has are built (#165).
LEFT_OUT = {
    "delay down": "tracked objects (Tracked objects page)",
    "delay down milliseconds": "tracked objects (Tracked objects page)",
    "delay up": "tracked objects (Tracked objects page)",
    "delay up milliseconds": "tracked objects (Tracked objects page)",
    "threshold percentage down": "tracked objects (Tracked objects page)",
    "threshold percentage up": "tracked objects (Tracked objects page)",
    "threshold weight down": "tracked objects (Tracked objects page)",
    "threshold weight up": "tracked objects (Tracked objects page)",
}

# What stands for a command in a setting's template: ``ipv6 icmp mld`` is sent as ``ipv6 mld``, a
# word the template spells with a blank is matched through its choice.
ALIASES = {
    "ipv6 icmp mld": "ipv6 mld",
    "ipv6 icmp unreachables": "ipv6 unreachables",
    "ipv6 nd dad": "ipv6 nd dad attempts",
    "ipv6 nd ra": "ipv6 nd ra",
    "link debounce time": "link debounce",
    "link debounce link-up": "link debounce",
    "delay up": "delay up",
    "mdix": "mdix auto",
    "media-type auto": "media-type",
    "media-type rj45": "media-type",
    "media-type sfp": "media-type",
    "l2protocol tunnel cdp": "l2protocol tunnel",
    "l2protocol tunnel lacp": "l2protocol tunnel",
    "l2protocol tunnel lldp": "l2protocol tunnel",
    "l2protocol tunnel stp": "l2protocol tunnel",
    "l2protocol tunnel stp-bridge": "l2protocol tunnel",
    "l2protocol tunnel vtp": "l2protocol tunnel",
    "speed auto 100": "speed auto",
    "speed auto 2500": "speed auto",
    "mvr-type receiver": "mvr-type",
    "mvr-type source": "mvr-type",
    "mode tap-aggregation vlan": "mode tap-aggregation",
    "ip local-proxy-arp no-hw-flooding": "ip local-proxy-arp",
    "ip verify unicast": "ip verify unicast",
    "ipv6 verify unicast": "ipv6 verify unicast",
    "switchport block multicast": "switchport block",
    "switchport block unicast": "switchport block",
    "medium broadcast": "medium",
    "medium p2p": "medium",
    "negotiate auto 25000": "negotiate auto 25000",
    "power efficient-ethernet sleep": "power efficient-ethernet sleep",
    "spanning-tree bridge-domain": "spanning-tree bridge-domain",
    "storm-control-cpu arp rate": "storm-control-cpu arp",
    "switchport priority extend": "switchport priority extend",
    "timestamp egress id": "timestamp",
    "timestamp ingress id": "timestamp",
    "lldp tlv-set management-address": "lldp tlv-set management-address",
    "logging event port": "logging event port",
    "ip arp gratuitous": "ip arp gratuitous",
    "ipv6 nd prefix": "ipv6 nd prefix",
    "ipv6 nd route": "ipv6 nd route",
    "errdisable port detect": "errdisable port detect",
    "port-type": "port-type",
    "state enabled": "",
    "max-ports": "",
}


def _alert(response) -> str:
    """The message the page shows, or the whole text when it shows none."""
    match = re.search(r'role="(?:alert|status)">(.*?)</p>', response.text, re.S)
    return text(match.group(1)) if match else text(response.text)[:600]


SAMPLES = {
    "name": "n1",
    "text": "100",
    "ipv4": "192.0.2.1",
    "ipv6": "2001:db8::1",
    "ip": "192.0.2.1",
    "prefix6": "2001:db8::/64",
    "group4": "239.1.0.0/16",
    "maddr4": "239.1.1.1",
    "maddr6": "ff1e::1",
    "domain": "example.net",
    "ifname": "Ethernet1/1",
    "numlist": "10",
    "vlans": "10",
    "ifaddr4": "192.0.2.1/24",
    "ifaddr6": "2001:db8::1/64",
}

# Settings whose values need more than the sample of each kind.
OVERRIDES = {
    "link_debounce": {"up": "yes", "time": "1000"},
    "mvr_group": {"group": "239.1.1.1", "mask": "", "count": "", "vlan": ""},
    "site_of_origin": {"community": "65000:100"},
    "sw_voice_vlan": {"voice": "10"},
    "sw_priority_extend": {"cos": "3", "trust": ""},
    "igmp_host_proxy": {"prefix_list": ""},
    "nd_ra_bootfile": {"url": "http://192.0.2.1/boot"},
    "nd_prefix": {"valid": "100", "preferred": "infinite"},
    "nd_prefix_default": {"valid": "100", "preferred": "infinite"},
    "dot1x_order": {"order": "mab dot1x"},
}

IDENTS = {
    "ethernet": {"port": "Ethernet1/1"},
    "channel": {"channel": "port-channel1"},
    "subinterface": {"parent": "Ethernet1/1", "number": "100"},
    "mgmt": {},
    "profile": {"name": "web", "kind": "ethernet"},
    "vlan_interface": {"vlan": "10"},
    "loopback": {"loopback": "5"},
    "tunnel": {"tunnel": "3"},
    "nve": {"nve": "1"},
    "other": {"name": "vethernet1"},
}


def _sample(setting: Setting) -> dict[str, str]:
    values: dict[str, str] = {}
    for f in setting.fields:
        if f.kind == "choice":
            values[f.name] = f.choices[0]
        elif f.kind == "flag":
            values[f.name] = "yes"
        elif f.kind == "int":
            values[f.name] = str(f.minimum if f.minimum is not None else 1)
        else:
            values[f.name] = SAMPLES[f.kind]
    return {**values, **OVERRIDES.get(setting.key, {})}


def _scopes_of(setting: Setting) -> list[str]:
    return [scope.key for scope in SCOPES if setting in scope.settings]


def _lines(scope: str, setting: str, action: str = "set", **values: str) -> list[str]:
    return list(
        build_interface_settings_change(scope, setting, action, IDENTS[scope], values).lines
    )


SETTINGS = [setting for _kinds, setting in ROWS]


def test_the_keys_are_unique() -> None:
    keys = [s.key for s in SETTINGS]
    assert len(keys) == len(set(keys))
    assert len({scope.key for scope in SCOPES}) == len(SCOPES)


def test_every_setting_is_on_some_interface() -> None:
    for setting in SETTINGS:
        assert _scopes_of(setting), setting.key


@pytest.mark.parametrize("setting", SETTINGS, ids=lambda s: s.key)
def test_every_setting_builds_in_every_place_that_has_it_and_can_be_removed(
    setting: Setting,
) -> None:
    values = _sample(setting)
    for scope in _scopes_of(setting):
        if setting.settable:
            lines = _lines(scope, setting.key, **values)
            assert len(lines) == len(INTERFACE_SETTINGS.scope(scope).enter) + 1, lines
            assert all(line and "{" not in line and "[" not in line for line in lines), lines
        if not setting.removable:
            continue
        undo = _lines(scope, setting.key, "remove", **values)[-1]
        assert undo.startswith("no "), (setting.key, undo)


@pytest.mark.parametrize("setting", SETTINGS, ids=lambda s: s.key)
def test_every_setting_is_read_back_as_itself(setting: Setting) -> None:
    if not setting.settable:
        pytest.skip("only removed from here")
    values = _sample(setting)
    scope = _scopes_of(setting)[0]
    line = _lines(scope, setting.key, **values)[-1]
    config = {
        "ethernet": f"interface Ethernet1/1\n  {line}\n",
        "channel": f"interface port-channel1\n  {line}\n",
        "subinterface": f"interface Ethernet1/1.100\n  {line}\n",
        "mgmt": f"interface mgmt0\n  {line}\n",
        "profile": f"port-profile type ethernet web\n  {line}\n",
        "vlan_interface": f"interface Vlan10\n  {line}\n",
        "loopback": f"interface loopback5\n  {line}\n",
        "tunnel": f"interface Tunnel3\n  {line}\n",
        "nve": f"interface nve1\n  {line}\n",
        "other": f"interface vethernet1\n  {line}\n",
    }[scope]
    places = interface_places(config)
    assert len(places) == 1, config
    assert places[0].scope == scope
    assert setting.key in places[0].values, (setting.key, line, sorted(places[0].values))


def test_a_setting_is_found_as_the_setting_that_made_it_even_when_its_line_looks_alike() -> None:
    config = (
        "interface Ethernet1/1\n"
        "  ipv6 nd prefix default 100 200\n"
        "  ipv6 nd prefix 2001:db8::/64 100 200\n"
        "  ipv6 nd prefix 2001:db8::/64 no-advertise\n"
        "  ipv6 mld join-group route-map m1\n"
        "  ipv6 mld join-group ff1e::1\n"
        "  mvr-group 239.1.1.1 count 4 vlan 7\n"
    )
    (place,) = interface_places(config)
    assert set(place.values) >= {
        "nd_prefix_default",
        "nd_prefix",
        "nd_prefix_noadv",
        "mld_join_map",
        "mld_join_group",
        "mvr_group",
    }
    assert place.values["nd_prefix"]["prefix"] == "2001:db8::/64"
    assert place.values["mvr_group"] == {"group": "239.1.1.1", "count": "4", "vlan": "7"}


@pytest.mark.parametrize(
    "command", [c.strip() for c in ISSUE_COMMANDS.replace("\n", "").split(";") if c.strip()]
)
def test_every_command_of_the_issue_is_here_or_left_out_with_a_reason(command: str) -> None:
    if command in LEFT_OUT:
        assert command not in {
            c for _k, s in ROWS for c in [" ".join(s.line.replace("[", " ").split())]
        }
        return
    wanted = ALIASES.get(command, command)
    if not wanted:
        return  # a port profile line the Switch-wide settings page sends (#163)
    lines = [" ".join(re.sub(r"\[|\]", " ", s.line).split()) for s in SETTINGS]
    assert any(f" {wanted} " in f" {line} " or line.startswith(wanted) for line in lines), command


def test_the_issue_has_178_commands() -> None:
    commands = [c.strip() for c in ISSUE_COMMANDS.replace("\n", "").split(";") if c.strip()]
    assert len(commands) == 178 and len(set(commands)) == 178


def test_no_setting_reuses_the_name_of_a_place_field() -> None:
    # Scope.__post_init__ refuses it; this names the failing setting when it happens.
    for scope in SCOPES:
        names = {f.name for f in scope.ident}
        for setting in scope.settings:
            assert not names & {f.name for f in setting.fields}, (scope.key, setting.key)


# ---- the lines ----------------------------------------------------------------------------


def test_lines_are_typed_inside_the_interface() -> None:
    assert _lines("ethernet", "sw_block", block="unicast") == [
        "interface Ethernet1/1",
        "switchport block unicast",
    ]
    assert _lines("channel", "lacp_max_bundle", links="4") == [
        "interface port-channel1",
        "lacp max-bundle 4",
    ]
    assert _lines("subinterface", "dot1q_encapsulation", vlan="100") == [
        "interface Ethernet1/1.100",
        "encapsulation dot1q 100",
    ]
    assert _lines("mgmt", "ip_redirects") == ["interface mgmt0", "ip redirects"]
    assert _lines("profile", "ip_proxy_arp") == ["port-profile type ethernet web", "ip proxy-arp"]
    assert _lines("ethernet", "link_debounce", up="", time="100") == [
        "interface Ethernet1/1",
        "link debounce time 100",
    ]
    assert _lines("ethernet", "link_debounce", "remove", up="yes", time="") == [
        "interface Ethernet1/1",
        "no link debounce link-up",
    ]


def test_values_are_checked_before_anything_is_sent() -> None:
    with pytest.raises(ValueError, match="60 to 28800"):
        _lines("ethernet", "ip_arp_timeout", seconds="30")
    with pytest.raises(ValueError, match="1000 to 10000"):
        _lines("ethernet", "link_debounce", up="yes", time="50")
    with pytest.raises(ValueError, match="route map or a prefix list"):
        _lines("channel", "igmp_host_proxy", route_map="m", prefix_list="p", seconds="")
    with pytest.raises(ValueError, match="one of"):
        _lines("ethernet", "sw_priority_extend", cos="", trust="")
    with pytest.raises(ValueError, match="no VLAN list"):
        _lines("ethernet", "sw_autostate_vlans", change="all", vlans="10")
    with pytest.raises(ValueError, match="multicast"):
        _lines("channel", "mld_join_group", group="2001:db8::1", source="")
    with pytest.raises(ValueError, match="both or neither"):
        _lines("channel", "igmp_state_limit", states="5", route_map="m", reserved="")
    with pytest.raises(ValueError, match="number of seconds"):
        _lines(
            "ethernet",
            "nd_route",
            prefix="2001:db8::/64",
            preference="High",
            lifetime="soon",
            verify="",
        )
    with pytest.raises(ValueError, match="front port"):
        build_interface_settings_change("ethernet", "beacon", "set", {"port": "vlan10"}, {})


def test_a_sub_interface_is_made_and_deleted() -> None:
    made = build_interface_settings_change(
        "subinterface", "", "create", {"parent": "Ethernet1/1", "number": "100"}, {}
    )
    assert made.lines == ("interface Ethernet1/1.100",)
    gone = build_interface_settings_change(
        "subinterface", "", "delete", {"parent": "port-channel2", "number": "7"}, {}
    )
    assert gone.lines == ("no interface port-channel2.7",)
    assert gone.warning


def test_a_port_profile_is_made_with_or_without_a_type() -> None:
    typed = build_interface_settings_change(
        "profile", "", "create", {"name": "web", "kind": "ethernet"}, {}
    )
    assert typed.lines == ("port-profile type ethernet web",)
    plain = build_interface_settings_change(
        "profile", "", "create", {"name": "web", "kind": ""}, {}
    )
    assert plain.lines == ("port-profile web",)


# ---- reading the configuration -------------------------------------------------------------

_CONFIG = """\
hostname lab
interface Ethernet1/1
  switchport block unicast
  ip arp timeout 120
  no snmp trap link-status
interface Ethernet1/2
  description uplink
interface port-channel3
  lacp max-bundle 4
interface Ethernet1/9.200
  encapsulation dot1q 200
interface mgmt0
  ip redirects
port-profile type ethernet web
  max-ports 10
  ip proxy-arp
interface Vlan10
  ip proxy-arp
"""


def test_places_are_the_interfaces_with_a_line_of_this_page() -> None:
    places = interface_places(_CONFIG)
    assert [(p.scope, p.title) for p in places] == [
        ("ethernet", "Ethernet1/1"),
        ("channel", "port-channel3"),
        ("subinterface", "Ethernet1/9.200"),
        ("mgmt", "mgmt0"),
        ("profile", "Port profile web"),
        ("vlan_interface", "Vlan10"),
    ]
    first = places[0]
    assert first.values["sw_block"] == {"block": "unicast"}
    assert first.values["ip_arp_timeout"] == {"seconds": "120"}
    assert "snmp_link_trap" not in first.values  # a ``no`` line is a setting turned off
    assert ("SNMP link-status traps", "no snmp trap link-status") in first.facts
    assert places[2].ident == {"parent": "Ethernet1/9", "number": "200"}
    assert places[4].ident == {"name": "web", "kind": "ethernet"}
    assert places[4].values["profile_max_ports"] == {"ports": "10"}


def test_the_table_lists_every_line_set() -> None:
    view = parse_interface_settings(_CONFIG)
    (table,) = view.tables
    rows = {(r[0], r[2]) for r in table.rows}
    assert ("Ethernet1/1", "switchport block unicast") in rows
    assert ("port-channel3", "lacp max-bundle 4") in rows
    assert ("Port profile web", "ip proxy-arp") in rows
    assert ("Vlan10", "ip proxy-arp") in rows
    assert any("did not show" in n for n in parse_interface_settings(None).notes)


# ---- the page, against the fake switch ----------------------------------------------------


@pytest.fixture
def switch(logged_in: TestClient) -> FakeSwitch:
    return set_up(logged_in)


def _change(client: TestClient, confirm: bool = True, **fields: str):
    data = {"csrf": csrf(client), **fields}
    if confirm:
        data["confirm"] = "yes"
    return client.post("/interface-settings/change", data=data)


def test_the_page_needs_a_sign_in_and_is_in_the_sidebar(logged_in: TestClient) -> None:
    assert logged_in.get("/").text.count('href="/interface-settings"') >= 1
    anonymous = TestClient(logged_in.app, follow_redirects=False)
    assert anonymous.get("/interface-settings").status_code == 303


def test_the_page_offers_to_pick_a_place_and_draws_no_forms_until_one_is(
    logged_in: TestClient, switch: FakeSwitch, settings: Settings
) -> None:
    enable(logged_in, settings, switch, "broad")
    page = logged_in.get("/interface-settings")
    assert page.status_code == 200
    shown = text(page.text)
    for expected in (
        "Ethernet port: pick one",
        "Port-channel: pick one",
        "Sub-interface: pick one",
        "Port profile: pick one",
        "Management interface (mgmt0)",
        "Show its settings",
    ):
        assert expected in shown, expected
    assert "Block unknown traffic leaving the port" not in shown
    assert len(page.text) < 150_000  # one form set at a time, not one per port


def test_a_picked_port_shows_its_forms_and_what_it_has_set(
    logged_in: TestClient, switch: FakeSwitch, settings: Settings
) -> None:
    enable(logged_in, settings, switch, "broad")
    switch.iface_lines += [
        "interface Ethernet1/3",
        "interface Ethernet1/3 ; switchport block unicast",
    ]
    picked = logged_in.get("/interface-settings?scope=ethernet&id_port=Ethernet1/3")
    shown = text(picked.text)
    assert "Block unknown traffic leaving the port" in shown
    assert "Link debounce" in shown and "Layer 2 protocol tunnelling" in shown
    assert "switchport block unicast" in shown
    assert 'name="id_port" value="Ethernet1/3"' in picked.text
    other = logged_in.get("/interface-settings?scope=ethernet&id_port=Ethernet1/9")
    assert "Block unknown traffic leaving the port" in text(other.text)
    listed = text(logged_in.get("/interface-settings").text)
    assert "Already set on the switch" in listed and "Ethernet1/3" in listed


def test_a_port_the_switch_does_not_have_is_said_on_the_page(
    logged_in: TestClient, switch: FakeSwitch, settings: Settings
) -> None:
    enable(logged_in, settings, switch, "broad")
    page = logged_in.get("/interface-settings?scope=ethernet&id_port=Ethernet9/9")
    assert "the switch has no port Ethernet9/9" in text(page.text)
    page = logged_in.get("/interface-settings?scope=channel&id_channel=port-channel99")
    assert "the switch has no port-channel99" in text(page.text)
    bad = logged_in.get("/interface-settings?scope=ethernet&id_port=not-a-port")
    assert bad.status_code == 200 and "front port" in text(bad.text)


def test_a_line_is_sent_inside_the_port_after_a_confirm_and_the_page_stays_on_the_port(
    logged_in: TestClient, switch: FakeSwitch, settings: Settings
) -> None:
    enable(logged_in, settings, switch, "broad")
    form = {
        "scope": "ethernet",
        "id_port": "Ethernet1/3",
        "setting": "ip_arp_timeout",
        "action": "set",
        "v_seconds": "120",
    }
    asked = _change(logged_in, confirm=False, **form)
    assert asked.status_code == 200
    shown = text(asked.text)
    assert "interface Ethernet1/3" in shown and "ip arp timeout 120" in shown
    assert config_requests(switch) == []
    done = _change(logged_in, **form)
    assert done.status_code == 200, _alert(done)
    assert (
        "Done: Interface settings, Ethernet port (Port Ethernet1/3): set ARP cache timeout"
        in text(done.text)
    )
    assert switch.iface_lines == [
        "interface Ethernet1/3",
        "interface Ethernet1/3 ; ip arp timeout 120",
    ]
    assert "ARP cache timeout" in text(done.text) and "ip arp timeout 120" in text(done.text)
    again = _change(logged_in, **{**form, "v_seconds": "300"})
    assert again.status_code == 200
    assert switch.iface_lines[-1] == "interface Ethernet1/3 ; ip arp timeout 300"
    assert not any("120" in line for line in switch.iface_lines)
    removed = _change(logged_in, **{**form, "action": "remove"})
    assert removed.status_code == 200, _alert(removed)
    assert switch.iface_lines == ["interface Ethernet1/3"]


def test_a_value_out_of_range_is_refused_and_nothing_is_sent(
    logged_in: TestClient, switch: FakeSwitch, settings: Settings
) -> None:
    enable(logged_in, settings, switch, "broad")
    bad = _change(
        logged_in,
        scope="ethernet",
        id_port="Ethernet1/3",
        setting="ip_arp_timeout",
        action="set",
        v_seconds="5",
    )
    assert bad.status_code == 400 and "60 to 28800" in text(bad.text)
    assert config_requests(switch) == []
    unknown = _change(
        logged_in,
        scope="ethernet",
        id_port="Ethernet9/9",
        setting="beacon",
        action="set",
    )
    assert unknown.status_code == 400 and "the switch has no port Ethernet9/9" in text(unknown.text)
    assert config_requests(switch) == []


def test_mgmt0_and_sub_interfaces_need_the_stored_admin_login(
    logged_in: TestClient, switch: FakeSwitch, settings: Settings
) -> None:
    enable(logged_in, settings, switch, "broad")
    for form in (
        {"scope": "mgmt", "setting": "ip_redirects", "action": "set"},
        {"scope": "subinterface", "action": "create", "id_parent": "Ethernet1/3", "id_number": "5"},
    ):
        refused = _change(logged_in, **form)
        assert refused.status_code == 400 and "port list" in text(refused.text)
        assert "stored the switch admin login" not in text(refused.text)
    assert config_requests(switch) == []


def test_a_line_the_interface_cannot_take_shows_the_switchs_reason(
    logged_in: TestClient, switch: FakeSwitch, settings: Settings
) -> None:
    enable(logged_in, settings, switch, "stored")
    refused = _change(
        logged_in, scope="mgmt", setting="ip_arp_gratuitous", action="set", v_what="update"
    )
    assert refused.status_code == 400, _alert(refused)
    assert "Invalid command" in text(refused.text)
    assert switch.iface_lines == []
    done = _change(logged_in, scope="mgmt", setting="ip_redirects", action="set")
    assert done.status_code == 200, _alert(done)
    assert switch.iface_lines == ["interface mgmt0", "interface mgmt0 ; ip redirects"]


def test_a_sub_interface_is_made_given_a_line_and_deleted(
    logged_in: TestClient, switch: FakeSwitch, settings: Settings
) -> None:
    enable(logged_in, settings, switch, "stored")
    made = _change(
        logged_in, scope="subinterface", action="create", id_parent="Ethernet1/3", id_number="100"
    )
    assert made.status_code == 200, _alert(made)
    assert switch.iface_lines == ["interface Ethernet1/3.100"]
    tagged = _change(
        logged_in,
        scope="subinterface",
        id_parent="Ethernet1/3",
        id_number="100",
        setting="dot1q_encapsulation",
        action="set",
        v_vlan="100",
    )
    assert tagged.status_code == 200, _alert(tagged)
    assert "encapsulation dot1q 100" in text(
        logged_in.get(
            "/interface-settings?scope=subinterface&id_parent=Ethernet1/3&id_number=100"
        ).text
    )
    gone = _change(
        logged_in, scope="subinterface", action="delete", id_parent="Ethernet1/3", id_number="100"
    )
    assert gone.status_code == 200, _alert(gone)
    assert switch.iface_lines == []
    nowhere = _change(
        logged_in, scope="subinterface", action="create", id_parent="Ethernet9/9", id_number="1"
    )
    assert nowhere.status_code == 400 and "the switch has no Ethernet9/9" in text(nowhere.text)


def test_a_port_profile_is_made_and_given_a_line(
    logged_in: TestClient, switch: FakeSwitch, settings: Settings
) -> None:
    enable(logged_in, settings, switch, "broad")
    made = _change(logged_in, scope="profile", action="create", id_name="web", id_kind="ethernet")
    assert made.status_code == 200, _alert(made)
    done = _change(
        logged_in,
        scope="profile",
        id_name="web",
        id_kind="ethernet",
        setting="lacp_max_bundle",
        action="set",
        v_links="4",
    )
    assert done.status_code == 200, _alert(done)
    set_line = _change(
        logged_in,
        scope="profile",
        id_name="web",
        id_kind="ethernet",
        setting="ip_proxy_arp",
        action="set",
    )
    assert set_line.status_code == 200, _alert(set_line)
    assert switch.iface_lines == [
        "port-profile type ethernet web",
        "port-profile type ethernet web ; lacp max-bundle 4",
        "port-profile type ethernet web ; ip proxy-arp",
    ]
    listed = text(logged_in.get("/interface-settings").text)
    assert "Port profile web" in listed
    # The profile is found again by its name alone.
    by_name = logged_in.get("/interface-settings?scope=profile&id_name=web")
    assert "ip proxy-arp" in text(by_name.text)


def test_a_viewer_looks_but_does_not_change(
    logged_in: TestClient, switch: FakeSwitch, settings: Settings
) -> None:
    enable(logged_in, settings, switch, "broad")
    viewer = sign_in_as(logged_in, "viewer1", "viewer")
    page = viewer.get("/interface-settings?scope=ethernet&id_port=Ethernet1/3")
    assert page.status_code == 200
    assert 'action="/interface-settings/change"' not in page.text
    assert "can look at interface settings but not change them" in text(page.text)
    posted = viewer.post(
        "/interface-settings/change",
        data={"csrf": csrf(viewer), "scope": "ethernet", "setting": "beacon", "action": "set"},
    )
    assert posted.status_code == 403


def test_changes_are_off_until_the_broad_role_or_the_stored_login_is_on(
    logged_in: TestClient, switch: FakeSwitch
) -> None:
    refused = _change(
        logged_in, scope="ethernet", id_port="Ethernet1/3", setting="beacon", action="set"
    )
    assert refused.status_code == 400 and "Interface settings changes are off" in text(refused.text)
    assert config_requests(switch) == []
    page = logged_in.get("/interface-settings?scope=ethernet&id_port=Ethernet1/3")
    assert 'action="/interface-settings/change"' not in page.text


def test_save_config_comes_back_to_the_page(
    logged_in: TestClient, switch: FakeSwitch, settings: Settings
) -> None:
    enable(logged_in, settings, switch, "broad")
    done = _change(
        logged_in, scope="ethernet", id_port="Ethernet1/3", setting="ip_redirects", action="set"
    )
    assert done.status_code == 200, _alert(done)
    page = logged_in.get("/interface-settings")
    assert "Save config" in text(page.text)
    assert '<input type="hidden" name="back" value="interface-settings">' in page.text
    saved = logged_in.post(
        "/switch/save",
        data={"csrf": csrf(logged_in), "back": "interface-settings"},
    )
    assert saved.status_code == 200 and "Interface settings" in text(saved.text)


def test_the_port_page_links_to_the_ports_other_settings(
    logged_in: TestClient, switch: FakeSwitch
) -> None:
    page = logged_in.get("/ports/detail?name=Ethernet1%2F3")
    assert page.status_code == 200
    assert 'href="/interface-settings?scope=ethernet&amp;id_port=Ethernet1/3#ethernet"' in (
        page.text
    )


# ---- VLAN interfaces, loopbacks, tunnels and the NVE interface (#165) ------------------------

# The 166 commands issue #165 lists, as the issue writes them.
ISSUE_165_COMMANDS = """
autostate; bandwidth inherit; beacon; buffer-boost; carrier-delay; carrier-delay msec;
chassis associate; dfe-tuning-delay; errdisable port detect; ingress-mtu; inherit port-profile;
ip arp delete-adj-on-mac-delete; ip arp gratuitous; ip arp refresh-adj-on-mac-delete;
ip arp timeout; ip arp unnum-svi-dup-ip-detection; ip directed-broadcast; ip drop-glean;
ip forward; ip igmp host-proxy; ip igmp query-timeout; ip igmp state-limit; ip igmp suppress;
ip load-sharing per-packet; ip local-proxy-arp; ip local-proxy-arp no-hw-flooding;
ip port-unreachable; ip proxy-arp; ip redirects; ip unnumbered; ip unreachables;
ip verify unicast; ipv6 dhcp guard; ipv6 forward; ipv6 icmp mld; ipv6 icmp unreachables;
ipv6 link-local use-bia; ipv6 mld access-group; ipv6 mld group-timeout;
ipv6 mld immediate-leave; ipv6 mld join-group; ipv6 mld last-member-query-count;
ipv6 mld last-member-query-response-time; ipv6 mld querier-timeout; ipv6 mld query-interval;
ipv6 mld query-max-response-time; ipv6 mld query-timeout; ipv6 mld report-link-local-groups;
ipv6 mld report-policy; ipv6 mld robustness-variable; ipv6 mld startup-query-count;
ipv6 mld startup-query-interval; ipv6 mld state-limit; ipv6 mld static-oif; ipv6 mld version;
ipv6 nd dad; ipv6 nd dadns-discover; ipv6 nd delete-adj-on-mac-delete; ipv6 nd hop-limit;
ipv6 nd local-proxy; ipv6 nd mac-extract; ipv6 nd managed-config-flag; ipv6 nd mtu;
ipv6 nd ns-interval; ipv6 nd other-config-flag; ipv6 nd prefix; ipv6 nd ra;
ipv6 nd ra-interval; ipv6 nd ra-lifetime; ipv6 nd raguard; ipv6 nd reachable-time;
ipv6 nd redirects; ipv6 nd retrans-timer; ipv6 nd route; ipv6 nd router-preference;
ipv6 nd suppress-ra; ipv6 redirects; ipv6 snooping; ipv6 snooping attach-policy;
ipv6 unreachables; ipv6 verify unicast; l2protocol tunnel allow-double-tag;
l2protocol tunnel cdp; l2protocol tunnel drop-threshold; l2protocol tunnel lacp;
l2protocol tunnel lldp; l2protocol tunnel shutdown-threshold; l2protocol tunnel stp;
l2protocol tunnel stp-bridge; l2protocol tunnel vtp; lacp graceful-convergence;
lacp max-bundle; lacp mode delay; lacp suspend-individual; lacp vpc-convergence;
link active-jitter-management; link debounce; link debounce link-up; link debounce time;
link dfe adaptive-tuning; link loopback; link mac-up timer; link max-bringup timer;
link transmit reset-skip; lldp dcbx version; lldp tlv-set management-address;
lldp tlv-set vlan; logging event port; mac packet-classify; mac-address ipv6-extract;
max-ports; mdix; mdix auto; media-type; medium broadcast; medium p2p; mode tap-aggregation;
mode tap-aggregation vlan; mpls port access-group; mvr-group; mvr-type receiver;
mvr-type source; mvr-vlan; negotiate auto; negotiate auto 25000; port-channel bfd destination;
port-channel bfd start; port-channel bfd track-member-link;
port-channel port hash-distribution; port-channel port load-defer; port-type;
power efficient-ethernet auto; power efficient-ethernet sleep; qos-mode pipe; shutdown force;
shutdown lan; site-of-origin; snmp trap link-status; spanning-tree bridge-domain;
spanning-tree lc-issu; speed auto; speed auto 100; speed auto 2500; speed-group; state enabled;
storm-control-cpu arp; storm-control-cpu arp rate; switchport autostate exclude;
switchport block multicast; switchport block unicast; switchport dot1q ethertype;
switchport host; switchport isolated; switchport mac-learn disable; switchport monitor ingress;
switchport priority extend; switchport trunk allow-multi-tag;
switchport virtual-ethernet-bridge; switchport vlan mapping; switchport voice vlan;
timestamp egress id; timestamp ingress id; ttag; ttag-marker enable; unidirectional send-only;
untagged cos
"""

ON_NEW_PLACES = ("vlan_interface", "loopback", "tunnel", "nve")


def _is_built(command: str) -> bool:
    wanted = ALIASES.get(command, command)
    if not wanted:
        return True  # a port profile line the Switch-wide settings page sends (#163)
    lines = [" ".join(re.sub(r"\[|\]", " ", s.line).split()) for s in SETTINGS]
    return any(f" {wanted} " in f" {line} " or line.startswith(wanted) for line in lines)


@pytest.mark.parametrize(
    "command", [c.strip() for c in ISSUE_165_COMMANDS.replace("\n", " ").split(";") if c.strip()]
)
def test_every_command_of_issue_165_is_here(command: str) -> None:
    assert command not in LEFT_OUT or command.startswith(("delay", "threshold"))
    assert _is_built(command), command


def test_issue_165_has_166_commands() -> None:
    commands = [c.strip() for c in ISSUE_165_COMMANDS.replace("\n", " ").split(";") if c.strip()]
    assert len(commands) == 166 and len(set(commands)) == 166


@pytest.mark.parametrize(
    ("key", "places", "not_places"),
    [
        ("autostate", {"vlan_interface", "profile"}, {"ethernet", "loopback", "nve", "tunnel"}),
        ("carrier_delay", {"vlan_interface"}, {"ethernet", "loopback", "tunnel"}),
        ("carrier_delay_msec", {"vlan_interface"}, {"ethernet", "loopback", "tunnel"}),
        ("ip_drop_glean", {"vlan_interface"}, {"ethernet", "loopback", "tunnel", "nve"}),
        ("ip_arp_delete_adj", {"vlan_interface"}, {"ethernet", "loopback", "tunnel"}),
        ("ip_arp_refresh_adj", {"vlan_interface"}, {"ethernet", "loopback", "tunnel"}),
        ("ip_arp_unnum_svi_dup", {"vlan_interface"}, {"ethernet", "loopback", "tunnel"}),
        ("ipv6_forward", {"vlan_interface"}, {"ethernet", "loopback", "tunnel"}),
        ("nd_delete_adj", {"vlan_interface"}, {"ethernet", "loopback", "tunnel"}),
        ("nd_local_proxy", {"vlan_interface"}, {"ethernet", "loopback", "tunnel"}),
        ("qos_mode_pipe", {"nve"}, {"ethernet", "vlan_interface", "loopback", "tunnel"}),
        ("ip_proxy_arp", {"ethernet", "vlan_interface", "loopback", "tunnel"}, {"nve", "mgmt"}),
        ("ip_unnumbered", {"ethernet", "vlan_interface", "tunnel"}, {"loopback", "nve"}),
        ("untagged_cos", {"ethernet", "tunnel"}, {"vlan_interface", "loopback", "nve"}),
        ("log_port_link", {"ethernet", "loopback"}, {"vlan_interface", "tunnel", "nve"}),
        ("shutdown_lan", {"ethernet", "vlan_interface", "loopback", "nve"}, {"tunnel", "mgmt"}),
        ("mld_version", {"channel", "vlan_interface", "loopback", "tunnel"}, {"nve", "mgmt"}),
        ("nd_ra_lifetime", {"vlan_interface", "loopback", "tunnel"}, {"nve", "mgmt"}),
    ],
)
def test_a_setting_is_on_the_interfaces_the_switch_lists_it_for(
    key: str, places: set[str], not_places: set[str]
) -> None:
    setting = next(s for _k, s in ROWS if s.key == key)
    found = set(_scopes_of(setting))
    assert places <= found, (key, found)
    assert not (not_places & found), (key, found)


def test_the_lines_of_the_new_places_are_typed_inside_the_interface() -> None:
    assert _lines("vlan_interface", "autostate") == ["interface Vlan10", "autostate"]
    assert _lines("vlan_interface", "carrier_delay_msec", milliseconds="250") == [
        "interface Vlan10",
        "carrier-delay msec 250",
    ]
    assert _lines("vlan_interface", "carrier_delay_msec", "remove", milliseconds="250") == [
        "interface Vlan10",
        "no carrier-delay",
    ]
    assert _lines("vlan_interface", "nd_local_proxy", prefix="2001:db8::/64") == [
        "interface Vlan10",
        "ipv6 nd local-proxy 2001:db8::/64 no-hw-flooding",
    ]
    assert _lines("loopback", "ip_redirects") == ["interface loopback5", "ip redirects"]
    assert _lines("tunnel", "mld_version", value="1") == [
        "interface tunnel3",
        "ipv6 mld version 1",
    ]
    assert _lines("nve", "qos_mode_pipe") == ["interface nve1", "qos-mode pipe"]
    assert _lines("nve", "qos_mode_pipe", "remove") == ["interface nve1", "no qos-mode pipe"]


def test_values_of_the_new_places_are_checked_before_anything_is_sent() -> None:
    with pytest.raises(ValueError, match="0 to 60"):
        _lines("vlan_interface", "carrier_delay", seconds="61")
    with pytest.raises(ValueError, match="800 to 2000"):
        _lines("vlan_interface", "ip_arp_refresh_adj", milliseconds="100")
    with pytest.raises(ValueError, match="0 to 1023"):
        build_interface_settings_change("loopback", "ip_redirects", "set", {"loopback": "5000"}, {})
    with pytest.raises(ValueError, match="VLAN"):
        build_interface_settings_change("vlan_interface", "autostate", "set", {"vlan": "5000"}, {})
    with pytest.raises(ValueError, match="1 to 1"):
        build_interface_settings_change("nve", "qos_mode_pipe", "set", {"nve": "2"}, {})


_VIRTUAL_CONFIG = """\
interface Vlan10
  ip drop-glean
  ipv6 nd ra-lifetime 1800
interface loopback5
  ip redirects
interface Tunnel3
  ip proxy-arp
interface nve1
  qos-mode pipe
interface Vlan20
  description sales
"""


def test_the_virtual_interfaces_with_a_line_of_this_page_are_places() -> None:
    places = interface_places(_VIRTUAL_CONFIG)
    assert [(p.scope, p.title, p.ident) for p in places] == [
        ("vlan_interface", "Vlan10", {"vlan": "10"}),
        ("loopback", "loopback5", {"loopback": "5"}),
        ("tunnel", "Tunnel3", {"tunnel": "3"}),
        ("nve", "nve1", {"nve": "1"}),
    ]
    assert places[0].values["ip_drop_glean"] == {}
    assert places[0].values["nd_ra_lifetime"] == {"seconds": "1800"}
    rows = {(r[0], r[2]) for r in parse_interface_settings(_VIRTUAL_CONFIG).tables[0].rows}
    assert ("nve1", "qos-mode pipe") in rows and ("Vlan10", "ip drop-glean") in rows


def _with_vlan_interface(switch: FakeSwitch) -> None:
    switch.feature_state["interface-vlan"] = True
    switch.svis.update({1, 10})
    switch.port_state["Vlan10"] = {"routed": True, "admin_up": True}


def test_a_picked_vlan_interface_shows_its_forms_and_what_it_has_set(
    logged_in: TestClient, switch: FakeSwitch, settings: Settings
) -> None:
    _with_vlan_interface(switch)
    enable(logged_in, settings, switch, "broad")
    switch.iface_lines += ["interface Vlan10", "interface Vlan10 ; ip drop-glean"]
    page = text(logged_in.get("/interface-settings").text)
    for expected in ("VLAN interface: pick one", "Loopback: pick one", "Tunnel: pick one"):
        assert expected in page, expected
    assert "NVE interface: pick one" in page
    picked = text(logged_in.get("/interface-settings?scope=vlan_interface&id_vlan=10").text)
    assert "Autostate" in picked and "Drop packets that wait for ARP" in picked
    assert "ip drop-glean" in picked
    missing = logged_in.get("/interface-settings?scope=vlan_interface&id_vlan=99")
    assert "the switch has no Vlan99; make it on the Routing page first" in text(missing.text)
    none_of_it = logged_in.get("/interface-settings?scope=tunnel&id_tunnel=4")
    assert "the switch has no Tunnel4" in text(none_of_it.text)


def test_a_line_is_sent_inside_a_vlan_interface_and_removed_again(
    logged_in: TestClient, switch: FakeSwitch, settings: Settings
) -> None:
    _with_vlan_interface(switch)  # first: the role names VLAN interfaces once the feature is on
    enable(logged_in, settings, switch, "broad")
    form = {
        "scope": "vlan_interface",
        "id_vlan": "10",
        "setting": "ip_drop_glean",
        "action": "set",
    }
    asked = _change(logged_in, confirm=False, **form)
    assert "interface Vlan10" in text(asked.text) and "ip drop-glean" in text(asked.text)
    assert config_requests(switch) == []
    done = _change(logged_in, **form)
    assert done.status_code == 200, _alert(done)
    assert switch.iface_lines == ["interface Vlan10", "interface Vlan10 ; ip drop-glean"]
    removed = _change(logged_in, **{**form, "action": "remove"})
    assert removed.status_code == 200, _alert(removed)
    assert switch.iface_lines == ["interface Vlan10"]


def test_a_vlan_interface_the_switch_does_not_have_is_refused(
    logged_in: TestClient, switch: FakeSwitch, settings: Settings
) -> None:
    enable(logged_in, settings, switch, "broad")
    bad = _change(
        logged_in, scope="vlan_interface", id_vlan="77", setting="ip_drop_glean", action="set"
    )
    assert bad.status_code == 400 and "the switch has no Vlan77" in text(bad.text)
    assert config_requests(switch) == []


def test_a_tunnel_needs_the_stored_admin_login(
    logged_in: TestClient, switch: FakeSwitch, settings: Settings
) -> None:
    enable(logged_in, settings, switch, "broad")
    switch.feature_state["tunnel"] = True
    switch.tunnels[3] = []
    refused = _change(
        logged_in, scope="tunnel", id_tunnel="3", setting="ip_proxy_arp", action="set"
    )
    assert refused.status_code == 400 and "port list" in text(refused.text)
    assert config_requests(switch) == []
