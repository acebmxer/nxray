"""A pretend NX-API switch for tests, served through httpx.MockTransport.

It keeps local accounts and roles, checks Basic auth on every request,
answers the show commands NXray uses from recorded output, and applies the
configuration commands NXray sends, so setup and port changes can be tested
end to end without a switch. ``ssh_opener()`` gives a pretend SSH command
line into the same switch, which understands the role lines NXray types.

Permissions copy what cisco-25gb did when tried (see app/port_changes.py):
network-admin may do anything; another account may enter an Ethernet port
only when one of its roles has a "conf t ; interface * ; ..." rule and its
interface policy permits that port, and may then run only the commands its
rules name. Entering a VLAN (which creates it) likewise needs a
"conf t ; vlan * ; ..." rule. A batch stops at the first refused command.

VLANs live in ``vlans`` (number -> name) and each port's VLAN settings in
``port_state`` next to its description, so ``show vlan brief`` and ``show
interface switchport`` answer with what the commands set. Port settings
(speed, MTU, FEC, flow control, storm control, routed with an address) live
there too, and a split 100G port in ``breakouts`` (port -> map), so the show
commands list its four ports instead.

The MAC address table starts as recorded and lives in ``mac_rows`` once
anything changes it (static entries, clearing), with the aging time in
``mac_aging``; CDP and LLDP per port are in ``port_state`` too.

Port-channels live in ``channels`` (number -> member port -> mode), starting
as recorded (port-channel43 of Ethernet1/43-44, LACP active); a member's LACP
rate and priority in ``port_state``, the switch's LACP priority in
``lacp_priority``. As on cisco-25gb, "channel-group" creates a missing
port-channel, a role reaches a port-channel's own settings only when its port
list names port-channels, and a member's LACP rate changes only while the
port is turned off.

VLAN interfaces live in ``svis`` (VLAN numbers), their settings in
``port_state["Vlan<n>"]``. As on cisco-25gb they exist only while the
interface-vlan feature is on (off as recorded), turning it on makes Vlan1
(turned off), a role reaches one only when its port list names VLAN
interfaces, and deleting one needs the rule "conf t ; no interface Vlan *".
Extra IPv4 and IPv6 addresses of a routed port or VLAN interface are in its
``port_state`` (``secondaries``, ``ipv6``).

Loopbacks live in ``port_state`` too (``loopback250``, with ``loopback`` set), made by
``interface loopbackN`` (0-1023) and deleted by its ``no`` form; inside one, the
description, on/off, IPv4 (main and secondary) and IPv6 addresses and ``vrf member``
lines are kept there. As on cisco-25gb, a role with an interface policy must name the
loopback (``permit interface loopback0-1023``) or the switch answers "Interface
permission denied", and ``show interface brief`` lists each loopback with its state and
description.

Tunnels live in ``tunnels`` (number -> the lines inside it), made by ``interface tunnel N``
and deleted by its ``no`` form, only while ``feature tunnel`` is on (which, as on
cisco-25gb, the switch refuses while VXLAN's ``nve`` feature is on). A line replaces the
one it would set again (a second ``tunnel source``), its ``no`` form removes it, and ``vrf
member`` drops the address. A role with an interface policy cannot name tunnels, so only
the admin login changes them. ``show running-config`` prints each as ``interface TunnelN``
with its lines, and ``show interface brief`` lists it as ``Tunnel1`` with a state: Cisco's
guide prints no output for it, so that row's shape is a guess.

PTP lines live in ``ptp_lines`` ("ptp domain 5", "interface Ethernet1/5 ; ptp vlan 250"),
only while ``feature ptp`` is on. As on cisco-25gb: a line replaces the one it would set
again, a ``no`` form names the value, a port's ``ptp`` is refused until ``ptp source`` is set,
``no ptp source`` is refused while a port runs PTP, ``ptp role slave`` needs unicast, and
``no ptp`` on a port takes every PTP line off it. Telemetry lives in ``telemetry_parts``
(``destination-group 1`` -> its lines), typed inside ``telemetry``, only while ``feature
telemetry`` is on; as there, gRPC takes GPB only and HTTP JSON only. ``show
running-config`` prints both; the ``show ptp`` and ``show telemetry`` commands answer from
``bodies``.

NAT lives in ``nat_lines`` (the top-level ``ip nat`` lines as typed) and ``nat_sides``
(interface -> {"inside", "outside"}), only while ``feature nat`` is on. As on cisco-25gb: an
interface's ``ip nat inside|outside`` is refused while the TCAM ``nat`` region is 0 ("Nat
tcam not carved"), the SYN and FIN/RST timeouts while ``tcp-nat`` is; a line replaces the one
it would set again (a static by its addresses, ports and VRF, a timeout by its word); one ACL
goes with one pool; a static's ``no`` form names its addresses, a list's the whole line;
``clear ip nat ...`` is typed outside configuration mode and kept in ``nat_cleared``. The
``show ip nat`` commands answer from ``bodies``. Tracked objects live in ``tracks`` (number
-> [its line, the lines inside]); as there, numbers are 1 to 512, typing an object's line
again enters it, an object cannot change kind except a boolean list from and to or, a list
cannot hold itself, an object a list uses cannot be deleted, ``vrf member`` is for route
objects only, and ``delay up``/``delay down`` add up. ``show track`` is built from them,
every object down unless ``track_up`` names it.

ePBR lives in ``epbr_services`` (name -> {"lines", "probe", "endpoints"}, an end-point by
(family, address) -> {"interface", "probe", "reverse"}), ``epbr_policies`` (name ->
{"statistics", "matches"}, a match by (family, ACL) -> {"load_balance", "steps"}, a step by
number -> (service, fail action)) and ``epbr_applied`` (interface -> its ``epbr ... policy``
lines), only while ``feature epbr`` is on. As on cisco-25gb: a service an applied policy
uses, and an applied policy, refuse every line typed as usual and are changed inside ``epbr
session`` ... ``commit`` (``abort`` undoes), which refuses objects not in use and a service's
probe, service interface and VRF and a policy's ``statistics``; a session left open by a
refused line shows as ``epbr session`` in ``show running-config``; one probe per place, a
new one replacing it; IPv4 and IPv6 end-points, and matches, cannot mix; an end-point typed
without its interface loses it; ``load-balance`` buckets are a power of 2 from 2 to 256;
an interface takes one policy per family. ``clear epbr statistics policy <name>`` is typed
outside configuration mode and kept in ``epbr_cleared``; the ``show epbr`` commands answer
from ``bodies``.

IGMP snooping, NBM and multicast over VXLAN live in ``mcast_lines``, as paths ("ip igmp
snooping report-suppression", "vlan configuration 250 ; ip igmp snooping fast-leave", "nbm
flow-policy ; policy video ; dscp 34", "nbm host-policy ; sender ; 10 host 192.0.2.10 group
239.1.1.0/24 deny", "interface Ethernet1/5 ; nbm external-link", "vrf context red ; ip
multicast multipath s-g-hash next-hop-based"); a ``no`` form removes the line and what is
under it, a host policy entry is removed by its number and a host policy's ``default``
replaces the one before (refused while entries exist, as on cisco-25gb). The NBM lines need
``feature nbm``, the TRM ones ``feature ngmvpn``; a flow policy's name may not hold a ``-``.
The NVE interface's and VRF address families' TRM lines are kept with the VXLAN lines. The
``show ip igmp snooping`` and ``show nbm`` commands answer from ``bodies`` (``show nbm``
refused while nbm is off), ``show ip igmp snooping mrouter`` as text from ``texts``.

Flex Links, VM Tracker and Edge Virtual Bridging live in ``l2_lines``, as paths ("interface
Ethernet1/1 ; switchport backup interface Ethernet1/2 preemption mode forced", "vmtracker
connection vc1 ; remote ip address 192.0.2.50 port 443 vrf management", "evb mac
0180.c200.0003"). As on cisco-25gb: ``feature flexlink`` is refused unless
``flexlink_supported`` (the 92160YC-X does not do Flex Links); a connection's ``remote``
parts merge into one line and its ``no`` forms are refused; a login is written ``password 5``
and its ``no`` form takes any password; interval ``no`` forms need a value; ``allowed-vlans
except`` is written as the VLANs left; ``vmtracker fabric auto-config`` needs fabric
forwarding; ``no vmtracker enable`` is kept on a port, ``vmtracker enable`` removes it. The
extension key is kept apart (``vmtracker_keys``), never shown. ``vmtracker connection <name>
refresh`` and ``clear ip igmp snooping ... vlan <n>`` are typed outside configuration mode
and kept in ``l2_ran``. ``show vmtracker status``, ``show evb`` and ``show interface switchport
backup`` are built from the lines; ``texts`` answers ``show vmtracker info detail`` and
``show evb hosts|vsi``.

VXLAN tunnel encryption and VXLAN OAM live in ``te_lines`` and ``ngoam_lines``, as paths
("tunnel-encryption policy p1 ; window-size 134217728", "ngoam profile 5 ; flow forward ; ip
destination 192.0.2.1"); a line setting a value again replaces the one before, a ``no`` form
removes the line and what is under it. As on cisco-25gb: ``feature tunnel-encryption`` is
refused unless ``tunnel_encryption_supported``, and the ``tunnel-encryption`` lines need the
feature; tunnel encryption key chains do not, and live in ``te_chains`` (chain -> key -> its
lines; a key's string is kept apart in ``te_key_strings``, never shown); a key ID is an even
number of hexadecimal digits, a key's string 32 or 64 of them by its algorithm, and a second
one is refused until ``no key-octet-string``. The NGOAM lines need ``feature ngoam``; a
profile's ``description`` cannot be removed; IPv4 and IPv6 addresses cannot share a flow; loop
detection is refused unless ``loop_detection_supported``; the authentication key is kept apart
(``ngoam_key``). ``ping|traceroute|pathtrace nve ...`` (sent as text), ``clear ngoam ...
statistics summary`` and ``ngoam loop-detection probe|bringup ...`` are typed outside
configuration mode and kept in ``ngoam_ran``; a tool answers ``texts`` or the text
cisco-25gb printed with no NVE interface, and refuses a profile that does not exist. ``show
ngoam ... statistics summary`` count the tools; ``show key chain``, ``show ngoam acl status``
and ``show tunnel-encryption session|policy|info global`` answer as text.

AAA lives in ``aaa_lines`` (the top-level lines as typed, "radius-server host 192.0.2.11 key
0 k") and ``aaa_groups`` (("radius", "g") -> the lines inside); TACACS+ lines are refused
while ``feature_state["tacacs"]`` is off, and only network-admin may type any of them (the
broad role denies them). ``show aaa ...``, ``show radius-server ...`` and ``show
tacacs-server ...`` answer from them in cisco-25gb's shapes. Key pairs live in ``keypairs``
(label -> size), trustpoints in ``trustpoints`` (name -> {"lines", "ca", "cert"}), the SSH
host key in ``ssh_key``; ``crypto ca import`` needs its file in ``flash`` and gives the
trustpoint both certificates and a key pair of its name, as on cisco-25gb. Bootflash files
live in ``flash`` (name -> bytes); ``dir bootflash:`` lists them and ``delete bootflash:<f>
no-prompt`` (network-admin only) removes one. ``session_opener()`` gives a pretend SSH
session for the long commands and SCP copies (``app/switch_ssh.py``), answering from
``flash``, ``impact_text``, ``install_text``, ``tech_text`` and ``on_switch_output``.

VRFs made on the switch live in ``vrfs`` (default and management are always
there), an interface's VRF in its ``port_state`` (``vrf``). As on cisco-25gb,
entering a VRF (which makes it) needs a "conf t ; vrf context * ; ..." rule,
and "vrf member" or "no vrf member" deletes the interface's addresses.
Static routes live in ``static_routes`` as (VRF, destination, next hop),
starting with management's default route as recorded.

The Switch admin lines (hostname, banner, clock, DNS, NTP, logging, SNMP) live
in ``admin_lines`` as typed, one per setting or server, starting empty; name
servers typed inside a VRF in ``context_name_servers``. ``show running-config``
(text, needs rule 170 or network-admin) prints them; ``clock set`` goes to
``clock_sets``. ``show logging last <n>`` prints ``log_text``. ``show clock``
and ``show ntp peer-status`` answer from bodies shaped after Cisco's NX-API
reference, never recorded on cisco-25gb.

ACL lines and the ACL and port security lines of interfaces live in
``security_lines``, kept the same way as the protocol lines (``ip access-list
web ; 10 permit tcp any any eq 22``, ``interface Ethernet1/3 ; switchport
port-security``); port security lines need the port-security feature on.
``show running-config`` prints them too. So do the role version 14 lines
(DHCP snooping and relay, ARP inspection, IP Source Guard, MAC and ARP ACLs,
object groups, VLAN access maps and filters, TCAM regions): modes the same way,
top-level lines as typed (``no`` removes one; for the lines on by default,
``no ip dhcp relay`` is kept as typed), and their DHCP lines need the dhcp
feature on. ``show hardware access-list tcam region`` prints the regions with
the sizes set (applied at once, unlike a switch, which waits for a restart);
``show ip dhcp snooping binding`` prints ``binding_text``. ``checkpoint <name>`` keeps a copy of
the hostname, the admin and the security lines in ``checkpoints``, and
``rollback running-config checkpoint <name>`` puts them back. ``show
startup-config`` prints what the last save kept (the running configuration as
it was at the start until then); ``show checkpoint summary`` lists the
checkpoints. Their shapes follow Cisco's guides, never recorded on cisco-25gb.
"""

from __future__ import annotations

import base64
import copy
import hashlib
import ipaddress
import json
import re
import time
from dataclasses import dataclass, field
from typing import Any

import httpx
from cryptography import x509
from cryptography.hazmat.primitives import hashes

from app.features import CATALOG
from app.show_commands import ACTIONS, TROUBLESHOOT, step
from app.switch_ssh import SshAuthError, SshCommandError, SshUnreachable
from tests.conftest import FIXTURES, load_fixture

ADMIN_PASSWORD = "Adm1n-switch-pw"

# cisco-25gb's answer to a copy sent while another one runs.
SAVE_BUSY = (
    "Configuration update aborted: another request for config change is already in progress\n"
)

_RECORDED = {
    "show version": "show_version",
    "show inventory": "show_inventory",
    "show module": "show_module",
    "show system uptime": "show_system_uptime",
    "show system reset-reason": "show_system_reset-reason",
    "show environment": "show_environment",
    "show system resources": "show_system_resources",
    "show interface brief": "show_interface_brief",
    "show interface status": "show_interface_status",
    "show interface transceiver": "show_interface_transceiver",
    "show cdp global": "show_cdp_global",
    "show cdp neighbors detail": "show_cdp_neighbors_detail",
    "show ip arp detail vrf all": "show_ip_arp_detail_vrf_all",
}

_INTERFACE_COMMANDS = ("shutdown", "no shutdown", "no description")

# Port settings commands, the rule entity that permits each, and the
# port_state key the value goes to (None: the command itself is the value).
_SETTINGS = (
    (re.compile(r"speed (\S+)"), "speed *", "speed"),
    (re.compile(r"mtu (\d+)"), "mtu *", "mtu"),
    (re.compile(r"fec (\S+)"), "fec *", "fec"),
    (re.compile(r"flowcontrol receive (on|off)"), "flowcontrol receive *", "flow_receive"),
    (re.compile(r"flowcontrol send (on|off)"), "flowcontrol send *", "flow_send"),
    (
        re.compile(r"storm-control broadcast level (\S+)"),
        "storm-control broadcast level *",
        "storm_broadcast",
    ),
    (
        re.compile(r"storm-control multicast level (\S+)"),
        "storm-control multicast level *",
        "storm_multicast",
    ),
    (
        re.compile(r"storm-control unicast level (\S+)"),
        "storm-control unicast level *",
        "storm_unicast",
    ),
    (re.compile(r"storm-control action (shutdown|trap)"), "storm-control action *", "storm_action"),
    (re.compile(r"no storm-control action (\S+)"), "no storm-control action *", None),
    (re.compile(r"load-interval counter 1 (\d+)"), "load-interval *", "load_interval"),
    (re.compile(r"no load-interval counter 1"), "no load-interval *", None),
    (re.compile(r"switchport"), "switchport", None),
    (re.compile(r"no switchport"), "no switchport", None),
    (re.compile(r"ip address (\S+)"), "ip address *", "ip"),
    (re.compile(r"no ip address (\S+)"), "no ip address *", None),
)

# The speed column of show interface status for a speed command's value.
_STATUS_SPEED = {"auto": "auto", "1000": "1000", "100": "100"}

_BREAKOUT = re.compile(r"(no )?interface breakout module (\d+) port (\d+) map (10g-4x|25g-4x)")

# CDP and LLDP per port: the command, its port_state key and the value it sets.
_DISCOVERY = {
    "cdp enable": ("cdp", True),
    "no cdp enable": ("cdp", False),
    "lldp transmit": ("lldp_transmit", True),
    "no lldp transmit": ("lldp_transmit", False),
    "lldp receive": ("lldp_receive", True),
    "no lldp receive": ("lldp_receive", False),
}

_STATIC_MAC = re.compile(
    r"(no )?mac address-table static ([0-9a-f]{4}\.[0-9a-f]{4}\.[0-9a-f]{4}) vlan (\d+) "
    r"(?:interface (Ethernet\S+)|drop)"
)
_CLEAR_MAC = re.compile(
    r"clear mac address-table dynamic"
    r"(?: interface (Ethernet\S+)| address ([0-9a-f.]+)(?: vlan (\d+))?| vlan (\d+))?"
)

# Interface commands with a value, and the rule entity that permits each.
_SWITCHPORT = (
    (re.compile(r"switchport mode (access|trunk)"), "switchport mode *", "mode"),
    (re.compile(r"switchport access vlan (\d+)"), "switchport access vlan *", "access"),
    (re.compile(r"switchport trunk native vlan (\d+)"), "switchport trunk native vlan *", "native"),
    (
        re.compile(r"switchport trunk allowed vlan ([0-9,-]+|none|all)"),
        "switchport trunk allowed vlan *",
        "allowed",
    ),
)


def _nested(paths: list[str]) -> list[str]:
    """Lines kept as paths ("itd web ; device-group servers") written as the switch prints
    them: each line under the one it was typed in, two spaces deeper."""
    tree: dict[str, Any] = {}
    for path in paths:
        place = tree
        for part in path.split(" ; "):
            place = place.setdefault(part, {})
    out: list[str] = []

    def walk(place: dict[str, Any], depth: int) -> None:
        for line, inner in place.items():
            out.append("  " * depth + line)
            walk(inner, depth + 1)

    walk(tree, 0)
    return out


# What follows "feature" -> the name show feature uses for it.
_FEATURE_NAMES = {info.command: name for name, info in CATALOG.items() if info.command is not None}

# Routing protocols (stage 15d). Global lines that enter a protocol's
# configuration mode, interface lines of a protocol, and global one-line
# settings; each with the feature it needs (None: always there). As on
# cisco-25gb, a line of a feature that is off is "% Invalid command", and a
# role rule naming a mode ("conf t ; router ospf *") covers every line inside
# it, at any depth.
_PROTOCOL_MODES = (
    (re.compile(r"router ospf \S+"), "ospf"),
    (re.compile(r"router ospfv3 \S+"), "ospfv3"),
    (re.compile(r"router bgp \S+"), "bgp"),
    (re.compile(r"router eigrp \S+"), "eigrp"),
    (re.compile(r"router rip \S+"), "rip"),
    (re.compile(r"router isis \S+"), "isis"),
    (re.compile(r"route-map \S+ (?:permit|deny) \d+"), None),
    (re.compile(r"key chain \S+"), None),
    (re.compile(r"itd device-group \S+"), "itd"),
    (re.compile(r"itd (?!device-group |statistics )\S+"), "itd"),
    (re.compile(r"mpls static configuration"), "mpls_static"),
    (re.compile(r"segment-routing"), "segment-routing"),
)
_PROTOCOL_GLOBAL = (
    # After the entries' mode: "route-map X pbr-statistics" and "no route-map X".
    ("route-map ", None),
    ("mpls label range ", "mpls_static"),
    ("ip prefix-list ", None),
    ("ipv6 prefix-list ", None),
    ("ip pim ", "pim"),
    ("ipv6 pim ", "pim6"),
    ("ip msdp ", "msdp"),
    ("bfd ", "bfd"),
)
_PROTOCOL_INTERFACE = (
    (re.compile(r"ip router (ospf|eigrp|rip|isis) "), None),
    (re.compile(r"ipv6 router (ospfv3|eigrp|rip|isis) "), None),
    (re.compile(r"ip ospf "), "ospf"),
    (re.compile(r"ospfv3 "), "ospfv3"),
    (re.compile(r"ipv6? \S+ eigrp "), "eigrp"),
    (re.compile(r"ipv6? eigrp "), "eigrp"),
    (re.compile(r"ipv6? rip "), "rip"),
    (re.compile(r"isis "), "isis"),
    (re.compile(r"hsrp "), "hsrp_engine"),
    (re.compile(r"vrrp "), "vrrp"),
    (re.compile(r"vrrpv3 "), "vrrpv3"),
    (re.compile(r"ip pim "), "pim"),
    (re.compile(r"ipv6 pim "), "pim6"),
    (re.compile(r"ip igmp "), "pim"),
    (re.compile(r"bfd(?: |$)"), "bfd"),
    (re.compile(r"(?:ip|ipv6) policy route-map "), "pbr"),
    # Static MPLS or segment routing (see _feature_on).
    (re.compile(r"mpls ip forwarding$"), "mpls"),
)
# Lines inside a protocol's mode that open a deeper mode.
# IGMP snooping and NBM lines that are on by default: the switch writes their no forms only.
_MCAST_DEFAULT_ON = frozenset(
    {
        "ip igmp snooping",
        "ip igmp snooping explicit-tracking",
        "ip igmp snooping report-suppression",
        "ip igmp snooping link-local-groups-suppression",
        "nbm flow policer",
        "policer",
        "ip multicast overlay-spt-only",
    }
)
# Lines that hold one value, so a new one replaces the old (the key is what matches).
_MCAST_ONE_VALUE = re.compile(
    r"ip igmp snooping (?:querier-timeout|querier|query-interval|query-max-response-time"
    r"|startup-query-count|startup-query-interval|robustness-variable"
    r"|last-member-query-interval|version|group-timeout|proxy general-queries"
    r"|event-history \S+)(?= |$)"
    r"|nbm mode(?= )|nbm flow bandwidth(?= )|nbm flow dscp(?= )"
    r"|nbm reserve unicast fabric bandwidth(?= )|bandwidth(?= )|dscp(?= )"
    r"|mcast-routing override source-interface(?= )|maximum-paths(?= )"
)
_PROTOCOL_SUBMODES = re.compile(
    r"(?:vrf \S+|address-family .+|neighbor \S+(?: remote-as \S+)?|key \d+|template .+"
    r"|node ip \S+|local-label \d+ prefix \S+|mpls|connected-prefix-sid-map)"
)
# Interface lines that open a group's mode (HSRP, VRRP, VRRPv3).
_GROUP_MODES = re.compile(r"(?:hsrp \d+(?: ipv6)?|vrrp \d+|vrrpv3 \d+ address-family ipv[46])")

# Role version 14 lines (see the module notes): the modes, the top-level lines and
# the interface lines, and the defaults of the TCAM regions shown.
_LAYER2_MODES = re.compile(
    r"(mac access-list|arp access-list|object-group (?:ip|ipv6) address|object-group ip port"
    r"|vlan access-map) \S+(?: \d+)?"
)
_LAYER2_TOP = re.compile(
    r"(ip dhcp snooping|ip dhcp relay|ipv6 dhcp relay|ip arp inspection|ip source binding"
    r"|vlan filter|hardware access-list tcam region)(?: |$)"
)
_NEEDS_DHCP = {
    "ip dhcp snooping",
    "ip dhcp relay",
    "ipv6 dhcp relay",
    "ip arp inspection",
    "ip source binding",
}
_LAYER2_DEFAULT_ON = {"ip dhcp relay", "ipv6 dhcp relay", "ip dhcp snooping verify mac-address"}
_LAYER2_INTERFACE = re.compile(
    r"(ip dhcp snooping|ip arp inspection|ip verify source|ip dhcp relay address"
    r"|ipv6 dhcp relay address|mac port access-group) ?"
)
_TCAM_NAMES = {
    "nat": "NAT ACL",
    "tcp-nat": "TCP NAT ACL",
    "ing-ifacl": "Ingress PACL",
    "vacl": "VACL",
    "ing-racl": "Ingress RACL",
    "ing-l2-qos": "Ingress L2 QOS",
    "ing-sup": "Ingress SUP",
    "egr-racl": "Egress RACL",
    "ing-nbm": "Ingress NBM",
}
_TCAM_DEFAULTS = {
    "nat": 0,
    "tcp-nat": 0,
    "ing-ifacl": 0,
    "vacl": 0,
    "ing-racl": 1536,
    "ing-l2-qos": 256,
    "ing-sup": 512,
    "egr-racl": 1792,
    "ing-nbm": 0,  # as on cisco-25gb
}

# Switch admin lines: what identifies the line a new one replaces (and its
# "no" form removes), checked in order.
_ADMIN_KEYS = tuple(
    re.compile(p)
    for p in (
        r"(ntp server \S+)",
        r"(ip name-server \S+)",
        r"(logging server \S+)",
        r"(snmp-server community \S+)",
        r"(snmp-server host \S+ (?:traps|use-vrf))",
        r"(ip domain-name)",
        r"(clock timezone)",
        r"(clock summer-time)",
        r"(clock protocol)",
        r"(logging logfile)",
        r"(logging console)",
        r"(logging monitor)",
        r"(logging timestamp)",
        r"(snmp-server contact)",
        r"(snmp-server location)",
        r"(banner motd)",
    )
)

# VLANs NX-OS keeps for itself (show system vlan reserved).
RESERVED_VLANS = range(3968, 4096)

# Two of the roles every NX-OS switch has (cisco-25gb lists 27).
BUILTIN_ROLES = ("network-admin", "network-operator")


@dataclass
class Role:
    entities: set[str] = field(default_factory=set)  # what each "permit command" rule names
    rules: dict[int, tuple[str, str]] = field(default_factory=dict)  # number -> (action, command)
    interface_policy_deny: bool = False
    interfaces: set[str] = field(default_factory=set)  # lower-cased port names

    def names(self, interface: str) -> bool:
        """Whether the port list covers ``interface`` (a range for port-channels, VLAN
        interfaces and loopbacks)."""
        lowered = interface.lower()
        if lowered in self.interfaces:
            return True
        kind = next((k for k in ("vlan", "loopback") if lowered.startswith(k)), "port-channel")
        number = lowered.removeprefix(kind)
        if number == lowered or not number.isdigit():
            return False
        for entry in self.interfaces:
            match = re.fullmatch(rf"{kind}(\d+)-(\d+)", entry)
            if match and int(match.group(1)) <= int(number) <= int(match.group(2)):
                return True
        return False


@dataclass
class FakeSwitch:
    users: dict[str, tuple[str, str]] = field(
        default_factory=lambda: {"admin": (ADMIN_PASSWORD, "network-admin")}
    )
    # Roles given to an account on top of the one in ``users``.
    extra_roles: dict[str, set[str]] = field(default_factory=dict)
    roles: dict[str, Role] = field(default_factory=dict)
    saved: bool = False
    reachable: bool = True
    ssh_reachable: bool = True
    # Command prefixes the switch rejects with an NX-API error.
    reject: set[str] = field(default_factory=set)
    # Line prefixes the SSH command line refuses.
    ssh_reject: set[str] = field(default_factory=set)
    save_text: str | None = None
    requests: list[list[str]] = field(default_factory=list)
    ssh_lines: list[str] = field(default_factory=list)
    # As on cisco-25gb: once a role's port list gains port-channels, NX-API
    # stops answering every account for a while (SSH keeps working). Off unless
    # a test asks, since the freeze ends on its own on the switch.
    freeze_on_channel_permit: bool = False
    nxapi_frozen: bool = False
    # Show commands answered from these bodies instead of the recorded ones.
    bodies: dict[str, dict[str, Any]] = field(default_factory=dict)
    # Port settings changed through NX-API: name -> {"desc": str, "admin_up": bool,
    # "mode": str, "access": str, "native": str, "allowed": str}.
    port_state: dict[str, dict[str, Any]] = field(default_factory=dict)
    vlans: dict[int, str] = field(default_factory=lambda: {1: "default"})
    # As on cisco-25gb: an account that made an NX-API call keeps a session,
    # and "no username" is refused while it lives. Off by default.
    sessions_block_delete: bool = False
    signed_in: set[str] = field(default_factory=set)
    # As on cisco-25gb: a copy takes a while (2-3 s there), and a second copy
    # sent meanwhile is refused. 0 means instant.
    save_seconds: float = 0.0
    # Split 100G ports: "Ethernet1/50" -> "25g-4x".
    breakouts: dict[str, str] = field(default_factory=dict)
    # The lldp feature, off as on cisco-25gb: every "show lldp" command is then
    # "% Invalid command". On, "show lldp neighbors detail" answers from a body
    # shaped after Cisco's NX-API reference (never recorded on cisco-25gb).
    lldp: bool = False
    # Other features turned on or off since the start: show name -> on. The
    # rest answer as in the recording (show_feature_full: icam, lacp, nxapi
    # and sshServer on).
    feature_state: dict[str, bool] = field(default_factory=dict)
    # The MAC address table's rows once something changed it; None: as recorded.
    mac_rows: list[dict[str, Any]] | None = None
    mac_aging: int = 1800
    # Port-channels: number -> {member port: "active" | "passive" | "on"}.
    channels: dict[int, dict[str, str]] = field(
        default_factory=lambda: {43: {"Ethernet1/43": "active", "Ethernet1/44": "active"}}
    )
    lacp_priority: int = 32768
    # VLAN interfaces (VLAN numbers); only while interface-vlan is on.
    svis: set[int] = field(default_factory=set)
    # VRFs made on the switch, besides default and management.
    vrfs: list[str] = field(default_factory=list)
    # Static routes: (VRF, destination, next hop).
    static_routes: list[tuple[str, str, str]] = field(
        default_factory=lambda: [("management", "0.0.0.0/0", "203.0.113.254")]
    )
    # Routing protocol lines as entered, each the mode path joined with " ; "
    # ("router ospf core ; vrf lab ; router-id 192.0.2.1").
    protocol_lines: list[str] = field(default_factory=list)
    # Spanning tree lines as entered, the same way ("interface Ethernet1/54 ;
    # spanning-tree cost 100"); ``show running-config spanning-tree`` prints them.
    stp_lines: list[str] = field(default_factory=list)
    # vPC lines as entered, the same way ("vpc domain 10 ; peer-switch",
    # "interface port-channel43 ; vpc 43"); ``show running-config vpc`` prints them.
    vpc_lines: list[str] = field(default_factory=list)
    # Monitor session lines as entered ("monitor session 5 ; source interface Ethernet1/3 rx",
    # "monitor erspan origin ip-address 192.0.2.1 global", "interface Ethernet1/5 ;
    # switchport monitor"); ``show running-config monitor`` prints them.
    monitor_lines: list[str] = field(default_factory=list)
    # QoS lines as entered ("class-map type qos match-any web ; match dscp 46", "policy-map
    # type qos p ; class web ; set qos-group 3", "interface Ethernet1/5 ; service-policy type
    # qos input p", "system qos ; service-policy type network-qos nq").
    qos_lines: list[str] = field(default_factory=list)
    # PFC lines as entered ("interface Ethernet1/5 ; priority-flow-control mode on").
    pfc_lines: list[str] = field(default_factory=list)
    # Private VLAN lines as entered ("vlan 250 ; private-vlan primary", "interface
    # Ethernet1/5 ; switchport mode private-vlan host", "interface Vlan250 ; private-vlan
    # mapping 251"). Needs ``feature private-vlan``, as on cisco-25gb.
    pvlan_lines: list[str] = field(default_factory=list)
    # UDLD, VTP and 802.1X lines as entered ("udld aggressive", "interface Ethernet1/5 ;
    # udld enable", "vtp domain campus", "interface Ethernet1/5 ; dot1x port-control
    # auto"). Each needs its feature (udld, vtp, dot1x); so do their show commands, which
    # print ``texts`` (the command -> its text). Shapes from Cisco's guides, never
    # recorded on cisco-25gb.
    udld_lines: list[str] = field(default_factory=list)
    vtp_lines: list[str] = field(default_factory=list)
    dot1x_lines: list[str] = field(default_factory=list)
    texts: dict[str, str] = field(default_factory=dict)
    # IP SLA lines as entered ("ip sla 10 ; icmp-echo 192.0.2.1", "ip sla 10 ; frequency
    # 30", "ip sla schedule 10 life forever start-time now", "ip sla reaction-trigger 10
    # 11"). Needs ``feature sla sender``, as on cisco-25gb, which also showed: an entry's
    # measuring line is taken once, and a scheduled entry refuses every change.
    sla_lines: list[str] = field(default_factory=list)
    # Errdisable, Call Home, scheduler and EEM lines as entered ("errdisable recovery cause
    # udld", "callhome ; email-contact noc@example.net", "scheduler job name nightly ;
    # copy running-config startup-config", "event manager applet hello ; action 1 syslog
    # msg hi"). The scheduler lines need ``feature scheduler``, and a job's name typed
    # again is refused, as on cisco-25gb. ``show running-config callhome`` and ``show
    # running-config eem`` print them; the other show commands answer from fixtures.
    errdisable_lines: list[str] = field(default_factory=list)
    callhome_lines: list[str] = field(default_factory=list)
    scheduler_lines: list[str] = field(default_factory=list)
    eem_lines: list[str] = field(default_factory=list)
    # VXLAN lines as entered, the same way ("interface nve1 ; source-interface loopback0",
    # "interface nve1 ; member vni 10010 ; suppress-arp", "evpn ; vni 10010 l2 ; rd auto");
    # ``show running-config vxlan`` prints them.
    vxlan_lines: list[str] = field(default_factory=list)
    # The MPLS feature set: "uninstalled" (as on cisco-25gb), "installed" or "enabled".
    mpls_set: str = "uninstalled"
    # show license usage: whether VPN_FABRIC is installed (not on cisco-25gb).
    vpn_fabric: bool = False
    # ITD services whose counters are on (``itd statistics <service>``).
    itd_counting: set[str] = field(default_factory=set)
    # PTP lines and telemetry parts (see the module notes).
    ptp_lines: list[str] = field(default_factory=list)
    telemetry_parts: dict[str, list[str]] = field(default_factory=dict)
    # Tunnel interfaces (see the module notes): number -> the lines inside it.
    tunnels: dict[int, list[str]] = field(default_factory=dict)
    # NAT and tracked objects (see the module notes).
    nat_lines: list[str] = field(default_factory=list)
    nat_sides: dict[str, set[str]] = field(default_factory=dict)
    nat_cleared: list[str] = field(default_factory=list)
    tracks: dict[int, list[str]] = field(default_factory=dict)
    track_up: set[int] = field(default_factory=set)
    # ePBR (see the module notes).
    epbr_services: dict[str, dict[str, Any]] = field(default_factory=dict)
    epbr_policies: dict[str, dict[str, Any]] = field(default_factory=dict)
    epbr_applied: dict[str, list[str]] = field(default_factory=dict)
    epbr_session_open: bool = False
    epbr_cleared: list[str] = field(default_factory=list)
    _epbr_saved: Any = None
    # IGMP snooping, NBM and multicast over VXLAN (see the module notes).
    mcast_lines: list[str] = field(default_factory=list)
    # Flex Links, VM Tracker and EVB (see the module notes).
    l2_lines: list[str] = field(default_factory=list)
    l2_ran: list[str] = field(default_factory=list)
    vmtracker_keys: dict[str, str] = field(default_factory=dict)
    flexlink_supported: bool = False
    # VXLAN tunnel encryption and VXLAN OAM (see the module notes).
    tunnel_encryption_supported: bool = False
    loop_detection_supported: bool = False
    te_lines: list[str] = field(default_factory=list)
    te_chains: dict[str, dict[str, list[str]]] = field(default_factory=dict)
    te_key_strings: dict[tuple[str, str], str] = field(default_factory=dict)
    ngoam_lines: list[str] = field(default_factory=list)
    # Stage E6: gRPC, NETCONF, NX-SDK, Smart Licensing and LDAP lines, as paths like
    # ``l2_lines``; ``nxsdk_apps`` are the NX-SDK application services the switch has.
    mgmt_lines: list[str] = field(default_factory=list)
    # The Switch-wide settings page (logging source, TCP, DNS, HTTP, XML server, ACL log level):
    # the lines as show running-config prints them, at the top level.
    sys_lines: list[str] = field(default_factory=list)
    # The Interface settings page (#164): the lines typed inside an interface or a port profile,
    # kept as paths ("interface Ethernet1/5 ; ip proxy-arp", "port-profile type ethernet web ;
    # mtu 9216"); a sub-interface or a profile with nothing in it is its own header.
    iface_lines: list[str] = field(default_factory=list)
    time_ranges: dict[str, list[str]] = field(default_factory=dict)
    nxsdk_apps: set[str] = field(default_factory=set)
    # Stage E7: the TWAMP server, flow analytics and maintenance mode settings as paths like
    # ``mgmt_lines`` ("ip sla server twamp ; port 1000", "flow exporter e1 ; dscp 46",
    # "system mode maintenance timeout 30"); RMON events and alarms by number; snapshots by
    # name (time, description); the mode the switch is in.
    mon_lines: list[str] = field(default_factory=list)
    rmon_events: dict[int, dict[str, Any]] = field(default_factory=dict)
    rmon_alarms: dict[int, dict[str, Any]] = field(default_factory=dict)
    snapshots: dict[str, tuple[str, str]] = field(default_factory=dict)
    maint_mode: str = "Normal"
    mon_ran: list[str] = field(default_factory=list)
    ngoam_key: str = ""
    ngoam_ran: list[str] = field(default_factory=list)
    ngoam_counts: dict[str, int] = field(
        default_factory=lambda: {"ping": 0, "traceroute": 0, "pathtrace": 0}
    )
    # AAA, key pairs, trustpoints, the SSH key and bootflash (see the module notes).
    aaa_lines: list[str] = field(default_factory=list)
    aaa_groups: dict[tuple[str, str], list[str]] = field(default_factory=dict)
    keypairs: dict[str, int] = field(default_factory=dict)
    trustpoints: dict[str, dict[str, Any]] = field(default_factory=dict)
    ssh_key: str = "rsa 2048"
    ssh_server_on: bool = True
    flash: dict[str, bytes] = field(
        default_factory=lambda: {
            "nxos.9.3.16.bin": b"running image",
            "nxos.7.0.3.I7.3.bin": b"old image",
            "backup_initial.cfg": b"hostname nexus-lab\n",
        }
    )
    impact_text: str = ""
    install_text: str = ""
    tech_text: bytes = b"`show switchname`\nnexus-lab\n" * 100
    # What the pretend SSH sessions ran, and whether they may sign in.
    session_commands: list[str] = field(default_factory=list)
    # What `run bash sudo sh /bootflash/nxray-switch/nxray-switch.sh <word>` prints, by the
    # first word after the tool's name (status, start, ...); a word with no entry prints the
    # shell's "No such file" for the tool, as on a switch the installer was never run on.
    on_switch_output: dict[str, str] = field(default_factory=dict)
    # When set, the CA fingerprint the pretend switch shows instead of the real one.
    ca_fingerprint: str = ""
    installs: list[str] = field(default_factory=list)
    # Switch admin (see the module notes).
    hostname: str = "nexus-lab"
    admin_lines: list[str] = field(default_factory=list)
    context_name_servers: list[tuple[str, str]] = field(default_factory=list)
    clock_sets: list[str] = field(default_factory=list)
    # When set, "clock set" is refused as NX-OS does while the clock follows NTP or PTP,
    # until "clock protocol none vdc 1" is in admin_lines.
    clock_set_needs_none: bool = False
    log_text: str = field(
        default_factory=lambda: FIXTURES.joinpath("show_logging_last_doc.txt").read_text()
    )
    # ACL and port security lines (see the module notes).
    security_lines: list[str] = field(default_factory=list)
    # Checkpoints: name -> (hostname, admin lines, security lines).
    checkpoints: dict[str, tuple[str, list[str], list[str]]] = field(default_factory=dict)
    # show startup-config; None: the running configuration as at the start.
    startup_text: str | None = None
    # Restarts over SSH, and whether the configuration was saved at each.
    reloads: int = 0
    saved_at_reload: list[bool] = field(default_factory=list)
    # The actions of the Commands page the switch ran (admin only), as typed.
    actions_ran: list[str] = field(default_factory=list)
    # show ip dhcp snooping binding, as text (after Cisco's guide).
    binding_text: str = field(
        default_factory=lambda: FIXTURES.joinpath("show_ip_dhcp_snooping_binding.txt").read_text()
    )
    # What the switch prints after a rollback; contains "failed" to refuse it.
    rollback_text: str = "Rollback completed successfully.\n"
    # sFlow, while the sflow feature is on: rate, collector, vrf, port, agent and
    # sources (front ports and port-channels sampled). ``show sflow`` prints it as
    # text, as recorded on cisco-25gb (a port-channel source not yet recorded).
    # As there, a port in a port-channel is refused as a source.
    sflow: dict[str, Any] = field(default_factory=dict)
    _copying: bool = False

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    def roles_of(self, user: str) -> set[str]:
        return {self.users[user][1], *self.extra_roles.get(user, set())}

    def handle(self, request: httpx.Request) -> httpx.Response:
        if not self.reachable:
            raise httpx.ConnectError("connection refused", request=request)
        if self.nxapi_frozen:
            raise httpx.ReadTimeout("timed out", request=request)
        user = self._authenticate(request)
        if user is None:
            return httpx.Response(401, text="Unauthorized")
        self.signed_in.add(user)
        entries = json.loads(request.content)
        self.requests.append([entry["params"]["cmd"] for entry in entries])
        replies: list[dict[str, Any]] = []
        context: tuple[str, str] | None = None  # ("interface", name) or ("vlan", number)
        for entry in entries:
            ident = entry["id"]
            if replies and "error" in replies[-1]:
                replies.append(_error(ident, "Command not ran due to previous failures"))
                continue
            if entry.get("method") == "cli_ascii":
                reply = self._ascii(user, entry["params"]["cmd"], ident)
            else:
                reply, context = self._run(user, entry["params"]["cmd"], ident, context)
            replies.append(reply)
        status = 500 if any("error" in reply for reply in replies) else 200
        return httpx.Response(status, json=replies[0] if len(replies) == 1 else replies)

    def _authenticate(self, request: httpx.Request) -> str | None:
        header = request.headers.get("authorization", "")
        if not header.startswith("Basic "):
            return None
        name, _, password = base64.b64decode(header[6:]).decode().partition(":")
        known = self.users.get(name)
        return name if known and known[0] == password else None

    # ---- NX-API -------------------------------------------------------------

    def _role_allows(self, user: str, entity: str, interface: str | None) -> bool:
        for name in self.roles_of(user):
            role = self.roles.get(name)
            if role is None:
                continue
            if interface is not None and role.interface_policy_deny:
                if not role.names(interface):
                    continue
            if entity in ("interface", "vlan", "vrf context"):
                # The broad role's one permit ("conf t ; *") covers entering any of them.
                if "conf t ; *" in role.entities or any(
                    e.startswith(f"conf t ; {entity} * ; ") for e in role.entities
                ):
                    return True
            elif entity in role.entities:
                return True
        return False

    def _role_matches(self, user: str, path: str, interface: str | None) -> bool:
        """Whether a rule of the account's roles covers ``path`` ("conf t ; router ospf
        core ; router-id 1.1.1.1"): "*" stands for anything, and a rule naming a mode
        covers every line inside it."""
        for name in self.roles_of(user):
            role = self.roles.get(name)
            if role is None:
                continue
            if interface is not None and role.interface_policy_deny and not role.names(interface):
                continue
            for entity in role.entities:
                pattern = re.escape(entity).replace(r"\*", ".*")
                if re.fullmatch(pattern, path):
                    return True
        return False

    def _feature_on(self, name: str | None) -> bool:
        if name == "mpls":  # what MPLS on an interface needs: either way of handing out labels
            return self._feature_on("mpls_static") or self._feature_on("segment-routing")
        return name is None or self.feature_state.get(name, False)

    def _record(self, path: str, kept: list[str] | None = None) -> None:
        """Keep a protocol line; its "no" form removes it and everything under it.
        ``kept`` is the list to keep it in (the protocol lines when not given)."""
        lines = self.protocol_lines if kept is None else kept
        parts = path.split(" ; ")
        last = parts[-1]
        if last.startswith("no "):
            gone = " ; ".join([*parts[:-1], last[3:]])
            lines[:] = [
                line
                for line in lines
                if line != gone
                and not line.startswith(gone + " ; ")
                and not line.startswith(gone + " ")
            ]
        elif path not in lines:
            lines.append(path)

    def _spanning_tree(
        self, user: str, is_admin: bool, cmd: str, ident: int, context: tuple[str, str] | None
    ) -> tuple[dict[str, Any], tuple[str, str] | None] | None:
        """A spanning tree line, or None when ``cmd`` is not one. As proven on
        cisco-25gb: the role's "conf t ; spanning-tree *" rule covers the MST
        region's submode, the interface rules every port line."""
        kind = context[0] if context else None
        interface = context[1] if context and kind == "interface" else None
        if kind == "stp-mst" and context:
            path = f"{context[1]} ; {cmd}"
        elif interface is not None and cmd.removeprefix("no ").startswith("spanning-tree "):
            path = f"interface {interface} ; {cmd}"
        elif kind is None and cmd.removeprefix("no ").startswith("spanning-tree "):
            path = cmd
        else:
            return None
        if not (is_admin or self._role_matches(user, f"conf t ; {path}", interface)):
            return _error(ident, "% Permission denied for the role\n"), context
        self._record(path, self.stp_lines)
        if cmd == "spanning-tree mst configuration":
            return _ok(ident, None), ("stp-mst", cmd)
        return _ok(ident, None), context

    def _vpc(
        self, user: str, is_admin: bool, cmd: str, ident: int, context: tuple[str, str] | None
    ) -> tuple[dict[str, Any], tuple[str, str] | None] | None:
        """A vPC line, or None when ``cmd`` is not one. The role's "conf t ; vpc
        domain *" rule covers every line inside the domain, "conf t ; interface * ;
        vpc *" the port-channel lines. Needs ``feature vpc``, as on the switch."""
        kind = context[0] if context else None
        interface = context[1] if context and kind == "interface" else None
        bare = cmd.removeprefix("no ")
        if kind == "vpc-domain" and context:
            path = f"{context[1]} ; {cmd}"
        elif interface is not None and re.fullmatch(r"vpc( .+)?", bare):
            path = f"interface {interface} ; {cmd}"
        elif kind is None and re.fullmatch(r"vpc domain \d+", bare):
            path = cmd
        else:
            return None
        if not self._feature_on("vpc"):
            return _error(ident, "% Invalid command at '^' marker.\n"), context
        if not (is_admin or self._role_matches(user, f"conf t ; {path}", interface)):
            return _error(ident, "% Permission denied for the role\n"), context
        self._record(path, self.vpc_lines)
        if kind is None and not cmd.startswith("no "):
            return _ok(ident, None), ("vpc-domain", cmd)
        return _ok(ident, None), context

    def _monitor(
        self, user: str, is_admin: bool, cmd: str, ident: int, context: tuple[str, str] | None
    ) -> tuple[dict[str, Any], tuple[str, str] | None] | None:
        """A monitor session line, or None when ``cmd`` is not one. A session is entered
        with its type (``type erspan-source`` for ERSPAN), as on cisco-25gb, where a plain
        ``monitor session N`` is a local session and ERSPAN lines are refused in it."""
        kind = context[0] if context else None
        interface = context[1] if context and kind == "interface" else None
        bare = cmd.removeprefix("no ")
        if kind == "monitor-session" and context:
            if re.fullmatch(r"(?:no )?(?:erspan-id|destination ip|vrf|ip ttl|ip dscp).*", cmd):
                if "erspan" not in context[1]:
                    return _error(ident, "ERROR: ssn type incorrect\n"), context
            path = f"{context[1]} ; {cmd}"
        elif interface is not None and bare == "switchport monitor":
            path = f"interface {interface} ; {cmd}"
        elif kind is None and re.fullmatch(r"monitor session \d+( type erspan-source)?", bare):
            path = cmd
        elif kind is None and bare.startswith("monitor erspan origin "):
            path = cmd
        else:
            return None
        if not (is_admin or self._role_matches(user, f"conf t ; {path}", interface)):
            return _error(ident, "% Permission denied for the role\n"), context
        self._record(path, self.monitor_lines)
        if kind is None and cmd.startswith("monitor session "):
            return _ok(ident, None), ("monitor-session", cmd)
        return _ok(ident, None), context

    _QOS_TOP = re.compile(
        r"(?:no )?(?:class-map type (?:qos|network-qos|queuing|control-plane)"
        r"(?: match-(?:any|all))? \S+"
        r"|policy-map type (?:qos|queuing|network-qos|control-plane) \S+|table-map \S+)"
    )

    _PFC = re.compile(
        r"(?:no )?priority-flow-control (?:mode (?:on|off|auto)|watch-dog-interval(?: on| off)?"
        r"|override-interface mode off)"
    )

    def _pfc(
        self, user: str, is_admin: bool, cmd: str, ident: int, context: tuple[str, str] | None
    ) -> tuple[dict[str, Any], tuple[str, str] | None] | None:
        """A priority-flow-control line, at the top or inside an interface, or None."""
        if not self._PFC.fullmatch(cmd):
            return None
        interface = context[1] if context and context[0] == "interface" else None
        path = f"interface {interface} ; {cmd}" if interface else cmd
        if not (is_admin or self._role_matches(user, f"conf t ; {path}", interface)):
            return _error(ident, "% Permission denied for the role\n"), context
        self._record(path, self.pfc_lines)
        return _ok(ident, None), context

    _UDLD_TOP = re.compile(r"udld message-time \d+|(?:no )?udld aggressive")
    _UDLD_PORT = re.compile(r"(?:no )?udld (?:enable|disable|aggressive)")
    _VTP_TOP = re.compile(
        r"vtp mode (?:transparent|off)|vtp domain \S+|vtp version [12]|vtp password \S+"
        r"|no vtp password"
    )
    _VTP_PORT = re.compile(r"(?:no )?vtp")
    _DOT1X_TOP = re.compile(
        r"(?:no )?aaa (?:authentication|accounting) dot1x default group \S+"
        r"|(?:no )?dot1x (?:system-auth-control|radius-accounting)|dot1x mac-move (?:permit|deny)"
    )
    _DOT1X_PORT = re.compile(
        r"dot1x port-control (?:auto|force-authorized|force-unauthorized)"
        r"|dot1x host-mode (?:single-host|multi-host|multi-auth)"
        r"|no dot1x (?:port-control|host-mode|mac-auth-bypass|max-req|max-reauth-req)"
        r"|(?:no )?dot1x (?:pae authenticator|re-authentication)"
        r"|dot1x mac-auth-bypass(?: eap)?"
        r"|dot1x timeout [a-z-]+ \d+|no dot1x timeout [a-z-]+"
        r"|dot1x max-(?:reauth-)?req \d+"
    )

    def _edge(
        self, user: str, is_admin: bool, cmd: str, ident: int, context: tuple[str, str] | None
    ) -> tuple[dict[str, Any], tuple[str, str] | None] | None:
        """A UDLD, VTP or 802.1X line, at the top or inside an interface, or None."""
        interface = context[1] if context and context[0] == "interface" else None
        for feature, top, port, kept in (
            ("udld", self._UDLD_TOP, self._UDLD_PORT, self.udld_lines),
            ("vtp", self._VTP_TOP, self._VTP_PORT, self.vtp_lines),
            ("dot1x", self._DOT1X_TOP, self._DOT1X_PORT, self.dot1x_lines),
        ):
            if not (port if interface else top).fullmatch(cmd):
                continue
            path = f"interface {interface} ; {cmd}" if interface else cmd
            if not self._feature_on(feature):
                return _error(ident, "% Invalid command at '^' marker.\n"), context
            if not (is_admin or self._role_matches(user, f"conf t ; {path}", interface)):
                return _error(ident, "% Permission denied for the role\n"), context
            self._record(path, kept)
            return _ok(ident, None), context
        return None

    _SLA_MEASURE = re.compile(r"(?:icmp-echo|udp-echo|udp-jitter|tcp-connect|dns|http get) .+")
    _SLA_TOP = re.compile(
        r"(?:no )?ip sla schedule (\d+).*|(?:no )?ip sla reaction-configuration (\d+) react .+"
        r"|(?:no )?ip sla reaction-trigger (\d+) \d+"
    )

    def _sla_running(self, entry: str) -> bool:
        return any(line.startswith(f"ip sla schedule {entry} ") for line in self.sla_lines)

    def _ip_sla(
        self, user: str, is_admin: bool, cmd: str, ident: int, context: tuple[str, str] | None
    ) -> tuple[dict[str, Any], tuple[str, str] | None] | None:
        """An IP SLA line: an entry (``ip sla N``) and the lines inside it, a schedule, a
        reaction or a reaction trigger; None when ``cmd`` is not one."""
        kind = context[0] if context else None
        entry = context[1] if context and kind == "ip-sla" else ""
        top = re.fullmatch(r"(no )?ip sla (\d+)", cmd)
        if not (top or entry or self._SLA_TOP.fullmatch(cmd)):
            return None
        if not self._feature_on("sla_sender"):
            return _error(ident, "% Invalid command at '^' marker.\n"), context
        path = f"ip sla {entry} ; {cmd}" if entry else cmd
        if not (is_admin or self._role_matches(user, f"conf t ; {path}", None)):
            return _error(ident, "% Permission denied for the role\n"), context
        if top and top.group(1):
            number = top.group(2)
            self.sla_lines[:] = [
                line
                for line in self.sla_lines
                if not re.match(
                    rf"ip sla (?:schedule |reaction-configuration |reaction-trigger )?{number}\b",
                    line,
                )
            ]
            return _ok(ident, None), None
        if top:
            if self._sla_running(top.group(2)):
                return (
                    _error(ident, "Entry already running and cannot be modified\n"),
                    context,
                )
            return _ok(ident, None), ("ip-sla", top.group(2))
        if entry:
            measured = any(line.startswith(f"ip sla {entry} ; ") for line in self.sla_lines)
            if bool(self._SLA_MEASURE.fullmatch(cmd)) == measured:
                return _error(ident, "% Invalid command at '^' marker.\n"), context
        self._record(path, self.sla_lines)
        return _ok(ident, None), context

    def sla_config_text(self) -> str:
        """``show running-config sla sender``: the entries, then the other lines."""
        out = ["feature sla sender", ""]
        entries: dict[str, list[str]] = {}
        for line in self.sla_lines:
            if " ; " in line:
                place, inner = line.split(" ; ", 1)
                entries.setdefault(place, []).append(inner)
        for place, inner in entries.items():
            out += [place, f"  {inner[0]}", *(f"    {line}" for line in inner[1:])]
        out += [line for line in self.sla_lines if " ; " not in line]
        return "\n".join(out) + "\n"

    _ERRDISABLE = re.compile(
        r"(?:no )?errdisable (?:recovery cause \S+|detect cause \S+)"
        r"|errdisable recovery interval \d+"
    )

    def _automation(
        self, user: str, is_admin: bool, cmd: str, ident: int, context: tuple[str, str] | None
    ) -> tuple[dict[str, Any], tuple[str, str] | None] | None:
        """An errdisable, Call Home, scheduler or EEM line, or None when ``cmd`` is not one."""
        kind = context[0] if context else None
        place = context[1] if context else ""
        if kind in ("callhome", "sched-job", "sched-schedule", "eem-applet"):
            if cmd == "exit":
                return _ok(ident, None), None
            path = f"{place} ; {cmd}"
        elif self._ERRDISABLE.fullmatch(cmd) or cmd == "callhome":
            path = cmd
        elif re.fullmatch(
            r"(?:no )?scheduler (?:job|schedule) name \S+|scheduler logfile size \d+", cmd
        ):
            path = cmd
        elif re.fullmatch(
            r"(?:no )?event manager (?:applet \S+(?: override \S+)?|environment \S+.*)", cmd
        ):
            path = cmd
        else:
            return None
        top = path.split(" ; ")[0]
        if not (is_admin or self._role_matches(user, f"conf t ; {path}", None)):
            return _error(ident, "% Permission denied for the role\n"), context
        if top.startswith(("scheduler", "no scheduler")) and not self._feature_on("scheduler"):
            return _error(ident, "% Invalid command at '^' marker.\n"), context
        if cmd == "callhome":
            return _ok(ident, None), ("callhome", "callhome")
        if re.fullmatch(r"scheduler job name \S+", cmd):
            if any(line.startswith(cmd + " ; ") or line == cmd for line in self.scheduler_lines):
                return _error(ident, "Error: job exists\n"), context
            self.scheduler_lines.append(cmd)
            return _ok(ident, None), ("sched-job", cmd)
        if re.fullmatch(r"scheduler schedule name \S+", cmd):
            if cmd not in self.scheduler_lines:
                self.scheduler_lines.append(cmd)
            return _ok(ident, None), ("sched-schedule", cmd)
        if re.fullmatch(r"event manager applet \S+(?: override \S+)?", cmd):
            if cmd not in self.eem_lines:
                self.eem_lines.append(cmd)
            return _ok(ident, None), ("eem-applet", cmd)
        if kind == "sched-job":
            self.scheduler_lines.append(path)  # a job keeps every line, repeats too
            return _ok(ident, None), context
        kept = {
            "errdisable": self.errdisable_lines,
            "callhome": self.callhome_lines,
            "scheduler": self.scheduler_lines,
            "no scheduler": self.scheduler_lines,
            "event manager": self.eem_lines,
            "no event manager": self.eem_lines,
            "no errdisable": self.errdisable_lines,
        }
        target = next(lines for word, lines in kept.items() if top.startswith(word))
        self._record(path, target)
        return _ok(ident, None), context

    def callhome_config_text(self) -> str:
        """``show running-config callhome``: the lines typed inside ``callhome``."""
        inner = [line.split(" ; ", 1)[1] for line in self.callhome_lines if " ; " in line]
        return "\nversion 9.3(16)\ncallhome\n" + "".join(f"  {line}\n" for line in inner)

    def eem_config_text(self) -> str:
        """``show running-config eem``: each applet with its lines, then the variables."""
        out = ["", "version 9.3(16)"]
        for line in self.eem_lines:
            if " ; " not in line and line.startswith("event manager applet "):
                out.append(line)
                out += [
                    "  " + inner.split(" ; ", 1)[1]
                    for inner in self.eem_lines
                    if inner.startswith(line + " ; ")
                ]
        out += [line for line in self.eem_lines if line.startswith("event manager environment ")]
        return "\n".join(out) + "\n"

    _PVLAN_VLAN = re.compile(
        r"(?:no )?private-vlan (?:primary|isolated|community)"
        r"|private-vlan association(?: remove)? [0-9,-]+|no private-vlan association"
    )
    _PVLAN_PORT = re.compile(
        r"(?:no )?switchport mode private-vlan (?:host|promiscuous|trunk promiscuous"
        r"|trunk secondary)"
        r"|switchport private-vlan host-association \d+ \d+"
        r"|no switchport private-vlan (?:host-association|mapping|mapping trunk"
        r"|trunk native vlan|association trunk \d+|trunk allowed vlan [0-9,-]+)"
        r"|switchport private-vlan mapping (?:trunk )?\d+ (?:remove )?[0-9,-]+"
        r"|switchport private-vlan association trunk \d+ \d+"
        r"|switchport private-vlan trunk (?:allowed vlan [0-9,-]+|native vlan \d+)"
    )
    _PVLAN_SVI = re.compile(r"private-vlan mapping(?: remove)? [0-9,-]+|no private-vlan mapping")

    def _pvlan(
        self, user: str, is_admin: bool, cmd: str, ident: int, context: tuple[str, str] | None
    ) -> tuple[dict[str, Any], tuple[str, str] | None] | None:
        """A private VLAN line inside a VLAN, a port or a VLAN interface, or None."""
        kind, name = context if context else ("", "")
        if kind == "vlan" and self._PVLAN_VLAN.fullmatch(cmd):
            path, interface = f"vlan {name} ; {cmd}", None
        elif kind == "interface" and name.startswith("Vlan") and self._PVLAN_SVI.fullmatch(cmd):
            path, interface = f"interface {name} ; {cmd}", name
        elif kind == "interface" and self._PVLAN_PORT.fullmatch(cmd):
            path, interface = f"interface {name} ; {cmd}", name
        else:
            return None
        if not self._feature_on("private-vlan"):
            return _error(ident, "% Invalid command at '^' marker.\n"), context
        if not (is_admin or self._role_matches(user, f"conf t ; {path}", interface)):
            return _error(ident, "% Permission denied for the role\n"), context
        self._record(path, self.pvlan_lines)
        return _ok(ident, None), context

    def _qos(
        self, user: str, is_admin: bool, cmd: str, ident: int, context: tuple[str, str] | None
    ) -> tuple[dict[str, Any], tuple[str, str] | None] | None:
        """A QoS line, or None when ``cmd`` is not one. A class-map or policy-map is entered
        by its full line ("policy-map type qos p"), a class inside a policy-map by ``class``
        (``class type queuing c-out-8q-q3`` for queuing); the lines are kept under the path
        they were typed at, as on the switch."""
        kind = context[0] if context else None
        interface = context[1] if context and kind == "interface" else None
        bare = cmd.removeprefix("no ")
        if self._QOS_TOP.fullmatch(cmd) or (
            kind is None and bare in ("system qos", "control-plane", "control-plane dynamic")
        ):
            path, enters = cmd, not cmd.startswith("no ")
        elif kind == "qos" and context:
            top = context[1].split(" ; ")[0]
            if not top.startswith("policy-map") and bare.startswith("class "):
                return _error(ident, "% Invalid command\n"), context
            if re.fullmatch(r"(?:no )?class (?:type (?:network-qos|queuing) )?\S+", cmd):
                path, enters = f"{top} ; {cmd}", not cmd.startswith("no ")
            else:
                path, enters = f"{context[1]} ; {cmd}", False
        elif interface is not None and re.fullmatch(
            r"(?:no )?service-policy type qos input \S+", cmd
        ):
            path, enters = f"interface {interface} ; {cmd}", False
        else:
            return None
        if not (is_admin or self._role_matches(user, f"conf t ; {path}", interface)):
            return _error(ident, "% Permission denied for the role\n"), context
        # The mode is part of making a class-map only: "no class-map type qos x" removes it.
        self._record(re.sub(r" match-(?:any|all)", "", path), self.qos_lines)
        if enters:
            return _ok(ident, None), ("qos", path)
        return _ok(ident, None), context

    def monitor_config(self) -> str:
        """``show running-config monitor`` from the lines entered."""
        out: list[str] = []
        for line in self.monitor_lines:
            if line.startswith("monitor erspan"):
                out.append(line)
        return "\n".join(out) + ("\n" if out else "")

    def _inside_rule(self, user: str, path: str, interface: str | None) -> bool:
        """Whether a rule of the account's roles names a command inside ``path`` (a mode
        a line can be typed in): the switch lets the account enter a mode then, as it does
        for a VLAN or VRF."""
        depth = len(path.split(" ; "))
        for name in self.roles_of(user):
            role = self.roles.get(name)
            if role is None:
                continue
            if interface is not None and role.interface_policy_deny and not role.names(interface):
                continue
            for entity in role.entities:
                parts = entity.split(" ; ")
                if len(parts) > depth:
                    pattern = re.escape(" ; ".join(parts[:depth])).replace(r"\*", ".*")
                    if re.fullmatch(pattern, path):
                        return True
        return False

    def _vxlan(
        self, user: str, is_admin: bool, cmd: str, ident: int, context: tuple[str, str] | None
    ) -> tuple[dict[str, Any], tuple[str, str] | None] | None:
        """A VXLAN or EVPN line, or None when ``cmd`` is not one. Needs ``feature nve``
        (and ``feature fabric forwarding`` for the anycast gateway MAC), as on the
        switch. The role's "conf t ; interface nve*" rule covers every line inside the
        NVE interface, "conf t ; evpn*" the evpn block."""
        bare = cmd.removeprefix("no ")
        undo = cmd.startswith("no ")
        kind = context[0] if context else None
        parent = context[1] if context and kind == "vxlan" else None
        denied = _error(ident, "% Permission denied for the role\n")
        invalid = _error(ident, "% Invalid command at '^' marker.\n")

        def allowed(path: str, interface: str | None = None, entering: bool = False) -> bool:
            full = f"conf t ; {path}"
            return (
                is_admin
                or self._role_matches(user, full, interface)
                or (entering and self._inside_rule(user, full, interface))
            )

        # Top-level lines.
        if re.fullmatch(r"nv overlay evpn", bare):
            if not self._feature_on("nve"):
                return invalid, context
            if not allowed(cmd):
                return denied, context
            self._record(cmd, self.vxlan_lines)
            return _ok(ident, None), context
        if match := re.fullmatch(r"fabric forwarding anycast-gateway-mac \S+", bare):
            if not self._feature_on("hmm"):
                return invalid, context
            if not allowed(cmd):
                return denied, context
            self._record(cmd, self.vxlan_lines)
            return _ok(ident, None), context
        if match := re.fullmatch(r"interface (nve\d+)", bare):
            name = match.group(1)
            if not self._feature_on("nve"):
                return invalid, context
            if not is_admin and not any(
                (r := self.roles.get(n)) and r.names(name) for n in self.roles_of(user)
            ):
                return _error(ident, "% Interface permission denied\n"), None
            if not allowed(cmd, name, entering=True):
                return denied, None
            self._record(cmd, self.vxlan_lines)
            if undo:
                return _ok(ident, None), None
            if f"interface {name}" not in self.vxlan_lines:
                self.vxlan_lines.append(f"interface {name}")
            return _ok(ident, None), ("vxlan", f"interface {name}")
        if cmd == "evpn":
            if not self._feature_on("nve"):
                return invalid, context
            if not allowed("evpn", entering=True):
                return denied, None
            return _ok(ident, None), ("vxlan", "evpn")

        # A VLAN's or VRF's VNI lines (the VLAN and VRF come from the generic handlers).
        if kind == "vlan" and context and re.fullmatch(r"vn-segment( \d+)?", bare):
            if not self._feature_on("vnseg_vlan"):
                return invalid, context
            path = f"vlan {context[1]} ; {cmd}"
            if not allowed(path):
                return denied, context
            self._record(path, self.vxlan_lines)
            return _ok(ident, None), context
        if (
            kind == "vrf"
            and context
            and (
                re.fullmatch(r"vni \d+", bare)
                or re.fullmatch(r"rd \S+", bare)
                or re.fullmatch(r"address-family ipv[46] unicast", cmd)
            )
        ):
            path = f"vrf context {context[1]} ; {cmd}"
            if not allowed(path, entering=True):
                return denied, context
            if cmd.startswith("address-family"):
                self.vxlan_lines.append(path) if path not in self.vxlan_lines else None
                return _ok(ident, None), ("vxlan", path)
            self._record(path, self.vxlan_lines)
            return _ok(ident, None), context

        # Lines inside a mode this handler entered.
        if parent is None:
            return None
        path = f"{parent} ; {cmd}"
        nested = re.fullmatch(r"member vni \d+(?: associate-vrf)?|vni \d+ l2", cmd)
        if cmd in ("shutdown", "no shutdown") and parent.startswith("interface nve"):
            if not allowed(path, parent.split()[1]):
                return denied, context
            self.vxlan_lines[:] = [
                line
                for line in self.vxlan_lines
                if line not in (f"{parent} ; shutdown", f"{parent} ; no shutdown")
            ]
            self.vxlan_lines.append(path)
            return _ok(ident, None), context
        interface = parent.split()[1] if parent.startswith("interface nve") else None
        if not allowed(path, interface, entering=bool(nested)):
            return denied, context
        self._record(path, self.vxlan_lines)
        if nested:
            if path not in self.vxlan_lines:
                self.vxlan_lines.append(path)
            return _ok(ident, None), ("vxlan", path)
        return _ok(ident, None), context

    def vxlan_config(self) -> str:
        """``show running-config vxlan`` from the lines entered, nested by their paths."""
        out = (
            ["feature nv overlay", "feature vn-segment-vlan-based", ""]
            if self._feature_on("nve")
            else []
        )
        shown: list[str] = []
        for path in self.vxlan_lines:
            parts = path.split(" ; ")
            for depth in range(len(parts)):
                key = " ; ".join(parts[: depth + 1])
                if key not in shown:
                    shown.append(key)
                    out.append("  " * depth + parts[depth])
        return "\n".join(out) + ("\n" if out else "")

    def vpc_config(self) -> str:
        """``show running-config vpc`` from the lines entered."""
        out = ["feature vpc", ""] if self._feature_on("vpc") else []
        domain = [p for p in self.vpc_lines if p.startswith("vpc domain ")]
        for place in dict.fromkeys(p.split(" ; ")[0] for p in domain):
            out.append(place)
            out += [f"  {p.split(' ; ', 1)[1]}" for p in domain if p.startswith(place + " ; ")]
        ports: dict[str, list[str]] = {}
        for p in self.vpc_lines:
            if p.startswith("interface "):
                place, line = p.split(" ; ", 1)
                ports.setdefault(place, []).append(line)
        for place, lines in ports.items():
            out += [place, *(f"  {line}" for line in lines)]
        return "\n".join(out) + ("\n" if out else "")

    def stp_config(self) -> str:
        """``show running-config spanning-tree`` from the lines entered: the top-level
        ones, then the MST region's, then each port's."""
        top = [
            p for p in self.stp_lines if " ; " not in p and p != "spanning-tree mst configuration"
        ]
        region = [
            p.split(" ; ", 1)[1]
            for p in self.stp_lines
            if p.startswith("spanning-tree mst configuration ; ")
        ]
        out = list(top)
        if region:
            out += ["spanning-tree mst configuration", *(f"  {line}" for line in region)]
        ports: dict[str, list[str]] = {}
        for p in self.stp_lines:
            if p.startswith("interface "):
                place, line = p.split(" ; ", 1)
                ports.setdefault(place, []).append(line)
        for place, lines in ports.items():
            out += [place, *(f"  {line}" for line in lines)]
        return "\n".join(out) + ("\n" if out else "")

    def _ascii(self, user: str, cmd: str, ident: int) -> dict[str, Any]:
        """A ``cli_ascii`` request: ``show running-config spanning-tree`` and ``show
        running-config``, which the read-only account may run only once its role has
        the rule for it, and ``show logging last <n>``, which any account may."""
        if any(cmd.startswith(prefix) for prefix in self.reject):
            return _error(ident, f"% Rejected by the fake switch: {cmd}\n")
        if cmd == "terminal dont-ask":
            return {"jsonrpc": "2.0", "result": {"msg": ""}, "id": ident}
        words = tuple(cmd.split())
        if not cmd.startswith("show ") and any(
            (listed := step(words, group)) is not None and listed.complete
            for group in (ACTIONS, TROUBLESHOOT)
        ):
            # One of the actions, or debugging and troubleshooting commands, the Commands
            # page lists: only an admin may run it.
            if "network-admin" not in self.roles_of(user):
                return _error(ident, "% Permission denied for the role\n")
            self.actions_ran.append(cmd)
            return {"jsonrpc": "2.0", "result": {"msg": self.texts.get(cmd, "")}, "id": ident}
        if extras := self._vxlan_extras_text(user, cmd, ident):
            return extras
        if cmd == "show sflow":
            if not self._feature_on("sflow"):
                return _error(ident, "% Invalid command at '^' marker.\n")
            return {"jsonrpc": "2.0", "result": {"msg": self.sflow_text()}, "id": ident}
        for feature in ("udld", "vtp", "dot1x"):
            if cmd.startswith(f"show {feature}"):
                if not self._feature_on(feature):
                    return _error(ident, "% Invalid command at '^' marker.\n")
                return {"jsonrpc": "2.0", "result": {"msg": self.texts.get(cmd, "")}, "id": ident}
        if reply := self._mgmt_ascii(cmd, ident):
            return reply
        if reply := self._mon_ascii(user, cmd, ident):
            return reply
        if cmd == "show feature-set":
            return {"jsonrpc": "2.0", "result": {"msg": self.feature_set_text()}, "id": ident}
        if cmd == "show running-config callhome":
            return {"jsonrpc": "2.0", "result": {"msg": self.callhome_config_text()}, "id": ident}
        if cmd == "show running-config eem":
            return {"jsonrpc": "2.0", "result": {"msg": self.eem_config_text()}, "id": ident}
        if cmd.startswith(("show callhome", "show interface status err-disabled")):
            return {"jsonrpc": "2.0", "result": {"msg": self.texts.get(cmd, "")}, "id": ident}
        if cmd == "show running-config sla sender":
            if not self._feature_on("sla_sender"):
                return _error(ident, "% Invalid command at '^' marker.\n")
            return {"jsonrpc": "2.0", "result": {"msg": self.sla_config_text()}, "id": ident}
        if cmd == "show ip igmp snooping mrouter":
            return {"jsonrpc": "2.0", "result": {"msg": self.texts.get(cmd, "")}, "id": ident}
        if cmd == "show interface switchport backup":
            if not self._feature_on("Flexlink"):
                return _error(ident, "% Invalid command\n")
            return {"jsonrpc": "2.0", "result": {"msg": self.backup_text()}, "id": ident}
        for feature, prefix in (("vmtracker", "show vmtracker"), ("evb", "show evb")):
            if cmd.startswith(prefix):
                if not self._feature_on(feature):
                    return _error(ident, "% Invalid command\n")
                return {"jsonrpc": "2.0", "result": {"msg": self.texts.get(cmd, "")}, "id": ident}
        if cmd == "show hardware access-list tcam region":
            return {"jsonrpc": "2.0", "result": {"msg": self.tcam_regions()}, "id": ident}
        if cmd == "show ip dhcp snooping binding":
            if not self._feature_on("dhcp"):
                return _error(ident, "% Invalid command at '^' marker.\n")
            return {"jsonrpc": "2.0", "result": {"msg": self.binding_text}, "id": ident}
        if re.fullmatch(r"show logging last \d+", cmd):
            wanted = int(cmd.split()[-1])
            lines = self.log_text.splitlines(keepends=True)[-wanted:]
            return {"jsonrpc": "2.0", "result": {"msg": "".join(lines)}, "id": ident}
        known = (
            "show running-config spanning-tree",
            "show running-config vpc",
            "show running-config monitor",
            "show running-config",
            "show startup-config",
            "show checkpoint summary",
        )
        if cmd not in known:
            return _error(ident, f"% Not recorded by the fake switch: {cmd}\n")
        if "network-admin" not in self.roles_of(user) and not self._role_matches(user, cmd, None):
            return _error(ident, "% Permission denied for the role\n")
        if cmd == "show startup-config":
            text = self.startup_text if self.startup_text is not None else self._start_config
        elif cmd == "show checkpoint summary":
            text = self.checkpoint_summary()
        else:
            text = {
                "show running-config spanning-tree": self.stp_config,
                "show running-config vpc": self.vpc_config,
                "show running-config monitor": self.monitor_config,
            }.get(cmd, self.running_config)()
        return {"jsonrpc": "2.0", "result": {"msg": text}, "id": ident}

    def running_config(self) -> str:
        """``show running-config``, with only what the fake switch keeps: the hostname,
        the switch admin lines, the VRFs and their name servers."""
        out = [
            "!Command: show running-config",
            "!Time: Sun Nov  1 10:00:00 2026",
            f"hostname {self.hostname}",
            *self.admin_lines,
        ]
        contexts = ["management", *self.vrfs]
        for vrf in contexts:
            servers = [a for a, v in self.context_name_servers if v == vrf]
            out.append(f"vrf context {vrf}")
            out += [f"  ip name-server {a}" for a in servers]
        places: dict[str, list[str]] = {}
        for path in self.security_lines:
            place, _, line = path.partition(" ; ")
            lines = places.setdefault(place, [])
            if line:
                lines.append(line)
        for place, lines in places.items():
            out += [place, *(f"  {line}" for line in lines)]
        out += self.tunnel_config()
        out += self.ptp_config()
        out += self.telemetry_config()
        out += self.nat_config()
        out += self.track_config()
        out += self.epbr_config()
        out += _nested(self.mcast_lines)
        out += _nested(self.l2_lines)
        out += _nested(self.mgmt_lines)
        out += self.sys_lines
        out += _nested(self.iface_lines)
        for name, entries in self.time_ranges.items():
            out += [f"time-range {name}", *(f"  {10 * (n + 1)} {e}" for n, e in enumerate(entries))]
        out += self.te_config()
        out += _nested(self.ngoam_lines)
        out += _nested(
            [
                p
                for p in self.protocol_lines
                if p.startswith("router bgp ") or p == "ip pim evpn-border-leaf"
            ]
        )
        out += _nested(
            [p for p in self.protocol_lines if p.startswith(("itd ", "mpls ", "segment-routing"))]
            + [p for p in self.protocol_lines if p.endswith(" ; mpls ip forwarding")]
        )
        return "\n".join(out) + "\n" + self.vxlan_config()

    def __post_init__(self) -> None:
        self._start_config = self.running_config()

    def checkpoint_summary(self) -> str:
        """``show checkpoint summary``, as Cisco's guide shows it."""
        out = ["User Checkpoint Summary", "-" * 80]
        for number, name in enumerate(self.checkpoints, start=1):
            out += [
                f"{number}) {name}:",
                "Created by nxray",
                "Created at Sun, 10:00:00 01 Nov 2026",
                "Size is 1,234 bytes",
                "Description: None",
                "",
            ]
        return "\n".join(out) + "\n"

    _LOOPBACK_LINES = re.compile(
        r"description .+|no description|shutdown|no shutdown"
        r"|(?:no )?ip address \S+(?: secondary)?|(?:no )?ipv6 address \S+"
        r"|(?:no )?vrf member \S+"
    )

    def _loopback(
        self, user: str, is_admin: bool, cmd: str, ident: int, context: tuple[str, str] | None
    ) -> tuple[dict[str, Any], tuple[str, str] | None] | None:
        """``interface loopbackN``, its ``no`` form and the lines inside one, or None."""
        denied = _error(ident, "% Permission denied for the role\n")
        if match := re.fullmatch(r"(no )?interface loopback(\d+)", cmd):
            undo, number = match.group(1), int(match.group(2))
            if number > 1023:
                return _error(ident, "Invalid interface format\n"), None
            name = f"loopback{number}"
            if not is_admin and not any(
                (r := self.roles.get(n)) and (not r.interface_policy_deny or r.names(name))
                for n in self.roles_of(user)
                if n in self.roles
            ):
                return _error(ident, "% Interface permission denied\n"), None
            if not (is_admin or self._role_matches(user, f"conf t ; {cmd}", name)):
                return denied, None
            if undo:
                self.port_state.pop(name, None)
                return _ok(ident, None), None
            self.port_state.setdefault(name, {"routed": True, "admin_up": True, "loopback": True})
            return _ok(ident, None), ("loopback", name)
        if not context or context[0] != "loopback":
            return None
        name = context[1]
        if not self._LOOPBACK_LINES.fullmatch(cmd):
            return _error(ident, "% Invalid command at '^' marker.\n"), context
        if not (is_admin or self._role_matches(user, f"conf t ; interface {name} ; {cmd}", name)):
            return denied, context
        state = self.port_state[name]
        undo = cmd.startswith("no ")
        bare = cmd.removeprefix("no ")
        if bare.startswith("description"):
            state["desc"] = "" if undo else bare.split(" ", 1)[1]
        elif bare == "shutdown":
            state["admin_up"] = undo
        elif match := re.fullmatch(r"ip address (\S+) secondary", bare):
            found = state.setdefault("secondaries", [])
            if undo:
                if match.group(1) not in found:
                    return _error(ident, "% Address not found\n"), context
                found.remove(match.group(1))
            elif not state.get("ip"):
                return _error(ident, "% Configure the primary address first\n"), context
            elif match.group(1) not in found:
                found.append(match.group(1))
        elif match := re.fullmatch(r"ip address (\S+)", bare):
            address = ipaddress.IPv4Interface(match.group(1))
            if undo:
                if state.get("ip") != match.group(1):
                    return _error(ident, "% Address not found\n"), context
                state.pop("ip")
            elif address.ip == address.network.network_address and address.network.prefixlen < 31:
                # As on cisco-25gb.
                return _error(ident, f"All 0s host part is invalid: {match.group(1)}\n"), context
            else:
                state["ip"] = match.group(1)
        elif match := re.fullmatch(r"ipv6 address (\S+)", bare):
            found = state.setdefault("ipv6", [])
            if undo:
                if match.group(1) not in found:
                    return _error(ident, "% Address not found\n"), context
                found.remove(match.group(1))
            elif match.group(1) not in found:
                found.append(match.group(1))
        else:
            vrf = bare.split()[-1]
            if undo:
                if state.get("vrf", "default") != vrf:
                    return _error(ident, f"% {name} is not a member of VRF {vrf}\n"), context
                state.pop("vrf", None)
            elif vrf not in self.vrfs:
                return _error(ident, f"% VRF {vrf} does not exist\n"), context
            else:
                state["vrf"] = vrf
            _drop_l3(state)
            return _ok(ident, {"msg": f"Warning: Deleted all L3 config on interface {name}\n"}), (
                context
            )
        return _ok(ident, None), context

    # The tunnel lines, each with the part that names what it sets: setting one again
    # replaces the line with the same part.
    _TUNNEL_LINES = re.compile(
        r"(?P<key>description|tunnel mode|tunnel source|tunnel destination|tunnel use-vrf"
        r"|tunnel ttl|tunnel path-mtu-discovery age-timer|tunnel path-mtu-discovery min-mtu"
        r"|ip address|mtu|vrf member)(?: (?P<value>.+))?|(?P<state>(?:no )?shutdown)"
    )

    def _tunnel(
        self, user: str, is_admin: bool, cmd: str, ident: int, context: tuple[str, str] | None
    ) -> tuple[dict[str, Any], tuple[str, str] | None] | None:
        """``interface tunnel N``, its ``no`` form and the lines inside one, or None."""
        if match := re.fullmatch(r"(no )?interface tunnel ?(\d+)", cmd):
            if not self._feature_on("tunnel"):
                return _error(ident, "Invalid interface format\n"), None
            if not is_admin:
                return _error(ident, "% Interface permission denied\n"), None
            number = int(match.group(2))
            if match.group(1):
                self.tunnels.pop(number, None)
                return _ok(ident, None), None
            self.tunnels.setdefault(number, [])
            return _ok(ident, None), ("tunnel", str(number))
        if not context or context[0] != "tunnel":
            return None
        lines = self.tunnels[int(context[1])]
        undo = cmd.startswith("no ") and cmd != "no shutdown"
        line = self._TUNNEL_LINES.fullmatch(cmd.removeprefix("no ") if undo else cmd)
        if line is None:
            return _error(ident, "% Invalid command at '^' marker.\n"), context
        if line.group("state"):
            lines[:] = [kept for kept in lines if kept != "shutdown"]
            if cmd == "shutdown":
                lines.append("shutdown")
            return _ok(ident, None), context
        key = line.group("key")
        same = [kept for kept in lines if kept == key or kept.startswith(key + " ")]
        if undo:
            if not same:
                return _error(ident, "% Not configured\n"), context
            lines.remove(same[0])
            if key == "vrf member":
                lines[:] = [kept for kept in lines if not kept.startswith("ip address ")]
            return _ok(ident, None), context
        if line.group("value") is None:
            return _error(ident, "% Incomplete command\n"), context
        for kept in same:
            lines.remove(kept)
        if key == "vrf member":
            if line.group("value") not in self.vrfs:
                return _error(ident, f"% VRF {line.group('value')} does not exist\n"), context
            lines[:] = [kept for kept in lines if not kept.startswith("ip address ")]
        lines.append(cmd)
        return _ok(ident, None), context

    # The Switch-wide settings lines, as tried on cisco-25gb or built from ``show cli list``:
    # the pattern of a line, what replaces it when set again (a prefix; None: only the same
    # line), and whether its ``no`` form takes the value back (``no ip dns source-interface``
    # alone is a syntax error).
    _SYS_SETTINGS = (
        (r"logging source-interface \S+", "logging source-interface", False),
        # The power and fan lines: only network-admin may type them (#181).
        (r"power redundancy-mode (?:combined|insrc-redundant|ps-redundant)", None, False),
        (r"hardware fan-zone \d raise-speed \d+", None, False),
        (r"hardware fan-sprom", "hardware fan-sprom", False),
        (r"poweroff module \d+", None, False),
        (r"ip dns source-interface \S+", "ip dns source-interface", True),
        (r"ip http source-interface \S+", "ip http source-interface", True),
        (r"ip tcp path-mtu-discovery", "ip tcp path-mtu-discovery", False),
        (r"ip tcp mss \d+", "ip tcp mss", False),
        (r"ip tcp synwait-time \d+", "ip tcp synwait-time", False),
        (r"xml server max-session \d+", "xml server max-session", True),
        (r"xml server validate all", "xml server validate all", False),
        (r"acllog match-log-level \d+", "acllog match-log-level", True),
        (r"snmp ifmib ifalias long", "snmp ifmib ifalias long", False),
        (r"rate-limit cpu direction (?:input|output|both) pps \d+ action log", None, True),
        (r"hw-module logging onboard(?: \S+)?", None, False),
        (r"sockets local-port-range \d+ \d+", "sockets local-port-range", False),
        (r"ttag-marker-interval \d+", "ttag-marker-interval", False),
        (r"as-format asdot", "as-format asdot", False),
        (
            r"ip load-sharing address source-destination port source-destination(?: rotate \d+)?",
            "ip load-sharing address source-destination port source-destination",
            False,
        ),
        (r"system urpf disable", "system urpf disable", False),
        (r"system routing max-mode \S+", "system routing max-mode", False),
        (r"system default switchport", None, False),
        (r"system default switchport shutdown", None, False),
        (r"system vlan long-name", "system vlan long-name", False),
        (r"mac-learn disable", "mac-learn disable", False),
        (r"router-guard ip multicast switchports", None, False),
        (r"router-guard ipv6 multicast switchports", None, False),
        (r"l2protocol tunnel cos \d+", "l2protocol tunnel cos", False),
        (r"switching-mode \S+", "switching-mode", False),
        (r"hardware qos afd profile \S+", "hardware qos afd profile", False),
        (
            r"hardware profile buffer info poll-interval timer \d+",
            "hardware profile buffer info poll-interval timer",
            False,
        ),
        (
            r"hardware profile buffer info port-threshold threshold \d+",
            "hardware profile buffer info port-threshold threshold",
            False,
        ),
        (r"hardware ejector enable", "hardware ejector enable", False),
        (r"hardware multicast global-tx-span", "hardware multicast global-tx-span", False),
        (
            r"congestion-control random-detect forward-nonecn",
            "congestion-control random-detect forward-nonecn",
            False,
        ),
        (
            r"link-level-flow-control watch-dog-interval (?:on|off)",
            "link-level-flow-control watch-dog-interval",
            False,
        ),
        (r"fips mode enable", "fips mode enable", False),
        # A few of the other switch-wide lines (#161), each the way the page sends it: one
        # value kept, several kept (host names), and a boot line.
        (r"lldp timer \d+", "lldp timer", True),
        (
            r"port-channel load-balance \S+ \S+(?: rotate \d+)?(?: symmetric)?",
            "port-channel load-balance",
            False,
        ),
        (r"ip host \S+ \S+", None, False),
        (r"boot nxos bootflash:\S+", "boot nxos", False),
        # A management access line (#162) the broad role allows; the ``aaa`` lines it refuses
        # land in ``aaa_lines`` like the AAA page's.
        (r"ssh login-attempts \d+", "ssh login-attempts", True),
        # A few monitoring lines (#163): a facility's level (kept per facility), an NTP line with
        # a value, one without, and an SNMP value.
        (r"logging level aaa \d", "logging level aaa", False),
        (r"ntp authenticate", "ntp authenticate", False),
        (r"snmp-server packetsize \d+", "snmp-server packetsize", False),
        (r"event manager policy \S+", None, False),
    )

    def _time_range(
        self, user: str, is_admin: bool, cmd: str, ident: int, context: tuple[str, str] | None
    ) -> tuple[dict[str, Any], tuple[str, str] | None] | None:
        """``time-range NAME`` and its ``periodic`` lines, as probed on cisco-25gb: entering it
        makes it, entries are numbered 10, 20 ... and written with seconds, ``no time-range``
        deletes it."""
        if context and context[0] == "time-range":
            if cmd == "exit":
                return _ok(ident, None), None
            match = re.fullmatch(r"(no )?periodic (\S+) (\d\d:\d\d) to (\d\d:\d\d)", cmd)
            if not match:
                return None
            entry = f"periodic {match.group(2)} {match.group(3)}:00 to {match.group(4)}:00"
            entries = self.time_ranges[context[1]]
            entries[:] = [e for e in entries if e != entry]
            if not match.group(1):
                entries.append(entry)
            return _ok(ident, None), context
        match = re.fullmatch(r"(no )?time-range ([A-Za-z0-9._-]+)", cmd)
        if not match:
            return None
        if not (is_admin or self._role_matches(user, f"conf t ; {cmd}", None)):
            return _error(ident, "% Permission denied for the role\n"), context
        if match.group(1):
            self.time_ranges.pop(match.group(2), None)
            return _ok(ident, None), context
        self.time_ranges.setdefault(match.group(2), [])
        return _ok(ident, None), ("time-range", match.group(2))

    # Interface lines the fake switch keeps (#164): (pattern, key). A line with a key replaces the
    # one the place has with the same key; a line without one is kept once.
    _IFACE_LINES = (
        (r"ip proxy-arp", None),
        (r"ip redirects", None),
        (r"ip arp timeout \d+", "ip arp timeout"),
        (r"ip arp gratuitous (?:update|request|hsrp duplicate)", None),
        (r"link debounce(?: link-up)?(?: time \d+)?", "link debounce"),
        (r"switchport block (?:unicast|multicast)", None),
        (r"ipv6 mld query-interval \d+", "ipv6 mld query-interval"),
        (r"ipv6 nd prefix default(?: \d+ \d+| infinite infinite)?", "ipv6 nd prefix default"),
        (r"encapsulation dot1q \d+", "encapsulation dot1q"),
        (r"speed auto \d+(?: \d+)*", "speed"),
        (r"snmp trap link-status", None),
        (r"inherit port-profile \S+", None),
        (r"max-ports \d+", "max-ports"),
        (r"state enabled", None),
        (r"lacp max-bundle \d+", "lacp max-bundle"),
        # VLAN interfaces (#165).
        (r"autostate", None),
        (r"carrier-delay(?: msec)? \d+", "carrier-delay"),
        (r"ip drop-glean", None),
        (r"ip arp refresh-adj-on-mac-delete \d+", "ip arp refresh-adj-on-mac-delete"),
        (r"ipv6 nd local-proxy \S+ no-hw-flooding", None),
    )
    # What mgmt0 does not take: the switch's answer is "Invalid command".
    _IFACE_NOT_MGMT = (
        "ip proxy-arp",
        "ip arp gratuitous",
        "ip arp timeout",
        "link debounce",
        "switchport",
        "lacp",
    )

    def _iface_settings(
        self, user: str, is_admin: bool, cmd: str, ident: int, context: tuple[str, str] | None
    ) -> tuple[dict[str, Any], tuple[str, str] | None] | None:
        """Sub-interfaces, mgmt0, port profiles and the interface lines of ``_IFACE_LINES``
        inside an interface or a profile, or None. As on the switch, a line a place cannot
        take is "Invalid command", and a sub-interface exists only on a port or port-channel
        that is there."""
        denied = _error(ident, "% Permission denied for the role\n")
        invalid = _error(ident, "% Invalid command at '^' marker.\n")
        if context is None:
            if match := re.fullmatch(
                r"(no )?interface ((?:Ethernet\d+/\d+(?:/\d+)?|port-channel\d+)\.\d+)", cmd
            ):
                name = match.group(2)
                parent = name.split(".")[0]
                if parent not in [*self.port_names(), *(f"port-channel{n}" for n in self.channels)]:
                    return _error(ident, "% Invalid interface\n"), None
                if not (is_admin or self._role_matches(user, f"conf t ; {cmd}", parent)):
                    return denied, None
                header = f"interface {name}"
                if match.group(1):
                    self.iface_lines[:] = [
                        p for p in self.iface_lines if p.split(" ; ")[0] != header
                    ]
                    return _ok(ident, None), None
                if header not in self.iface_lines:
                    self.iface_lines.append(header)
                return _ok(ident, None), ("interface", name)
            if cmd == "interface mgmt0":
                return _ok(ident, None), ("interface", "mgmt0")
            if match := re.fullmatch(r"(no )?port-profile(?: type (\S+))? (\S+)", cmd):
                kind, name = match.group(2), match.group(3)
                header = f"port-profile type {kind} {name}" if kind else f"port-profile {name}"
                if not (is_admin or self._role_matches(user, f"conf t ; {cmd}", None)):
                    return denied, None
                if match.group(1):
                    self.iface_lines[:] = [
                        p for p in self.iface_lines if p.split(" ; ")[0] != header
                    ]
                    return _ok(ident, None), None
                if not any(p.split(" ; ")[0] == header for p in self.iface_lines):
                    self.iface_lines.append(header)
                return _ok(ident, None), ("port-profile", header)
            return None
        kind, name = context
        if kind not in ("interface", "port-profile"):
            return None
        bare = cmd.removeprefix("no ")
        for pattern, key in self._IFACE_LINES:
            if not (re.fullmatch(pattern, bare) or (cmd.startswith("no ") and bare == key)):
                continue
            if kind == "interface" and name == "mgmt0" and bare.startswith(self._IFACE_NOT_MGMT):
                return invalid, context
            place = name if kind == "port-profile" else f"interface {name}"
            if not (
                is_admin
                or self._role_matches(
                    user, f"conf t ; {place} ; {cmd}", name if kind == "interface" else None
                )
            ):
                return denied, context
            stem = key or bare
            self.iface_lines[:] = [
                p
                for p in self.iface_lines
                if not (
                    p.startswith(f"{place} ; ")
                    and (p == f"{place} ; {stem}" or p.startswith(f"{place} ; {stem} "))
                )
            ]
            if not cmd.startswith("no ") and place not in self.iface_lines:
                self.iface_lines.append(place)
            if not cmd.startswith("no "):
                self.iface_lines.append(f"{place} ; {bare}")
            return _ok(ident, None), context
        return None

    def _sys_setting(
        self, user: str, is_admin: bool, cmd: str, ident: int, context: tuple[str, str] | None
    ) -> tuple[dict[str, Any], tuple[str, str] | None] | None:
        """The Switch-wide settings lines and their ``no`` forms, and time ranges, or None."""
        if range_reply := self._time_range(user, is_admin, cmd, ident, context):
            return range_reply
        if context is not None:
            return None
        negated = cmd.startswith("no ")
        bare = cmd.removeprefix("no ")
        for pattern, key, needs_value in self._SYS_SETTINGS:
            whole = key is not None and bare == key
            if not (re.fullmatch(pattern, bare) or (negated and whole)):
                continue
            admin_only = bare.startswith(
                ("power redundancy-mode", "hardware fan-", "poweroff module")
            )
            if not (
                is_admin or (not admin_only and self._role_matches(user, f"conf t ; {cmd}", None))
            ):
                return _error(ident, "% Permission denied for the role\n"), context
            if negated and needs_value and whole:
                return _error(ident, "Syntax error while parsing\n"), context
            self.sys_lines[:] = [
                i for i in self.sys_lines if i != bare and not (key and i.startswith(key))
            ]
            if not negated:
                self.sys_lines.append(bare)
            return _ok(ident, None), context
        return None

    def _mpls_set(
        self, user: str, is_admin: bool, cmd: str, ident: int, context: tuple[str, str] | None
    ) -> tuple[dict[str, Any], tuple[str, str] | None] | None:
        """``install feature-set mpls``, ``feature-set mpls``, ``feature mpls static``,
        ``feature mpls segment-routing``, ``feature mpls l3vpn`` and their ``no`` forms, or
        None. As on cisco-25gb, the MPLS features are refused while vn-segment-vlan-based is
        on; the order and static MPLS and segment routing not being on together follow
        Cisco's guide (its wording of that refusal is not known)."""
        features = {
            "feature mpls static": "mpls_static",
            "feature mpls segment-routing": "segment-routing",
            "feature mpls l3vpn": "l3vpn",
        }
        if cmd.removeprefix("no ") not in (
            "install feature-set mpls",
            "feature-set mpls",
            *features,
        ):
            return None
        if not (is_admin or self._role_matches(user, f"conf t ; {cmd}", None)):
            return _error(ident, "% Permission denied for the role\n"), context
        refused = None
        if cmd == "install feature-set mpls":
            self.mpls_set = "installed" if self.mpls_set == "uninstalled" else self.mpls_set
        elif cmd == "no install feature-set mpls":
            if self.mpls_set == "enabled":
                refused = "Feature-set is enabled. Disable it first\n"
            else:
                self.mpls_set = "uninstalled"
        elif cmd == "feature-set mpls":
            if self.mpls_set == "uninstalled":
                refused = "Feature-set mpls is not installed\n"
            else:
                self.mpls_set = "enabled"
        elif cmd == "no feature-set mpls":
            if any(self._feature_on(name) for name in features.values()):
                refused = "Disable the mpls features first\n"
            elif self.mpls_set == "enabled":
                self.mpls_set = "installed"
        elif not cmd.startswith("no "):
            name = features[cmd]
            other = {"mpls_static": "segment-routing", "segment-routing": "mpls_static"}.get(name)
            if self.mpls_set != "enabled":
                refused = "% Invalid command at '^' marker.\n"
            elif self._feature_on("vnseg_vlan"):
                refused = "Please disable the vnseg_vlan / vn-segment-vlan-based feature first\n"
            elif other and self._feature_on(other):
                refused = "Static MPLS and segment routing cannot be enabled at the same time\n"
            else:
                self.feature_state[name] = True
        else:
            name = features[cmd[3:]]
            self.feature_state[name] = False
            if name == "mpls_static":
                self.protocol_lines[:] = [
                    p for p in self.protocol_lines if not p.startswith("mpls ")
                ]
            elif name == "segment-routing":
                self.protocol_lines[:] = [
                    p for p in self.protocol_lines if not p.startswith("segment-routing")
                ]
            if not self._feature_on("mpls"):
                self.protocol_lines[:] = [p for p in self.protocol_lines if "mpls ip" not in p]
        if refused:
            return _error(ident, refused), context
        return _ok(ident, None), context

    def feature_set_text(self) -> str:
        """``show feature-set``, laid out as Cisco's guide prints it."""
        return (
            "Feature Set Name      ID        State\n"
            "--------------------  --------  --------\n"
            "fcoe                  1         uninstalled\n"
            f"mpls                  4         {self.mpls_set}\n"
        )

    @staticmethod
    def _ptp_key(line: str) -> str:
        """What a PTP line sets, so setting it again replaces it: "ptp domain 5" ->
        "ptp domain"; unicast peers ("ptp master A") are each their own."""
        if match := re.match(r"ptp notification type \S+", line):
            return match.group(0)
        if line in ("ptp", "ptp management", "ptp correction-range logging"):
            return line
        if line.startswith(("ptp master ", "ptp slave ")):
            return line
        if line.startswith("ptp source "):
            return "ptp source"
        return line.rsplit(" ", 1)[0]

    def _ptp_ports(self) -> set[str]:
        return {line.split(" ; ")[0] for line in self.ptp_lines if line.endswith(" ; ptp")}

    def _ptp(
        self, user: str, is_admin: bool, cmd: str, ident: int, context: tuple[str, str] | None
    ) -> tuple[dict[str, Any], tuple[str, str] | None] | None:
        """A PTP line, at the top or inside a port, or None when ``cmd`` is not one."""
        undo = cmd.startswith("no ")
        line = cmd.removeprefix("no ")
        if line != "ptp" and not line.startswith("ptp "):
            return None
        interface = context[1] if context and context[0] == "interface" else None
        if interface is None and line == "ptp":
            return None  # "ptp" alone is a port line
        if not self._feature_on("ptp"):
            return _error(ident, "% Invalid command at '^' marker.\n"), context
        path = f"interface {interface} ; {cmd}" if interface else cmd
        if not (is_admin or self._role_matches(user, f"conf t ; {path}", interface)):
            return _error(ident, "% Permission denied for the role\n"), context
        place = f"interface {interface} ; " if interface else ""
        if interface is None and line.startswith("ptp source") and undo and self._ptp_ports():
            return _error(
                ident,
                "ERROR: There are still interfaces with PTP enabled. PTP source IP cannot be set "
                "to zero\n\n",
            ), context
        if interface and line == "ptp" and not undo:
            if not any(kept.startswith("ptp source ") for kept in self.ptp_lines):
                return _error(
                    ident,
                    "ERROR: PTP cannot be enabled on interface as PTP Source IP is not "
                    "configured\n\n",
                ), context
        if interface and line == "ptp role slave" and not undo:
            if f"{place}ptp transmission unicast" not in self.ptp_lines:
                return _error(
                    ident,
                    "ERROR: PTP slave-only role is not supported with PTP multicast "
                    "transmission\n\n",
                ), context
        if interface and line == "ptp" and undo:
            self.ptp_lines[:] = [kept for kept in self.ptp_lines if not kept.startswith(place)]
            return _ok(ident, None), context
        if line == "ptp management":
            self.ptp_lines[:] = [kept for kept in self.ptp_lines if kept != "no ptp management"]
            if undo:
                self.ptp_lines.append("no ptp management")
            return _ok(ident, None), context
        key = self._ptp_key(line)
        same = [
            kept
            for kept in self.ptp_lines
            if kept.startswith(place)
            and " ; " not in kept.removeprefix(place)
            and self._ptp_key(kept.removeprefix(place)) == key
        ]
        if undo:
            if not same:
                return _error(ident, "% Not configured\n"), context
            for kept in same:
                self.ptp_lines.remove(kept)
            return _ok(ident, None), context
        for kept in same:
            self.ptp_lines.remove(kept)
        self.ptp_lines.append(place + line)
        return _ok(ident, None), context

    def ptp_config(self) -> list[str]:
        """The PTP lines of ``show running-config``: the switch's, then each port's."""
        out = [line for line in self.ptp_lines if " ; " not in line]
        ports: dict[str, list[str]] = {}
        for line in self.ptp_lines:
            if " ; " in line:
                place, inner = line.split(" ; ", 1)
                ports.setdefault(place, []).append(inner)
        for place, inner in ports.items():
            out += [place, *(f"  {line}" for line in inner)]
        return out

    _TELEMETRY_PART = re.compile(
        r"destination-profile|destination-group \d+|sensor-group \d+|subscription \d+"
    )
    _COLLECTOR = re.compile(
        r"ip(?:v6)? address \S+ port \d+ protocol (gRPC|HTTP|UDP) encoding (GPB|JSON)"
    )

    @staticmethod
    def _telemetry_key(line: str) -> str:
        """What a telemetry line sets, so setting it again replaces it."""
        for pattern in (
            r"ip(?:v6)? address \S+ port \d+",
            r'path (?:"[^"]*"|\S+)',
            r"(?:snsr-grp|dst-grp) \d+",
        ):
            if match := re.match(pattern, line):
                return match.group(0)
        return line.split(" ")[0]

    def _telemetry(
        self, user: str, is_admin: bool, cmd: str, ident: int, context: tuple[str, str] | None
    ) -> tuple[dict[str, Any], tuple[str, str] | None] | None:
        """``telemetry``, its parts and their lines, or None when ``cmd`` is not one."""
        kind = context[0] if context else None
        if kind != "telemetry" and cmd not in ("telemetry", "no telemetry"):
            return None
        if not self._feature_on("telemetry"):
            return _error(ident, "% Invalid command at '^' marker.\n"), context
        place = context[1] if context else ""
        path = f"{place} ; {cmd}" if place else cmd
        if not (is_admin or self._role_matches(user, f"conf t ; {path}", None)):
            return _error(ident, "% Permission denied for the role\n"), context
        if cmd == "telemetry":
            return _ok(ident, None), ("telemetry", "telemetry")
        if cmd == "no telemetry":
            self.telemetry_parts.clear()
            return _ok(ident, None), None
        if cmd == "exit":
            return _ok(ident, None), None
        undo = cmd.startswith("no ")
        line = cmd.removeprefix("no ")
        if self._TELEMETRY_PART.fullmatch(line):
            if undo:
                self.telemetry_parts.pop(line, None)
                return _ok(ident, None), ("telemetry", "telemetry")
            self.telemetry_parts.setdefault(line, [])
            return _ok(ident, None), ("telemetry", f"telemetry ; {line}")
        part = place.split(" ; ")[1] if " ; " in place else ""
        if not part:
            return _error(ident, "% Invalid command at '^' marker.\n"), context
        lines = self.telemetry_parts[part]
        if not undo and (collector := self._COLLECTOR.fullmatch(line)):
            protocol, encoding = collector.groups()
            if (protocol, encoding) in (("HTTP", "GPB"), ("gRPC", "JSON")):
                return _error(
                    ident,
                    f"Telemetry transport protocol {protocol} does not support {encoding} "
                    "encoding.\n",
                ), context
        key = self._telemetry_key(line)
        same = [kept for kept in lines if self._telemetry_key(kept) == key]
        for kept in same:
            lines.remove(kept)
        if not undo:
            lines.append(line)
        return _ok(ident, None), context

    def telemetry_config(self) -> list[str]:
        """The ``telemetry`` block of ``show running-config``."""
        if not self._feature_on("telemetry"):
            return []
        out = ["telemetry"]
        for part, lines in self.telemetry_parts.items():
            out += [f"  {part}", *(f"    {line}" for line in lines)]
        return out

    def _tcam_size(self, region: str) -> int:
        """A TCAM region's size, as ``tcam_regions`` shows it."""
        size = _TCAM_DEFAULTS.get(region, 0)
        for path in self.security_lines:
            words = path.split()
            if path.startswith("hardware access-list tcam region ") and words[4] == region:
                size = int(words[5])
        return size

    _NAT_TIMEOUT = re.compile(
        r"ip nat translation (timeout|tcp-timeout|udp-timeout|icmp-timeout|syn-timeout"
        r"|finrst-timeout)(?: (\d+))?"
    )

    @staticmethod
    def _nat_key(line: str) -> str:
        """What a NAT line sets, so typing it again replaces it and its ``no`` form finds it:
        a static by its side, protocol, addresses, ports and VRF; a list by its ACL; a pool by
        its name; a timeout or limit by its words."""
        words = line.split()
        if line.startswith("ip nat pool "):
            return " ".join(words[:4])
        if " source list " in line:
            return " ".join(words[:6])
        if " source static " in line:
            rest = words[4:]
            vrf = rest[rest.index("vrf") + 1] if "vrf" in rest[:-1] else ""
            kept = [w for w in rest if w not in ("match-in-vrf", "add-route", "vrf", vrf)]
            if "group" in kept:
                kept = kept[: kept.index("group")]
            return " ".join([*words[:4], *kept, vrf])
        if line.startswith("ip nat translation max-entries all-host"):
            return "ip nat translation max-entries all-host"
        if line.startswith("ip nat translation max-entries"):
            return "ip nat translation max-entries"
        return " ".join(words[:4])

    def _nat(
        self, user: str, is_admin: bool, cmd: str, ident: int, context: tuple[str, str] | None
    ) -> tuple[dict[str, Any], tuple[str, str] | None] | None:
        """A NAT line, on an interface or at the top, or ``clear ip nat ...``; None when
        ``cmd`` is not one."""
        undo = cmd.startswith("no ")
        line = cmd.removeprefix("no ")
        interface = context[1] if context and context[0] == "interface" else None
        if cmd.startswith("clear ip nat "):
            if not self._feature_on("nat"):
                return _error(ident, "% Invalid command at '^' marker.\n"), context
            if not re.fullmatch(
                r"clear ip nat (?:statistics|translation (?:all|inside \S+ \S+(?: outside \S+ "
                r"\S+)?|outside \S+ \S+))",
                cmd,
            ):
                return _error(ident, "% Invalid command\n"), context
            if not (is_admin or self._role_matches(user, cmd, None)):
                return _error(ident, "% Permission denied for the role\n"), context
            self.nat_cleared.append(cmd)
            return _ok(ident, None), context
        if not line.startswith("ip nat "):
            return None
        if not self._feature_on("nat"):
            return _error(ident, "% Invalid command at '^' marker.\n"), context
        path = f"interface {interface} ; {cmd}" if interface else cmd
        if not (is_admin or self._role_matches(user, f"conf t ; {path}", interface)):
            return _error(ident, "% Permission denied for the role\n"), context
        if interface is not None:
            side = line.split()[2] if len(line.split()) == 3 else ""
            if side not in ("inside", "outside"):
                return _error(ident, "% Invalid command\n"), context
            if not undo and self._tcam_size("nat") == 0:
                return _error(ident, "Error: Nat tcam not carved.\n"), context
            sides = self.nat_sides.setdefault(interface, set())
            (sides.discard if undo else sides.add)(side)
            if not sides:
                self.nat_sides.pop(interface)
            return _ok(ident, None), context
        if timeout := self._NAT_TIMEOUT.fullmatch(line):
            word, value = timeout.groups()
            if word in ("syn-timeout", "finrst-timeout") and self._tcam_size("tcp-nat") == 0:
                return _error(
                    ident, "Error: FINRST/SYN timer config failed. TCP-NAT tcam not configured.\n"
                ), context
            if value is None and (not undo or word != "timeout"):
                return _error(ident, "% Incomplete command\n"), context
            if value is not None and not 60 <= int(value) <= 172800:
                return _error(ident, "% Invalid number, range is (60:172800)\n"), context
        key = self._nat_key(line)
        same = [kept for kept in self.nat_lines if self._nat_key(kept) == key]
        if undo:
            if " source " in line and not same:
                return _error(ident, "Translation not found.\n"), context
            if " source list " in line and same and same[0] != line:
                return _error(ident, "% Incomplete command\n"), context
            for kept in same:
                self.nat_lines.remove(kept)
            return _ok(ident, None), context
        if " source list " in line and same and same[0] != line:
            pool = same[0].split()[7] if " pool " in same[0] else ""
            return _error(
                ident, f"Access-list {line.split()[5]} already mapped to {pool} pool\n"
            ), context
        for kept in same:
            self.nat_lines.remove(kept)
        self.nat_lines.append(line)
        return _ok(ident, None), context

    def nat_config(self) -> list[str]:
        """The NAT lines of ``show running-config``: the top-level ones, then each
        interface's side."""
        if not self._feature_on("nat"):
            return []
        out = ["feature nat", *self.nat_lines]
        for interface, sides in self.nat_sides.items():
            out += [f"interface {interface}", *(f"  ip nat {side}" for side in sorted(sides))]
        return out

    # ---- ePBR ------------------------------------------------------------------------

    _EPBR_IN_USE = (
        "Error: Service entry is associated with one or more policy entries. Please "
        "dissociate and try again. \n.\n"
    )
    _EPBR_APPLIED = (
        "Error: Policy entry is associated with an interface,please dissociate and try again. \n.\n"
    )
    _EPBR_PROBE = re.compile(
        r"probe (icmp|tcp \d+|udp \d+(?: control enable)?|http get \S+|dns host \S+|track \d+)"
        r"((?: (?:frequency|timeout|retry-down-count|retry-up-count|source-interface) \S+)*)"
    )

    def epbr_services_in_use(self) -> set[str]:
        """The services a policy applied to an interface names."""
        applied = {line.split()[3] for lines in self.epbr_applied.values() for line in lines}
        return {
            step[0]
            for name in applied
            if name in self.epbr_policies
            for match in self.epbr_policies[name]["matches"].values()
            for step in match["steps"].values()
        }

    def _epbr_applied_policies(self) -> set[str]:
        return {line.split()[3] for lines in self.epbr_applied.values() for line in lines}

    def _epbr_probe(self, ident: int, line: str, place: dict[str, Any], track: bool) -> Any:
        """Set or remove a ``probe`` line of a service, end-point or reverse end-point."""
        if line.startswith("no "):
            words = line.split()
            if len(words) < 3 or (words[2] in ("tcp", "udp", "track") and len(words) < 4):
                return _error(ident, "% Incomplete command\n")
            place["probe"] = ""
            return _ok(ident, None)
        if re.match(r"probe (?:tcp|udp) port ", line):
            return _error(ident, "% Invalid number\n")
        match = self._EPBR_PROBE.fullmatch(line)
        if not match or (match.group(1).startswith("track") and not track):
            return _error(ident, "% Invalid command\n")
        options = dict(zip(match.group(2).split()[::2], match.group(2).split()[1::2], strict=True))
        for key in ("retry-down-count", "retry-up-count"):
            if key in options and not 1 <= int(options[key]) <= 5:
                return _error(ident, "% Invalid number, range is (1:5)\n")
        if match.group(1).startswith("http") and int(options.get("frequency", "60")) < 60:
            return _error(
                ident, "Error: Frequency is less than minimum supported value for the protocol\n"
            )
        if match.group(1).startswith("track") and int(line.split()[2]) not in self.tracks:
            return _error(ident, "ERROR:Track object does not exist\n")
        place["probe"] = line
        return _ok(ident, None)

    def _epbr(
        self, user: str, is_admin: bool, cmd: str, ident: int, context: tuple[str, str] | None
    ) -> tuple[dict[str, Any], tuple[str, str] | None] | None:
        """An ePBR line, its session's ``commit`` or ``abort``, an interface's ``epbr ...
        policy`` line, or ``clear epbr statistics ...``; None when ``cmd`` is not one."""
        kind = context[0] if context else ""
        session = kind == "epbr-session" or kind.startswith("s-epbr")
        base = kind.removeprefix("s-")
        line = cmd.removeprefix("no ")
        undo = cmd.startswith("no ")
        denied = _error(ident, "% Permission denied for the role\n")
        invalid = _error(ident, "% Invalid command\n")
        if cmd.startswith("clear epbr"):
            if not self._feature_on("epbr"):
                return _error(ident, "% Invalid command at '^' marker.\n"), context
            if not re.fullmatch(r"clear epbr statistics policy \S+", cmd):
                return invalid, context
            if not (is_admin or self._role_matches(user, cmd, None)):
                return denied, context
            self.epbr_cleared.append(cmd)
            return _ok(ident, None), context
        if kind == "interface" and line.startswith("epbr "):
            interface = context[1] if context else ""
            if not self._feature_on("epbr"):
                return _error(ident, "% Invalid command at '^' marker.\n"), context
            path = f"conf t ; interface {interface} ; {cmd}"
            if not (is_admin or self._role_matches(user, path, interface)):
                return denied, context
            match = re.fullmatch(r"epbr (ip|ipv6) policy (\S+)( reverse)?", line)
            if not match:
                return _error(ident, "% Incomplete command\n"), context
            if interface.lower().startswith("loopback"):
                return _error(
                    ident, "Error:Invalid interface to for EPBR policy associations.\n"
                ), context
            lines = self.epbr_applied.setdefault(interface, [])
            if undo:
                if line in lines:
                    lines.remove(line)
                if not lines:
                    self.epbr_applied.pop(interface)
                return _ok(ident, None), context
            other = next(
                (
                    kept.split()[3]
                    for kept in lines
                    if kept.split()[1] == match.group(1) and kept.split()[3] != match.group(2)
                ),
                None,
            )
            if other is not None:
                return _error(
                    ident,
                    f"Error: please remove current policy {other} before applying a new one\n",
                ), context
            if line not in lines:
                lines.append(line)
            return _ok(ident, None), context
        epbr_context = kind in ("", "epbr-session") or base.startswith("epbr-")
        if not epbr_context or not (
            cmd == "epbr session"
            or line.startswith("epbr ")
            or base.startswith("epbr-")
            or (session and cmd in ("commit", "abort"))
        ):
            return None
        if not self._feature_on("epbr"):
            return _error(ident, "% Invalid command at '^' marker.\n"), context
        if not (is_admin or self._role_matches(user, f"conf t ; {cmd}", None)):
            return denied, context
        if cmd == "epbr session":
            self._epbr_saved = copy.deepcopy((self.epbr_services, self.epbr_policies))
            self.epbr_session_open = True
            return _ok(ident, None), ("epbr-session", "")
        if session and cmd in ("commit", "abort"):
            if cmd == "abort" and self._epbr_saved is not None:
                self.epbr_services, self.epbr_policies = self._epbr_saved
            self._epbr_saved, self.epbr_session_open = None, False
            return _ok(ident, None), None
        prefix = "s-" if session else ""
        if top := re.fullmatch(r"epbr (service|policy) (\S+)", line):
            what, name = top.groups()
            store = self.epbr_services if what == "service" else self.epbr_policies
            if undo:
                if session:
                    return invalid, context
                if what == "service" and any(
                    step[0] == name
                    for policy in self.epbr_policies.values()
                    for match in policy["matches"].values()
                    for step in match["steps"].values()
                ):
                    return _error(ident, self._EPBR_IN_USE), context
                if what == "policy" and name in self._epbr_applied_policies():
                    return _error(
                        ident,
                        "PolicyMap is associated with an interface,please dissociate and try "
                        "again. \n.\n",
                    ), context
                store.pop(name, None)
                return _ok(ident, None), None
            if session:
                if what == "service" and name not in self.epbr_services_in_use():
                    return _error(
                        ident,
                        "Error: Services need to be actively in use to be modified using EPBR "
                        "sessions.\n",
                    ), context
                if what == "policy" and name not in self._epbr_applied_policies():
                    return _error(
                        ident,
                        "Error: EPBR policies need to be active on interfaces to be modified "
                        "inside sessions.\n",
                    ), context
            elif what == "service":
                store.setdefault(name, {"lines": [], "probe": "", "endpoints": {}})
            else:
                store.setdefault(name, {"statistics": False, "matches": {}})
            return _ok(ident, None), (f"{prefix}epbr-{what}", name)
        name, *rest = (context[1] if context else "").split("\t")
        if base in ("epbr-service", "epbr-ep", "epbr-rev"):
            service = self.epbr_services[name]
            if not session and name in self.epbr_services_in_use():
                return _error(ident, self._EPBR_IN_USE), context
            endpoint = (
                service["endpoints"].get((rest[0], rest[1])) if base != "epbr-service" else None
            )
            if line.startswith("probe ") or line == "probe":
                if base == "epbr-service" and session:
                    return invalid, context
                place = service if endpoint is None else endpoint
                if base == "epbr-rev" and endpoint is not None:
                    place = endpoint["reverse"]
                return self._epbr_probe(ident, cmd, place, base != "epbr-service"), context
            if base == "epbr-service":
                if found := re.fullmatch(
                    r"service-end-point (ip|ipv6) (\S+)(?: interface (\S+))?", line
                ):
                    family, address, port = found.groups()
                    if undo:
                        service["endpoints"].pop((family, address), None)
                        return _ok(ident, None), context
                    if port and port.lower().startswith("loopback"):
                        return _error(ident, "Invalid interface format\n"), context
                    others = {f for f, _ in service["endpoints"]}
                    if others and family not in others:
                        mine, theirs = ("IPv6", "IPv4") if family == "ipv6" else ("IPv4", "IPv6")
                        return _error(
                            ident,
                            f"Error: {mine} endpoints cannot be added to an {theirs} EPBR "
                            "service.\n",
                        ), context
                    kept = service["endpoints"].setdefault(
                        (family, address), {"interface": "", "probe": "", "reverse": None}
                    )
                    kept["interface"] = port or ""
                    return _ok(ident, None), (f"{prefix}epbr-ep", f"{name}\t{family}\t{address}")
                if re.fullmatch(r"(?:service-interface|vrf)(?: \S+)?", line):
                    if session:
                        return invalid, context
                    if len(line.split()) < 2:
                        return _error(ident, "% Incomplete command\n"), context
                    word = line.split()[0]
                    service["lines"] = [x for x in service["lines"] if x.split()[0] != word]
                    if not undo:
                        service["lines"].append(line)
                    return _ok(ident, None), context
                return invalid, context
            if endpoint is None:
                return invalid, context
            if found := re.fullmatch(r"reverse (ip|ipv6) (\S+) interface (\S+)", line):
                if undo:
                    endpoint["reverse"] = None
                    return _ok(ident, None), context
                family, address, port = found.groups()
                if endpoint["reverse"] is None or endpoint["reverse"]["address"] != address:
                    endpoint["reverse"] = {"family": family, "address": address, "probe": ""}
                endpoint["reverse"]["interface"] = port
                return _ok(ident, None), (f"{prefix}epbr-rev", context[1] if context else "")
            return invalid, context
        if base in ("epbr-policy", "epbr-match"):
            policy = self.epbr_policies[name]
            if not session and name in self._epbr_applied_policies():
                return _error(ident, self._EPBR_APPLIED), context
            if base == "epbr-policy":
                if line == "statistics":
                    if session:
                        return invalid, context
                    policy["statistics"] = not undo
                    return _ok(ident, None), context
                if found := re.fullmatch(r"match (ip|ipv6) address (\S+)", line):
                    family, acl = found.groups()
                    if undo:
                        policy["matches"].pop((family, acl), None)
                        return _ok(ident, None), context
                    others = {f for f, _ in policy["matches"]}
                    if others and family not in others:
                        mine, theirs = ("IPv6", "IPv4") if family == "ipv6" else ("IPv4", "IPv6")
                        return _error(
                            ident,
                            f"Error: Configuration of an {mine} match entry for a policy "
                            f"containing {theirs} match entries is not supported.\n",
                        ), context
                    policy["matches"].setdefault((family, acl), {"load_balance": "", "steps": {}})
                    return _ok(ident, None), (f"{prefix}epbr-match", f"{name}\t{family}\t{acl}")
                return invalid, context
            match = policy["matches"][(rest[0], rest[1])]
            if line.startswith("load-balance"):
                found = re.fullmatch(
                    r"load-balance(?: buckets (\d+))?(?: method (src-ip|dst-ip))?", line
                )
                if not found or line == "load-balance":
                    return _error(ident, "% Incomplete command\n"), context
                if undo:
                    match["load_balance"] = ""
                    return _ok(ident, None), context
                if found.group(1):
                    buckets = int(found.group(1))
                    if not 2 <= buckets <= 256:
                        return _error(ident, "% Invalid number, range is (2:256)\n"), context
                    if buckets & (buckets - 1):
                        return _error(
                            ident, "Error: Bucket number should be powers of 2.\n"
                        ), context
                match["load_balance"] = line
                return _ok(ident, None), context
            if undo and re.fullmatch(r"\d+(?: .*)?", line):
                match["steps"].pop(int(line.split()[0]), None)
                return _ok(ident, None), context
            if found := re.fullmatch(
                r"(\d+) set service (\S+)(?: fail-action (bypass|drop|forward))?", line
            ):
                number, service_name, fail = found.groups()
                wanted = self.epbr_services.get(service_name)
                if (
                    rest[0] == "ipv6"
                    and wanted is not None
                    and any(f == "ip" for f, _ in wanted["endpoints"])
                ):
                    return _error(
                        ident,
                        "Error: Configuration of a match sequence with an IPv4 service for an "
                        "IPv6 match entry is not supported.\n",
                    ), context
                match["steps"][int(number)] = (service_name, fail or "")
                return _ok(ident, None), context
            return invalid, context
        return None

    def epbr_config(self) -> list[str]:
        """The ePBR lines of ``show running-config``, indented as cisco-25gb prints them."""
        if not self._feature_on("epbr"):
            return []
        out = ["feature epbr"]
        for interface, lines in self.epbr_applied.items():
            out += [f"interface {interface}", *(f"  {line} " for line in lines)]
        for name, service in self.epbr_services.items():
            out.append(f"epbr service {name}")
            out += [f"  {line}" for line in service["lines"]]
            if service["probe"]:
                out.append(f"   {service['probe']} ")
            for (family, address), endpoint in service["endpoints"].items():
                port = f" interface {endpoint['interface']}" if endpoint["interface"] else ""
                out.append(f"  service-end-point {family} {address}{port}")
                if endpoint["probe"]:
                    out.append(f"     {endpoint['probe']} ")
                reverse = endpoint["reverse"]
                if reverse is not None:
                    out.append(
                        f"    reverse {reverse['family']} {reverse['address']} interface "
                        f"{reverse['interface']}"
                    )
                    if reverse["probe"]:
                        out.append(f"       {reverse['probe']} ")
        for name, policy in self.epbr_policies.items():
            out.append(f"epbr policy {name}")
            if policy["statistics"]:
                out.append("  statistics")
            for (family, acl), match in policy["matches"].items():
                out.append(f"  match {family} address {acl}")
                if match["load_balance"]:
                    out.append(f"    {match['load_balance']} ")
                for number in sorted(match["steps"]):
                    service_name, fail = match["steps"][number]
                    out.append(
                        f"    {number} set service {service_name}"
                        + (f" fail-action {fail}" if fail else "")
                    )
        if self.epbr_session_open:
            out.append("epbr session")
        return out

    _TRACK_KINDS = (
        (re.compile(r"interface \S+ (?:line-protocol|ip routing|ipv6 routing)"), "interface"),
        (re.compile(r"(?:ip|ipv6) route \S+ reachability"), "route"),
        (re.compile(r"ip sla \d+(?: (?:state|reachability))?"), "sla"),
        (re.compile(r"list boolean (?:and|or)"), "boolean"),
        (re.compile(r"list threshold (?:weight|percentage)"), "threshold"),
    )

    def _multicast(
        self, user: str, is_admin: bool, cmd: str, ident: int, context: tuple[str, str] | None
    ) -> tuple[dict[str, Any], tuple[str, str] | None] | None:
        """An IGMP snooping, NBM or multicast over VXLAN line, or None when ``cmd`` is not
        one (see the module notes)."""
        bare = cmd.removeprefix("no ")
        undo = cmd.startswith("no ")
        kind = context[0] if context else None
        invalid = _error(ident, "% Invalid command\n")
        denied = _error(ident, "% Permission denied for the role\n")

        def allowed(path: str, interface: str | None = None) -> bool:
            return is_admin or self._role_matches(user, f"conf t ; {path}", interface)

        def keep(path: str, enters: bool = False) -> tuple[dict[str, Any], Any]:
            if not allowed(path):
                return denied, context
            lines = self.mcast_lines
            parts = path.split(" ; ")
            last, place = parts[-1], " ; ".join(parts[:-1])

            def sibling(line: str) -> str:
                return f"{place} ; {line}" if place else line

            def drop(test: Any) -> int:
                before = len(lines)
                lines[:] = [line for line in lines if not test(line)]
                return before - len(lines)

            negated = last.startswith("no ")
            word = last.removeprefix("no ")
            if negated and parts[-2:-1] in (["sender"], ["receiver"], ["pim"]):
                number = word.split()[0]
                drop(lambda line: line.startswith(sibling(f"{number} ")))
                return _ok(ident, None), context
            if re.fullmatch(r"default (permit|deny)", last):
                if any(re.match(rf"{re.escape(place)} ; \d+ ", line) for line in lines):
                    return _error(
                        ident,
                        "Default Sender host policy cannot be modified after configuring "
                        "custom policies.Please delete all custom sender host policies and "
                        "retry.\n",
                    ), context
                drop(lambda line: line.startswith(sibling("default ")))
            elif word in _MCAST_DEFAULT_ON:
                # On by default: the switch writes only the no form.
                drop(lambda line: line in (sibling(word), sibling(f"no {word}")))
                if negated:
                    lines.append(path)
                return _ok(ident, None), context
            elif negated:
                gone = sibling(word)
                if not drop(lambda line: line == gone or line.startswith(gone + " ")):
                    if " " in word:  # "no ... group-timeout 5": the value need not match
                        key = sibling(word.rsplit(" ", 1)[0]) + " "
                        drop(lambda line: line.startswith(key))
                return _ok(ident, None), context
            elif key_match := _MCAST_ONE_VALUE.match(word):
                key = sibling(key_match.group(0))
                drop(lambda line: line.startswith(key + " ") and " ; " not in line[len(key) :])
            if path not in lines:
                lines.append(path)
            if enters:
                return _ok(ident, None), ("mcast", path)
            return _ok(ident, None), context

        if kind is None:
            if bare.startswith("ip igmp snooping") or re.fullmatch(r"vlan configuration \d+", bare):
                return keep(cmd, enters=bare.startswith("vlan configuration"))
            if bare.startswith("nbm "):
                if not self._feature_on("nbm"):
                    return invalid, context
                if bare.startswith("nbm flow-policy") or bare.startswith("nbm host-policy"):
                    return keep(cmd, enters=True)
                if re.fullmatch(r"nbm (vrf \S+|flow-definition \S+ \S+)", bare):
                    return keep(cmd, enters=True)
                return keep(cmd)
            if bare in (
                "ip multicast overlay-spt-only",
                "ip multicast overlay-distributed-dr",
                "advertise evpn multicast",
            ):
                if not self._feature_on("ngmvpn"):
                    return invalid, context
                return keep(cmd)
            return None
        if kind == "interface" and context and bare == "nbm external-link":
            if not self._feature_on("nbm"):
                return invalid, context
            path = f"interface {context[1]} ; {cmd}"
            if not allowed(path, context[1]):
                return denied, context
            self._record(path, self.mcast_lines)
            return _ok(ident, None), context
        if kind == "vrf" and context and bare == "ip multicast multipath s-g-hash next-hop-based":
            if not self._feature_on("ngmvpn"):
                return invalid, context
            return keep(f"vrf context {context[1]} ; {cmd}")
        if kind != "mcast" or context is None:
            return None
        parent = context[1]
        if parent.endswith("nbm flow-policy") and re.fullmatch(r"policy \S+", bare):
            if "-" in bare:
                return _error(
                    ident,
                    f"ERROR: FLOW POLICY {bare.split()[1]}\nERROR: Use of '-' not permitted in "
                    "Policy name.\n",
                ), context
            return keep(f"{parent} ; {cmd}", enters=True)
        enters = (
            (" ; policy " in f" ; {parent}" and re.fullmatch(r"ip group \S+", bare) is not None)
            or (parent.endswith("nbm host-policy") and bare in ("sender", "receiver", "pim"))
            or (
                parent.startswith("nbm vrf ")
                and (bare.startswith(("nbm flow-policy", "nbm host-policy", "nbm flow-definition")))
            )
        )
        return keep(f"{parent} ; {cmd}", enters=enters and not undo)

    # ---- Flex Links, VM Tracker and EVB -------------------------------------------------

    _L2_ONE_VALUE = re.compile(
        r"evb (?:mac|resource-wait-delay|reinit-keep-alive)(?= )"
        r"|set interval \S+(?= )|username(?= )|allowed-vlans(?= )"
    )

    def _l2_keep(self, path: str) -> None:
        """Keep a line, replacing the one it sets again."""
        place, _, last = path.rpartition(" ; ")
        sibling = f"{place} ; " if place else ""
        if key := self._L2_ONE_VALUE.match(last):
            start = sibling + key.group(0) + " "
            self.l2_lines[:] = [
                line
                for line in self.l2_lines
                if not (line.startswith(start) and " ; " not in line[len(start) :])
            ]
        if path not in self.l2_lines:
            self.l2_lines.append(path)

    def _l2_drop(self, start: str) -> None:
        self.l2_lines[:] = [
            line for line in self.l2_lines if line != start and not line.startswith(start + " ")
        ]

    @staticmethod
    def _vlan_set(text: str) -> set[int]:
        found: set[int] = set()
        for part in text.split(","):
            low, _, high = part.partition("-")
            found.update(range(int(low), int(high or low) + 1))
        return found

    @staticmethod
    def _vlan_text(numbers: set[int]) -> str:
        parts, ordered = [], sorted(numbers)
        while ordered:
            low = high = ordered.pop(0)
            while ordered and ordered[0] == high + 1:
                high = ordered.pop(0)
            parts.append(f"{low}-{high}" if high > low else str(low))
        return ",".join(parts)

    def _l2_features(
        self, user: str, is_admin: bool, cmd: str, ident: int, context: tuple[str, str] | None
    ) -> tuple[dict[str, Any], tuple[str, str] | None] | None:
        """A Flex Links, VM Tracker or EVB line, VM Tracker's refresh or an IGMP snooping
        clear; None when ``cmd`` is not one (see the module notes)."""
        kind = context[0] if context else None
        bare = cmd.removeprefix("no ")
        undo = cmd.startswith("no ")
        invalid = _error(ident, "% Invalid command\n")
        denied = _error(ident, "% Permission denied for the role\n")
        if kind is None and (
            cmd.startswith("clear ip igmp snooping ")
            or re.fullmatch(r"vmtracker connection \S+ refresh", cmd)
        ):
            if not (is_admin or self._role_matches(user, cmd, None)):
                return denied, context
            if cmd.startswith("vmtracker"):
                name = cmd.split()[2]
                if not self._feature_on("vmtracker") or f"vmtracker connection {name}" not in (
                    self.l2_lines
                ):
                    return _error(ident, "ERROR: failure\n"), context
            else:
                match = re.fullmatch(
                    r"clear ip igmp snooping (?:groups (?:\*|\S+(?: \S+)?)|statistics"
                    r"|explicit-tracking) vlan (\d+)",
                    cmd,
                )
                if not match:
                    return invalid, context
                if int(match.group(1)) not in self.vlans:
                    return _error(ident, "Invalid params\n"), context
            self.l2_ran.append(cmd)
            return _ok(ident, None), context

        def allowed(path: str, interface: str | None = None) -> bool:
            return is_admin or self._role_matches(user, f"conf t ; {path}", interface)

        if kind is None:
            if bare.startswith("evb "):
                if not self._feature_on("evb"):
                    return invalid, context
                if not allowed(cmd):
                    return denied, context
                if undo:
                    words = bare.split()
                    self._l2_drop(bare if words[1] == "batch-response" else " ".join(words[:2]))
                else:
                    self._l2_keep(cmd)
                return _ok(ident, None), context
            if bare == "vmtracker fabric auto-config":
                if not self._feature_on("vmtracker"):
                    return invalid, context
                if not undo and not self._feature_on("hmm"):
                    return _error(
                        ident,
                        "Verify feature fabric forwarding is enabled before enabling auto-config\n",
                    ), context
                if not allowed(cmd):
                    return denied, context
                if undo:
                    self._l2_drop(bare)
                else:
                    self._l2_keep(cmd)
                return _ok(ident, None), context
            if match := re.fullmatch(r"vmtracker connection (\S+)", bare):
                if not self._feature_on("vmtracker"):
                    return invalid, context
                if not allowed(cmd):
                    return denied, context
                if undo:
                    self._l2_drop(bare)
                    self.vmtracker_keys.pop(match.group(1), None)
                    return _ok(ident, None), context
                self._l2_keep(bare)
                return _ok(ident, None), ("vmt-conn", bare)
            return None
        if kind == "interface" and context:
            interface = context[1]
            place = f"interface {interface}"
            if bare == "vmtracker enable":
                if not self._feature_on("vmtracker"):
                    return invalid, context
                if not allowed(f"{place} ; {cmd}", interface):
                    return denied, context
                if undo:
                    self._l2_keep(f"{place} ; no vmtracker enable")
                else:
                    self._l2_drop(f"{place} ; no vmtracker enable")
                return _ok(ident, None), context
            if match := re.fullmatch(r"switchport backup interface (\S+)(?: (.+))?", bare):
                if not self._feature_on("Flexlink"):
                    return invalid, context
                if not allowed(f"{place} ; {cmd}", interface):
                    return denied, context
                backup, rest = match.group(1), match.group(2) or ""
                base = f"{place} ; switchport backup interface {backup}"
                if undo:
                    if rest.startswith("preemption "):
                        self._l2_drop(f"{base} {' '.join(rest.split()[:2])}")
                    elif rest:
                        self._l2_drop(f"{base} {rest}")
                    else:
                        self._l2_drop(base)
                    return _ok(ident, None), context
                if rest.startswith("preemption "):
                    self._l2_drop(f"{base} {' '.join(rest.split()[:2])}")
                self._l2_keep(f"{base} {rest}".rstrip())
                if rest and base not in self.l2_lines:
                    self.l2_lines.append(base)
                return _ok(ident, None), context
            return None
        if kind != "vmt-conn" or context is None:
            return None
        parent = context[1]
        name = parent.split()[-1]
        if not allowed(f"{parent} ; {cmd}"):
            return denied, context
        if bare.startswith("remote"):
            if undo:
                return _error(ident, "Please specify IP and Port together - 1\n"), context
            match = re.fullmatch(
                r"remote(?: ip address (\S+))?(?: port (\d+))?(?: vrf (\S+))?", cmd
            )
            if not match or not any(match.groups()):
                return _error(ident, "Invalid params\n"), context
            start = f"{parent} ; remote "
            old = next((line for line in self.l2_lines if line.startswith(start)), "")
            parts = dict(re.findall(r"(ip address|port|vrf) (\S+)", old))
            for key, value in zip(("ip address", "port", "vrf"), match.groups(), strict=True):
                if value:
                    parts[key] = value
            self._l2_drop(start.rstrip())
            order = ("ip address", "port", "vrf")
            written = " ".join(f"{k} {parts[k]}" for k in order if k in parts)
            self.l2_lines.append(f"{start}{written}")
            return _ok(ident, None), context
        if match := re.fullmatch(r"username (\S+) password (?:[05] )?(\S+)", bare):
            if undo:
                self._l2_drop(f"{parent} ; username {match.group(1)}")
            else:
                hidden = f"password 5 Enc{len(match.group(2))}"  # never the password itself
                self._l2_keep(f"{parent} ; username {match.group(1)} {hidden}")
            return _ok(ident, None), context
        if bare.startswith("username"):
            return _error(ident, "% Incomplete command\n"), context
        if bare == "connect":
            if undo:
                self._l2_drop(f"{parent} ; connect")
            else:
                self._l2_keep(f"{parent} ; connect")
            return _ok(ident, None), context
        if match := re.fullmatch(
            r"set interval (find-new-host|sync-full-info|pending-task-polling)(?: (\d+))?", bare
        ):
            if match.group(2) is None:
                return _error(ident, "% Incomplete command\n"), context
            low = 1 if match.group(1) == "pending-task-polling" else 0
            if not low <= int(match.group(2)) <= 65355:
                return _error(ident, "% Invalid number, range is (0:65355)\n"), context
            if undo:
                self._l2_drop(f"{parent} ; set interval {match.group(1)}")
            else:
                self._l2_keep(f"{parent} ; {bare}")
            return _ok(ident, None), context
        if match := re.fullmatch(r"set extension-key (\S+)", bare):
            if undo:
                self.vmtracker_keys.pop(name, None)
            else:
                self.vmtracker_keys[name] = match.group(1)
            return _ok(ident, None), context
        if bare == "autovlan enable":
            if undo:
                self._l2_keep(f"{parent} ; no autovlan enable")
            else:
                self._l2_drop(f"{parent} ; no autovlan enable")
            return _ok(ident, None), context
        if match := re.fullmatch(r"allowed-vlans (?:(all)|except (\S+)|(\S+))", cmd):
            self._l2_drop(f"{parent} ; allowed-vlans")
            if match.group(2):
                kept = set(range(1, 4095)) - self._vlan_set(match.group(2))
                self.l2_lines.append(f"{parent} ; allowed-vlans {self._vlan_text(kept)}")
            elif match.group(3):
                self.l2_lines.append(f"{parent} ; allowed-vlans {match.group(3)}")
            return _ok(ident, None), context
        return invalid, context

    # ---- VXLAN tunnel encryption and VXLAN OAM ---------------------------------------------

    # What a line sets, for lines that replace the one before (the rest of the line is its
    # value): "hop 9" replaces "hop 5".
    _EXTRAS_ONE_VALUE = re.compile(
        r"(?:tunnel-encryption source-interface|ngoam xconnect hb-interval|description|hop"
        r"|sport|payload pad|dot1q|interface|ip destination|ip source|ipv6 destination"
        r"|ipv6 source|mac-address destination|mac-address source|port destination"
        r"|port source|protocol|cipher-suite|window-size|sak-rekey-time|keychain|pki policy"
        r"|periodic-probe-interval|port-recovery-interval)(?= )"
    )

    @staticmethod
    def _extras_keep(lines: list[str], path: str) -> None:
        place, _, last = path.rpartition(" ; ")
        if key := FakeSwitch._EXTRAS_ONE_VALUE.match(last):
            start = (f"{place} ; " if place else "") + key.group(0) + " "
            lines[:] = [
                x for x in lines if not (x.startswith(start) and " ; " not in x[len(start) :])
            ]
        if path not in lines:
            lines.append(path)

    @staticmethod
    def _extras_drop(lines: list[str], path: str) -> None:
        """A bare ``no`` form: the line it names, whatever its value, and what is under it."""
        lines[:] = [
            x
            for x in lines
            if x != path and not x.startswith(path + " ") and not x.startswith(path + " ; ")
        ]

    _TOOL = re.compile(r"(ping|traceroute|pathtrace) nve (?:ip|mac) .+")

    def _vxlan_extras_text(self, user: str, cmd: str, ident: int) -> dict[str, Any] | None:
        """A VXLAN OAM tool or a tunnel encryption / NGOAM show command sent as text; None
        when ``cmd`` is not one."""
        is_admin = "network-admin" in self.roles_of(user)
        if match := self._TOOL.fullmatch(cmd):
            if not self._feature_on("ngoam"):
                return _error(ident, "% Invalid command\n")
            if not (is_admin or self._role_matches(user, cmd, None)):
                return _error(ident, "% Permission denied for the role\n")
            if found := re.search(r" profile (\d+)", cmd):
                if f"ngoam profile {found.group(1)}" not in self.ngoam_lines:
                    return _error(ident, f"ERROR: Failed to find profile id {found.group(1)}\n")
            if " verify-host" in cmd and " payload " not in cmd:
                return _error(ident, "ERROR: Payload info mandatory to verify host\n")
            tool = match.group(1)
            self.ngoam_ran.append(cmd)
            self.ngoam_counts[tool] += 1
            answer = self.texts.get(cmd)
            if answer is None:
                answer = FIXTURES.joinpath(f"ngoam_{tool}_nve.txt").read_text()
            return {"jsonrpc": "2.0", "result": {"msg": answer}, "id": ident}
        if cmd == "show key chain":
            return {"jsonrpc": "2.0", "result": {"msg": self.key_chain_text()}, "id": ident}
        if cmd == "show ngoam acl status":
            if not self._feature_on("ngoam"):
                return _error(ident, "% Invalid command\n")
            text = "ACL installed on following BDs:\n1, \n"
            return {"jsonrpc": "2.0", "result": {"msg": text}, "id": ident}
        if cmd.startswith("show tunnel-encryption "):
            if not self._feature_on("tun_enc_mgr"):
                return _error(ident, "% Invalid command\n")
            return {"jsonrpc": "2.0", "result": {"msg": self.texts.get(cmd, "")}, "id": ident}
        return None

    def key_chain_text(self) -> str:
        """``show key chain`` as text: the tunnel encryption key chains, as cisco-25gb
        printed them (the key's string shown encrypted, here as a made-up mark)."""
        out = []
        for chain, keys in self.te_chains.items():
            out.append(f"Key-Chain {chain} tunnel-encryption")
            for key, lines in keys.items():
                string = self.te_key_strings.get((chain, key))
                out.append(f'  Key {key} -- text 7 "0755{len(string)}"' if string
                           else f'  Key {key} -- text ""')  # fmt: skip
                for line in lines:
                    if line.startswith("cryptographic-algorithm "):
                        out.append(f"    {line}")
                lifetime = next((x for x in lines if x.startswith("send-lifetime ")), "")
                shown = "(always valid)" if not lifetime else f"({lifetime[14:]})-(always valid)"
                out.append(f"    send lifetime {shown} [active]")
        return "\n".join(out) + ("\n" if out else "")

    def te_config(self) -> list[str]:
        """The tunnel encryption key chains and lines, as ``show running-config`` prints them."""
        out = []
        for chain, keys in self.te_chains.items():
            out.append(f"key chain {chain} tunnel-encryption")
            for key, lines in keys.items():
                out.append(f"  key {key}")
                if (chain, key) in self.te_key_strings:
                    algorithm = next(
                        (x.split()[-1] for x in lines if x.startswith("cryptographic-algorithm")),
                        "",
                    )
                    out.append(f"    key-octet-string 7 0755 cryptographic-algorithm {algorithm}")
                out += [f"    {x}" for x in lines if x.startswith("send-lifetime ")]
        out += _nested(self.te_lines)
        return out

    def ngoam_counters(self, tool: str) -> dict[str, Any]:
        """``show ngoam loopback|traceroute|pathtrace statistics summary``, as cisco-25gb
        answers it, with every tool run counted as sent and not sent (no NVE interface)."""
        word = {"ping": "loopback"}.get(tool, tool)
        body = json.loads(
            FIXTURES.joinpath(f"show_ngoam_{word}_statistics_summary.json").read_text()
        )
        table = next(iter(body.values()))
        row = next(iter(table.values()))
        row["tx"], row["unsent"] = 0, self.ngoam_counts[tool]
        return body

    def _vxlan_extras(
        self, user: str, is_admin: bool, cmd: str, ident: int, context: tuple[str, str] | None
    ) -> tuple[dict[str, Any], tuple[str, str] | None] | None:
        """A VXLAN tunnel encryption or VXLAN OAM line, an NGOAM clear or loop detection run,
        or an NGOAM counters show; None when ``cmd`` is not one (see the module notes)."""
        kind = context[0] if context else None
        bare = cmd.removeprefix("no ")
        undo = cmd.startswith("no ")
        invalid = _error(ident, "% Invalid command\n")
        denied = _error(ident, "% Permission denied for the role\n")

        def allowed(path: str, interface: str | None = None) -> bool:
            return is_admin or self._role_matches(user, f"conf t ; {path}", interface)

        def ok(new: tuple[str, str] | None = context) -> tuple[dict[str, Any], Any]:
            return _ok(ident, None), new

        if kind is None:
            if match := re.fullmatch(
                r"show ngoam (loopback|traceroute|pathtrace) statistics summary", cmd
            ):
                if not self._feature_on("ngoam"):
                    return invalid, context
                tool = {"loopback": "ping"}.get(match.group(1), match.group(1))
                return _ok(ident, self.ngoam_counters(tool)), context
            if cmd.startswith("show "):
                return None
            if match := re.fullmatch(
                r"clear ngoam (loopback|traceroute|pathtrace) statistics summary", cmd
            ):
                if not self._feature_on("ngoam"):
                    return invalid, context
                if not (is_admin or self._role_matches(user, cmd, None)):
                    return denied, context
                self.ngoam_counts[{"loopback": "ping"}.get(match.group(1), match.group(1))] = 0
                self.ngoam_ran.append(cmd)
                return ok()
            if re.fullmatch(r"ngoam loop-detection (?:probe|bringup) vlan \d+ port \S+", cmd):
                if not self._feature_on("ngoam"):
                    return invalid, context
                if not (is_admin or self._role_matches(user, cmd, None)):
                    return denied, context
                if not self.loop_detection_supported:
                    return _error(ident, "Loop detection not supported on this hardware\n"), context
                self.ngoam_ran.append(cmd)
                return ok()
            if match := re.fullmatch(r"key chain (\S+) tunnel-encryption", bare):
                if not allowed(cmd):
                    return denied, context
                if undo:
                    self.te_chains.pop(match.group(1), None)
                    self.te_key_strings = {
                        k: v for k, v in self.te_key_strings.items() if k[0] != match.group(1)
                    }
                    return ok()
                self.te_chains.setdefault(match.group(1), {})
                return ok(("te-chain", match.group(1)))
            if bare.startswith("tunnel-encryption "):
                if not self._feature_on("tun_enc_mgr"):
                    return invalid, context
                if not allowed(cmd):
                    return denied, context
                if undo:
                    self._extras_drop(self.te_lines, bare)
                    return ok()
                self._extras_keep(self.te_lines, cmd)
                if re.fullmatch(r"tunnel-encryption (?:policy|peer-ip) \S+", cmd):
                    return ok(("te-mode", cmd))
                return ok()
            if bare.startswith("ngoam "):
                if not self._feature_on("ngoam"):
                    return invalid, context
                if not allowed(cmd):
                    return denied, context
                if bare == "ngoam loop-detection" and not self.loop_detection_supported:
                    return _error(ident, "Loop detection not supported on this hardware\n"), context
                if bare.startswith("ngoam authentication-key"):
                    self.ngoam_key = "" if undo else cmd.split()[-1]
                    return ok()
                if match := re.fullmatch(r"ngoam xconnect hb-interval(?: (\d+))?", bare):
                    if not undo and not (match.group(1) and 150 <= int(match.group(1)) <= 5000):
                        return _error(ident, "% Invalid number, range is (150:5000)\n"), context
                if match := re.fullmatch(r"ngoam profile (\d+)", bare):
                    if not 1 <= int(match.group(1)) <= 1023:
                        return _error(ident, "% Invalid number, range is (1:1023)\n"), context
                if undo:
                    self._extras_drop(self.ngoam_lines, bare)
                    return ok()
                self._extras_keep(self.ngoam_lines, cmd)
                if bare.startswith("ngoam profile ") or bare == "ngoam loop-detection":
                    return ok(("ngoam-mode", cmd))
                return ok()
            return None
        if kind == "interface" and context and bare == "tunnel-encryption":
            if not self._feature_on("tun_enc_mgr"):
                return invalid, context
            place = f"interface {context[1]}"
            if not allowed(f"{place} ; {cmd}", context[1]):
                return denied, context
            if undo:
                self._extras_drop(self.te_lines, f"{place} ; tunnel-encryption")
            else:
                self._extras_keep(self.te_lines, f"{place} ; tunnel-encryption")
            return ok()
        if kind not in ("te-chain", "te-key", "te-mode", "ngoam-mode", "ngoam-flow") or not context:
            return None
        if kind == "te-chain":
            chain = context[1]
            if not allowed(f"key chain {chain} tunnel-encryption ; {cmd}"):
                return denied, context
            match = re.fullmatch(r"key (\S+)", bare)
            if not match:
                return invalid, context
            key = match.group(1)
            if not re.fullmatch(r"[0-9a-fA-F]+", key):
                return _error(
                    ident, "invalid string format - tunnel encryption expects Hex Key Id\n"
                ), context
            if len(key) % 2:
                return _error(
                    ident,
                    "invalid string format - Tunnel Encryption expects even number of characters\n",
                ), context
            if len(key) > 64:
                return _error(ident, "% String exceeded max length of (64)\n"), context
            if undo:
                self.te_chains[chain].pop(key, None)
                self.te_key_strings.pop((chain, key), None)
                return ok()
            self.te_chains[chain].setdefault(key, [])
            return ok(("te-key", f"{chain} {key}"))
        if kind == "te-key":
            chain, key = context[1].split()
            lines = self.te_chains[chain][key]
            if not allowed(f"key chain {chain} tunnel-encryption ; key {key} ; {cmd}"):
                return denied, context
            if match := re.fullmatch(
                r"key-octet-string (?:0 )?(\S+) cryptographic-algorithm"
                r" (AES_128_CMAC|AES_256_CMAC)",
                cmd,
            ):
                if (chain, key) in self.te_key_strings:
                    return _error(ident, "Overwriting key-octet-string is not allowed\n"), context
                octets, algorithm = match.groups()
                if len(octets) not in (32, 64):
                    return _error(
                        ident, "invalid key: Key length should be either 16 or 32 octets\n"
                    ), context
                if len(octets) != {"AES_128_CMAC": 32, "AES_256_CMAC": 64}[algorithm]:
                    return _error(
                        ident, "invalid combination of key and message authentication code\n"
                    ), context
                self.te_key_strings[(chain, key)] = octets
                lines[:] = [x for x in lines if not x.startswith("cryptographic-algorithm")]
                lines.append(f"cryptographic-algorithm {algorithm}")
                return ok()
            if cmd == "no key-octet-string":
                self.te_key_strings.pop((chain, key), None)
                lines[:] = [x for x in lines if not x.startswith("cryptographic-algorithm")]
                return ok()
            if cmd == "no send-lifetime":
                lines[:] = [x for x in lines if not x.startswith("send-lifetime")]
                return ok()
            if match := re.fullmatch(
                r"send-lifetime (?:local )?\S+ \S+ \d+ \d+ (?:duration (\d+)|infinite|.+)", cmd
            ):
                if match.group(1) and not 1800 <= int(match.group(1)) <= 2147483646:
                    return _error(ident, "% Invalid number, range is (1800:2147483646)\n"), context
                lines[:] = [x for x in lines if not x.startswith("send-lifetime")]
                lines.append(cmd)
                return ok()
            return invalid, context
        parent = context[1]
        if kind == "ngoam-flow":
            place = parent
            if not allowed(f"{place} ; {cmd}"):
                return denied, context
            if not re.fullmatch(
                r"(?:ip|ipv6) (?:destination|source)(?: \S+)?"
                r"|mac-address (?:destination|source)(?: \S+)?"
                r"|port (?:destination|source)(?: \d+)?|protocol(?: \d+)?"
                r"|dot1q(?: \d+(?: cos [0-7])?)?",
                bare,
            ):
                return invalid, context
            family = bare.split()[0]
            other = {"ip": "ipv6 ", "ipv6": "ip "}.get(family)
            if (
                not undo
                and other
                and any(x.startswith(f"{place} ; {other}") for x in self.ngoam_lines)
            ):
                return _error(
                    ident, "Cannot configure v6 and v4 address in the same flow\n"
                ), context
            if undo:
                self._extras_drop(self.ngoam_lines, f"{place} ; {bare}")
            else:
                self._extras_keep(self.ngoam_lines, f"{place} ; {cmd}")
            return ok()
        lines = self.te_lines if kind == "te-mode" else self.ngoam_lines
        if not allowed(f"{parent} ; {cmd}"):
            return denied, context
        if kind == "ngoam-mode" and (match := re.fullmatch(r"flow (forward|reverse)", bare)):
            path = f"{parent} ; flow {match.group(1)}"
            if undo:
                self._extras_drop(lines, path)
                return ok()
            self._extras_keep(lines, path)
            return ok(("ngoam-flow", path))
        if kind == "ngoam-mode" and bare.startswith("description"):
            if undo:
                return ok()  # as on cisco-25gb: answered, and the description stays
        if (
            kind == "ngoam-mode"
            and bare.startswith("interface ")
            and not re.fullmatch(r"interface Ethernet\d+/\d+", bare)
        ):
            return invalid, context
        if (
            kind == "ngoam-mode"
            and re.fullmatch(r"oam-channel \d+", bare)
            and bare != "oam-channel 2"
        ):
            return _error(ident, "% Invalid number, range is (2:2)\n"), context
        if undo:
            self._extras_drop(lines, f"{parent} ; {bare}")
        else:
            self._extras_keep(lines, f"{parent} ; {cmd}")
        return ok()

    def backup_text(self) -> str:
        """``show interface switchport backup``, laid out as in Cisco's guide."""
        out = [
            "",
            "Switch Backup Interface Pairs:",
            "",
            "Active Interface        Backup Interface        State",
            "-" * 72,
        ]
        for line in self.l2_lines:
            if match := re.fullmatch(r"interface (\S+) ; switchport backup interface (\S+)", line):
                out.append(f"{match.group(1):<24}{match.group(2):<24}Active Down/Backup Down")
        return "\n".join(out) + "\n"

    def vmtracker_status(self) -> dict[str, Any] | None:
        """``show vmtracker status`` from the connections, as on cisco-25gb."""
        rows = []
        for line in self.l2_lines:
            if match := re.fullmatch(r"vmtracker connection (\S+)", line):
                remote = next(
                    (x for x in self.l2_lines if x.startswith(f"{line} ; remote ip address ")),
                    "",
                )
                address = remote.split()[6] if remote else ""
                connected = f"{line} ; connect" in self.l2_lines
                rows.append(
                    {
                        "name": match.group(1),
                        "host_or_ip": address,
                        "conn_status": "Connected" if connected else "No Connect",
                    }
                )
        if not rows:
            return None
        return {"TABLE_connection": {"ROW_connection": rows[0] if len(rows) == 1 else rows}}

    def evb_state(self) -> dict[str, Any]:
        """``show evb`` from the evb lines, as cisco-25gb printed it with its defaults."""
        values = {"mac": "0180.c200.0000", "resource-wait-delay": 25, "reinit-keep-alive": 25}
        for line in self.l2_lines:
            pattern = r"evb (mac|resource-wait-delay|reinit-keep-alive) (\S+)"
            if match := re.fullmatch(pattern, line):
                values[match.group(1)] = (
                    int(match.group(2)) if match.group(2).isdigit() else match.group(2)
                )
        return {
            "evb_role": "VDP bridge",
            "evb_vdp_mac": values["mac"],
            "evb_rwd": values["resource-wait-delay"],
            "evb_rka": values["reinit-keep-alive"],
            "evb_cnt_recv_vdpdu": 0,
            "evb_cnt_drop_vdpdu": 0,
            "evb_cnt_recv_tlv": 0,
            "evb_cnt_recv_mgr_tlv": 0,
            "evb_cnt_recv_assoc_tlv": 0,
            "evb_cnt_recv_cmd": 0,
        }

    @classmethod
    def _track_kind(cls, definition: str) -> str:
        return next(
            (kind for pattern, kind in cls._TRACK_KINDS if pattern.fullmatch(definition)), ""
        )

    def _track(
        self, user: str, is_admin: bool, cmd: str, ident: int, context: tuple[str, str] | None
    ) -> tuple[dict[str, Any], tuple[str, str] | None] | None:
        """A ``track`` line, or a line inside one; None when ``cmd`` is not one."""
        undo = cmd.startswith("no ")
        line = cmd.removeprefix("no ")
        inside = context is not None and context[0] == "track"
        if not inside or line.startswith("track "):
            match = re.fullmatch(r"track (\S+)(?: (.+))?", line)
            if match is None or (context is not None and not inside):
                return None
            if not (is_admin or self._role_matches(user, f"conf t ; {cmd}", None)):
                return _error(ident, "% Permission denied for the role\n"), context
            if not match.group(1).isdigit() or not 1 <= int(match.group(1)) <= 512:
                return _error(ident, "% Invalid number, range is (1:512)\n"), None
            number, definition = int(match.group(1)), match.group(2)
            if undo:
                users = [
                    n
                    for n, obj in self.tracks.items()
                    if f"object {number}" in [" ".join(i.split()[:2]) for i in obj[1:]]
                ]
                if users:
                    return _error(
                        ident, "ERROR: Object is currently tracked, cannot remove\n"
                    ), None
                self.tracks.pop(number, None)
                return _ok(ident, None), None
            kept = self.tracks.get(number)
            if definition is None:
                if kept is None:
                    return _error(ident, "% Incomplete command\n"), None
                return _ok(ident, None), ("track", str(number))
            definition = re.sub(r"^(ip sla \d+) state$", r"\1", definition)
            kind = self._track_kind(definition)
            if not kind:
                return _error(ident, "% Invalid command\n"), None
            if kept is None:
                self.tracks[number] = [definition]
            elif kept[0] != definition:
                if kind == "boolean" and self._track_kind(kept[0]) == "boolean":
                    kept[0] = definition
                else:
                    return _error(ident, "ERROR: Cannot modify already existing object\n"), None
            return _ok(ident, None), ("track", str(number))
        if cmd == "exit":
            return _ok(ident, None), None
        number = int(context[1])
        obj = self.tracks[number]
        if not (
            is_admin or self._role_matches(user, f"conf t ; track {number} {obj[0]} ; {cmd}", None)
        ):
            return _error(ident, "% Permission denied for the role\n"), context
        kind = self._track_kind(obj[0])
        inner = obj[1:]

        def keep(lines: list[str]) -> tuple[dict[str, Any], tuple[str, str] | None]:
            obj[1:] = lines
            return _ok(ident, None), context

        delay_line = r"delay(?: up (milliseconds )?(\d+))?(?: down (milliseconds )?(\d+))?"
        if delay := re.fullmatch(delay_line, line):
            if undo:
                return keep([i for i in inner if not i.startswith("delay")])
            up_unit, up, down_unit, down = delay.groups()
            if any(
                v is not None and int(v) > 180
                for v, unit in ((up, up_unit), (down, down_unit))
                if not unit
            ):
                return _error(ident, "% Invalid number, range is (0:180)\n"), context
            if any(
                v is not None and not 100 <= int(v) <= 60000
                for v, unit in ((up, up_unit), (down, down_unit))
                if unit
            ):
                return _error(ident, "% Invalid number, range is (100:60000)\n"), context
            old = next((i for i in inner if i.startswith("delay")), "")
            was = re.fullmatch(delay_line, old) if old else None
            if was and not up:
                up_unit, up = was.group(1), was.group(2)
            if was and not down:
                down_unit, down = was.group(3), was.group(4)
            merged = (
                "delay"
                + (f" up {up_unit or ''}{up}" if up else "")
                + (f" down {down_unit or ''}{down}" if down else "")
            )
            return keep([i for i in inner if not i.startswith("delay")] + [merged])
        if line.startswith("vrf member "):
            if kind != "route":
                return _error(ident, "ERROR: Object is not an ip route object\n"), context
            rest = [i for i in inner if not i.startswith("vrf member ")]
            return keep(rest if undo else [*rest, line])
        if obj_match := re.fullmatch(r"object (\d+)(?: (not|weight \d+))?", line):
            if kind not in ("boolean", "threshold"):
                return _error(ident, "% Invalid command\n"), context
            member = int(obj_match.group(1))
            if member == number:
                return _error(ident, "ERROR: Track list cannot contain itself\n"), context
            option = obj_match.group(2) or ""
            if (
                option == "not"
                and kind != "boolean"
                or option.startswith("weight")
                and (obj[0] != "list threshold weight")
            ):
                return _error(ident, "% Invalid command\n"), context
            rest = [i for i in inner if i.split()[:2] != ["object", str(member)]]
            return keep(rest if undo else [*rest, line])
        if thr := re.fullmatch(
            r"threshold (weight|percentage)(?: up (\d+))?(?: down (\d+))?", line
        ):
            if obj[0] != f"list threshold {thr.group(1)}":
                return _error(ident, "% Invalid command\n"), context
            rest = [i for i in inner if not i.startswith("threshold ")]
            up, down = thr.group(2), thr.group(3)
            if not undo and up and down and int(up) <= int(down):
                word = "Weight" if thr.group(1) == "weight" else "Percentage"
                return _error(
                    ident, f"ERROR: Threshold {word} Up should be more than Down\n"
                ), context
            return keep(rest if undo else [*rest, line])
        return _error(ident, "% Invalid command\n"), context

    def track_config(self) -> list[str]:
        """The ``track`` blocks of ``show running-config``, as the switch indents them."""
        out = []
        for number in sorted(self.tracks):
            definition, *inner = self.tracks[number]
            out += [f"track {number} {definition}", *(f"  {line}" for line in inner)]
        return out

    def track_body(self) -> dict[str, Any] | None:
        """``show track``, shaped as on cisco-25gb; None (as there) with no objects."""
        types = {
            "list boolean and": "Booleanand",
            "list boolean or": "Booleanor",
            "list threshold weight": "thresholdweight",
            "list threshold percentage": "thresholdpercentage",
        }
        params = {"line-protocol": "Line-Protocol", "ip routing": "IP-Routing"}
        params["ipv6 routing"] = "IPv6-Routing"
        rows_out = []
        for number in sorted(self.tracks):
            definition, *inner = self.tracks[number]
            words = definition.split()
            row: dict[str, Any] = {
                "st_obj_id": number,
                "st_obj_state": "UP" if number in self.track_up else "DOWN",
                "st_obj_chg_cnt": 1,
                "st_last_chg_time": "00:01:00",
            }
            if words[0] == "interface":
                row |= {
                    "st_obj_type": "interface",
                    "st_obj_instance": words[1],
                    "st_obj_param": params[" ".join(words[2:])],
                }
            elif words[1] == "route":
                row |= {
                    "st_obj_type": "route" if words[0] == "ip" else "v6route",
                    "st_obj_instance": words[2],
                    "st_obj_param": "Reachability",
                }
            elif words[1] == "sla":
                row |= {"st_obj_type": "sla", "st_obj_instance": words[2]}
                row["st_obj_param"] = "Line-Protocol"  # as on the switch, whatever it follows
            else:
                row["st_obj_type"] = types[definition]
                members = [
                    f" object {i.split()[1]} "
                    + ("UP" if int(i.split()[1]) in self.track_up else "DOWN")
                    for i in inner
                    if i.startswith("object ")
                ]
                if members:
                    row["st_track_list_obj"] = members if len(members) > 1 else members[0]
            vrf = next((i.split()[2] for i in inner if i.startswith("vrf member ")), "")
            if vrf:
                row["st_vrf"] = vrf
            used = [
                f"    Track List  {n}"
                for n, obj in self.tracks.items()
                if any(i.split()[:2] == ["object", str(number)] for i in obj[1:])
            ]
            if used:
                row["st_track_list_info"] = used if len(used) > 1 else used[0]
            rows_out.append(row)
        if not rows_out:
            return None
        detail = rows_out if len(rows_out) > 1 else rows_out[0]
        return {"TABLE_track_detail": {"ROW_track_detail": detail}}

    def tunnel_config(self) -> list[str]:
        """The ``interface TunnelN`` blocks of ``show running-config``."""
        out = []
        for number, lines in sorted(self.tunnels.items()):
            out += [f"interface Tunnel{number}", *(f"  {line}" for line in lines)]
        return out

    def _security(
        self, user: str, is_admin: bool, cmd: str, ident: int, context: tuple[str, str] | None
    ) -> tuple[dict[str, Any], tuple[str, str] | None] | None:
        """An ACL, port security, checkpoint or rollback line, or None when ``cmd`` is
        not one."""
        denied = _error(ident, "% Permission denied for the role\n")
        kind = context[0] if context else None
        if kind is None and (m := re.fullmatch(r"(no )?checkpoint (\S+)", cmd)):
            if not (is_admin or self._role_matches(user, cmd, None)):
                return denied, context
            name = m.group(2)
            if m.group(1):
                if name not in self.checkpoints:
                    return _error(ident, f"% Checkpoint {name} does not exist\n"), context
                del self.checkpoints[name]
                return _ok(ident, None), context
            if name in self.checkpoints:
                return _error(ident, f"% Checkpoint {name} already exists\n"), context
            self.checkpoints[name] = (
                self.hostname,
                list(self.admin_lines),
                list(self.security_lines),
            )
            return _ok(ident, {"msg": "Done\n"}), context
        if kind is None and (m := re.fullmatch(r"rollback running-config checkpoint (\S+)", cmd)):
            if not (is_admin or self._role_matches(user, cmd, None)):
                return denied, context
            if m.group(1) not in self.checkpoints:
                return _error(ident, f"% Checkpoint {m.group(1)} does not exist\n"), context
            if "fail" in self.rollback_text.lower():
                return _ok(ident, self.rollback_text), context
            hostname, admin, security = self.checkpoints[m.group(1)]
            self.hostname, self.admin_lines, self.security_lines = (
                hostname,
                list(admin),
                list(security),
            )
            return _ok(ident, self.rollback_text), context
        if kind is None and (m := re.fullmatch(r"(no )?(ip|ipv6) access-list (\S+)", cmd)):
            if not (is_admin or self._role_matches(user, f"conf t ; {cmd}", None)):
                return denied, context
            place = f"{m.group(2)} access-list {m.group(3)}"
            if m.group(1):
                if place not in self.security_lines:
                    return _error(ident, "% ACL not found\n"), context
                self._record(cmd, self.security_lines)
                return _ok(ident, None), None
            if place not in self.security_lines:
                self.security_lines.append(place)
            return _ok(ident, None), ("acl", place)
        if kind == "acl" and context:
            path = f"{context[1]} ; {cmd}"
            if not (is_admin or self._role_matches(user, f"conf t ; {path}", None)):
                return denied, context
            words = cmd.split()
            if words[0] == "no" and len(words) == 2:
                if not any(
                    p.startswith(f"{context[1]} ; {words[1]} ") for p in self.security_lines
                ):
                    return _error(ident, "% Entry not found\n"), context
            elif words[0].isdigit() and any(
                p.startswith(f"{context[1]} ; {words[0]} ") for p in self.security_lines
            ):
                return _error(ident, "% Duplicate sequence number\n"), context
            self._record(path, self.security_lines)
            return _ok(ident, None), context
        if kind == "interface" and context:
            bare = cmd.removeprefix("no ")
            acl = re.fullmatch(
                r"(?:ip (?:port )?access-group|ipv6 (?:port )?traffic-filter) \S+ (?:in|out)", bare
            )
            port_security = bare == "switchport port-security" or bare.startswith(
                "switchport port-security "
            )
            if not (acl or port_security):
                return None
            if port_security and not self._feature_on("eth-port-sec"):
                return _error(ident, "% Invalid command at '^' marker.\n"), context
            path = f"interface {context[1]} ; {cmd}"
            if not (is_admin or self._role_matches(user, f"conf t ; {path}", context[1])):
                return denied, context
            if not cmd.startswith("no "):
                place = f"interface {context[1]}"
                if place not in self.security_lines:
                    self.security_lines.append(place)
            self._record(path, self.security_lines)
            return _ok(ident, None), context
        return None

    def _layer2(
        self, user: str, is_admin: bool, cmd: str, ident: int, context: tuple[str, str] | None
    ) -> tuple[dict[str, Any], tuple[str, str] | None] | None:
        """A role version 14 line (see the module notes), or None when ``cmd`` is not
        one."""
        denied = _error(ident, "% Permission denied for the role\n")
        invalid = _error(ident, "% Invalid command at '^' marker.\n")
        bare = cmd.removeprefix("no ")
        undo = cmd.startswith("no ")
        kind = context[0] if context else None
        if kind is None and (mode := _LAYER2_MODES.fullmatch(bare)):
            if mode.group(1) == "arp access-list" and not self._feature_on("dhcp"):
                return invalid, context
            if not (is_admin or self._role_matches(user, f"conf t ; {cmd}", None)):
                return denied, context
            if undo:
                if bare not in self.security_lines:
                    return _error(ident, "% Not found\n"), context
                self._record(cmd, self.security_lines)
                return _ok(ident, None), None
            if bare not in self.security_lines:
                self.security_lines.append(bare)
            return _ok(ident, None), ("layer2", bare)
        if kind == "layer2" and context:
            path = f"{context[1]} ; {cmd}"
            if not (is_admin or self._role_matches(user, f"conf t ; {path}", None)):
                return denied, context
            if undo and not any(
                p == f"{context[1]} ; {bare}" or p.startswith(f"{context[1]} ; {bare} ")
                for p in self.security_lines
            ):
                return _error(ident, "% Entry not found\n"), context
            self._record(path, self.security_lines)
            return _ok(ident, None), context
        if kind is None and (top := _LAYER2_TOP.match(bare)):
            if top.group(1) in _NEEDS_DHCP and not self._feature_on("dhcp"):
                return invalid, context
            if not (is_admin or self._role_matches(user, f"conf t ; {cmd}", None)):
                return denied, context
            if bare in _LAYER2_DEFAULT_ON:
                self.security_lines = [p for p in self.security_lines if p != f"no {bare}"]
                if undo:
                    self.security_lines.append(cmd)
            elif bare.startswith("hardware access-list tcam region "):
                region = bare.split()[4]
                self.security_lines = [
                    p
                    for p in self.security_lines
                    if not p.startswith(f"hardware access-list tcam region {region} ")
                ]
                if not undo:
                    self.security_lines.append(bare)
            elif undo:
                if bare not in self.security_lines:
                    return _error(ident, "% Not found\n"), context
                self.security_lines.remove(bare)
            elif bare not in self.security_lines:
                self.security_lines.append(bare)
            return _ok(ident, None), context
        if kind == "interface" and context and (line := _LAYER2_INTERFACE.match(bare)):
            if line.group(1) != "mac port access-group" and not self._feature_on("dhcp"):
                return invalid, context
            path = f"interface {context[1]} ; {cmd}"
            if not (is_admin or self._role_matches(user, f"conf t ; {path}", context[1])):
                return denied, context
            place = f"interface {context[1]}"
            if not undo and place not in self.security_lines:
                self.security_lines.append(place)
            if undo:
                self.security_lines = [p for p in self.security_lines if p != f"{place} ; {bare}"]
            elif f"{place} ; {bare}" not in self.security_lines:
                self.security_lines.append(f"{place} ; {bare}")
            return _ok(ident, None), context
        return None

    def tcam_regions(self) -> str:
        """``show hardware access-list tcam region``, after the shape Cisco's guide
        shows, with the sizes set (the fake switch applies them at once)."""
        sizes = dict(_TCAM_DEFAULTS)
        for path in self.security_lines:
            if path.startswith("hardware access-list tcam region "):
                words = path.split()
                sizes[words[4]] = int(words[5])
        names = dict(_TCAM_NAMES)
        return "".join(f"{names[r]} [{r}] size = {sizes[r]:4}\n" for r in names)

    def _admin(
        self, user: str, is_admin: bool, cmd: str, ident: int, context: tuple[str, str] | None
    ) -> tuple[dict[str, Any], tuple[str, str] | None] | None:
        """A Switch admin line, or None when ``cmd`` is not one."""
        denied = _error(ident, "% Permission denied for the role\n")
        bare = cmd.removeprefix("no ")
        undo = cmd.startswith("no ")
        if context and context[0] == "vrf" and bare.startswith("ip name-server "):
            path = f"conf t ; vrf context {context[1]} ; {cmd}"
            if not (is_admin or self._role_matches(user, path, None)):
                return denied, context
            address = bare.split()[2]
            entry = (address, context[1])
            if undo:
                if entry not in self.context_name_servers:
                    return _error(ident, "% Name server not found\n"), context
                self.context_name_servers.remove(entry)
            elif entry not in self.context_name_servers:
                self.context_name_servers.append(entry)
            return _ok(ident, None), context
        if context is not None:
            return None
        if cmd.startswith("clock set "):
            if not (is_admin or self._role_matches(user, cmd, None)):
                return denied, context
            if self.clock_set_needs_none and "clock protocol none vdc 1" not in self.admin_lines:
                return _error(
                    ident,
                    "Setting clock from CLI is not allowed in this VDC. Use the following "
                    'config command to use the "clock set" command. clock protocol none '
                    "vdc <vdc_id>\n",
                ), context
            self.clock_sets.append(cmd.removeprefix("clock set "))
            return _ok(ident, None), context
        if bare.startswith("hostname "):
            if undo or not (is_admin or self._role_matches(user, f"conf t ; {cmd}", None)):
                return denied, context
            self.hostname = bare.split()[1]
            return _ok(ident, None), context
        if bare == "ip domain-lookup":
            if not (is_admin or self._role_matches(user, f"conf t ; {cmd}", None)):
                return denied, context
            self.admin_lines = [line for line in self.admin_lines if line != "no ip domain-lookup"]
            if undo:
                self.admin_lines.append("no ip domain-lookup")
            return _ok(ident, None), context
        key = next((m.group(1) for p in _ADMIN_KEYS if (m := p.match(bare))), None)
        if key is None:
            return None
        if not (is_admin or self._role_matches(user, f"conf t ; {cmd}", None)):
            return denied, context
        if not undo and key.startswith("ntp server ") and not self._ntp_name_resolves(bare):
            # As on cisco-25gb: the line is accepted, then the switch drops the server.
            return _ok(ident, None), context
        if (
            undo
            and not any(line == key or line.startswith(key + " ") for line in self.admin_lines)
            and key not in ("logging console", "logging monitor")
        ):
            return _error(ident, f"% {key} not configured\n"), context
        self.admin_lines = [
            line
            for line in self.admin_lines
            if not (line.removeprefix("no ") == key or line.startswith(key + " "))
        ]
        if undo and key in ("logging console", "logging monitor"):
            self.admin_lines.append(cmd)
        elif not undo:
            self.admin_lines.append(cmd)
        return _ok(ident, None), context

    def _ntp_name_resolves(self, line: str) -> bool:
        """Whether the switch keeps ``ntp server <server> [use-vrf <vrf>]``: an address
        always; a name only when a DNS server is set inside that VRF's own configuration
        (the default VRF: a plain ``ip name-server``), as checked on cisco-25gb (#118)."""
        words = line.split()
        try:
            ipaddress.ip_address(words[2])
        except ValueError:
            pass
        else:
            return True
        vrf = words[words.index("use-vrf") + 1] if "use-vrf" in words else "default"
        if vrf == "default":
            return any(re.fullmatch(r"ip name-server \S+", ln) for ln in self.admin_lines)
        return any(v == vrf for _, v in self.context_name_servers)

    def _protocol(
        self, user: str, is_admin: bool, cmd: str, ident: int, context: tuple[str, str] | None
    ) -> tuple[dict[str, Any], tuple[str, str] | None] | None:
        """A routing protocol line, or None when ``cmd`` is not one."""
        bare = cmd.removeprefix("no ")
        denied = _error(ident, "% Permission denied for the role\n")
        invalid = _error(ident, "% Invalid command at '^' marker.\n")
        for pattern, feature in _PROTOCOL_MODES:
            if pattern.fullmatch(bare):
                if not self._feature_on(feature):
                    return invalid, None
                if not (is_admin or self._role_matches(user, f"conf t ; {cmd}", None)):
                    return denied, None
                self._record(cmd)
                return _ok(ident, None), None if cmd.startswith("no ") else ("protocol", cmd)
        kind = context[0] if context else None
        if kind in (None, "vrf"):
            for prefix, feature in _PROTOCOL_GLOBAL:
                if bare.startswith(prefix):
                    if not self._feature_on(feature):
                        return invalid, context
                    where = f"vrf context {context[1]} ; " if kind == "vrf" and context else ""
                    if not (is_admin or self._role_matches(user, f"conf t ; {where}{cmd}", None)):
                        return denied, context
                    self._record(f"{where}{cmd}")
                    return _ok(ident, None), context
            return None
        if kind == "interface" and context:
            name = context[1]
            for pattern, feature in _PROTOCOL_INTERFACE:
                if match := pattern.match(bare):
                    needed = (
                        feature
                        or {
                            "ospf": "ospf",
                            "ospfv3": "ospfv3",
                            "eigrp": "eigrp",
                            "rip": "rip",
                            "isis": "isis",
                        }[match.group(1)]
                    )
                    if not self._feature_on(needed):
                        return invalid, context
                    path = f"interface {name} ; {cmd}"
                    if not (is_admin or self._role_matches(user, f"conf t ; {path}", name)):
                        return denied, context
                    self._record(path)
                    if not cmd.startswith("no ") and _GROUP_MODES.fullmatch(cmd):
                        return _ok(ident, None), ("protocol", path)
                    return _ok(ident, None), context
            return None
        if kind == "protocol" and context:
            path = f"{context[1]} ; {cmd}"
            interface = None
            if context[1].startswith("interface "):
                interface = context[1].split(" ; ")[0].removeprefix("interface ")
            if not (is_admin or self._role_matches(user, f"conf t ; {path}", interface)):
                return denied, context
            self._record(path)
            if not cmd.startswith("no ") and _PROTOCOL_SUBMODES.fullmatch(cmd):
                return _ok(ident, None), ("protocol", path)
            return _ok(ident, None), context
        return None

    def _run(
        self, user: str, cmd: str, ident: int, context: tuple[str, str] | None
    ) -> tuple[dict[str, Any], tuple[str, str] | None]:
        if any(cmd.startswith(prefix) for prefix in self.reject):
            # Echoes the whole command, password included, so tests can check
            # NXray never passes a switch error on unscrubbed.
            return _error(ident, f"% Rejected by the fake switch: {cmd}\n"), context
        if ";" in cmd or "?" in cmd:
            return _error(ident, "Request contains invalid special characters"), context
        is_admin = "network-admin" in self.roles_of(user)
        denied = _error(ident, "% Permission denied for the role\n")
        interface = context[1] if context and context[0] == "interface" else None
        vlan = int(context[1]) if context and context[0] == "vlan" else None

        if cmd in self.bodies:
            return _ok(ident, self.bodies[cmd]), context
        if mgmt_reply := self._mgmt(user, is_admin, cmd, ident, context):
            return mgmt_reply
        if mon_reply := self._mon(user, is_admin, cmd, ident, context):
            return mon_reply
        if stage_d_reply := self._stage_d(user, is_admin, cmd, ident, context):
            return stage_d_reply
        if extras_reply := self._vxlan_extras(user, is_admin, cmd, ident, context):
            return extras_reply
        if cmd.startswith("show "):
            return self._show(cmd, ident), context
        if automation_reply := self._automation(user, is_admin, cmd, ident, context):
            return automation_reply
        if mpls_reply := self._mpls_set(user, is_admin, cmd, ident, context):
            return mpls_reply
        if iface_reply := self._iface_settings(user, is_admin, cmd, ident, context):
            return iface_reply
        if sys_reply := self._sys_setting(user, is_admin, cmd, ident, context):
            return sys_reply
        if match := re.fullmatch(r"(no |clear )?itd statistics (\S+)", cmd):
            # Typed outside configuration mode, so a role needs a rule naming it as is.
            if not self._feature_on("itd"):
                return _error(ident, "% Invalid command at '^' marker.\n"), context
            if not (is_admin or self._role_matches(user, cmd, None)):
                return denied, context
            if match.group(1) == "no ":
                self.itd_counting.discard(match.group(2))
            elif match.group(1) is None:
                self.itd_counting.add(match.group(2))
            return _ok(ident, None), context
        if l2_reply := self._l2_features(user, is_admin, cmd, ident, context):
            return l2_reply
        if mcast_reply := self._multicast(user, is_admin, cmd, ident, context):
            return mcast_reply
        if nat_reply := self._nat(user, is_admin, cmd, ident, context):
            return nat_reply
        if track_reply := self._track(user, is_admin, cmd, ident, context):
            return track_reply
        if epbr_reply := self._epbr(user, is_admin, cmd, ident, context):
            return epbr_reply
        if protocol_reply := self._protocol(user, is_admin, cmd, ident, context):
            return protocol_reply
        if stp_reply := self._spanning_tree(user, is_admin, cmd, ident, context):
            return stp_reply
        if vpc_reply := self._vpc(user, is_admin, cmd, ident, context):
            return vpc_reply
        if vxlan_reply := self._vxlan(user, is_admin, cmd, ident, context):
            return vxlan_reply
        if monitor_reply := self._monitor(user, is_admin, cmd, ident, context):
            return monitor_reply
        if qos_reply := self._qos(user, is_admin, cmd, ident, context):
            return qos_reply
        if pfc_reply := self._pfc(user, is_admin, cmd, ident, context):
            return pfc_reply
        if pvlan_reply := self._pvlan(user, is_admin, cmd, ident, context):
            return pvlan_reply
        if edge_reply := self._edge(user, is_admin, cmd, ident, context):
            return edge_reply
        if sla_reply := self._ip_sla(user, is_admin, cmd, ident, context):
            return sla_reply
        if admin_reply := self._admin(user, is_admin, cmd, ident, context):
            return admin_reply
        if security_reply := self._security(user, is_admin, cmd, ident, context):
            return security_reply
        if layer2_reply := self._layer2(user, is_admin, cmd, ident, context):
            return layer2_reply
        if loopback_reply := self._loopback(user, is_admin, cmd, ident, context):
            return loopback_reply
        if tunnel_reply := self._tunnel(user, is_admin, cmd, ident, context):
            return tunnel_reply
        if ptp_reply := self._ptp(user, is_admin, cmd, ident, context):
            return ptp_reply
        if telemetry_reply := self._telemetry(user, is_admin, cmd, ident, context):
            return telemetry_reply
        if interface is None and (match := re.fullmatch(r"(no )?sflow (.+)", cmd)):
            rule = "conf t ; no sflow *" if match.group(1) else "conf t ; sflow *"
            if not (is_admin or self._role_allows(user, rule, None)):
                return denied, context
            if not self._feature_on("sflow"):
                return _error(ident, "% Invalid command at '^' marker.\n"), context
            return self._sflow(ident, bool(match.group(1)), match.group(2)), context

        if match := re.fullmatch(r"interface (Ethernet\d+/\d+(?:/\d+)?)", cmd):
            name = match.group(1)
            if name not in self.port_names():
                return _error(ident, "% Invalid interface\n"), None
            if not (is_admin or self._role_allows(user, "interface", name)):
                if self._role_allows(user, "interface", None):
                    # As on cisco-25gb: the role has port rules, but not for this port.
                    return _error(ident, "% Interface permission denied\n"), None
                return denied, None
            return _ok(ident, None), ("interface", name)
        if match := re.fullmatch(r"(no )?interface [Vv]lan ?(\d+)", cmd):
            undo, number = match.group(1), int(match.group(2))
            name = f"Vlan{number}"
            if not self.feature_state.get("interface-vlan", False):
                return _error(ident, "% Invalid command at '^' marker.\n"), None
            rule = "conf t ; no interface Vlan *" if undo else "interface"
            if not (is_admin or self._role_allows(user, rule, name)):
                if self._role_allows(user, "interface", None):
                    return _error(ident, "% Interface permission denied\n"), None
                return denied, None
            if undo:
                if number == 1:
                    return _ok(
                        ident, {"msg": "Warning: Vlan 1 is default vlan and cannot be deleted\n"}
                    ), context
                self.svis.discard(number)
                self.port_state.pop(name, None)
                return _ok(ident, None), context
            if number not in self.svis:
                self.svis.add(number)
                self.port_state[name] = {"routed": True, "admin_up": False}
            return _ok(ident, None), ("interface", name)
        if interface is not None and (
            reply := self._address_command(user, is_admin, cmd, ident, interface)
        ):
            return reply, context
        if interface is not None and (
            reply := self._vrf_member(user, is_admin, cmd, ident, interface)
        ):
            return reply, context
        if match := re.fullmatch(r"(no )?(ip|ipv6) route (\S+) (\S+)", cmd):
            undo, family, prefix, hop = match.groups()
            in_vrf = context[1] if context and context[0] == "vrf" else None
            rule = f"conf t ; {'vrf context * ; ' if in_vrf else ''}{undo or ''}{family} route *"
            if not (is_admin or self._role_allows(user, rule, None)):
                return denied, context
            route = (in_vrf or "default", prefix, hop)
            if undo:
                if route not in self.static_routes:
                    return _error(ident, "% Route not found\n"), context
                self.static_routes.remove(route)
            elif route not in self.static_routes:
                self.static_routes.append(route)
            return _ok(ident, None), context
        if match := re.fullmatch(r"(no )?vrf context (\S+)", cmd):
            undo, name = match.groups()
            rule = "conf t ; no vrf context *" if undo else "vrf context"
            if not (is_admin or self._role_allows(user, rule, None)):
                return denied, None
            if name == "management" and not undo:
                return _ok(ident, None), ("vrf", name)
            if name in ("default", "management"):
                return _error(ident, f"% VRF {name} is reserved\n"), None
            if undo:
                if name not in self.vrfs:
                    return _error(ident, f"% VRF {name} not found\n"), context
                self.vrfs.remove(name)
                self.static_routes = [r for r in self.static_routes if r[0] != name]
                for state in self.port_state.values():
                    if state.get("vrf") == name:
                        _drop_l3(state)
                        state.pop("vrf")
                return _ok(ident, None), context
            if name not in self.vrfs:
                self.vrfs.append(name)
            return _ok(ident, None), ("vrf", name)
        if match := re.fullmatch(r"(no )?interface port-channel(\d+)", cmd):
            undo, number = match.group(1), int(match.group(2))
            name = f"port-channel{number}"
            rule = "conf t ; no interface port-channel *" if undo else "interface"
            if not (is_admin or self._role_allows(user, rule, name)):
                if self._role_allows(user, "interface", None):
                    return _error(ident, "% Interface permission denied\n"), None
                return denied, None
            if undo:
                if number not in self.channels:
                    return _ok(ident, {"msg": f"{name}: port-channel not present\n"}), context
                # As on cisco-25gb: the ports leave the channel with it.
                del self.channels[number]
                self.port_state.pop(name, None)
                return _ok(ident, None), context
            self.channels.setdefault(number, {})
            return _ok(ident, None), ("interface", name)
        if match := re.fullmatch(r"default interface (\S+)", cmd):
            name = match.group(1)
            rule = "conf t ; default interface *"
            if not (is_admin or self._role_allows(user, rule, name)):
                if self._role_allows(user, "interface", None):
                    return _error(ident, "% Interface permission denied\n"), None
                return denied, None
            # As on the switch: back to how it came out of the box.
            self.port_state.pop(name, None)
            return _ok(ident, None), context
        if match := re.fullmatch(r"lacp system-priority (\d+)", cmd):
            if not (is_admin or self._role_allows(user, "conf t ; lacp system-priority *", None)):
                return denied, context
            self.lacp_priority = int(match.group(1))
            return _ok(ident, None), context
        if interface is not None and (
            reply := self._channel_command(user, is_admin, cmd, ident, interface)
        ):
            return reply, context
        if match := _BREAKOUT.fullmatch(cmd):
            undo, module, port, mapping = match.groups()
            rule = (
                "conf t ; no interface breakout module * port * map *"
                if undo
                else "conf t ; interface breakout module * port * map *"
            )
            if not (is_admin or self._role_allows(user, rule, None)):
                return denied, context
            parent = f"Ethernet{module}/{port}"
            if undo:
                if self.breakouts.get(parent) != mapping:
                    return _error(ident, "% Breakout not configured with this map\n"), context
                del self.breakouts[parent]
            elif parent not in ("Ethernet1/50", "Ethernet1/52") or parent in self.breakouts:
                return _error(ident, "% Port does not support breakout\n"), context
            else:
                self.breakouts[parent] = mapping
            for name in list(self.port_state):
                if name == parent or name.startswith(parent + "/"):
                    del self.port_state[name]
            return _ok(ident, None), context
        if interface is not None and (cmd in _INTERFACE_COMMANDS or cmd.startswith("description ")):
            entity = "description *" if cmd.startswith("description ") else cmd
            if not (
                is_admin or self._role_allows(user, f"conf t ; interface * ; {entity}", interface)
            ):
                return denied, context
            state = self.port_state.setdefault(interface, {})
            if cmd == "shutdown":
                state["admin_up"] = False
            elif cmd == "no shutdown":
                state["admin_up"] = True
            elif cmd == "no description":
                state["desc"] = ""
            else:
                state["desc"] = cmd[len("description ") :]
            return _ok(ident, None), context
        if interface is not None:
            for pattern, entity, key in _SETTINGS:
                if match := pattern.fullmatch(cmd):
                    if not (
                        is_admin
                        or self._role_allows(user, f"conf t ; interface * ; {entity}", interface)
                    ):
                        return denied, context
                    return self._setting(ident, interface, cmd, key, match), context
            for pattern, entity, key in _SWITCHPORT:
                if match := pattern.fullmatch(cmd):
                    if not (
                        is_admin
                        or self._role_allows(user, f"conf t ; interface * ; {entity}", interface)
                    ):
                        return denied, context
                    value = match.group(1)
                    self.port_state.setdefault(interface, {})[key] = (
                        "1-4094" if value == "all" else value
                    )
                    return _ok(ident, None), context
        if interface is not None and cmd in _DISCOVERY:
            if not (
                is_admin or self._role_allows(user, f"conf t ; interface * ; {cmd}", interface)
            ):
                return denied, context
            if cmd.removeprefix("no ").startswith("lldp") and not self.lldp:
                # As NX-OS answers a command of a feature that is off.
                return _error(ident, "% Invalid command at '^' marker.\n"), context
            key, value = _DISCOVERY[cmd]
            self.port_state.setdefault(interface, {})[key] = value
            return _ok(ident, None), context
        if match := re.fullmatch(r"mac address-table aging-time (\d+)", cmd):
            rule = "conf t ; mac address-table aging-time *"
            if not (is_admin or self._role_allows(user, rule, None)):
                return denied, context
            self.mac_aging = int(match.group(1))
            return _ok(ident, None), context
        if match := _STATIC_MAC.fullmatch(cmd):
            undo, mac, vlan_text, port = match.groups()
            rule = (
                "conf t ; no mac address-table static *"
                if undo
                else "conf t ; mac address-table static *"
            )
            if not (is_admin or self._role_allows(user, rule, None)):
                return denied, context
            return self._static_mac(ident, bool(undo), mac, vlan_text, port), context
        if match := _CLEAR_MAC.fullmatch(cmd):
            rule = "clear mac address-table dynamic" + (" *" if cmd.count(" ") > 3 else "")
            if not (is_admin or self._role_allows(user, rule, None)):
                return denied, context
            port, mac, mac_vlan, vlan = match.groups()
            self._clear_macs(port, mac, mac_vlan or vlan)
            return _ok(ident, None), context
        if match := re.fullmatch(r"vlan (\d+)", cmd):
            number = int(match.group(1))
            if not (is_admin or self._role_allows(user, "vlan", None)):
                return denied, None
            if number in RESERVED_VLANS:
                return _error(ident, "invalid vlans (reserved values)\n"), None
            self.vlans.setdefault(number, f"VLAN{number:04d}")
            return _ok(ident, None), ("vlan", str(number))
        if vlan is not None and (match := re.fullmatch(r"name (\S+)", cmd)):
            if not (is_admin or self._role_allows(user, "conf t ; vlan * ; name *", None)):
                return denied, context
            self.vlans[vlan] = match.group(1)
            return _ok(ident, None), context
        if match := re.fullmatch(r"no vlan (\d+)", cmd):
            if not (is_admin or self._role_allows(user, "conf t ; no vlan *", None)):
                return denied, context
            number = int(match.group(1))
            if number == 1:
                return _error(ident, "Deletion of VLAN 1 is not allowed!!\n"), context
            self.vlans.pop(number, None)
            return _ok(ident, None), context
        if match := re.fullmatch(r"(no )?feature (.+)", cmd):
            rule = "conf t ; no feature *" if match.group(1) else "conf t ; feature *"
            if not (is_admin or self._role_allows(user, rule, None)):
                return denied, context
            name = _FEATURE_NAMES.get(match.group(2))
            if name is None:
                return _error(ident, f"% Invalid command at '^' marker: {cmd}\n"), context
            if name == "Flexlink" and not match.group(1) and not self.flexlink_supported:
                # As on cisco-25gb (N9K-C92160YC-X).
                return _error(
                    ident, "Feature flexlink is not supported on this platform\n"
                ), context
            if (
                name == "tun_enc_mgr"
                and not match.group(1)
                and not (self.tunnel_encryption_supported)
            ):
                # As on cisco-25gb (N9K-C92160YC-X).
                return _error(
                    ident, "ERROR: Tunnel-encryption cannot be enabled on this system\n"
                ), context
            if name == "tun_enc_mgr" and match.group(1):
                self.te_lines.clear()
            if name == "ngoam" and match.group(1):
                self.ngoam_lines.clear()
                self.ngoam_key = ""
            if name == "tunnel" and not match.group(1) and self._feature_on("nve"):
                # As on cisco-25gb.
                return _error(
                    ident, "feature nv overlay already enabled. Please disable that\n"
                ), context
            if name == "lldp":
                self.lldp = not match.group(1)
            else:
                self.feature_state[name] = not match.group(1)
            if name == "sflow" and match.group(1):
                self.sflow = {}
            if name == "interface-vlan":
                # As on cisco-25gb: on makes Vlan1 (turned off), off removes them all.
                for number in self.svis:
                    self.port_state.pop(f"Vlan{number}", None)
                self.svis = set()
                if not match.group(1):
                    self.svis.add(1)
                    self.port_state["Vlan1"] = {"routed": True, "admin_up": False}
            return _ok(ident, None), context
        if cmd == "copy running-config startup-config":
            if not (is_admin or self._role_allows(user, cmd, None)):
                return denied, context
            if self.save_text is not None:
                return _ok(ident, self.save_text), context
            if self._copying:
                return _error(ident, SAVE_BUSY), context
            self._copying = True
            try:
                time.sleep(self.save_seconds)
            finally:
                self._copying = False
            self.saved = True
            self.startup_text = self.running_config()
            return _ok(ident, None), context
        if cmd in ("terminal dont-ask", "reload"):
            if not (is_admin or self._role_allows(user, cmd, None)):
                return denied, context
            if cmd == "reload":
                # As NX-OS over NX-API: the switch goes down and the request gets no answer.
                self.reloads += 1
                self.saved_at_reload.append(self.saved)
            return _ok(ident, None), context
        if not is_admin:
            return denied, context
        if match := re.fullmatch(r"username (\S+) password (\S+) role (\S+)", cmd):
            name, password, role = match.groups()
            if name in self.users:
                # As on cisco-25gb: an existing account gets the new password at
                # once and keeps every role it had; the named role is added.
                primary = self.users[name][1]
                self.users[name] = (password, primary)
                if role != primary:
                    self.extra_roles.setdefault(name, set()).add(role)
            else:
                self.users[name] = (password, role)
            return _ok(ident, None), context
        if match := re.fullmatch(r"username (\S+) password (\S+)", cmd):
            # Shaped after Cisco's NX-OS guides (the role is optional there),
            # not recorded on cisco-25gb: a new password, the roles kept.
            name, password = match.groups()
            if name not in self.users:
                return _error(ident, f"% User {name} does not exist\n"), context
            self.users[name] = (password, self.users[name][1])
            return _ok(ident, None), context
        if match := re.fullmatch(r"no username (\S+) role (\S+)", cmd):
            # Shaped after Cisco's NX-OS guides, not recorded on cisco-25gb.
            name, role = match.groups()
            if name not in self.users:
                return _error(ident, f"% User {name} does not exist\n"), context
            primary = self.users[name][1]
            extra = self.extra_roles.get(name, set())
            if role in extra:
                extra.discard(role)
            elif role == primary and extra:
                # The primary role goes; another one takes its place.
                new_primary = sorted(extra)[0]
                extra.discard(new_primary)
                self.users[name] = (self.users[name][0], new_primary)
            elif role == primary:
                return _error(ident, "% Cannot remove the last role of a user\n"), context
            return _ok(ident, None), context
        if match := re.fullmatch(r"username (\S+) role (\S+)", cmd):
            name, role = match.groups()
            if name not in self.users:
                return _error(ident, f"% User {name} does not exist\n"), context
            if role not in self.roles and role not in BUILTIN_ROLES:
                return _error(ident, "% Role does not exist\n"), context
            self.extra_roles.setdefault(name, set()).add(role)
            return _ok(ident, None), context
        if match := re.fullmatch(r"no username (\S+)", cmd):
            if self.sessions_block_delete and match.group(1) in self.signed_in:
                return _error(ident, f"{match.group(1)} account cannot be deactivated\n"), context
            self.users.pop(match.group(1), None)
            self.extra_roles.pop(match.group(1), None)
            return _ok(ident, None), context
        return _error(ident, f"% Invalid command: {cmd.split()[0]}\n"), context

    def _sflow(self, ident: int, undo: bool, rest: str) -> dict[str, Any]:
        state = self.sflow
        sources = state.setdefault("sources", set())
        if match := re.fullmatch(r"data-source interface ethernet (\d+/\d+(?:/\d+)?)", rest):
            name = f"Ethernet{match.group(1)}"
            if name not in self.port_names():
                return _error(ident, "% Invalid interface\n")
            channel = self.channel_of(name)
            if channel is not None and not undo:
                # As on cisco-25gb: a port-channel's port is sampled only through it.
                return _error(
                    ident,
                    f"ERR sflow data source eth{match.group(1)}(0x1a005000) is already member "
                    f"of a portchannel po{channel}(0x16000028)\n",
                )
            (sources.discard if undo else sources.add)(name)
        elif match := re.fullmatch(r"data-source interface port-channel (\d+)", rest):
            if int(match.group(1)) not in self.channels:
                return _error(ident, "% Invalid interface\n")
            name = f"port-channel{match.group(1)}"
            (sources.discard if undo else sources.add)(name)
        elif match := re.fullmatch(r"sampling-rate (\d+)", rest):
            if not 4096 <= int(match.group(1)) <= 1_000_000_000:
                return _error(ident, "% Invalid number, range is (4096:1000000000)\n")
            state["rate"] = int(match.group(1))
        elif match := re.fullmatch(r"collector-ip (\S+) vrf (\S+)", rest):
            state["collector"], state["vrf"] = match.groups()
        elif match := re.fullmatch(r"collector-port (\d+)", rest):
            state["port"] = int(match.group(1))
        elif match := re.fullmatch(r"agent-ip (\S+)", rest):
            state["agent"] = match.group(1)
        else:
            return _error(ident, f"% Invalid command at '^' marker: sflow {rest}\n")
        return _ok(ident, None)

    def sflow_text(self) -> str:
        """``show sflow`` as Cisco's guide prints it."""
        state = self.sflow
        lines = [
            f"sflow sampling-rate : {state.get('rate', 4096)}",
            "sflow max-sampled-size : 128",
            "sflow counter-poll-interval : 20",
            "sflow max-datagram-size : 1400",
            f"sflow collector-ip : {state.get('collector', '0.0.0.0')} , vrf : "
            f"{state.get('vrf', 'default')}",
            f"sflow collector-port : {state.get('port', 6343)}",
            f"sflow agent-ip : {state.get('agent', '0.0.0.0')}",
        ]
        lines += [
            f"sflow data-source interface {name}" for name in sorted(state.get("sources", ()))
        ]
        return "\n".join(lines) + "\n"

    def _setting(
        self, ident: int, interface: str, cmd: str, key: str | None, match: re.Match[str]
    ) -> dict[str, Any]:
        state = self.port_state.setdefault(interface, {})
        routed = state.get("routed", False)
        if cmd == "switchport":
            if state.get("ip") or state.get("secondaries") or state.get("ipv6"):
                return _error(ident, "ERROR: Remove the IP address first\n")
            state["routed"] = False
        elif cmd == "no switchport":
            state["routed"] = True
        elif cmd.startswith("no storm-control action"):
            state.pop("storm_action", None)
        elif cmd == "no load-interval counter 1":
            state.pop("load_interval", None)
        elif cmd.startswith("no ip address"):
            if state.get("ip") != match.group(1):
                return _error(ident, "% Address not found\n")
            if state.get("secondaries"):
                return _error(ident, "% Remove the secondary addresses first\n")
            state.pop("ip", None)
        elif key == "ip" and not routed:
            return _error(ident, "% IP address not allowed on a switched port\n")
        elif key == "mtu" and not routed and match.group(1) not in ("1500", "9216"):
            return _error(ident, "ERROR: MTU on L2 interfaces can only be 1500 or 9216\n")
        elif key is not None:
            state[key] = match.group(1)
        return _ok(ident, None)

    def _address_command(
        self, user: str, is_admin: bool, cmd: str, ident: int, interface: str
    ) -> dict[str, Any] | None:
        """Extra IPv4 (secondary) and IPv6 addresses; None for any other command."""
        denied = _error(ident, "% Permission denied for the role\n")
        secondary = re.fullmatch(r"(no )?ip address (\S+) secondary", cmd)
        ipv6 = re.fullmatch(r"(no )?ipv6 address (\S+)", cmd)
        match = secondary or ipv6
        if match is None:
            return None
        undo, address = match.groups()
        entity = "ipv6 address *" if ipv6 else "ip address *"
        if undo:
            entity = "no " + entity
        if not (is_admin or self._role_allows(user, f"conf t ; interface * ; {entity}", interface)):
            return denied
        state = self.port_state.setdefault(interface, {})
        if not state.get("routed"):
            return _error(ident, "% IP address not allowed on a switched port\n")
        key = "ipv6" if ipv6 else "secondaries"
        if secondary and not undo and not state.get("ip"):
            return _error(ident, "% Configure the primary address first\n")
        found = state.setdefault(key, [])
        if undo:
            if address not in found:
                return _error(ident, "% Address not found\n")
            found.remove(address)
        elif address not in found:
            found.append(address)
        return _ok(ident, None)

    def _vrf_member(
        self, user: str, is_admin: bool, cmd: str, ident: int, interface: str
    ) -> dict[str, Any] | None:
        """``vrf member <name>`` and its ``no`` form; None for any other command."""
        match = re.fullmatch(r"(no )?vrf member (\S+)", cmd)
        if match is None:
            return None
        undo, name = match.groups()
        entity = "no vrf member *" if undo else "vrf member *"
        if not (is_admin or self._role_allows(user, f"conf t ; interface * ; {entity}", interface)):
            return _error(ident, "% Permission denied for the role\n")
        state = self.port_state.setdefault(interface, {})
        if not state.get("routed"):
            return _error(ident, "% Configure layer 3 on the interface first\n")
        if undo:
            if state.get("vrf", "default") != name:
                return _error(ident, f"% {interface} is not a member of VRF {name}\n")
            state.pop("vrf", None)
        else:
            if name not in self.vrfs:
                return _error(ident, f"% VRF {name} does not exist\n")
            state["vrf"] = name
        _drop_l3(state)
        return _ok(ident, {"msg": f"Warning: Deleted all L3 config on interface {interface}\n"})

    def vrf_of(self, name: str) -> str:
        return self.port_state.get(name, {}).get("vrf", "default")

    def licence_usage(self) -> dict[str, Any]:
        """``show license usage``, with the rows and keys cisco-25gb gave (2026-11-12)."""

        def row(name: str, installed: bool) -> dict[str, str]:
            return {
                "feature_name": name,
                "lic_installed": "Yes" if installed else "No",
                "count": "  -",
                "status": "Unused",
                "expiry_date": "never" if installed else "",
                "comments": "-",
            }

        return {
            "TABLE_show_lic_usage": {
                "ROW_show_lic_usage": [
                    row("N9K_LIC_1G", False),
                    row("VPN_FABRIC", self.vpn_fabric),
                    row("LAN_ENTERPRISE_SERVICES_PKG", True),
                ]
            }
        }

    def vrf_table(self) -> dict[str, Any]:
        """``show vrf``, shaped as recorded on cisco-25gb."""
        names = ["default", "management", *self.vrfs]
        found = [
            {"vrf_name": n, "vrf_id": i, "vrf_state": "Up", "vrf_reason": "--"}
            for i, n in enumerate(names, 1)
        ]
        return {"TABLE_vrf": {"ROW_vrf": found}}

    def vrf_interfaces(self) -> dict[str, Any]:
        """``show vrf interface``: the VLAN interfaces, mgmt0, the routed ports and the
        loopbacks."""
        ids = {n: i for i, n in enumerate(["default", "management", *self.vrfs], 1)}
        names = [f"Vlan{n}" for n in sorted(self.svis)]
        found: list[dict[str, Any]] = [{"if_name": n, "vrf_name": self.vrf_of(n)} for n in names]
        found.append({"if_name": "mgmt0", "vrf_name": "management"})
        for name, state in sorted(self.port_state.items(), key=lambda item: _port_key(item[0])):
            if state.get("routed") and name.startswith(("Ethernet", "loopback")):
                found.append({"if_name": name, "vrf_name": self.vrf_of(name)})
        for row in found:
            row.update(vrf_id=ids[row["vrf_name"]], soo="--")
        return {"TABLE_if": {"ROW_if": found}}

    def ipv4_static(self) -> dict[str, Any]:
        """``show ip static-route vrf all``, shaped as recorded on cisco-25gb; a route is
        installed when an interface in its VRF has an address in the next hop's network."""

        def installed(vrf: str, hop: str) -> bool:
            if vrf == "management":
                return True
            for name, state in self.port_state.items():
                if state.get("routed") and self.vrf_of(name) == vrf and state.get("ip"):
                    if ipaddress.ip_address(hop) in ipaddress.ip_interface(state["ip"]).network:
                        return True
            return False

        found = []
        for vrf in ["default", "management", *self.vrfs]:
            routes = [r for r in self.static_routes if r[0] == vrf and ":" not in r[1]]
            if not routes:
                continue
            rows = [
                {
                    "prefix_addr_msk": prefix,
                    "nhop_addr_msk": f"{hop}/32",
                    "nhop_vrf_info": "",
                    "nhop_intr_info": "",
                    "urib_stat": "    (installed in urib)"
                    if installed(vrf, hop)
                    else "    (not installed in urib)",
                    "nhop_urib_stat": "    rnh(installed in urib)",
                }
                for _, prefix, hop in routes
            ]
            found.append(
                {
                    "cntxt_name": vrf,
                    "TABLE_each_vrf": {"ROW_each_vrf": rows[0] if len(rows) == 1 else rows},
                }
            )
        return {"TABLE_vrf_all": {"ROW_vrf_all": found}} if found else {}

    def ipv6_static(self) -> dict[str, Any]:
        """``show ipv6 static-route vrf all``, shaped as recorded: a list of tables."""
        routes = [
            {"ROW_route": {"prefix-out": prefix, "next-hop": f"{hop}/128", "pref": 1,
                           "next-hop-vrf": vrf}}
            for vrf, prefix, hop in self.static_routes
            if ":" in prefix
        ]  # fmt: skip
        vrfs = [{"ROW_vrf": {"vrf-name-out": v}} for v in ["default", "management", *self.vrfs]]
        return {"TABLE_route": routes, "TABLE_vrf": vrfs} if routes else {"TABLE_vrf": vrfs}

    def _channel_command(
        self, user: str, is_admin: bool, cmd: str, ident: int, interface: str
    ) -> dict[str, Any] | None:
        """The port-channel and LACP commands inside an interface; None for any other."""
        denied = _error(ident, "% Permission denied for the role\n")
        checks = (
            (
                re.fullmatch(r"channel-group (\d+)(?: mode (active|passive|on))?", cmd),
                "channel-group *",
            ),
            (re.fullmatch(r"no channel-group", cmd), "no channel-group"),
            (re.fullmatch(r"lacp rate (normal|fast)", cmd), "lacp rate *"),
            (re.fullmatch(r"lacp port-priority (\d+)", cmd), "lacp port-priority *"),
            (re.fullmatch(r"lacp min-links (\d+)", cmd), "lacp min-links *"),
        )
        for match, entity in checks:
            if match is None:
                continue
            if not (
                is_admin or self._role_allows(user, f"conf t ; interface * ; {entity}", interface)
            ):
                return denied
            state = self.port_state.setdefault(interface, {})
            current = self.channel_of(interface)
            if entity == "channel-group *":
                number, mode = int(match.group(1)), match.group(2) or "on"
                if mode != "on" and not self.lacp_on():
                    return _error(ident, "% LACP is not enabled\n")
                if current is not None and current != number:
                    return _error(ident, f"{interface} is already in port-channel{current}\n")
                members = self.channels.setdefault(number, {})
                if any(other != mode for port, other in members.items() if port != interface):
                    return _error(
                        ident,
                        "Port-channel mode cannot be changed in a non-empty port-channel, and "
                        "port mode must match with port-channel mode\n",
                    )
                members[interface] = mode
            elif entity == "no channel-group":
                if current is not None:
                    del self.channels[current][interface]
            elif entity == "lacp rate *":
                if current is not None and state.get("admin_up", True):
                    return _error(
                        ident, "Cannot set lacp rate. Port is not admin down in port-channel\n"
                    )
                state["lacp_rate"] = match.group(1)
            elif entity == "lacp port-priority *":
                state["lacp_priority"] = int(match.group(1))
            else:
                state["min_links"] = int(match.group(1))
            return _ok(ident, None)
        return None

    def lacp_on(self) -> bool:
        return self.feature_state.get("lacp", True)

    def channel_of(self, port: str) -> int | None:
        return next((n for n, members in self.channels.items() if port in members), None)

    def channel_summary(self) -> dict[str, Any]:
        """``show port-channel summary`` for ``channels``: port-channel43's two ports as
        recorded (up), any other port down (nothing is plugged in)."""
        recorded = {
            m["port"]: m["port-status"]
            for m in load_fixture("show_port_channel_summary")["TABLE_channel"]["ROW_channel"][
                "TABLE_member"
            ]["ROW_member"]
        }
        found = []
        for number, members in sorted(self.channels.items()):
            rows = [
                {"port": port, "port-status": recorded.get(port, "D") if number == 43 else "D"}
                for port in sorted(members, key=_port_key)
            ]
            row: dict[str, Any] = {
                "group": str(number),
                "port-channel": f"port-channel{number}",
                "layer": "S",
                "status": "U" if any(r["port-status"] == "P" for r in rows) else "D",
                "type": "Eth",
                "prtcl": "LACP" if any(m != "on" for m in members.values()) else "NONE",
            }
            if rows:
                row["TABLE_member"] = {"ROW_member": rows[0] if len(rows) == 1 else rows}
            found.append(row)
        if not found:
            return {}
        return {"TABLE_channel": {"ROW_channel": found[0] if len(found) == 1 else found}}

    def channel_database(self) -> dict[str, Any]:
        found = []
        for number, members in sorted(self.channels.items()):
            rows = [
                {"port": p, "mode": m, "port-status": "down"} for p, m in sorted(members.items())
            ]
            row: dict[str, Any] = {
                "interface": f"port-channel{number}",
                "total-ports": str(len(rows)),
            }
            if rows:
                row["TABLE_member"] = {"ROW_member": rows[0] if len(rows) == 1 else rows}
            found.append(row)
        if not found:
            return {}
        return {"TABLE_interface": {"ROW_interface": found[0] if len(found) == 1 else found}}

    def descriptions(self) -> dict[str, Any]:
        """``show interface description``: the recorded ports, then the port-channels."""
        rows = [
            dict(row)
            for row in load_fixture("show_interface_description")["TABLE_interface"][
                "ROW_interface"
            ]
            if not row["interface"].startswith("port-channel")
        ]
        for row in rows:
            desc = self.port_state.get(row["interface"], {}).get("desc")
            if desc is not None:
                row.pop("desc", None)
                if desc:
                    row["desc"] = desc
        for number in sorted(self.channels):
            name = f"port-channel{number}"
            row = {"interface": name}
            desc = self.port_state.get(name, {}).get(
                "desc", "storage-server" if number == 43 else ""
            )
            if desc:
                row["desc"] = desc
            rows.append(row)
        for svi in self.svi_rows():
            row = {"interface": svi["interface"]}
            if svi.get("svi_desc"):
                row["desc"] = svi["svi_desc"]
            rows.append(row)
        return {"TABLE_interface": {"ROW_interface": rows}}

    def lacp_interfaces(self) -> dict[str, Any]:
        body = load_fixture("show_lacp_interface")
        for row in body["TABLE_lacp_intf"]["ROW_lacp_intf"]:
            state = self.port_state.get(row["interface"], {})
            if "lacp_rate" in state:
                row["localport"]["local-timeout"] = (
                    "Short" if state["lacp_rate"] == "fast" else "Long"
                )
            if "lacp_priority" in state:
                row["localport"]["local-port-priority"] = hex(state["lacp_priority"])
        return body

    def lacp_neighbors(self) -> dict[str, Any]:
        """The recorded neighbor of port-channel43's ports, while they are still in it."""
        body = load_fixture("show_lacp_neighbor")
        channel = body["TABLE_interface"]["ROW_interface"]
        members = channel["TABLE_member"]["ROW_member"]
        kept = [m for m in members if m["port"] in self.channels.get(43, {})]
        if not kept:
            return {}
        channel["TABLE_member"]["ROW_member"] = kept[0] if len(kept) == 1 else kept
        return body

    def macs(self) -> list[dict[str, Any]]:
        """The MAC address table's rows, starting from the recorded ones."""
        if self.mac_rows is None:
            self.mac_rows = list(
                load_fixture("show_mac_address_table")["TABLE_mac_address"]["ROW_mac_address"]
            )
        return self.mac_rows

    def _static_mac(
        self, ident: int, undo: bool, mac: str, vlan_text: str, port: str | None
    ) -> dict[str, Any]:
        vlan = int(vlan_text)
        if vlan not in self.vlans:
            return _error(ident, f"ERROR: vlan {vlan} not configured\n")
        rows = self.macs()
        found = [
            row
            for row in rows
            if row["disp_mac_addr"] == mac
            and row["disp_vlan"] == str(vlan)
            and row["disp_type"] == "static"
        ]
        if undo:
            if not found:
                return _error(ident, "ERROR: Entry does not exist\n")
            rows.remove(found[0])
            return _ok(ident, None)
        if port is not None and port not in self.port_names():
            return _error(ident, "% Invalid interface\n")
        # A static entry replaces what was learned for the address in that VLAN.
        self.mac_rows = [
            row
            for row in rows
            if not (row["disp_mac_addr"] == mac and row["disp_vlan"] == str(vlan))
        ]
        self.mac_rows.append(
            {
                "disp_mac_addr": mac,
                "disp_type": "static",
                "disp_vlan": str(vlan),
                "disp_age": "-",
                "disp_is_secure": "F",
                "disp_is_ntfy": "F",
                # How a dropped entry shows is a guess: never seen on cisco-25gb.
                "disp_port": port.replace("Ethernet", "Eth") if port else "Drop",
            }
        )
        return _ok(ident, None)

    def _clear_macs(self, port: str | None, mac: str | None, vlan: str | None) -> None:
        short = port.replace("Ethernet", "Eth") if port else None

        def cleared(row: dict[str, Any]) -> bool:
            if row["disp_type"] != "dynamic":
                return False
            if short is not None and row["disp_port"] != short:
                return False
            if mac is not None and row["disp_mac_addr"] != mac:
                return False
            return vlan is None or row["disp_vlan"] == vlan

        self.mac_rows = [row for row in self.macs() if not cleared(row)]

    def discovery(self, name: str, protocol: str) -> dict[str, Any]:
        """``show cdp interface <port>`` (as recorded) or ``show lldp interface <port>``
        (shaped after Cisco's guides, never seen on cisco-25gb)."""
        state = self.port_state.get(name, {})
        if protocol == "cdp":
            row = dict(load_fixture("show_cdp_interface")["TABLE_cdp_all"]["ROW_cdp_all"])
            row["intf_id"] = name
            row["cdp_intf_enabled"] = "enabled" if state.get("cdp", True) else "disabled"
            return {"TABLE_cdp_all": {"ROW_cdp_all": row}}
        return {
            "TABLE_interface": {
                "ROW_interface": {
                    "interface": name,
                    "tx_enabled": "TRUE" if state.get("lldp_transmit", True) else "FALSE",
                    "rx_enabled": "TRUE" if state.get("lldp_receive", True) else "FALSE",
                }
            }
        }

    def port_names(self) -> list[str]:
        """Every Ethernet port, with split ports listed as their four parts."""
        names = [row["interface"] for row in self._expand(load_fixture("show_interface_status"))]
        return [name for name in names if name.startswith("Ethernet")]

    def _expand(self, body: dict[str, Any]) -> list[dict[str, Any]]:
        """A body's rows, a split port's row replaced by four renamed copies."""
        found = []
        for row in body["TABLE_interface"]["ROW_interface"]:
            mapping = self.breakouts.get(row.get("interface", ""))
            if mapping is None:
                found.append(row)
                continue
            for part in range(1, 5):
                copy = dict(row, interface=f"{row['interface']}/{part}")
                if "speed" in copy:
                    copy["speed"] = "25G" if mapping == "25g-4x" else "10G"
                if "eth_bw" in copy:
                    copy["eth_bw"] = 25_000_000 if mapping == "25g-4x" else 10_000_000
                found.append(copy)
        body["TABLE_interface"]["ROW_interface"] = found
        return found

    def _row_for(self, fixture: str, name: str, template: str) -> dict[str, Any]:
        """One port's row from a recorded all-ports body; a split port's from its parent."""
        rows = load_fixture(fixture)["TABLE_interface"]["ROW_interface"]
        by_name = {row["interface"]: row for row in rows}
        row = by_name.get(name) or by_name.get(name.rsplit("/", 1)[0]) or by_name[template]
        return dict(row, interface=name)

    def capabilities(self, name: str) -> dict[str, Any]:
        """``show interface <port> capabilities``, from the two recorded kinds."""
        base = name.rsplit("/", 1)[0] if name.count("/") == 2 else name
        fixture = (
            "show_interface_capabilities_qsfp"
            if base in ("Ethernet1/50", "Ethernet1/52") and base == name
            else "show_interface_capabilities_sfp"
        )
        row = dict(load_fixture(fixture)["TABLE_interface"]["ROW_interface"], interface=name)
        if name.count("/") == 2:
            row["speed"] = "10000,25000"
        return {"TABLE_interface": {"ROW_interface": row}}

    def flowcontrol(self, name: str) -> dict[str, Any]:
        row = self._row_for("show_interface_flowcontrol", name, "Ethernet1/1")
        state = self.port_state.get(name, {})
        if "flow_receive" in state:
            row["recv_admin"] = row["recv_oper"] = state["flow_receive"]
        if "flow_send" in state:
            row["send_admin"] = row["send_oper"] = state["flow_send"]
        return {"TABLE_interface": {"ROW_interface": row}}

    def storm_control(self, name: str) -> dict[str, Any]:
        row = self._row_for("show_interface_counters_storm_control", name, "Ethernet1/1")
        state = self.port_state.get(name, {})
        for key, field_name in (
            ("storm_broadcast", "eth_bcast_supp"),
            ("storm_multicast", "eth_mcast_supp"),
            ("storm_unicast", "eth_ucast_supp"),
        ):
            if key in state:
                row[field_name] = state[key]
        if "storm_action" in state:
            row["supp_action"] = f"[{state['storm_action']}]"
        return {"TABLE_interface": {"ROW_interface": row}}

    def ip_interfaces(self) -> dict[str, Any]:
        """``show ip interface vrf all``: mgmt0 as recorded, plus routed ports with an address."""
        body = load_fixture("show_ip_interface_vrf_all")
        rows = [body["TABLE_intf"]["ROW_intf"]]
        for name, state in sorted(self.port_state.items()):
            if state.get("routed") and state.get("ip"):
                address, _, masklen = state["ip"].partition("/")
                row: dict[str, Any] = {
                    "vrf-name-out": state.get("vrf", "default"),
                    # Written short, as NX-OS writes port names here.
                    "intf-name": name.replace("Ethernet", "Eth"),
                    "prefix": address,
                    "masklen": int(masklen),
                    "mtu": int(state.get("mtu", 1500)),
                }
                extra = []
                for text in state.get("secondaries", []):
                    prefix, _, length = text.partition("/")
                    extra.append({"prefix1": prefix, "masklen1": int(length)})
                if extra:
                    row["TABLE_secondary_address"] = {
                        "ROW_secondary_address": extra[0] if len(extra) == 1 else extra
                    }
                rows.append(row)
        return {"TABLE_intf": {"ROW_intf": rows[0] if len(rows) == 1 else rows}}

    def ipv6_interfaces(self) -> dict[str, Any]:
        """``show ipv6 interface vrf all``, shaped as recorded on cisco-25gb."""
        rows = []
        for name, state in sorted(self.port_state.items()):
            if state.get("routed") and state.get("ipv6"):
                addresses = [{"addr": a} for a in state["ipv6"]]
                rows.append(
                    {
                        "vrf-name-out": state.get("vrf", "default"),
                        "intf-name": name,
                        "prefix": state["ipv6"][0],
                        "linklocal-addr": "fe80::7279:b3ff:fe00:1",
                        "mtu": int(state.get("mtu", 1500)),
                        "TABLE_addr": {
                            "ROW_addr": addresses[0] if len(addresses) == 1 else addresses
                        },
                    }
                )
        if not rows:
            return {}
        return {"TABLE_intf": {"ROW_intf": rows[0] if len(rows) == 1 else rows}}

    def svi_rows(self) -> list[dict[str, Any]]:
        """The VLAN interfaces as ``show interface vlan<n>`` writes them."""
        found = []
        for number in sorted(self.svis):
            state = self.port_state.get(f"Vlan{number}", {})
            up = state.get("admin_up", False)
            row: dict[str, Any] = {
                "interface": f"Vlan{number}",
                "svi_admin_state": "up" if up else "down",
                "svi_line_proto": "up" if up and number in self.vlans else "down",
                "svi_mtu": str(state.get("mtu", 1500)),
            }
            if not up:
                row["svi_rsn_desc"] = "Administratively down"
            if state.get("desc"):
                row["svi_desc"] = state["desc"]
            found.append(row)
        return found

    def switchports(self) -> dict[str, Any]:
        """``show interface switchport`` with the VLAN settings changed so far."""
        body = load_fixture("show_interface_switchport")
        for row in self._expand(body):
            state = self.port_state.get(row["interface"], {})
            if state.get("routed"):
                row["switchport"] = "Disabled"
            if "mode" in state:
                row["oper_mode"] = state["mode"]
            if "access" in state:
                row["access_vlan"] = state["access"]
            if "native" in state:
                row["native_vlan"] = state["native"]
            if "allowed" in state:
                row["trunk_vlans"] = state["allowed"]
        return body

    def vlan_brief(self) -> dict[str, Any]:
        """``show vlan brief`` for ``vlans``; ports listed as the switch lists them."""
        ports = self.switchports()["TABLE_interface"]["ROW_interface"]
        rows = []
        for number, name in sorted(self.vlans.items()):
            members = []
            for port in ports:
                if port["oper_mode"] == "access" and int(port["access_vlan"]) == number:
                    members.append(port["interface"])
                elif port["oper_mode"] == "trunk" and number in _vlan_numbers(port["trunk_vlans"]):
                    members.append(port["interface"])
            row = {
                "vlanshowbr-vlanid": str(number),
                "vlanshowbr-vlanid-utf": str(number),
                "vlanshowbr-vlanname": name,
                "vlanshowbr-vlanstate": "active",
                "vlanshowbr-shutstate": "noshutdown",
            }
            if members:
                row["vlanshowplist-ifidx"] = ",".join(members)
            rows.append(row)
        return {
            "TABLE_vlanbriefxbrief": {"ROW_vlanbriefxbrief": rows[0] if len(rows) == 1 else rows}
        }

    def features(self) -> dict[str, Any]:
        """``show feature`` as recorded, with lldp on or off as ``lldp`` says and the
        others as ``feature_state`` says."""
        body = load_fixture("show_feature_full")
        for row in body["TABLE_cfcFeatureCtrlTable"]["ROW_cfcFeatureCtrlTable"]:
            name = row["cfcFeatureCtrlName2"]
            on = self.lldp if name == "lldp" else self.feature_state.get(name)
            if on is not None:
                row["cfcFeatureCtrlOpStatus2"] = "enabled" if on else "disabled"
        return body

    # ---- TWAMP, RMON, flow analytics and maintenance mode (stage E7) --------------------

    _TWAMP_RANGES = {"port": (1, 65535), "timer inactivity": (1, 6000)}
    _FLOW_HEADS = ("exporter", "record", "monitor", "profile", "filter", "event")
    _FLOW_FIXED = {
        "record": (
            "match datalink mac source-address", "match datalink mac destination-address",
            "match datalink ethertype", "match datalink vlan", "match ip source address",
            "match ip destination address", "match ip protocol", "match ip tos",
            "match transport source-port", "match transport destination-port",
            "collect counter bytes", "collect timestamp sys-uptime first",
            "collect timestamp sys-uptime last", "collect transport tcp flags",
        ),
        "event": ("group drop-events", "group latency-events"),
    }  # fmt: skip
    # What the switch KEEPS of a record: the rest is taken and dropped (cisco-25gb, 2026-11-13).
    _FLOW_KEPT = (
        "match ip source address", "match ip destination address", "match ip protocol",
        "match ip tos", "match transport source-port", "match transport destination-port",
        "collect counter bytes", "collect timestamp sys-uptime first",
        "collect timestamp sys-uptime last",
    )  # fmt: skip
    _MAINT_RANGES = {"timeout": (5, 65535), "snapshot-delay": (0, 65535), "maint-delay": (0, 65535)}
    _MAINT_REASONS = (
        "HW_ERROR", "SVC_FAILURE", "KERN_FAILURE", "WDOG_TIMEOUT", "FATAL_ERROR",
        "LC_FAILURE", "MANUAL_RELOAD", "MAINTENANCE",
    )  # fmt: skip

    def _keep(self, path: str, replace: str | None = None) -> None:
        """Keep one line of ``mon_lines``; ``replace`` is the start of the lines it replaces."""
        if replace is not None:
            self.mon_lines[:] = [i for i in self.mon_lines if not i.startswith(replace)]
        if path not in self.mon_lines:
            self.mon_lines.append(path)

    def twamp_config_text(self) -> str:
        keep = [i for i in self.mon_lines if "twamp" in i.split(" ; ")[0]]
        return "\n".join(["feature sla twamp-server", *_nested(keep)]) + "\n"

    def flow_config_text(self) -> str:
        keep = [i for i in self.mon_lines if i.startswith("flow ")]
        parts = ["feature analytics", "", "flow timeout 10", *_nested(keep)]
        return "\n" + "\n".join(parts) + "\n"

    def rmon_events_text(self) -> str:
        out = []
        for number, e in sorted(self.rmon_events.items()):
            cause = " and ".join(
                p
                for p in (
                    "log" if e["log"] else "",
                    f"trap to community {e['trap']}" if e["trap"] else "",
                )
                if p
            )
            out += [
                f"Event {number} is active, owned by {e['owner']}".rstrip()
                if e["owner"]
                else f"Event {number} is active, owned by",
                f"Description is {e['description']}" if e["description"] else "Description is",
                f" Event firing causes {cause or 'nothing'}, last fired never",
            ]
        return "\n".join(out) + ("\n" if out else "")

    def rmon_alarms_text(self, high: bool) -> str:
        out = []
        for number, a in sorted(self.rmon_alarms.items()):
            if a["hc"] != high:
                continue
            head = "High Capacity Alarm" if high else "Alarm"
            startup = {"1": "rising alarm", "2": "falling alarm"}.get(
                a.get("startup", ""), "rising or falling alarm"
            )
            out += [
                f"{head} {number} is active, owned by {a['owner']}".rstrip(),
                f"Monitors {a['oid']} every {a['interval']} second(s)",
                f" Taking {a['sample']} samples, last value was 0",
                f"  Rising threshold is {a['rising']}, assigned to event {a['rising_event']}",
                f"  Falling threshold is {a['falling']}, assigned to event {a['falling_event']}",
                f" On startup enable {startup}",
            ]
        return "\n".join(out) + ("\n" if out else "")

    def maint_value(self, word: str) -> str | None:
        found = [i for i in self.mon_lines if i.startswith(f"system mode maintenance {word} ")]
        return found[0].rsplit(" ", 1)[1] if found else None

    def _mon_text(self, cmd: str) -> str | None:
        """The text of a show command of this stage, or None for another command."""
        if cmd == "show ip sla twamp session":
            return "\nIP SLAs Responder TWAMP is: Disabled\n"
        if cmd == "show ip sla twamp standards":
            return (
                "\nFeature                   Organization    Standard\n"
                "TWAMP Server              IETF            RFC5357\n"
                "TWAMP Reflector           IETF            RFC5357\n"
            )
        if cmd == "show running-config | section twamp":
            return self.twamp_config_text()
        if cmd == "show running-config analytics all":
            return self.flow_config_text()
        if cmd == "show rmon events":
            return self.rmon_events_text()
        if cmd == "show rmon alarms":
            return self.rmon_alarms_text(False)
        if cmd == "show rmon hcalarms":
            return self.rmon_alarms_text(True)
        if cmd == "show rmon info":
            plain = sum(1 for a in self.rmon_alarms.values() if not a["hc"])
            return (
                "Maximum allowed 32 bit or 64 bit alarms : 512\n"
                f"Number of 32 bit alarms configured : {plain}\n"
                f"Number of 64 bit hcalarms configured : {len(self.rmon_alarms) - plain}\n"
            )
        if cmd == "show system mode":
            return f"System Mode: {self.maint_mode}\n"
        if cmd == "show maintenance timeout":
            return f"Maintenance mode timeout value: {self.maint_value('timeout') or 0} minutes\n"
        for word, label in (
            ("maint-delay", "maintenance CLI release delay"),
            ("snapshot-delay", "after_maintenance snapshot delay"),
        ):
            if cmd == f"show maintenance {word}":
                value = self.maint_value(word)
                if value is None:
                    return f"{label} default value: 120 seconds\n"
                return f"{label} value: {value} seconds\n"
        if cmd == "show maintenance on-reload reset-reasons":
            kept = [
                r
                for r in self._MAINT_REASONS
                if f"system mode maintenance on-reload reset-reason {r}" in self.mon_lines
            ]
            if not kept:
                return (
                    "Reset reasons for on-reload maintenance mode:\n"
                    + "-" * 44
                    + "\n(not configured)\n\nbitmap = 0x0\n"
                )
            return (
                "Reset reasons for on-reload maintenance mode:\n" + "-" * 44 + "\n"
                + "\n".join(kept) + "\n\nbitmap = 0xc1\n"
            )  # fmt: skip
        if cmd == "show maintenance profile":
            return "[Normal Mode]\n\n[Maintenance Mode]\n\n"
        if cmd == "show snapshots":
            head = (
                "Snapshot Name           Time                           Description\n"
                + "-" * 78
                + "\n"
            )
            return head + "".join(f"{n:<23} {t:<30} {d}\n" for n, (t, d) in self.snapshots.items())
        if match := re.fullmatch(r"show snapshots compare (\S+) (\S+) summary", cmd):
            if not {match.group(1), match.group(2)} <= set(self.snapshots):
                return "ERROR: Snapshot does not exist\n"
            return (
                "\n" + "=" * 80 + "\n"
                f"Feature{match.group(1):>37}{match.group(2):>18}     changed \n" + "=" * 80 + "\n"
                "basic summary\n"
                "  # of interfaces                         56              56       \n"
            )  # fmt: skip
        return None

    def _mon_ascii(self, user: str, cmd: str, ident: int) -> dict[str, Any] | None:
        """The text shows of this stage, and the snapshot commands typed outside configuration
        mode (a role needs a rule naming them), or None when ``cmd`` is none of them."""
        invalid = _error(ident, "% Invalid command\n")
        if match := re.fullmatch(r"snapshot (create|delete) (\S+)(?: (.+))?", cmd):
            if not ("network-admin" in self.roles_of(user) or self._role_matches(user, cmd, None)):
                return _error(ident, "% Permission denied for the role\n")
            self.mon_ran.append(cmd)
            name = match.group(2)
            if match.group(1) == "delete":
                if self.snapshots.pop(name, None) is None:
                    return _error(ident, f"ERROR: Snapshot {name} does not exist\n")
                return {
                    "jsonrpc": "2.0",
                    "result": {"msg": f"Snapshot '{name}' deleted\n"},
                    "id": ident,
                }
            if not match.group(3):
                return _error(ident, "% Incomplete command\n")
            self.snapshots[name] = ("Fri Nov 13 20:48:12 2026", match.group(3))
            return {
                "jsonrpc": "2.0",
                "result": {"msg": f"Snapshot '{name}' created\n"},
                "id": ident,
            }
        if cmd == "show running-config | section twamp" and not self._feature_on("sla_twamp"):
            return invalid
        if cmd.startswith("show ip sla twamp") and not self._feature_on("sla_twamp"):
            return invalid
        if cmd == "show running-config analytics all" and not self._feature_on("analytics"):
            return invalid
        text = self._mon_text(cmd)
        if text is None:
            return None
        if text.startswith("ERROR"):
            return _error(ident, text)
        return {"jsonrpc": "2.0", "result": {"msg": text}, "id": ident}

    def _mon(
        self, user: str, is_admin: bool, cmd: str, ident: int, context: tuple[str, str] | None
    ) -> tuple[dict[str, Any], tuple[str, str] | None] | None:
        """The configuration lines of this stage, or None when ``cmd`` is none of them.
        Ranges, refusals and what is kept are as probed on cisco-25gb (2026-11-13)."""
        kind = context[0] if context else None
        invalid = _error(ident, "% Invalid command\n")
        denied = _error(ident, "% Permission denied for the role\n")
        undo = cmd.startswith("no ")
        bare = cmd.removeprefix("no ")

        def allowed(path: str) -> bool:
            return is_admin or self._role_matches(user, f"conf t ; {path}", None)

        def range_error(low: int, high: int) -> dict[str, Any]:
            return _error(ident, f"% Invalid number, range is ({low}:{high})\n")

        if kind == "twamp-server":
            if cmd == "exit":
                return _ok(ident, None), None
            match = re.fullmatch(r"(port|timer inactivity)(?: (\d+))?", bare)
            if not match:
                return invalid, context
            path = f"{context[1]} ; {match.group(1)}"
            if not allowed(path):
                return denied, context
            if not undo:
                low, high = self._TWAMP_RANGES[match.group(1)]
                if not match.group(2) or not low <= int(match.group(2)) <= high:
                    return range_error(low, high), context
            if undo:
                self.mon_lines[:] = [i for i in self.mon_lines if not i.startswith(path)]
            else:
                self._keep(f"{path} {match.group(2)}", replace=path)
            return _ok(ident, None), context
        if kind == "flow":
            return self._mon_flow(is_admin, cmd, ident, context, allowed)
        if kind is not None:
            return None
        if bare in ("ip sla server twamp", "ip sla responder twamp"):
            if not self._feature_on("sla_twamp"):
                return invalid, context
            if not allowed(cmd):
                return denied, context
            if undo:
                self.mon_lines[:] = [i for i in self.mon_lines if not i.startswith(bare)]
                return _ok(ident, None), context
            self._keep(bare)
            return _ok(ident, None), ("twamp-server", bare) if "server" in bare else context
        if match := re.fullmatch(r"(no )?rmon (event|alarm|hcalarm) (\d+)(?: (.*))?", cmd):
            return self._mon_rmon(allowed, match, ident, context)
        if match := re.fullmatch(
            r"flow (exporter|record|monitor|profile|filter|event) (\S+)|flow system config", bare
        ):
            if not self._feature_on("analytics"):
                return invalid, context
            if not allowed(cmd):
                return denied, context
            head = bare
            if undo:
                self.mon_lines[:] = [
                    i for i in self.mon_lines if i != head and not i.startswith(head + " ; ")
                ]
                return _ok(ident, None), context
            self._keep(head)
            return _ok(ident, None), ("flow", head)
        if bare.startswith("system mode maintenance "):
            return self._mon_maintenance(allowed, bare, undo, ident, context)
        return None

    def _mon_flow(self, is_admin, cmd, ident, context, allowed):  # noqa: ANN001
        invalid = _error(ident, "% Invalid command\n")
        if cmd == "exit":
            return _ok(ident, None), None
        undo = cmd.startswith("no ")
        bare = cmd.removeprefix("no ")
        head = context[1]
        what = head.split()[1] if head != "flow system config" else "system"
        path = f"{head} ; {bare}"
        if not allowed(f"{head} ; {cmd}"):
            return _error(ident, "% Permission denied for the role\n"), context
        fixed = self._FLOW_FIXED.get(what, ())
        if bare in fixed:
            if undo:
                self.mon_lines[:] = [i for i in self.mon_lines if i != path]
            elif what != "record" or bare in self._FLOW_KEPT:
                self._keep(path)  # the rest is taken and not kept, as on the switch
            return _ok(ident, None), context
        keyed = {
            "exporter": ("description", "destination", "source", "dscp", "transport udp"),
            "record": ("description",),
            "monitor": ("description", "record", "exporter", "exporter-bucket-id"),
            "profile": ("collect interval", "source port"),
            "filter": ("ipv4", "ipv6"),
            "event": ("description",),
            "system": ("exporter-id", "profile", "filter", "event"),
        }[what]
        key = next((k for k in keyed if bare == k or bare.startswith(k + " ")), None)
        if key is None:
            return invalid, context
        value = bare.removeprefix(key).strip()
        if undo:
            if key == "exporter-id" and not value:
                return _error(ident, "% Incomplete command\n"), context
            self.mon_lines[:] = [i for i in self.mon_lines if not i.startswith(f"{head} ; {key}")]
            return _ok(ident, None), context
        if not value:
            return _error(ident, "% Incomplete command\n"), context
        limits = {"dscp": (0, 63), "transport udp": (1, 65535), "source port": (1, 65535),
                  "exporter-id": (0, 4095)}  # fmt: skip
        if key in limits:
            low, high = limits[key]
            if not value.isdigit() or not low <= int(value) <= high:
                return _error(ident, f"% Invalid number, range is ({low}:{high})\n"), context
        if key == "collect interval" and value not in ("100", "1000", "2000"):
            return _error(ident, "% Invalid parameter detected\n"), context
        self._keep(f"{head} ; {key} {value}", replace=f"{head} ; {key}")
        return _ok(ident, None), context

    def _mon_rmon(self, allowed, match, ident, context):  # noqa: ANN001
        undo, kind, number = bool(match.group(1)), match.group(2), int(match.group(3))
        rest = match.group(4) or ""
        if not allowed(
            ("no " if undo else "") + f"rmon {kind} {number}" + (f" {rest}" if rest else "")
        ):
            return _error(ident, "% Permission denied for the role\n"), context
        if not 1 <= number <= 65535:
            return _error(ident, "% Invalid number, range is (1:65535)\n"), context
        if undo:
            (self.rmon_events if kind == "event" else self.rmon_alarms).pop(number, None)
            return _ok(ident, None), context
        words = rest.split()
        if kind == "event":
            old = self.rmon_events.get(number, {"description": "", "owner": ""})
            new = {
                "log": False,
                "trap": "",
                "description": old["description"],
                "owner": old["owner"],
            }
            at = 0
            while at < len(words):
                word = words[at]
                if word == "log":
                    new["log"] = True
                elif word in ("trap", "description", "owner") and at + 1 < len(words):
                    new[word] = words[at + 1]
                    at += 1
                else:
                    return _error(ident, "% Invalid command\n"), context
                at += 1
            self.rmon_events[number] = new
            return _ok(ident, None), context
        hc = kind == "hcalarm"
        pattern = (
            r"(?P<oid>[\d.]+) (?P<interval>\d+) (?P<sample>absolute|delta)"
            + (r" startupalarm (?P<startup>[123])" if hc else "")
            + r" rising-threshold (?P<rising>\d+)(?: (?P<rising_event>\d+))?"
            r" falling-threshold (?P<falling>\d+)(?: (?P<falling_event>\d+))?"
            r"(?: owner (?P<owner>\S+))?"
        )
        found = re.fullmatch(pattern, rest)
        if not found:
            return _error(ident, "% Invalid command\n"), context
        alarm = {k: v or "" for k, v in found.groupdict().items()}
        if not 1 <= int(alarm["interval"]) <= 700000:
            return _error(ident, "% Invalid number, range is (1:700000)\n"), context
        if int(alarm["falling"]) >= int(alarm["rising"]):
            return _error(
                ident, "Falling-threshold value should be lesser than rising threshold\n"
            ), context
        if alarm["oid"].endswith(".10.1"):  # ifIndex 1 is no port on the switch
            return _error(ident, "No such entry / No more entries.\n"), context
        alarm["rising_event"] = alarm["rising_event"] or "1"
        alarm["falling_event"] = alarm["falling_event"] or "1"
        self.rmon_alarms[number] = {**alarm, "hc": hc}
        return _ok(ident, None), context

    def _mon_maintenance(self, allowed, bare, undo, ident, context):  # noqa: ANN001
        path = ("no " if undo else "") + bare
        if not allowed(path):
            return _error(ident, "% Permission denied for the role\n"), context
        rest = bare.removeprefix("system mode maintenance ")
        if rest == "always-use-custom-profile":
            self.mon_lines[:] = [i for i in self.mon_lines if i != bare]
            if not undo:
                self.mon_lines.append(bare)
            return _ok(ident, None), context
        if match := re.fullmatch(r"on-reload reset-reason (\S+)", rest):
            if match.group(1) not in self._MAINT_REASONS:
                return _error(ident, "% Invalid command\n"), context
            self.mon_lines[:] = [i for i in self.mon_lines if i != bare]
            if not undo:
                self.mon_lines.append(bare)
            return _ok(ident, None), context
        match = re.fullmatch(r"(timeout|snapshot-delay|maint-delay)(?: (\d+))?", rest)
        if not match:
            return _error(ident, "% Invalid command\n"), context
        word, value = match.group(1), match.group(2)
        if not value:
            return _error(ident, "% Incomplete command\n"), context
        low, high = self._MAINT_RANGES[word]
        if not undo and not low <= int(value) <= high:
            return _error(ident, f"% Invalid number, range is ({low}:{high})\n"), context
        self.mon_lines[:] = [
            i for i in self.mon_lines if not i.startswith(f"system mode maintenance {word} ")
        ]
        if not undo:
            self.mon_lines.append(bare)
        return _ok(ident, None), context

    # ---- gRPC, NETCONF, NX-SDK, Smart Licensing and LDAP (stage E6) ----------------------

    _MGMT_FEATURES = (
        ("grpc ", "grpc"),
        ("netconf ", "netconf"),
        ("nxsdk ", "nxsdk_mgr"),
        ("license smart reservation", "license-smart"),
        ("ldap-server ", "ldap"),
        ("ldap search-map ", "ldap"),
        ("aaa group server ldap ", "ldap"),
    )
    # Show commands that print ``texts`` while their feature is on, and are
    # "% Invalid command" while it is off (as cisco-25gb did).
    _MGMT_SHOWS = (
        ("show ldap-server", "ldap"),
        ("show grpc ", "grpc"),
        ("show nxsdk ", "nxsdk_mgr"),
        ("show openflow ", "openflow"),
        ("show license summary", "license-smart"),
        ("show license udi", "license-smart"),
    )

    def ldap_config_text(self) -> str:
        """``show running-config | section ldap``: the LDAP lines, each group's inside it."""
        keep = [line for line in self.mgmt_lines if "ldap" in line.split(" ; ")[0]]
        return "\n".join(_nested(keep)) + "\n" if keep else ""

    def _mgmt_ascii(self, cmd: str, ident: int) -> dict[str, Any] | None:
        invalid = _error(ident, "% Invalid command\n")
        if cmd == "show running-config | section ldap":
            if not self._feature_on("ldap"):
                return invalid
            return {"jsonrpc": "2.0", "result": {"msg": self.ldap_config_text()}, "id": ident}
        if cmd == "show running-config | section license":
            lines = [line for line in self.mgmt_lines if line.startswith("license smart")]
            text = "\n".join(["feature license smart", *lines]) + "\n"
            return {"jsonrpc": "2.0", "result": {"msg": text}, "id": ident}
        if cmd == "show ldap-server groups" and not self.texts.get(cmd):
            return _error(ident, "Invalid params\n")  # as with no group made
        for prefix, feature in self._MGMT_SHOWS:
            if cmd.startswith(prefix):
                if not self._feature_on(feature):
                    return invalid
                return {"jsonrpc": "2.0", "result": {"msg": self.texts.get(cmd, "")}, "id": ident}
        if cmd == "show license usage":
            return {"jsonrpc": "2.0", "result": {"msg": self.texts.get(cmd, "")}, "id": ident}
        return None

    def _mgmt(
        self, user: str, is_admin: bool, cmd: str, ident: int, context: tuple[str, str] | None
    ) -> tuple[dict[str, Any], tuple[str, str] | None] | None:
        """The lines of gRPC, NETCONF, NX-SDK, Smart Licensing and LDAP, or None when ``cmd``
        is none of them. Ranges, the ``no`` forms and the refusals are as probed on
        cisco-25gb (2026-11-13)."""
        kind = context[0] if context else None
        if kind == "ldap-group":
            if cmd == "exit":
                return _ok(ident, None), None
            bare = cmd.removeprefix("no ")
            word = bare.split()[0] if bare.split() else ""
            if word in ("server", "use-vrf", "deadtime", "enable", "ldap-search-map"):
                if not (is_admin or self._role_matches(user, f"conf t ; {cmd}", None)):
                    return _error(ident, "% Permission denied for the role\n"), context
                path = f"{context[1]} ; {bare}"
                if cmd.startswith("no "):
                    self.mgmt_lines[:] = [i for i in self.mgmt_lines if i != path]
                    return _ok(ident, None), context
                if word in ("use-vrf", "deadtime", "ldap-search-map"):
                    start = f"{context[1]} ; {word} "
                    self.mgmt_lines[:] = [i for i in self.mgmt_lines if not i.startswith(start)]
                if path not in self.mgmt_lines:
                    self.mgmt_lines.append(path)
                return _ok(ident, None), context
            return None
        undo = cmd.startswith("no ")
        bare = cmd.removeprefix("no ")
        if kind is not None:
            return None
        feature = next((f for prefix, f in self._MGMT_FEATURES if bare.startswith(prefix)), None)
        if feature is None:
            return None
        if not self._feature_on(feature):
            return _error(ident, "% Invalid command\n"), context
        if not (is_admin or self._role_matches(user, f"conf t ; {cmd}", None)):
            return _error(ident, "% Permission denied for the role\n"), context
        ranges = {
            "grpc port": (1024, 65535),
            "grpc gnmi max-concurrent-calls": (1, 16),
            "netconf sessions": (1, 10),
            "netconf idle-timeout": (0, 1440),
        }
        for head, (low, high) in ranges.items():
            if match := re.fullmatch(rf"{head} (\d+)", bare):
                if not low <= int(match.group(1)) <= high:
                    return _error(ident, f"% Invalid number, range is ({low}:{high})\n"), context
                self.mgmt_lines[:] = [i for i in self.mgmt_lines if not i.startswith(head + " ")]
                if not undo:
                    self.mgmt_lines.append(bare)
                return _ok(ident, None), context
        if re.fullmatch(r"(grpc port|grpc gnmi max-concurrent-calls|netconf sessions)", bare):
            return _error(ident, "% Incomplete command\n"), context
        if match := re.fullmatch(r"grpc certificate (\S+)", bare):
            self.mgmt_lines[:] = [
                i for i in self.mgmt_lines if not i.startswith("grpc certificate")
            ]
            if not undo:
                self.mgmt_lines.append(bare)
            return _ok(ident, None), context
        if match := re.fullmatch(r"nxsdk service-name (\S+)", bare):
            if len(match.group(1)) > 20:
                return _error(ident, "% String exceeded max length of (20)\n"), context
            if not undo and match.group(1) not in self.nxsdk_apps:
                return _error(ident, f"Err: Service {match.group(1)} not found \n"), context
            self.mgmt_lines[:] = [i for i in self.mgmt_lines if i != bare]
            if not undo:
                self.mgmt_lines.append(bare)
            return _ok(ident, None), context
        if bare == "license smart reservation":
            self.mgmt_lines[:] = [i for i in self.mgmt_lines if i != bare]
            if not undo:
                self.mgmt_lines.append(bare)
            return _ok(ident, None), context
        if match := re.fullmatch(r"ldap search-map (\S+)", bare):
            self.mgmt_lines[:] = [i for i in self.mgmt_lines if i != bare]
            if not undo:
                self.mgmt_lines.append(bare)
            return _ok(ident, None), context
        if match := re.fullmatch(r"aaa group server ldap (\S+)", bare):
            start = bare
            if undo:
                self.mgmt_lines[:] = [
                    i for i in self.mgmt_lines if i != start and not i.startswith(start + " ; ")
                ]
                return _ok(ident, None), context
            if start not in self.mgmt_lines:
                self.mgmt_lines.append(start)
            return _ok(ident, None), ("ldap-group", start)
        if match := re.fullmatch(
            r"ldap-server (host (\S+)(?: (.*))?|(timeout|port|deadtime) (\d+))", bare
        ):
            if match.group(4):
                head = f"ldap-server {match.group(4)} "
                self.mgmt_lines[:] = [i for i in self.mgmt_lines if not i.startswith(head)]
                if not undo:
                    self.mgmt_lines.append(bare)
                return _ok(ident, None), context
            if undo and not match.group(3):  # no ldap-server host <a>: the server goes
                start = f"ldap-server host {match.group(2)}"
                self.mgmt_lines[:] = [i for i in self.mgmt_lines if not i.startswith(start)]
                return _ok(ident, None), context
            if undo:
                self.mgmt_lines[:] = [i for i in self.mgmt_lines if i != bare]
            elif bare not in self.mgmt_lines:
                self.mgmt_lines.append(bare)
            return _ok(ident, None), context
        return _error(ident, "% Invalid command\n"), context

    def _show(self, cmd: str, ident: int) -> dict[str, Any]:
        if cmd.startswith("show epbr "):
            # As on cisco-25gb: "% Invalid command" while epbr is off; a policy's
            # statistics are refused until it counts.
            if not self._feature_on("epbr"):
                return _error(ident, "% Invalid command\n")
            if match := re.fullmatch(r"show epbr statistics policy (\S+)(?: reverse)?", cmd):
                policy = self.epbr_policies.get(match.group(1))
                if policy is None or not policy["statistics"]:
                    return _error(
                        ident,
                        "ERROR: Cannot get pbr statistics data, please enable EPBR statistics\n",
                    )
            return _ok(ident, self.bodies.get(cmd))
        if cmd == "show vmtracker status":
            if not self._feature_on("vmtracker"):
                return _error(ident, "% Invalid command\n")
            return _ok(ident, self.vmtracker_status())
        if cmd == "show evb":
            if not self._feature_on("evb"):
                return _error(ident, "% Invalid command\n")
            return _ok(ident, self.evb_state())
        if cmd.startswith("show nbm"):
            # As on cisco-25gb: "% Invalid command" while nbm is off.
            if not self._feature_on("nbm"):
                return _error(ident, "% Invalid command\n")
            return _ok(ident, self.bodies.get(cmd))
        if cmd.startswith("show ip igmp snooping"):
            return _ok(ident, self.bodies.get(cmd))
        if cmd.startswith("show ip nat"):
            # As on cisco-25gb: "% Invalid command" while nat is off.
            if not self._feature_on("nat"):
                return _error(ident, "% Invalid command\n")
            return _ok(ident, self.bodies.get(cmd))
        if cmd == "show track":
            return _ok(ident, self.track_body())
        if cmd.startswith(("show ptp", "show telemetry")):
            # As on cisco-25gb: "% Invalid command" while the feature is off.
            if not self._feature_on(cmd.split(" ")[1]):
                return _error(ident, "% Invalid command\n")
            return _ok(ident, self.bodies.get(cmd))
        if cmd.startswith("show scheduler"):
            # As on cisco-25gb: refused while the scheduler is off; empty with nothing made.
            if not self._feature_on("scheduler"):
                return _error(ident, "% Invalid command\n")
            return _ok(ident, self.bodies.get(cmd))
        if cmd in (
            "show errdisable detect",
            "show errdisable recovery",
            "show event manager system-policy",
            "show event manager history events",
        ):
            return _ok(ident, load_fixture(cmd.replace(" ", "_")))
        if cmd.startswith("show ip sla") and not self._feature_on("sla_sender"):
            # As on cisco-25gb: the IP SLA show commands exist only while sla sender is on.
            return _error(ident, "% Invalid command\n")
        if cmd.startswith(("show vlan private-vlan", "show interface private-vlan")):
            # As on cisco-25gb: these exist only while private-vlan is on.
            if not self._feature_on("private-vlan"):
                return _error(ident, "% Invalid command\n")
        if cmd == "show feature":
            return _ok(ident, self.features())
        if cmd == "show port-channel summary":
            return _ok(ident, self.channel_summary())
        if cmd == "show port-channel database":
            return _ok(ident, self.channel_database())
        if cmd == "show interface description":
            return _ok(ident, self.descriptions())
        if cmd.startswith("show lacp"):
            if not self.lacp_on():
                return _error(ident, "% Invalid command\n")
            if cmd == "show lacp system-identifier":
                return _ok(
                    ident,
                    {"system-priority": str(self.lacp_priority), "system-mac": "70-79-b3-00-00-01"},
                )
            if cmd == "show lacp interface":
                return _ok(ident, self.lacp_interfaces())
            if cmd == "show lacp neighbor":
                return _ok(ident, self.lacp_neighbors())
        if cmd.startswith("show lldp"):
            if not self.lldp:
                return _error(ident, "% Invalid command\n")
            if cmd == "show lldp neighbors detail":
                return _ok(ident, load_fixture("show_lldp_neighbors_detail"))
        if match := re.fullmatch(r"show (cdp|lldp) interface (Ethernet\S+)", cmd):
            protocol, name = match.groups()
            if name not in self.port_names():
                return _error(ident, "% Invalid interface format\n")
            return _ok(ident, self.discovery(name, protocol))
        if cmd == "show mac address-table":
            rows = self.macs()
            body = {"TABLE_mac_address": {"ROW_mac_address": rows[0] if len(rows) == 1 else rows}}
            return _ok(ident, body if rows else {})
        if cmd == "show mac address-table aging-time":
            return _ok(ident, {"age_str": "Aging Time\n----------\n", "age": str(self.mac_aging)})
        port_show = re.fullmatch(
            r"show interface (Ethernet\S+) (capabilities|flowcontrol|counters storm-control)", cmd
        )
        if port_show:
            name, what = port_show.groups()
            if name not in self.port_names():
                return _error(ident, "% Invalid interface format\n")
            if what == "capabilities":
                return _ok(ident, self.capabilities(name))
            if what == "flowcontrol":
                return _ok(ident, self.flowcontrol(name))
            return _ok(ident, self.storm_control(name))
        if cmd == "show vrf":
            return _ok(ident, self.vrf_table())
        if cmd == "show license usage":
            return _ok(ident, self.licence_usage())
        if cmd == "show vrf interface":
            return _ok(ident, self.vrf_interfaces())
        if cmd == "show ip static-route vrf all":
            return _ok(ident, self.ipv4_static())
        if cmd == "show ipv6 static-route vrf all":
            return _ok(ident, self.ipv6_static())
        if cmd == "show ip interface vrf all":
            return _ok(ident, self.ip_interfaces())
        if cmd == "show ipv6 interface vrf all":
            return _ok(ident, self.ipv6_interfaces())
        if match := re.fullmatch(r"show interface vlan(\d+)", cmd):
            row = next(
                (r for r in self.svi_rows() if r["interface"] == f"Vlan{match.group(1)}"), None
            )
            if row is None:
                return _error(ident, "% Invalid interface format\n")
            return _ok(ident, {"TABLE_interface": {"ROW_interface": row}})
        if cmd == "show interface brief":
            body = load_fixture("show_interface_brief")
            for row in self._expand(body):
                state = self.port_state.get(row["interface"], {})
                if state.get("admin_up") is False:
                    row.update(state="down", state_rsn_desc="Administratively down")
                if state.get("routed") and row["interface"].startswith("Ethernet"):
                    row.update(portmode="routed", vlan="--")
            for svi in self.svi_rows():
                row = {"interface": svi["interface"], "svi_admin_state": svi["svi_admin_state"]}
                if "svi_rsn_desc" in svi:
                    row["svi_rsn_desc"] = svi["svi_rsn_desc"]
                body["TABLE_interface"]["ROW_interface"].append(row)
            for name, state in sorted(self.port_state.items(), key=lambda i: _port_key(i[0])):
                if state.get("loopback"):
                    # As recorded on cisco-25gb: a turned-off loopback is "down".
                    row = {"interface": name, "state": "up" if state["admin_up"] else "down"}
                    if state.get("desc"):
                        row["desc"] = state["desc"]
                    body["TABLE_interface"]["ROW_interface"].append(row)
            for number, lines in sorted(self.tunnels.items()):
                # Not recorded (see the module notes).
                state = "down" if "shutdown" in lines else "up"
                body["TABLE_interface"]["ROW_interface"].append(
                    {"interface": f"Tunnel{number}", "state": state}
                )
            return _ok(ident, body)
        if cmd == "show interface status":
            body = load_fixture("show_interface_status")
            for row in self._expand(body):
                speed = self.port_state.get(row["interface"], {}).get("speed")
                if speed is not None:
                    row["speed"] = _STATUS_SPEED.get(speed, f"{int(speed) // 1000}G")
            return _ok(ident, body)
        if cmd in _RECORDED:
            return _ok(ident, load_fixture(_RECORDED[cmd]))
        if cmd == "show interface":
            body = load_fixture("show_interface")
            for row in self._expand(body):
                state = self.port_state.get(row["interface"], {})
                if "mtu" in state:
                    row["eth_mtu"] = state["mtu"]
                if "fec" in state:
                    row["eth_admin_fec_state"] = state["fec"]
                if "load_interval" in state:
                    row["eth_load_interval1_rx"] = state["load_interval"]
                    row["eth_load_interval1_tx"] = state["load_interval"]
                if "desc" in state:
                    if state["desc"]:
                        row["desc"] = state["desc"]
                    else:
                        row.pop("desc", None)
                if state.get("admin_up") is False:
                    row.update(
                        admin_state="down", state="down", state_rsn_desc="Administratively down"
                    )
                elif state.get("admin_up") is True:
                    row["admin_state"] = "up"
            return _ok(ident, body)
        if cmd == "show interface switchport":
            return _ok(ident, self.switchports())
        if cmd == "show interface snmp-ifindex":
            # Every switchport's ifIndex as the switch numbers them: 0x1a000000
            # plus 512 for each port, and Po41 after the Ethernet ports.
            names = [
                row["interface"] for row in self.switchports()["TABLE_interface"]["ROW_interface"]
            ]
            table = [
                {"interface": name, "snmp-ifindex": str(0x1A000000 + 512 * number)}
                for number, name in enumerate(names)
            ]
            return _ok(ident, {"TABLE_interface": {"ROW_interface": table}})
        if cmd == "show vlan brief":
            return _ok(ident, self.vlan_brief())
        if cmd == "show hostname":
            return _ok(ident, {"hostname": self.hostname})
        if cmd == "show nxapi":
            return _ok(ident, {"nxapi_status": "nxapi enabled", "timeout": "10"})
        if cmd == "show role":
            names = [*BUILTIN_ROLES, *sorted(self.roles)]
            table = [{"role_name": name, "role_description": ""} for name in names]
            return _ok(ident, {"TABLE_role": {"ROW_role": table}})
        if cmd == "show user-account":
            rows = []
            for name in self.users:
                roles = [{"role": role} for role in sorted(self.roles_of(name))]
                rows.append(
                    {
                        "usr_name": name,
                        # One row is an object, several a list, as on the switch.
                        "TABLE_role": {"ROW_role": roles[0] if len(roles) == 1 else roles},
                    }
                )
            return _ok(
                ident, {"TABLE_template": {"ROW_template": rows[0] if len(rows) == 1 else rows}}
            )
        for name in (cmd.replace(" ", "_"), cmd.replace(" ", "_") + "_doc"):
            # The routing protocols' show commands, as recorded on cisco-25gb
            # (or, for neighbors never seen live, shaped after Cisco's docs).
            if FIXTURES.joinpath(name + ".json").exists():
                return _ok(ident, load_fixture(name))
        return _error(ident, "% Invalid command\n")

    # ---- AAA, certificates and bootflash ----------------------------------

    def dir_body(self) -> dict[str, Any]:
        """``dir bootflash:`` in cisco-25gb's shape, with two of the switch's own folders."""
        rows = [
            {"fsize": 4096, "timestring": "Oct 26 22:13:49 2026", "fname": ".rpmstore/"},
            {"fsize": 4096, "timestring": "May 05 07:47:13 2023", "fname": "scripts/"},
        ]
        rows += [
            {"fsize": len(data), "timestring": "Nov 12 14:13:23 2026", "fname": name}
            for name, data in sorted(self.flash.items())
        ]
        used = sum(len(d) for d in self.flash.values())
        total = 53586325504
        return {
            "usage": "bootflash://sup-local",
            "bytesused": used,
            "bytesfree": total - used,
            "bytestotal": total,
            "TABLE_dir": {"ROW_dir": rows},
        }

    @staticmethod
    def _rows(rows: list[dict[str, Any]]) -> Any:
        return rows[0] if len(rows) == 1 else rows

    def _aaa_show(self, cmd: str) -> dict[str, Any] | None:
        """The AAA show commands, from ``aaa_lines`` and ``aaa_groups``."""
        lines = self.aaa_lines

        def last(prefix: str, default: str) -> str:
            found = [line[len(prefix) :] for line in lines if line.startswith(prefix)]
            return found[-1] if found else default

        def methods(service: str) -> str:
            value = last(f"aaa authentication login {service} ", "local")
            return value if not value.startswith("fallback") else "local"

        if cmd == "show aaa authentication":
            return {
                "TABLE_AuthenMethods": {
                    "ROW_AuthenMethods": [
                        {"service": "default", "method": methods("default")},
                        {"service": "console", "method": methods("console")},
                    ]
                }
            }
        if cmd == "show aaa authentication login error-enable":
            on = "aaa authentication login error-enable" in lines
            return {"status": "enabled" if on else "disabled"}
        if cmd == "show aaa accounting":
            row = {"service": "default", "methods": last("aaa accounting default ", "local")}
            return {"TABLE_acctMethods": {"ROW_acctMethods": row}}
        if cmd == "show aaa authorization":
            return {"pki_ssh_cert_author": "local", "pki_ssh_pubkey_author": "local"}
        if cmd == "show aaa user default-role":
            on = "no aaa user default-role" not in lines
            return {"default_role_status": {"udr_status": "enabled" if on else "disabled"}}
        if cmd == "show aaa groups":
            names = ["radius", *(name for _, name in self.aaa_groups)]
            return {"TABLE_groups": {"ROW_groups": self._rows([{"group": n} for n in names])}}
        for kind, word in (("radius", "radius-server"), ("tacacs+", "tacacs-server")):
            if cmd == f"show {word}":
                hosts = [line.split() for line in lines if line.startswith(f"{word} host ")]
                rows = []
                for parts in hosts:
                    row: dict[str, Any] = {"server_ip": parts[2]}
                    if kind == "radius":
                        row.update(auth_port=1812, acct_port=1813)
                    else:
                        row["port"] = 49
                    if "key" in parts:
                        row["secretKey"] = "********"
                    if "timeout" in parts:
                        row["timeout"] = int(parts[parts.index("timeout") + 1])
                    rows.append(row)
                body: dict[str, Any] = {
                    "global_timeout": int(last(f"{word} timeout ", "5")),
                    "global_deadtime": int(last(f"{word} deadtime ", "0")),
                    "global_source_intf": "any available",
                    "server_count": len(rows),
                }
                if kind == "radius":
                    body["retransmissionCount"] = int(last(f"{word} retransmit ", "1"))
                if rows:
                    body["TABLE_server"] = {"ROW_server": self._rows(rows)}
                return body
            if cmd == f"show {word} groups":
                groups = [{"group_name": "radius", "dead_time": 0}] if kind == "radius" else []
                for (group_kind, name), inner in self.aaa_groups.items():
                    if group_kind != kind:
                        continue
                    row = {"group_name": name, "dead_time": 0}
                    servers = [
                        {"server_ip": i.split()[1]} for i in inner if i.startswith("server ")
                    ]
                    for i in inner:
                        if i.startswith("deadtime "):
                            row["dead_time"] = int(i.split()[1])
                        if i.startswith("use-vrf "):
                            row["vrf_name"] = i.split()[1]
                    if servers:
                        row["TABLE_server"] = {"ROW_server": self._rows(servers)}
                    groups.append(row)
                body = {"num_of_groups": len(groups)}
                if groups:
                    body["TABLE_group"] = {"ROW_group": self._rows(groups)}
                return body
        return None

    def _pki_show(self, cmd: str) -> tuple[bool, dict[str, Any] | None]:
        """The SSH key and certificate show commands: (answered, body)."""
        if cmd == "show ssh key":
            kind, bits = self.ssh_key.split()
            row = {
                "key_type": kind,
                "key_time": "Mon Oct 26 22:31:22 2026\n",
                "key_data": f"ssh-{kind} AAAAfake\n",
                "key_bitcount": bits,
                "key_fingerprint": f"SHA256:fake-{kind}-{bits}",
            }
            return True, {"TABLE_sessions": {"ROW_sessions": row}}
        if cmd == "show crypto key mypubkey rsa":
            rows = [
                {"key_label": label, "key_size": str(size), "exportable": "yes"}
                for label, size in self.keypairs.items()
            ]
            return True, ({"TABLE_rsa_keys": {"ROW_rsa_keys": self._rows(rows)}} if rows else None)
        if cmd == "show crypto ca trustpoints":
            rows = []
            for name, tp in self.trustpoints.items():
                pair = next((i.split()[1] for i in tp["lines"] if i.startswith("rsakeypair ")), "")
                how = next(
                    (i.split(" ", 1)[1] for i in tp["lines"] if i.startswith("revocation-check ")),
                    "crl",
                )
                rows.append(
                    {
                        "trustpoint": name,
                        "key-pair": tp.get("pair") or pair,
                        "TABLE_revocation_methods": {
                            "ROW_revocation_methods": self._rows(
                                [{"revocation-method": m} for m in how.split()]
                            )
                        },
                    }
                )
            return True, (
                {"TABLE_ca_truspoints": {"ROW_ca_truspoints": self._rows(rows)}} if rows else None
            )
        if cmd == "show crypto ca certificates":
            rows = []
            for name, tp in self.trustpoints.items():
                row: dict[str, Any] = {"trustpoint": name}
                if tp["ca"]:
                    row["TABLE_ca_cert_chains"] = {
                        "ROW_ca_cert_chains": {"index": "0", "ca_certificate": tp["ca"]}
                    }
                if tp["cert"]:
                    row["Certificate"] = {"certificate": tp["cert"]}
                if tp["ca"] or tp["cert"]:
                    rows.append(row)
            if not rows:
                return True, None
            return True, {"TABLE_ca_certificates": {"ROW_ca_certificates": self._rows(rows)}}
        return False, None

    def _stage_d(
        self, user: str, is_admin: bool, cmd: str, ident: int, context: tuple[str, str] | None
    ) -> tuple[dict[str, Any], tuple[str, str] | None] | None:
        """Bootflash, AAA, the SSH key and certificates, or None when ``cmd`` is none of
        them."""
        denied = _error(ident, "% Permission denied for the role\n")
        kind = context[0] if context else None
        if cmd == "dir bootflash:":
            return _ok(ident, self.dir_body()), context
        if match := re.fullmatch(r"delete bootflash:(\S+) no-prompt", cmd):
            if not is_admin:
                return denied, context
            if self.flash.pop(match.group(1), None) is None:
                return _ok(ident, "No such file or directory\n"), context
            return _ok(ident, None), context
        if cmd in ("show boot", "show install all status", "show radius-server groups"):
            # As on cisco-25gb: network-operator is refused these; "show *" allows them.
            if not (is_admin or self._role_matches(user, cmd, None)):
                return denied, context
        if cmd.startswith(("show tacacs-server",)) and not self._feature_on("tacacs"):
            return _error(ident, "% Invalid command at '^' marker.\n"), context
        if cmd.startswith("show "):
            if (body := self._aaa_show(cmd)) is not None:
                return _ok(ident, body), context
            answered, pki_body = self._pki_show(cmd)
            if answered:
                return _ok(ident, pki_body), context
            return None
        # ---- AAA lines: network-admin only (the broad role denies them).
        if kind == "aaa-group":
            if cmd == "exit":
                return _ok(ident, None), None
            if re.fullmatch(r"(no )?(server \S+|use-vrf \S+|deadtime \d+)", cmd):
                inner = self.aaa_groups[(context[1].split(" ", 1)[0], context[1].split(" ", 1)[1])]
                line = cmd.removeprefix("no ")
                if cmd.startswith("no "):
                    if line not in inner:
                        return _error(ident, "% Not configured\n"), context
                    inner.remove(line)
                else:
                    word = line.split()[0]
                    if word != "server":
                        inner[:] = [i for i in inner if i.split()[0] != word]
                    if line not in inner:
                        inner.append(line)
                return _ok(ident, None), context
        if match := re.fullmatch(r"(no )?aaa group server (radius|tacacs\+) (\S+)", cmd):
            if not is_admin:
                return denied, context
            if match.group(2) == "tacacs+" and not self._feature_on("tacacs"):
                return _error(ident, "% Invalid command at '^' marker.\n"), context
            key = (match.group(2), match.group(3))
            if match.group(1):
                self.aaa_groups.pop(key, None)
                return _ok(ident, None), context
            self.aaa_groups.setdefault(key, [])
            return _ok(ident, None), ("aaa-group", f"{key[0]} {key[1]}")
        # 802.1X's own aaa lines are left to the edge features' handler.
        if re.match(r"(no )?(aaa |radius-server |tacacs-server )", cmd) and " dot1x " not in cmd:
            if not is_admin:
                return denied, context
            line = cmd.removeprefix("no ")
            if "tacacs-server" in line and not self._feature_on("tacacs"):
                return _error(ident, "% Invalid command at '^' marker.\n"), context
            if cmd.startswith("no "):
                if line.startswith(("radius-server host ", "tacacs-server host ")):
                    host = " ".join(line.split()[:3])
                    self.aaa_lines[:] = [i for i in self.aaa_lines if not i.startswith(host)]
                    return _ok(ident, None), context
                if re.fullmatch(r"(tacacs|radius)-server (timeout|deadtime|retransmit)", line):
                    return _error(ident, "% Incomplete command\n"), context
                if line == "aaa user default-role":
                    self.aaa_lines.append(cmd)
                    return _ok(ident, None), context
                if line not in self.aaa_lines:
                    return _error(ident, "% Not configured\n"), context
                self.aaa_lines.remove(line)
                return _ok(ident, None), context
            if line == "aaa user default-role":
                self.aaa_lines[:] = [i for i in self.aaa_lines if i != "no aaa user default-role"]
                return _ok(ident, None), context
            self.aaa_lines.append(line)
            return _ok(ident, None), context
        # ---- SSH key and certificates: network-admin or the broad role.
        path = f"{context[1]} ; {cmd}" if kind == "trustpoint" else cmd
        if kind == "trustpoint" or re.match(r"(no )?(crypto |ssh key |feature ssh$)", cmd):
            if not (is_admin or self._role_matches(user, f"conf t ; {path}", None)):
                return denied, context
        if cmd in ("no feature ssh", "feature ssh"):
            self.ssh_server_on = cmd == "feature ssh"
            return _ok(ident, None), context
        if match := re.fullmatch(r"ssh key (rsa|ecdsa) (\d+) force", cmd):
            if self.ssh_server_on:
                return _error(ident, "Please disable ssh server first: no feature ssh\n"), context
            self.ssh_key = f"{match.group(1)} {match.group(2)}"
            return _ok(ident, None), context
        if match := re.fullmatch(
            r"crypto key generate rsa label (\S+)(?: exportable)? modulus (\d+)", cmd
        ):
            if match.group(1) in self.keypairs:
                return _ok(ident, "key-pair already generated\n"), context
            self.keypairs[match.group(1)] = int(match.group(2))
            return _ok(ident, None), context
        if match := re.fullmatch(r"crypto key zeroize rsa (\S+)", cmd):
            self.keypairs.pop(match.group(1), None)
            return _ok(ident, None), context
        if match := re.fullmatch(r"(no )?crypto ca trustpoint (\S+)", cmd):
            name = match.group(2)
            if match.group(1):
                self.trustpoints.pop(name, None)
                return _ok(ident, None), None
            self.trustpoints.setdefault(name, {"lines": [], "ca": "", "cert": ""})
            return _ok(ident, None), ("trustpoint", f"crypto ca trustpoint {name}")
        if match := re.fullmatch(r"crypto ca import (\S+) pkcs12 bootflash:(\S+) (\S+)", cmd):
            name, file, _ = match.groups()
            if name not in self.trustpoints:
                return _error(ident, "% trustpoint not found\n"), context
            if file not in self.flash:
                return _error(ident, "failed to read the pkcs12 file\n"), context
            self.trustpoints[name].update(
                ca="subject= /CN=lab-ca\nissuer= /CN=lab-ca\nnotAfter=Dec 11 20:14:31 2027 GMT\n"
                "SHA1 Fingerprint=C4:5F\n",
                cert="subject= /CN=nexus-lab\nissuer= /CN=lab-ca\nnotAfter=Dec 11 20:14:31 "
                "2027 GMT\nSHA1 Fingerprint=87:99\n",
                pair=name,
            )
            self.keypairs[name] = 2048
            return _ok(ident, None), context
        if kind == "trustpoint":
            name = context[1].split()[-1]
            tp = self.trustpoints[name]
            if cmd == "exit":
                return _ok(ident, None), None
            if cmd == "delete certificate force":
                tp["cert"] = ""
                return _ok(ident, None), context
            if cmd == "delete ca-certificate":
                if tp["cert"]:
                    return _error(ident, "delete the identity certificate first\n"), context
                tp["ca"] = ""
                return _ok(ident, None), context
            line = cmd.removeprefix("no ")
            if cmd.startswith("no "):
                tp["lines"] = [i for i in tp["lines"] if i != line]
            else:
                word = line.split()[0]
                tp["lines"] = [i for i in tp["lines"] if i.split()[0] != word] + [line]
            return _ok(ident, None), context
        return None

    # ---- SSH ----------------------------------------------------------------

    def ssh_opener(self):
        """An opener for app.state.ssh_opener (see app/switch_ssh.py)."""

        def opener(host: str, port: int, username: str, password: str, timeout: float):
            if not self.ssh_reachable:
                raise SshUnreachable(f"could not open SSH to {host}:{port}: refused")
            known = self.users.get(username)
            if not known or known[0] != password:
                raise SshAuthError("the switch refused the SSH username or password")
            return FakeShell(self, username)

        return opener

    def session_opener(self):
        """An opener for app.state.ssh_session_opener (see app/switch_ssh.py)."""

        def opener(host: str, port: int, username: str, password: str, timeout: float):
            if not self.ssh_reachable:
                raise SshUnreachable(f"could not open SSH to {host}:{port}: refused")
            known = self.users.get(username)
            if not known or known[0] != password:
                raise SshAuthError("the switch refused the SSH username or password")
            self.signed_in.add(username)
            return FakeSession(self, username)

        return opener


class FakeSession:
    """The pretend switch's SSH session for long commands and SCP copies."""

    def __init__(self, switch: FakeSwitch, user: str) -> None:
        self.switch = switch
        self.user = user
        self.closed = False

    def stream(self, command: str, timeout: float):
        self.switch.session_commands.append(command)
        if match := re.fullmatch(r"show file bootflash:(\S+) (md5|sha256|sha512)sum", command):
            data = self.switch.flash.get(match.group(1))
            if data is None:
                raise SshCommandError(f"{command!r}: No such file or directory")
            yield (hashlib.new(match.group(2), data).hexdigest() + "\n").encode()
            return
        if command.startswith("show install all impact nxos bootflash:"):
            yield self.switch.impact_text.encode()
            return
        if match := re.fullmatch(r"install all nxos bootflash:(\S+) non-interruptive", command):
            self.switch.installs.append(match.group(1))
            text = self.switch.install_text
            yield text.encode()
            if "reboot" in text or "reloaded" in text:
                raise SshUnreachable("the switch closed the SSH session")
            return
        if match := re.fullmatch(
            r"run bash sudo sh /bootflash/nxray-switch/nxray-switch\.sh (\w+)(?: .*)?", command
        ):
            text = self.switch.on_switch_output.get(
                match.group(1),
                "sh: 0: Can't open /bootflash/nxray-switch/nxray-switch.sh: No such file\n",
            )
            yield text.encode()
            return
        if command == "show tech-support":
            data = self.switch.tech_text
            for start in range(0, len(data), 1000):
                yield data[start : start + 1000]
            return
        raise SshCommandError(f"{command!r}: % Invalid command")

    def download(self, remote: str):
        name = remote.removeprefix("bootflash:")
        data = self.switch.flash.get(name)
        if data is None:
            raise SshCommandError(f"copying {remote}: No such file or directory")
        return len(data), iter([data[: len(data) // 2], data[len(data) // 2 :]])

    def upload(self, source, size: int, remote: str, progress) -> None:
        data = source.read(size)
        progress(len(data))
        self.switch.flash[remote.removeprefix("bootflash:")] = data

    def close(self) -> None:
        self.closed = True


class FakeShell:
    """The pretend switch's command line, for the lines NXray types over SSH."""

    def __init__(self, switch: FakeSwitch, user: str = "admin") -> None:
        self.switch = switch
        self.user = user
        self.dont_ask = False
        self.mode: list[str] = []  # e.g. ["config", "role", "role-interface"]
        self.role: Role | None = None
        self.closed = False
        # A CA certificate being pasted: the trustpoint, the lines typed, and whether
        # the switch asked to accept it.
        self.pasting: str | None = None
        self.pasted: list[str] = []
        self.asked = False

    def converse(self, line: str, expect: re.Pattern[str]) -> str:
        """As on cisco-25gb: ``crypto ca authenticate <t>`` asks for the certificate,
        ``END OF INPUT`` shows its fingerprint and asks to accept it."""
        self.switch.ssh_lines.append(line)
        if match := re.fullmatch(r"crypto ca authenticate (\S+)", line):
            if match.group(1) not in self.switch.trustpoints:
                return "% trustpoint not found"
            self.pasting, self.pasted = match.group(1), []
            return (
                "input (cut & paste) CA certificate (chain) in PEM format;\n"
                "end the input with a line containing only END OF INPUT :"
            )
        if line == "END OF INPUT" and self.pasting is not None:
            pem = "\n".join(self.pasted)
            try:
                cert = x509.load_pem_x509_certificate(pem.encode())
            except ValueError:
                self.pasting = None
                return "certificate verify failed\ncould not perform CA authentication"
            digest = self.switch.ca_fingerprint or cert.fingerprint(hashes.SHA1()).hex().upper()
            shown = ":".join(digest[i : i + 2] for i in range(0, len(digest), 2))
            self.asked = True
            return (
                f"Fingerprint(s): SHA1 Fingerprint={shown}\n\n"
                "Do you accept this certificate? [yes/no]:"
            )
        return self.run(line)

    def type_lines(self, lines: list[str]) -> None:
        self.switch.ssh_lines.extend(lines)
        self.pasted.extend(lines)

    def run(self, line: str) -> str:
        self.switch.ssh_lines.append(line)
        invalid = "% Invalid command at '^' marker."
        if self.asked and line in ("yes", "no"):
            if line == "yes" and self.pasting is not None:
                subject = "subject= /CN=pasted-ca\nissuer= /CN=pasted-ca\n"
                self.switch.trustpoints[self.pasting]["ca"] = subject
            self.asked, self.pasting = False, None
            return ""
        if any(line.startswith(prefix) for prefix in self.switch.ssh_reject):
            return invalid
        if not self.mode and line == "terminal dont-ask":
            self.dont_ask = True
            return ""
        if not self.mode and line == "reload":
            # As NX-OS: only network-admin may; without terminal dont-ask it asks
            # first (and the pretend shell, like NXray's, hears no answer).
            if "network-admin" not in self.switch.roles_of(self.user):
                return "% Permission denied for the role"
            if not self.dont_ask:
                raise SshUnreachable("the switch stopped answering over SSH within 30 seconds")
            self.switch.reloads += 1
            self.switch.saved_at_reload.append(self.switch.saved)
            raise SshUnreachable("the switch closed the SSH session")
        if line == "configure terminal":
            self.mode = ["config"]
            return "Enter configuration commands, one per line.  End with CNTL/Z."
        if line == "end":
            self.mode = []
            return ""
        if not self.mode and (match := re.fullmatch(r"show user-account (\S+)", line)):
            name = match.group(1)
            if name not in self.switch.users:
                return ""
            roles = " ".join(sorted(self.switch.roles_of(name)))
            return f"user:{name}\n\tthis user account has no expiry date\n\troles:{roles}"
        if not self.mode and line == "copy running-config startup-config":
            if self.switch.save_text is not None:
                return self.switch.save_text.strip()
            self.switch.saved = True
            return "Copy complete, now saving to disk (please wait)...\nCopy complete."
        if line == "exit":
            if self.mode:
                self.mode.pop()
            return ""
        current = self.mode[-1] if self.mode else ""
        if current == "config":
            if match := re.fullmatch(r"role name (\S+)", line):
                self.role = self.switch.roles.setdefault(match.group(1), Role())
                self.mode.append("role")
                return ""
            if match := re.fullmatch(r"username (\S+) role (\S+)", line):
                name, role = match.groups()
                if name not in self.switch.users:
                    return f"% User {name} does not exist"
                if role not in self.switch.roles:
                    return "% Role does not exist"
                self.switch.extra_roles.setdefault(name, set()).add(role)
                return ""
        if current == "role" and self.role is not None:
            if line.startswith("description "):
                return ""
            if match := re.fullmatch(r"rule (\d+) (permit|deny) command (.+)", line):
                # As NX-OS: a rule typed under a number already used replaces it.
                self.role.rules[int(match.group(1))] = (match.group(2), match.group(3))
                self.role.entities = {c for a, c in self.role.rules.values() if a == "permit"}
                return ""
            if match := re.fullmatch(r"no rule (\d+)", line):
                # Accepted for a rule that is not there, as on cisco-25gb.
                self.role.rules.pop(int(match.group(1)), None)
                self.role.entities = {c for a, c in self.role.rules.values() if a == "permit"}
                return ""
            if line == "interface policy deny":
                self.role.interface_policy_deny = True
                self.mode.append("role-interface")
                return ""
        if current == "role-interface" and self.role is not None:
            if match := re.fullmatch(r"no permit interface (\S+)", line):
                # As on cisco-25gb: the loopbacks a range names go with it, narrower
                # loopback lines it covers too.
                gone = match.group(1).lower()
                covered = re.fullmatch(r"loopback(\d+)-(\d+)", gone)
                for entry in list(self.role.interfaces):
                    inside = re.fullmatch(r"loopback(\d+)(?:-(\d+))?", entry)
                    if entry == gone or (
                        covered
                        and inside
                        and int(covered.group(1)) <= int(inside.group(1))
                        and int(inside.group(2) or inside.group(1)) <= int(covered.group(2))
                    ):
                        self.role.interfaces.discard(entry)
                return ""
            if match := re.fullmatch(r"permit interface (\S+)", line):
                name = match.group(1).lower()
                if name.startswith("vlan") and not self.switch.feature_state.get(
                    "interface-vlan", False
                ):
                    # As on cisco-25gb: the Vlan type exists only while the feature is on.
                    return "% Invalid interface format at '^' marker."
                if name.startswith("nve") and not self.switch.feature_state.get("nve", False):
                    # Expected the same for the NVE interface (not tried on a switch).
                    return "% Invalid interface format at '^' marker."
                if (
                    self.switch.freeze_on_channel_permit
                    and name.startswith("port-channel")
                    and name not in self.role.interfaces
                ):
                    self.switch.nxapi_frozen = True
                self.role.interfaces.add(name)
                return ""
        return invalid

    def close(self) -> None:
        self.closed = True


def _drop_l3(state: dict[str, Any]) -> None:
    """What the switch deletes from an interface whose VRF changes: its addresses."""
    for key in ("ip", "secondaries", "ipv6"):
        state.pop(key, None)


def _port_key(name: str) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", name))


def _vlan_numbers(text: str) -> set[int]:
    if text == "none":
        return set()
    found: set[int] = set()
    for item in text.split(","):
        first, _, last = item.partition("-")
        found.update(range(int(first), int(last or first) + 1))
    return found


def _ok(ident: int, body: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "result": None if body is None else {"body": body}, "id": ident}


def _error(ident: int, msg: str) -> dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "error": {"code": -32602, "message": "Invalid params", "data": {"msg": msg}},
        "id": ident,
    }
