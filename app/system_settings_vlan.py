"""VLAN settings, IPv6 first-hop security policies and multicast VLAN registration for the
Switch-wide settings page (#166).

The lines come from the switch's own ``show cli list recurse`` (cisco-25gb, N9K-C92160YC-X,
NX-OS 9.3(16), read 2026-12-13), the modes ``vlan``, ``vlan-config`` (``vlan configuration
<n>``), ``config-snoop-policy``, ``config-dhcp-guard``, ``config-ra-guard``, ``igmp-mvr-global``
(``mvr-config``) and ``bdomain``, with the value ranges it prints. None of them was typed on a
switch: it is in production. Each goes through the usual confirm page, and a line the switch
refuses is shown with the switch's own reason.

The policies are made on the page's flat settings (IPv6 snooping, DHCPv6 guard and RA guard
policy names, in "IPv6 first-hop security"); their lines are set here, inside the policy, and
attached to a VLAN from the VLAN's ``vlan configuration`` lines. The per-VLAN lines of MLD
snooping are the ones of ``bdomain``/``vlan-config``; the switch-wide ones are on the flat
settings. The multicast VLAN registration lines of an interface are on the Interface settings
page; here are the ones of the switch-wide ``mvr-config``.

``vlan <n>`` makes the VLAN when the switch does not have it, so the page warns before it sends a
line there; ``vlan configuration <n>`` needs the VLAN.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable

from app.config_tools import config_sections
from app.interface_settings_kit import lifetime
from app.interface_settings_layer2 import ROWS as LAYER2_ROWS
from app.protocols import (
    Field,
    Instance,
    Scope,
    Setting,
    found_values,
)
from app.protocols import choice_field as pick
from app.protocols import number_field as num

_VLAN = Field("vlan", "VLAN", "vlan", hint="A VLAN the switch has", placeholder="10")
_POLICY = Field("policy", "Policy", "name", optional=True, hint="Empty: the switch's default")
_NAME = Field("name", "Name", "name")
_ON_OFF = ("on", "off")


def _flag(
    key: str, label: str, line: str, group: str, help: str = "", warning: str = ""
) -> Setting:
    """A line with no value."""
    return Setting(key, label, line, group=group, help=help, warning=warning)


def _timer(key: str, label: str, word: str, low: int, high: int, group: str, unit: str) -> Setting:
    """One per-VLAN MLD snooping setting that takes a whole number."""
    return Setting(
        key,
        label,
        f"ipv6 mld snooping {word} {{value}}",
        (num("value", unit, low, high),),
        no_line=f"no ipv6 mld snooping {word}",
        group=group,
    )


def _lifetime(label: str) -> Callable[[dict[str, str]], None]:
    def check(values: dict[str, str]) -> None:
        value = values["lifetime"]
        if not value:
            return
        lifetime(value, label)
        if value != "infinite" and not 1 <= int(value) <= 86400:
            raise ValueError(f"{label} is 1 to 86400 seconds, or infinite")

    return check


# ---- a VLAN (the ``vlan <n>`` mode) --------------------------------------------------------

_MAKES = "Entering a VLAN number the switch does not have makes that VLAN."

_VLAN_MODE = Scope(
    key="vlan_mode",
    label="VLAN",
    ident=(_VLAN,),
    enter=("vlan {vlan}",),
    help="Lines typed inside a VLAN. Make the VLAN on the VLANs page first: " + _MAKES,
    settings=(
        Setting(
            "vlan_packet_classify",
            "Classify packets by MAC address",
            "mac packet-classify",
            group="VLAN",
            warning=_MAKES,
            help="Set uses the MAC ACLs to classify the layer 3 packets of this VLAN too.",
        ),
        Setting(
            "vlan_remote_span",
            "Remote SPAN VLAN",
            "remote-span",
            group="VLAN",
            warning=_MAKES,
            help="Set makes the VLAN carry a monitor session's traffic between switches.",
        ),
        Setting(
            "vlan_evi_auto",
            "EVPN instance (EVI) worked out from the VLAN",
            "evi auto",
            group="VLAN",
            warning=_MAKES,
            help="For EVPN over MPLS or segment routing: the VLAN gets an EVI of its own, "
            "numbered from the VLAN, with its route distinguisher and route-targets automatic.",
        ),
        Setting(
            "vlan_permit",
            "Permit VLANs (cross-connect)",
            "permit vlan {vlans}",
            (Field("vlans", "VLANs", "vlans", placeholder="20,30-40"),),
            group="VLAN",
            warning=_MAKES,
            help="The VLANs a cross-connect VLAN may carry. Remove needs the same VLANs.",
        ),
    ),
)

# ---- a VLAN's multicast and first-hop security lines (``vlan configuration <n>``) -----------

_MLD = "MLD snooping"
_FHS = "IPv6 first-hop security"
_PORT = Field("interface", "Port", "port", hint="A front port or port-channel")
_FILTER_KIND = pick("kind", "Filter", ("route-map", "prefix-list"))
_FILTER = Field("filter", "Name", "name")


def _attach(key: str, label: str, line: str, help: str) -> Setting:
    return Setting(
        key,
        label,
        f"{line}[ attach-policy {{policy}}]",
        (_POLICY,),
        no_line=f"no {line}[ attach-policy {{policy}}]",
        group=_FHS,
        help=help,
    )


_VLAN_CONFIG = Scope(
    key="vlan_config",
    label="VLAN configuration",
    ident=(_VLAN,),
    enter=("vlan configuration {vlan}",),
    help="MLD snooping, first-hop security policies and the other lines of one VLAN. The VLAN "
    "must exist.",
    settings=(
        Setting(
            "mld_snooping_on",
            "Turn MLD snooping on here",
            "ipv6 mld snooping",
            removable=False,
            group=_MLD,
        ),
        Setting(
            "mld_snooping_off",
            "Turn MLD snooping off here",
            "no ipv6 mld snooping",
            removable=False,
            group=_MLD,
            warning="This VLAN then floods IPv6 multicast to all its ports.",
        ),
        Setting(
            "mld_querier",
            "Querier",
            "ipv6 mld snooping querier {address}",
            (Field("address", "Address", "ipv6", hint="The address its queries come from"),),
            no_line="no ipv6 mld snooping querier",
            group=_MLD,
        ),
        _timer(
            "mld_lmq",
            "Last member query interval",
            "last-member-query-interval",
            1,
            25,
            _MLD,
            "Seconds",
        ),
        _flag("mld_fast_leave", "Fast leave", "ipv6 mld snooping fast-leave", _MLD),
        _flag(
            "mld_report_suppression",
            "Report suppression",
            "ipv6 mld snooping report-suppression",
            _MLD,
        ),
        _flag(
            "mld_v2_report_suppression",
            "MLDv2 report suppression",
            "ipv6 mld snooping v2-report-suppression",
            _MLD,
        ),
        _flag(
            "mld_report_flood_all",
            "Flood reports to every port",
            "ipv6 mld snooping report-flood all",
            _MLD,
        ),
        Setting(
            "mld_report_flood_port",
            "Flood reports to one port",
            "ipv6 mld snooping report-flood interface {interface}",
            (_PORT,),
            group=_MLD,
            help="Remove needs the same port.",
        ),
        _flag(
            "mld_proxy_leave",
            "Group address in proxy leaves",
            "ipv6 mld snooping proxy-leave use-group-address",
            _MLD,
        ),
        _flag(
            "mld_explicit_tracking",
            "Explicit tracking",
            "ipv6 mld snooping explicit-tracking",
            _MLD,
        ),
        _timer(
            "mld_querier_timeout", "Querier timeout", "querier-timeout", 1, 65535, _MLD, "Seconds"
        ),
        _timer("mld_query_interval", "Query interval", "query-interval", 1, 18000, _MLD, "Seconds"),
        _timer(
            "mld_query_max_response",
            "Query maximum response time",
            "query-max-response-time",
            1,
            25,
            _MLD,
            "Seconds",
        ),
        _timer("mld_robustness", "Robustness variable", "robustness-variable", 1, 7, _MLD, "Count"),
        _timer(
            "mld_startup_count", "Startup query count", "startup-query-count", 1, 10, _MLD, "Count"
        ),
        _timer(
            "mld_startup_interval",
            "Startup query interval",
            "startup-query-interval",
            1,
            18000,
            _MLD,
            "Seconds",
        ),
        _timer("mld_version", "MLD version", "version", 1, 2, _MLD, "Version"),
        Setting(
            "mld_mrouter",
            "Router port",
            "ipv6 mld snooping mrouter interface {interface}",
            (_PORT,),
            group=_MLD,
            help="Remove needs the same port.",
        ),
        Setting(
            "mld_report_policy",
            "Report filter of a port",
            "ipv6 mld snooping report-policy {kind} {filter} interface {interface}",
            (_FILTER_KIND, _FILTER, _PORT),
            group=_MLD,
            help="One filter per port: the last one typed replaces the first. Remove needs "
            "the same filter and port.",
        ),
        Setting(
            "mld_access_group_port",
            "Group filter of a port",
            "ipv6 mld snooping access-group {kind} {filter} interface {interface}",
            (_FILTER_KIND, _FILTER, _PORT),
            group=_MLD,
            help="Remove needs the same filter and port.",
        ),
        Setting(
            "mld_access_group",
            "Group filter of the VLAN",
            "ipv6 mld snooping access-group {filter}",
            (_FILTER,),
            no_line="no ipv6 mld snooping access-group",
            group=_MLD,
        ),
        Setting(
            "mld_static_group",
            "Static group on a port",
            "ipv6 mld snooping static-group {group}[ source {source}] interface {interface}",
            (
                Field("group", "Group", "maddr6", placeholder="ff1e::1"),
                Field("source", "Source", "ipv6", optional=True),
                _PORT,
            ),
            group=_MLD,
            help="Send the group out of the port with no host asking. Remove needs the same "
            "group, source and port.",
        ),
        _flag(
            "mld_link_local_suppression",
            "Link-local groups suppression",
            "ipv6 mld snooping link-local-groups-suppression",
            _MLD,
        ),
        Setting(
            "mld_group_timeout",
            "Group timeout",
            "ipv6 mld snooping group-timeout {minutes}",
            (
                Field(
                    "minutes",
                    "Minutes",
                    "text",
                    hint="1 to 10080, or never",
                ),
            ),
            no_line="no ipv6 mld snooping group-timeout {minutes}",
            group=_MLD,
            check=lambda v: _group_timeout(v["minutes"]),
            help="Remove needs the same value.",
        ),
        Setting(
            "mld_proxy_queries",
            "Proxy general queries",
            "ipv6 mld snooping proxy general-queries[ mrt {seconds}]",
            (num("seconds", "Maximum response time (seconds)", 1, 25, optional=True),),
            group=_MLD,
        ),
        _flag(
            "mld_omf",
            "Optimised multicast flood",
            "ipv6 mld snooping optimise-multicast-flood",
            _MLD,
        ),
        Setting(
            "l2_multicast_lookup",
            "Look up multicast by MAC address",
            "layer-2 multicast lookup mac",
            group=_MLD,
            help="Set looks multicast frames up by their MAC address, not by their group address.",
        ),
        _attach(
            "fhs_snooping_attach",
            "IPv6 snooping",
            "ipv6 snooping",
            "Turns IPv6 snooping on in this VLAN, with a policy if one is named.",
        ),
        _attach(
            "fhs_dhcp_attach",
            "DHCPv6 guard",
            "ipv6 dhcp guard",
            "Turns DHCPv6 guard on in this VLAN, with a policy if one is named.",
        ),
        _attach(
            "fhs_ra_attach",
            "RA guard",
            "ipv6 nd raguard",
            "Turns router advertisement guard on in this VLAN, with a policy if one is named.",
        ),
        Setting(
            "vlan_untagged_cos",
            "Class of service of untagged traffic",
            "untagged cos {cos}",
            (num("cos", "CoS", 0, 7),),
            no_line="no untagged cos",
            group="Quality of service",
        ),
    ),
)


def _group_timeout(value: str) -> None:
    if value != "never" and not (value.isascii() and value.isdigit() and 1 <= int(value) <= 10080):
        raise ValueError("Minutes is 1 to 10080, or never")


# ---- IPv6 first-hop security policies ---------------------------------------------------------

_POLICY_NAME = (_NAME,)


def _device_role(roles: tuple[str, ...]) -> Setting:
    return Setting(
        "policy_device_role",
        "Device role",
        "device-role {role}",
        (pick("role", "Role", roles),),
        no_line="no device-role",
        group="Policy",
    )


_TRUSTED = Setting(
    "policy_trusted_port",
    "Trusted port",
    "trusted-port",
    group="Policy",
    help="Set trusts the messages arriving on the ports this policy is attached to.",
)

_SNOOPING_POLICY = Scope(
    key="fhs_snooping_policy",
    label="IPv6 snooping policy",
    ident=_POLICY_NAME,
    enter=("ipv6 snooping policy {name}",),
    create=True,
    create_label="Make an IPv6 snooping policy",
    delete=("no ipv6 snooping policy {name}",),
    delete_warning="A VLAN or port the policy is attached to loses it.",
    help="What the switch tracks of the IPv6 neighbors in the VLANs and on the ports the "
    "policy is attached to.",
    settings=(
        _TRUSTED,
        _device_role(("node", "switch")),
        Setting(
            "policy_tracking_enable",
            "Track addresses (enable)",
            "tracking enable[ reachable-lifetime {lifetime}]",
            (
                Field(
                    "lifetime",
                    "Reachable lifetime",
                    "text",
                    optional=True,
                    hint="1 to 86400 seconds, or infinite",
                ),
            ),
            no_line="no tracking enable[ reachable-lifetime {lifetime}]",
            group="Policy",
            check=_lifetime("Reachable lifetime"),
        ),
        Setting(
            "policy_tracking_disable",
            "Track addresses (disable)",
            "tracking disable[ stale-lifetime {lifetime}]",
            (
                Field(
                    "lifetime",
                    "Stale lifetime",
                    "text",
                    optional=True,
                    hint="1 to 86400 seconds, or infinite",
                ),
            ),
            no_line="no tracking disable[ stale-lifetime {lifetime}]",
            group="Policy",
            check=_lifetime("Stale lifetime"),
        ),
        Setting(
            "policy_address_limit",
            "Most addresses per port",
            "limit address-count {count}",
            (num("count", "Addresses", 1, 32000),),
            no_line="no limit address-count",
            group="Policy",
        ),
        Setting(
            "policy_security_level",
            "Security level",
            "security-level {level}",
            (pick("level", "Level", ("glean", "inspect", "guard")),),
            no_line="no security-level",
            group="Policy",
        ),
    ),
)

_DHCP_GUARD_POLICY = Scope(
    key="fhs_dhcp_guard_policy",
    label="DHCPv6 guard policy",
    ident=_POLICY_NAME,
    enter=("ipv6 dhcp guard policy {name}",),
    create=True,
    create_label="Make a DHCPv6 guard policy",
    delete=("no ipv6 dhcp guard policy {name}",),
    delete_warning="A VLAN or port the policy is attached to loses it.",
    help="Which ports may answer DHCPv6 requests, for the VLANs and ports the policy is "
    "attached to.",
    settings=(
        _TRUSTED,
        _device_role(("server", "client", "monitor")),
        Setting(
            "policy_preference_max",
            "Highest server preference",
            "preference max {value}",
            (num("value", "Preference", 0, 255),),
            no_line="no preference max",
            group="Policy",
        ),
        Setting(
            "policy_preference_min",
            "Lowest server preference",
            "preference min {value}",
            (num("value", "Preference", 0, 255),),
            no_line="no preference min",
            group="Policy",
        ),
    ),
)

_RA_GUARD_POLICY = Scope(
    key="fhs_ra_guard_policy",
    label="RA guard policy",
    ident=_POLICY_NAME,
    enter=("ipv6 nd raguard policy {name}",),
    create=True,
    create_label="Make an RA guard policy",
    delete=("no ipv6 nd raguard policy {name}",),
    delete_warning="A VLAN or port the policy is attached to loses it.",
    help="Which ports may send router advertisements, for the VLANs and ports the policy is "
    "attached to.",
    settings=(
        _TRUSTED,
        _device_role(("router", "host", "monitor", "switch")),
        Setting(
            "policy_hop_limit_min",
            "Lowest hop limit",
            "hop-limit minimum {value}",
            (num("value", "Hop limit", 1, 255),),
            no_line="no hop-limit minimum",
            group="Policy",
        ),
        Setting(
            "policy_hop_limit_max",
            "Highest hop limit",
            "hop-limit maximum {value}",
            (num("value", "Hop limit", 1, 255),),
            no_line="no hop-limit maximum",
            group="Policy",
        ),
        Setting(
            "policy_managed_flag",
            "Managed address configuration flag",
            "managed-config-flag {state}",
            (pick("state", "Flag", _ON_OFF),),
            no_line="no managed-config-flag",
            group="Policy",
        ),
        Setting(
            "policy_other_flag",
            "Other configuration flag",
            "other-config-flag {state}",
            (pick("state", "Flag", _ON_OFF),),
            no_line="no other-config-flag",
            group="Policy",
        ),
        Setting(
            "policy_router_preference",
            "Highest router preference",
            "router-preference maximum {level}",
            (pick("level", "Preference", ("high", "medium", "low")),),
            no_line="no router-preference maximum",
            group="Policy",
        ),
    ),
)

# ---- multicast VLAN registration (``mvr-config``) --------------------------------------------

# The lines of an interface and of ``mvr-config`` are typed the same: the descriptions are the ones
# of the Interface settings page.
_MVR_ROWS = {
    setting.key: setting for _kinds, setting in LAYER2_ROWS if setting.key.startswith("mvr_")
}

_MVR = Scope(
    key="mvr_config",
    label="Multicast VLAN registration",
    ident=(),
    enter=("mvr-config",),
    help="The switch-wide multicast VLAN registration lines: the VLAN, the groups and the "
    "VLANs whose queries are suppressed. Make the block on the Switch-wide settings first "
    "(MVR, in the multicast group).",
    settings=(
        _MVR_ROWS["mvr_vlan"],
        _MVR_ROWS["mvr_group"],
        Setting(
            "mvr_suppress_query",
            "Suppress queries in VLANs",
            "mvr-suppress-query vlan {vlans}",
            (Field("vlans", "VLANs", "vlans", placeholder="10,20-30"),),
            group="Multicast VLAN registration",
            help="Remove needs the same VLANs.",
        ),
    ),
)

VLAN_SCOPES: tuple[Scope, ...] = (
    _VLAN_MODE,
    _VLAN_CONFIG,
    _SNOOPING_POLICY,
    _DHCP_GUARD_POLICY,
    _RA_GUARD_POLICY,
    _MVR,
)
VLAN_SETTINGS: tuple[Setting, ...] = tuple(s for scope in VLAN_SCOPES for s in scope.settings)

_POLICY_HEADERS = (
    ("ipv6 snooping policy ", _SNOOPING_POLICY),
    ("ipv6 dhcp guard policy ", _DHCP_GUARD_POLICY),
    ("ipv6 nd raguard policy ", _RA_GUARD_POLICY),
)


def _instance(scope: Scope, ident: dict[str, str], title: str, kids: Iterable[str]) -> Instance:
    return Instance(scope.key, ident, title, (), found_values(scope.settings, kids))


def vlan_instances(config: str | None) -> tuple[Instance, ...]:
    """The places of this module that ``config`` (``show running-config`` text; None: not read)
    has lines for: each VLAN and its ``vlan configuration``, each first-hop security policy and
    the ``mvr-config`` block, with the settings they have. A place with nothing set is not
    listed: its form is shown without values."""
    instances: list[Instance] = []
    for header, kids in config_sections(config or ""):
        words = header.split()
        if len(words) == 2 and words[0] == "vlan" and words[1].isdigit():
            values = found_values(_VLAN_MODE.settings, kids)
            if values:
                instances.append(
                    Instance(_VLAN_MODE.key, {"vlan": words[1]}, f"VLAN {words[1]}", (), values)
                )
        elif len(words) == 3 and words[:2] == ["vlan", "configuration"] and words[2].isdigit():
            instances.append(
                _instance(_VLAN_CONFIG, {"vlan": words[2]}, f"VLAN {words[2]} configuration", kids)
            )
        elif header == "mvr-config":
            instances.append(_instance(_MVR, {}, _MVR.label, kids))
        else:
            for prefix, scope in _POLICY_HEADERS:
                if header.startswith(prefix) and len(words) == len(prefix.split()) + 1:
                    name = words[-1]
                    instances.append(
                        _instance(scope, {"name": name}, f"{scope.label} {name}", kids)
                    )
    return tuple(instances)
