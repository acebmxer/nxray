"""The menu: every page in the side menu, in the order the menu draws them.

One list for the menu (``app/templates/base.html``) and for the search box
(``app/search.py``), so a page added here shows in both.
"""

from __future__ import annotations

from typing import NamedTuple


class NavItem(NamedTuple):
    """One page in the menu: its group, address, words, icon, the address prefix that
    lights it, and whether only admins see it."""

    group: str
    url: str
    words: str
    icon: str
    prefix: str
    admin_only: bool


GROUPS = ("Monitor", "Configure", "Switch", "Admin")

NAV = (
    NavItem("Monitor", "/", "Dashboard", "dashboard", "/", False),
    NavItem("Monitor", "/ports", "Ports", "ports", "/ports", False),
    NavItem("Monitor", "/neighbors", "Neighbors", "neighbors", "/neighbors", False),
    NavItem("Monitor", "/health-check", "Health check", "dashboard", "/health-check", False),
    NavItem("Monitor", "/changes", "Changes", "history", "/changes", False),
    NavItem("Monitor", "/messages", "Messages", "alerts", "/messages", False),
    NavItem("Monitor", "/history", "History", "history", "/history", False),
    NavItem("Monitor", "/traffic", "Traffic", "traffic", "/traffic", False),
    NavItem("Monitor", "/alerts", "Alerts", "alerts", "/alerts", True),
    NavItem("Configure", "/vlans", "VLANs", "vlans", "/vlans", False),
    NavItem("Configure", "/private-vlans", "Private VLANs", "vlans", "/private-vlans", False),
    NavItem("Configure", "/vtp", "VTP", "vlans", "/vtp", False),
    NavItem("Configure", "/igmp-snooping", "IGMP snooping", "vlans", "/igmp-snooping", False),
    NavItem("Configure", "/vmtracker", "VM Tracker", "vlans", "/vmtracker", False),
    NavItem("Configure", "/evb", "Edge Virtual Bridging", "vlans", "/evb", False),
    NavItem(
        "Configure",
        "/interface-settings",
        "Interface settings",
        "ports",
        "/interface-settings",
        False,
    ),
    NavItem("Configure", "/port-channels", "Port-channels", "channels", "/port-channels", False),
    NavItem("Configure", "/flexlink", "Flex Links", "channels", "/flexlink", False),
    NavItem("Configure", "/vpc", "vPC", "channels", "/vpc", False),
    NavItem("Configure", "/vxlan", "VXLAN", "channels", "/vxlan", False),
    NavItem("Configure", "/trm", "Multicast over VXLAN", "channels", "/trm", False),
    NavItem(
        "Configure",
        "/tunnel-encryption",
        "VXLAN tunnel encryption",
        "channels",
        "/tunnel-encryption",
        False,
    ),
    NavItem("Configure", "/ngoam", "VXLAN OAM", "channels", "/ngoam", False),
    NavItem("Configure", "/monitor", "Monitor sessions", "channels", "/monitor", False),
    NavItem("Configure", "/ip-sla", "IP SLA", "traffic", "/ip-sla", False),
    NavItem(
        "Configure",
        "/system-settings",
        "Switch-wide settings",
        "traffic",
        "/system-settings",
        False,
    ),
    NavItem("Configure", "/twamp", "TWAMP server", "traffic", "/twamp", False),
    NavItem("Configure", "/rmon", "RMON", "traffic", "/rmon", False),
    NavItem("Configure", "/analytics", "Flow analytics", "traffic", "/analytics", False),
    NavItem("Configure", "/qos", "QoS", "channels", "/qos", False),
    NavItem("Configure", "/pfc", "Priority flow control", "channels", "/pfc", False),
    NavItem("Configure", "/copp", "Control-plane policing", "channels", "/copp", False),
    NavItem("Configure", "/spanning-tree", "Spanning tree", "stp", "/spanning-tree", False),
    NavItem("Configure", "/udld", "UDLD", "stp", "/udld", False),
    NavItem("Configure", "/errdisable", "Errdisable", "stp", "/errdisable", False),
    NavItem("Configure", "/routing", "Routing", "routing", "/routing", False),
    NavItem("Configure", "/loopbacks", "Loopbacks", "routing", "/loopbacks", False),
    NavItem("Configure", "/tunnels", "Tunnels", "routing", "/tunnels", False),
    NavItem("Configure", "/pbr", "Policy routing", "routing", "/pbr", False),
    NavItem("Configure", "/itd", "ITD", "routing", "/itd", False),
    NavItem("Configure", "/epbr", "Enhanced policy routing", "routing", "/epbr", False),
    NavItem("Configure", "/mpls", "MPLS", "routing", "/mpls", False),
    NavItem("Configure", "/nat", "NAT", "routing", "/nat", False),
    NavItem("Configure", "/track", "Tracked objects", "routing", "/track", False),
    NavItem("Configure", "/nbm", "Non-blocking multicast", "routing", "/nbm", False),
    NavItem(
        "Configure", "/routing/protocols", "Protocols", "protocols", "/routing/protocols", False
    ),
    NavItem("Configure", "/security/acls", "Security", "security", "/security", False),
    NavItem("Configure", "/dot1x", "802.1X", "security", "/dot1x", False),
    NavItem("Configure", "/features", "Features", "features", "/features", False),
    NavItem("Switch", "/switch-admin", "Switch admin", "switch-admin", "/switch-admin", False),
    NavItem("Switch", "/scheduler", "Scheduler", "switch-admin", "/scheduler", False),
    NavItem("Switch", "/eem", "EEM", "switch-admin", "/eem", False),
    NavItem("Switch", "/callhome", "Call Home", "switch-admin", "/callhome", False),
    NavItem("Switch", "/ptp", "PTP", "switch-admin", "/ptp", False),
    NavItem("Switch", "/telemetry", "Telemetry", "switch-admin", "/telemetry", False),
    NavItem(
        "Switch", "/programmability", "Programmability", "switch-admin", "/programmability", False
    ),
    NavItem("Switch", "/licensing", "Smart Licensing", "switch-admin", "/licensing", False),
    NavItem("Switch", "/maintenance", "Maintenance mode", "switch-admin", "/maintenance", False),
    NavItem("Switch", "/aaa", "AAA", "switch-admin", "/aaa", False),
    NavItem("Switch", "/pki", "SSH and certificates", "switch-admin", "/pki", False),
    NavItem("Switch", "/files", "Files", "switch-admin", "/files", False),
    NavItem("Switch", "/software", "Software", "switch-admin", "/software", False),
    NavItem("Switch", "/tech-support", "Tech support", "switch-admin", "/tech-support", False),
    NavItem("Switch", "/commands", "Commands", "switch-admin", "/commands", True),
    NavItem("Switch", "/on-switch", "NXray on the switch", "switch-admin", "/on-switch", True),
    NavItem("Switch", "/config", "Config", "config", "/config", True),
    NavItem("Switch", "/switch", "Switch", "switch", "/switch", True),
    NavItem("Admin", "/users", "Users", "users", "/users", True),
    NavItem("Admin", "/activity", "Activity", "activity", "/activity", True),
    NavItem("Admin", "/settings", "Settings", "settings", "/settings", True),
)
