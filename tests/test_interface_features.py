"""Port and interface lines of features that are off on the probe switch (#173): routing
protocol, HSRP, VRRP, BFD, PIM, 802.1X, port security, PTP, DHCP relay, vPC and EVPN lines.

Every command the issue lists is sent by a page. The command list was read on the switch
(cisco-25gb, NX-OS 9.3(16)) with each feature turned on and off again; nothing else was tried
there."""

from __future__ import annotations

import pytest

import tests.test_routing_features as routing
from app.interface_settings import build_interface_settings_change

# The 128 commands issue #173 lists, as the issue writes them.
ISSUE_COMMANDS = """
auto-remap-replication-servers; bfd authentication interop; bfd echo-rx-interval; bfd ipv4;
bfd ipv4 authentication; bfd ipv4 echo; bfd ipv4 echo-rx-interval; bfd ipv4 interval;
bfd ipv4 optimize; bfd ipv4 per-link; bfd ipv6; bfd ipv6 authentication; bfd ipv6 echo;
bfd ipv6 echo-rx-interval; bfd ipv6 interval; bfd ipv6 per-link; bfd local-address;
bfd optimize subinterface; bfd per-link; default ip ospf; default ip passive-interface;
default ipv6 passive-interface; default isis passive-interface;
default ospfv3 passive-interface; dot1x authentication order; dot1x mac-auth-bypass eap;
ethernet-segment; evpn multihoming core-tracking; evpn multisite dci-tracking;
evpn multisite fabric-tracking; fabric database inherit-profile-map; fabric forwarding mode;
host-reachability protocol controller; host-reachability protocol openflow;
host-reachability protocol openflow-ir; hsrp use-bia scope; ip dhcp option82;
ip dhcp smart-relay; ip mtu eigrp; ip offset-list eigrp; ip ospf advertise-subnet; ip ospf bfd;
ip ospf cost; ip ospf dead-interval; ip ospf hello-interval; ip ospf mtu-ignore;
ip ospf network; ip ospf passive-interface; ip ospf priority; ip ospf retransmit-interval;
ip ospf shutdown; ip ospf transmit-delay; ip pim border; ip pim border-router;
ip pim jp-policy; ip pim passive; ip pim strict-rfc-compliant; ip rip offset-list;
ip udp relay; ipv6 authentication key-chain; ipv6 authentication mode; ipv6 bandwidth eigrp;
ipv6 bandwidth-percent eigrp; ipv6 delay eigrp; ipv6 distribute-list eigrp;
ipv6 hello-interval eigrp; ipv6 hold-time eigrp; ipv6 mtu eigrp; ipv6 next-hop-self eigrp;
ipv6 offset-list eigrp; ipv6 passive-interface eigrp; ipv6 pim border; ipv6 pim border-router;
ipv6 pim dr-priority; ipv6 pim hello-interval; ipv6 pim jp-policy; ipv6 pim passive;
ipv6 rip metric-offset; ipv6 rip offset-list; ipv6 rip passive-interface;
ipv6 rip poison-reverse; ipv6 rip route-filter; ipv6 router eigrp; ipv6 router rip;
ipv6 split-horizon eigrp; isis authentication-check level-1; isis authentication-check level-2;
isis bfd disable; isis hello-padding always; isis mtu-check; isis mtu-check level-1;
isis mtu-check level-2; isis retransmit-throttle-interval; multisite border-gateway interface;
ospfv3 authentication disable; ospfv3 authentication ipsec; ospfv3 bfd; ospfv3 bfd disable;
ospfv3 cost; ospfv3 dead-interval; ospfv3 hello-interval; ospfv3 mtu-ignore; ospfv3 network;
ospfv3 network broadcast; ospfv3 network point-to-point; ospfv3 passive-interface;
ospfv3 priority; ospfv3 retransmit-interval; ospfv3 shutdown; ospfv3 transmit-delay;
overlay-encapsulation; ptp destination-mac forwardable; ptp destination-mac non-forwardable;
ptp neighbor propagation-delay-threshold; ptp profile-override; ptp transport ethernet;
ptp transport ipv4; redundancy-group; rip shutdown; source-interface hold-down-time;
suppress mac-route; switchport port-security aging; switchport port-security mac-address;
switchport port-security maximum; switchport port-security violation; switchport trunk pruning;
ttag-strip; vpc orphan-port suspend;
"""

COMMANDS = [c.strip() for c in ISSUE_COMMANDS.replace("\n", " ").split(";") if c.strip()]


def test_the_issue_has_128_commands() -> None:
    assert len(COMMANDS) == 128 == len(set(COMMANDS))


# Commands left out, with the reason.
LEFT_OUT = {
    "isis bfd disable": "the switch's list has no such line with IS-IS on",
    "isis hello-padding always": "the switch lists only `no isis hello-padding always`",
    "rip shutdown": "NXray's limited role has no rule for it (only `ip rip *` and `ipv6 rip *`)",
}


@pytest.mark.parametrize("command", [c for c in COMMANDS if c not in LEFT_OUT])
def test_every_command_of_the_issue_is_sent_by_a_page(command: str) -> None:
    words = command.split()
    assert any(line.split()[: len(words)] == words for line in routing.SENT), command


def _lines(setting: str, **values: str) -> list[str]:
    ident = {"port": "Ethernet1/1"}
    return list(build_interface_settings_change("ethernet", setting, "set", ident, values).lines)


@pytest.mark.parametrize(
    ("values", "line"),
    [
        ({"how": "all"}, "switchport trunk pruning vlan all"),
        ({"how": "none"}, "switchport trunk pruning vlan none"),
        ({"how": "add", "vlans": "10,20-30"}, "switchport trunk pruning vlan add 10,20-30"),
        ({"vlans": "10"}, "switchport trunk pruning vlan 10"),
        ({"how": "except", "vlans": "5"}, "switchport trunk pruning vlan except 5"),
    ],
)
def test_trunk_pruning_takes_a_list_or_a_word(values: dict[str, str], line: str) -> None:
    assert _lines("trunk_pruning", **values)[-1] == line


@pytest.mark.parametrize(
    "values", [{}, {"how": "all", "vlans": "10"}, {"how": "add"}, {"vlans": "1"}]
)
def test_trunk_pruning_is_checked(values: dict[str, str]) -> None:
    with pytest.raises(ValueError):
        _lines("trunk_pruning", **values)


def test_the_dot1x_order_takes_only_the_two_methods() -> None:
    assert _lines("dot1x_order", order="mab dot1x")[-1] == "dot1x authentication order mab dot1x"
    for bad in ("", "radius", "mab; reload"):
        with pytest.raises(ValueError):
            _lines("dot1x_order", order=bad)


def test_a_default_line_is_sent_with_the_word_default_and_cannot_be_removed() -> None:
    ident = {"port": "Ethernet1/1"}
    for key, line in (
        ("default_ospf_passive", "default ip ospf passive-interface"),
        ("default_ospfv3_passive", "default ospfv3 passive-interface"),
        ("default_isis_passive", "default isis passive-interface"),
    ):
        change = build_interface_settings_change("ethernet", key, "set", ident, {})
        assert change.lines[-1] == line
        with pytest.raises(ValueError, match="cannot be removed"):
            build_interface_settings_change("ethernet", key, "remove", ident, {})
    change = build_interface_settings_change(
        "ethernet", "default_eigrp_passive6", "set", ident, {"tag": "core"}
    )
    assert change.lines[-1] == "default ipv6 passive-interface eigrp core"
