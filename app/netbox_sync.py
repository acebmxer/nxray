"""Copy what NXray reads from a switch into NetBox (#198).

A sync reads the switch with NXray's own account (``show`` commands only), works out what
NetBox should hold, and writes the difference through NetBox's REST API
(``app/netbox.py``). It covers, for each switch:

- **the device**: found by its host name (or its serial number), and made when it is missing
  and the admin allowed that on the Settings page; its serial number is kept right. Its
  site, role, device type and status are chosen when it is made and never changed after.
- **VLANs** (number and name, in the device's site), **interfaces** (every Ethernet port, port
  channel and VLAN interface: description, on or off, MTU, speed, switchport mode and VLANs,
  VRF, and the port channel a port belongs to), **IP addresses** (on VLAN interfaces, routed
  ports and routed port channels, with their VRF) and **inventory items** (what
  ``show inventory`` lists: modules, power supplies, fans).

**What a sync never does.** It never deletes anything in NetBox: a VLAN, interface or address
that left the switch stays in NetBox until a person removes it there. It never takes an IP
address that NetBox already has on another device's interface. The interface *type* (its
connector) is chosen when the interface is made, from the port's hardware, and is never
changed after, so a type set by hand stays.

The switch is the truth for the fields above: a description or MTU edited in NetBox is put
back to the switch's the next time.

The sync is the pure part (``build_facts``, ``sync_facts``: facts in, NetBox calls out) and the
part that runs it (``sync_switch``, ``sync_all``, the scheduler). Nothing here changes a
switch.
"""

from __future__ import annotations

import ipaddress
import logging
import re
import sqlite3
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.config import Settings
from app.crypto import DecryptionError
from app.db import open_db
from app.netbox import (
    NetBoxClient,
    NetBoxError,
    NetBoxSettings,
    load_netbox_settings,
    netbox_token,
    slugify,
)
from app.nxapi import NxapiClient
from app.port_channels import ChannelView, load_channels
from app.ports import Port, load_ports
from app.routing import L3Interface, RoutingView, load_routing
from app.switch import chassis_row, rows, text
from app.switch_connection import list_connections, load_target
from app.switch_setup import KEY_CHANGED_MESSAGE, read_switch
from app.vlans import ALL_VLANS, VlanView, load_vlans

log = logging.getLogger("nxray.netbox")

# NetBox keeps these many characters of each field.
DESCRIPTION_MAX = 200
VLAN_NAME_MAX = 64
ITEM_NAME_MAX = 64
ITEM_FIELD_MAX = 50
MANUFACTURER = "Cisco"
# A run that failed is tried again after this long, even when the schedule is longer.
RETRY_SECONDS = 900
# How often the scheduler looks whether a sync is due.
CHECK_SECONDS = 60
# Seconds the scheduler waits after NXray starts before its first look.
START_DELAY_SECONDS = 30

# The speed text of ``show interface status`` ("10G", "a-25G", "1000").
_SPEED = re.compile(r"(?:a-)?(\d+)([GM]?)", re.IGNORECASE)
_NUMBER = re.compile(r"\d+")

# One sync at a time, so the schedule and the Sync now button never write over each other.
_RUNNING = threading.Lock()


# ---- what the switch says -----------------------------------------------------------


@dataclass(frozen=True)
class DeviceFacts:
    name: str
    model: str
    serial: str


@dataclass(frozen=True)
class VlanFacts:
    vid: int
    name: str


@dataclass(frozen=True)
class InterfaceFacts:
    """One interface as NetBox should hold it. ``layer`` is ``access``, ``trunk`` or
    ``routed`` for a port whose switchport mode is known, "" when NXray leaves the mode and
    VLANs alone (a port channel, a VLAN interface, a mode it does not map)."""

    name: str
    kind: str  # "port", "lag" or "svi"
    type: str  # NetBox's interface type
    description: str = ""
    enabled: bool | None = None  # None: NXray does not know, and leaves it
    mtu: int | None = None
    speed: int | None = None  # kilobits per second
    layer: str = ""
    untagged_vid: int | None = None
    tagged_vids: tuple[int, ...] = ()
    all_vlans: bool = False  # a trunk that carries every VLAN
    vrf: str = ""  # "" is the default VRF
    lag: str = ""  # the port channel a port belongs to


@dataclass(frozen=True)
class AddressFacts:
    address: str  # "192.0.2.1/24"
    interface: str
    vrf: str = ""
    secondary: bool = False


@dataclass(frozen=True)
class ItemFacts:
    name: str
    part_id: str = ""
    serial: str = ""
    description: str = ""


@dataclass(frozen=True)
class Facts:
    device: DeviceFacts
    vlans: tuple[VlanFacts, ...] = ()
    interfaces: tuple[InterfaceFacts, ...] = ()
    addresses: tuple[AddressFacts, ...] = ()
    items: tuple[ItemFacts, ...] = ()


def interface_type(hardware: str, bandwidth_bits: int = 0) -> str:
    """NetBox's interface type for a port, from the speeds the switch says it can run
    (``eth_hw_desc``, "100/1000/10000/25000 Ethernet"): the fastest one decides. "other"
    when the switch says none."""
    named = [int(n) for n in _NUMBER.findall(hardware.split("Ethernet")[0])]
    top = max(named) if named else bandwidth_bits // 1_000_000
    if top >= 400_000:
        return "400gbase-x-qsfpdd"
    if top >= 100_000:
        return "100gbase-x-qsfp28"
    if top >= 50_000:
        return "50gbase-x-sfp28"
    if top >= 40_000:
        return "40gbase-x-qsfpp"
    if top >= 25_000:
        return "25gbase-x-sfp28"
    if top >= 10_000:
        return "10gbase-x-sfpp"
    if top >= 1_000:
        return "1000base-t" if "10/100/1000" in hardware else "1000base-x-sfp"
    if top >= 100:
        return "100base-tx"
    return "other"


def speed_kbps(port: Port) -> int | None:
    """A port's speed for NetBox, in kilobits per second: what the link runs while it is up,
    otherwise the speed set on it; None for a port that is down on automatic speed (NetBox
    keeps what it has)."""
    if port.up and port.bandwidth_bits > 0:
        return port.bandwidth_bits // 1000
    match = _SPEED.fullmatch(port.status_speed.strip())
    if match is None:
        return None
    number = int(match.group(1))
    return number * 1_000_000 if match.group(2).upper() == "G" else number * 1000


def _mtu(value: str) -> int | None:
    return int(value) if value.isdigit() and 1 <= int(value) <= 65536 else None


def _vrf(l3: L3Interface | None) -> str:
    return "" if l3 is None or l3.vrf in ("", "default") else l3.vrf


def _port_facts(
    port: Port, vlans: VlanView, routed: L3Interface | None, lag: str
) -> InterfaceFacts:
    layer = ""
    untagged: int | None = None
    tagged: tuple[int, ...] = ()
    everything = False
    switchport = vlans.ports.get(port.name)
    if switchport is not None:
        if not switchport.switchport:
            layer = "routed"
        elif switchport.mode == "access":
            layer, untagged = "access", switchport.access_vlan
        elif switchport.mode == "trunk":
            layer, untagged = "trunk", switchport.native_vlan
            everything = switchport.allowed == ALL_VLANS
            if not everything:
                tagged = tuple(sorted(switchport.allowed - {switchport.native_vlan}))
    return InterfaceFacts(
        name=port.name,
        kind="port",
        type=interface_type(port.hardware, port.bandwidth_bits),
        description=port.description,
        enabled=port.admin_up,
        mtu=_mtu(port.mtu),
        speed=speed_kbps(port),
        layer=layer,
        untagged_vid=untagged,
        tagged_vids=tagged,
        all_vlans=everything,
        vrf=_vrf(routed),
        lag=lag,
    )


def _items(inventory: Any) -> tuple[ItemFacts, ...]:
    """The inventory rows that are not the chassis, as inventory items."""
    if not isinstance(inventory, dict):
        return ()
    chassis = chassis_row(inventory)
    found: dict[str, ItemFacts] = {}
    for row in rows(inventory, "TABLE_inv", "ROW_inv"):
        name = text(row.get("name")).strip('"').strip()[:ITEM_NAME_MAX]
        if not name or row is chassis or name.lower() in found:
            continue
        serial = text(row.get("serialnum")).strip()
        found[name.lower()] = ItemFacts(
            name=name,
            part_id=text(row.get("productid")).strip()[:ITEM_FIELD_MAX],
            serial="" if serial.upper() == "N/A" else serial[:ITEM_FIELD_MAX],
            description=text(row.get("desc")).strip('"').strip()[:DESCRIPTION_MAX],
        )
    return tuple(found.values())


def build_facts(
    hostname: Any,
    inventory: Any,
    ports: Sequence[Port],
    vlans: VlanView,
    routing: RoutingView,
    channels: ChannelView,
) -> Facts:
    """What NetBox should hold about a switch, from what NXray read of it."""
    name = text(hostname.get("hostname")).strip() if isinstance(hostname, dict) else ""
    chassis = chassis_row(inventory)
    serial = text(chassis.get("serialnum")).strip()
    device = DeviceFacts(
        name=name,
        model=text(chassis.get("productid")).strip(),
        serial="" if serial.upper() == "N/A" else serial,
    )
    routed = {i.name: i for i in routing.routed_ports}
    member_of = {m.port: c.name for c in channels.channels for m in c.members}
    interfaces = [
        _port_facts(p, vlans, routed.get(p.name), member_of.get(p.name, "")) for p in ports
    ]
    for channel in channels.channels:
        interfaces.append(
            InterfaceFacts(
                name=channel.name,
                kind="lag",
                type="lag",
                description=channel.description,
                vrf=_vrf(routed.get(channel.name)),
            )
        )
    for svi in routing.vlan_interfaces:
        interfaces.append(
            InterfaceFacts(
                name=svi.name,
                kind="svi",
                type="virtual",
                description=svi.description,
                enabled=svi.admin_up,
                mtu=svi.mtu,
                vrf=_vrf(svi),
            )
        )
    addresses = [
        AddressFacts(a.text, i.name, _vrf(i), a.secondary)
        for i in routing.interfaces
        for a in i.addresses
    ]
    return Facts(
        device=device,
        vlans=tuple(VlanFacts(v.id, v.name or f"VLAN{v.id:04d}") for v in vlans.vlans),
        interfaces=tuple(interfaces),
        addresses=tuple(addresses),
        items=_items(inventory),
    )


def read_facts(client: NxapiClient) -> Facts:
    """Read a switch for a sync: its name and inventory, ports, VLANs, addresses and port
    channels. ``show`` commands only."""
    hostname, inventory = client.show("show hostname", "show inventory")
    return build_facts(
        hostname,
        inventory,
        load_ports(client),
        load_vlans(client),
        load_routing(client),
        load_channels(client),
    )


# ---- what a run did -----------------------------------------------------------------


@dataclass
class Tally:
    """How many objects of one kind a sync made, changed and found right."""

    made: int = 0
    changed: int = 0
    same: int = 0

    def words(self) -> str:
        parts = [
            f"{number} {what}"
            for number, what in (
                (self.made, "made"),
                (self.changed, "changed"),
                (self.same, "already right"),
            )
            if number
        ]
        return ", ".join(parts) or "nothing to do"


@dataclass
class Report:
    """What ``sync_facts`` did, and what it could not."""

    tallies: dict[str, Tally] = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)

    def tally(self, kind: str) -> Tally:
        return self.tallies.setdefault(kind, Tally())

    @property
    def summary(self) -> str:
        return "\n".join(f"{kind}: {tally.words()}" for kind, tally in self.tallies.items())


@dataclass(frozen=True)
class SyncResult:
    """The outcome of one sync of one switch, as kept and shown."""

    switch_id: int
    finished_at: float
    ok: bool
    summary: str
    problems: tuple[str, ...] = ()


# ---- writing to NetBox --------------------------------------------------------------


def _plain(value: Any) -> Any:
    """A field as NetBox reports it, boiled down to what NXray compares: a choice is its
    ``value``, a related object its ``id``, a list of them sorted."""
    if isinstance(value, dict):
        if "value" in value:
            return value["value"]
        if "id" in value:
            return value["id"]
    if isinstance(value, list):
        return sorted(_plain(item) for item in value)
    return value


def _differs(current: Any, wanted: Any) -> bool:
    now = _plain(current)
    if isinstance(wanted, str) or isinstance(now, str):
        return (now or "") != (wanted or "")
    if isinstance(wanted, list):
        return sorted(now or []) != sorted(wanted)
    return now != wanted


def _changes(current: dict[str, Any], wanted: dict[str, Any]) -> dict[str, Any]:
    """The fields of ``wanted`` that ``current`` (an object NetBox sent) does not hold."""
    return {key: value for key, value in wanted.items() if _differs(current.get(key), value)}


def _major(version: str) -> int:
    match = re.match(r"\d+", version)
    return int(match.group()) if match else 4


def _get_or_create(
    nb: NetBoxClient,
    path: str,
    field_name: str,
    value: str,
    body: dict[str, Any],
    **filters: Any,
) -> dict[str, Any]:
    """The object at ``path`` whose ``field_name`` is ``value`` (any letter case, and
    matching ``filters``), made from ``body`` when NetBox has none."""
    found = nb.get_all(path, **{f"{field_name}__ie": value}, **filters)
    return found[0] if found else nb.make_one(path, body)


def _device(
    nb: NetBoxClient, facts: DeviceFacts, settings: NetBoxSettings, report: Report
) -> dict[str, Any]:
    """The device in NetBox: found, or made when allowed; its serial number kept right."""
    if not facts.name:
        raise NetBoxError(
            "The switch gave no host name, so there is nothing to find it by in NetBox."
        )
    found = nb.get_all("/dcim/devices/", name__ie=facts.name)
    if not found and facts.serial:
        found = nb.get_all("/dcim/devices/", serial=facts.serial)
    if len(found) > 1:
        raise NetBoxError(
            f"NetBox has {len(found)} devices that match {facts.name}. Leave one of them for "
            "the sync, or rename the others."
        )
    tally = report.tally("Device")
    if found:
        device = found[0]
        wanted = {"serial": facts.serial[:ITEM_FIELD_MAX]} if facts.serial else {}
        changes = _changes(device, wanted)
        if changes:
            device = {**device, **nb.update("/dcim/devices/", [{"id": device["id"], **changes}])[0]}
            tally.changed += 1
        else:
            tally.same += 1
        return device
    if not settings.create_devices:
        raise NetBoxError(
            f"NetBox has no device named {facts.name}. Make it there, or tick Make the device "
            "when NetBox has none on the Settings page."
        )
    if not facts.model:
        raise NetBoxError("The switch gave no model, which NetBox needs to make the device.")
    manufacturer = _get_or_create(
        nb,
        "/dcim/manufacturers/",
        "name",
        MANUFACTURER,
        {"name": MANUFACTURER, "slug": slugify(MANUFACTURER)},
    )
    device_type = _get_or_create(
        nb,
        "/dcim/device-types/",
        "model",
        facts.model,
        {"manufacturer": manufacturer["id"], "model": facts.model, "slug": slugify(facts.model)},
        manufacturer_id=manufacturer["id"],
    )
    site = _get_or_create(
        nb,
        "/dcim/sites/",
        "name",
        settings.site,
        {"name": settings.site, "slug": slugify(settings.site), "status": "active"},
    )
    role = _get_or_create(
        nb,
        "/dcim/device-roles/",
        "name",
        settings.role,
        {"name": settings.role, "slug": slugify(settings.role), "color": "9e9e9e"},
    )
    # NetBox 4 calls the device's role "role"; before that it was "device_role".
    role_field = "role" if _major(nb.version()) >= 4 else "device_role"
    device = nb.make_one(
        "/dcim/devices/",
        {
            "name": facts.name,
            "device_type": device_type["id"],
            role_field: role["id"],
            "site": site["id"],
            "status": "active",
            **({"serial": facts.serial[:ITEM_FIELD_MAX]} if facts.serial else {}),
        },
    )
    tally.made += 1
    return device


def _site_id(device: dict[str, Any]) -> int | None:
    site = device.get("site")
    return site.get("id") if isinstance(site, dict) else None


def _vlans(
    nb: NetBoxClient, device: dict[str, Any], facts: Facts, report: Report
) -> dict[int, int]:
    """Make the switch's VLANs in the device's site and keep their names right. VLAN number
    to NetBox's id for every VLAN there now."""
    site = _site_id(device)
    existing = {int(v["vid"]): v for v in nb.get_all("/ipam/vlans/", site_id=site)}
    tally = report.tally("VLANs")
    make: list[dict[str, Any]] = []
    change: list[dict[str, Any]] = []
    for vlan in facts.vlans:
        name = vlan.name[:VLAN_NAME_MAX]
        known = existing.get(vlan.vid)
        if known is None:
            make.append({"vid": vlan.vid, "name": name, "site": site, "status": "active"})
        elif _differs(known.get("name"), name):
            change.append({"id": known["id"], "name": name})
        else:
            tally.same += 1
    for made in nb.create("/ipam/vlans/", make):
        existing[int(made["vid"])] = made
    nb.update("/ipam/vlans/", change)
    tally.made += len(make)
    tally.changed += len(change)
    return {vid: vlan["id"] for vid, vlan in existing.items()}


def _vrfs(nb: NetBoxClient, names: set[str], report: Report) -> dict[str, int]:
    """NetBox's id for each VRF the switch uses, making the ones it lacks."""
    found: dict[str, int] = {}
    tally = report.tally("VRFs")
    for name in sorted(names):
        known = nb.get_all("/ipam/vrfs/", name__ie=name)
        if known:
            tally.same += 1
            found[name] = known[0]["id"]
        else:
            found[name] = nb.make_one("/ipam/vrfs/", {"name": name})["id"]
            tally.made += 1
    return found


def _managed_fields(
    wanted: InterfaceFacts, vlan_ids: dict[int, int], vrf_ids: dict[str, int]
) -> dict[str, Any]:
    """The fields of an interface that the sync keeps right, with NetBox's ids."""
    fields: dict[str, Any] = {"description": wanted.description[:DESCRIPTION_MAX]}
    if wanted.enabled is not None:
        fields["enabled"] = wanted.enabled
    if wanted.mtu is not None:
        fields["mtu"] = wanted.mtu
    if wanted.speed is not None:
        fields["speed"] = wanted.speed
    fields["vrf"] = vrf_ids.get(wanted.vrf) if wanted.vrf else None
    if wanted.layer == "access":
        fields.update(
            mode="access", untagged_vlan=vlan_ids.get(wanted.untagged_vid or 0), tagged_vlans=[]
        )
    elif wanted.layer == "trunk":
        tagged = [vlan_ids[vid] for vid in wanted.tagged_vids if vid in vlan_ids]
        fields.update(
            mode="tagged-all" if wanted.all_vlans else "tagged",
            untagged_vlan=vlan_ids.get(wanted.untagged_vid or 0),
            tagged_vlans=[] if wanted.all_vlans else tagged,
        )
    elif wanted.layer == "routed":
        fields.update(mode=None, untagged_vlan=None, tagged_vlans=[])
    return fields


def _interfaces(
    nb: NetBoxClient,
    device: dict[str, Any],
    facts: Facts,
    vlan_ids: dict[int, int],
    vrf_ids: dict[str, int],
    report: Report,
) -> dict[str, int]:
    """Make the switch's interfaces on the device and keep their fields right. Interface
    name (lower case) to NetBox's id for every interface there now."""
    tally = report.tally("Interfaces")
    current = {
        i["name"].lower(): i for i in nb.get_all("/dcim/interfaces/", device_id=device["id"])
    }
    before = set(current)
    fields = {w.name: _managed_fields(w, vlan_ids, vrf_ids) for w in facts.interfaces}
    make = [
        {
            "device": device["id"],
            "name": w.name,
            "type": w.type,
            **({"enabled": True} if w.enabled is None else {}),
            **fields[w.name],
        }
        for w in facts.interfaces
        if w.name.lower() not in current
    ]
    for made in nb.create("/dcim/interfaces/", make):
        current[made["name"].lower()] = made
    tally.made += len(make)
    # The port channel a port belongs to needs the port channel's id, so it goes in now.
    made_names = {w.name.lower() for w in facts.interfaces} - set(before)
    change: list[dict[str, Any]] = []
    for wanted in facts.interfaces:
        known = current.get(wanted.name.lower())
        if known is None:
            continue
        keep = dict(fields[wanted.name])
        if wanted.kind == "port":
            lag = current.get(wanted.lag.lower()) if wanted.lag else None
            keep["lag"] = lag["id"] if lag else None
        changes = _changes(known, keep)
        if changes:
            change.append({"id": known["id"], **changes})
        # An interface made just now counts once, as made, even when its port channel is
        # set in a second request.
        if wanted.name.lower() in made_names:
            continue
        if changes:
            tally.changed += 1
        else:
            tally.same += 1
    nb.update("/dcim/interfaces/", change)
    return {name: i["id"] for name, i in current.items()}


def _addresses(
    nb: NetBoxClient,
    device: dict[str, Any],
    facts: Facts,
    interface_ids: dict[str, int],
    vrf_ids: dict[str, int],
    report: Report,
) -> None:
    """Make the switch's IP addresses and assign them to its interfaces."""
    tally = report.tally("IP addresses")
    on_device = nb.get_all("/ipam/ip-addresses/", device_id=device["id"])
    make: list[dict[str, Any]] = []
    change: list[dict[str, Any]] = []
    for wanted in facts.addresses:
        interface = interface_ids.get(wanted.interface.lower())
        if interface is None:
            continue
        vrf = vrf_ids.get(wanted.vrf) if wanted.vrf else None
        known = _find_address(on_device, wanted.address, vrf)
        if known is None:
            elsewhere = _find_address(
                nb.get_all("/ipam/ip-addresses/", address=wanted.address), wanted.address, vrf
            )
            if elsewhere is not None and elsewhere.get("assigned_object_id") is not None:
                report.problems.append(
                    f"{wanted.address} is already on another interface in NetBox, so it was "
                    "left there."
                )
                continue
            known = elsewhere
        if known is None:
            make.append(
                {
                    "address": wanted.address,
                    "status": "active",
                    "vrf": vrf,
                    "assigned_object_type": "dcim.interface",
                    "assigned_object_id": interface,
                    **({"role": "secondary"} if wanted.secondary else {}),
                }
            )
        elif (
            known.get("assigned_object_type") != "dcim.interface"
            or known.get("assigned_object_id") != interface
        ):
            change.append(
                {
                    "id": known["id"],
                    "assigned_object_type": "dcim.interface",
                    "assigned_object_id": interface,
                }
            )
        else:
            tally.same += 1
    nb.create("/ipam/ip-addresses/", make)
    nb.update("/ipam/ip-addresses/", change)
    tally.made += len(make)
    tally.changed += len(change)


def _find_address(
    candidates: Sequence[dict[str, Any]], address: str, vrf: int | None
) -> dict[str, Any] | None:
    """The NetBox address ``address`` in the VRF with this id (None: the global table)."""
    for item in candidates:
        if _same_address(str(item.get("address", "")), address) and _plain(item.get("vrf")) == vrf:
            return item
    return None


def _same_address(first: str, second: str) -> bool:
    """Whether two ``address/prefix`` texts are the same address (an IPv6 one may be written
    in capitals or in full)."""
    try:
        return ipaddress.ip_interface(first) == ipaddress.ip_interface(second)
    except ValueError:
        return first == second


def _inventory(nb: NetBoxClient, device: dict[str, Any], facts: Facts, report: Report) -> None:
    """Make the switch's inventory items and keep their part number, serial and text right."""
    tally = report.tally("Inventory items")
    current = {
        i["name"].lower(): i for i in nb.get_all("/dcim/inventory-items/", device_id=device["id"])
    }
    make: list[dict[str, Any]] = []
    change: list[dict[str, Any]] = []
    for item in facts.items:
        wanted = {"part_id": item.part_id, "serial": item.serial, "description": item.description}
        known = current.get(item.name.lower())
        if known is None:
            make.append({"device": device["id"], "name": item.name, "discovered": True, **wanted})
            continue
        changes = _changes(known, wanted)
        if changes:
            change.append({"id": known["id"], **changes})
        else:
            tally.same += 1
    nb.create("/dcim/inventory-items/", make)
    nb.update("/dcim/inventory-items/", change)
    tally.made += len(make)
    tally.changed += len(change)


def sync_facts(nb: NetBoxClient, facts: Facts, settings: NetBoxSettings) -> Report:
    """Write ``facts`` into NetBox. A failure to find or make the device stops the sync
    (``NetBoxError``); a failure of any later part is a problem in the report and the rest
    still runs."""
    report = Report()
    device = _device(nb, facts.device, settings, report)
    vlan_ids: dict[int, int] = {}
    vrf_ids: dict[str, int] = {}
    interface_ids: dict[str, int] = {}
    vrf_names = {i.vrf for i in facts.interfaces if i.vrf} | {
        a.vrf for a in facts.addresses if a.vrf
    }
    for label, step in (
        ("VLANs", lambda: vlan_ids.update(_vlans(nb, device, facts, report))),
        ("VRFs", lambda: vrf_ids.update(_vrfs(nb, vrf_names, report))),
        (
            "Interfaces",
            lambda: interface_ids.update(_interfaces(nb, device, facts, vlan_ids, vrf_ids, report)),
        ),
        ("IP addresses", lambda: _addresses(nb, device, facts, interface_ids, vrf_ids, report)),
        ("Inventory items", lambda: _inventory(nb, device, facts, report)),
    ):
        try:
            step()
        except NetBoxError as exc:
            report.problems.append(f"{label}: {exc}")
    return report


# ---- running it ---------------------------------------------------------------------


def store_result(conn: sqlite3.Connection, result: SyncResult) -> None:
    """Keep a switch's latest sync result (the one before it is replaced)."""
    conn.execute(
        "INSERT INTO netbox_sync_result (switch_id, finished_at, ok, summary, problems) "
        "VALUES (?, ?, ?, ?, ?) ON CONFLICT (switch_id) DO UPDATE SET "
        "finished_at = excluded.finished_at, ok = excluded.ok, summary = excluded.summary, "
        "problems = excluded.problems",
        (
            result.switch_id,
            result.finished_at,
            int(result.ok),
            result.summary,
            "\n".join(result.problems),
        ),
    )
    conn.commit()


def load_results(conn: sqlite3.Connection) -> dict[int, SyncResult]:
    """The latest sync result of every switch that has had one, by switch id."""
    return {
        row["switch_id"]: SyncResult(
            row["switch_id"],
            row["finished_at"],
            bool(row["ok"]),
            row["summary"],
            tuple(line for line in row["problems"].split("\n") if line),
        )
        for row in conn.execute("SELECT * FROM netbox_sync_result")
    }


def sync_switch(
    settings: Settings,
    switch_id: int,
    *,
    nxapi_transport: httpx.BaseTransport | None = None,
    netbox_transport: httpx.BaseTransport | None = None,
    now: Callable[[], float] = time.time,
) -> SyncResult | None:
    """Sync one switch into NetBox and keep the result. None when another sync is running
    (nothing is done and nothing kept)."""
    if not _RUNNING.acquire(blocking=False):
        return None
    try:
        result = _run(settings, switch_id, nxapi_transport, netbox_transport, now)
        with open_db(settings.db_path) as conn:
            store_result(conn, result)
        return result
    finally:
        _RUNNING.release()


def _run(
    settings: Settings,
    switch_id: int,
    nxapi_transport: httpx.BaseTransport | None,
    netbox_transport: httpx.BaseTransport | None,
    now: Callable[[], float],
) -> SyncResult:
    def failed(reason: str) -> SyncResult:
        return SyncResult(switch_id, now(), False, "", (reason,))

    with open_db(settings.db_path) as conn:
        netbox = load_netbox_settings(conn)
        token = netbox_token(conn, settings.secret_key)
        try:
            target = load_target(conn, switch_id, settings.secret_key)
        except LookupError:
            return failed("This switch is not set up any more.")
        except DecryptionError:
            return failed(KEY_CHANGED_MESSAGE)
    if not netbox.configured or not token:
        return failed("NetBox is not set up: give its address and an API token.")
    try:
        status, facts = read_switch(target, read_facts, nxapi_transport)
    except Exception:
        log.exception("reading switch %d for the NetBox sync failed", switch_id)
        return failed("Unexpected error reading the switch, see NXray's log.")
    if facts is None:
        return failed(f"Cannot read the switch: {status.message}")
    try:
        with NetBoxClient(
            netbox.url, token, verify=netbox.verify_tls, transport=netbox_transport
        ) as nb:
            report = sync_facts(nb, facts, netbox)
    except NetBoxError as exc:
        return failed(str(exc))
    except Exception:
        log.exception("the NetBox sync of switch %d failed", switch_id)
        return failed("Unexpected error, see NXray's log.")
    ok = not report.problems
    log.info(
        "synced switch %d into NetBox: %s",
        switch_id,
        "ok" if ok else f"{len(report.problems)} problem(s)",
    )
    return SyncResult(switch_id, now(), ok, report.summary, tuple(report.problems))


def sync_all(
    settings: Settings,
    *,
    nxapi_transport: httpx.BaseTransport | None = None,
    netbox_transport: httpx.BaseTransport | None = None,
) -> list[SyncResult] | None:
    """Sync every switch NXray has. None when another sync is running."""
    with open_db(settings.db_path) as conn:
        ids = [c.id for c in list_connections(conn)]
    if not ids:
        return []
    results: list[SyncResult] = []
    for switch_id in ids:
        result = sync_switch(
            settings, switch_id, nxapi_transport=nxapi_transport, netbox_transport=netbox_transport
        )
        if result is None:
            break
        results.append(result)
    return results or None


def due_switches(conn: sqlite3.Connection, now: float) -> list[int]:
    """The switches whose automatic sync is due: the sync is on a schedule and set up, and the
    last one is older than the schedule (a failed one, older than ``RETRY_SECONDS``)."""
    netbox = load_netbox_settings(conn)
    if not netbox.configured or not netbox.interval:
        return []
    results = load_results(conn)
    due = []
    for connection in list_connections(conn):
        last = results.get(connection.id)
        wait = netbox.interval if last is None or last.ok else min(netbox.interval, RETRY_SECONDS)
        if last is None or now - last.finished_at >= wait:
            due.append(connection.id)
    return due


def start_netbox_scheduler(
    settings: Settings,
    nxapi_transport: Callable[[], httpx.BaseTransport | None] = lambda: None,
    netbox_transport: Callable[[], httpx.BaseTransport | None] = lambda: None,
) -> threading.Event:
    """Run the syncs that are due, on a thread of their own so a slow NetBox never holds up
    the history sampler, until the returned event is set."""
    stop = threading.Event()

    def _loop() -> None:
        if stop.wait(START_DELAY_SECONDS):
            return
        while not stop.is_set():
            try:
                with open_db(settings.db_path) as conn:
                    due = due_switches(conn, time.time())
                for switch_id in due:
                    if stop.is_set():
                        break
                    sync_switch(
                        settings,
                        switch_id,
                        nxapi_transport=nxapi_transport(),
                        netbox_transport=netbox_transport(),
                    )
            except Exception:
                log.exception("the NetBox schedule failed")
            stop.wait(CHECK_SECONDS)

    threading.Thread(target=_loop, daemon=True, name="netbox-sync").start()
    return stop
