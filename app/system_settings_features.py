"""Switch-wide lines that features add once they are on (#174): logging levels of the features'
facilities, TACACS+ test and key lines, the scheduler's sign-in and e-mail, the Kubernetes
server, PTP, VTP, DHCP and UDP relay, local policy routing and the last odd global lines.

The lines come from the switch's own ``show cli list recurse`` in configuration mode, read with
each feature turned on and off again (cisco-25gb, N9K-C92160YC-X, NX-OS 9.3(16), 2026-12-14),
with the value ranges it prints. None of them was typed on a switch: the features are off on it,
and it is in production. Each goes through the usual confirm page, and a line the switch refuses
is shown with the switch's own reason.
"""

from __future__ import annotations

from app.protocols import Field, Setting
from app.protocols import choice_field as _pick
from app.protocols import number_field as _num

LOGGING = "Logging"
TACACS = "TACACS+"
SCHEDULER = "Scheduler"
PTP = "PTP"
RELAY = "DHCP and UDP relay"
OTHER = "Other features"

LEVEL = "0 is the most serious (emergencies), 7 the least (debugging)"

# The facilities of features that are off on the probe switch (``logging level`` lists them only
# while the feature is on); the facilities of the always-on parts are on the page already.
FEATURE_FACILITIES = (
    "bfd",
    "bgp",
    "dhcp_snoop",
    "dot1x",
    "eigrp",
    "epbr",
    "evb",
    "evmed",
    "hsrp",
    "imp",
    "ip msdp",
    "ip pim",
    "ip sla responder",
    "ip sla sender",
    "ipv6 pim",
    "iscm",
    "isis",
    "ldap",
    "mcastfwd",
    "mcastfwdv6",
    "mfwd",
    "mfwdv6",
    "mpls",
    "msdp",
    "nat",
    "nbm",
    "ngoam",
    "nxsdk",
    "openflow",
    "ospf",
    "ospfv3",
    "pim6",
    "port-security",
    "private-vlan",
    "ptp",
    "rip",
    "scheduler",
    "segment-routing",
    "tacacs",
    "telemetry",
    "udld",
    "vmtracker",
    "vpc",
    "vrrp-cfg",
    "vrrp-eng",
    "vrrpv3",
    "vtp",
)

_PASSWORD_TYPE = Field(
    "kind",
    "Written as",
    "choice",
    choices=("0", "7"),
    optional=True,
    hint="Empty or 0: as typed; 7: already encrypted",
)
_KEY_TYPE = Field(
    "kind",
    "Written as",
    "choice",
    choices=("6", "7"),
    hint="6 or 7: the key is given already encrypted",
)
_IDLE = _num("idle", "Idle time (minutes)", 1, 1440, optional=True)


def _flag(key: str, label: str, line: str, group: str, help: str = "") -> Setting:
    """A line with no value."""
    return Setting(key, label, line, group=group, help=help)


_FLAT_SETTINGS: tuple[Setting, ...] = (
    # ---- logging ------------------------------------------------------------------------
    Setting(
        "log_level_feature",
        "Logging level of a feature's facility",
        "logging level {facility} {level}",
        (
            _pick("facility", "Facility", FEATURE_FACILITIES, "The feature must be on"),
            _num("level", "Level", 0, 7, LEVEL),
        ),
        no_line="no logging level {facility}",
        group=LOGGING,
        help="Which messages the facility of a routing, first-hop, multicast or other feature "
        "logs: this level and every more serious one. Remove puts it back to its default.",
    ),
    Setting(
        "log_level_eigrp_process",
        "Logging level of one EIGRP process",
        "logging level eigrp {tag} {level}",
        (
            Field("tag", "Process", "name", hint="The EIGRP process name"),
            _num("level", "Level", 0, 7, LEVEL),
        ),
        no_line="no logging level eigrp {tag}",
        group=LOGGING,
    ),
    # ---- TACACS+ ------------------------------------------------------------------------
    _flag(
        "tacacs_directed_request",
        "Directed requests",
        "tacacs-server directed-request",
        TACACS,
        "Let a person pick the TACACS+ server by typing user@server at sign-in.",
    ),
    Setting(
        "tacacs_key_encrypted",
        "Shared key, written encrypted",
        "tacacs-server key {kind} {key}[ timeout {seconds}]",
        (
            _KEY_TYPE,
            Field("key", "Key", "secret"),
            _num("seconds", "Timeout (seconds)", 1, 60, optional=True),
        ),
        no_line="no tacacs-server key",
        group=TACACS,
        help="The key every TACACS+ server uses unless it has its own, given in the switch's "
        "own encrypted form (6 or 7).",
    ),
    Setting(
        "tacacs_test_idle",
        "Server test: idle time",
        "tacacs-server test idle-time {idle}",
        (_num("idle", "Minutes", 1, 1440),),
        no_line="no tacacs-server test idle-time",
        group=TACACS,
        help="How often the switch tests a server that is idle (default 0, never).",
    ),
    Setting(
        "tacacs_test_password",
        "Server test: password",
        "tacacs-server test password {password}[ idle-time {idle}]",
        (Field("password", "Password", "secret"), _IDLE),
        no_line="no tacacs-server test password",
        group=TACACS,
        help="The password of the user the switch signs in as to test a server.",
    ),
    Setting(
        "tacacs_test_password_encrypted",
        "Server test: password written encrypted",
        "tacacs-server test password {kind} {password}[ idle-time {idle}]",
        (
            Field("kind", "Written as", "choice", choices=("0", "7"), hint="7: already encrypted"),
            Field("password", "Password", "secret"),
            _IDLE,
        ),
        no_line="no tacacs-server test password",
        group=TACACS,
    ),
    Setting(
        "tacacs_test_username",
        "Server test: user",
        "tacacs-server test username {username}[ password {password}][ idle-time {idle}]",
        (
            Field("username", "User", "name"),
            Field("password", "Password", "secret", optional=True),
            _IDLE,
        ),
        no_line="no tacacs-server test username",
        group=TACACS,
        help="The user (and password) the switch signs in as to test a server.",
    ),
    Setting(
        "tacacs_test_username_encrypted",
        "Server test: user, password written encrypted",
        "tacacs-server test username {username} password {kind} {password}[ idle-time {idle}]",
        (
            Field("username", "User", "name"),
            Field("kind", "Written as", "choice", choices=("0", "7"), hint="7: already encrypted"),
            Field("password", "Password", "secret"),
            _IDLE,
        ),
        no_line="no tacacs-server test username",
        group=TACACS,
    ),
    Setting(
        "tacacs_source",
        "Source interface",
        "ip tacacs source-interface {interface}",
        (Field("interface", "Interface", "ifname", hint="Its address is the one used"),),
        no_line="no ip tacacs source-interface",
        group=TACACS,
    ),
    # ---- scheduler ----------------------------------------------------------------------
    Setting(
        "scheduler_aaa_password",
        "Jobs sign in with a password",
        "scheduler aaa-authentication password[ {kind}] {password}",
        (_PASSWORD_TYPE, Field("password", "Password", "secret")),
        no_line="no scheduler aaa-authentication password",
        group=SCHEDULER,
        help="The password the scheduler's jobs are authorised with.",
    ),
    Setting(
        "scheduler_aaa_username",
        "Jobs sign in as a user",
        "scheduler aaa-authentication username {username} password[ {kind}] {password}",
        (
            Field("username", "User", "name"),
            _PASSWORD_TYPE,
            Field("password", "Password", "secret"),
        ),
        no_line="no scheduler aaa-authentication username",
        group=SCHEDULER,
        help="The user and password the scheduler's jobs are authorised with.",
    ),
    Setting(
        "scheduler_mail_from",
        "Mail from",
        "scheduler transport email from {address}",
        (Field("address", "Address", "email"),),
        no_line="no scheduler transport email from",
        group=SCHEDULER,
    ),
    Setting(
        "scheduler_mail_reply_to",
        "Mail reply-to",
        "scheduler transport email reply-to {address}",
        (Field("address", "Address", "email"),),
        no_line="no scheduler transport email reply-to",
        group=SCHEDULER,
    ),
    Setting(
        "scheduler_mail_server",
        "Mail server",
        "scheduler transport email smtp-server {host}[ port {port}]",
        (
            Field("host", "Server", "host"),
            _num("port", "Port", 1, 65535, optional=True),
        ),
        no_line="no scheduler transport email smtp-server",
        group=SCHEDULER,
        help="Where a job's output is mailed from. The scheduler feature must be on.",
    ),
    # ---- PTP ----------------------------------------------------------------------------
    _flag("ptp_acl_redirect", "Redirect PTP with an ACL", "ptp acl-redirect", PTP),
    Setting(
        "ptp_clock_periodic",
        "Update the clock periodically",
        "ptp clock periodic-update[ interval {seconds}]",
        (_num("seconds", "Interval (seconds)", 1, 3600, optional=True),),
        group=PTP,
    ),
    Setting(
        "ptp_clock_identity",
        "Clock identity",
        "ptp clock-identity {identity}",
        (Field("identity", "MAC address", "anymac", hint="0200.0000.0001"),),
        no_line="no ptp clock-identity",
        group=PTP,
    ),
    _flag("ptp_one_step", "One-step clock", "ptp clock-operation one-step", PTP),
    _flag("ptp_clock_sync_auto", "Sync the clock automatically", "ptp clock-sync auto", PTP),
    Setting(
        "ptp_convergence",
        "Convergence time",
        "ptp convergence-time[ {seconds}]",
        (_num("seconds", "Seconds", 3, 2600, optional=True),),
        group=PTP,
    ),
    Setting(
        "ptp_delay_tolerance",
        "Delay tolerance",
        "ptp delay tolerance {path} {value}",
        (
            _pick("path", "Path", ("mean-path", "reverse-path")),
            Field("value", "Value", "decimal", 0, 1000000000),
        ),
        no_line="no ptp delay tolerance {path}",
        group=PTP,
    ),
    _flag("ptp_boundary_clock", "Boundary clock", "ptp device-type boundary-clock", PTP),
    _flag("ptp_forward_v1", "Forward PTP version 1", "ptp forward-version1", PTP),
    Setting(
        "ptp_grandmaster",
        "Can be grandmaster",
        "ptp grandmaster-capable[ convergence-time {seconds}]",
        (_num("seconds", "Convergence time (seconds)", 3, 2600, optional=True),),
        no_line="no ptp grandmaster-capable",
        group=PTP,
    ),
    _flag("ptp_multi_domain", "Several domains", "ptp multi-domain", PTP),
    Setting(
        "ptp_multi_domain_priority",
        "Domain transition priority",
        "ptp multi-domain transition-attributes {which} {priority}",
        (
            _pick("which", "Priority", ("priority1", "priority2")),
            _num("priority", "Value", 0, 255),
        ),
        no_line="no ptp multi-domain transition-attributes {which}",
        group=PTP,
    ),
    _flag("ptp_offload", "Offload PTP to hardware", "ptp offload", PTP),
    Setting(
        "ptp_pdelay_interval",
        "Peer delay request interval",
        "ptp pdelay-req-interval {interval}",
        (
            _pick(
                "interval",
                "Interval",
                tuple(str(n) for n in range(-6, 6)),
                "Written as a power of 2 in seconds: 0 once a second, 1 every 2 s",
            ),
        ),
        no_line="no ptp pdelay-req-interval",
        group=PTP,
    ),
    Setting(
        "ptp_profile",
        "Profile",
        "ptp profile {profile}",
        (_pick("profile", "Profile", ("default", "8275-1")),),
        no_line="no ptp profile {profile}",
        group=PTP,
    ),
    # ---- DHCP, UDP relay and policy routing ----------------------------------------------
    _flag(
        "dhcp_strict_validation",
        "Strict DHCP packet validation",
        "ip dhcp packet strict-validation",
        RELAY,
        "Drop DHCP packets whose fields do not match their message type.",
    ),
    _flag(
        "dhcp_smart_relay_global",
        "DHCP smart relay (whole switch)",
        "ip dhcp smart-relay global",
        RELAY,
    ),
    Setting(
        "forward_protocol_udp",
        "Forward UDP broadcasts",
        "ip forward-protocol udp[ {ports}]",
        (Field("ports", "Ports", "numlist", 1, 65535, optional=True, hint="67 or 53,67-69"),),
        no_line="no ip forward-protocol udp[ {ports}]",
        group=RELAY,
        help="Which UDP ports the relay forwards. Empty: the usual set.",
    ),
    Setting(
        "udp_relay_group",
        "UDP relay address group",
        "object-group udp relay ip address {name}",
        (Field("name", "Name", "name"),),
        group=RELAY,
        help="Makes an address group for the UDP relay of the interfaces. Its server "
        "addresses are added inside the group.",
    ),
    Setting(
        "local_policy_v4",
        "Policy routing of the switch's own IPv4 traffic",
        "ip local policy route-map {route_map}",
        (Field("route_map", "Route map", "name", hint="Made on the Routing policy page"),),
        group=OTHER,
        help="Send what the switch itself originates through a route map (needs the pbr feature).",
    ),
    Setting(
        "local_policy_v6",
        "Policy routing of the switch's own IPv6 traffic",
        "ipv6 local policy route-map {route_map}",
        (Field("route_map", "Route map", "name", hint="Made on the Routing policy page"),),
        group=OTHER,
    ),
    # ---- the last global lines --------------------------------------------------------------
    _flag(
        "private_vlan_fex_trunk",
        "Private VLAN trunk on a fabric extender",
        "system private-vlan fex trunk",
        OTHER,
        "Allow a private VLAN trunk on a fabric extender port.",
    ),
    Setting(
        "udld_reset",
        "Bring the UDLD-disabled ports back",
        "udld reset",
        group=OTHER,
        removable=False,
        config=False,
        button="Run",
        help="Re-enable every port UDLD shut down. Needs the udld feature.",
    ),
    Setting(
        "vtp_file",
        "VTP database file",
        "vtp file {file}",
        (Field("file", "File", "uri", hint="bootflash:vtp.dat"),),
        no_line="no vtp file",
        group=OTHER,
    ),
    _flag("vtp_pruning", "VTP pruning", "vtp pruning", OTHER, "Needs the vtp feature."),
    _flag(
        "nve_oam_draft_pang",
        "NVE OAM mode: draft-pang",
        "nve oam mode draft-pang",
        OTHER,
        "Use the draft-pang OAM packet format. Needs the nv overlay feature.",
    ),
)


HSRP_GROUP = "HSRP"
STATIC_BFD = "Static routes with BFD"

_FIRST_HOP_SETTINGS: tuple[Setting, ...] = (
    Setting(
        "hsrp_anycast",
        "HSRP anycast",
        "hsrp anycast {number} {family}",
        (
            _num("number", "Anycast ID", 1, 4096),
            _pick("family", "For", ("ipv4", "ipv6", "both")),
        ),
        no_line="no hsrp anycast {number} {family}",
        group=HSRP_GROUP,
        help="Make the HSRP anycast gateway of a vPC pair. Needs the hsrp feature.",
    ),
    _flag(
        "hsrp_bfd_all",
        "BFD on every HSRP interface",
        "hsrp bfd all-interfaces",
        HSRP_GROUP,
        "Use BFD to notice a dead HSRP peer on every interface. Needs the hsrp and bfd features.",
    ),
    Setting(
        "hsrp_extended_hold",
        "Extended hold time",
        "hsrp timers extended-hold[ {seconds}]",
        (_num("seconds", "Seconds", 10, 255, optional=True),),
        group=HSRP_GROUP,
        help="Keep the active router's role this long after a switchover starts.",
    ),
    Setting(
        "static_route_bfd_v4",
        "BFD for an IPv4 static route's next hop",
        "ip route static bfd {interface} {address}",
        (
            Field("interface", "Interface", "ifname"),
            Field("address", "Next hop", "ipv4"),
        ),
        no_line="no ip route static bfd {interface} {address}",
        group=STATIC_BFD,
        help="Remove the static routes through this next hop when BFD says it is down.",
    ),
    Setting(
        "static_route_bfd_v6",
        "BFD for an IPv6 static route's next hop",
        "ipv6 route static bfd {interface} {address}",
        (
            Field("interface", "Interface", "ifname"),
            Field("address", "Next hop", "ipv6"),
        ),
        no_line="no ipv6 route static bfd {interface} {address}",
        group=STATIC_BFD,
    ),
)

_SIZES = ("small", "medium", "large", "disabled")
_HISTORY = "Event history"


def _event_history(
    key: str, label: str, prefix: str, kinds: tuple[str, ...], sizes: tuple[str, ...] = _SIZES
) -> Setting:
    """``<prefix> event-history <kind> [size small|medium|large|disabled]``."""
    return Setting(
        key,
        label,
        f"{prefix} event-history {{kind}}[ size {{size}}]",
        (
            _pick("kind", "Events", kinds),
            _pick(
                "size",
                "Size",
                sizes,
                "Empty: keep this kind of event with the default size",
                optional=True,
            ),
        ),
        no_line=f"no {prefix} event-history {{kind}}",
        group=_HISTORY,
        help="Keep a log of one kind of event inside the switch, to read with show commands "
        "when something goes wrong. The feature must be on.",
    )


EVENT_HISTORY_SETTINGS: tuple[Setting, ...] = (
    _event_history("history_eigrp", "EIGRP event history", "eigrp", ("cli", "ha")),
    _event_history(
        "history_eigrp_v4",
        "EIGRP event history (IPv4)",
        "ip eigrp",
        ("errors", "fsm", "msgs", "packet", "rib"),
    ),
    _event_history(
        "history_eigrp_v6",
        "EIGRP event history (IPv6)",
        "ipv6 eigrp",
        ("errors", "fsm", "msgs", "packet", "rib"),
    ),
    _event_history(
        "history_mfwd_v4",
        "Multicast forwarding event history (IPv4)",
        "ip mfwd",
        ("cli", "internal", "l2", "nbm", "packet", "vrf"),
    ),
    _event_history(
        "history_mfwd_v6",
        "Multicast forwarding event history (IPv6)",
        "ipv6 mfwd",
        ("cli", "internal", "l2", "nbm", "packet", "vrf"),
    ),
    _event_history(
        "history_msdp",
        "MSDP event history",
        "ip msdp",
        ("cli", "events", "msdp-internal", "routes", "tcp"),
    ),
    _event_history(
        "history_pim",
        "PIM event history",
        "ip pim",
        (
            "assert",
            "bidir",
            "cli",
            "data-register-receive",
            "hello",
            "join-prune",
            "join-prune-summary",
            "join-prune-tw",
            "mrib",
            "mvpn",
            "nbm",
            "null-register",
            "objstore",
            "packet",
            "pim-internal",
            "pim-library",
            "rp",
            "txlist",
            "vpc",
            "vrf",
        ),
    ),
    _event_history(
        "history_pim6",
        "PIM6 event history",
        "ipv6 pim",
        (
            "assert-receive",
            "bidir",
            "cli",
            "data-register-receive",
            "hello",
            "join-prune",
            "join-prune-summary",
            "join-prune-tw",
            "mrib",
            "nbm",
            "null-register",
            "objstore",
            "packet",
            "pim-library",
            "pim6-internal",
            "rp",
            "txlist",
            "vpc",
            "vrf",
        ),
    ),
)

_VXLAN = "VXLAN and EVPN"
_NVE_KINDS = (
    "cli", "errors", "events", "evi", "mts", "packets", "pss", "triggers", "xos-events", "vni",
    "peer", "interface", "esi", "multicast", "dme", "ha", "server", "peer-vni",
    "platform-errors", "platform-traces", "platform-triggers",
)  # fmt: skip

VXLAN_SETTINGS: tuple[Setting, ...] = (
    Setting(
        "log_level_vxlan",
        "Logging level of VXLAN and routing facilities",
        "logging level {facility} {level}",
        (
            _pick("facility", "Facility", ("fabric forwarding", "ngmvpn", "nve", "orib")),
            _num("level", "Level", 0, 7, LEVEL),
        ),
        no_line="no logging level {facility}",
        group=LOGGING,
        help="The feature must be on. Remove puts the facility back to its default.",
    ),
    _event_history(
        "history_nve",
        "NVE event history",
        "nve",
        _NVE_KINDS,
        ("small", "medium", "large", "xlarge", "disabled"),
    ),
    Setting(
        "nve_enable_history",
        "NVE history of one kind of object",
        "nve enable history {what}",
        (_pick("what", "Object", ("all", "peer", "port", "vni")),),
        no_line="no nve enable history {what}",
        group=_HISTORY,
    ),
    _event_history(
        "history_orib",
        "Unicast and multicast RIB event history",
        "orib",
        ("cli", "ha", "internal", "ipc", "mhw", "mroute", "mroute_only", "uhw", "uroute"),
    ),
    _event_history(
        "history_fabric_multicast",
        "Fabric multicast event history",
        "fabric multicast",
        ("bgp", "ha", "hmm", "internal", "isis", "l2rib", "m2rib", "m6rib", "mrib", "pim", "pim6"),
    ),
    Setting(
        "vxlan_udp_port",
        "VXLAN UDP port",
        "vxlan udp port {port}",
        (_num("port", "Port", 1024, 65535),),
        no_line="no vxlan udp port",
        group=_VXLAN,
        help="The UDP port VXLAN packets use. Every switch in the fabric must agree.",
    ),
    Setting(
        "fabric_admin_distance",
        "Fabric forwarding administrative distance",
        "fabric forwarding admin-distance {distance}",
        (_num("distance", "Distance", 1, 255),),
        no_line="no fabric forwarding admin-distance",
        group=_VXLAN,
    ),
    Setting(
        "fabric_dup_host_ip",
        "Duplicate host IP detection",
        "fabric forwarding dup-host-ip-addr-detection {moves} {seconds}",
        (_num("moves", "Moves", 1, 1000), _num("seconds", "Within (seconds)", 2, 36000)),
        no_line="no fabric forwarding dup-host-ip-addr-detection",
        group=_VXLAN,
    ),
    Setting(
        "fabric_dup_host_recovery",
        "Duplicate host recovery timer",
        "fabric forwarding dup-host-recovery-timer {seconds} recover-count {count}",
        (_num("seconds", "Seconds", 30, 36000), _num("count", "Recover count", 1, 3000)),
        no_line="no fabric forwarding dup-host-recovery-timer",
        group=_VXLAN,
    ),
    Setting(
        "fabric_dup_host_unfreeze",
        "Duplicate host unfreeze timer",
        "fabric forwarding dup-host-unfreeze-timer {seconds} unfreeze-count {count}",
        (_num("seconds", "Seconds", 30, 36000), _num("count", "Unfreeze count", 1, 4294967295)),
        no_line="no fabric forwarding dup-host-unfreeze-timer",
        group=_VXLAN,
    ),
    Setting(
        "fabric_limit_vlan_mac",
        "Limit of MAC addresses in a VLAN",
        "fabric forwarding limit-vlan-mac {limit}",
        (_num("limit", "Limit", 5, 2048),),
        no_line="no fabric forwarding limit-vlan-mac",
        group=_VXLAN,
    ),
    _flag(
        "fabric_selective_probe",
        "Selective host probe",
        "fabric forwarding selective-host-probe",
        _VXLAN,
    ),
    Setting(
        "fabric_database_timer",
        "Fabric database timer",
        "fabric database timer {timer} {minutes}",
        (
            _pick("timer", "Timer", ("cleanup", "re-add", "recovery")),
            _num("minutes", "Minutes", 0, 1440),
        ),
        no_line="no fabric database timer {timer}",
        group=_VXLAN,
    ),
    Setting(
        "fabric_database_mobility_domain",
        "Fabric database mobility domain",
        "fabric database mobility-domain {name}",
        (Field("name", "Name", "name"),),
        no_line="no fabric database mobility-domain",
        group=_VXLAN,
    ),
    Setting(
        "fabric_database_vpc_update_count",
        "Fabric database vPC update count",
        "fabric database internal vpc-update-count {count}",
        (_num("count", "Count", 1, 1000),),
        no_line="no fabric database internal vpc-update-count",
        group=_VXLAN,
    ),
    _flag(
        "mpls_propagate_ttl",
        "MPLS: copy the IP TTL into the label",
        "mpls ip propagate-ttl",
        OTHER,
        "Needs the mpls feature.",
    ),
    Setting(
        "mpls_ttl_expiration",
        "MPLS: answer an expired TTL after popping labels",
        "mpls ip ttl-expiration pop {labels}",
        (_num("labels", "Labels", 1, 15),),
        no_line="no mpls ip ttl-expiration pop",
        group=OTHER,
        help="Needs the mpls feature.",
    ),
    _flag(
        "mfwd_mstatic",
        "Register multicast static routes with the forwarding manager",
        "ip mfwd mstatic register",
        OTHER,
        "Needs the pim feature.",
    ),
    _flag(
        "mfwd6_mstatic",
        "Register IPv6 multicast static routes with the forwarding manager",
        "ipv6 mfwd mstatic register",
        OTHER,
        "Needs the pim6 feature.",
    ),
    _flag("pim_extranet", "PIM extranet", "ip pim extranet", OTHER),
    _flag(
        "pim_isolate",
        "PIM: isolate this switch",
        "ip pim isolate",
        OTHER,
        "Stop this switch from forwarding multicast so it can be worked on.",
    ),
    _flag("pim6_isolate", "PIM6: isolate this switch", "ipv6 pim isolate", OTHER),
    Setting(
        "kubernetes_server",
        "Kubernetes server",
        "kubernetes server ip-address {ip} port {port}[ vrf {vrf}]",
        (
            Field("ip", "Address", "ip"),
            _num("port", "Port", 1, 65535),
            Field("vrf", "VRF", "name", optional=True),
        ),
        no_line="no kubernetes server ip-address {ip} port {port}",
        group=OTHER,
        help="Needs the container-tracker feature.",
    ),
    Setting(
        "epbr_session_refresh",
        "Refresh an ePBR session's access list",
        "epbr session access-list {acl} refresh",
        (Field("acl", "Access list", "name"),),
        removable=False,
        config=False,
        button="Run",
        group=OTHER,
    ),
    Setting(
        "itd_session_refresh",
        "Refresh an ITD session's access list",
        "itd session access-list {acl} refresh",
        (Field("acl", "Access list", "name"),),
        removable=False,
        config=False,
        button="Run",
        group=OTHER,
    ),
)

FEATURE_SETTINGS: tuple[Setting, ...] = (
    *_FLAT_SETTINGS,
    *_FIRST_HOP_SETTINGS,
    *EVENT_HISTORY_SETTINGS,
    *VXLAN_SETTINGS,
)

# The lines beginning ``tacacs-server``: the broad role refuses them
# (``port_changes._DENIED_CONFIG``), so they need the stored admin login.
TACACS_KEYS = frozenset(s.key for s in FEATURE_SETTINGS if s.line.startswith("tacacs-server"))
