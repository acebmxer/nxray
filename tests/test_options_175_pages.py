"""The options of switched-off features that issue #175 lists (BGP BMP, OSPF, EIGRP, BFD, HSRP,
PTP, vPC, private VLANs, NAT, ITD, TACACS+, LDAP, IP SLA, DHCP, EEM): each builds the line the
switch's own list gives, and a combination the switch refuses is refused before it is sent.

The lines come from the command list the switch printed with each feature on
(cisco-25gb, NX-OS 9.3(16)); none was typed on a switch."""

from __future__ import annotations

import pytest

from app.eem import build_eem_change
from app.private_vlans import build_private_vlan_change
from app.protocols import build_change
from app.protocols_bgp import BGP
from app.protocols_fhrp import HSRP
from app.protocols_ospf import OSPF
from app.ptp import build_ptp_change
from app.vpc import build_vpc_change

# (protocol, place, setting, ident, values) -> the last line sent
CASES = [
    (
        BGP,
        "bmp_server",
        "address",
        {"asn": "65001", "server": "1"},
        {"address": "192.0.2.9", "port": "5000"},
        "address 192.0.2.9 port-number 5000",
    ),
    (
        BGP,
        "bmp_server",
        "bmp_vrf",
        {"asn": "65001", "server": "1"},
        {"vrf": "lab"},
        "vrf lab",
    ),
    (
        OSPF,
        "process",
        "area_nssa_translate",
        {"tag": "1"},
        {"area": "0.0.0.2", "translate": "always", "suppress_fa": "supress-fa"},
        "area 0.0.0.2 nssa translate type7 always supress-fa",
    ),
    (
        OSPF,
        "process",
        "area_nssa_translate",
        {"tag": "1"},
        {"area": "0.0.0.2", "suppress_fa": "supress-fa"},
        "area 0.0.0.2 nssa translate type7 supress-fa",
    ),
    (
        OSPF,
        "process",
        "max_lsa",
        {"tag": "1"},
        {"max_lsa": "12000", "lsa_threshold": "80", "ignore_time": "5", "ignore_count": "3",
         "reset_time": "10"},
        "max-lsa 12000 80 ignore-time 5 ignore-count 3 reset-time 10",
    ),
]  # fmt: skip


@pytest.mark.parametrize(("protocol", "scope", "setting", "ident", "values", "line"), CASES)
def test_a_line_the_switch_lists_is_built(protocol, scope, setting, ident, values, line) -> None:
    assert build_change(protocol, scope, setting, "set", ident, values).lines[-1] == line


def test_nssa_translation_needs_something_to_say_and_never_leaves_out_an_address() -> None:
    ident = {"tag": "1"}
    with pytest.raises(ValueError, match="always or never"):
        build_change(OSPF, "process", "area_nssa_translate", "set", ident, {"area": "1"})
    with pytest.raises(ValueError, match="never translates"):
        build_change(
            OSPF,
            "process",
            "area_nssa_translate",
            "set",
            ident,
            {"area": "1", "translate": "never", "suppress_fa": "supress-fa"},
        )


def test_an_update_limit_that_only_warns_has_no_ignore_settings() -> None:
    with pytest.raises(ValueError, match="only warn"):
        build_change(
            OSPF,
            "process",
            "max_lsa",
            "set",
            {"tag": "1"},
            {"max_lsa": "100", "lsa_warning": "warning-only", "ignore_time": "5"},
        )


def test_hsrp_md5_key_can_accept_version_1_packets() -> None:
    change = build_change(
        HSRP,
        "group",
        "auth_md5",
        "set",
        {"interface": "Vlan10", "group": "1"},
        {"key": "secret1", "compatibility": "compatibility", "timeout": "30"},
    )
    assert change.lines[-1] == "authentication md5 key-string 0 secret1 compatibility timeout 30"


def test_a_ptp_media_profile_keeps_to_its_own_range() -> None:
    port = {"port": "Ethernet1/5"}
    good = build_ptp_change(
        "ptp_port", "sync_interval_profile", "set", port, {"profile": "smpte-2059-2", "value": "-7"}
    )
    assert good.lines[-1] == "ptp sync interval smpte-2059-2 -7"
    with pytest.raises(ValueError, match="smpte-2059-2 takes -7 to 0"):
        build_ptp_change(
            "ptp_port",
            "sync_interval_profile",
            "set",
            port,
            {"profile": "smpte-2059-2", "value": "1"},
        )
    again = build_ptp_change(
        "ptp_switch",
        "notify_port_every",
        "set",
        {},
        {"category": "all", "seconds": "30", "periodic": "enable"},
    )
    assert again.lines[-1] == (
        "ptp notification type port-state-change category all interval 30 "
        "periodic-notification enable"
    )


def test_a_vpc_keepalive_takes_its_timers_together() -> None:
    domain = {"domain": "10"}
    full = build_vpc_change(
        "domain",
        "keepalive",
        "set",
        domain,
        {
            "destination": "192.0.2.2",
            "udp_port": "3200",
            "interval": "1000",
            "timeout": "5",
            "hold": "3",
            "tos": "192",
            "vrf": "management",
        },
    )
    assert full.lines[-1] == (
        "peer-keepalive destination 192.0.2.2 udp-port 3200 interval 1000 timeout 5 "
        "hold-timeout 3 tos-byte 192 vrf management"
    )
    with pytest.raises(ValueError, match="go together"):
        build_vpc_change(
            "domain", "keepalive", "set", domain, {"destination": "192.0.2.2", "interval": "1000"}
        )


def test_private_vlan_lists_can_be_added_to_and_cleared() -> None:
    port = {"port": "Ethernet1/5"}

    def lines(setting: str, action: str, values: dict[str, str]) -> tuple[str, ...]:
        return build_private_vlan_change("port", setting, action, port, values).lines

    assert lines("mapping_add", "set", {"primary": "250", "secondary": "251"})[-1] == (
        "switchport private-vlan mapping 250 add 251"
    )
    assert lines("mapping_add", "remove", {"primary": "250", "secondary": "251"})[-1] == (
        "switchport private-vlan mapping 250 remove 251"
    )
    assert lines("trunk_mapping_add", "set", {"primary": "250", "secondary": "251"})[-1] == (
        "switchport private-vlan mapping trunk 250 add 251"
    )
    assert lines("trunk_allowed_how", "set", {"how": "except", "vlans": "20"})[-1] == (
        "switchport private-vlan trunk allowed vlan except 20"
    )
    assert lines("trunk_allowed_how", "set", {"how": "all"})[-1] == (
        "switchport private-vlan trunk allowed vlan all"
    )
    with pytest.raises(ValueError, match="takes no list"):
        lines("trunk_allowed_how", "set", {"how": "none", "vlans": "20"})
    with pytest.raises(ValueError, match="needs the VLANs"):
        lines("trunk_allowed_how", "set", {"how": "add"})


def test_the_eem_timers_the_switch_lists_are_built() -> None:
    def line(setting: str, **values: str) -> str:
        return build_eem_change("applet", setting, "set", {"applet": "T1"}, values).lines[-1]

    assert line("timer_absolute", time="14:30:00", name="at2").endswith(
        "event timer absolute time 14:30:00 name at2"
    )
    assert line("timer_cron", tag="t", entry="0 6 * * *").endswith(
        'event timer tag t cron cron-entry "0 6 * * *"'
    )
