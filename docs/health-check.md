# Health check

[← back to the README](../README.md)

The **Health check** page (Monitor menu, every role) reads the switch with NXray's own account and
lists ten common weak settings. Each line says what was found, why it matters, and links to the
NXray page that changes it. Nothing is changed on the switch.

## The checks

| Check | Pass | Warning | Fail | Fix it on |
| --- | --- | --- | --- | --- |
| NTP is set and the clock follows it | the clock follows a server | a server is set, the clock follows none yet | no server is set | Switch admin |
| A logging server is set | one is set | none | | Switch admin |
| Telnet is off | off | | on | Features |
| SNMP communities are not default or open | none, or private names that only read | a community that can change the switch | a default name (public, private, cisco and a few more) | Switch admin |
| The configuration is saved | running and saved are the same | they differ | | Config |
| A login banner is set | set | none | | Switch admin |
| Passwords must be strong | strength check on | | `no password strength-check` | Switch-wide settings |
| Unused ports are shut down and parked | every port without a link is shut and not in VLAN 1 | some are on, or shut but still in VLAN 1 | | Ports |
| A spanning-tree root is chosen | a bridge priority is set | none | | Spanning tree |
| Every NXray admin uses two-factor sign-in | all do | an admin does not | | Account |

A check shows **Could not check** when the switch would not show what it needs: NXray's account
may not read the running configuration until the role is brought up to date on the Switch page.

Decided with the feature: *fail* is a known risk or a clock that cannot be trusted; *warning* is a
good habit missing. "Unused" means a port with no link. VLAN 1 stands in for "a parking VLAN":
NXray cannot know which VLAN is yours, so it flags a shut port that is still in the one VLAN every
port starts in. A home switch with every port in VLAN 1 will therefore show this warning until the
unused ports are moved.

## The Dashboard

The history reader already reads the running
configuration and the ports. About every 15 minutes it makes one more read (NTP, features, the
saved configuration), runs the checks and stores how many fail. While at least one fails, the
Needs attention box on the Dashboard has a line naming them, linked to this page; dismissing it
shows it again if a different check starts failing. Opening the page runs the checks fresh.
