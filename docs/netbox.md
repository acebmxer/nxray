# NetBox: copying a switch into it

NXray can copy what it reads from each switch into your [NetBox](https://netboxlabs.com/),
so NetBox shows the switch as it really is without anyone typing it in twice. It writes to
NetBox's REST API with an API token you give it. The switch itself is only read (`show`
commands); nothing on it changes.

## Turning it on

1. In NetBox, make an **API token** (your user menu, API Tokens) for a user that may read and
   write devices, interfaces, VLANs, IP addresses, VRFs and inventory items. Tick *Write
   enabled* on a token that has that switch.
2. **Settings, NetBox** (an NXray admin): give NetBox's address (where NetBox itself is
   served, such as `https://netbox.example.com`, without `/api`), paste the token and press
   Save. The token is stored encrypted and never shown again.
3. Press **Test the connection**. NXray says which NetBox version answered, or why it could not
   (a wrong address, a refused token, a certificate it cannot check).
4. Press **Sync now**. The table under the buttons says, for each switch, when it last synced
   and for each kind of object how many were made, changed and already right.

To run the sync by itself, choose *Every hour* or *Every day* under **Sync** and Save. A run
that failed is tried again after 15 minutes. Every switch NXray has is synced.

**Check NetBox's certificate** is on by default. Untick it only when NetBox uses a certificate
of your own that NXray does not know.

## What is copied

| In NetBox | From the switch |
| --- | --- |
| **Device** | Found by the switch's host name (any letter case), or by its serial number when no device has that name. Its **serial number** is kept right. |
| **VLANs** | Number and name, in the device's site. |
| **Interfaces** | Every Ethernet port, port-channel and VLAN interface: description, on or off, MTU, speed, VRF. A switched port also gets its mode (access, tagged, or tagged-all for a trunk that carries every VLAN) with its untagged and tagged VLANs; a routed port has none. A port in a port-channel is made a member of it. |
| **IP addresses** | The addresses on VLAN interfaces, routed ports and routed port-channels, assigned to those interfaces, with their VRF. A secondary address gets the *secondary* role. |
| **VRFs** | Each VRF the switch uses that NetBox does not know, by name. |
| **Inventory items** | What `show inventory` lists besides the chassis: the module, the power supplies, the fans. Marked as discovered. |

Not copied: the management interface (`mgmt0`) and its address, the interface MAC addresses,
the platform and software version, cables and neighbors, and anything about the routes, BGP,
VXLAN or QoS configuration.

## What a sync never does

- **It never deletes anything in NetBox.** A VLAN, interface, address or inventory item that
  left the switch stays in NetBox until someone removes it there.
- **It does not take an IP address that NetBox already gave to another device's interface.**
  The address is left where it is and the sync reports it as a problem.
- **It does not change a device's site, role, device type or status** once the device exists,
  and it does not change an interface's *type* (its connector) after making it, so what you set
  by hand there stays.
- **It does not make a device unless you allow it.** Without **Make the device when NetBox
  has none**, a switch NetBox has no device for is reported as a problem and nothing is written.

For the fields in the table the switch is the truth: a description or MTU edited in NetBox is
put back at the next sync.

## Making the device

With **Make the device when NetBox has none** ticked, NXray makes the device when it finds
none, with the **site** and **device role** named on the Settings page (a site or role with
that name is made too when NetBox has none), the manufacturer **Cisco** and a device type
named after the switch's model (for example `N9K-C92160YC-X`), and the status *active*. A device
NetBox already has keeps whatever site, role and status it has.

## Interface types

An interface is made with a type taken from the fastest speed the port says it can run:
`25gbase-x-sfp28`, `100gbase-x-qsfp28`, `10gbase-x-sfpp`, `40gbase-x-qsfpp`, `1000base-t`,
`1000base-x-sfp`, `100base-tx`; a port-channel is `lag`, a VLAN interface `virtual`, anything
else `other`. Change the type in NetBox when the port holds a different module; the sync leaves it.

## Speed

NetBox's *speed* is set to what the link runs while it is up, and to the speed configured on the
port while it is down. A port that is down on automatic speed keeps whatever NetBox has.

## NetBox versions

Written for NetBox 4 (the device's *role* field); NetBox 3's *device role* is used when the
version it reports is below 4. A NetBox that does not know a field NXray sends (for example
`tagged-all` on an old version) answers with an error, which the sync lists as a problem for
that kind of object while it carries on with the rest.

**Tried against NXray's pretend switch and a pretend NetBox only**, not against a real NetBox:
if NetBox answers something the sync does not expect, the problem it shows is NetBox's own
words.
