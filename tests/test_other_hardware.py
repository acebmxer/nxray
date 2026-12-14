"""Other Nexus hardware (#171): virtual device contexts and their templates, fabric extenders,
the second serial port, personality, VP groups, SRv6, virtual-service signing, spanning-tree
pseudo-information, the global FabricPath, FCoE, chassis and fabric database lines, the
interface types a Nexus 9000 does not have, and the exec commands of that hardware."""

from __future__ import annotations

import gzip
import importlib
import itertools
import pkgutil
import re
from collections.abc import Iterable

import pytest
from fastapi.testclient import TestClient

import app as app_package
from app import action_commands
from app.config import Settings
from app.interface_settings import (
    INTERFACE_SETTINGS,
    build_interface_settings_change,
    interface_places,
)
from app.protocols import Field, Scope, Setting, check_value
from app.qos_more import NQ_MAP_MORE
from app.show_commands import ACTIONS_FILE
from app.system_settings import (
    SYSTEM_SETTINGS,
    build_system_settings_change,
    parse_system_config,
    parse_system_settings,
)
from app.system_settings_hardware import HARDWARE_SCOPES, HARDWARE_SETTINGS, hardware_instances
from tests.fake_switch import FakeSwitch
from tests.stage_d_helpers import csrf, enable, set_up, text

# The 235 commands issue #171 lists, as the issue writes them.
ISSUE_COMMANDS = """
allocate fcoe-vlan-range; allocate fcoe-vlan-range from; allocate interface;
allocate interface unallocated-interfaces; allocate shared interface; allow feature-set;
attach console module; attach module; bandwidth inherit; beacon; binary-location; boot-order;
bridge-domain; buffer-boost; chassis associate; chassis management-instance; databits;
dfe-tuning-delay; downlink delay; ecp max-retries; ecp mode lan;
ecp retransmission-timer-exponent; encapsulation dot1q; errdisable port detect;
fabric database override-profile; fabric database override-vrf-profile; fabric database type;
fabricpath mac-learning module; fabricpath multicast aggregate-routes; flowcontrol hardware;
ha-policy dual-sup; ha-policy single-sup; hardware n2232p slow-port-error-disable-time;
hardware n2232tm-e slow-port-error-disable-time;
hardware ucs2204xp slow-port-error-disable-time;
hardware ucs2208xp slow-port-error-disable-time; ingress-mtu; inherit port-profile;
ip arp gratuitous; ip arp timeout; ip directed-broadcast; ip forward; ip igmp host-proxy;
ip igmp query-timeout; ip igmp state-limit; ip igmp suppress; ip load-sharing per-packet;
ip local-proxy-arp; ip local-proxy-arp no-hw-flooding; ip port-unreachable; ip proxy-arp;
ip redirects; ip unnumbered; ip unreachables; ip verify unicast; ipv6 dhcp guard;
ipv6 icmp mld; ipv6 icmp unreachables; ipv6 link-local use-bia; ipv6 mld access-group;
ipv6 mld group-timeout; ipv6 mld immediate-leave; ipv6 mld join-group;
ipv6 mld last-member-query-count; ipv6 mld last-member-query-response-time;
ipv6 mld querier-timeout; ipv6 mld query-interval; ipv6 mld query-max-response-time;
ipv6 mld query-timeout; ipv6 mld report-link-local-groups; ipv6 mld report-policy;
ipv6 mld robustness-variable; ipv6 mld startup-query-count; ipv6 mld startup-query-interval;
ipv6 mld state-limit; ipv6 mld static-oif; ipv6 mld version; ipv6 nd dad;
ipv6 nd dadns-discover; ipv6 nd hop-limit; ipv6 nd mac-extract; ipv6 nd managed-config-flag;
ipv6 nd mtu; ipv6 nd ns-interval; ipv6 nd other-config-flag; ipv6 nd prefix; ipv6 nd ra;
ipv6 nd ra-interval; ipv6 nd ra-lifetime; ipv6 nd raguard; ipv6 nd reachable-time;
ipv6 nd redirects; ipv6 nd retrans-timer; ipv6 nd route; ipv6 nd router-preference;
ipv6 nd suppress-ra; ipv6 redirects; ipv6 snooping; ipv6 snooping attach-policy;
ipv6 unreachables; ipv6 verify unicast; l2protocol tunnel allow-double-tag;
l2protocol tunnel cdp; l2protocol tunnel drop-threshold; l2protocol tunnel lacp;
l2protocol tunnel lldp; l2protocol tunnel shutdown-threshold; l2protocol tunnel stp;
l2protocol tunnel stp-bridge; l2protocol tunnel vtp; limit-resource m4route-mem;
limit-resource m4route-mem maximum; limit-resource m4route-mem minimum;
limit-resource m6route-mem; limit-resource m6route-mem maximum;
limit-resource m6route-mem minimum; limit-resource module-type; limit-resource monitor-session;
limit-resource monitor-session minimum; limit-resource monitor-session-erspan-dst;
limit-resource monitor-session-erspan-dst minimum; limit-resource monitor-session-inband-src;
limit-resource monitor-session-inband-src minimum; limit-resource port-channel;
limit-resource port-channel minimum; limit-resource u4route-mem;
limit-resource u4route-mem maximum; limit-resource u4route-mem minimum;
limit-resource u6route-mem; limit-resource u6route-mem maximum;
limit-resource u6route-mem minimum; limit-resource vlan; limit-resource vlan minimum;
limit-resource vrf; limit-resource vrf minimum; link active-jitter-management; link debounce;
link debounce link-up; link debounce time; link dfe adaptive-tuning; link loopback;
link mac-up timer; link max-bringup timer; link transmit reset-skip; lldp dcbx version;
lldp tlv-set management-address; lldp tlv-set vlan; locator; locators; logging event port;
mac packet-classify; mac-address ipv6-extract; match protocol fcoe; match protocol iscsi;
max-ports; mdix; mdix auto; media-type; medium broadcast; medium p2p; mode tap-aggregation;
mode tap-aggregation vlan; mpls port access-group; mvr-group; mvr-type receiver;
mvr-type source; mvr-vlan; negotiate auto; negotiate auto 25000; parity even; parity none;
parity odd; personality; port-type; power efficient-ethernet auto;
power efficient-ethernet sleep; server protocol ldap; server protocol radius;
server protocol xmpp; shutdown force; shutdown lan; signing level; signing level cisco;
signing level none; signing level unsigned; site-of-origin; snmp trap link-status;
source-address; spanning-tree bridge-domain; spanning-tree lc-issu; speed auto; speed auto 100;
speed auto 2500; speed-group; state enabled; stopbits 1; stopbits 2; storm-control-cpu arp;
storm-control-cpu arp rate; switchback; switchport autostate exclude;
switchport block multicast; switchport block unicast; switchport dot1q ethertype;
switchport host; switchport isolated; switchport mac-learn disable; switchport monitor ingress;
switchport priority extend; switchport trunk allow-multi-tag;
switchport virtual-ethernet-bridge; switchport vlan mapping; switchport voice vlan;
switchto vdc; timestamp egress id; timestamp ingress id; track data; track running-state;
track startup-state; ttag; ttag-marker enable; unidirectional send-only; untagged cos;
vdc combined-hostname; vdc resource template; vdc-all; virtual-service;
virtual-service move name; virtual-service reset force; vlan add; vlan remove;
vp add interface; vp move interface; vp remove interface; vp-group;
"""

COMMANDS = [c.strip() for c in ISSUE_COMMANDS.replace("\n", " ").split(";") if c.strip()]

# Not built, with the reason (also written in the CHANGELOG): they open a shell on a module and
# wait for a person at its keyboard, which no NX-API request can answer; NXray sends no shell.
LEFT_OUT = {
    "attach module": "opens a shell on a module",
    "attach console module": "opens a shell on a module's console",
}

# What stands for a command where the line is written differently from the issue.
ALIASES = {
    "ipv6 icmp unreachables": "ipv6 unreachables",
    "link debounce link-up": "link debounce",
    "ip local-proxy-arp no-hw-flooding": "ip local-proxy-arp",
    # The switch's list writes it ``{ platform | hardware } fabricpath mac-learning module``; the
    # line was already on the page (``fabricpath_learning``, #161).
    "fabricpath mac-learning module": "hardware fabricpath mac-learning module",
}


def _modules() -> Iterable[object]:
    for info in pkgutil.iter_modules(app_package.__path__):
        yield importlib.import_module(f"app.{info.name}")


def _walk(thing: object, seen: set[int], found: list[object]) -> None:
    if id(thing) in seen:
        return
    seen.add(id(thing))
    if isinstance(thing, Setting):
        found.append(thing)
    elif isinstance(thing, Scope):
        found.append(thing)
        for setting in thing.settings:
            _walk(setting, seen, found)
    elif isinstance(thing, list | tuple | set | frozenset):
        for item in thing:
            _walk(item, seen, found)
    elif isinstance(thing, dict):
        for item in thing.values():
            _walk(item, seen, found)
    elif hasattr(thing, "__dataclass_fields__") and not isinstance(thing, type):
        for name in thing.__dataclass_fields__:
            _walk(getattr(thing, name, None), seen, found)


def _spellings(template: str, fields: tuple[Field, ...]) -> set[str]:
    """The lines a template makes, each optional part in and out and each choice written out."""
    by_name = {f.name: f for f in fields}
    optional = re.compile(r"\[([^\[\]]*)\]")
    variants = [template]
    while any("[" in v for v in variants):
        variants = [
            out
            for v in variants
            for out in (
                (optional.sub("", v, count=1), optional.sub(r"\1", v, count=1))
                if "[" in v
                else (v,)
            )
        ]
    lines: set[str] = set()
    for variant in variants:
        names = re.findall(r"\{(\w+)\}", variant)
        options = [
            list(by_name[n].choices) if n in by_name and by_name[n].kind == "choice" else [n]
            for n in names
        ]
        for combo in itertools.islice(itertools.product(*options), 200):
            line = variant
            for name, pick in zip(names, combo, strict=True):
                line = line.replace("{" + name + "}", pick, 1)
            lines.add(" ".join(line.lower().split()))
    return lines


def _sent_lines() -> set[str]:
    found: list[object] = []
    seen: set[int] = set()
    for module in _modules():
        for name, value in list(vars(module).items()):
            if not name.startswith("__"):
                _walk(value, seen, found)
    lines: set[str] = set()
    for thing in found:
        if isinstance(thing, Setting):
            for template in (thing.line, thing.no_line or ""):
                if template:
                    lines |= _spellings(template, thing.fields)
        elif isinstance(thing, Scope):
            for template in (*thing.enter, *(thing.delete or ())):
                lines |= _spellings(template, thing.ident)
    return {line[3:] if line.startswith("no ") else line for line in lines}


def _action_forms() -> set[str]:
    """The forms of the Commands page's actions (the exec commands of that hardware are there)."""
    with gzip.open(ACTIONS_FILE, "rt", encoding="utf-8") as handle:
        return {line.strip().lower() for line in handle}


SENT = _sent_lines() | _action_forms()


def _is_sent(command: str) -> bool:
    words = ALIASES.get(command, command).lower().split()
    return any(line.split()[: len(words)] == words for line in SENT)


def test_the_issue_has_235_commands() -> None:
    assert len(COMMANDS) == 235 == len(set(COMMANDS))


@pytest.mark.parametrize("command", COMMANDS)
def test_every_command_of_the_issue_is_sent_by_a_page_or_left_out_with_a_reason(
    command: str,
) -> None:
    if command in LEFT_OUT:
        assert not _is_sent(command)
        return
    assert _is_sent(command), command


# ---- the places ------------------------------------------------------------------------------

IDENT = {
    "vdc": {"name": "prod"},
    "vdc_template": {"name": "t1"},
    "line_com1": {},
    "fex": {"chassis": "101"},
    "personality": {},
    "vp_group": {"number": "5"},
    "srv6_locator": {"name": "loc1"},
    "srv6_encapsulation": {},
    "virtual_service": {},
    "stp_pseudo_block": {},
}
HEADER = {
    "vdc": "vdc prod id 1",
    "vdc_template": "vdc resource template t1",
    "line_com1": "line com1",
    "fex": "fex 101",
    "personality": "personality",
    "vp_group": "vp-group 5",
    "srv6_encapsulation": "segment-routing",
    "virtual_service": "virtual-service global",
    "stp_pseudo_block": "spanning-tree pseudo-information",
}
SAMPLE = {
    "name": "n1",
    "numlist": "10",
    "ifrange": "Ethernet1/1-4",
    "uri": "bootflash:personality",
    "ipv6": "2001:db8::1",
    "vlans": "10",
    "text": "1-4 5-8",
}
CASES = [(scope, setting) for scope in HARDWARE_SCOPES for setting in scope.settings]


def _values(setting: Setting) -> dict[str, str]:
    values: dict[str, str] = {}
    for f in setting.fields:
        if f.kind == "choice":
            values[f.name] = f.choices[0]
        elif f.kind == "int":
            values[f.name] = str(f.minimum if f.minimum is not None else 1)
        else:
            values[f.name] = SAMPLE[f.kind]
    return values


def _lines(scope: str, setting: str, action: str = "set", **values: str) -> list[str]:
    return list(build_system_settings_change(scope, setting, action, IDENT[scope], values).lines)


def test_every_scope_is_on_the_page_and_the_keys_are_unique() -> None:
    assert {scope.key for scope in HARDWARE_SCOPES} <= {s.key for s in SYSTEM_SETTINGS.scopes}
    keys = [s.key for _scope, s in CASES] + [s.key for s in HARDWARE_SETTINGS]
    assert len(keys) == len(set(keys))
    assert len({s.key for s in SYSTEM_SETTINGS.scopes}) == len(SYSTEM_SETTINGS.scopes)


@pytest.mark.parametrize(("scope", "setting"), CASES, ids=lambda x: getattr(x, "key", x))
def test_every_setting_builds_inside_its_place_and_can_be_removed(scope, setting) -> None:
    lines = _lines(scope.key, setting.key, **_values(setting))
    assert len(lines) == len(scope.enter) + 1
    assert all(line and "{" not in line and "[" not in line for line in lines), lines
    if setting.removable:
        undo = _lines(scope.key, setting.key, "remove", **_values(setting))[-1]
        assert undo.startswith("no "), (setting.key, undo)


@pytest.mark.parametrize(("scope", "setting"), CASES, ids=lambda x: getattr(x, "key", x))
def test_every_setting_reads_back_as_itself(scope, setting) -> None:
    line = _lines(scope.key, setting.key, **_values(setting))[-1]
    if scope.key == "srv6_encapsulation":
        config = f"segment-routing\n  srv6\n  encapsulation\n  {line}\n"
    else:
        config = f"{HEADER[scope.key]}\n  {line}\n"
    places = [p for p in hardware_instances(config) if p.scope == scope.key]
    assert len(places) == 1, config
    assert places[0].ident == IDENT[scope.key]
    assert setting.key in places[0].values, (line, sorted(places[0].values))


@pytest.mark.parametrize("setting", HARDWARE_SETTINGS, ids=lambda s: s.key)
def test_every_flat_line_builds_removes_and_reads_back(setting: Setting) -> None:
    values = _values(setting)
    line = list(build_system_settings_change("system", setting.key, "set", {}, values).lines)[-1]
    assert "{" not in line and "[" not in line
    undo = list(build_system_settings_change("system", setting.key, "remove", {}, values).lines)
    assert undo[-1].startswith("no ")
    assert setting.key in parse_system_config(line + "\n"), line


# ---- the lines -------------------------------------------------------------------------------


def test_resource_limits_have_their_three_forms() -> None:
    assert _lines("vdc", "vdc_limit_vlan", minimum="16", maximum="100") == [
        "vdc prod",
        "limit-resource vlan minimum 16 maximum 100",
    ]
    assert _lines("vdc", "vdc_limit_vlan_equal", minimum="16")[-1] == (
        "limit-resource vlan minimum 16 maximum equal-to-min"
    )
    assert _lines("vdc", "vdc_limit_u4route", maximum="100", minimum="")[-1] == (
        "limit-resource u4route-mem maximum 100"
    )
    assert _lines("vdc", "vdc_limit_u4route", maximum="100", minimum="50")[-1] == (
        "limit-resource u4route-mem minimum 50 maximum 100"
    )
    assert _lines("vdc", "vdc_limit_vlan", "remove")[-1] == "no limit-resource vlan"
    assert _lines("vdc_template", "template_limit_vrf", minimum="2", maximum="9") == [
        "vdc resource template t1",
        "limit-resource vrf minimum 2 maximum 9",
    ]
    with pytest.raises(ValueError, match="more than the maximum"):
        _lines("vdc", "vdc_limit_vlan", minimum="200", maximum="100")
    with pytest.raises(ValueError, match="16 to 4094"):
        _lines("vdc", "vdc_limit_vlan", minimum="2", maximum="100")


def test_a_vdc_takes_ports_a_policy_and_a_boot_order() -> None:
    assert _lines("vdc", "vdc_allocate", interfaces="eth1/1-4, 1/9")[-1] == (
        "allocate interface Ethernet1/1-4,Ethernet1/9"
    )
    assert _lines("vdc", "vdc_allocate_unallocated")[-1] == (
        "allocate interface unallocated-interfaces"
    )
    assert _lines("vdc", "vdc_allocate_shared", interfaces="Ethernet1/5")[-1] == (
        "allocate shared interface Ethernet1/5"
    )
    assert _lines("vdc", "vdc_fcoe_vlans", vlans="100-200", vdcs="")[-1] == (
        "allocate fcoe-vlan-range 100-200"
    )
    assert _lines("vdc", "vdc_fcoe_vlans", vlans="", vdcs="v1")[-1] == (
        "allocate fcoe-vlan-range from vdcs v1"
    )
    assert _lines("vdc", "vdc_ha_policy", single="reload", dual="")[-1] == (
        "ha-policy single-sup reload"
    )
    assert _lines("vdc", "vdc_ha_policy", single="restart", dual="switchover")[-1] == (
        "ha-policy single-sup restart dual-sup switchover"
    )
    assert _lines("vdc", "vdc_boot_order", order="2")[-1] == "boot-order 2"
    assert _lines("vdc", "vdc_allow_feature_set", feature_set="fex")[-1] == "allow feature-set fex"
    assert _lines("vdc", "vdc_module_type", types="f2")[-1] == "limit-resource module-type f2"
    with pytest.raises(ValueError, match="one supervisor"):
        _lines("vdc", "vdc_ha_policy", single="", dual="")
    with pytest.raises(ValueError, match="VDCs to take them from, or both"):
        _lines("vdc", "vdc_fcoe_vlans", vlans="", vdcs="")


@pytest.mark.parametrize("bad", ["Ethernet1/8-2", "vlan10", "Ethernet1/1;x", "1/1-", ""])
def test_an_interface_range_is_checked(bad: str) -> None:
    with pytest.raises(ValueError):
        check_value(Field("p", "Ports", "ifrange"), bad)


def test_a_range_is_written_out_in_full() -> None:
    field = Field("p", "Ports", "ifrange")
    assert check_value(field, "eth1/1-4") == "Ethernet1/1-4"
    assert check_value(field, "Ethernet101/1/1, 1/9-12") == "Ethernet101/1/1,Ethernet1/9-12"


def test_the_serial_port_the_fex_and_personality_lines() -> None:
    assert _lines("line_com1", "com1_stopbits", bits="2") == ["line com1", "stopbits 2"]
    assert _lines("line_com1", "com1_flowcontrol") == ["line com1", "flowcontrol hardware"]
    assert _lines("line_com1", "com1_parity", "remove", parity="odd")[-1] == "no parity odd"
    assert _lines("fex", "fex_slow_port_n2232tm_e", milliseconds="500") == [
        "fex 101",
        "hardware N2232TM-E slow-port-error-disable-time 500",
    ]
    with pytest.raises(ValueError, match="200 to 1000"):
        _lines("fex", "fex_slow_port_n2232p", milliseconds="100")
    with pytest.raises(ValueError, match="100 to 199"):
        build_system_settings_change("fex", "fex_slow_port_n2232p", "set", {"chassis": "99"}, {})
    assert _lines("personality", "personality_data", uri="bootflash:personality")[-1] == (
        "track data bootflash:personality"
    )
    assert _lines("personality", "personality_running")[-1] == "track running-state"
    assert _lines("personality", "personality_binary", uri="bootflash:p")[-1] == (
        "binary-location bootflash:p"
    )


def test_a_vp_group_moves_ports_and_vlans() -> None:
    assert _lines("vp_group", "vp_move", ports="5,10-20", group="7") == [
        "vp-group 5",
        "vp move interface 5,10-20 group 7",
    ]
    assert _lines("vp_group", "vp_vlan_add", vlans="10,20-30")[-1] == "vlan add 10,20-30"
    assert _lines("vp_group", "vp_remove", ports="9")[-1] == "vp remove interface 9"
    made = build_system_settings_change("vp_group", "", "create", {"number": "5"}, {})
    assert made.lines == ("vp-group 5",)
    gone = build_system_settings_change("vp_group", "", "delete", {"number": "5"}, {})
    assert gone.lines == ("no vp-group 5",)


def test_an_srv6_locator_is_made_and_removed_inside_segment_routing() -> None:
    made = build_system_settings_change("srv6_locator", "", "create", {"name": "loc1"}, {})
    assert made.lines == ("segment-routing", "srv6", "locators", "locator loc1")
    gone = build_system_settings_change("srv6_locator", "", "delete", {"name": "loc1"}, {})
    assert gone.lines == ("segment-routing", "srv6", "locators", "no locator loc1")
    assert _lines("srv6_encapsulation", "srv6_source_address", address="2001:db8::1") == [
        "segment-routing",
        "srv6",
        "encapsulation",
        "source-address 2001:db8::1",
    ]
    config = "segment-routing\n  srv6\n  locators\n    locator loc1\n    locator loc2\n"
    assert [p.ident for p in hardware_instances(config) if p.scope == "srv6_locator"] == [
        {"name": "loc1"},
        {"name": "loc2"},
    ]


def test_virtual_service_signing_and_pseudo_information() -> None:
    assert _lines("virtual_service", "signing_level", level="unsigned") == [
        "virtual-service global",
        "signing level unsigned",
    ]
    assert _lines("stp_pseudo_block", "pseudo_bd_root", domains="10-12", priority="4096") == [
        "spanning-tree pseudo-information",
        "bridge-domain 10-12 root priority 4096",
    ]
    assert _lines("stp_pseudo_block", "pseudo_mst_designated", instances="0", priority="0")[-1] == (
        "mst 0 designated priority 0"
    )
    assert _lines("stp_pseudo_block", "pseudo_vlan_root", vlans="10", priority="8192")[-1] == (
        "vlan 10 root priority 8192"
    )


def test_the_global_lines() -> None:
    def line(key: str, **values: str) -> str:
        return list(build_system_settings_change("system", key, "set", {}, values).lines)[-1]

    assert line("downlink_delay", state="enable", seconds="30") == (
        "downlink delay enable timeout 30"
    )
    assert line("downlink_delay", state="disable", seconds="") == "downlink delay disable"
    assert line("fabricpath_aggregate_routes", vlans="") == (
        "fabricpath multicast aggregate-routes"
    )
    assert line("fabricpath_aggregate_routes", vlans="10-20") == (
        "fabricpath multicast aggregate-routes exclude 10-20"
    )
    assert line("ecp_max_retries", retries="3") == "ecp max-retries 3"
    assert line("ecp_mode_lan") == "ecp mode lan"
    assert line("ecp_timer", exponent="12") == "ecp retransmission-timer-exponent 12"
    assert line("chassis_management", name="m1", fabric="2") == (
        "chassis management-instance m1 fabric 2"
    )
    assert line("fabric_override_profile", profile="p1") == "fabric database override-profile p1"
    assert line("fabric_override_vrf_profile", profile="p1") == (
        "fabric database override-vrf-profile p1"
    )
    assert line("vdc_combined_hostname") == "vdc combined-hostname"


def test_the_places_are_read_from_the_configuration() -> None:
    config = (
        "vdc cisco id 1\n  limit-resource vlan minimum 16 maximum 4094\n  boot-order 1\n"
        "vdc combined-hostname\n"
        "line com1\n  stopbits 2\n"
        "fex 101\n  hardware N2232P slow-port-error-disable-time 400\n"
        "vp-group 3\n"
        "vdc resource template t1\n  limit-resource vrf minimum 2 maximum 9\n"
        "virtual-service global\n  signing level cisco\n"
    )
    places = {p.scope: p for p in hardware_instances(config)}
    assert places["vdc"].ident == {"name": "cisco"}
    assert places["vdc"].values["vdc_limit_vlan"] == {"minimum": "16", "maximum": "4094"}
    assert places["vdc"].values["vdc_boot_order"] == {"order": "1"}
    assert places["line_com1"].values["com1_stopbits"] == {"bits": "2"}
    assert places["fex"].ident == {"chassis": "101"}
    assert places["vp_group"].ident == {"number": "3"}  # a group with nothing set is listed
    assert places["vdc_template"].ident == {"name": "t1"}
    assert places["virtual_service"].values["signing_level"] == {"level": "cisco"}
    assert "vdc_combined_hostname" in parse_system_config(config)
    assert {i.scope for i in parse_system_settings(config).instances} >= set(places)
    assert hardware_instances(None) == ()
    assert hardware_instances("personality\n") == ()  # nothing set, not listed


# ---- the interface types of other hardware ------------------------------------------------


def _interface_lines(setting: str, name: str, action: str = "set", **values: str) -> list[str]:
    return list(
        build_interface_settings_change("other", setting, action, {"name": name}, values).lines
    )


def test_another_interface_type_takes_the_lines_the_switch_lists_for_it() -> None:
    assert _interface_lines("inherit_profile", "vethernet1", profile="p1") == [
        "interface vethernet1",
        "inherit port-profile p1",
    ]
    assert _interface_lines("shutdown_force", "Tunnel-te1")[-1] == "shutdown force"
    assert _interface_lines("untagged_cos", "vethernet7", cos="3")[-1] == "untagged cos 3"
    assert _interface_lines("lldp_dcbx", "Gigabitethernet1/1", version="cee")[-1] == (
        "lldp dcbx version cee"
    )
    assert _interface_lines("ip_unnumbered", "Tunnel-te2", interface="Vlan10")[-1] == (
        "ip unnumbered Vlan10"
    )
    scope = next(s for s in INTERFACE_SETTINGS.scopes if s.key == "other")
    assert {s.key for s in scope.settings} == {
        "inherit_profile",
        "shutdown_force",
        "ip_unnumbered",
        "untagged_cos",
        "lldp_dcbx",
        "lldp_mgmt4",
        "lldp_mgmt6",
        "lldp_tlv_vlan",
    }


@pytest.mark.parametrize("bad", ["", "1/2", "vfc;1", "Ethernet 1/1", "x"])
def test_an_interface_type_name_is_checked(bad: str) -> None:
    with pytest.raises(ValueError):
        check_value(Field("name", "Interface", "otherif"), bad)


def test_a_place_of_another_type_is_read_back() -> None:
    config = (
        "interface vfc5\n  inherit port-profile p1\n"
        "interface Ethernet101/1/1\n  untagged cos 2\n"
        "interface Vlan10\n  untagged cos 1\n"
    )
    places = {(p.scope, tuple(p.ident.items())): p for p in interface_places(config)}
    assert places[("other", (("name", "vfc5"),))].values["inherit_profile"] == {"profile": "p1"}
    # A fabric extender's host port is an Ethernet port, not another type.
    assert ("ethernet", (("port", "Ethernet101/1/1"),)) in places


# ---- the rest --------------------------------------------------------------------------------


def test_a_network_qos_class_map_matches_a_protocol() -> None:
    setting = next(s for s in NQ_MAP_MORE if s.key == "match_protocol")
    assert setting.line == "match protocol {protocol}"
    assert next(f for f in setting.fields if f.name == "protocol").choices == ("fcoe", "iscsi")


def test_the_exec_commands_of_that_hardware_are_actions_that_ask_first() -> None:
    from app.show_commands import ACTIONS, step

    for line in (
        "switchto vdc prod",
        "switchback",
        "vdc-all",
        "virtual-service reset force",
        "virtual-service move name svc1 log to bootflash:logs",
        "virtual-service move name svc1 core to bootflash:cores",
    ):
        reached = step(tuple(line.split()), ACTIONS)
        assert reached is not None and reached.complete, line
    assert action_commands.ONE_REQUEST_ONLY in action_commands.warnings(("switchto", "vdc", "p"))
    assert action_commands.ONE_REQUEST_ONLY in action_commands.warnings(("switchback",))
    assert action_commands.RESETS_SERVICES in action_commands.warnings(
        ("virtual-service", "reset", "force")
    )
    assert not action_commands.warnings(("virtual-service", "move", "name", "a", "log"))
    for shell in ("attach module 1", "attach console module 1"):
        assert step(tuple(shell.split()), ACTIONS) is None


@pytest.fixture
def switch(logged_in: TestClient) -> FakeSwitch:
    return set_up(logged_in)


def test_the_pages_show_the_new_places(
    logged_in: TestClient, switch: FakeSwitch, settings: Settings
) -> None:
    enable(logged_in, settings, switch, "broad")
    system = text(logged_in.get("/system-settings").text)
    for heading in (
        "Virtual device context (VDC)",
        "VDC resource template",
        "Fabric extender (FEX)",
        "VP group",
        "SRv6 locator",
        "Other Nexus hardware",
        "Delay before the ports to a fabric extender come up",
    ):
        assert heading in system, heading
    interfaces = text(logged_in.get("/interface-settings").text)
    assert "Other interface type" in interfaces


def test_a_line_the_switch_refuses_is_shown_with_its_reason(
    logged_in: TestClient, switch: FakeSwitch, settings: Settings
) -> None:
    enable(logged_in, settings, switch, "broad")
    data = {
        "csrf": csrf(logged_in),
        "scope": "vdc",
        "id_name": "prod",
        "setting": "vdc_boot_order",
        "action": "set",
        "v_order": "2",
        "confirm": "yes",
    }
    shown = text(logged_in.post("/system-settings/change", data=data).text)
    assert "The switch refused" in shown


def test_another_interface_type_is_picked_by_name_and_its_lines_are_sent(
    logged_in: TestClient, switch: FakeSwitch, settings: Settings
) -> None:
    enable(logged_in, settings, switch, "broad")
    picked = text(logged_in.get("/interface-settings?scope=other&id_name=vfc5").text)
    assert "Other interface type" in picked and "vfc5" in picked
    assert "Inherit a port profile" in picked or "port profile" in picked
    data = {
        "csrf": csrf(logged_in),
        "scope": "other",
        "id_name": "vfc5",
        "setting": "shutdown_force",
        "action": "set",
        "confirm": "yes",
    }
    shown = text(logged_in.post("/interface-settings/change", data=data).text)
    assert "The switch refused" in shown  # the fake switch has no such interface
    bad = {**data, "id_name": "vfc5; reload"}
    refused = text(logged_in.post("/interface-settings/change", data=bad).text)
    assert "Not changed" in refused
    assert not any("reload" in " ".join(r) for r in switch.requests)
