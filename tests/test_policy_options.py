"""Route-map, ACL, time-range, QoS and CoPP options (#167): the lines the pages now send, that
every command of the issue is covered, and the control-plane changes end to end."""

from __future__ import annotations

import itertools
import re

import pytest
from fastapi.testclient import TestClient

from app.acls import ACLS, build_acl_change, parse_acl_config
from app.config import Settings
from app.copp import COPP, build_copp_change, parse_places
from app.dhcp_security import ARP_ACL, build_dhcp_change, parse_dhcp_config
from app.protocols import Field, Protocol, Scope, Setting, build_change
from app.protocols_policy import POLICY
from app.qos import QOS, build_qos_change, parse_qos
from app.system_settings import SYSTEM_SETTINGS
from tests.fake_switch import FakeSwitch
from tests.stage_d_helpers import config_requests, csrf, enable, set_up, text

# The 177 commands issue #167 lists, as the issue writes them.
ISSUE_COMMANDS = """
absolute end; afd queue-desired; bandwidth percent; bandwidth xxx; burst-detect enable;
burst-detect rise-threshold; capture session; class __inline__; class __inline__ type;
class class-default; class type psp; class type qos; congestion-control dctcp ecn-threshold;
congestion-control ecn; congestion-control random-detect ecn;
congestion-control random-detect minimum-threshold; congestion-control random-detect threshold;
congestion-control tail-drop; congestion-control tail-drop threshold; default copy;
default ignore; dpp set-qos-group; extension-header; fragments; ignore routable;
logging drop threshold; match any; match as-number; match as-number as-path-list;
match class-map; match discard-class; match eth-dest; match eth-src; match eth-type;
match evpn route-type; match exception glean; match exception ip; match exception ipv6;
match exception mtu-failure; match exception multicast; match exception mvpn;
match exception nat-flow; match exception sflow; match exception ttl-failure;
match extcommunity; match icmpv6-code; match icmpv6-type; match input-interface;
match ip multicast; match ip roce; match ip route-source; match ip-dst-addr; match ip-protocol;
match ip-src-addr; match ip-tos; match ipv4-dscp; match ipv6 multicast;
match ipv6 route-source; match ipv6-dscp; match ipv6-dst-addr; match ipv6-flowlabel;
match ipv6-protocol; match ipv6-src-addr; match mac-list; match mpls experimental;
match not any; match not class-map; match not cos; match not discard-class; match not dscp;
match not eth-dest; match not eth-src; match not eth-type; match not icmpv6-code;
match not icmpv6-type; match not input-interface; match not ip; match not ip-dst-addr;
match not ip-protocol; match not ip-src-addr; match not ip-tos; match not ipv4-dscp;
match not ipv6-dscp; match not ipv6-dst-addr; match not ipv6-flowlabel;
match not ipv6-protocol; match not ipv6-src-addr; match not mpls; match not packet;
match not precedence; match not protocol; match not qos-group; match not tcp-dst-port;
match not tcp-src-port; match not udp-dst-port; match not udp-src-port; match not vlan;
match ospf-area; match packet length; match protocol arp; match protocol mpls; match redirect;
match source-protocol; match tcp-dst-port; match tcp-src-port; match udp-dst-port;
match udp-src-port; match vlan; pause buffer-size; pause no-drop; pause priority-group;
pause receive; periodic friday; periodic monday; periodic monday tuesday; periodic saturday;
periodic sunday; periodic thursday; periodic tuesday; periodic wednesday; police pps;
queue-limit cos; queue-limit dynamic; queue-limit percent; random-detect cos;
random-detect cos-based aggregate; random-detect ecn; random-detect minimum-threshold;
random-detect non-ecn minimum-threshold; random-detect threshold burst-optimized;
random-detect threshold mesh-optimized; scale-factor; service-policy input;
service-policy-dynamic input; set action-decrement-ttl; set action-drop-pkt;
set action-strip-vlan; set as-path tag; set comm-list; set copy-action; set dampening;
set discard-class; set discard-class discard-class; set divert-action; set dlb-disable;
set eth-dest-mac-addr; set eth-src-mac-addr; set evpn gateway-ip; set extcomm-list;
set extcommunity 4byteas-generic; set extcommunity color; set extcommunity cost;
set extcommunity evpn; set extcommunity rt; set forward-normal; set forwarding-address;
set goto-pmap; set ip address; set ip-tos; set ipv6 address; set ipv6 default;
set ipv6 precedence; set load-sharing per-packet; set mpls experimental;
set mpls-exp-topmost cos; set mpls-exp-topmost dscp; set mpls-exp-topmost mpls-exp-topmost;
set nssa-only; set out-interface; set path-selection all; set path-selection backup;
set path-selection best2; set path-selection multipaths; shape kbps; shape pps; telemetry_path;
telemetry_queue
"""

COMMANDS = [c.strip() for c in ISSUE_COMMANDS.replace("\n", " ").split(";") if c.strip()]

# The commands written inside an ACL entry, after its addresses, are found anywhere in the line.
ENTRY_OPTIONS = {"telemetry_path", "telemetry_queue"}

# The commands the switch lists twice, or under another spelling, and the line that stands for
# them here. ``class type qos NAME`` and ``class NAME`` are the same command to the switch (the
# policy-map class the QoS page already made), ``bandwidth xxx`` is a rate with a unit.
ALIASES = {
    "class type qos": "class",
    "class class-default": "class",
    "bandwidth xxx": "bandwidth",
}

# ---- every command is here ---------------------------------------------------------------

_OPTIONAL = re.compile(r"\[([^\[\]]*)\]")
_BLANK = re.compile(r"\{([a-z_0-9]+)\}")


def _expansions(template: str, fields: dict[str, Field]) -> set[str]:
    """Every way ``template`` can read, lower-cased: its optional parts left out and put in,
    each choice of a choice field, a tick box as its word."""
    found: set[str] = set()
    for keep in (False, True):
        line = _OPTIONAL.sub(lambda m, keep=keep: m.group(1) if keep else "", template)
        names = _BLANK.findall(line)
        options = [
            fields[n].choices if n in fields and fields[n].kind in ("choice", "flag") else ("x",)
            for n in names
        ]
        for combo in itertools.product(*options):
            values = dict(zip(names, combo, strict=True))
            filled = _BLANK.sub(lambda m, values=values: values[m.group(1)], line)
            found.add(" ".join(filled.lower().split()))
    return found


def _pages() -> list[tuple[str, Scope]]:
    scopes = [("acls", s) for s in ACLS.scopes] + [("arp acl", ARP_ACL)]
    scopes += [("time range", s) for s in SYSTEM_SETTINGS.scopes if s.key == "time_range"]
    scopes += [("route-map", s) for s in POLICY.scopes if s.key == "route_map_entry"]
    scopes += [("qos", s) for s in QOS.scopes] + [("copp", s) for s in COPP.scopes]
    return scopes


def _lines() -> set[str]:
    found: set[str] = set()
    for _page, scope in _pages():
        idents = {f.name: f for f in scope.ident}
        for template in scope.enter:
            found |= _expansions(template, idents)
        for setting in scope.settings:
            found |= _expansions(setting.line, {f.name: f for f in setting.fields})
    return found


LINES = _lines()


@pytest.mark.parametrize("command", COMMANDS)
def test_every_command_of_the_issue_is_here(command: str) -> None:
    wanted = ALIASES.get(command, command).lower().split()
    for line in LINES:
        words = line.split()
        if words[: len(wanted)] == wanted or (command in ENTRY_OPTIONS and command in words):
            return
    pytest.fail(f"no page sends {command!r}")


def test_the_issue_has_177_commands() -> None:
    assert len(COMMANDS) == 177 and len(set(COMMANDS)) == 177


# ---- the lines ----------------------------------------------------------------------------

ENTRY = {"name": "rm", "action": "permit", "seq": "10"}
ACL = {"name": "web"}


def _acl(scope: str, setting: str, ident: dict[str, str], verb: str = "set", **values: str):
    return build_acl_change(scope, setting, verb, ident, values)


def _qos(scope: str, setting: str, ident: dict[str, str], verb: str = "set", **values: str):
    return build_qos_change(scope, setting, verb, ident, values)


def _copp(scope: str, setting: str, ident: dict[str, str], verb: str = "set", **values: str):
    return build_copp_change(scope, setting, verb, ident, values)


def _time(setting: str, action: str = "set", **values: str):
    return build_change(SYSTEM_SETTINGS, "time_range", setting, action, {"name": "work"}, values)


def test_an_acl_entry_takes_its_options_after_the_addresses() -> None:
    change = _acl(
        "ipv4_acl",
        "entry",
        ACL,
        seq="10",
        action="permit",
        protocol="ip",
        source="any",
        destination="any",
        fragments="on",
        telemetry_queue="on",
        telemetry_path="on",
        capture="5",
    )
    assert change.lines == (
        "ip access-list web",
        "10 permit ip any any fragments telemetry_queue telemetry_path capture session 5",
    )
    plain = _acl(
        "ipv4_acl",
        "entry",
        ACL,
        seq="20",
        action="deny",
        protocol="ip",
        source="any",
        destination="any",
        log="on",
    )
    assert plain.lines[-1] == "20 deny ip any any log"


def test_an_ipv6_entry_takes_the_same_options() -> None:
    change = _acl(
        "ipv6_acl",
        "entry",
        ACL,
        seq="10",
        action="deny",
        protocol="ipv6",
        source="any",
        destination="any",
        fragments="on",
        capture="48",
    )
    assert change.lines[-1] == "10 deny ipv6 any any fragments capture session 48"


@pytest.mark.parametrize(
    ("scope", "setting", "values", "line", "removal"),
    [
        ("ipv4_acl", "capture", {"session": "7"}, "capture session 7", "no capture session 7"),
        (
            "ipv4_acl",
            "fragments",
            {"mode": "deny-all"},
            "fragments deny-all",
            "no fragments deny-all",
        ),
        (
            "ipv6_acl",
            "fragments",
            {"mode": "permit-all"},
            "fragments permit-all",
            "no fragments permit-all",
        ),
        (
            "ipv6_acl",
            "extension_header",
            {"mode": "deny-all"},
            "extension-header deny-all",
            "no extension-header deny-all",
        ),
        ("ipv4_acl", "ignore_routable", {}, "ignore routable", "no ignore routable"),
        ("ipv6_acl", "ignore_routable", {}, "ignore routable", "no ignore routable"),
    ],
)
def test_the_acl_level_options_set_and_remove(
    scope: str, setting: str, values: dict[str, str], line: str, removal: str
) -> None:
    header = "ip access-list web" if scope == "ipv4_acl" else "ipv6 access-list web"
    assert _acl(scope, setting, ACL, **values).lines == (header, line)
    assert _acl(scope, setting, ACL, verb="remove", **values).lines == (header, removal)


def test_extension_headers_are_an_ipv6_option_only() -> None:
    with pytest.raises(ValueError, match="no setting"):
        _acl("ipv4_acl", "extension_header", ACL, mode="deny-all")


def test_a_capture_session_is_one_to_forty_eight() -> None:
    for bad in ("0", "49"):
        with pytest.raises(ValueError):
            _acl("ipv4_acl", "capture", ACL, session=bad)


def test_an_arp_acl_can_capture() -> None:
    change = build_dhcp_change("arp_acl", "capture", "set", {"name": "hosts"}, {"session": "9"})
    assert change.lines == ("arp access-list hosts", "capture session 9")


def test_a_time_range_takes_chosen_days() -> None:
    change = _time("periodic_days", monday="on", wednesday="on", start="08:00", end="17:00")
    assert change.lines == ("time-range work", "periodic Monday Wednesday 08:00 to 17:00")
    removed = _time(
        "periodic_days", "remove", monday="on", wednesday="on", start="08:00", end="17:00"
    )
    assert removed.lines[-1] == "no periodic Monday Wednesday 08:00 to 17:00"
    with pytest.raises(ValueError, match="at least one day"):
        _time("periodic_days", start="08:00", end="17:00")


def test_a_time_range_runs_from_one_day_to_another() -> None:
    change = _time(
        "periodic_span", start_day="Friday", start="18:00", end_day="Monday", end="06:00"
    )
    assert change.lines[-1] == "periodic Friday 18:00 to Monday 06:00"


def test_a_time_range_has_start_and_end_dates() -> None:
    start = _time("absolute_start", time="08:00", day="1", month="January", year="2027")
    assert start.lines[-1] == "absolute start 08:00 1 January 2027"
    end = _time("absolute_end", time="17:30", day="31", month="December", year="2027")
    assert end.lines[-1] == "absolute end 17:30 31 December 2027"
    both = _time(
        "absolute_range",
        start_time="08:00",
        start_day="1",
        start_month="January",
        start_year="2027",
        end_time="17:30",
        end_day="31",
        end_month="December",
        end_year="2027",
    )
    assert both.lines[-1] == ("absolute start 08:00 1 January 2027 end 17:30 31 December 2027")
    with pytest.raises(ValueError):
        _time("absolute_end", time="17:30", day="32", month="December", year="2027")


def _route(setting: str, action: str = "set", **values: str):
    return build_change(POLICY, "route_map_entry", setting, action, ENTRY, values)


def test_route_map_matches_that_need_a_combination_are_checked() -> None:
    with pytest.raises(ValueError, match="route type"):
        _route("match_evpn_route_type")
    with pytest.raises(ValueError, match="rendezvous point, group"):
        _route("match_ip_multicast")
    with pytest.raises(ValueError, match="needs a rendezvous point"):
        _route("match_ip_multicast", rp_type="ASM", source="192.0.2.0/24")
    with pytest.raises(ValueError, match="both"):
        _route("match_ip_multicast", group_from="239.1.1.1")
    with pytest.raises(ValueError, match="not both"):
        _route(
            "match_ip_multicast",
            group="239.0.0.0/8",
            group_from="239.1.1.1",
            group_to="239.1.1.9",
        )
    with pytest.raises(ValueError, match="AS numbers"):
        _route("match_as_number", as_numbers="65001;65002")
    assert _route("match_as_number", as_numbers="65001, 65010-65020").lines[-1] == (
        "match as-number 65001,65010-65020"
    )


def test_route_map_sets_that_need_a_combination_are_checked() -> None:
    with pytest.raises(ValueError, match="community or additive"):
        _route("set_extcomm_4byte")
    with pytest.raises(ValueError, match="two numbers"):
        _route("set_extcomm_4byte", transitive="abc")
    assert _route("set_extcomm_4byte", transitive="65551:100", additive="on").lines[-1] == (
        "set extcommunity 4byteas-generic transitive 65551:100 additive"
    )
    with pytest.raises(ValueError, match="route target or additive"):
        _route("set_extcomm_rt")
    with pytest.raises(ValueError, match="route target"):
        _route("set_extcomm_rt", rt_1="nope")
    assert _route("set_extcomm_rt", additive="on").lines[-1] == "set extcommunity rt additive"
    with pytest.raises(ValueError, match="next-hop address"):
        _route("set_ipv6_default_next_hop", verify="on")
    with pytest.raises(ValueError, match="verify-availability"):
        _route("set_ipv6_default_next_hop", address="2001:db8::1", track="3")
    with pytest.raises(ValueError, match="next-hop address, or tick"):
        _route("set_ipv6_default_next_hop")
    assert _route(
        "set_ipv6_default_next_hop",
        verify="on",
        address="2001:db8::1",
        track="3",
        load_share="on",
    ).lines[-1] == ("set ipv6 default next-hop verify-availability 2001:db8::1 track 3 load-share")


def test_a_multicast_match_with_everything() -> None:
    line = _route(
        "match_ip_multicast",
        rp="192.0.2.1/32",
        rp_type="Bidir",
        group_from="239.1.1.1",
        group_to="239.1.1.9",
        source="198.51.100.0/24",
    ).lines[-1]
    assert line == (
        "match ip multicast rp 192.0.2.1/32 rp-type Bidir group-range 239.1.1.1 to 239.1.1.9 "
        "source 198.51.100.0/24"
    )


@pytest.mark.parametrize(
    ("scope", "ident", "setting", "values", "line"),
    [
        (
            "cmap",
            {"cmap": "web", "mode": "match-any"},
            "match_not_cos",
            {"values": "3"},
            "match not cos 3",
        ),
        (
            "cmap",
            {"cmap": "web", "mode": "match-any"},
            "match_packet_length",
            {"values": "64-128"},
            "match packet length 64-128",
        ),
        (
            "cmap",
            {"cmap": "web", "mode": "match-any"},
            "match_not_ip_roce",
            {"ports": "4791"},
            "match not ip roce 4791",
        ),
        (
            "cmap",
            {"cmap": "web", "mode": "match-any"},
            "match_protocol",
            {"protocol": "lldp"},
            "match protocol lldp",
        ),
        (
            "cmap",
            {"cmap": "web", "mode": "match-any"},
            "match_not_rtp",
            {"ports": "16384-32767"},
            "match not ip rtp 16384-32767",
        ),
        (
            "cmap",
            {"cmap": "web", "mode": "match-any"},
            "match_mpls_exp",
            {"values": "5"},
            "match mpls experimental topmost 5",
        ),
        ("nqmap", {"nqmap": "g3"}, "match_not_group", {"groups": "3"}, "match not qos-group 3"),
        (
            "qcmap",
            {"qcmap": "q"},
            "match_class_map",
            {"class_map": "other"},
            "match class-map other",
        ),
        ("pclass", {"policy": "p", "class": "c"}, "police_pps", {"pps": "5000"}, "police pps 5000"),
        (
            "pclass",
            {"policy": "p", "class": "c"},
            "dpp_set_qos_group",
            {"group": "4"},
            "dpp set-qos-group 4",
        ),
        (
            "pclass",
            {"policy": "p", "class": "c"},
            "set_discard_class_copy",
            {"table": "t1"},
            "set discard-class discard-class table t1",
        ),
        (
            "pclass",
            {"policy": "p", "class": "c"},
            "set_mpls_exp",
            {"where": "imposition", "exp": "4"},
            "set mpls experimental imposition 4",
        ),
        (
            "pclass",
            {"policy": "p", "class": "c"},
            "set_out_interface",
            {"interface": "Ethernet1/5"},
            "set out-interface Ethernet1/5",
        ),
        ("pclass", {"policy": "p", "class": "c"}, "set_action_drop_pkt", {}, "set action-drop-pkt"),
        (
            "qclass",
            {"qpolicy": "q", "qclass": "c-out-8q-q3"},
            "queue_limit_cos",
            {"cos": "3", "size": "100", "unit": "us"},
            "queue-limit cos 3 100 us",
        ),
        (
            "qclass",
            {"qpolicy": "q", "qclass": "c-out-8q-q3"},
            "shape_kbps",
            {"rate": "1000", "minimum": "100"},
            "shape kbps 1000 min 100",
        ),
        (
            "qclass",
            {"qpolicy": "q", "qclass": "c-out-8q-q3"},
            "congestion_random_detect",
            {
                "min": "10",
                "min_unit": "kbytes",
                "max": "50",
                "max_unit": "kbytes",
                "probability": "20",
                "ecn": "on",
            },
            "congestion-control random-detect minimum-threshold 10 kbytes maximum-threshold 50 "
            "kbytes drop-probability 20 ecn",
        ),
        (
            "qclass",
            {"qpolicy": "q", "qclass": "c-out-8q-q3"},
            "random_detect_threshold",
            {"profile": "burst-optimized", "ecn": "on"},
            "random-detect threshold burst-optimized ecn",
        ),
        (
            "qclass",
            {"qpolicy": "q", "qclass": "c-out-8q-q3"},
            "logging_drop_threshold",
            {"bytes": "9000", "level": "4"},
            "logging drop threshold 9000 level 4",
        ),
        (
            "nqclass",
            {"nqpolicy": "n", "nqclass": "c"},
            "pause_buffer",
            {"size": "100000", "pause": "50000", "resume": "40000", "cos": "3", "receive": "on"},
            "pause buffer-size 100000 pause-threshold 50000 resume-threshold 40000 pfc-cos 3 "
            "receive",
        ),
        (
            "nqclass",
            {"nqpolicy": "n", "nqclass": "c"},
            "pause_priority_group",
            {"group": "2"},
            "pause priority-group 2",
        ),
        (
            "table_map",
            {"table": "t1"},
            "map_from",
            {"source": "8,10-12", "target": "16"},
            "from 8,10-12 to 16",
        ),
        ("table_map", {"table": "t1"}, "map_default_copy", {}, "default copy"),
        ("table_map", {"table": "t1"}, "map_default_ignore", {}, "default ignore"),
    ],
)
def test_the_qos_lines(
    scope: str, ident: dict[str, str], setting: str, values: dict[str, str], line: str
) -> None:
    assert _qos(scope, setting, ident, **values).lines[-1] == line


def test_a_class_of_another_kind_enters_by_its_kind() -> None:
    ident = {"policy": "p", "kind": "__inline__ type psp", "oclass": "web"}
    made = _qos("pclass_other", "", ident, verb="create")
    assert made.lines == ("policy-map type qos p", "class __inline__ type psp web")
    deleted = _qos("pclass_other", "", ident, verb="delete")
    assert deleted.lines == ("policy-map type qos p", "no class __inline__ type psp web")
    match = _qos("pclass_other", "match_not_ip_src", ident, address="192.0.2.0", mask="0.0.0.255")
    assert match.lines[-1] == "match not ip-src-addr 192.0.2.0 0.0.0.255"
    mac = _qos("pclass_other", "match_eth_dest", ident, mac="0200.0000.0001", mask="0000.0000.0000")
    assert mac.lines[-1] == "match eth-dest 0200.0000.0001 0000.0000.0000"
    assert _qos("pclass_other", "match_not_any", ident).lines[-1] == "match not any"
    with pytest.raises(ValueError):
        _qos("pclass_other", "", {**ident, "kind": "type qos"}, verb="create")


def test_a_queuing_class_map_and_a_table_map_are_made_by_name() -> None:
    assert _qos("qcmap", "", {"qcmap": "q1"}, verb="create").lines == (
        "class-map type queuing match-any q1",
    )
    assert _qos("table_map", "", {"table": "t1"}, verb="delete").lines == ("no table-map t1",)


def test_the_copp_lines() -> None:
    assert _copp("control_plane", "service_policy", {}, policy="mine").lines == (
        "control-plane",
        "service-policy input mine",
    )
    assert _copp("control_plane", "scale_factor", {}, factor="0.5", module="1").lines == (
        "control-plane",
        "scale-factor 0.5 module 1",
    )
    assert _copp("control_plane_dynamic", "service_policy_dynamic", {}, policy="mine").lines == (
        "control-plane dynamic",
        "service-policy-dynamic input mine",
    )
    cmap = {"cmap": "web", "mode": "match-all"}
    assert _copp("copp_cmap", "", cmap, verb="create").lines == (
        "class-map type control-plane match-all web",
    )
    assert _copp("copp_cmap", "match_exception", cmap, exception="multicast dest-miss").lines == (
        "class-map type control-plane match-all web",
        "match exception multicast dest-miss",
    )
    assert _copp("copp_cmap", "match_protocol", cmap, protocol="mpls router-alert").lines[-1] == (
        "match protocol mpls router-alert"
    )
    assert _copp("copp_cmap", "match_redirect", cmap, kind="arp-inspect").lines[-1] == (
        "match redirect arp-inspect"
    )
    assert _copp("copp_policy", "", {"policy": "mine"}, verb="create").lines == (
        "policy-map type control-plane mine",
    )
    where = {"policy": "mine", "class": "web"}
    assert _copp(
        "copp_pclass", "police", where, rate="1000", unit="pps", burst="64", burst_unit="packets"
    ).lines == (
        "policy-map type control-plane mine",
        "class web",
        "police cir 1000 pps bc 64 packets conform transmit violate drop",
    )
    assert _copp("copp_pclass", "set_cos", where, cos="5").lines[-1] == "set cos 5"


# ---- every new setting builds ---------------------------------------------------------------

_SAMPLE = {
    "int": lambda f: str(f.minimum if f.minimum is not None else 1),
    "decimal": lambda f: "0.5",
    "numlist": lambda f: str(f.minimum if f.minimum is not None else 1),
    "name": lambda f: "n1",
    "text": lambda f: "t1",
    "mac": lambda f: "0200.0000.0001",
    "anymac": lambda f: "0200.0000.0001",
    "ipv4": lambda f: "192.0.2.1",
    "maddr4": lambda f: "239.1.1.1",
    "maddr6": lambda f: "ff1e::1",
    "ipv6": lambda f: "2001:db8::1",
    "ip": lambda f: "192.0.2.1",
    "prefix4": lambda f: "192.0.2.0/24",
    "prefix6": lambda f: "2001:db8::/32",
    "ethport": lambda f: "Ethernet1/5",
    "hhmm": lambda f: "08:00",
    "choice": lambda f: f.choices[0],
    "flag": lambda f: "on",
}
# Settings whose fields only fit together in certain ways.
_SAMPLE_FIXES = {
    "match_as_number": {"as_numbers": "65001"},
    "match_ip_multicast": {"group": "", "group_from": "", "group_to": ""},
    "match_ipv6_multicast": {"group": "", "group_from": "", "group_to": ""},
    "set_extcomm_4byte": {"transitive": "65551:100", "non_transitive": "65551:200"},
    "set_extcomm_rt": {"rt_1": "65001:100", "rt_2": "65001:200"},
    "periodic_days": {"day": ""},
    "absolute_start": {"time": "08:00"},
}


def _sample(setting: Setting) -> dict[str, str]:
    fixes = _SAMPLE_FIXES.get(setting.key, {})
    return {f.name: fixes.get(f.name, _SAMPLE[f.kind](f)) for f in setting.fields}


def _new_settings() -> list[tuple[str, str, Setting]]:
    """(page, scope, setting) of every setting this change added."""
    from app.copp import SCOPES as COPP_SCOPES
    from app.policy_route_map import MORE_ENTRY_SETTINGS
    from app.qos_more import (
        CLASS_MAP_MORE,
        NETWORK_QOS_CLASS_MORE,
        NQ_MAP_MORE,
        OTHER_CLASS,
        POLICY_CLASS_MORE,
        QUEUING_CLASS_MORE,
        QUEUING_MAP,
        TABLE_MAP,
    )

    found: list[tuple[str, str, Setting]] = []
    found += [("route-map", "route_map_entry", s) for s in MORE_ENTRY_SETTINGS]
    for scope, settings in (
        ("cmap", CLASS_MAP_MORE),
        ("nqmap", NQ_MAP_MORE),
        ("pclass", POLICY_CLASS_MORE),
        ("qclass", QUEUING_CLASS_MORE),
        ("nqclass", NETWORK_QOS_CLASS_MORE),
        ("qcmap", QUEUING_MAP.settings),
        ("pclass_other", OTHER_CLASS.settings),
        ("table_map", TABLE_MAP.settings),
    ):
        found += [("qos", scope, s) for s in settings]
    found += [("copp", s.key, x) for s in COPP_SCOPES for x in s.settings]
    return found


def _scope_ident(page: str, scope_key: str) -> dict[str, str]:
    protocol: Protocol = {"route-map": POLICY, "qos": QOS, "copp": COPP}[page]
    scope = protocol.scope(scope_key)
    assert scope is not None
    return {f.name: _SAMPLE[f.kind](f) for f in scope.ident}


@pytest.mark.parametrize(
    ("page", "scope", "setting"),
    _new_settings(),
    ids=[f"{page}:{scope}:{s.key}" for page, scope, s in _new_settings()],
)
def test_every_new_setting_builds_and_removes(page: str, scope: str, setting: Setting) -> None:
    protocol: Protocol = {"route-map": POLICY, "qos": QOS, "copp": COPP}[page]
    ident = _scope_ident(page, scope)
    values = _sample(setting)
    made = build_change(protocol, scope, setting.key, "set", ident, values)
    line = made.lines[-1]
    assert "{" not in line and "[" not in line and "None" not in line, line
    first = setting.line.split("{")[0].split("[")[0].split()[0]
    assert line.startswith(first), (line, setting.line)
    if setting.removable:
        removed = build_change(protocol, scope, setting.key, "remove", ident, values)
        assert removed.lines[-1].startswith("no "), removed.lines


# ---- reading what is set --------------------------------------------------------------------

BRIEF: dict = {}


def test_acl_options_are_read_back() -> None:
    from app.acls import parse_acls

    config = (
        "ip access-list web\n"
        "  statistics per-entry\n"
        "  capture session 3\n"
        "  fragments deny-all\n"
        "  ignore routable\n"
        "  10 permit ip any any\n"
        "ipv6 access-list v6\n"
        "  extension-header permit-all\n"
        "  10 permit ipv6 any any\n"
    )
    assert parse_acl_config(config).options[("ipv4", "web")] == [
        "capture session 3",
        "fragments deny-all",
        "ignore routable",
    ]
    view = parse_acls([BRIEF], config)
    web = next(i for i in view.of("ipv4_acl") if i.ident["name"] == "web")
    assert web.values["capture"] == {"session": "3"}
    assert web.values["fragments"] == {"mode": "deny-all"}
    assert "ignore_routable" in web.values and "statistics" in web.values
    assert ("Capture session", "3") in web.facts
    v6 = next(i for i in view.of("ipv6_acl") if i.ident["name"] == "v6")
    assert v6.values["extension_header"] == {"mode": "permit-all"}


def test_an_arp_acl_capture_is_read_back() -> None:
    config = (
        "arp access-list hosts\n  10 permit ip 192.0.2.1 mac 0200.0000.0001\n  capture session 4\n"
    )
    found = parse_dhcp_config(config)
    assert found.arp_options["hosts"] == ["capture session 4"]
    assert found.arp_acls["hosts"] == ["10 permit ip 192.0.2.1 mac 0200.0000.0001"]


def test_the_copp_places_are_read_back() -> None:
    config = (
        "control-plane\n"
        "  service-policy input mine\n"
        "  scale-factor 0.5 module 1\n"
        "class-map type control-plane match-any web\n"
        "  match protocol arp\n"
        "  match exception glean\n"
        "class-map type control-plane match-any copp-system-p-class-own\n"
        "  match protocol arp\n"
        "policy-map type control-plane mine\n"
        "  class web\n"
        "    police cir 1000 pps bc 64 packets conform transmit violate drop\n"
        "    set cos 5\n"
        "  class class-default\n"
        "    police cir 100 kbps conform transmit violate drop\n"
    )
    places = {(i.scope, tuple(sorted(i.ident.items()))): i for i in parse_places(config)}
    plane = places[("control_plane", ())]
    assert plane.values["service_policy"] == {"policy": "mine"}
    assert plane.values["scale_factor"] == {"factor": "0.5", "module": "1"}
    web = places[("copp_cmap", (("cmap", "web"), ("mode", "match-any")))]
    assert web.values["match_protocol"] == {"protocol": "arp"}
    assert web.values["match_exception"] == {"exception": "glean"}
    assert not any(key[1] and ("cmap", "copp-system-p-class-own") in key[1] for key in places)
    mine = places[("copp_policy", (("policy", "mine"),))]
    assert dict(mine.facts)["Classes"] == "web, class-default"
    web_class = places[("copp_pclass", (("class", "web"), ("policy", "mine")))]
    assert web_class.values["set_cos"] == {"cos": "5"}
    assert web_class.values["police"]["unit"] == "pps"
    assert parse_places(None) == []


def test_queuing_class_maps_and_table_maps_are_read_back() -> None:
    config = (
        "class-map type queuing match-any q1\n  match qos-group 3\ntable-map t1\n  default copy\n"
    )
    view = parse_qos([{}] * 7, None, config)
    assert [i.title for i in view.of("qcmap")] == ["Queuing class-map q1"]
    assert [i.title for i in view.of("table_map")] == ["Table-map t1"]


# ---- the control-plane page, end to end ---------------------------------------------------------


@pytest.fixture
def switch(logged_in: TestClient) -> FakeSwitch:
    return set_up(logged_in)


@pytest.fixture
def enabled(logged_in: TestClient, switch: FakeSwitch, settings: Settings) -> FakeSwitch:
    return enable(logged_in, settings, switch, "broad")


def _change(client: TestClient, confirm: bool = True, **fields: str):
    data = {"csrf": csrf(client), **fields}
    if confirm:
        data["confirm"] = "yes"
    return client.post("/copp/change", data=data)


def test_copp_changes_are_off_in_the_limited_role(
    logged_in: TestClient, switch: FakeSwitch, settings: Settings
) -> None:
    enable(logged_in, settings, switch, "limited")
    assert "Control-plane policing changes are off" in text(logged_in.get("/copp").text)
    refused = _change(logged_in, scope="copp_policy", action="create", id_policy="mine")
    assert refused.status_code == 400
    assert config_requests(switch) == []


def test_the_page_offers_the_control_plane_settings(
    logged_in: TestClient, enabled: FakeSwitch
) -> None:
    page = logged_in.get("/copp").text
    for setting in ("service_policy", "scale_factor", "match_exception", "police", "set_cos"):
        assert f'name="setting" value="{setting}"' in page
    assert "Control-plane policing changes are off" not in text(page)
    assert "Each change asks you to confirm first" in text(page)


def test_a_class_map_is_made_after_asking(logged_in: TestClient, enabled: FakeSwitch) -> None:
    fields = {
        "scope": "copp_cmap",
        "action": "create",
        "id_cmap": "web",
        "id_mode": "match-any",
    }
    asked = _change(logged_in, confirm=False, **fields)
    assert asked.status_code == 200
    assert "class-map type control-plane match-any web" in text(asked.text)
    assert config_requests(enabled) == []
    done = _change(logged_in, **fields)
    assert done.status_code == 200, text(done.text)
    assert config_requests(enabled) == [["class-map type control-plane match-any web"]]


def test_a_policy_with_a_class_and_a_limit_then_applied(
    logged_in: TestClient, enabled: FakeSwitch
) -> None:
    where = {"id_policy": "mine", "id_class": "web"}
    assert (
        _change(logged_in, scope="copp_policy", action="create", id_policy="mine").status_code
        == 200
    )
    assert _change(logged_in, scope="copp_pclass", action="create", **where).status_code == 200
    limit = _change(
        logged_in,
        scope="copp_pclass",
        setting="police",
        action="set",
        v_rate="1000",
        v_unit="pps",
        **where,
    )
    assert limit.status_code == 200, text(limit.text)
    assert config_requests(enabled) == [
        ["policy-map type control-plane mine"],
        ["policy-map type control-plane mine", "class web"],
        [
            "policy-map type control-plane mine",
            "class web",
            "police cir 1000 pps conform transmit violate drop",
        ],
    ]
    fields = {"scope": "control_plane", "setting": "service_policy", "action": "set"}
    asked = _change(logged_in, confirm=False, v_policy="mine", **fields)
    assert "limited by this policy at once" in text(asked.text)
    assert _change(logged_in, v_policy="mine", **fields).status_code == 200
    assert config_requests(enabled)[-1] == ["control-plane", "service-policy input mine"]


def test_a_built_in_name_is_refused(logged_in: TestClient, enabled: FakeSwitch) -> None:
    refused = _change(
        logged_in,
        scope="copp_cmap",
        action="create",
        id_cmap="copp-system-p-class-mine",
        id_mode="match-any",
    )
    assert refused.status_code == 400
    assert "keep for their own" in text(refused.text)
    assert config_requests(enabled) == []


def test_a_viewer_may_not_change_it(logged_in: TestClient, enabled: FakeSwitch) -> None:
    from tests.stage_d_helpers import sign_in_as

    viewer = sign_in_as(logged_in, "watcher", "viewer")
    response = viewer.post("/copp/change", data={"csrf": csrf(viewer)})
    assert response.status_code in (302, 303, 403)
    assert config_requests(enabled) == []
