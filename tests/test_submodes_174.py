"""Places and lines of switched-off features that had no page (#174, stage 6c): HSRP anycast,
EVPN multisite, EVPN Ethernet segments and instances, NGOAM connect check, the 802.1X sign-in
profile, a VRF's multicast VPN lines, ITD IPv6 nodes and session groups, telemetry's native
paths, OpenFlow switches, LDAP groups and search maps, and the lines added to existing places.

The lines are written out here, not worked out from the code, so a changed template shows up as
a failing row. The command words come from the switch's own list; the lines that enter a place
and the value ranges were not typed on a switch (the features are off on it)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.aaa import AAA
from app.config import Settings
from app.eem import EEM
from app.interface_settings import INTERFACE_SETTINGS
from app.itd import ITD, parse_itd, parse_itd_config
from app.mpls import MPLS
from app.programmability import (
    PROGRAMMABILITY,
    SCOPES,
    openflow_instances,
    parse_programmability,
)
from app.protocols import Field, Scope, build_change, check_value
from app.protocols_fhrp import VRRPV3
from app.ptp import PTP
from app.system_settings import SYSTEM_SETTINGS, build_system_settings_change
from app.system_settings_features import FEATURE_FACILITIES, FEATURE_SETTINGS
from app.system_settings_modes import MODE_SCOPES, mode_instances
from app.telemetry import TELEMETRY, parse_telemetry_config, parse_telemetry_view
from app.vmtracker import VMTRACKER
from app.vpc import VPC
from app.vxlan import VXLAN
from tests.fake_switch import FakeSwitch
from tests.stage_d_helpers import csrf, enable, set_up, text

# ---- the places on the Switch-wide settings page ---------------------------------------------

IDENT = {
    "hsrp_anycast_group": {"number": "1", "family": "ipv4"},
    "evpn_multisite": {"site": "10"},
    "evpn_esi": {},
    "evpn_top": {},
    "evpn_evi": {"evi": "100"},
    "ngoam_connect": {"check": "7"},
    "dot1x_credential": {"name": "uplink"},
    "mdt_vrf": {"vrf": "lab"},
    "fabric_profile_map": {"map": "5"},
    "fabric_profile_map_global": {},
    "fabric_static_host": {},
    "vrrs_pathway": {"interface": "Vlan10", "pathway": "p1"},
    "kubernetes_server": {"address": "192.0.2.5", "port": "6443"},
}
ENTER = {
    "hsrp_anycast_group": ["hsrp anycast 1 ipv4"],
    "evpn_multisite": ["evpn multisite border-gateway 10"],
    "evpn_esi": ["evpn esi multihoming"],
    "evpn_top": ["evpn"],
    "evpn_evi": ["evpn", "evi 100"],
    "ngoam_connect": ["ngoam connect-check 7"],
    "dot1x_credential": ["dot1x credentials uplink"],
    "mdt_vrf": ["vrf context lab"],
    "fabric_profile_map": ["fabric database profile-map 5"],
    "fabric_profile_map_global": ["fabric database profile-map global"],
    "fabric_static_host": ["fabric database static-host"],
    "vrrs_pathway": ["interface Vlan10", "vrrs pathway p1"],
    "kubernetes_server": ["kubernetes server ip-address 192.0.2.5 port 6443"],
}
# (scope, setting, values typed, the line sent, the line that removes it)
MODE_LINES = [
    (
        "hsrp_anycast_group",
        "anycast_switch_id",
        {"switch_id": "100"},
        "switch-id 100",
        "no switch-id",
    ),
    (
        "evpn_multisite",
        "msite_delay_restore",
        {"seconds": "180"},
        "delay-restore time 180",
        "no delay-restore time",
    ),
    (
        "evpn_multisite",
        "msite_df_election",
        {"seconds": "3"},
        "df-election time 3",
        "no df-election time",
    ),
    (
        "evpn_multisite",
        "msite_split_horizon",
        {},
        "split-horizon per-site",
        "no split-horizon per-site",
    ),
    (
        "evpn_esi",
        "esi_delay_restore",
        {"seconds": "180"},
        "ethernet-segment delay-restore time 180",
        "no ethernet-segment delay-restore time",
    ),
    (
        "evpn_esi",
        "esi_vlan_consistency",
        {},
        "vlan-consistency-check",
        "no vlan-consistency-check",
    ),
    ("evpn_top", "evpn_evi", {"evi": "100"}, "evi 100", "no evi 100"),
    ("evpn_evi", "evi_rd_auto", {}, "rd auto", "no rd auto"),
    (
        "ngoam_connect",
        "connect_dest_ip",
        {"address": "192.0.2.9"},
        "dest ip 192.0.2.9",
        "no dest ip 192.0.2.9",
    ),
    ("ngoam_connect", "connect_dest_unknown", {}, "dest ip unknown", "no dest ip unknown"),
    (
        "ngoam_connect",
        "connect_dest_mac",
        {"mac": "0200.0000.0001"},
        "dest mac 0200.0000.0001",
        "no dest mac 0200.0000.0001",
    ),
    (
        "ngoam_connect",
        "connect_pad",
        {"pad": "0xab"},
        "data-pattern pad 0xab",
        "no data-pattern pad",
    ),
    (
        "dot1x_credential",
        "dot1x_anonymous_id",
        {"identity": "anon"},
        "anonymous-id anon",
        "no anonymous-id",
    ),
    ("mdt_vrf", "mdt_default", {"group": "232.1.1.1"}, "mdt default 232.1.1.1", "no mdt default"),
    (
        "mdt_vrf",
        "mdt_data",
        {"range": "232.2.0.0/24", "kbps": "10"},
        "mdt data 232.2.0.0/24 threshold 10",
        "no mdt data 232.2.0.0/24",
    ),
    (
        "mdt_vrf",
        "mdt_source",
        {"source": "loopback0"},
        "mdt source loopback0",
        "no mdt source",
    ),
    ("mdt_vrf", "mdt_mtu", {"mtu": "9000"}, "mdt mtu 9000", "no mdt mtu"),
    (
        "mdt_vrf",
        "mdt_asm_shared_tree",
        {},
        "mdt asm-use-shared-tree",
        "no mdt asm-use-shared-tree",
    ),
    (
        "mdt_vrf",
        "mdt_enforce_safi",
        {},
        "mdt enforce-bgp-mdt-safi",
        "no mdt enforce-bgp-mdt-safi",
    ),
    (
        "mdt_vrf",
        "mdt_hello",
        {"milliseconds": "30000"},
        "mdt pim hello-interval 30000",
        "no mdt pim hello-interval",
    ),
    ("mdt_vrf", "mdt_jp", {"seconds": "60"}, "mdt pim jp-interval 60", "no mdt pim jp-interval"),
    (
        "fabric_profile_map",
        "map_ethertag_id",
        {"encap": "dot1q", "id": "100", "how": "static", "profile": "defaultNetwork"},
        "ethernet-tag encapsulation dot1q 100 static defaultNetwork",
        "no ethernet-tag encapsulation dot1q 100",
    ),
    (
        "fabric_profile_map",
        "map_ethertag_default",
        {"encap": "vni", "how": "dynamic"},
        "ethernet-tag encapsulation vni default dynamic",
        "no ethernet-tag encapsulation vni default",
    ),
    (
        "fabric_profile_map",
        "map_vdp_id",
        {"encap": "vni", "id": "5000", "how": "dynamic"},
        "vdp vni 5000 dynamic",
        "no vdp vni 5000",
    ),
    (
        "fabric_profile_map",
        "map_vdp_default",
        {"encap": "dot1q", "how": "static", "profile": "p"},
        "vdp dot1q default static p",
        "no vdp dot1q default",
    ),
    (
        "fabric_profile_map",
        "map_dot1q_dynamic",
        {},
        "dot1q default dynamic",
        "no dot1q default dynamic",
    ),
    ("fabric_profile_map", "map_vni_dynamic", {}, "vni default dynamic", "no vni default dynamic"),
    (
        "fabric_profile_map_global",
        "map_ethertag_id",
        {"encap": "dot1q", "id": "100", "how": "dynamic"},
        "ethernet-tag encapsulation dot1q 100 dynamic",
        "no ethernet-tag encapsulation dot1q 100",
    ),
    (
        "fabric_profile_map_global",
        "map_ethertag_default",
        {"encap": "dot1q", "how": "static", "profile": "p"},
        "ethernet-tag encapsulation dot1q default static p",
        "no ethernet-tag encapsulation dot1q default",
    ),
    (
        "fabric_profile_map_global",
        "map_vdp_id",
        {"encap": "dot1q", "id": "10", "how": "dynamic"},
        "vdp dot1q 10 dynamic",
        "no vdp dot1q 10",
    ),
    (
        "fabric_profile_map_global",
        "map_vdp_default",
        {"encap": "vni", "how": "dynamic"},
        "vdp vni default dynamic",
        "no vdp vni default",
    ),
    (
        "fabric_profile_map_global",
        "map_dot1q_dynamic",
        {},
        "dot1q default dynamic",
        "no dot1q default dynamic",
    ),
    (
        "fabric_profile_map_global",
        "map_vni_dynamic",
        {},
        "vni default dynamic",
        "no vni default dynamic",
    ),
    (
        "fabric_profile_map_global",
        "map_vrf_default",
        {"how": "static", "profile": "vrfProfile"},
        "vrf default static vrfProfile",
        "no vrf default",
    ),
    (
        "fabric_profile_map_global",
        "map_vrf",
        {"vrf_name": "lab", "how": "dynamic"},
        "vrf lab dynamic",
        "no vrf lab",
    ),
    ("fabric_static_host", "static_host_vni", {"vni": "10010"}, "vni 10010", "no vni 10010"),
    (
        "vrrs_pathway",
        "vrrs_address",
        {"address": "192.0.2.5"},
        "address 192.0.2.5",
        "no address 192.0.2.5",
    ),
    (
        "vrrs_pathway",
        "vrrs_address6",
        {"address6": "2001:db8::5"},
        "address 2001:db8::5",
        "no address 2001:db8::5",
    ),
    (
        "vrrs_pathway",
        "vrrs_mac",
        {"mac": "0200.0000.0001"},
        "mac address 0200.0000.0001",
        "no mac address 0200.0000.0001",
    ),
    ("vrrs_pathway", "vrrs_mac_inherit", {}, "mac address inherit", "no mac address inherit"),
    (
        "vrrs_pathway",
        "vrrs_advert",
        {"seconds": "30"},
        "mac advert interval 30",
        "no mac advert interval",
    ),
    ("vrrs_pathway", "vrrs_description", {"text": "lead"}, "description lead", "no description"),
    ("vrrs_pathway", "vrrs_shutdown", {}, "shutdown", "no shutdown"),
    (
        "kubernetes_server",
        "kubernetes_watch",
        {"service": "web", "acl": "acl1"},
        "watch service web action apply-acl acl1",
        "no watch service web action apply-acl acl1",
    ),
]


def _change(scope: str, setting: str, action: str, values: dict[str, str]) -> list[str]:
    return list(build_system_settings_change(scope, setting, action, IDENT[scope], values).lines)


def test_the_places_are_on_the_page_and_every_setting_has_a_row() -> None:
    assert {s.key for s in MODE_SCOPES} <= {s.key for s in SYSTEM_SETTINGS.scopes}
    assert {s.key for s in MODE_SCOPES} == set(IDENT) == set(ENTER)
    assert {(scope.key, s.key) for scope in MODE_SCOPES for s in scope.settings} == {
        (scope, setting) for scope, setting, *_ in MODE_LINES
    }


@pytest.mark.parametrize(("scope", "setting", "values", "line", "undo"), MODE_LINES)
def test_a_place_line_is_sent_inside_its_place_and_removed(
    scope: str, setting: str, values: dict[str, str], line: str, undo: str
) -> None:
    assert _change(scope, setting, "set", values) == [*ENTER[scope], line]
    assert _change(scope, setting, "remove", values) == [*ENTER[scope], undo]


@pytest.mark.parametrize(("scope", "setting", "values", "line", "undo"), MODE_LINES)
def test_a_place_line_reads_back_from_the_configuration(
    scope: str, setting: str, values: dict[str, str], line: str, undo: str
) -> None:
    lines = [*ENTER[scope], line]
    config = lines[0] + "\n" + "".join(f"  {text}\n" for text in lines[1:])
    if scope == "evpn_evi":
        pytest.skip("an EVI's own lines sit two levels down; only its existence is read")
    if scope == "evpn_top":
        config = "evpn\n  evi 100\n"
    places = [p for p in mode_instances(config) if p.scope == scope]
    if scope == "vrrs_pathway":
        config = "interface Vlan10\n  vrrs pathway p1\n    mac address inherit\n"
        places = [p for p in mode_instances(config) if p.scope == scope]
        assert [p.ident for p in places] == [IDENT[scope]]
        return  # the lines of a pathway sit two levels down; only its existence is read
    assert len(places) == 1, config
    assert places[0].ident == IDENT[scope]
    assert setting in places[0].values, (line, sorted(places[0].values))


def test_evpn_instances_are_read_as_places() -> None:
    config = "evpn\n  evi 100\n  evi 200\n  vni 5000 l2\n"
    found = [p for p in mode_instances(config) if p.scope == "evpn_evi"]
    assert [p.ident for p in found] == [{"evi": "100"}, {"evi": "200"}]


def test_the_places_are_not_listed_when_the_configuration_is_not_read() -> None:
    assert mode_instances(None) == ()
    assert mode_instances("evpn esi multihoming\n") == ()  # nothing set


def test_an_anycast_group_is_read_with_its_family() -> None:
    config = "hsrp anycast 3 both\n  switch-id 55\n"
    (place,) = mode_instances(config)
    assert place.ident == {"number": "3", "family": "both"}
    assert place.values == {"anycast_switch_id": {"switch_id": "55"}}


def test_the_ranges_are_checked() -> None:
    for scope, setting, bad in (
        ("hsrp_anycast_group", "anycast_switch_id", {"switch_id": "0"}),
        ("evpn_multisite", "msite_df_election", {"seconds": "31"}),
        ("evpn_esi", "esi_delay_restore", {"seconds": "29"}),
        ("mdt_vrf", "mdt_mtu", {"mtu": "100"}),
        ("ngoam_connect", "connect_dest_ip", {"address": "not-an-address"}),
    ):
        with pytest.raises(ValueError):
            _change(scope, setting, "set", bad)


# ---- ITD -------------------------------------------------------------------------------------


def _itd(
    scope: str, setting: str, ident: dict[str, str], values: dict[str, str]
) -> tuple[str, ...]:
    return build_change(ITD, scope, setting, "set", ident, values).lines


def test_an_ipv6_node_is_typed_node_ipv6_with_its_standby() -> None:
    ident = {"group": "web", "address": "2001:db8::10"}
    assert build_change(ITD, "node6", "", "create", ident, {}).lines == (
        "itd device-group web",
        "node ipv6 2001:db8::10",
    )
    assert build_change(ITD, "node6", "", "delete", ident, {}).lines == (
        "itd device-group web",
        "no node ipv6 2001:db8::10",
    )
    assert _itd("node6", "standby", ident, {"standby": "2001:db8::20"}) == (
        "itd device-group web",
        "node ipv6 2001:db8::10",
        "standby ipv6 2001:db8::20",
    )
    with pytest.raises(ValueError):
        _itd("node6", "standby", ident, {"standby": "192.0.2.1"})
    with pytest.raises(ValueError):
        build_change(ITD, "node6", "", "create", {"group": "web", "address": "192.0.2.1"}, {})


def test_an_ipv4_node_still_takes_standby_ip() -> None:
    ident = {"group": "web", "address": "192.0.2.10"}
    assert _itd("node", "standby", ident, {"standby": "192.0.2.20"})[-1] == "standby ip 192.0.2.20"


def test_a_session_device_group_has_its_own_nodes_and_probes() -> None:
    ident = {"name": "web"}
    assert build_change(ITD, "session_group", "", "create", ident, {}).lines == (
        "itd session device-group web",
    )
    assert _itd("session_group", "node_ipv6", ident, {"address": "2001:db8::1"}) == (
        "itd session device-group web",
        "node ipv6 2001:db8::1",
    )
    assert _itd("session_group", "node_ip", ident, {"address": "192.0.2.1"})[-1] == (
        "node ip 192.0.2.1"
    )
    assert _itd("session_group", "probe_icmp", ident, {})[-1] == "probe icmp"


def test_a_service_takes_an_ipv6_access_list_and_a_port_group() -> None:
    ident = {"name": "svc"}
    assert _itd("service", "access_list6", ident, {"acl": "acl6"}) == (
        "itd svc",
        "access-list ipv6 acl6",
    )
    assert _itd("service", "port_group", ident, {"group": "pg1"})[-1] == "port-group pg1"


ITD_CONFIG = """\
itd device-group web
  node ip 192.0.2.10
    standby ip 192.0.2.11
  node ipv6 2001:db8::10
    standby ipv6 2001:db8::11
itd session device-group sess
  node ipv6 2001:db8::20
  probe icmp
itd svc
  device-group web
  access-list ipv6 acl6
  port-group pg1
"""


def test_the_itd_configuration_keeps_ipv4_and_ipv6_nodes_apart() -> None:
    parsed = parse_itd_config(ITD_CONFIG)
    assert list(parsed.nodes["web"]) == ["192.0.2.10"]
    assert list(parsed.nodes6["web"]) == ["2001:db8::10"]
    assert list(parsed.session_groups) == ["sess"]


def test_the_itd_page_shows_the_new_places_with_their_values() -> None:
    view = parse_itd({}, ITD_CONFIG)
    (node6,) = view.of("node6")
    assert node6.ident == {"group": "web", "address": "2001:db8::10"}
    assert node6.values["standby"] == {"standby": "2001:db8::11"}
    (node4,) = view.of("node")
    assert node4.values["standby"] == {"standby": "192.0.2.11"}
    (session,) = view.of("session_group")
    assert session.values["node_ipv6"] == {"address": "2001:db8::20"}
    assert "probe_icmp" in session.values
    (service,) = view.of("service")
    assert service.values["access_list6"] == {"acl": "acl6"}
    assert "access_list" not in service.values
    assert service.values["port_group"] == {"group": "pg1"}
    (group,) = view.of("group")
    assert dict(group.facts)["Nodes"] == "192.0.2.10, 2001:db8::10"


# ---- telemetry -------------------------------------------------------------------------------


def _telemetry(
    scope: str, setting: str, ident: dict[str, str], values: dict[str, str]
) -> list[str]:
    return list(build_change(TELEMETRY, scope, setting, "set", ident, values).lines)


def test_a_destination_group_can_chunk_its_messages() -> None:
    ident = {"group": "1"}
    assert _telemetry("destination", "use_chunking", ident, {"size": "1024"}) == [
        "telemetry",
        "destination-group 1",
        "use-chunking size 1024",
    ]
    assert _telemetry("destination", "use_chunking", ident, {})[-1] == "use-chunking"
    with pytest.raises(ValueError):
        _telemetry("destination", "use_chunking", ident, {"size": "63"})


def test_a_sensor_group_takes_the_native_paths() -> None:
    ident = {"group": "1"}
    assert _telemetry(
        "sensor",
        "native_path",
        ident,
        {"name": "interface", "alias": "intf", "depth": "2", "query": "q", "filter": "f"},
    )[-1] == ("path interface alias intf depth 2 query-condition q filter-condition f")
    assert _telemetry("sensor", "native_path", ident, {"name": "vxlan"})[-1] == "path vxlan"
    assert _telemetry("sensor", "native_resources", ident, {"depth": "1"})[-1] == (
        "path resources depth 1"
    )
    for word in ("adjacency", "mac", "mac-all", "rib"):
        assert _telemetry("sensor", "native_plain", ident, {"name": word})[-1] == f"path {word}"
    undo = build_change(TELEMETRY, "sensor", "native_path", "remove", ident, {"name": "vxlan"})
    assert undo.lines[-1] == "no path vxlan"


def test_telemetry_batches_dme_events_from_the_telemetry_block() -> None:
    change = build_change(TELEMETRY, "general", "batch_dme_events", "set", {}, {})
    assert change.lines == ("telemetry", "batch-dme-events")
    parsed = parse_telemetry_config("telemetry\n  batch-dme-events\n  destination-group 1\n")
    assert parsed.general == ["batch-dme-events"]
    assert list(parsed.destinations) == ["1"]
    view = parse_telemetry_view({}, {}, {}, "telemetry\n  batch-dme-events\n")
    assert view.of("general")[0].values == {"batch_dme_events": {}}
    view = parse_telemetry_view({}, {}, {}, "telemetry\n  destination-group 1\n")
    assert view.of("general") == []


# ---- OpenFlow --------------------------------------------------------------------------------


def _of(scope: str, setting: str, ident: dict[str, str], values: dict[str, str]) -> tuple[str, ...]:
    return build_change(PROGRAMMABILITY, scope, setting, "set", ident, values).lines


SWITCH = {"switch": "1", "pipeline": ""}
SUB = {"switch": "1", "sub": "2"}


def test_a_logical_switch_is_made_with_its_pipeline() -> None:
    make = build_change(
        PROGRAMMABILITY, "openflow_switch", "", "create", {"switch": "1", "pipeline": "201"}, {}
    )
    assert make.lines == ("openflow", "switch 1 pipeline 201")
    assert build_change(PROGRAMMABILITY, "openflow_switch", "", "create", SWITCH, {}).lines == (
        "openflow",
        "switch 1",
    )
    assert build_change(PROGRAMMABILITY, "openflow_switch", "", "delete", SWITCH, {}).lines == (
        "openflow",
        "no switch 1",
    )


@pytest.mark.parametrize(
    ("setting", "values", "line"),
    [
        (
            "controller",
            {"address": "192.0.2.10", "port": "6653", "vrf": "management", "security": "tls"},
            "controller ipv4 192.0.2.10 port 6653 vrf management security tls",
        ),
        (
            "controller",
            {"address": "192.0.2.10", "security": "none"},
            "controller ipv4 192.0.2.10 security none",
        ),
        ("datapath_id", {"id": "0x1a2b"}, "datapath-id 0x1a2b"),
        ("protocol_version", {"version": "negotiate"}, "protocol-version negotiate"),
        ("probe_interval", {"seconds": "5"}, "probe-interval 5"),
        ("max_backoff", {"seconds": "8"}, "max-backoff 8"),
        ("rate_limit", {"rate": "100", "burst": "50"}, "rate-limit packet_in 100 burst 50"),
        ("rate_limit", {"rate": "100"}, "rate-limit packet_in 100"),
        ("logging_flow_mod", {}, "logging flow-mod"),
        (
            "tls_trust_point",
            {"local": "tp1", "remote": "tp2"},
            "tls trust-point local tp1 remote tp2",
        ),
    ],
)
def test_a_logical_switch_and_its_sub_switch_take_these_lines(
    setting: str, values: dict[str, str], line: str
) -> None:
    assert _of("openflow_switch", setting, SWITCH, values) == ("openflow", "switch 1", line)
    assert _of("openflow_sub", setting, SUB, values) == (
        "openflow",
        "switch 1",
        "sub-switch 2",
        line,
    )


@pytest.mark.parametrize(
    ("setting", "values", "line"),
    [
        ("default_miss", {"action": "continue-controller"}, "default-miss continue-controller"),
        ("of_port", {"port": "Ethernet1/5"}, "of-port interface Ethernet1/5"),
        ("statistics_interval", {"seconds": "5"}, "statistics collection-interval 5"),
    ],
)
def test_only_a_logical_switch_has_these_lines(
    setting: str, values: dict[str, str], line: str
) -> None:
    assert _of("openflow_switch", setting, SWITCH, values)[-1] == line
    sub = next(s for s in SCOPES if s.key == "openflow_sub")
    assert sub.setting(setting) is None


def test_the_datapath_id_is_hexadecimal() -> None:
    for bad in ("1a2b", "0x", "0xzz", "0x" + "1" * 17):
        with pytest.raises(ValueError):
            _of("openflow_switch", "datapath_id", SWITCH, {"id": bad})


OPENFLOW_CONFIG = """\
openflow
  switch 1 pipeline 201
    controller ipv4 192.0.2.10 port 6653 security none
    default-miss drop
    sub-switch 2
      datapath-id 0xff
"""


def test_the_openflow_switches_are_read_from_the_configuration() -> None:
    found = openflow_instances(OPENFLOW_CONFIG)
    assert [(p.scope, p.ident) for p in found] == [
        ("openflow_switch", {"switch": "1", "pipeline": "201"}),
        ("openflow_sub", {"switch": "1", "sub": "2"}),
    ]
    assert set(found[0].values) == {"controller", "default_miss"}
    assert found[1].values == {"datapath_id": {"id": "0xff"}}
    assert openflow_instances("interface Ethernet1/1\n") == []


def test_the_openflow_places_show_while_openflow_is_on() -> None:
    on = parse_programmability({"openflow": True}, OPENFLOW_CONFIG)
    assert {p.scope for p in on.instances} == {"openflow", "openflow_switch", "openflow_sub"}
    off = parse_programmability({"openflow": False}, OPENFLOW_CONFIG)
    assert not [p for p in off.instances if p.scope.startswith("openflow_")]


def test_an_nxsdk_profile_and_the_other_new_lines_are_on_the_page() -> None:
    assert _of("nxsdk_profile", "profile_permit", {"name": "p"}, {}) == (
        "nxsdk profile p",
        "system modifications permit",
    )
    assert _of("nxsdk", "remote_port", {}, {"port": "1234"}) == ("nxsdk remote port 1234",)
    assert _of("grpc", "use_vrf", {}, {"vrf": "default"}) == ("grpc use-vrf default",)
    assert {s.key for s in SCOPES} >= {"openflow_switch", "openflow_sub", "nxsdk_profile"}


# ---- LDAP ------------------------------------------------------------------------------------


def _aaa(
    scope: str, setting: str, ident: dict[str, str], values: dict[str, str]
) -> tuple[str, ...]:
    return build_change(AAA, scope, setting, "set", ident, values).lines


def test_an_ldap_group_takes_the_sign_in_lines() -> None:
    ident = {"group": "dir"}
    head = ("aaa group server ldap dir",)
    assert _aaa("ldap_group", "auth_mechanism", ident, {}) == (*head, "auth-mechanism plain")
    assert _aaa("ldap_group", "bind_first", ident, {})[-1] == "authentication bind-first"
    assert _aaa("ldap_group", "bind_first", ident, {"basedn": "dc=example,dc=net"})[-1] == (
        "authentication bind-first append-with-basedn dc=example,dc=net"
    )
    assert _aaa("ldap_group", "compare", ident, {})[-1] == "authentication compare"
    assert _aaa("ldap_group", "compare", ident, {"attribute": "userPassword"})[-1] == (
        "authentication compare password-attribute userPassword"
    )


def test_an_ldap_search_map_looks_things_up() -> None:
    ident = {"map": "m1"}
    values = {"filter": "(cn=$userid)", "basedn": "dc=example,dc=net"}
    assert _aaa("ldap_map", "userprofile", ident, {**values, "attribute": "memberOf"}) == (
        "ldap search-map m1",
        "userprofile attribute-name memberOf search-filter (cn=$userid) base-DN dc=example,dc=net",
    )
    assert _aaa("ldap_map", "crllookup", ident, values)[-1] == (
        "crllookup search-filter (cn=$userid) base-DN dc=example,dc=net"
    )
    assert _aaa("ldap_map", "trustedcert", ident, {**values, "attribute": "cACert"})[-1] == (
        "trustedcert attribute-name cACert search-filter (cn=$userid) base-DN dc=example,dc=net"
    )
    for key, word in (
        ("certdn", "user-certdn-match"),
        ("pubkey", "user-pubkey-match"),
        ("switch_bind", "user-switch-bind"),
    ):
        assert _aaa("ldap_map", key, ident, values)[-1].startswith(f"{word} search-filter ")
    undo = build_change(AAA, "ldap_map", "crllookup", "remove", ident, {})
    assert undo.lines[-1] == "no crllookup"


def test_a_user_profile_lookup_needs_its_attribute() -> None:
    with pytest.raises(ValueError):
        _aaa("ldap_map", "userprofile", {"map": "m1"}, {"filter": "(a=b)", "basedn": "dc=x"})


# ---- lines added to places that existed --------------------------------------------------------


def test_the_ospf_vrf_lines() -> None:
    from app.protocols_ospf import OSPF

    ident = {"tag": "1", "vrf": "lab"}

    def line(setting: str, values: dict[str, str]) -> str:
        return build_change(OSPF, "vrf", setting, "set", ident, values).lines[-1]

    assert line("capability_vrf_lite", {"evpn": "evpn"}) == "capability vrf-lite evpn"
    assert line("domain_id", {"domain": "192.0.2.1"}) == "domain-id 192.0.2.1"
    assert line("domain_id_null", {"secondary": "secondary"}) == "domain-id null secondary"
    assert line("domain_id_type", {"id_type": "8005", "value": "0a"}) == (
        "domain-id type 8005 value 0a"
    )
    with pytest.raises(ValueError):
        line("domain_tag", {"tag_value": "4294967296"})


def test_the_vpc_vrrp_ptp_eem_vmtracker_mpls_and_vxlan_lines() -> None:
    def one(proto, scope, setting, ident, values, action="set"):  # type: ignore[no-untyped-def]
        return build_change(proto, scope, setting, action, ident, values).lines[-1]

    assert one(VPC, "domain", "dual_active_exclude", {"domain": "1"}, {"vlans": "10,20-30"}) == (
        "dual-active exclude interface-vlan 10,20-30"
    )
    v3 = {"interface": "Vlan10", "group": "1", "af": "ipv4"}
    assert one(VRRPV3, "group", "vrrpv2", v3, {}) == "vrrpv2"
    assert one(VRRPV3, "group", "vrrs_leader", v3, {"name": "lead"}) == "vrrs leader lead"
    assert one(PTP, "ptp_profile", "profile_mode", {"profile": "8275-1"}, {"mode": "hybrid"}) == (
        "mode hybrid"
    )
    assert one(EEM, "applet", "none", {"applet": "a"}, {"tag": "t"}) == "event none tag t"
    assert one(VMTRACKER, "connection", "allowed_remove", {"name": "vc"}, {"vlans": "10-20"}) == (
        "allowed-vlans remove 10-20"
    )
    assert one(MPLS, "sr", "srgb_cleanup", {}, {"seconds": "60"}) == "timers srgb cleanup 60"
    assert one(MPLS, "sr", "srgb_retry", {}, {"seconds": "30"}) == "timers srgb retry 30"
    vni = {"nve": "1", "vni": "10010"}
    assert one(VXLAN, "l2vni", "suppress_arp_disable", vni, {}) == "suppress-arp disable"
    assert one(VXLAN, "l2vni", "ingress_static", vni, {}) == "ingress-replication protocol static"
    assert one(VXLAN, "l2vni", "peer_vtep", vni, {"address": "192.0.2.21"}) == (
        "peer-vtep 192.0.2.21"
    )
    assert one(VXLAN, "l2vni", "multisite_ir", vni, {"optimized": "optimized"}) == (
        "multisite ingress-replication optimized"
    )
    assert one(VXLAN, "l2vni", "overwrite_vlan", vni, {"vlan": "10"}) == "overwrite-vlan 10"
    assert one(VXLAN, "l2vni", "spine_anycast_gateway", vni, {}) == "spine-anycast-gateway"
    af = {"vrf": "lab", "af": "ipv4"}
    assert one(VXLAN, "vrf_af", "import_map", af, {"map": "m"}) == "import map m"
    assert one(VXLAN, "vrf_af", "export_map", af, {"map": "m"}) == "export map m"
    assert one(VXLAN, "vrf_af", "import_default", af, {"map": "m", "vpn": "advertise-vpn"}) == (
        "import vrf default map m advertise-vpn"
    )
    assert one(VXLAN, "vrf_af", "export_default", af, {"map": "m"}) == ("export vrf default map m")


def test_the_telemetry_and_feature_lines_added_to_the_switch_wide_page() -> None:
    for facility in ("nbm", "vrrpv3", "mpls", "segment-routing", "nxsdk"):
        assert facility in FEATURE_FACILITIES
        lines = build_system_settings_change(
            "system", "log_level_feature", "set", {}, {"facility": facility, "level": "5"}
        ).lines
        assert lines[-1] == f"logging level {facility} 5"
    keys = {s.key for s in FEATURE_SETTINGS}
    assert {"mpls_propagate_ttl", "mpls_ttl_expiration"} <= keys
    line = build_system_settings_change(
        "system", "mpls_ttl_expiration", "set", {}, {"labels": "2"}
    ).lines[-1]
    assert line == "mpls ip ttl-expiration pop 2"


def test_the_evi_auto_line_is_on_the_vlan_place() -> None:
    lines = build_system_settings_change(
        "vlan_mode", "vlan_evi_auto", "set", {"vlan": "10"}, {}
    ).lines
    assert lines == ("vlan 10", "evi auto")


def test_the_interface_lines_for_fhrp_delay_and_vrrs() -> None:
    wanted = {
        "fhrp_delay_minimum": ("fhrp delay minimum {seconds}", "no fhrp delay minimum"),
        "fhrp_delay_reload": ("fhrp delay reload {seconds}", "no fhrp delay reload"),
    }
    found: dict[str, tuple[str, str | None]] = {}
    for scope in INTERFACE_SETTINGS.scopes:
        assert isinstance(scope, Scope)
        for setting in scope.settings:
            if setting.key in wanted:
                found[setting.key] = (setting.line, setting.no_line)
    for key, (line, undo) in wanted.items():
        assert found[key] == (line, undo), key
    seconds = next(
        f
        for scope in INTERFACE_SETTINGS.scopes
        for s in scope.settings
        if s.key == "fhrp_delay_minimum"
        for f in s.fields
    )
    assert isinstance(seconds, Field)
    assert check_value(seconds, "30") == "30"
    with pytest.raises(ValueError):
        check_value(seconds, "3601")


# ---- the pages -------------------------------------------------------------------------------


@pytest.fixture
def switch(logged_in: TestClient) -> FakeSwitch:
    return set_up(logged_in)


def test_the_switch_wide_page_shows_the_new_places(
    logged_in: TestClient, switch: FakeSwitch, settings: Settings
) -> None:
    enable(logged_in, settings, switch, "broad")
    page = text(logged_in.get("/system-settings").text)
    for heading in (
        "HSRP anycast group",
        "EVPN multisite border gateway",
        "EVPN Ethernet-segment multihoming",
        "EVPN instances (EVIs)",
        "NGOAM connectivity check",
        "802.1X sign-in profile (credentials)",
        "Multicast VPN (MDT) of a VRF",
    ):
        assert heading in page or heading.split(" (")[0] in page, heading


def test_a_new_place_line_goes_through_the_confirm_page_and_is_sent(
    logged_in: TestClient, switch: FakeSwitch, settings: Settings
) -> None:
    enable(logged_in, settings, switch, "broad")
    data = {
        "csrf": csrf(logged_in),
        "scope": "evpn_multisite",
        "id_site": "10",
        "setting": "msite_df_election",
        "action": "set",
        "v_seconds": "3",
    }
    asked = text(logged_in.post("/system-settings/change", data=data).text)
    assert "df-election time 3" in asked and "evpn multisite border-gateway 10" in asked
    sent = text(logged_in.post("/system-settings/change", data={**data, "confirm": "yes"}).text)
    assert "Not changed" not in sent
    assert any("df-election time 3" in " ".join(map(str, r)) for r in switch.requests)
    bad = {**data, "v_seconds": "99", "confirm": "yes"}
    assert "Not changed" in text(logged_in.post("/system-settings/change", data=bad).text)


def test_a_fabric_profile_line_names_its_profile_only_when_it_is_static() -> None:
    ident = IDENT["fabric_profile_map"]
    for bad in (
        {"encap": "dot1q", "id": "100", "how": "static", "profile": ""},
        {"encap": "dot1q", "id": "100", "how": "dynamic", "profile": "p"},
        {"encap": "dot1q", "id": "1", "how": "dynamic", "profile": ""},
        {"encap": "dot1q", "id": "4096", "how": "dynamic", "profile": ""},
        {"encap": "vni", "id": "16777215", "how": "dynamic", "profile": ""},
    ):
        with pytest.raises(ValueError):
            build_system_settings_change("fabric_profile_map", "map_ethertag_id", "set", ident, bad)
    with pytest.raises(ValueError):
        build_system_settings_change(
            "fabric_profile_map_global",
            "map_vrf_default",
            "set",
            {},
            {"how": "static", "profile": ""},
        )


def test_the_fabric_places_and_the_vrrs_pathway_are_read_from_the_configuration() -> None:
    config = (
        "fabric database profile-map 7\n  vni default dynamic\n"
        "fabric database profile-map global\n  vrf default dynamic\n"
        "fabric database static-host\n  vni 10010\n"
        "interface Vlan10\n  vrrs pathway p1\n"
        "interface Ethernet1/1\n  description x\n"
    )
    places = {p.scope: p for p in mode_instances(config)}
    assert places["fabric_profile_map"].ident == {"map": "7"}
    assert "map_vni_dynamic" in places["fabric_profile_map"].values
    assert "map_vrf_default" in places["fabric_profile_map_global"].values
    assert places["fabric_static_host"].values == {"static_host_vni": {"vni": "10010"}}
    assert places["vrrs_pathway"].ident == {"interface": "Vlan10", "pathway": "p1"}


def test_an_itd_port_group_is_made_and_read() -> None:
    ident = {"name": "pg1"}
    assert build_change(ITD, "port_group", "", "create", ident, {}).lines == ("itd port-group pg1",)
    assert build_change(ITD, "port_group", "", "delete", ident, {}).lines == (
        "no itd port-group pg1",
    )
    assert _itd("port_group", "port_group_interface", ident, {"ports": "Ethernet1/1-4"}) == (
        "itd port-group pg1",
        "interface Ethernet1/1-4",
    )
    view = parse_itd({}, "itd port-group pg1\n  interface Ethernet1/1-4\n")
    (group,) = view.of("port_group")
    assert group.ident == ident
    assert group.values == {"port_group_interface": {"ports": "Ethernet1/1-4"}}


def test_the_last_lines_of_stage_six() -> None:
    from app.protocols_fhrp import VRRP
    from app.protocols_igp import ISIS

    isis = {"interface": "Vlan10"}
    assert (
        build_change(ISIS, "interface", "bfd_disable", "set", isis, {}).lines[-1]
        == "isis bfd disable"
    )
    assert (
        build_change(ISIS, "interface", "hello_padding_always", "set", isis, {}).lines[-1]
        == "isis hello-padding always"
    )
    undo = build_change(ISIS, "interface", "hello_padding_always", "remove", isis, {})
    assert undo.lines[-1] == "no isis hello-padding always"
    group = {"interface": "Vlan10", "group": "1"}
    assert (
        build_change(VRRP, "group", "bfd", "set", group, {"peer": "192.0.2.2"}).lines[-1]
        == "vrrp bfd 192.0.2.2"
    )
    for key, line in (
        ("mfwd_mstatic", "ip mfwd mstatic register"),
        ("mfwd6_mstatic", "ipv6 mfwd mstatic register"),
    ):
        assert build_system_settings_change("system", key, "set", {}, {}).lines[-1] == line
    assert any(
        s.key == "rip_shutdown" and s.line == "rip shutdown"
        for scope in INTERFACE_SETTINGS.scopes
        for s in scope.settings
    )
    import gzip

    from app.show_commands import TROUBLESHOOT_FILE

    with gzip.open(TROUBLESHOOT_FILE, "rt", encoding="utf-8") as handle:
        forms = set(handle.read().split("\n"))
    assert "test imp client" in forms and "test imp delete pib" in forms
    assert len([f for f in forms if f.startswith("test imp ")]) == 8
