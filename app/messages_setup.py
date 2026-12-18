"""Pointing the switch at NXray's syslog and SNMP trap listeners (#189).

The Switch admin page's "Send to NXray" forms ask for the lines this builds: the logging
server line (at level 5, notifications: the level the switch's own "configuration was
changed" line has) and the SNMP trap receiver line (version 2c, with the community NXray
holds on the Settings page, on the UDP port NXray listens on). Each line is built by the
Switch admin page's own description (``app/switch_admin.py``) from checked values, so
nothing here sends free text. NXray never changes the switch from the listener itself.
"""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass

from app.protocols import ProtocolChange
from app.switch_admin import build_admin_change
from app.switch_messages import MessageSettings

SYSLOG_LEVEL = "5"
DEFAULT_VRF = "management"


class SetupError(ValueError):
    """The switch cannot be pointed at NXray yet; the text says why and what to do."""


@dataclass(frozen=True)
class Step:
    """One change on the Switch admin page: what ``NxapiClient.configure_switch_admin``
    takes."""

    scope: str
    setting: str
    ident: dict[str, str]
    values: dict[str, str]

    def build(self) -> ProtocolChange:
        """The lines this step sends, checked."""
        return build_admin_change(self.scope, self.setting, "set", self.ident, self.values)


def default_address(*candidates: str | None) -> str:
    """The first of ``candidates`` that is one host's IPv4 address (the address the switch
    can reach NXray at), "" when none is."""
    for text in candidates:
        try:
            address = ipaddress.IPv4Address((text or "").strip())
        except ValueError:
            continue
        if not (address.is_loopback or address.is_unspecified):
            return str(address)
    return ""


def plan_send(
    what: str, address: str, vrf: str, settings: MessageSettings, community: str
) -> list[Step]:
    """The steps that make the switch send ``what`` ("syslog" or "traps") to NXray at
    ``address``, in ``vrf``. Raises ``SetupError`` when NXray is not listening for it, and
    ``ValueError`` for a value that cannot be used."""
    if what not in ("syslog", "traps"):
        raise SetupError("Choose syslog or SNMP traps.")
    address = address.strip()
    if not address:
        raise SetupError("Type the address the switch reaches NXray at.")
    if what == "syslog":
        if not settings.syslog_on:
            raise SetupError(
                "NXray is not listening for syslog yet: an NXray admin turns it on under "
                "Settings, Messages from the switch."
            )
        return [
            Step(
                "logging",
                "server_more",
                {"address": address},
                {
                    "level": SYSLOG_LEVEL,
                    "port": str(settings.syslog_port),
                    "secure": "",
                    "trustpoint": "",
                    "vrf": vrf,
                    "facility": "",
                },
            )
        ]
    if not settings.traps_on or not community:
        raise SetupError(
            "NXray is not listening for SNMP traps yet: an NXray admin turns it on under "
            "Settings, Messages from the switch."
        )
    steps = [
        Step(
            "snmp_host",
            "traps_more",
            {"address": address},
            {
                "kind": "traps",
                "version": "2c",
                "community": community,
                "udp_port": str(settings.traps_port),
            },
        )
    ]
    if vrf and vrf != "default":
        steps.append(Step("snmp_host", "vrf", {"address": address}, {"vrf": vrf}))
    return steps
