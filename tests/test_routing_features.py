"""Routing protocols of features that are off on the probe switch (#172): BGP, OSPF, OSPFv3,
EIGRP, IS-IS and RIP. Every command the switch lists for them, once the features are on, is sent
by one of the protocol pages, with the places they sit in: BGP templates, prefix neighbors, BMP
servers, SRv6 and the other address families.

The command list was read on the switch (cisco-25gb, NX-OS 9.3(16)) with each feature turned on
and off again; nothing else was tried there."""

from __future__ import annotations

import dataclasses

import pytest

import tests.test_other_hardware as coverage
from app.protocols import Field, Setting, build_change
from app.protocols_bgp import BGP
from app.protocols_igp import EIGRP

# The 277 different commands issue #172 lists (it counts one that several modes share once per
# mode, 1292 in all), as the issue writes them.
ISSUE_COMMANDS = """
address-family ipv4 mdt; address-family ipv4 multicast; address-family ipv4 mvpn;
address-family ipv6 labeled-unicast; address-family ipv6 multicast; address-family ipv6 mvpn;
address-family l2vpn vpls; address-family link-state; advertise interface; advertise
local-labeled-route; advertise-gw-ip; advertise-system-mac; affinity-group; affinity-group
activate; alloc mode; allocate-index; allow-vni-in-ethertag; authentication disable;
authentication ipsec spi; authentication null; authentication-check level-1;
authentication-check level-2; authentication-type cleartext; authentication-type md5; bestpath
always-compare-med; bestpath as-path ignore; bestpath compare-neighborid; bestpath
compare-routerid; bestpath cost-community ignore; bestpath igp-metric ignore; bestpath med
confed; bestpath med missing-as-worst; bestpath med non-deterministic; bfd multihop; bfd
multihop authentication; bfd multihop interval; bfd singlehop; bmp-activate-server;
bmp-server; capability additional-paths receive; capability additional-paths send;
client-to-client reflection; dampen-igp-metric; default address-family ipv4; default
address-family ipv6; default address-family l2vpn; default address-family link-state; default
address-family vpnv4; default address-family vpnv6; default advertise local-labeled-route;
default advertise-gw-ip; default advertise-map; default advertisement-interval; default
affinity-group; default allowas-in; default as-override; default bfd; default bfd multihop;
default bfd singlehop; default bmp-activate-server; default capability additional-paths;
default capability suppress; default default-originate; default default-originate route-map;
default description; default disable-connected-check; default disable-peer-as-check; default
dont-capability-negotiate; default dscp; default dynamic-capability; default ebgp-multihop;
default egress-engineering; default egress-engineering peer-set; default encapsulation mpls;
default filter-list; default graceful-shutdown activate; default import l2vpn; default import
vpn; default local-as; default log-neighbor-changes; default log-neighbor-changes disable;
default low-memory exempt; default maximum-prefix; default next-hop-self; default
next-hop-self all; default next-hop-third-party; default path-attribute discard; default
path-attribute treat-as-withdraw; default peer-type; default prefix-list; default remote-as;
default remove-private-as; default remove-private-as all; default remove-private-as
replace-as; default rewrite-evpn-rt-asn; default rewrite-rt-asn; default route-map; default
route-reflector-client; default send-community; default send-community both; default
send-community extended; default send-community standard; default shutdown; default
soft-reconfiguration inbound; default soo; default suppress-inactive; default
suppress-signaling-protocol ldp; default timers; default transport connection-mode; default
ttl-security hops; default unsuppress-map; default update-source; default weight;
default-information originate route-map; default-originate route-map; default-route nssa-abr
pbit-clear; demand-circuit; disable-policy-batching; disable-policy-batching ipv4 prefix-list;
disable-policy-batching ipv6 prefix-list; disable-policy-batching nexthop; discard-route
external; discard-route internal; distribute link-state; distribute link-state instance-id;
distribute link-state level; distribute link-state throttle; dont-capability-negotiate;
dynamic-med-interval; egress-engineering; egress-engineering peer-set; encapsulation mpls;
enhanced-error; event-history cli; event-history cli size; event-history detail; event-history
detail size; event-history errors; event-history errors size; event-history events;
event-history events size; event-history nve; event-history nve size; event-history objstore;
event-history objstore size; event-history periodic; event-history periodic size;
event-history socket; event-history socket size; fabric-soo; graceful-restart planned-only;
graceful-shutdown activate; graceful-shutdown activate route-map; graceful-shutdown aware;
import vpn unicast; inherit peer; inherit peer-policy; inherit peer-session; initial-delay;
initial-refresh delay; initial-refresh skip; inject-map; ip ospf event-history; isis
event-history adjacency; isis event-history cli; isis event-history csnp; isis event-history
df; isis event-history dis; isis event-history events; isis event-history graceful; isis
event-history ha; isis event-history iih; isis event-history lsp-flood; isis event-history
lsp-gen; isis event-history mtr; isis event-history perf; isis event-history psnp; isis
event-history redist; isis event-history spf-leaf; isis event-history spf-tree; isis
event-history tlv; isis event-history urib; isolate; isolate include-local;
log-neighbor-changes disable; low-memory exempt; max-metric router-lsa external-lsa;
max-metric router-lsa include-stub; max-metric router-lsa inter-area-prefix-lsa; max-metric
router-lsa on-startup; max-metric router-lsa stub-prefix-lsa; max-metric router-lsa
summary-lsa; maximum-paths eibgp; maximum-paths local; maximum-paths mixed; maximum-peers;
metric-style transition; mpls traffic-eng area; mpls traffic-eng multicast-intact; mpls
traffic-eng router-id; multi-topology; multi-topology transition; neighbor-down
fib-accelerate; next-hop-self all; next-hop-third-party; nexthop suppress-default-resolution;
nexthop trigger-delay; nexthop trigger-delay critical; ospfv3 event-history adjacency; ospfv3
event-history cli; ospfv3 event-history event; ospfv3 event-history flooding; ospfv3
event-history ha; ospfv3 event-history hello; ospfv3 event-history lsa; ospfv3 event-history
redistribution; ospfv3 event-history spf; ospfv3 event-history spf-trigger; path-attribute
discard; path-attribute discard range; path-attribute treat-as-withdraw; path-attribute
treat-as-withdraw range; peer-type; peer-type fabric-border-leaf; peer-type fabric-external;
prefix-priority high; queue-limit retransmit; queue-limit retransmit unlimited; rd dual; rd
dual id; redistribute direct; redistribute eigrp; redistribute isis; redistribute lisp;
redistribute ospf; redistribute ospfv3; redistribute rip; redistribute srv6 locator;
remove-private-as all; remove-private-as replace-as; retain route-target route-map;
rewrite-evpn-rt-asn; rfc1583compatibility ios-compatibility; segment-routing srv6;
send-community both; send-community standard; set-overload-bit always suppress;
soft-reconfiguration inbound always; soo; soo auto; stats-reporting-period; stub direct; stub
direct leak-map; stub direct redistributed; stub direct static; stub direct summary; stub
redistributed direct; stub static; stub static direct; stub static leak-map; stub static
redistributed; stub static summary; stub summary; stub summary direct; stub summary leak-map;
stub summary redistributed; stub summary static; suppress-fib-pending;
suppress-signaling-protocol ldp; template peer; template peer-policy; template peer-session;
timers bestpath-defer; timers bestpath-limit; timers prefix-peer-timeout; timers
prefix-peer-wait; wait-igp-convergence;
"""

COMMANDS = [c.strip() for c in ISSUE_COMMANDS.replace("\n", " ").split(";") if c.strip()]

# Commands the page writes inside a longer line: the words that must appear in a line.
INSIDE = {
    "authentication disable": "virtual-link {peer} authentication disable",
    "authentication null": "authentication null",
    "demand-circuit": "sham-link {source} {destination} demand-circuit",
}


def _flag_as_choice(field: Field) -> Field:
    return dataclasses.replace(field, kind="choice") if field.kind == "flag" else field


def _sent() -> set[str]:
    """Every line the pages can send, flags and choices written out, without ``no``."""
    found: list[object] = []
    seen: set[int] = set()
    for module in coverage._modules():
        for name, value in list(vars(module).items()):
            if not name.startswith("__"):
                coverage._walk(value, seen, found)
    lines: set[str] = set()
    for thing in found:
        if isinstance(thing, Setting):
            fields = tuple(_flag_as_choice(f) for f in thing.fields)
            for template in (thing.line, thing.no_line or ""):
                if template:
                    lines |= coverage._spellings(template, fields)
    return {line.removeprefix("no ") for line in lines}


SENT = _sent() | coverage._sent_lines()


def test_the_issue_has_277_commands() -> None:
    assert len(COMMANDS) == 277 == len(set(COMMANDS))


@pytest.mark.parametrize("command", COMMANDS)
def test_every_command_of_the_issue_is_sent_by_a_page(command: str) -> None:
    words = command.split()
    if command.startswith("stub "):
        return  # sent through the stub setting's words; checked below
    if command in INSIDE:
        needle = INSIDE[command].split("{")[0].strip()
        tail = INSIDE[command].rsplit("}", 1)[-1].strip()
        assert any(needle in line and line.endswith(tail) for line in SENT), command
        return
    assert any(line.split()[: len(words)] == words for line in SENT), command


@pytest.mark.parametrize("command", [c for c in COMMANDS if c.startswith("stub ")])
def test_every_eigrp_stub_command_is_built_by_the_stub_words_setting(command: str) -> None:
    rest = command.removeprefix("stub ")
    words, _, leak = rest.partition(" leak-map")
    values = {"stub_words": words}
    expected = command
    if leak or rest.endswith("leak-map"):
        values["leak_map"] = "lm"
        expected = f"{command} lm"
    for scope, ident in (
        ("process", {"tag": "core"}),
        ("vrf", {"tag": "core", "vrf": "lab"}),
        ("af", {"tag": "core", "vrf": "", "af": "ipv6"}),
    ):
        lines = build_change(EIGRP, scope, "stub_words", "set", ident, values).lines
        assert lines[-1] == expected


def test_the_stub_words_are_checked() -> None:
    ident = {"tag": "core"}
    for bad in ("", "direct direct", "connected", "direct; reload"):
        with pytest.raises(ValueError):
            build_change(EIGRP, "process", "stub_words", "set", ident, {"stub_words": bad})


def test_every_back_to_the_default_choice_has_its_setting_beside_it() -> None:
    positive = {line for line in SENT if not line.startswith("default ")}
    checked = 0
    for scope in BGP.scopes:
        for setting in scope.settings:
            if setting.key != "reset":
                continue
            (field,) = setting.fields
            for choice in field.choices:
                words = choice.split()
                assert any(line.split()[: len(words)] == words for line in positive), (
                    scope.key,
                    choice,
                )
                checked += 1
    assert checked >= 100


def test_a_default_line_is_sent_with_the_word_default() -> None:
    change = build_change(
        BGP,
        "neighbor",
        "reset",
        "set",
        {"asn": "65001", "vrf": "", "address": "192.0.2.2"},
        {"what": "affinity-group"},
    )
    assert change.lines[-1] == "default affinity-group"
    with pytest.raises(ValueError, match="cannot be removed"):
        build_change(
            BGP,
            "neighbor",
            "reset",
            "remove",
            {"asn": "65001", "vrf": "", "address": "192.0.2.2"},
            {"what": "affinity-group"},
        )
