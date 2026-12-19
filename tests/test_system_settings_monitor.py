"""The monitoring commands of the Switch-wide settings page (#163): logging, NTP, SNMP, sFlow,
diagnostics, ICAM, the configuration archive, the VRF lines, port profiles and the packet-drop
profile; and the options the Call Home, EEM, Track, Monitor sessions and Flow analytics pages
gained for the same issue."""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from app.analytics import build_analytics_change, parse_analytics
from app.callhome import build_callhome_change
from app.config import Settings
from app.eem import EEM
from app.monitor import build_monitor_change
from app.protocols import Setting, blanks, build_change
from app.routes.system_settings import EVENT_MANAGER_NEEDS_STORED_LOGIN, system_settings_needs
from app.switch_connection import ROLE_BROAD, ROLE_STORED
from app.system_settings import (
    SYSTEM_SETTINGS,
    build_system_settings_change,
    parse_system_config,
    parse_system_settings,
    set_lines,
)
from app.system_settings_monitor import (
    EVENT_MANAGER_KEYS,
    MONITOR_SCOPES,
    MONITOR_SETTINGS,
    monitor_instances,
)
from app.track import TRACK, parse_track_config
from tests.fake_switch import FakeSwitch
from tests.stage_d_helpers import config_requests, csrf, enable, set_up, text

_SAMPLE = {
    "name": "n1",
    "text": "abc",
    "secret": "Secret1x",
    "host": "192.0.2.1",
    "ip": "192.0.2.1",
    "ipv4": "192.0.2.1",
    "domain": "example.net",
    "ifname": "Ethernet1/1",
    "flashfile": "policy.tcl",
    "usevrf": "management",
}


def _values(setting: Setting) -> dict[str, str]:
    values = {}
    for f in setting.fields:
        if f.kind == "choice":
            values[f.name] = f.choices[0]
        elif f.kind == "flag":
            values[f.name] = "yes"
        elif f.kind == "int":
            values[f.name] = str(f.minimum if f.minimum is not None else 1)
        else:
            values[f.name] = _SAMPLE[f.kind]
    return values


def _lines(scope: str, setting: str, action: str = "set", ident=None, **values: str) -> list[str]:
    return list(build_system_settings_change(scope, setting, action, ident or {}, values).lines)


# Settings whose line the switch prints differently from the template, or that the checks below
# need other values for.
_PICK = {
    "snmp_user": {
        "name": "u1",
        "group": "",
        "auth": "md5",
        "auth_password": "Secret1x",
        "priv": "",
        "priv_aes": "",
        "localized": "",
        "engine": "",
        "acl4": "",
        "acl6": "",
        "enforce": "",
    },
    "snmp_traps": {"trap_group": "link", "trap": ""},
    "icam_system": {"info": "", "warning": "", "critical": ""},
    "maximum_routes": {"limit": "1000"},
}


@pytest.mark.parametrize("setting", MONITOR_SETTINGS, ids=lambda s: s.key)
def test_every_setting_builds_and_can_be_removed_or_says_it_cannot(setting: Setting) -> None:
    values = {**_values(setting), **_PICK.get(setting.key, {})}
    (line,) = _lines("system", setting.key, **values)
    assert line and "{" not in line, line
    assert set(blanks(setting.line)) <= {f.name for f in setting.fields}
    if not setting.removable:
        with pytest.raises(ValueError, match="cannot be removed"):
            _lines("system", setting.key, "remove", **values)
        return
    (undo,) = _lines("system", setting.key, "remove", **values)
    assert undo.startswith("no ") != setting.line.startswith("no "), setting.key


@pytest.mark.parametrize("setting", MONITOR_SETTINGS, ids=lambda s: s.key)
def test_every_setting_reads_back_as_itself(setting: Setting) -> None:
    values = {**_values(setting), **_PICK.get(setting.key, {})}
    (line,) = _lines("system", setting.key, **values)
    found = [row[1] for row in set_lines(f"{line}\n")]
    if setting.config:
        assert found and setting.label in found, (line, found)
    parsed = parse_system_config(f"{line}\n")
    if setting.config:
        assert setting.key in parsed, line


def test_the_keys_are_unique() -> None:
    keys = [s.key for s in SYSTEM_SETTINGS.scopes[0].settings]
    assert len(keys) == len(set(keys))
    assert len({scope.key for scope in SYSTEM_SETTINGS.scopes}) == len(SYSTEM_SETTINGS.scopes)


def test_logging_lines() -> None:
    assert _lines("system", "log_level", facility="aaa", level="4") == ["logging level aaa 4"]
    assert _lines("system", "log_level", "remove", facility="aaa", level="4") == [
        "no logging level aaa"
    ]
    assert _lines("system", "log_level", facility="xmlma", level="7") == ["logging level xmlma 7"]
    with pytest.raises(ValueError, match="0 to 7"):
        _lines("system", "log_level", facility="aaa", level="8")
    with pytest.raises(ValueError, match="one of"):
        _lines("system", "log_level", facility="nonsense", level="1")
    assert _lines("system", "log_event_link", mode="default") == [
        "logging event link-status default"
    ]
    assert _lines("system", "log_history", level="5") == ["logging history 5"]
    assert _lines("system", "log_history_size", size="200") == ["logging history size 200"]
    assert _lines("system", "log_acl_entries", entries="8000") == [
        "logging ip access-list cache entries 8000"
    ]
    assert _lines("system", "log_module", level="") == ["logging module"]
    assert _lines("system", "log_module", level="3") == ["logging module 3"]
    assert _lines("system", "log_origin_ip", address="192.0.2.1") == [
        "logging origin-id ip 192.0.2.1"
    ]
    assert _lines("system", "log_origin_string", text="sw1") == ["logging origin-id string sw1"]
    assert _lines("system", "log_rfc5424") == ["logging rfc-strict 5424"]
    assert _lines("system", "log_commit") == ["logging commit"]


def test_every_logging_facility_the_switch_lists_is_offered() -> None:
    facilities = next(f for f in _setting("log_level").fields if f.name == "facility").choices
    assert len(facilities) == 121 and "all" in facilities and "xmlma" in facilities


def _setting(key: str) -> Setting:
    return next(s for s in MONITOR_SETTINGS if s.key == key)


def test_ntp_lines() -> None:
    assert _lines("system", "ntp_acl", kind="serve-only", acl="ntp-acl") == [
        "ntp access-group serve-only ntp-acl"
    ]
    assert _lines("system", "ntp_allow_control", rate="") == ["ntp allow control"]
    assert _lines("system", "ntp_allow_control", rate="10") == ["ntp allow control rate-limit 10"]
    assert _lines("system", "ntp_authenticate") == ["ntp authenticate"]
    assert _lines("system", "ntp_key", key="5", secret="k3y", form="7") == [
        "ntp authentication-key 5 md5 k3y 7"
    ]
    assert _lines("system", "ntp_key", key="5", secret="k3y", form="") == [
        "ntp authentication-key 5 md5 k3y"
    ]
    assert _lines("system", "ntp_trusted_key", key="5") == ["ntp trusted-key 5"]
    assert _lines("system", "ntp_master", stratum="") == ["ntp master"]
    assert _lines("system", "ntp_master", stratum="8") == ["ntp master 8"]
    assert _lines(
        "system",
        "ntp_peer",
        address="192.0.2.5",
        prefer="yes",
        key="3",
        vrf="management",
        minpoll="4",
        maxpoll="6",
    ) == ["ntp peer 192.0.2.5 prefer key 3 use-vrf management minpoll 4 maxpoll 6"]
    assert _lines("system", "ntp_peer", "remove", address="192.0.2.5") == ["no ntp peer 192.0.2.5"]
    assert _lines("system", "ntp_source_interface", interface="Vlan1") == [
        "ntp source-interface Vlan1"
    ]
    with pytest.raises(ValueError, match="1 to 65535"):
        _lines("system", "ntp_trusted_key", key="70000")


def test_snmp_lines() -> None:
    assert _lines("system", "snmp_packetsize", bytes="1500") == ["snmp-server packetsize 1500"]
    assert _lines("system", "snmp_packetsize", "remove", bytes="1500") == [
        "no snmp-server packetsize 1500"
    ]
    with pytest.raises(ValueError, match="484 to 17382"):
        _lines("system", "snmp_packetsize", bytes="100")
    assert _lines("system", "snmp_traps", trap_group="", trap="") == ["snmp-server enable traps"]
    assert _lines("system", "snmp_traps", trap_group="link", trap="") == [
        "snmp-server enable traps link"
    ]
    assert _lines("system", "snmp_traps", trap_group="link", trap="cieLinkDown") == [
        "snmp-server enable traps link cieLinkDown"
    ]
    with pytest.raises(ValueError, match="trap group"):
        _lines("system", "snmp_traps", trap_group="", trap="cieLinkDown")
    assert _lines("system", "snmp_source", kind="traps", interface="Vlan1") == [
        "snmp-server source-interface traps Vlan1"
    ]
    assert _lines("system", "snmp_tcp", auth="yes") == ["snmp-server tcp-session auth"]
    assert _lines("system", "snmp_tcp", auth="") == ["snmp-server tcp-session"]
    assert _lines(
        "system", "snmp_context", context="c1", instance="", vrf="management", topology=""
    ) == ["snmp-server context c1 vrf management"]
    assert _lines("system", "snmp_community_map", community="pub", context="c1") == [
        "snmp-server mib community-map pub context c1"
    ]
    assert _lines("system", "snmp_engine_id", engine="80:00:00:09:03:00") == [
        "snmp-server engineID local 80:00:00:09:03:00"
    ]


def _user(**values: str) -> list[str]:
    base = {
        "name": "u1",
        "group": "",
        "auth": "",
        "auth_password": "",
        "priv": "",
        "priv_aes": "",
        "localized": "",
        "engine": "",
        "acl4": "",
        "acl6": "",
        "enforce": "",
    }
    return _lines("system", "snmp_user", **{**base, **values})


def test_an_snmp_user_is_built_in_the_switchs_order_and_checked() -> None:
    assert _user(group="network-operator") == ["snmp-server user u1 network-operator"]
    assert _user(
        group="network-admin", auth="sha", auth_password="Secret1x", priv_aes="Priv1234"
    ) == ["snmp-server user u1 network-admin auth sha Secret1x priv aes-128 Priv1234"]
    assert _user(
        auth="md5", auth_password="Secret1x", priv="Priv1234", localized="localizedkey"
    ) == ["snmp-server user u1 auth md5 Secret1x priv Priv1234 localizedkey"]
    assert _user(acl4="v4", acl6="v6") == ["snmp-server user u1 use-ipv4acl v4 use-ipv6acl v6"]
    assert _user(enforce="yes") == ["snmp-server user u1 enforcePriv"]
    assert _lines("system", "snmp_user", "remove", name="u1") == ["no snmp-server user u1"]
    with pytest.raises(ValueError, match="once"):
        _user(auth="md5", auth_password="Secret1x", priv="a1234567", priv_aes="b1234567")
    with pytest.raises(ValueError, match="authentication"):
        _user(priv="Priv1234")
    with pytest.raises(ValueError, match="both or neither"):
        _user(auth="md5")
    with pytest.raises(ValueError, match="localized"):
        _user(localized="localizedkey")


def test_an_snmp_users_passwords_are_masked_in_the_confirm_labels() -> None:
    change = build_system_settings_change(
        "system",
        "snmp_user",
        "set",
        {},
        {
            "name": "u1",
            "group": "",
            "auth": "md5",
            "auth_password": "Secret1x",
            "priv": "Priv1234",
            "priv_aes": "",
            "localized": "",
            "engine": "",
            "acl4": "",
            "acl6": "",
            "enforce": "",
        },
    )
    assert "Secret1x" in change.lines[0] and "Priv1234" in change.lines[0]
    assert all("Secret1x" not in label and "Priv1234" not in label for label in change.labels)


def test_sflow_diagnostic_and_icam_lines() -> None:
    assert _lines("system", "sflow_poll", seconds="30") == ["sflow counter-poll-interval 30"]
    assert _lines("system", "sflow_extended") == ["sflow extended switch"]
    assert _lines("system", "sflow_datagram", bytes="1400") == ["sflow max-datagram-size 1400"]
    with pytest.raises(ValueError, match="64 to 256"):
        _lines("system", "sflow_sampled", bytes="512")
    assert _lines("system", "diag_bootup", level="minimal") == ["diagnostic bootup level minimal"]
    assert _lines("system", "diag_monitor", module="1", test="all") == [
        "diagnostic monitor module 1 test all"
    ]
    assert _lines(
        "system", "diag_interval", module="1", test="all", hour="0", minute="30", second="0"
    ) == ["diagnostic monitor interval module 1 test all hour 0 min 30 second 0"]
    assert _lines("system", "diag_syslog") == ["diagnostic monitor syslog"]
    assert _lines("system", "icam_interval", hours="2", history="168") == [
        "icam monitor interval 2 history 168"
    ]
    assert _lines("system", "icam_interval", "remove", hours="2", history="168") == [
        "no icam monitor interval"
    ]
    assert _lines("system", "icam_resource", resource="fib-tcam", module="1", inst="") == [
        "icam monitor resource fib-tcam module 1"
    ]
    with pytest.raises(ValueError, match="needs its module"):
        _lines("system", "icam_resource", resource="fib-tcam", module="", inst="0")
    assert _lines("system", "icam_system", info="", warning="", critical="") == [
        "icam monitor system"
    ]
    assert _lines("system", "icam_system", info="50", warning="70", critical="90") == [
        "icam monitor system threshold info 50 warning 70 critical 90"
    ]
    with pytest.raises(ValueError, match="all three"):
        _lines("system", "icam_system", info="50", warning="", critical="")
    assert _lines("system", "icam_scale", item="vxlan bgp-ir igmp-group", limit="500") == [
        "icam monitor scale vxlan bgp-ir igmp-group limit 500"
    ]
    items = next(f for f in _setting("icam_scale").fields if f.name == "item").choices
    assert len(items) == 80


def test_other_flat_lines() -> None:
    assert _lines("system", "archive") == ["archive"]
    assert _lines("system", "archive", "remove") == ["no archive"]
    assert _lines("system", "analytics_cluster", name="c1", vrf="", interface="Ethernet1/1") == [
        "analytics cluster c1 srcIf Ethernet1/1"
    ]
    assert _lines("system", "event_policy", file="policy.tcl") == [
        "event manager policy policy.tcl"
    ]
    assert _lines("system", "private_vlan_sync") == ["private-vlan synchronize"]


def test_the_places() -> None:
    assert {s.key for s in MONITOR_SCOPES} == {
        "archive",
        "vrf",
        "vrf_ipv4",
        "vrf_ipv6",
        "port_profile",
        "packet_drop",
    }
    assert _lines("archive", "archive_period", minutes="1440") == ["archive", "time-period 1440"]
    assert _lines("archive", "archive_write") == ["archive", "write-memory"]
    assert _lines("archive", "archive_now") == ["archive", "archive config"]
    assert _lines("vrf", "vrf_vpn_id", ident={"context": "blue"}, vpn="0000ff:1234") == [
        "vrf context blue",
        "vpn id 0000ff:1234",
    ]
    assert _lines("vrf", "vrf_permit", ident={"context": "blue"}, name="red") == [
        "vrf context blue",
        "permit vrf red",
    ]
    assert _lines("vrf", "auto_discard", ident={"context": "blue"}) == [
        "vrf context blue",
        "ip auto-discard",
    ]
    assert _lines("vrf", "domain_list", "remove", {"context": "blue"}, domain="example.net") == [
        "vrf context blue",
        "no ip domain-list example.net",
    ]
    assert _lines(
        "vrf_ipv4",
        "maximum_routes",
        ident={"context": "blue"},
        limit="1000",
        threshold="80",
        reinstall="70",
        warning="",
    ) == [
        "vrf context blue",
        "address-family ipv4 unicast",
        "maximum routes 1000 80 reinstall 70",
    ]
    assert _lines(
        "vrf_ipv6",
        "maximum_routes",
        ident={"context": "blue"},
        limit="9",
        threshold="",
        reinstall="",
        warning="yes",
    ) == ["vrf context blue", "address-family ipv6 unicast", "maximum routes 9 warning-only"]
    with pytest.raises(ValueError, match="warning only"):
        _lines(
            "vrf_ipv4",
            "maximum_routes",
            ident={"context": "blue"},
            limit="9",
            threshold="5",
            reinstall="",
            warning="yes",
        )
    with pytest.raises(ValueError, match="threshold"):
        _lines(
            "vrf_ipv4",
            "maximum_routes",
            ident={"context": "blue"},
            limit="9",
            threshold="",
            reinstall="5",
            warning="",
        )
    assert _lines(
        "port_profile", "profile_max_ports", ident={"name": "p1", "kind": "ethernet"}, ports="8"
    ) == [
        "port-profile type ethernet p1",
        "max-ports 8",
    ]
    assert _lines("port_profile", "profile_enabled", ident={"name": "p1", "kind": ""}) == [
        "port-profile p1",
        "state enabled",
    ]
    assert _lines("packet_drop", "drop_wred") == [
        "hardware profile packet-drop",
        "drop-trigger wred",
    ]
    assert _lines("packet_drop", "drop_sampling", pre="4", post="8") == [
        "hardware profile packet-drop",
        "sampling-rate pre-trigger 4 post-trigger 8",
    ]
    assert _lines("packet_drop", "drop_source_queue", interface="Ethernet1/1", group="3") == [
        "hardware profile packet-drop",
        "source unicast-queue interface Ethernet1/1 qos-group 3",
    ]


def test_the_places_are_read_back() -> None:
    config = (
        "archive\n"
        "  time-period 720\n"
        "  write-memory\n"
        "vrf context blue\n"
        "  vpn id 0000ff:1234\n"
        "  ip domain-list example.net\n"
        "  address-family ipv4 unicast\n"
        "    maximum routes 1000 80 reinstall 70\n"
        "vrf context management\n"
        "  ip route 0.0.0.0/0 10.1.1.254\n"
        "port-profile type ethernet p1\n"
        "  max-ports 8\n"
        "  state enabled\n"
        "port-profile p2\n"
        "  max-ports 2\n"
        "hardware profile packet-drop\n"
        "  drop-trigger wred\n"
        "interface Ethernet1/1\n"
        "  description x\n"
    )
    places = monitor_instances(config)
    by_scope = {(p.scope, tuple(sorted(p.ident.items()))): p for p in places}
    assert by_scope[("archive", ())].values == {
        "archive_period": {"minutes": "720"},
        "archive_write": {},
    }
    blue = by_scope[("vrf", (("context", "blue"),))]
    assert blue.values["vrf_vpn_id"] == {"vpn": "0000ff:1234"}
    assert blue.values["domain_list"] == {"domain": "example.net"}
    routes = by_scope[("vrf_ipv4", (("context", "blue"),))]
    assert routes.values["maximum_routes"] == {
        "limit": "1000",
        "threshold": "80",
        "reinstall": "70",
    }
    assert ("vrf_ipv6", (("context", "blue"),)) not in by_scope
    assert by_scope[("vrf", (("context", "management"),))].values == {}
    one = by_scope[("port_profile", (("kind", "ethernet"), ("name", "p1")))]
    assert one.values == {"profile_max_ports": {"ports": "8"}, "profile_enabled": {}}
    assert by_scope[("port_profile", (("name", "p2"),))].values["profile_max_ports"] == {
        "ports": "2"
    }
    assert by_scope[("packet_drop", ())].values == {"drop_wred": {}}
    assert monitor_instances(None) == () and monitor_instances("") == ()


def test_the_configuration_lines_are_listed_in_the_table_of_lines_set() -> None:
    config = (
        "logging level aaa 4\n"
        "ntp authenticate\n"
        "ntp peer 192.0.2.5 prefer key 3\n"
        "snmp-server packetsize 1500\n"
        "icam monitor interval 2 history 168\n"
    )
    view = parse_system_settings(config)
    rows = {line for _group, _label, line in view.tables[0].rows}
    assert {
        "logging level aaa 4",
        "ntp authenticate",
        "ntp peer 192.0.2.5 prefer key 3",
        "snmp-server packetsize 1500",
        "icam monitor interval 2 history 168",
    } <= rows
    system = view.instances[0].values
    assert system["log_level"] == {"facility": "aaa", "level": "4"}
    assert system["ntp_peer"] == {"address": "192.0.2.5", "prefer": "prefer", "key": "3"}


# ---- the other pages ------------------------------------------------------------------


def _ch(scope: str, setting: str, action: str = "set", ident=None, **values: str) -> list[str]:
    return list(build_callhome_change(scope, setting, action, ident or {}, values).lines)


def test_call_home_gains_alert_group_commands_smtp_and_plain_addresses() -> None:
    assert _ch(
        "callhome", "group_command", group="configuration", command="show running-config"
    ) == ["callhome", "alert-group configuration user-def-cmd show running-config"]
    assert _ch(
        "callhome",
        "group_command_index",
        group="license",
        index="2",
        command="show version",
    ) == ["callhome", "alert-group license index 2 user-def-cmd show version"]
    assert _ch(
        "callhome",
        "group_command_index",
        "remove",
        group="license",
        index="2",
        command="show version",
    ) == [
        "callhome",
        "no alert-group license index 2",
    ]
    assert _ch(
        "transport", "smtp_server", server="mail.example.net", port="", vrf="management"
    ) == [
        "callhome",
        "transport email smtp-server mail.example.net use-vrf management",
    ]
    assert _ch(
        "builtin_profile", "email_plain", ident={"profile": "CiscoTAC-1"}, email="a@example.net"
    ) == [
        "callhome",
        "destination-profile CiscoTAC-1 email-addr a@example.net",
    ]
    assert (
        _ch(
            "builtin_profile",
            "url_plain",
            ident={"profile": "full-txt-destination"},
            url="https://example.net/x",
        )[-1]
        == "destination-profile full-txt-destination http https://example.net/x"
    )
    assert _ch("email", "smtp_host", host="mail.example.net", port="2525") == [
        "email",
        "smtp-host mail.example.net smtp-port 2525",
    ]
    assert _ch("email", "smtp_port", "remove", port="25") == ["email", "no smtp-port"]


def _eem(setting: str, **values: str) -> str:
    change = build_change(EEM, "applet", setting, "set", {"applet": "a1", "policy": ""}, values)
    return change.lines[-1]


def test_eem_gains_event_options_and_events() -> None:
    assert (
        _eem("syslog", tag="t1", count="3", period="60", priority="errors", pattern="link down")
        == 'event syslog tag t1 occurs 3 period 60 priority errors pattern "link down"'
    )
    assert (
        _eem("syslog", tag="", count="", period="", priority="", pattern="x")
        == 'event syslog pattern "x"'
    )
    assert (
        _eem("counter", tag="t2", counter="c1", entry="5", op="gt", exit="", exit_op="")
        == "event counter tag t2 name c1 entry-val 5 entry-op gt"
    )
    assert _eem("module_number", tag="", status="online", module="1") == (
        "event module status online module 1"
    )
    assert (
        _eem("module_failure", tag="", failure="lc-failed", module="all", count="2", window="")
        == "event module-failure type lc-failed module all count 2"
    )
    assert _eem(
        "gold", module="all", test="PortLoopback", severity="major", testing="monitoring", count="3"
    ) == (
        "event gold module all test PortLoopback severity major testing-type monitoring "
        "consecutive-failure 3"
    )
    assert _eem("link_flap", count="10", window="") == "event internal-link-flap count 10"
    assert _eem("neighbor_discovery", tag="", interface="Ethernet1/1", change="add") == (
        "event neighbor-discovery interface Ethernet1/1 cdp add"
    )
    assert _eem("power_over_budget") == "event poweroverbudget"
    assert (
        _eem(
            "snmp",
            tag="",
            oid="1.3.6.1.2.1.2.2.1.8.1",
            get_type="exact",
            entry_op="eq",
            entry="2",
            exit_comb="",
            exit_op="",
            exit="",
            exit_time="",
            poll="30",
        )
        == "event snmp oid 1.3.6.1.2.1.2.2.1.8.1 get-type exact entry-op eq entry-val 2 "
        "poll-interval 30"
    )
    assert _eem("sysmgr_memory", module="", major="90", minor="80", clear="70") == (
        "event sysmgr memory major 90 minor 80 clear 70"
    )
    assert _eem("sysmgr_switchover", count="2", window="600") == (
        "event sysmgr switchover count 2 time 600"
    )
    assert _eem("temperature_where", module="1", sensor="3", level="major") == (
        "event temperature module 1 sensor 3 threshold major"
    )
    assert _eem("test", tag="", pattern="abc", count="", window="") == 'event test match "abc"'
    with pytest.raises(ValueError, match="module, the sensor"):
        _eem("temperature_where", module="", sensor="", level="major")
    with pytest.raises(ValueError, match="both or neither"):
        _eem(
            "snmp",
            tag="",
            oid="1.3",
            get_type="exact",
            entry_op="eq",
            entry="2",
            exit_comb="",
            exit_op="eq",
            exit="",
            exit_time="",
            poll="30",
        )


def _track(setting: str = "delay", **values: str) -> list[str]:
    change = build_change(
        TRACK,
        "interface",
        setting,
        "set",
        {"number": "1", "interface": "Ethernet1/1", "what": "line-protocol"},
        values,
    )
    return list(change.lines)


def test_a_tracked_objects_wait_can_be_in_milliseconds() -> None:
    base = {"up": "", "down": "", "up_ms": "", "down_ms": ""}
    assert _track(**{**base, "up_ms": "500"})[-1] == "delay up milliseconds 500"
    assert _track(**{**base, "up_ms": "500", "down": "10"})[-1] == (
        "delay up milliseconds 500 down 10"
    )
    assert _track(**{**base, "up": "5", "down_ms": "1000"})[-1] == (
        "delay up 5 down milliseconds 1000"
    )
    with pytest.raises(ValueError, match="seconds or in milliseconds"):
        _track(**{**base, "up": "5", "up_ms": "500"})
    with pytest.raises(ValueError, match="100 to 60000"):
        _track(**{**base, "up_ms": "50"})
    blocks = parse_track_config(
        "track 1 interface Ethernet1/1 line-protocol\n  delay up milliseconds 500 down 10\n"
    )
    from app.track import _values

    assert _values(blocks[0].lines)["delay"] == {"up": "", "down": "10", "up_ms": "500"}


def _mon(scope: str, setting: str, action: str = "set", ident=None, **values: str) -> list[str]:
    return list(
        build_monitor_change(scope, setting, action, ident or {"session": "1"}, values).lines
    )


def test_monitor_sessions_gain_filters_drops_vsan_header_and_marker() -> None:
    assert _mon("span", "filter_acl", acl="web", sharing="yes")[-1] == (
        "filter access-group web allow-sharing"
    )
    assert (
        _mon("span", "filter_acl6", acl="web6", sharing="")[-1] == "filter ipv6 access-group web6"
    )
    assert (
        _mon(
            "span",
            "filter_ip",
            source="192.0.2.0",
            source_mask="255.255.255.0",
            destination="198.51.100.0",
            destination_mask="255.255.255.0",
        )[-1]
        == "filter ip 192.0.2.0 255.255.255.0 198.51.100.0 255.255.255.0"
    )
    assert _mon("span", "filter_tx_control")[-1] == "filter tx control-packets"
    assert _mon("span", "rate_limit_auto")[-1] == "rate-limit auto"
    assert _mon("span", "source_drops", low="yes")[-1] == "source forward-drops rx priority-low"
    assert _mon("span", "source_vsan", vsans="10,20-22", direction="both")[-1] == (
        "source vsan 10,20-22 both"
    )
    assert (
        _mon("erspan", "header_type", version="3", rfc="yes")[-1] == "header-type 3 rfc-compliant"
    )
    with pytest.raises(ValueError, match="type 3"):
        _mon("erspan", "header_type", version="2", rfc="yes")
    assert _mon("erspan", "marker_packet", seconds="", milliseconds="500")[-1] == (
        "marker-packet milliseconds 500"
    )
    assert _mon("erspan", "marker_packet", seconds="", milliseconds="")[-1] == "marker-packet"
    with pytest.raises(ValueError, match="not both"):
        _mon("erspan", "marker_packet", seconds="2", milliseconds="500")
    assert _mon("origin", "granularity", ident={}, granularity="100_us") == [
        "monitor erspan granularity 100_us"
    ]
    with pytest.raises(ValueError):
        _mon("span", "header_type", version="2", rfc="")  # an ERSPAN-only line


def _flow(scope: str, setting: str, ident=None, **values: str) -> list[str]:
    return list(
        build_analytics_change(scope, setting, "set", ident or {"name": "e1"}, values).lines
    )


def test_flow_analytics_gains_record_counters_and_event_captures() -> None:
    assert _flow("record", "count_packets", long="long")[-1] == "collect counter packets long"
    assert _flow("record", "count_packets", long="")[-1] == "collect counter packets"
    assert _flow("record", "tcp_flags")[-1] == "collect transport tcp flags"
    assert _flow("event_drops", "capture_acl") == [
        "flow event e1",
        "group drop-events",
        "capture acl-drops",
    ]
    assert _flow("event_latency", "capture_latency", limit="500", unit="micro-sec") == [
        "flow event e1",
        "group latency-events",
        "capture latency exceeding-threshold 500 micro-sec",
    ]
    view = parse_analytics(
        "flow record r1\n  collect counter packets long\n  collect transport tcp flags\n"
        "flow event e1\n  group drop-events\n    capture acl-drops\n"
        "  group latency-events\n    capture latency exceeding-threshold 20 milli-sec\n"
    )
    shown = {i.scope: i.values for i in view.instances}
    assert shown["record"]["count_packets"] == {"long": "long"}
    assert shown["record"]["tcp_flags"] == {}
    assert shown["event_drops"] == {"capture_acl": {}}
    assert shown["event_latency"] == {"capture_latency": {"limit": "20", "unit": "milli-sec"}}
    assert "capture_acl" not in shown["event"]


# ---- the page, against the fake switch ---------------------------------------------------


@pytest.fixture
def switch(logged_in: TestClient) -> FakeSwitch:
    return set_up(logged_in)


def _change(client: TestClient, confirm: bool = True, **fields: str):
    data = {"csrf": csrf(client), "scope": "system", **fields}
    if confirm:
        data["confirm"] = "yes"
    return client.post("/system-settings/change", data=data)


def test_a_monitoring_line_is_sent_with_the_broad_role(
    logged_in: TestClient, switch: FakeSwitch, settings: Settings
) -> None:
    enable(logged_in, settings, switch, "broad")
    asked = _change(
        logged_in, confirm=False, setting="snmp_packetsize", action="set", v_bytes="1500"
    )
    assert asked.status_code == 200 and "snmp-server packetsize 1500" in text(asked.text)
    assert config_requests(switch) == []
    done = _change(logged_in, setting="snmp_packetsize", action="set", v_bytes="1500")
    assert done.status_code == 200, text(done.text)
    assert switch.sys_lines == ["snmp-server packetsize 1500"]
    shown = text(logged_in.get("/system-settings").text)
    assert "snmp-server packetsize 1500" in shown
    bad = _change(logged_in, setting="snmp_packetsize", action="set", v_bytes="9")
    assert bad.status_code == 400 and "484 to 17382" in text(bad.text)


def test_a_logging_level_is_kept_per_facility(
    logged_in: TestClient, switch: FakeSwitch, settings: Settings
) -> None:
    enable(logged_in, settings, switch, "broad")
    done = _change(logged_in, setting="log_level", action="set", v_facility="aaa", v_level="4")
    assert done.status_code == 200, text(done.text)
    assert switch.sys_lines == ["logging level aaa 4"]
    assert "Logging level of a facility" in text(logged_in.get("/system-settings").text)


def test_an_event_manager_line_asks_for_the_admin_login(
    logged_in: TestClient, switch: FakeSwitch, settings: Settings
) -> None:
    assert EVENT_MANAGER_KEYS == {"event_policy"}
    enable(logged_in, settings, switch, "broad")
    asked = _change(logged_in, setting="event_policy", action="set", v_file="policy.tcl")
    shown = text(asked.text)
    assert asked.status_code == 200 and "event manager" in shown
    assert "Switch admin password" in shown
    assert config_requests(switch) == []
    enable(logged_in, settings, switch, "stored")
    done = _change(logged_in, setting="event_policy", action="set", v_file="policy.tcl")
    assert done.status_code == 200, text(done.text)
    assert "event manager policy policy.tcl" in switch.sys_lines


def test_the_stored_login_check_names_only_event_manager_lines() -> None:
    class Connection:
        role_mode = ROLE_BROAD

    assert system_settings_needs(Connection(), "system", "event_policy") == (
        EVENT_MANAGER_NEEDS_STORED_LOGIN
    )
    assert system_settings_needs(Connection(), "system", "ntp_authenticate") == ""
    Connection.role_mode = ROLE_STORED
    assert system_settings_needs(Connection(), "system", "event_policy") == ""


def test_the_page_shows_the_new_groups_and_places(
    logged_in: TestClient, switch: FakeSwitch, settings: Settings
) -> None:
    enable(logged_in, settings, switch, "broad")
    shown = text(logged_in.get("/system-settings").text)
    for expected in (
        "Logging",
        "NTP",
        "SNMP",
        "sFlow",
        "Diagnostics and ICAM",
        "Other monitoring",
        "Configuration archive",
        "VRF settings",
        "Packet-drop profile",
        "Port profile",
    ):
        assert expected in shown, expected
    assert re.search(r"HTTP/1\.1 500", shown) is None
