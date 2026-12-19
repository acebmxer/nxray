"""The switch-wide commands added to the Switch-wide settings page (#161): every setting
sends a line the page reads back as the same setting, the lines of the main groups, the
new field kinds, the boot lines' need for the stored admin login, the interface lists
(#177) and the table of lines set; and the PFC watchdog timers on the PFC page."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.pfc import build_pfc_change
from app.protocols import Field, Setting, blanks, check_value, render, setting_pattern
from app.system_settings import (
    SYSTEM_SETTINGS,
    build_system_settings_change,
    parse_system_config,
    parse_system_settings,
    set_lines,
)
from app.system_settings_more import BOOT_KEYS, SETTINGS
from tests.fake_switch import ADMIN_PASSWORD, FakeSwitch
from tests.stage_d_helpers import config_requests, csrf, enable, set_up, text


def _lines(setting: str, action: str = "set", **values: str) -> list[str]:
    return list(build_system_settings_change("system", setting, action, {}, values).lines)


# A value each field kind takes, for the round trip below.
_SAMPLE = {
    "int": None,  # the field's minimum, or 1
    "name": "n1",
    "text": "abc",
    "ipv4": "192.0.2.1",
    "ipv6": "2001:db8::1",
    "prefix4": "192.0.2.0/24",
    "group4": "232.1.1.0/24",
    "group6": "ff3e::/32",
    "mac": "0200.0000.0001",
    "anymac": "0100.5e00.0001",
    "ifname": "Ethernet1/1",
    "port": "Ethernet1/1",
    "vlans": "10",
    "numlist": "1",
    "domain": "example.net",
    "usevrf": "management",
    "flashfile": "nxos.bin",
    "decimal": "12.5",
    "hexnum": "0x1f",
    "uri": "bootflash:cores",
}
# Text the switch checks further than its kind: a value each one's check takes.
_TEXT = {
    ("community_standard", "communities"): "65001:10 no-export",
    ("hw_profile_module", "module"): "all",
    ("eoq_stats", "qos_group"): "all",
    ("buffer_peak_monitor", "classes"): "none",
    ("reflect_interface", "source"): "all",
    ("binding_lifetime", "time"): "infinite",
    ("fabricpath_learning", "groups"): "1-4 5-8",
    ("portmode", "mode"): "48x25g+4x100g",
}


def _values(setting: Setting) -> dict[str, str]:
    values = {}
    for f in setting.fields:
        if f.kind in ("choice", "flag"):
            values[f.name] = f.choices[0] if f.kind == "choice" else "yes"
        elif (setting.key, f.name) in _TEXT:
            values[f.name] = _TEXT[(setting.key, f.name)]
        elif f.kind == "int":
            values[f.name] = str(f.minimum if f.minimum is not None else 1)
        else:
            values[f.name] = _SAMPLE[f.kind]
    if setting.key == "stp_bridge_domain_value":
        values["value"] = "4096"
    return values


@pytest.mark.parametrize("setting", [s for s in SETTINGS if s.settable], ids=lambda s: s.key)
def test_every_setting_reads_back_as_itself(setting: Setting) -> None:
    values = _values(setting)
    (line,) = _lines(setting.key, **values)
    rows = set_lines(f"{line}\n")
    if not setting.config:
        assert rows == ()  # it changes nothing, so there is nothing to read back
        return
    assert [row[1] for row in rows] == [setting.label], line
    sent = blanks(setting.line)
    checked = {f.name: check_value(f, values[f.name]) for f in setting.fields if f.name in sent}
    read = parse_system_config(f"{line}\n")[setting.key]
    assert {k: v.lower() for k, v in read.items()} == {
        k: v.lower() for k, v in checked.items() if v
    }


def test_every_setting_can_be_removed_or_says_it_cannot() -> None:
    for setting in SETTINGS:
        if not setting.removable:
            with pytest.raises(ValueError, match="cannot be removed"):
                _lines(setting.key, "remove", **_values(setting))
            continue
        (line,) = _lines(setting.key, "remove", **_values(setting))
        assert line.startswith("no ") != setting.line.startswith("no "), setting.key


def test_the_keys_are_unique_and_boot_is_its_own_group() -> None:
    keys = [s.key for s in SYSTEM_SETTINGS.scopes[0].settings]
    assert len(keys) == len(set(keys))
    assert BOOT_KEYS == {s.key for s in SETTINGS if s.group == "Boot"}


def test_lldp_and_cdp_lines() -> None:
    assert _lines("lldp_timer", seconds="10") == ["lldp timer 10"]
    assert _lines("lldp_timer", "remove", seconds="10") == ["no lldp timer 10"]
    assert _lines("lldp_tlv_off", tlv="port-vlan") == ["no lldp tlv-select port-vlan"]
    assert _lines("lldp_tlv_off", "remove", tlv="port-vlan") == ["lldp tlv-select port-vlan"]
    assert _lines("cdp_device_id", format="serial-number") == ["cdp format device-id serial-number"]
    with pytest.raises(ValueError, match="5 to 254"):
        _lines("cdp_timer", seconds="4")


def test_port_channel_lines() -> None:
    assert _lines(
        "pc_load_balance", direction="src-dst", fields="ip-l4port", rotate="3", symmetric="y"
    ) == ["port-channel load-balance src-dst ip-l4port rotate 3 symmetric"]
    assert _lines("pc_load_balance", "remove") == ["no port-channel load-balance"]
    assert _lines("lacp_system_mac", mac="0200.0000.0001", role="primary") == [
        "lacp system-mac 0200.0000.0001 role primary"
    ]


def test_boot_and_event_history_lines() -> None:
    assert _lines("boot_nxos", image="nxos.9.3.16.bin") == ["boot nxos bootflash:nxos.9.3.16.bin"]
    assert _lines("boot_nxos", "remove", image="x.bin") == ["no boot nxos"]
    assert _lines("eh_arp", buffer="packet", size="large") == [
        "ip arp event-history packet size large"
    ]
    assert _lines("eh_ip_routing_bytes", buffer="cli", bytes="4096") == [
        "ip routing event-history cli size 4096"
    ]
    with pytest.raises(ValueError, match="Buffer is one of"):
        _lines("eh_arp", buffer="nope", size="large")


def test_toggle_families_send_the_word_picked() -> None:
    assert _lines("ip_verify", option="address class-e") == ["hardware ip verify address class-e"]
    assert _lines("ip_verify", "remove", option="checksum") == ["no hardware ip verify checksum"]
    assert _lines("routing_template", template="template-l2-heavy") == [
        "system routing template-l2-heavy"
    ]
    assert _lines("hardware_rate_limit", limiter="layer-3 glean", pps="100") == [
        "hardware rate-limiter layer-3 glean 100"
    ]


@pytest.mark.parametrize(
    ("setting", "values", "message"),
    [
        ("community_standard", {"name": "c", "communities": "65001:70000"}, "aa:nn"),
        ("community_standard", {"name": "c", "communities": "nope"}, "aa:nn"),
        ("hw_profile_module", {"feature": "vxlan", "module": "x"}, "all or a number"),
        ("binding_lifetime", {"lifetime": "stale-lifetime", "time": "0"}, "infinite or"),
        ("fabricpath_learning", {"module": "1", "groups": "1-4 1-4"}, "each once"),
        (
            "stp_bridge_domain_value",
            {"domains": "5", "param": "hello-time", "value": "20"},
            "1 to 10",
        ),
        (
            "default_pause_congestion",
            {"kind": "pause", "timeout": "900", "mode": "edge"},
            "100 to 500",
        ),
        ("evpn_storm", {"kind": "unicast", "level": "101"}, "from 0 to 100"),
        ("system_trace", {"mask": "1f"}, "0x"),
        ("cores", {"uri": "http://x/y"}, "bootflash:cores"),
        ("ip_host", {"name": "h", "address": "192.0.2.1 ; reload"}, "cannot contain"),
    ],
)
def test_values_the_switch_would_refuse_are_refused_first(
    setting: str, values: dict[str, str], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        _lines(setting, **values)


def test_the_new_field_kinds() -> None:
    assert check_value(Field("m", "M", "anymac"), "0100.5E00.0001") == "0100.5e00.0001"
    assert check_value(Field("d", "D", "decimal", minimum=0, maximum=100), "99.25") == "99.25"
    assert check_value(Field("h", "H", "hexnum"), "0X1F") == "0x1f"
    assert check_value(Field("u", "U", "uri"), "tftp://192.0.2.9/cores") == "tftp://192.0.2.9/cores"
    for kind, bad in (("decimal", "1.234"), ("hexnum", "0x123456789"), ("uri", "cores")):
        with pytest.raises(ValueError):
            check_value(Field("x", "X", kind, minimum=0, maximum=100), bad)


def test_a_pattern_is_built_from_the_template() -> None:
    setting = Setting(
        "s",
        "S",
        "lldp tlv-select {tlv}[ {v}] x {n} {rest}",
        (
            Field("tlv", "T", "choice", choices=("a", "a b")),
            Field("v", "V", "flag", choices=("v4",)),
            Field("n", "N", "int"),
            Field("rest", "R", "text"),
        ),
    )
    match = setting_pattern(setting).fullmatch("lldp tlv-select a b v4 x 12 two words")
    assert match is not None
    assert match.groupdict() == {"tlv": "a b", "v": "v4", "n": "12", "rest": "two words"}
    assert setting_pattern(setting).fullmatch("lldp tlv-select a x nope rest") is None
    assert render(setting.line, {"tlv": "a", "v": "", "n": "1", "rest": "r"}) == (
        "lldp tlv-select a x 1 r"
    )


def test_lines_set_and_turned_off_are_read_and_listed() -> None:
    config = (
        "hostname cisco-25gb\n"
        "lldp timer 10\n"
        "no lldp tlv-select port-vlan\n"
        "no cdp advertise v2\n"
        "ip host a 192.0.2.1\n"
        "ip host b 192.0.2.2\n"
        "ip tcp mss 1400\n"
        "interface Ethernet1/1\n"
        "  lldp transmit\n"
    )
    values = parse_system_config(config)
    assert values["lldp_timer"] == {"seconds": "10"}
    assert values["lldp_tlv_off"] == {"tlv": "port-vlan"}
    assert values["ip_host"] == {"name": "b", "address": "192.0.2.2"}  # the last of several
    assert "cdp_version" not in values  # turned off: a no line fills no form
    rows = set_lines(config)
    assert ("TCP", "TCP maximum segment size", "ip tcp mss 1400") in rows
    assert ("CDP", "CDP version sent", "no cdp advertise v2") in rows
    assert [r[2] for r in rows if r[1] == "Host name (IPv4)"] == [
        "ip host a 192.0.2.1",
        "ip host b 192.0.2.2",
    ]
    assert not any("transmit" in r[2] for r in rows)  # a port's line is not the switch's
    (table,) = parse_system_settings(config).tables
    assert table.title == "Set on the switch" and len(table.rows) == len(rows)
    assert parse_system_settings(None).tables == ()


def test_pfc_watchdog_timers() -> None:
    def lines(setting: str, action: str, values: dict[str, str]) -> tuple[str, ...]:
        return build_pfc_change("pfc_switch", setting, action, {}, values).lines

    assert lines("watchdog_interval", "set", {"ms": "100"}) == (
        "priority-flow-control watch-dog interval 100",
    )
    assert lines("watchdog_restore", "remove", {"how": "fixed-restore", "multiplier": "5"}) == (
        "no priority-flow-control fixed-restore multiplier 5",
    )
    assert lines("watchdog_forced", "set", {"state": "on"}) == (
        "priority-flow-control watch-dog forced on",
    )
    with pytest.raises(ValueError, match="1 to 10"):
        lines("watchdog_shutdown", "set", {"multiplier": "11"})


# ---- the page, against the fake switch -------------------------------------------------


@pytest.fixture
def switch(logged_in: TestClient) -> FakeSwitch:
    return set_up(logged_in)


def _change(client: TestClient, confirm: bool = True, **fields: str):
    data = {"csrf": csrf(client), "scope": "system", **fields}
    if confirm:
        data["confirm"] = "yes"
    return client.post("/system-settings/change", data=data)


def test_the_interface_lists_offer_the_switchs_interfaces(
    logged_in: TestClient, switch: FakeSwitch, settings: Settings
) -> None:
    """#177: the Interface lists were empty, so no source interface could be picked."""
    enable(logged_in, settings, switch, "broad")
    page = logged_in.get("/system-settings").text
    start = page.index('-log_source-interface"')
    options = page[start : page.index("</select>", start)]
    assert 'value="mgmt0"' in options and 'value="Ethernet1/1"' in options
    start = page.index('-ftp_source-vrf"')
    assert 'value="management"' in page[start : page.index("</select>", start)]


def test_new_lines_are_sent_listed_and_removed(
    logged_in: TestClient, switch: FakeSwitch, settings: Settings
) -> None:
    enable(logged_in, settings, switch, "broad")
    done = _change(logged_in, setting="lldp_timer", action="set", v_seconds="10")
    assert done.status_code == 200, text(done.text)
    for name, address in (("a", "192.0.2.1"), ("b", "192.0.2.2")):
        added = _change(logged_in, setting="ip_host", action="set", v_name=name, v_address=address)
        assert added.status_code == 200, text(added.text)
    assert switch.sys_lines == ["lldp timer 10", "ip host a 192.0.2.1", "ip host b 192.0.2.2"]
    shown = text(logged_in.get("/system-settings").text)
    assert "Set on the switch" in shown and "ip host a 192.0.2.1" in shown
    gone = _change(logged_in, setting="ip_host", action="remove", v_name="a", v_address="192.0.2.1")
    assert gone.status_code == 200 and "ip host a 192.0.2.1" not in switch.sys_lines
    refused = _change(logged_in, setting="lldp_timer", action="set", v_seconds="0")
    assert refused.status_code == 400 and "1 to 254" in text(refused.text)


def test_boot_lines_ask_for_the_admin_login(
    logged_in: TestClient, switch: FakeSwitch, settings: Settings
) -> None:
    enable(logged_in, settings, switch, "broad")
    asked = _change(logged_in, setting="boot_nxos", action="set", v_image="nxos.9.3.16.bin")
    shown = text(asked.text)
    assert asked.status_code == 200 and "Boot lines need the switch's admin login" in shown
    assert "Switch admin password" in shown
    assert config_requests(switch) == []
    typed = _change(
        logged_in, setting="boot_nxos", action="set", v_image="nxos.9.3.16.bin",
        admin_user="admin", admin_password=ADMIN_PASSWORD,
    )  # fmt: skip
    assert typed.status_code == 200 and "Done:" in text(typed.text), text(typed.text)
    assert "boot nxos bootflash:nxos.9.3.16.bin" in switch.sys_lines
    assert ADMIN_PASSWORD not in typed.text
    switch.sys_lines.clear()
    switch.requests.clear()
    enable(logged_in, settings, switch, "stored")
    done = _change(logged_in, setting="boot_nxos", action="set", v_image="nxos.9.3.16.bin")
    assert done.status_code == 200, text(done.text)
    assert "boot nxos bootflash:nxos.9.3.16.bin" in switch.sys_lines
    assert "admin" in switch.signed_in
