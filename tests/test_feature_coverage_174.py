"""Commands of features that are off on the probe switch, outside the port and interface lines
(#174): every command the issue lists is sent by a page, or is left out here with the reason.

The command list was read on the switch (cisco-25gb, NX-OS 9.3(16)) with each feature turned on and
off again; nothing else was tried there."""

from __future__ import annotations

import pytest

import tests.test_routing_features as routing


def _split(text: str) -> list[str]:
    return [c.strip() for c in text.replace("\n", " ").split(";") if c.strip()]


ISSUE_COMMANDS = """
switch-id; delay-restore time; df-election time; split-horizon per-site; ip route static;
ipv6 route static; data-pattern pad; dest ip; dest ip unknown; dest mac; bfd echo-interface;
bfd echo-rx-interval; bfd ipv4 echo-rx-interval; bfd ipv4 interval; bfd ipv4 slow-timer;
bfd ipv6 echo-rx-interval; bfd ipv6 interval; bfd ipv6 slow-timer; bfd multihop interval;
eigrp event-history cli; eigrp event-history ha; epbr session access-list;
evpn esi multihoming; fabric database internal; fabric database mobility-domain;
fabric database profile-map; fabric database static-host; fabric database timer;
fabric forwarding admin-distance; fabric forwarding dup-host-ip-addr-detection;
fabric forwarding dup-host-recovery-timer; fabric forwarding dup-host-unfreeze-timer;
fabric forwarding limit-vlan-mac; fabric forwarding selective-host-probe;
fabric multicast event-history; hsrp anycast; hsrp bfd all-interfaces;
hsrp timers extended-hold; ip dhcp packet; ip dhcp smart-relay; ip eigrp event-history;
ip forward-protocol udp; ip local policy; ip mfwd event-history; ip mfwd mstatic;
ip msdp event-history; ip msdp redistribute; ip pim anycast-rp; ip pim assert-rate-limit;
ip pim auto-enable; ip pim bidir-rp-limit; ip pim bsr-candidate; ip pim event-history;
ip pim extranet; ip pim flush-routes; ip pim isolate; ip pim log-neighbor-changes;
ip pim pre-build-spt; ip pim register-policy; ip pim register-rate-limit;
ip pim register-until-stop; ip pim rp-candidate; ip pim send-rp-announce;
ip pim send-rp-discovery; ip pim sg-expiry-timer; ip pim sparse; ip pim spt-switch-graceful;
ip pim spt-threshold; ip pim state-limit; ip pim strict-rfc-compliant;
ip pim use-shared-tree-only; ip tacacs source-interface; ipv6 eigrp event-history;
ipv6 local policy; ipv6 mfwd event-history; ipv6 mfwd mstatic; ipv6 pim anycast-rp;
ipv6 pim assert-rate-limit; ipv6 pim bidir-rp-limit; ipv6 pim event-history;
ipv6 pim flush-routes; ipv6 pim isolate; ipv6 pim log-neighbor-changes;
ipv6 pim register-policy; ipv6 pim register-rate-limit; ipv6 pim spt-threshold;
ipv6 pim state-limit; ipv6 pim use-shared-tree-only; itd port-group; itd session access-list;
itd session device-group; kubernetes server; kubernetes server ip-address; logging level bfd;
logging level bgp; logging level dhcp_snoop; logging level dot1x; logging level eigrp;
logging level epbr; logging level evb; logging level evmed; logging level fabric;
logging level hsrp; logging level imp; logging level iscm; logging level isis;
logging level ldap; logging level mcastfwd; logging level mcastfwdv6; logging level mfwd;
logging level mfwdv6; logging level msdp; logging level nat; logging level ngmvpn;
logging level ngoam; logging level nve; logging level openflow; logging level orib;
logging level ospf; logging level ospfv3; logging level pim6; logging level port-security;
logging level private-vlan; logging level ptp; logging level rip; logging level scheduler;
logging level tacacs; logging level telemetry; logging level udld; logging level vmtracker;
logging level vpc; logging level vrrp-cfg; logging level vrrp-eng; logging level vtp;
nve enable history; nve event-history; nve oam mode; object-group udp relay;
orib event-history cli; orib event-history ha; orib event-history internal;
orib event-history ipc; orib event-history mhw; orib event-history mroute;
orib event-history mroute_only; orib event-history uhw; orib event-history uroute; overload };
ptp acl-redirect; ptp clock periodic-update; ptp clock-identity; ptp clock-operation one-step;
ptp clock-sync auto; ptp convergence-time; ptp delay tolerance; ptp device-type boundary-clock;
ptp forward-version1; ptp grandmaster-capable; ptp grandmaster-capable convergence-time;
ptp multi-domain; ptp multi-domain transition-attributes; ptp offload; ptp pdelay-req-interval;
ptp profile 8275-1; ptp profile default; scheduler aaa-authentication password;
scheduler aaa-authentication username; scheduler transport email; system private-vlan fex;
tacacs-server directed-request; tacacs-server key 6; tacacs-server key 7;
tacacs-server test idle-time; tacacs-server test password; tacacs-server test username;
test imp client; test imp delete; test imp display; test imp pib; test imp populate;
test imp type; test imp uuid; udld reset; vtp file; vtp pruning; vxlan udp port; use-chunking;
use-chunking size; default frequency; default history buckets-kept;
default history distributions-of-statistics-kept; default history filter;
default history hours-of-statistics-kept; default history lives-kept;
default history statistics-distribution-interval; default owner; default tag;
default threshold; default timeout; anonymous-id; dot1x show credential; lshow; event none tag;
rd auto; encapsulation mpls; evi; ethernet-segment delay-restore time; vlan-consistency-check;
probe icmp frequency; probe icmp timeout; reverse ipv6; preempt delay reload;
preempt delay sync; priority forwarding-threshold; default tos; default traffic-class;
traffic-class; default history enhanced; default request-data-size; default verify-data;
access-list ipv6; port-group; node ipv6; standby ipv6; clock-tolerance;
clock-tolerance ntp oneway; default clock-tolerance; default operation-packet-priority;
default precision; dest-ipaddr; operation-packet-priority; operation-packet-priority high;
operation-packet-priority normal; precision microseconds; precision milliseconds;
watch service; auth-mechanism plain; authentication bind-first;
authentication bind-first append-with-basedn; authentication compare;
authentication compare password-attribute; dot1q default; dot1q default dynamic;
ethernet-tag encapsulation dot1q; ethernet-tag encapsulation vni; vdp dot1q; vdp dot1q default;
vdp vni; vdp vni default; vni default; vni default dynamic; vrf default dynamic;
vrf default static; mode hybrid; mode non-hybrid; mode none; crllookup;
crllookup attribute-name; trustedcert; trustedcert attribute-name; user-certdn-match;
user-certdn-match attribute-name; user-pubkey-match; user-pubkey-match attribute-name;
user-switch-bind; user-switch-bind attribute-name; userprofile attribute-name; path adjacency;
path environment; path environment alias; path environment depth;
path environment filter-condition; path environment query-condition; path interface;
path interface alias; path interface depth; path interface filter-condition;
path interface query-condition; path mac; path mac-all; path resources; path resources depth;
path rib; path vxlan; path vxlan alias; path vxlan depth; path vxlan filter-condition;
path vxlan query-condition; controller ipv4; datapath-id; logging flow-mod; max-backoff;
probe-interval; protocol-version; protocol-version 1.0; protocol-version 1.3;
protocol-version negotiate; rate-limit packet_in; tls trust-point; tls trust-point local;
service-end-point ipv6; default-miss; default-miss continue-controller;
default-miss continue-drop; default-miss continue-normal; default-miss controller;
default-miss drop; default-miss normal; of-port interface; statistics collection-interval;
sub-switch; batch-dme-events; default data-pattern; evi auto; allowed-vlans remove;
ingress-replication protocol static; multisite ingress-replication;
multisite ingress-replication optimized; overwrite-vlan; peer-vtep; spine-anycast-gateway;
suppress-arp disable; auto-recovery reload-delay; delay peer-link;
dual-active exclude interface-vlan; fabricpath multicast load-balance; fabricpath switch-id;
graceful consistency-check; layer3 peer-router syslog; mac-address bpdu source;
port-channel limit; virtual peer-link; virtual peer-link destination; authentication ipsec spi;
capability vrf-lite; capability vrf-lite evpn; default-information originate route-map;
default-route nssa-abr pbit-clear; discard-route external; discard-route internal;
domain-id null; domain-id null secondary; domain-id secondary; domain-id type; domain-tag;
down-bit-ignore; graceful-restart planned-only; max-metric router-lsa external-lsa;
max-metric router-lsa include-stub; max-metric router-lsa inter-area-prefix-lsa;
max-metric router-lsa on-startup; max-metric router-lsa stub-prefix-lsa;
max-metric router-lsa summary-lsa; mdt asm-use-shared-tree; mdt data; mdt default;
mdt enforce-bgp-mdt-safi; mdt mtu; mdt pim hello-interval; mdt pim jp-interval; mdt source;
redistribute direct; redistribute eigrp; redistribute isis; redistribute lisp;
redistribute ospf; redistribute rip; rfc1583compatibility ios-compatibility; export map;
export vrf allow-vpn; export vrf default; import map; import vrf advertise-vpn;
import vrf default; vrrp bfd;
"""

# Commands left out, each group with its reason.
LEFT_OUT_MODE = """
switch-id; delay-restore time; df-election time; split-horizon per-site; data-pattern pad;
dest ip; dest ip unknown; dest mac; evpn esi multihoming; fabric database profile-map;
fabric database static-host; itd port-group; itd session device-group; use-chunking;
use-chunking size; anonymous-id; dot1x show credential; lshow; event none tag; rd auto; evi;
ethernet-segment delay-restore time; vlan-consistency-check; priority forwarding-threshold;
access-list ipv6; port-group; node ipv6; standby ipv6; watch service; auth-mechanism plain;
authentication bind-first; authentication bind-first append-with-basedn;
authentication compare; authentication compare password-attribute; dot1q default;
dot1q default dynamic; ethernet-tag encapsulation dot1q; ethernet-tag encapsulation vni;
vdp dot1q; vdp dot1q default; vdp vni; vdp vni default; vni default; vni default dynamic;
vrf default dynamic; vrf default static; mode hybrid; mode non-hybrid; mode none; crllookup;
crllookup attribute-name; trustedcert; trustedcert attribute-name; user-certdn-match;
user-certdn-match attribute-name; user-pubkey-match; user-pubkey-match attribute-name;
user-switch-bind; user-switch-bind attribute-name; userprofile attribute-name; path adjacency;
path environment; path environment alias; path environment depth;
path environment filter-condition; path environment query-condition; path interface;
path interface alias; path interface depth; path interface filter-condition;
path interface query-condition; path mac; path mac-all; path resources; path resources depth;
path rib; path vxlan; path vxlan alias; path vxlan depth; path vxlan filter-condition;
path vxlan query-condition; controller ipv4; datapath-id; logging flow-mod; max-backoff;
probe-interval; protocol-version; protocol-version 1.0; protocol-version 1.3;
protocol-version negotiate; rate-limit packet_in; tls trust-point; tls trust-point local;
default-miss; default-miss continue-controller; default-miss continue-drop;
default-miss continue-normal; default-miss controller; default-miss drop; default-miss normal;
of-port interface; statistics collection-interval; sub-switch; batch-dme-events; evi auto;
allowed-vlans remove; ingress-replication protocol static; multisite ingress-replication;
multisite ingress-replication optimized; overwrite-vlan; peer-vtep; spine-anycast-gateway;
suppress-arp disable; dual-active exclude interface-vlan; capability vrf-lite;
capability vrf-lite evpn; domain-id null; domain-id null secondary; domain-id secondary;
domain-id type; domain-tag; down-bit-ignore; mdt asm-use-shared-tree; mdt data; mdt default;
mdt enforce-bgp-mdt-safi; mdt mtu; mdt pim hello-interval; mdt pim jp-interval; mdt source;
export map; export vrf allow-vpn; export vrf default; import map; import vrf advertise-vpn;
import vrf default; vrrp bfd;
"""

LEFT_OUT_IMP = """
test imp client; test imp delete; test imp display; test imp pib; test imp populate;
test imp type; test imp uuid;
"""

LEFT_OUT_ROLE = """
ip mfwd mstatic; ipv6 mfwd mstatic;
"""

LEFT_OUT_BRACE = """
overload };
"""

COMMANDS = _split(ISSUE_COMMANDS)
LEFT_OUT = {
    **{
        c: "it lives in a sub-mode or object list that has no page yet"
        for c in _split(LEFT_OUT_MODE)
    },
    **{
        c: "an exec `test` form; the Troubleshooting catalog was built with the feature off"
        for c in _split(LEFT_OUT_IMP)
    },
    **{
        c: "NXray's limited role has no rule for `ip mfwd` and `ipv6 mfwd` lines"
        for c in _split(LEFT_OUT_ROLE)
    },
    **{c: "not a command: a stray brace in the issue's text" for c in _split(LEFT_OUT_BRACE)},
}


def test_the_issue_has_375_different_commands() -> None:
    assert len(COMMANDS) == 375 == len(set(COMMANDS))


def _is_sent(command: str) -> bool:
    words = command.split()
    return any(line.split()[: len(words)] == words for line in routing.SENT)


@pytest.mark.parametrize("command", [c for c in COMMANDS if c not in LEFT_OUT])
def test_every_command_of_the_issue_is_sent_by_a_page_or_left_out(command: str) -> None:
    assert _is_sent(command), command


@pytest.mark.parametrize("command", sorted(LEFT_OUT))
def test_a_left_out_command_is_not_sent_by_any_page(command: str) -> None:
    """Keeps the list honest: a command a page now sends must come off it."""
    assert command in COMMANDS
    assert not _is_sent(command), f"{command}: now sent, remove it from the left-out list"
