"""Tables as CSV downloads: the Ports page, the MAC address and ARP tables and the
CDP/LLDP neighbors (the Activity page's own download uses ``csv_text`` too).

Every download is what its page shows, read the same way, as plain values (a port's
speed as the switch words it, a rate in bits per second) so a spreadsheet can sort
and add them up.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable, Mapping, Sequence

from fastapi.responses import Response

from app.neighbors import ArpEntry, MacEntry, Neighbor
from app.ports import Port


def csv_text(header: Sequence[str], rows: Iterable[Sequence[object]]) -> str:
    """A header line and the rows as CSV text. A cell that starts with = + - or @ gets a
    quote in front, so a spreadsheet does not run it as a formula (a port description or a
    neighbor's name is text somebody else typed)."""
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(header)
    for row in rows:
        writer.writerow(
            "'" + cell if isinstance(cell, str) and cell and cell[0] in "=+-@" else cell
            for cell in row
        )
    return out.getvalue()


def csv_response(text: str, filename: str) -> Response:
    """The CSV as a file for the browser to save."""
    return Response(
        text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def ports_csv(ports: Iterable[Port], channels: Mapping[str, str]) -> str:
    """The ports as CSV, with the port-channel each is in (``channels``, "" for none)
    and what is plugged into it."""
    return csv_text(
        [
            "port",
            "description",
            "state",
            "admin_state",
            "speed",
            "vlan",
            "mode",
            "port_channel",
            "in_bits_per_second",
            "out_bits_per_second",
            "errors",
            "link_resets",
            "transceiver_type",
            "transceiver_vendor",
            "transceiver_part_number",
            "transceiver_serial",
        ],
        (
            [
                port.name,
                port.description,
                "up" if port.up else "down",
                "up" if port.admin_up else "down",
                port.speed,
                port.vlan,
                port.mode,
                channels.get(port.name, ""),
                port.in_bits_per_second,
                port.out_bits_per_second,
                port.errors,
                port.link_resets,
                port.transceiver.type,
                port.transceiver.vendor,
                port.transceiver.part_number,
                port.transceiver.serial,
            ]
            for port in ports
        ),
    )


def macs_csv(macs: Iterable[MacEntry]) -> str:
    """The MAC address table as CSV."""
    return csv_text(
        ["mac_address", "vlan", "type", "port", "maker"],
        ([mac.mac, mac.vlan, mac.kind, mac.port, mac.maker_text] for mac in macs),
    )


def arp_csv(arps: Iterable[ArpEntry]) -> str:
    """The ARP table as CSV."""
    return csv_text(
        ["ipv4_address", "mac_address", "interface", "port", "vrf", "age"],
        ([arp.ip, arp.mac, arp.interface, arp.port, arp.vrf, arp.age] for arp in arps),
    )


def neighbors_csv(neighbors: Iterable[Neighbor]) -> str:
    """The CDP and LLDP neighbors as CSV."""
    return csv_text(
        [
            "protocol",
            "port",
            "name",
            "remote_port",
            "platform",
            "ipv4_address",
            "capabilities",
            "vlan",
            "software",
            "hold_seconds",
        ],
        (
            [
                n.protocol,
                n.local_port,
                n.name,
                n.remote_port,
                n.platform,
                n.address,
                n.capabilities,
                n.vlan,
                n.software,
                "" if n.hold_seconds is None else n.hold_seconds,
            ]
            for n in neighbors
        ),
    )
