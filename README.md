# NXray

[![CI](https://github.com/acebmxer/nxray/actions/workflows/ci.yml/badge.svg)](https://github.com/acebmxer/nxray/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.12%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![Docker](https://img.shields.io/badge/docker-compose-2496ED?logo=docker&logoColor=white)](docker-compose.yml.example)
[![Tests](https://img.shields.io/badge/tests-10789%20unit-informational)](https://github.com/acebmxer/nxray/actions/workflows/ci.yml)
[![Ruff](https://img.shields.io/badge/ruff-clean-brightgreen)](https://github.com/acebmxer/nxray/actions/workflows/ci.yml)
[![Trivy](https://img.shields.io/badge/trivy-scanned-brightgreen)](https://github.com/acebmxer/nxray/actions/workflows/ci.yml)

**Website:** [nxray.pozzatech.com](https://nxray.pozzatech.com/)

A web interface for monitoring and managing Cisco Nexus switches through
NX-API, so everyday checks and changes don't need an SSH session.

**From v0.4.0 the main way to run NXray is on the Nexus switch itself**, as a
package with its own Python: no Docker and no second machine, and the web
interface is there whenever the switch is. Running it in Docker on another
machine still works and is kept up to date, but it is the second choice. See
[Quick start](#quick-start).

Built and tested against a Nexus 9000 (N9K-C92160YC-X) on NX-OS 9.3.

![The Ports page in the dark theme: the front panel coloured by port state, with the device plugged into each port, above the port table](docs/images/ports-dark.png)

**Status:** early (version 0.x), but every part of the original plan is built.

## What it does

**Look at the switch**

- **Dashboard:** health tiles (CPU, memory, power, temperature, ports up) with 10-minute
  charts, one *Needs attention* box (alarms, an abnormal restart, new port errors, links
  going up and down, failed health checks; each line can be dismissed), temperatures and
  power as bars against their limits, a strip of every port, and live In and Out cards for
  the busiest ports and port-channels.
- **Ports:** a picture of the front panel coloured by state, speed, VLAN, port-channel,
  traffic or errors. Click a port to open its side panel, which makes every change to it.
- **What is plugged in:** CDP and LLDP neighbors, the MAC address table with each device's
  maker, ARP, VMware VMs (VM Tracker) and the VMs servers announce (Edge Virtual Bridging).
- **Graphs:** 30 days of temperatures, power, CPU, memory and port traffic. Traffic per
  VLAN and per device, estimated from the ports' counters or measured, trunks included,
  with NXray as the switch's sFlow collector.
- **Health check:** which common weak settings the switch has (no NTP, Telnet on, a default
  SNMP community, unsaved configuration and more), each with a link to the page that fixes it.
- **Changes:** what changed while nobody was watching (a link that went down or came up,
  a new or moved device, a neighbor that appeared or went, a feature turned on or off, a restart).
- **Messages:** the switch's own syslog lines and SNMP traps the moment they are sent, with an
  alert and an immediate read of the switch for the kinds you choose.
- **Activity log:** who changed what in NXray, and the switch's own log.

**Ports and layer 2**

- Turn ports on or off, edit descriptions and labels (one at a time or several at once).
- Speed, MTU, FEC, flow control, storm control, layer (switched or routed), splitting a 100G
  port into four, CDP and LLDP per port, UDLD, errdisable, priority flow control.
- VLANs (create, rename, delete, set on ports), private VLANs, VTP, 802.1X, MAC address
  aging and static MAC addresses, IGMP snooping, Flex Links.
- Port-channels with their LACP options, spanning tree (mode, priorities, MST, edge ports,
  BPDU guard and filter, root and loop guard) and vPC.

**Layer 3 and routing**

- VLAN interfaces with IPv4 and IPv6 addresses, loopbacks, GRE and IP-in-IP tunnels, VRFs,
  static routes.
- OSPF, OSPFv3, BGP, EIGRP, RIP, IS-IS, HSRP, VRRP, PIM, MSDP and BFD, with route-maps,
  prefix-lists and key chains.
- Policy-based routing, ITD, enhanced policy-based routing, static MPLS labels and Layer 3
  VPNs over segment routing, NAT, tracked objects, non-blocking multicast.
- VXLAN with EVPN, multicast across it, encryption between sites (CloudSec), and ping,
  traceroute and pathtrace across it.

**Traffic, monitoring and quality of service**

- SPAN and ERSPAN, QoS class-maps and policy-maps, control-plane policing (CoPP) with what
  each class passed and dropped, IP SLA, TWAMP, RMON, flow analytics, telemetry, PTP.
- Jobs on a schedule and EEM applets, Smart Call Home.

**Security**

- IPv4, IPv6 and MAC ACLs, object groups, VLAN access maps and TCAM regions.
- Port security, DHCP snooping and relay, dynamic ARP inspection, IP Source Guard.
- How people sign in to the switch (its own accounts, RADIUS, TACACS+ or LDAP) and what is
  recorded, the SSH host key, certificates.

**The switch itself**

- Hostname, banner, clock and NTP, DNS, logging, SNMP, and switch features on and off.
- Backups of the configuration (by hand or on a schedule), compare, roll back, a warning when
  the configuration changes outside NXray, save, restart.
- The files on bootflash, checking and installing a new NX-OS image, `show tech-support`,
  licences and Smart Licensing, gRPC, NETCONF and NX-SDK, maintenance mode.
- **Switch-wide settings** and **Interface settings** pages for the other lines the switch's
  own command list offers, and a **Commands** page that builds any show command, action or
  debugging and troubleshooting command it lists, a word at a time (admins).

**Around NXray**

- Alerts by e-mail, webhook (JSON, Slack or Discord) or a push to your phone (ntfy, Telegram
  or Pushover) when the switch cannot be reached, runs hot, loses a fan or power supply, runs
  out of CPU or memory, or a port goes down or collects errors.
- Prometheus metrics, API tokens, a JSON API and CSV downloads.
- A sync into NetBox: the device, VLANs, interfaces, IP addresses and inventory, added and
  changed in NetBox on a schedule or on request, never deleted.
- Several switches in one NXray, picked from the top bar, each with its own history, labels,
  backups and alerts. A search box in the top bar, and a *Read 7 seconds ago* label.
- Accounts for other people as admin, operator or viewer, each with optional two-factor
  sign-in; built-in HTTPS; updates from the Settings page, with a badge in the top bar.
- Run it on the Nexus switch itself or in Docker on another machine.

## Screenshots

Taken against the test suite's pretend switch, with made-up devices.

| | |
| --- | --- |
| ![The Ports page in the light theme, ports coloured by speed](docs/images/ports-speed-light.png) | ![A port's side panel on the Ports page, ports coloured by traffic](docs/images/ports-side-panel-dark.png) |
| Ports coloured by speed (light theme) | Clicking a port opens its side panel |
| ![The dashboard in the light theme](docs/images/dashboard-light.png) | ![The VLANs page with its grid of VLANs against ports](docs/images/vlans-grid-dark.png) |
| The dashboard | VLANs against ports: U untagged, T tagged |

## Read next

| Page | What it covers |
| --- | --- |
| [On the switch itself](docs/install-on-switch.md) | **The main way to run NXray:** on the Nexus switch with no second machine: an install tool, the NXray on the switch page, updating, on a factory-default or a production switch |
| [Installation (Docker)](docs/installation.md) | The second choice: the container on another machine, plus what applies to every install: accounts, HTTPS, history, alerts |
| [Configuration](docs/configuration.md) | Every setting, its default and what it does, for both ways of running NXray |
| [Switch setup](docs/switch-setup.md) | What setup does on the switch, and how to undo it |
| [Live figures](docs/live.md) | Pages that refresh themselves: the intervals, what it costs the switch, what Live measures |
| [Traffic per VLAN and per device](docs/traffic.md) | What the estimates mean and what they leave out, and measuring them with sFlow on the Traffic page |
| [Health check](docs/health-check.md) | The ten checks, what pass, warning and fail mean, and the Dashboard line |
| [Messages from the switch](docs/messages.md) | Receiving the switch's syslog lines and SNMP traps: turning it on, pointing the switch at NXray, what is believed and what raises an alert |
| [NetBox](docs/netbox.md) | Copying a switch into NetBox: the token it needs, what is copied, and what a sync never does |
| [Metrics and the API](docs/metrics-and-api.md) | API tokens, `/metrics` for Prometheus, the JSON API, and the CSV downloads |
| [Function index](docs/functions.md) | Every function in the codebase, in one place |
| [Contributing](CONTRIBUTING.md) | Development setup and conventions |
| [Security](SECURITY.md) | Threat model and reporting a vulnerability |
| [Changelog](CHANGELOG.md) | What changed in each version |

## Quick start

### On the switch (the main way)

**Before you start**

- A Nexus 9000 with the bash shell turned on. If `run bash` is refused, turn it
  on (in configuration mode: `feature bash-shell`).
- An address for NXray: a free address on a network your browser reaches, put
  on a VLAN interface (`Vlan1` below). The VLAN interface only comes up when a
  port that is up carries that VLAN. Below, `192.0.2.20/24` stands for your
  own address; use your own interface and address wherever they appear.
- A way to the internet: the switch must reach github.com, with a default
  route in its default VRF. If it has no default route there, add
  `--gateway 192.0.2.1` (your router's address) to the `plan` and `install`
  lines. If it
  cannot reach github.com at all, copy the files from a PC instead, as in
  [Running NXray on the switch](docs/install-on-switch.md#1-get-the-tool-and-the-package-onto-the-switch).
- Read [Running NXray on the switch](docs/install-on-switch.md), especially
  for a switch other people depend on: NX-API moves to the default VRF, so
  anything else that uses NX-API on the management address must use the new
  address.

**Steps**

1. Sign in to the switch as `admin` over SSH, or on the console, so you are at
   the switch's own command line. Use a real terminal (not a script), because
   the install asks you questions.
2. Download the install tool:

   ```
   run bash curl -fL -o /bootflash/nxray-switch.sh https://github.com/acebmxer/nxray/releases/latest/download/nxray-switch.sh
   run bash curl -fL -o /bootflash/nxray-switch.sh.sig https://github.com/acebmxer/nxray/releases/latest/download/nxray-switch.sh.sig
   ```

   It runs as root, so check that the project's release build made it before
   you run it: the three commands are in
   [Running NXray on the switch](docs/install-on-switch.md#1-get-the-tool-and-the-package-onto-the-switch).
   The tool then checks the package it downloads the same way.

3. Look first. This changes nothing. It checks the switch and lists every
   change the install would make; any line that says `FAIL` names what to fix:

   ```
   run bash sudo sh /bootflash/nxray-switch.sh plan --interface Vlan1 --address 192.0.2.20/24
   ```

4. Install:

   ```
   run bash sudo sh /bootflash/nxray-switch.sh install --interface Vlan1 --address 192.0.2.20/24
   ```

   It shows the same list and asks **Make these changes?**: type `yes`. It then
   downloads NXray (about 60 MB), asks you to type and repeat the password you
   will sign in to NXray with (kept only as a hash), saves a copy of the
   configuration, makes the changes and starts NXray. Last it asks whether to
   save the switch configuration: type `yes`, or a reload of the switch forgets
   the address and the start rule.
5. Open `https://192.0.2.20:8443` in a browser. It warns about the
   certificate, which NXray made itself; accept it (you can upload your own
   later). The first page can take a minute to appear. Sign in as `admin`
   (`--user` on the install changes the name) with the password from step 4.
6. Connect NXray to the switch: click **Switch** at the top and fill in the
   form: **Switch address** `127.0.0.1`, **NX-API port** `443`, the switch's
   own **admin username and password**, and a **Name for NXray's account on the
   switch** that does not exist there yet (for example `nxray`). Tick the box
   that confirms the save, press **Create the account and connect**. NXray
   makes its own account on the switch and uses only that from then on; see
   [Switch setup](docs/switch-setup.md).

To take NXray off the switch, run the same command with `undo` in place of
`install`. Updating, restarting and the problems people hit are in
[Running NXray on the switch](docs/install-on-switch.md).

### With Docker on another machine (the second choice)

On a Linux machine with Docker and Compose 2.30 or newer:

```bash
mkdir nxray && cd nxray
curl -o docker-compose.yml https://raw.githubusercontent.com/acebmxer/nxray/main/docker-compose.yml.example
curl -o nxray.env https://raw.githubusercontent.com/acebmxer/nxray/main/nxray.env.example
docker compose run --rm nxray python -m app.hashpw   # paste the printed line into nxray.env
docker compose up -d
```

Then open `http://<that machine>:8080` and sign in. The full steps are in
[Installation](docs/installation.md).

## Requirements

- **On the switch:** a Nexus 9000 with `feature bash-shell`, an account with
  the `network-admin` role, about 300 MB free on bootflash and 400 MB in
  `/volatile`, and an address on a VLAN interface that your browser can reach.
  Only NX-OS 9.3(16) has been tried.
- **With Docker:** Linux with Docker Engine and the Compose plugin, 2.30 or
  newer, and a Cisco Nexus switch with NX-API turned on (`feature nxapi`),
  reachable from the Docker host on port 443.
- **Either way:** turning on port changes also needs the switch's SSH
  (port 22) reachable once, from where NXray runs (on the switch, NXray uses
  the switch's own command line instead).

## How it talks to the switch

Through NX-API, the switch's own HTTPS interface: the same commands you
type over SSH, answered as structured data. NXray uses its own account on
the switch, never `admin`: the Switch page signs in with the admin login
once, creates that account with a long random password, gives it a role that
allows only the changes NXray makes (untick **Also turn on changes** to keep
it read-only), saves the switch configuration, and keeps only that account's
login. The admin password is never stored, unless you choose the role mode that
stores it (see [How much access NXray's account gets](docs/switch-setup.md#how-much-access-nxrays-account-gets)).
See [Switch setup](docs/switch-setup.md).

Once a switch is set up, NXray also reads it every minute (four read-only
commands) to record history; see [Installation](docs/installation.md#history).

Turning on port changes is the one step that uses SSH: NX-API cannot create
the role that lets NXray's account change the front ports and the VLANs (and
nothing else), so NXray types it in over SSH with the admin login, once. An
NXray running on the switch it manages types those lines into the switch's own
command line instead, because the switch refuses an SSH sign-in from itself.

The switch's self-signed HTTPS certificate is accepted without checking; see
[SECURITY.md](SECURITY.md) for what that means.

## What has not been tried

NXray has been tried on one switch, a Nexus 9000 (N9K-C92160YC-X) on NX-OS 9.3(16).

- **Built from Cisco's guides or the switch's own command list and not tried on it:** tunnels,
  MPLS, VXLAN tunnel encryption, the sign-in, accounting and authorization lines of AAA, a new
  SSH key, the NX-OS install, starting and ending maintenance mode, and many lines of the
  Switch-wide settings, Interface settings and Commands pages.
- **Things this switch model refuses, and the page says so:** VXLAN tunnel encryption (Cisco
  lists it for the Nexus 9300-FX2 only), Flex Links (some Nexus 9300 models only), VXLAN loop
  detection, and NAT on an interface while its TCAM region is 0. Non-blocking multicast needs
  TCAM space carved with a restart and is not supported with VXLAN on. OpenFlow is shown only.
- **Roles:** many pages need the broad role or a stored admin login, not the limited role. See
  [Switch setup](docs/switch-setup.md).
- **On the switch:** Python on the switch has been tried on one switch, not on a factory-default
  one, and updating from the Settings page has not been tried with a newer release. Docker on
  the switch works only by hand and is not recommended.

If the switch offers something NXray does not show or change, open a feature request.

## Contributing

Pull requests go to the `dev` branch. Read [CONTRIBUTING.md](CONTRIBUTING.md)
for the setup and conventions, use the issue templates for
[bug reports and feature requests](https://github.com/acebmxer/nxray/issues/new/choose),
report vulnerabilities privately as described in [SECURITY.md](SECURITY.md),
and follow the [Code of Conduct](CODE_OF_CONDUCT.md).

## License

[MIT](LICENSE)
