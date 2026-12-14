"""Switch-wide lines of features that are off on the probe switch (#174): every flat setting
builds its line, removes it and is read back as itself."""

from __future__ import annotations

import pytest

from app.protocols import Setting
from app.system_settings import SYSTEM_SETTINGS, build_system_settings_change, parse_system_config
from app.system_settings_features import FEATURE_SETTINGS

SAMPLE = {
    "name": "n1",
    "secret": "Secret1",
    "email": "noc@example.net",
    "host": "mail.example.net",
    "ifname": "Vlan10",
    "numlist": "67",
    "uri": "bootflash:vtp.dat",
    "anymac": "0200.0000.0001",
    "decimal": "5",
    "ip": "192.0.2.1",
    "ipv4": "192.0.2.1",
    "ipv6": "2001:db8::1",
}
# Values a setting needs besides the first choice or the lowest number.
OVERRIDES = {
    "log_level_feature": {"facility": "bgp", "level": "3"},
    "scheduler_aaa_username": {"username": "jobs", "password": "Secret1", "kind": ""},
}


def _values(setting: Setting) -> dict[str, str]:
    values: dict[str, str] = {}
    for f in setting.fields:
        if f.kind == "choice":
            values[f.name] = f.choices[0]
        elif f.kind == "int":
            values[f.name] = str(f.minimum if f.minimum is not None else 1)
        else:
            values[f.name] = SAMPLE[f.kind]
        if f.optional and f.name not in OVERRIDES.get(setting.key, {}):
            values[f.name] = ""
    return {**values, **OVERRIDES.get(setting.key, {})}


def _change(setting: Setting, action: str = "set"):
    return build_system_settings_change("system", setting.key, action, {}, _values(setting))


def test_the_keys_are_unique_and_on_the_page() -> None:
    keys = [s.key for s in FEATURE_SETTINGS]
    assert len(keys) == len(set(keys))
    page = {s.key for scope in SYSTEM_SETTINGS.scopes for s in scope.settings}
    assert set(keys) <= page


@pytest.mark.parametrize("setting", FEATURE_SETTINGS, ids=lambda s: s.key)
def test_every_flat_line_builds_removes_and_reads_back(setting: Setting) -> None:
    line = _change(setting).lines[-1]
    assert line and "{" not in line and "[" not in line, line
    if setting.removable:
        assert _change(setting, "remove").lines[-1].startswith("no "), setting.key
    else:
        with pytest.raises(ValueError, match="cannot be removed"):
            _change(setting, "remove")
    if not setting.config:
        return  # a command, not a configuration line: the running configuration never shows it
    assert setting.key in parse_system_config(line + "\n"), line


# ---- IP SLA entry lines of #174 --------------------------------------------------------------


def _sla(setting: str, action: str = "set", **values: str) -> tuple[str, ...]:
    from app.ip_sla import IP_SLA
    from app.protocols import build_change

    return build_change(IP_SLA, "entry", setting, action, {"entry": "10"}, values).lines


@pytest.mark.parametrize(
    ("setting", "values", "line"),
    [
        ("traffic_class", {"value": "8"}, "traffic-class 8"),
        ("dest_ipaddr", {"address": "192.0.2.1"}, "dest-ipaddr 192.0.2.1"),
        (
            "clock_tolerance",
            {"kind": "percent", "value": "50"},
            "clock-tolerance ntp oneway percent 50",
        ),
        ("precision", {"unit": "microseconds"}, "precision microseconds"),
        ("packet_priority", {"priority": "high"}, "operation-packet-priority high"),
        ("default_line", {"what": "history enhanced"}, "default history enhanced"),
    ],
)
def test_ip_sla_lines(setting: str, values: dict[str, str], line: str) -> None:
    assert _sla(setting, **values) == ("ip sla 10", line)


def test_ip_sla_default_lines_cannot_be_removed_and_the_tolerance_is_checked() -> None:
    with pytest.raises(ValueError, match="cannot be removed"):
        _sla("default_line", "remove", what="frequency")
    with pytest.raises(ValueError, match="0 to 100"):
        _sla("clock_tolerance", kind="percent", value="500")
    assert _sla("traffic_class", "remove", value="8")[-1] == "no traffic-class"


# ---- vPC domain lines of #174 -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("setting", "values", "line"),
    [
        ("delay_peer_link", {"seconds": "30"}, "delay peer-link 30"),
        ("fabricpath_multicast", {}, "fabricpath multicast load-balance"),
        ("fabricpath_switch_id", {"switch_id": "10"}, "fabricpath switch-id 10"),
        ("graceful_consistency", {}, "graceful consistency-check"),
        ("peer_router_syslog", {"seconds": ""}, "layer3 peer-router syslog"),
        ("peer_router_syslog", {"seconds": "60"}, "layer3 peer-router syslog interval 60"),
        ("bpdu_source", {}, "mac-address bpdu source version 2"),
        ("port_channel_limit", {}, "port-channel limit"),
        (
            "virtual_peer_link",
            {"destination": "192.0.2.2", "source": "192.0.2.1", "dscp": "46"},
            "virtual peer-link destination 192.0.2.2 source 192.0.2.1 dscp 46",
        ),
    ],
)
def test_vpc_domain_lines(setting: str, values: dict[str, str], line: str) -> None:
    from app.vpc import build_vpc_change

    change = build_vpc_change("domain", setting, "set", {"domain": "10"}, values)
    assert change.lines == ("vpc domain 10", line)
    removed = build_vpc_change("domain", setting, "remove", {"domain": "10"}, values)
    assert removed.lines[-1].startswith("no ")


def test_tacacs_server_lines_need_the_stored_admin_login():
    from app.routes.system_settings import SIGN_IN_NEEDS_STORED_LOGIN, system_settings_needs
    from app.system_settings_features import TACACS_KEYS

    class Conn:
        def __init__(self, mode):
            self.role_mode = mode

    assert "tacacs_directed_request" in TACACS_KEYS
    assert "tacacs_source" not in TACACS_KEYS
    for key in TACACS_KEYS:
        assert system_settings_needs(Conn("broad"), "system", key) == SIGN_IN_NEEDS_STORED_LOGIN
        assert system_settings_needs(Conn("stored"), "system", key) == ""
