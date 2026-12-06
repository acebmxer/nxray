# Security policy

## Supported versions

| Version | Supported |
| --- | --- |
| Latest release | :white_check_mark: |
| Older tags | :x: |

NXray is pre-1.0 and under active development. Fixes go into the next release
rather than being backported.

## Threat model

Read this before deciding where to run NXray.

**What it holds.** Once a switch is set up, the login of its own account on
the switch, encrypted with a key derived from `NXRAY_SECRET_KEY` (or the
generated `secret_key` file on the data volume). The two-factor keys of
NXray accounts that turned two-factor sign-in on are encrypted the same way.
With built-in HTTPS on, its private key is on the data volume too
(`/data/tls/key.pem`, readable by the container user only).
When alerts are set up, the SMTP password and each webhook's URL and signing
secret are encrypted the same way (a Slack or Discord webhook URL is itself
the password, so the Alerts page shows only its host); the mail server, the
addresses and what is alerted on are not.
It also keeps 30 days of history in its database, unencrypted: temperatures,
power, fan speed, CPU and memory use, and each port's traffic rate and error
counts (no addresses, no packet contents).
NXray's switch account starts
read-only (`network-operator`). Once port changes are turned on it also has
the `nxray-ports` role: on the front-panel Ethernet ports it may turn a port
on or off, set or remove its description, set its mode (access or trunk)
and VLANs, and set its speed, MTU, FEC, flow control, storm control and layer
(switched, or routed with an IPv4 address), and turn CDP and LLDP on or off
on them; it may put them into port-channels and take them out (`channel-group
*`, `no channel-group`) and set their LACP rate and priority, and on every
port-channel it may do the same port settings and set its LACP minimum links
or delete it (`no interface port-channel *`); it may split a 100G port into
four and join it again; it may
create, name and delete VLANs; it may turn any switch feature on or off
(`feature *`, `no feature *`); it may set the MAC address aging time, add
and remove static MAC addresses and clear learned ones (`mac address-table
aging-time *`, `mac address-table static *`, `clear mac address-table
dynamic`); it may set the switch's LACP priority (`lacp system-priority *`);
it may make, change and delete VLAN interfaces of VLANs 1 to 254 and put
IPv4 and IPv6 addresses on them and on routed ports; it may make and delete
VRFs and move VLAN interfaces and routed ports between them (`vrf context
*`, `no vrf context *`, `vrf member *`, `no vrf member *`); it may add and
remove IPv4 and IPv6 static routes (`ip route *`, `ipv6 route *` and their
`no` forms, also inside `vrf context`); it may run the routing protocols
and change their settings: everything inside `router ospf|ospfv3|bgp|eigrp|rip|isis`,
`route-map`, `key chain`, `ip prefix-list`, `ipv6 prefix-list`, the `ip pim`,
`ipv6 pim`, `ip msdp` and `bfd` lines, and on the interfaces it may change the
lines of those protocols and of HSRP, VRRP, VRRPv3 and IGMP; it may change
spanning tree (`spanning-tree *` and its `no` form, for the whole switch and
on the permitted ports) and read the spanning tree lines of the running
configuration; it may change the switch admin settings (hostname, login
banner, time zone, summer time, `clock set`, NTP servers, DNS domain, lookups
and servers, logging, SNMP contact and location, read-only SNMP communities
and SNMP v2c trap receivers) and read the whole running configuration (which
holds the switch's password hashes and SNMP communities); it may make, change,
delete and apply IPv4 and IPv6 ACLs, set port security on the permitted ports,
read the saved configuration and make, list and delete checkpoints; it may set
DHCP snooping, the DHCP and DHCPv6 relay (including which servers requests go
to), dynamic ARP inspection and its ARP ACLs, and IP Source Guard and its
fixed bindings, make, change, delete and apply MAC ACLs, object groups and
VLAN access maps (`vlan filter`), and size the TCAM regions (`hardware
access-list tcam region *`, counted only after a restart); and it may run `copy running-config startup-config`. The switch refuses it anything else,
including mgmt0, accounts, SNMP users, read-write SNMP communities, rolling
the switch back to a checkpoint and restarting it (NXray asks for the admin
login each time for those). Anyone who takes over NXray can do whatever that account
can, so with port changes on that includes turning ports off, moving them
to other VLANs, sending a device's traffic to the wrong port or dropping it
with a static MAC address, pulling ports out of a port-channel or deleting it,
taking the switch's address off a VLAN or moving an interface into another
VRF (both cut off the devices that use the switch as their gateway there),
sending a network's traffic to the wrong router with a static route or a
routing protocol (and telling other routers about it), taking over a shared
gateway address with HSRP or VRRP, changing spanning tree (a wrong port
type, filter or mode can make a loop or stop traffic on every VLAN),
renaming the switch, pointing its clock, DNS or logging at other servers,
adding a read-only SNMP community, applying an ACL that drops traffic
(also NXray's own), turning on port security that shuts a port down,
turning on DHCP snooping, ARP inspection or IP Source Guard that cuts devices
off, sending DHCP requests to another server, shrinking a TCAM region so ACLs
no longer fit after the next restart,
and turning features on or off: turning off a feature
deletes its settings (LACP takes its port-channels with it), and turning on
`telnet` opens an unencrypted sign-in. NXray's own pages refuse to turn off
NX-API, SSH or a feature they can see in use, but the switch itself does
not. Like any local NX-OS account it can also
sign in over SSH, with a password nobody has seen.

**The admin login.** The switch's admin username and password are typed into
the Switch page, used for that one action only, and never stored, logged or
shown. Setup runs exactly these commands with them: `show version`, `show
user-account`, `username <name> password <random> role network-operator`,
`no username <name>` (only to undo a failed setup), `copy running-config
startup-config`. Turning on port changes reads `show interface brief`,
`show user-account` and `show nxapi` over NX-API, types the `nxray-ports`
role and `username <name> role nxray-ports` into an SSH session (NX-API
refuses the `;` the role's rules need), and saves the configuration. The SSH
sign-in uses that password only, never keys or an SSH agent on the NXray
machine. Run setup again reads `show version`, `show user-account`, `show
role` and `show nxapi`, runs `username <name> password <random> role
network-operator` for NXray's existing account name only (a new password,
or the account made again), `username <name> role nxray-ports` when port
changes were on and the account lost the role, and saves the
configuration. Rolling back on the Config page sends one command with it over
NX-API, `rollback running-config checkpoint nxray-<n>` (NXray's own
checkpoints only), and the password is removed from any error shown.
Restarting the switch on the Config page types `terminal dont-ask` and
`reload` into an SSH session with it, and nothing else.
configuration. Changing the switch address needs no admin login: NXray
signs in at the new address with its own account before storing it.

**Where it belongs.** On a trusted management network. NXray serves plain
HTTP on port 8080; turn on its built-in HTTPS (`NXRAY_ENABLE_HTTPS=true`), or
put it behind an HTTPS reverse proxy of your own (and set `NXRAY_HTTPS=true`),
if it is reachable from anywhere you do not trust. Built-in HTTPS starts with a
self-signed certificate, so the first visit shows a browser warning and a device
pretending to be NXray would not be told apart until you upload a certificate
your browsers trust (Settings page). nginx in front runs as the same non-root
user, allows TLS 1.2 and 1.3 only, and passes the visitor's address on so
sign-in throttling still counts per address. It is
not built to be exposed to the internet.

**On the switch itself.** From v0.4.0 the main way to run NXray is as a program
on the Nexus switch it manages (see [Running NXray on the switch
itself](docs/install-on-switch.md)); the points above hold there too, with
these differences. NXray runs as the switch's `admin` shell user, not root, and
that user can run `sudo` without a password (the start rule after a reload and
**Update now** use it), so anyone who takes over the NXray process has the
switch's `admin` shell, which is more than NXray's own switch account allows:
the container's user on a Docker host has no such reach. Its web page answers
on an address you give a VLAN interface in the default VRF, and on no other
address of the switch (`NXRAY_LISTEN_ADDRESS`), so who can reach it is decided
by who can reach that VLAN; use the built-in HTTPS and keep it off
networks you do not trust. NX-API is moved to the default VRF for it (see the
page above), which changes who can reach NX-API. Its settings file, which holds
the sign-in password's hash, is readable only by `admin` and root. There is no
Docker socket to mount: **Update now** asks the install tool to download the
release's package from GitHub, once a day for the check and on **Update now**,
and checks it against its published checksum and against the signature the release build made with the project's release key (built into the tool; a package that is not signed by it is refused before anything is replaced). GitHub is the only outside address that update contacts. The install tool itself is fetched once by hand, so the install steps have you check its signature first.
Its admin steps use the switch's own command line instead of SSH, because the
switch refuses an SSH sign-in from itself. That command line never asks for a
login, so where a page asks for the switch's admin login (restarting the switch)
NXray first checks it with the switch's NX-API and refuses a wrong login or an
account without the `network-admin` role; a stored admin login is used as stored.

**Self-update.** Off by default, and then NXray never contacts Docker or
ghcr.io. Turning it on means mounting the Docker socket into the container,
which is root on the host: anyone who can make NXray misbehave could start a
privileged container. Only admins can press Update now (and every form is
CSRF-protected); the one outside call is ghcr.io, once a day and on Check
now. Enable it only on a host where you already trust this image with root.

**Alerts.** Off until an admin sets up e-mail or a webhook on the Alerts
page; then NXray connects out from the container to that mail server and
those URLs, and to nothing else. Only admins can set them, so an admin can
make NXray send a POST to any address the container reaches; what is sent is
the alert's own words (problems, and the Activity lines when changes are
asked for, with passwords already masked), never a login. The mail server's
certificate is checked (STARTTLS or SSL/TLS), a password is never sent over
a connection without them, and so are the webhooks' HTTPS certificates.
Redirects are not followed.

**What protects it.** Sign-in accounts with Argon2id password hashes. The
first one, an admin, comes from a hash in configuration; the app refuses to
start without one and has no default password. Further accounts get one of
three roles (admin, operator, viewer), checked on every request that changes
something, and a disabled account or a new password signs that account out
at once. Sessions are stored server-side so logout invalidates them
immediately, and a sign-in has a longest life however much it is used
(`NXRAY_SESSION_MAX_HOURS`, 7 days unless changed), after which the person
signs in again. Failed logins are throttled per address. Optional two-factor
sign-in (TOTP) per account: once on, a correct password alone opens nothing;
the six-digit code is accepted once only, wrong codes count towards the same
throttle, the key is stored AES-GCM encrypted and the ten backup codes only
as SHA-256 hashes. Pages are sent with a
strict Content-Security-Policy and may not be framed by other sites. Every
form that changes something carries a per-session anti-forgery token, which
also names the switch the page was shown for: with several switches, a page
left open for one switch cannot change another after a different switch was
picked in another tab.

**The switch's certificate is not checked.** NX-API uses a self-signed
certificate generated by the switch. NXray accepts it: the connection is
encrypted, but a device on your network pretending to be the switch would not
be detected. This is a deliberate choice for a management network, not an
oversight. The same goes for the switch's SSH host key when port changes are
turned on, and on the Files, Software, Tech support and SSH and certificates pages,
which sign in over SSH with the stored admin login.

## Reporting a vulnerability

Report privately through GitHub, not in a public issue:

1. Open the [Security tab](https://github.com/acebmxer/nxray/security) of this
   repository.
2. Choose **Report a vulnerability**.
3. Describe the issue, how to reproduce it, and what an attacker gains.

Expect an acknowledgement within a few days. Please give a reasonable window
for a fix before disclosing publicly.

## Scope

In scope: authentication and session handling; storage of the switch login;
anything that lets a request run a switch command it should not; cross-site
request forgery or framing; anything letting an unauthenticated caller reach
a protected page, or an account do what its role does not allow.

Out of scope: vulnerabilities in NX-OS or NX-API themselves (report those to
[Cisco PSIRT](https://sec.cloudapps.cisco.com/security/center/resources/security_vulnerability_policy.html));
anything requiring an attacker to already have an NXray admin password or
the switch's admin login; running NXray exposed to the internet against this
document's advice.
