"""The NetBox sync (#198): what a switch becomes in NetBox, run against the fake switch and a
pretend NetBox."""

from __future__ import annotations

import time
from typing import Any

import pytest

from app.config import Settings
from app.db import open_db
from app.netbox import NetBoxClient, NetBoxError, NetBoxSettings, save_netbox_settings
from app.netbox_sync import (
    RETRY_SECONDS,
    AddressFacts,
    DeviceFacts,
    Facts,
    InterfaceFacts,
    ItemFacts,
    VlanFacts,
    due_switches,
    interface_type,
    load_results,
    speed_kbps,
    sync_all,
    sync_facts,
    sync_switch,
)
from app.ports import Port, Transceiver
from tests import test_switch_admin_page as admin_page
from tests.fake_netbox import TOKEN, FakeNetBox
from tests.fake_switch import FakeSwitch

# The set-up switch of the Switch admin page's tests (id 1).
switch = admin_page.switch

KEY = "test-secret-key-not-for-production"
URL = "https://netbox.example.com"


def _configure(settings: Settings, **form: str) -> None:
    with open_db(settings.db_path) as conn:
        save_netbox_settings(
            conn,
            KEY,
            {
                "url": URL,
                "token": TOKEN,
                "verify_tls": "on",
                "create_devices": "on",
                "site": "Home lab",
                "role": "Switch",
                **form,
            },
        )


def _settings_of(**changes: Any) -> NetBoxSettings:
    return NetBoxSettings(
        url=URL,
        has_token=True,
        create_devices=changes.pop("create_devices", True),
        site="Home lab",
        role="Switch",
        **changes,
    )


def _port(**changes: Any) -> Port:
    base: dict[str, Any] = {
        "name": "Ethernet1/1",
        "description": "",
        "up": False,
        "admin_up": True,
        "reason": "",
        "speed": "auto",
        "vlan": "1",
        "mode": "access",
        "mtu": "1500",
        "hardware": "100/1000/10000/25000 Ethernet",
        "mac": "",
        "last_flap": "",
        "transceiver": Transceiver(present=False),
        "in_bits_per_second": 0,
        "out_bits_per_second": 0,
        "in_bytes": 0,
        "out_bytes": 0,
        "in_packets": 0,
        "out_packets": 0,
    }
    return Port(**{**base, **changes})


def _facts(**changes: Any) -> Facts:
    base: dict[str, Any] = {
        "device": DeviceFacts("leaf1", "N9K-C92160YC-X", "SAL0000000A"),
        "vlans": (VlanFacts(1, "default"), VlanFacts(10, "users"), VlanFacts(20, "servers")),
        "interfaces": (
            InterfaceFacts(
                "Ethernet1/1",
                "port",
                "25gbase-x-sfp28",
                description="uplink",
                enabled=True,
                mtu=9216,
                layer="trunk",
                untagged_vid=1,
                tagged_vids=(10, 20),
            ),
            InterfaceFacts(
                "Ethernet1/2",
                "port",
                "25gbase-x-sfp28",
                enabled=False,
                layer="access",
                untagged_vid=10,
                lag="port-channel5",
            ),
            InterfaceFacts("port-channel5", "lag", "lag", description="storage"),
            InterfaceFacts("Vlan10", "svi", "virtual", enabled=True, mtu=1500),
        ),
        "addresses": (AddressFacts("192.0.2.1/24", "Vlan10"),),
        "items": (ItemFacts("Power Supply 1", "NXA-PAC-650W-PE", "SAL0000000B", "A supply"),),
    }
    return Facts(**{**base, **changes})


def _client(netbox: FakeNetBox) -> NetBoxClient:
    return NetBoxClient(URL, TOKEN, transport=netbox.transport())


def _run(netbox: FakeNetBox, facts: Facts, **settings: Any):
    with _client(netbox) as nb:
        return sync_facts(nb, facts, _settings_of(**settings))


# ---- the facts' small parts ---------------------------------------------------------


@pytest.mark.parametrize(
    ("hardware", "expected"),
    [
        ("100/1000/10000/25000 Ethernet", "25gbase-x-sfp28"),
        ("40000/100000 Ethernet", "100gbase-x-qsfp28"),
        ("10000/25000 Ethernet", "25gbase-x-sfp28"),
        ("100/1000/10000 Ethernet", "10gbase-x-sfpp"),
        ("40000 Ethernet", "40gbase-x-qsfpp"),
        ("10/100/1000 Ethernet", "1000base-t"),
        ("1000 Ethernet", "1000base-x-sfp"),
        ("10/100 Ethernet", "100base-tx"),
        ("", "other"),
    ],
)
def test_the_interface_type_follows_the_fastest_speed_the_port_can_run(
    hardware: str, expected: str
) -> None:
    assert interface_type(hardware) == expected


def test_a_port_that_says_no_speed_is_typed_by_its_bandwidth() -> None:
    assert interface_type("", 10_000_000_000) == "10gbase-x-sfpp"


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"up": True, "bandwidth_bits": 25_000_000_000}, 25_000_000),
        ({"up": False, "status_speed": "10G"}, 10_000_000),
        ({"up": False, "status_speed": "1000"}, 1_000_000),
        ({"up": False, "status_speed": "100M"}, 100_000),
        ({"up": False, "status_speed": "auto"}, None),
        ({"up": False, "bandwidth_bits": 25_000_000_000, "status_speed": "auto"}, None),
    ],
)
def test_a_ports_speed_is_what_the_link_runs_or_what_is_set(
    changes: dict[str, Any], expected: int | None
) -> None:
    assert speed_kbps(_port(**changes)) == expected


# ---- writing to NetBox --------------------------------------------------------------


def test_a_device_netbox_lacks_is_made_with_its_type_site_and_role() -> None:
    netbox = FakeNetBox()
    report = _run(netbox, _facts())
    assert not report.problems
    (device,) = netbox.objects["/dcim/devices/"]
    assert device["name"] == "leaf1" and device["serial"] == "SAL0000000A"
    assert device["status"]["value"] == "active"
    assert netbox.find("/dcim/manufacturers/", name="Cisco")
    assert netbox.find("/dcim/device-types/", model="N9K-C92160YC-X")
    assert netbox.find("/dcim/sites/", name="Home lab")
    assert netbox.find("/dcim/device-roles/", name="Switch")
    # NetBox 4 calls the device's role "role".
    assert device["role"]["id"] == netbox.find("/dcim/device-roles/")[0]["id"]


def test_an_older_netbox_names_the_role_device_role() -> None:
    netbox = FakeNetBox(version="3.7.8")
    _run(netbox, _facts())
    assert "device_role" in netbox.objects["/dcim/devices/"][0]


def test_without_permission_to_make_it_a_missing_device_is_a_stop_not_a_guess() -> None:
    netbox = FakeNetBox()
    with pytest.raises(NetBoxError, match="no device named leaf1"):
        _run(netbox, _facts(), create_devices=False)
    assert netbox.writes() == []


def test_a_device_made_by_hand_is_found_by_name_in_any_case_and_keeps_its_own_fields() -> None:
    netbox = FakeNetBox()
    site = netbox.add("/dcim/sites/", name="Rack room", slug="rack-room")
    made = netbox.add(
        "/dcim/devices/", name="LEAF1", site=site["id"], status="staged", serial="OLD"
    )
    _run(netbox, _facts())
    (device,) = netbox.objects["/dcim/devices/"]
    assert device["id"] == made["id"] and device["serial"] == "SAL0000000A"
    # The site and status are the person's; the sync made no site, role or type for it.
    assert device["site"]["id"] == site["id"] and device["status"]["value"] == "staged"
    assert len(netbox.objects["/dcim/sites/"]) == 1 and not netbox.objects["/dcim/device-roles/"]
    assert [v["site"]["id"] for v in netbox.objects["/ipam/vlans/"]] == [site["id"]] * 3


def test_a_device_is_found_by_serial_number_when_its_name_changed() -> None:
    netbox = FakeNetBox()
    site = netbox.add("/dcim/sites/", name="Rack room", slug="rack-room")
    made = netbox.add("/dcim/devices/", name="renamed", site=site["id"], serial="SAL0000000A")
    _run(netbox, _facts())
    assert [d["id"] for d in netbox.objects["/dcim/devices/"]] == [made["id"]]


def test_two_devices_with_the_name_stop_the_sync() -> None:
    netbox = FakeNetBox()
    for site in ("a", "b"):
        made = netbox.add("/dcim/sites/", name=site, slug=site)
        netbox.add("/dcim/devices/", name="leaf1", site=made["id"])
    with pytest.raises(NetBoxError, match="2 devices"):
        _run(netbox, _facts())


def test_vlans_interfaces_addresses_and_items_are_made() -> None:
    netbox = FakeNetBox()
    report = _run(netbox, _facts())
    assert not report.problems, report.problems
    device = netbox.objects["/dcim/devices/"][0]
    assert sorted(v["vid"] for v in netbox.objects["/ipam/vlans/"]) == [1, 10, 20]
    assert {v["site"]["id"] for v in netbox.objects["/ipam/vlans/"]} == {device["site"]["id"]}
    names = {i["name"] for i in netbox.objects["/dcim/interfaces/"]}
    assert names == {"Ethernet1/1", "Ethernet1/2", "port-channel5", "Vlan10"}
    (address,) = netbox.objects["/ipam/ip-addresses/"]
    vlan_interface = netbox.find("/dcim/interfaces/", name="Vlan10")[0]
    assert address["address"] == "192.0.2.1/24"
    assert address["assigned_object_id"] == vlan_interface["id"]
    assert address["assigned_object_type"] == "dcim.interface"
    (item,) = netbox.objects["/dcim/inventory-items/"]
    assert item["name"] == "Power Supply 1" and item["serial"] == "SAL0000000B"
    assert item["discovered"] is True
    assert report.summary.splitlines()[0] == "Device: 1 made"


def test_a_trunk_gets_its_native_and_tagged_vlans_and_an_access_port_its_vlan() -> None:
    netbox = FakeNetBox()
    _run(netbox, _facts())
    vlan = {v["vid"]: v["id"] for v in netbox.objects["/ipam/vlans/"]}
    trunk = netbox.find("/dcim/interfaces/", name="Ethernet1/1")[0]
    assert trunk["mode"]["value"] == "tagged" and trunk["untagged_vlan"]["id"] == vlan[1]
    assert sorted(v["id"] for v in trunk["tagged_vlans"]) == sorted([vlan[10], vlan[20]])
    assert trunk["description"] == "uplink" and trunk["mtu"] == 9216
    access = netbox.find("/dcim/interfaces/", name="Ethernet1/2")[0]
    assert access["mode"]["value"] == "access" and access["untagged_vlan"]["id"] == vlan[10]
    assert access["enabled"] is False


def test_a_trunk_that_carries_every_vlan_is_tagged_all() -> None:
    netbox = FakeNetBox()
    wide = InterfaceFacts(
        "Ethernet1/3", "port", "25gbase-x-sfp28", layer="trunk", untagged_vid=1, all_vlans=True
    )
    _run(netbox, _facts(interfaces=(wide,), addresses=()))
    port = netbox.find("/dcim/interfaces/", name="Ethernet1/3")[0]
    assert port["mode"]["value"] == "tagged-all" and port["tagged_vlans"] == []


def test_a_port_that_is_in_a_port_channel_is_a_member_of_it() -> None:
    netbox = FakeNetBox()
    _run(netbox, _facts())
    channel = netbox.find("/dcim/interfaces/", name="port-channel5")[0]
    assert channel["type"]["value"] == "lag"
    member = netbox.find("/dcim/interfaces/", name="Ethernet1/2")[0]
    assert member["lag"]["id"] == channel["id"]
    assert netbox.find("/dcim/interfaces/", name="Ethernet1/1")[0]["lag"] is None


def test_a_second_run_changes_nothing() -> None:
    netbox = FakeNetBox()
    _run(netbox, _facts())
    netbox.requests.clear()
    report = _run(netbox, _facts())
    assert netbox.writes() == [], netbox.writes()
    assert not report.problems
    assert "Interfaces: 4 already right" in report.summary
    assert "VLANs: 3 already right" in report.summary


def test_a_value_edited_in_netbox_is_put_back_and_only_that_value() -> None:
    netbox = FakeNetBox()
    _run(netbox, _facts())
    netbox.find("/dcim/interfaces/", name="Ethernet1/1")[0]["description"] = "edited by hand"
    netbox.find("/ipam/vlans/", vid=10)[0]["name"] = "renamed"
    netbox.requests.clear()
    report = _run(netbox, _facts())
    writes = netbox.writes()
    assert [(method, path) for method, path, _ in writes] == [
        ("PATCH", "/ipam/vlans/"),
        ("PATCH", "/dcim/interfaces/"),
    ]
    assert writes[0][2] == [{"id": netbox.find("/ipam/vlans/", vid=10)[0]["id"], "name": "users"}]
    assert list(writes[1][2][0]) == ["id", "description"]
    assert "Interfaces: 1 changed, 3 already right" in report.summary


def test_an_interface_type_set_by_hand_is_left_alone() -> None:
    netbox = FakeNetBox()
    _run(netbox, _facts())
    netbox.find("/dcim/interfaces/", name="Ethernet1/1")[0]["type"] = {"value": "10gbase-x-sfpp"}
    netbox.requests.clear()
    _run(netbox, _facts())
    assert netbox.writes() == []


def test_a_port_that_became_routed_loses_its_vlan_mode() -> None:
    netbox = FakeNetBox()
    _run(netbox, _facts())
    routed = InterfaceFacts("Ethernet1/2", "port", "25gbase-x-sfp28", enabled=False, layer="routed")
    _run(netbox, _facts(interfaces=(routed,), addresses=()))
    port = netbox.find("/dcim/interfaces/", name="Ethernet1/2")[0]
    assert port["mode"] is None and port["untagged_vlan"] is None and port["lag"] is None


def test_nothing_is_ever_deleted_from_netbox() -> None:
    netbox = FakeNetBox()
    _run(netbox, _facts())
    # The switch lost a VLAN, a port channel, an address and a power supply.
    _run(
        netbox,
        _facts(
            vlans=(VlanFacts(1, "default"),),
            interfaces=(InterfaceFacts("Vlan10", "svi", "virtual", enabled=True, mtu=1500),),
            addresses=(),
            items=(),
        ),
    )
    assert {method for method, _, _ in netbox.requests} <= {"GET", "POST", "PATCH"}
    assert len(netbox.objects["/ipam/vlans/"]) == 3
    assert len(netbox.objects["/dcim/interfaces/"]) == 4
    assert len(netbox.objects["/ipam/ip-addresses/"]) == 1
    assert len(netbox.objects["/dcim/inventory-items/"]) == 1


def test_a_vrf_is_made_once_and_the_address_and_interface_use_it() -> None:
    netbox = FakeNetBox()
    facts = _facts(
        interfaces=(InterfaceFacts("Vlan10", "svi", "virtual", enabled=True, vrf="blue"),),
        addresses=(AddressFacts("192.0.2.1/24", "Vlan10", "blue"),),
    )
    _run(netbox, facts)
    (vrf,) = netbox.objects["/ipam/vrfs/"]
    assert vrf["name"] == "blue"
    assert netbox.objects["/ipam/ip-addresses/"][0]["vrf"]["id"] == vrf["id"]
    assert netbox.objects["/dcim/interfaces/"][0]["vrf"]["id"] == vrf["id"]
    netbox.requests.clear()
    _run(netbox, facts)
    assert netbox.writes() == []


def test_an_address_that_netbox_has_unassigned_is_taken_not_duplicated() -> None:
    netbox = FakeNetBox()
    netbox.add("/ipam/ip-addresses/", address="192.0.2.1/24", status="active")
    _run(netbox, _facts())
    (address,) = netbox.objects["/ipam/ip-addresses/"]
    assert address["assigned_object_id"] == netbox.find("/dcim/interfaces/", name="Vlan10")[0]["id"]


def test_an_address_netbox_gave_another_device_is_left_there_and_reported() -> None:
    netbox = FakeNetBox()
    other_site = netbox.add("/dcim/sites/", name="Other", slug="other")
    other = netbox.add("/dcim/devices/", name="other-switch", site=other_site["id"])
    theirs = netbox.add("/dcim/interfaces/", device=other["id"], name="Vlan10", type="virtual")
    netbox.add(
        "/ipam/ip-addresses/",
        address="192.0.2.1/24",
        assigned_object_type="dcim.interface",
        assigned_object_id=theirs["id"],
    )
    report = _run(netbox, _facts())
    assert [a["assigned_object_id"] for a in netbox.objects["/ipam/ip-addresses/"]] == [
        theirs["id"]
    ]
    assert any("already on another interface" in p for p in report.problems)
    # The rest was still done.
    assert (
        len(netbox.find("/dcim/interfaces/", device=netbox.objects["/dcim/devices/"][-1]["id"]))
        == 4
    )


def test_a_secondary_address_is_made_with_the_secondary_role() -> None:
    netbox = FakeNetBox()
    _run(
        netbox,
        _facts(
            addresses=(
                AddressFacts("192.0.2.1/24", "Vlan10"),
                AddressFacts("198.51.100.1/24", "Vlan10", secondary=True),
            )
        ),
    )
    by_address = {a["address"]: a for a in netbox.objects["/ipam/ip-addresses/"]}
    assert "role" not in by_address["192.0.2.1/24"]
    assert by_address["198.51.100.1/24"]["role"] == "secondary"


def test_an_ipv6_address_written_differently_is_the_same_address() -> None:
    netbox = FakeNetBox()
    facts = _facts(addresses=(AddressFacts("2001:db8::1/64", "Vlan10"),))
    _run(netbox, facts)
    netbox.objects["/ipam/ip-addresses/"][0]["address"] = "2001:DB8:0:0:0:0:0:1/64"
    netbox.requests.clear()
    _run(netbox, facts)
    assert netbox.writes() == []


def test_inventory_items_follow_the_switch() -> None:
    netbox = FakeNetBox()
    _run(netbox, _facts())
    changed = _facts(
        items=(ItemFacts("Power Supply 1", "NXA-PAC-650W-PE", "SAL9999999Z", "A supply"),)
    )
    netbox.requests.clear()
    report = _run(netbox, changed)
    assert [(m, p) for m, p, _ in netbox.writes()] == [("PATCH", "/dcim/inventory-items/")]
    assert netbox.objects["/dcim/inventory-items/"][0]["serial"] == "SAL9999999Z"
    assert "Inventory items: 1 changed" in report.summary


def test_a_part_netbox_refuses_is_a_problem_and_the_rest_still_runs() -> None:
    netbox = FakeNetBox(refuse_writes={"/ipam/vlans/"})
    report = _run(netbox, _facts())
    assert any(p.startswith("VLANs: NetBox refused the API token") for p in report.problems)
    assert len(netbox.objects["/dcim/interfaces/"]) == 4
    assert len(netbox.objects["/dcim/inventory-items/"]) == 1
    # Without VLANs in NetBox the ports have none to hold.
    assert netbox.find("/dcim/interfaces/", name="Ethernet1/2")[0]["untagged_vlan"] is None


# ---- running it ---------------------------------------------------------------------


def _sync(settings: Settings, fake: FakeSwitch, netbox: FakeNetBox, switch_id: int = 1):
    return sync_switch(
        settings,
        switch_id,
        nxapi_transport=fake.transport(),
        netbox_transport=netbox.transport(),
    )


def test_a_switch_is_copied_into_netbox_end_to_end(settings: Settings, switch: FakeSwitch) -> None:
    _configure(settings)
    netbox = FakeNetBox()
    result = _sync(settings, switch, netbox)
    assert result is not None and result.ok and not result.problems, result
    (device,) = netbox.objects["/dcim/devices/"]
    assert device["name"] == switch.hostname and device["serial"] == "SAL0000000A"
    ports = [i for i in netbox.objects["/dcim/interfaces/"] if i["name"].startswith("Ethernet")]
    assert len(ports) >= 48
    assert netbox.find("/dcim/interfaces/", name="port-channel43")
    assert {i["name"] for i in netbox.objects["/dcim/inventory-items/"]} >= {"Slot 1", "Fan 1"}
    with open_db(settings.db_path) as conn:
        kept = load_results(conn)
    assert kept[1].ok and "Interfaces:" in kept[1].summary


def test_the_second_run_end_to_end_writes_nothing(settings: Settings, switch: FakeSwitch) -> None:
    _configure(settings)
    netbox = FakeNetBox()
    _sync(settings, switch, netbox)
    netbox.requests.clear()
    result = _sync(settings, switch, netbox)
    assert result is not None and result.ok
    assert netbox.writes() == []


def test_the_switch_is_only_read(settings: Settings, switch: FakeSwitch) -> None:
    _configure(settings)
    _sync(settings, switch, FakeNetBox())
    assert switch.requests
    assert all(command.startswith("show ") for request in switch.requests for command in request)


def test_a_missing_device_without_permission_to_make_it_is_a_kept_failure(
    settings: Settings, switch: FakeSwitch
) -> None:
    _configure(settings, create_devices="", site="", role="")
    netbox = FakeNetBox()
    result = _sync(settings, switch, netbox)
    assert result is not None and not result.ok
    assert "no device named" in result.problems[0]
    assert netbox.writes() == []
    with open_db(settings.db_path) as conn:
        assert not load_results(conn)[1].ok


def test_netbox_down_is_a_kept_failure(settings: Settings, switch: FakeSwitch) -> None:
    _configure(settings)
    result = _sync(settings, switch, FakeNetBox(reachable=False))
    assert result is not None and not result.ok
    assert "Cannot reach NetBox" in result.problems[0] and TOKEN not in result.problems[0]


def test_a_switch_that_cannot_be_read_is_a_kept_failure(
    settings: Settings, switch: FakeSwitch
) -> None:
    _configure(settings)
    switch.reachable = False
    netbox = FakeNetBox()
    result = _sync(settings, switch, netbox)
    assert result is not None and not result.ok
    assert result.problems[0].startswith("Cannot read the switch")
    assert netbox.requests == []


def test_a_switch_answer_nobody_expected_is_a_kept_failure_not_a_crash(
    settings: Settings, switch: FakeSwitch, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app import netbox_sync

    def broken(client: Any) -> Any:
        raise ValueError("strange answer")

    _configure(settings)
    monkeypatch.setattr(netbox_sync, "read_facts", broken)
    result = _sync(settings, switch, FakeNetBox())
    assert result is not None and not result.ok and "Unexpected error" in result.problems[0]
    with open_db(settings.db_path) as conn:
        assert not load_results(conn)[1].ok


def test_a_sync_without_netbox_set_up_says_so(settings: Settings, switch: FakeSwitch) -> None:
    result = _sync(settings, switch, FakeNetBox())
    assert result is not None and not result.ok and "not set up" in result.problems[0]


def test_a_switch_that_is_gone_is_said_so(settings: Settings, switch: FakeSwitch) -> None:
    _configure(settings)
    result = _sync(settings, switch, FakeNetBox(), switch_id=99)
    assert result is not None and not result.ok and "not set up any more" in result.problems[0]


def test_only_one_sync_runs_at_a_time(settings: Settings, switch: FakeSwitch) -> None:
    from app import netbox_sync

    _configure(settings)
    with netbox_sync._RUNNING:  # noqa: SLF001 - the lock a running sync holds
        assert _sync(settings, switch, FakeNetBox()) is None
        assert sync_all(settings) is None


def test_sync_all_does_every_switch(settings: Settings, switch: FakeSwitch) -> None:
    _configure(settings)
    results = sync_all(
        settings, nxapi_transport=switch.transport(), netbox_transport=FakeNetBox().transport()
    )
    assert results is not None and [r.switch_id for r in results] == [1] and results[0].ok


def test_sync_all_with_no_switch_is_an_empty_list(settings: Settings, logged_in: Any) -> None:
    assert sync_all(settings) == []


# ---- the schedule -------------------------------------------------------------------


def _due(settings: Settings, now: float) -> list[int]:
    with open_db(settings.db_path) as conn:
        return due_switches(conn, now)


def test_nothing_is_due_until_a_schedule_is_set(settings: Settings, switch: FakeSwitch) -> None:
    _configure(settings, frequency="off")
    assert _due(settings, time.time()) == []


def test_a_switch_never_synced_is_due_at_once(settings: Settings, switch: FakeSwitch) -> None:
    _configure(settings, frequency="hourly")
    assert _due(settings, time.time()) == [1]


def test_a_good_run_waits_the_schedule_and_a_failed_one_is_tried_again_sooner(
    settings: Settings, switch: FakeSwitch
) -> None:
    from app.netbox_sync import SyncResult, store_result

    _configure(settings, frequency="daily")
    done = 1_000_000.0
    with open_db(settings.db_path) as conn:
        store_result(conn, SyncResult(1, done, True, "ok"))
    assert _due(settings, done + 86399) == []
    assert _due(settings, done + 86400) == [1]
    with open_db(settings.db_path) as conn:
        store_result(conn, SyncResult(1, done, False, "", ("NetBox is down",)))
    assert _due(settings, done + RETRY_SECONDS - 1) == []
    assert _due(settings, done + RETRY_SECONDS) == [1]


def test_forgetting_a_switch_forgets_its_sync_result(
    settings: Settings, switch: FakeSwitch
) -> None:
    from app.switch_connection import delete_connection

    _configure(settings)
    _sync(settings, switch, FakeNetBox())
    with open_db(settings.db_path) as conn:
        assert load_results(conn)
        delete_connection(conn, 1)
        assert not load_results(conn)
