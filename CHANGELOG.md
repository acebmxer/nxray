# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

NXray is a web interface for Cisco Nexus switches, built on NX-API.

## [Unreleased]

### Added

- **Published images are signed.** From 0.6.1 on, `gh attestation verify` shows whether an
  image, or the package for the switch, was built by this repository. An image is published
  only after the tests and a scan for known holes passed. See
  [Updating](docs/installation.md#updating).

## [0.6.0] - 2026-12-22

### Added

- **NXray can copy a switch into NetBox (#198).** **Settings, NetBox** (admins) takes NetBox's
  address and an API token (stored encrypted, never shown again) and has **Test the connection**
  and **Sync now** buttons; the sync can also run **every hour** or **every day**. For each
  switch it makes and keeps right, in NetBox, the device's serial number, the VLANs, every
  Ethernet port, port-channel and VLAN interface (description, on or off, MTU, speed, VRF,
  access or trunk mode with the untagged and tagged VLANs, and a port's port-channel), the IP
  addresses on them with their VRF, and the inventory items (module, power supplies, fans). A
  switch NetBox has no device for is made only when **Make the device when NetBox has none** is
  ticked, under the site and device role named there. A sync only adds and changes: it never
  deletes anything in NetBox, never takes an address NetBox gave another device, and never
  changes an existing device's site, role or status or an interface's type. A table under the
  buttons says when each switch last synced and what was made, changed and already right, with
  NetBox's own words for anything it refused. The switch is only read. See
  [NetBox](docs/netbox.md). Tried against NXray's pretend switch and a pretend NetBox, not a
  real NetBox.

### Changed

- **The switch package carries a newer Python build and newer libraries (#199, #200):** Python
  3.15.3 from python-build-standalone build 20261215 (was build 20261211), fastapi 0.168.4 (was
  0.168.1), starlette 1.11.2 (was 1.10.0), uvicorn 0.58.0 (was 0.57.0), python-multipart 0.0.37
  (was 0.0.34) and opentelemetry-api 1.46.2 (was 1.46.1). The package build checks the new Python
  against the checksum published with the release.

### Fixed

- **The Dashboard's traffic cards no longer show blank gaps and cut-off lines (#196).** A card
  drew the stored minutes only until its live readings began, and live readings only come while
  a Dashboard page is open and refreshing, so a hidden tab left a hole, a straight drop where the
  line stopped, and an empty right-hand end. Every stretch the live readings do not cover, and
  the time since the last one, is now drawn from the stored minutes.

## [0.5.0] - 2026-12-19

### Added

- **Three small top bar improvements (#191).** An NXray admin sees a green *v0.5.0 available*
  badge in the top bar of every page while a newer NXray is on offer; it links to Settings,
  Updates. Every page that shows figures from the switch says *Read 7 seconds ago* next to the
  Refresh box, counting up by itself and starting again from 0 each time a refresh reads the
  switch (it replaces *Updated hh:mm:ss*, which is now the tooltip); a page opened shortly after
  another that read the same lists says how old those lists are. A search box in the top bar
  finds a page, a setting or a switch command by word (*ntp*, *storm control*) and links to the
  page, or, for an admin, the Commands page, that has it. It reads nothing from the switch.
- **A Health check page (#190).** The new **Health check** page (Monitor menu, every role) reads
  the switch and gives each of ten common weak settings a pass, warning or fail, with one line on
  why it matters and a link to the page that changes it: NTP set and followed by the clock, a
  logging server, Telnet off, no SNMP v1/v2c community that is a default name or can change the
  switch, configuration saved, a login banner, the password strength check on, unused ports shut
  down and out of VLAN 1, a spanning-tree bridge priority set, and two-factor sign-in on for every
  NXray admin. A check the switch's answers cannot settle (the account may not read the
  configuration) says "Could not check". Nothing is changed on the switch. About every 15
  minutes NXray runs the checks in the background, and while any fails the Dashboard's Needs
  attention box says how many and links to the page.
- **NXray receives the switch's syslog messages and SNMP traps (#189).** NXray can now be the
  switch's syslog server and SNMP trap receiver, so a link that flaps between two reads or a
  failing power supply is known the moment the switch says so. **Settings, Messages from the
  switch** (admins) turns each listener on or off and sets its UDP port (5514 and 1162 by
  default, so no special rights are needed), the SNMP community a trap must carry (made by NXray
  when traps are turned on, stored encrypted, never shown) and which kinds of message act: a link
  going down or up, a power supply, a fan, a temperature, a configuration change. A message of a
  chosen kind raises an alert (the same e-mail, webhook and phone channels, at most one a minute
  for each switch and kind) and has the switch read at once, at most every ten seconds, so the
  Dashboard, Changes and the alert rules catch up without waiting for the minute. A message
  counts only when it comes from an address of one of NXray's switches (and a trap only with the
  community), at most 200 a second are taken from one switch, SNMP version 3 and informs are
  not read, and a configuration change made by the account NXray reads the switch with, which
  the switch logs for those reads, never counts. The new **Messages** page (Monitor menu, every
  role) lists what was received, newest first, filtered by syslog or trap, severity, kind, time
  and text, says how each listener stands and how many messages it did not keep and why, and is
  linked from the Switch log page; messages are kept 14 days, up to 50 000 for each switch.
  The Switch admin page has **Send syslog to NXray** and **Send SNMP traps to NXray**: they
  fill in NXray's address and the management VRF, show the `logging server` and `snmp-server
  host` lines first and send them after a yes. In Docker publish the same UDP ports in the
  compose file. See [Messages from the switch](docs/messages.md). Tried against NXray's pretend
  switch, real sockets and traps built to the SNMP standard only, not against a real switch.

- **Getting data out of NXray: CSV downloads, API tokens and Prometheus metrics (#188).** The
  Ports page, and the MAC address table, ARP table and announced devices (CDP and LLDP) on the
  Neighbors page, have a **Download CSV** button, like the Activity page: what the page shows
  (the Ports download follows its filter, the MAC one its search), as plain values a
  spreadsheet can add up, with the transceiver's type, vendor, part number and serial on each
  port. Each account can make **API tokens** on its Account page (name, current password;
  shown once, only a SHA-256 kept, up to ten, revocable, with when each was last used). A
  token only reads, whatever the account's role, and opens only the new `/api/v1/switches`,
  `/api/v1/switches/<id>/ports` and `/api/v1/alerts` routes (JSON) and `/metrics`, never a page
  or a form; it stops with a disabled or deleted account. `/metrics`, the Prometheus text
  format (CPU, memory, temperatures, fan speed, power, each port's state, bytes, errors and
  link resets, and open alerts), is off until `NXRAY_ENABLE_METRICS=true` and then still needs a
  token. All of it is answered from the latest history sample, so a scrape costs the switch
  nothing and there are no figures with `NXRAY_HISTORY_INTERVAL=0`. See
  [Metrics, the API and CSV downloads](docs/metrics-and-api.md). Tried against the pretend
  switch only, not against Prometheus or Grafana.

- **More alert channels: ntfy, Telegram and Pushover (#187).** The Alerts page has a new **Phone
  push** section, next to e-mail and webhooks, for up to ten channels: an ntfy topic (on the public
  ntfy.sh or your own server, with an optional access token, which is refused over plain http), a
  Telegram chat (bot token and chat id, or `@channel`) or a Pushover user (application token and
  user key). Each gets the same alerts as the e-mail and the webhooks, by the same rules and
  with the same Sent list, and has its own **Send a test** and **Delete** buttons; a problem goes
  to ntfy with high priority. The topic, tokens and keys are stored encrypted like the e-mail
  password and never shown again (the page shows the service and host only), and a refusal by a
  service is reported with its own reason, such as `Telegram chat failed: it answered HTTP 401:
  Unauthorized`, never with the address or a key in it. After a change of `NXRAY_SECRET_KEY`
  the channels are added again, like the webhooks. Tried against mocked services only, not
  against ntfy, Telegram or Pushover themselves.

- **A Changes page: what changed on the switch since anyone last looked (#186).** Each time
  history reads the switch, NXray also reads its links, MAC address table, CDP and LLDP
  neighbors, port-channels, features and last restart, compares them with the read before and
  keeps one line for each difference: a link that went down or came up, a device seen for the
  first time or on another port, a neighbor that appeared, changed or went, a port-channel that
  gained or lost a member, a feature turned on or off, a restart. The new **Changes** page (in
  the Monitor menu, for every account) lists them newest first, filtered by kind, time (the last
  hour to 30 days, or since the account's last visit) and text, marks the lines newer than the
  account's last visit as New, and links each line to the port, the Features page, the
  port-channels or the switch log. The Dashboard has a **Recent changes** card with the newest
  five and how many are new. A change is found even if NXray was stopped when it happened. A
  MAC address counts as new only the first time the switch has it, and as moved when it shows
  on another port, not when it ages out and returns; more than 20 new or moved addresses in one
  read are summed up in one line. Lines are kept for 30 days; the first read of a switch only
  records what is there. Not tried on a switch: the extra reads each minute.

- **Automatic config backups, and a warning when the switch's configuration changes outside
  NXray (#185).** The Config page's **Automatic backups** card has NXray take a backup of the
  running configuration every day or every week at an hour of the time zone chosen on the
  Settings page, and keep the newest 1 to 100 of them (14 by default); it is off until set, per
  switch. Each one gets a checkpoint on the switch like a backup taken by hand, and only
  automatic backups are ever deleted to stay within that number. Each time history reads the
  switch, NXray also compares the running configuration with the one it last knew; when they
  differ and NXray made no change since, a **Changed outside NXray** card on the Config page and
  a line in the Dashboard's Needs attention box (admins) say so, with a link to the comparison
  and an **Accept these changes** button. The Alerts page has a rule for it, off by default. Not
  tried on a switch: reading the running configuration every minute.

- **More times under the Dashboard tile charts (#182).** On a wide tile the chart of the last 10
  minutes now writes four times, 2 minutes apart, instead of two; a medium tile writes three and a
  narrow one keeps one or two, so the times never overlap.
- **Options of commands NXray already had (#175).** The Commands page gains the forms of `copy`
  (compact, source interface, `vdc-all`, ...), `install all`, `ping`, `traceroute`, `ssh`,
  `telnet`, `rollback running-config checkpoint`, `core`, `clear counters interface`, `clear ip
  igmp` and `clear mac address-table` with every option the switch lists; a `copy` says it
  replaces what is there, and onto the running configuration it says it changes it. **QoS** gains
  the full `police` line (burst, peak rate, marking), `shape` in bits or packets per second,
  `queue-limit` in kilobytes, megabytes and microseconds, `set cos|dscp|precedence ... table`,
  `pause pfc-cos ... receive`, `no-stats` on an applied policy, a policy-map that stops at the
  first match (`match-first`) and a class put before another. **Interface settings** gains an
  address with a route preference and tag, IPv6 EUI-64 and anycast addresses, storm control in
  packets per second, a monitor port's buffer, `switchport trunk allowed vlan remove`,
  `channel-group ... force`, `priority-flow-control mode on send-tlv`, the watchdog's action and
  multiplier and a policy without counters. **Switch-wide settings** gains the ECMP load-sharing
  tunnel and header options, the TCAM region options, the buffer profile lines, the QoS profile
  and onboard logging of one module, a reserved VLAN, a MACsec key chain, static MAC addresses
  with `auto-learn` and a peer, the sFlow collector's source address, DNS and HTTP source
  interfaces in a VRF, static routes with a tag, name, distance or track, and a VDC's number and
  suspend. The Switch admin page gains NTP `key`, `minpoll` and `maxpoll`, a syslog server's
  port, secure connection and facility, `persistent` and `threshold` of the log file, SNMP
  community ACLs and SNMP trap receivers with informs, version 3, a UDP port, a source interface
  and a VRF filter. The sign-in settings (these are sent with the switch's admin login) gain the CHAP,
  MS-CHAP, MS-CHAPv2 and ASCII sign-in methods, an account's expiry date, shell, SSH key, SSH
  certificate name, key pair, password lifetime and forced removal, and a role rule on an SNMP
  object; RADIUS servers gain a test sign-in and a PAC. More: IGMP snooping (hold-down timer,
  missed queries, log threshold, many-to-one, flooding, VXLAN unknown multicast, router ports and
  groups on a VSI), prefix-list entries with an exact length or a mask, route-map `set ip|ipv6
  next-hop` (peer address, unchanged, verify availability with a track object), EEM actions
  (forced restart, shutdown for power, forced shutdown with a reason, an SNMP trap with numbers),
  the Call Home `linecard-hardware` alert group, errdisable recovery causes, the monitor
  session's `allow-pfc`, `include-untagged` and the ACL capture session, `monitor input` of flow
  analytics, a long byte counter, `feature mpls segment-routing traffic-engineering`, multicast
  multipath modes, a tracked route with host mobility and removing a tracked object by force,
  the PFC watchdog's options, a slot's port type and a second kind of output-queue counter.
  Built from the switch's own command list; nothing was tried on a switch. Not built: `slot <n>
  quoted <command>` (its last value is a command line for the module to run). The **Maintenance
  mode** page can now start maintenance mode (`system mode maintenance`, with `shutdown` or
  `dont-generate-profile` if wanted; NXray always adds `non-interactive`, as the switch otherwise
  asks a question NXray cannot answer) and end it (`no system mode maintenance`), each asking
  first with a warning that the switch leaves the network; not tried on a switch. The **EEM**
  page gains the `collect` action (a YAML file, a rate limit, a purge time and a component) and
  `collect disable` and `eem test`, with the value names the switch's own syntax help gives.
  The options of the commands of switched-off
  features were read on the switch with each feature turned on for a moment and off again, and
  are built too: BGP's BMP server (address and port, update source, VRF, description, shutdown),
  OSPF's NSSA `supress-fa` and `max-lsa` ignore and reset times, EIGRP delay in picoseconds, BFD
  keys in hexadecimal, HSRP's `compatibility`, DHCP snooping and relay (IP Source Guard
  exclusion, circuit ID as text, relay source interface, trust, `server-id-override-disable`),
  ARP inspection logging by DHCP bindings, NAT (static translations with a group, `dynamic` and
  `no-alias`, pools with `no-alias`, `sampling-timeout`, `creation-delay`), IP SLA (UDP echo and
  jitter control, source port and codec options, full month names in a start time, a group
  schedule, `logging traps`, the responder's addresses), LDAP and TACACS+ server tests, TACACS+
  `single-connection`, private VLAN mapping and trunk `add`, `remove`, `all`, `none` and
  `except`, ITD's `least-bit` and a virtual address's device group and `advertise disable`,
  NBM's immediate recovery, an NX-SDK service's profile, PTP's media profiles (aes67,
  smpte-2059-2), domain thresholds and periodic notifications, the vPC peer keepalive's UDP
  port, timers and ToS byte, and EEM timers by time of day, cron entry and tag. The **DHCP and
  ARP** page gains the IPv6 relay options (`option79`, `option vpn`, `option type cisco`,
  `source-interface`) and an interface's `ip dhcp relay subnet-selection`; the limited role has
  no rule for them and no free rule number to add one, so the page sends them only with the broad
  role or the stored admin login, and says so otherwise. Not built (the test names each with its
  reason): options the switch's list does not have (`ip eigrp ... disable`, `isis ipv6 bfd
  disable`, `virtual ipv6`).

- **Show, clear and debugging commands of the switched-off features (#176).** The Commands
  page now lists the forms the switch prints only while a feature is on (BGP, OSPF, OSPFv3,
  EIGRP, IS-IS, RIP, HSRP, VRRP, BFD, PIM, MSDP, NVE and EVPN, NAT, ITD, ePBR, IP SLA, PTP,
  telemetry, 802.1X, port security, DHCP, LDAP, TACACS+, NGOAM, NBM, NETCONF, RESTCONF, gRPC
  and others): 6 672 more show forms (among them `show license all`, `status` and `tech
  support`, read with Smart Licensing on), 2 300 more actions (`clear`, `dot1x initialize`,
  `hsrp force state`, `vpc role preempt`, `pathtrace nve mac` and the like, each asking first)
  and 2 190 more debugging forms (the ones #170's second comment lists). Read on the switch with
  each feature on and off again. Not built: the five `license smart conversion`, `deregister`,
  `mfg`, `register` and `renew` commands and four more names the switch's list has no command
  for (`ipv6 redistribute route`, `peer-id`, `policy statistics`, `unicast policy statistics`):
  the switch's own list has no command that starts with those words, even with Smart Licensing
  on.

- **Settings of other features this switch has switched off (#173, #174).** The Interface
  settings page gains the port and interface lines of features that are off here: 802.1X
  (`dot1x authentication order`, MAB with EAP), DHCP option 82 and smart relay, UDP relay, PTP
  (MAC forwardable and non-forwardable, delay threshold, profile override, transport),
  `ttag-strip`, vPC `orphan-port suspend`, `switchport trunk pruning vlan`, and "back to default
  passive" for OSPF, OSPFv3, IS-IS and EIGRP. The routing pages gain EIGRP, RIP and IS-IS
  interface lines (`mtu`, `offset-list`, `shutdown`, `isis mtu-check`, `isis
  retransmit-throttle`), OSPF `advertise-subnet` and OSPFv3 IPsec authentication, PIM, PIM6 and
  MSDP VRF lines (rate limits, RP candidates, register, SPT, state limit),
  BFD echo, interval and per-link lines, HSRP `preempt delay reload|sync`, IP SLA entry lines
  and vPC domain lines. **Switch-wide settings** gains logging levels of 43 more facilities,
  TACACS+ lines (these are sent with the switch's admin login, as the broad role refuses `tacacs-server`),
  scheduler mail and AAA lines, PTP, DHCP and UDP, private VLAN, UDLD reset, VTP, HSRP, static
  route BFD, event history of EIGRP, MFWD, MSDP, PIM, NVE, ORIB and fabric multicast, VXLAN UDP
  port, fabric forwarding and fabric database lines, PIM isolate and extranet, and the Kubernetes
  server. The NVE interface and the EVPN lines of ports gain `host-reachability`, `overlay-
  encapsulation`, `redundancy-group`, `suppress mac-route`, `ethernet-segment`, `evpn
  multihoming|multisite ... tracking` and `fabric forwarding mode`. **New places for the sub-modes of #174:** **Switch-wide settings**
  gains the HSRP
  anycast group (`switch-id`), the EVPN multisite border gateway (`delay-restore`,
  `df-election`, `split-horizon per-site`), EVPN Ethernet-segment multihoming and EVPN
  instances (`evi`, `rd auto`), NGOAM connectivity checks, 802.1X sign-in profiles
  (`anonymous-id`), a VRF's multicast VPN lines (`mdt default|data|source|mtu|pim ...`),
  `evi auto` on a VLAN, `mpls ip propagate-ttl` and `ttl-expiration`, and logging levels of NBM,
  VRRPv3, MPLS, segment routing and NX-SDK. **ITD** gains IPv6 nodes (`node ipv6`, `standby
  ipv6`), session device groups, `access-list ipv6` and `port-group`. **Telemetry** gains
  `use-chunking`, `batch-dme-events` and the switch's own sensor paths (`path environment`,
  `interface`, `vxlan`, `resources`, `adjacency`, `mac`, `mac-all`, `rib`, with alias, depth and
  conditions). **Programmability** gains OpenFlow logical switches and sub-switches
  (controller, datapath ID, protocol version, `default-miss`, ports, TLS trust point, rate limit),
  NX-SDK profiles and `remote port`, and `grpc use-vrf`. **AAA** gains the LDAP group's
  `auth-mechanism`, `authentication bind-first|compare` and the six lookups of an LDAP search map
  (`userprofile`, `trustedcert`, `crllookup`, `user-certdn-match`, `user-pubkey-match`,
  `user-switch-bind`). The VXLAN page gains the VNI lines (`suppress-arp disable`, static ingress
  replication, `peer-vtep`, multisite ingress replication, `overwrite-vlan`,
  `spine-anycast-gateway`) and a VRF's `import|export map` and `import|export vrf default map`;
  OSPF gains `capability vrf-lite`, `domain-id`, `domain-tag` and `down-bit-ignore`; vPC gains
  `dual-active exclude interface-vlan`; EEM gains `event none tag`; PTP gains the profile `mode`;
  VM Tracker gains `allowed-vlans remove`; segment routing gains `timers srgb cleanup|retry`; the
  Interface settings page gains `fhrp delay minimum|reload`; VRRPv3 gains
  `vrrpv2` and `vrrs leader`. **Switch-wide settings** also gains the fabric database profile
  maps and global profile map (`ethernet-tag encapsulation`, `vdp`, `dot1q|vni default dynamic`,
  `vrf`), the static host, VRRS pathways (`address`, `mac address`, `mac advert interval`),
  and **segment-routing traffic engineering** (colors, policies, segment lists, candidate
  paths with their dynamic, metric, constraint, disjoint-path and affinity lines, the PCC, the
  affinity map, interface affinities), the **Kubernetes server** with `watch service`, and
  `ip mfwd mstatic register` and `ipv6 mfwd mstatic register`; **ITD** gains port groups;
  **IS-IS** gains `isis bfd disable` and `isis hello-padding always`; the **Interface settings**
  page gains `rip shutdown`; **VRRP** gains `vrrp bfd`; and the **Commands page**'s
  Troubleshooting group gains the eight `test imp` forms. **Left out, with the reason in the
  tests:** the NBM controller (the switch lists its mode, but no line enters it: `nbm
  controller`, `nbm mode controller`, `nbm flow-controller` and `nbm controller-profile` are
  syntax errors there). The lines and value ranges of these sub-modes were read on the switch
  with the feature turned on and off again; the lines that enter a mode that the list does not
  name were typed from Cisco's guides, with wide value ranges so the switch has the last word.
  Nothing was tried on a switch except reading its command list with each feature turned on
  and off again.

- **Settings of routing features this switch has switched off (#172).** Every command the
  switch lists for BGP, OSPF, OSPFv3, EIGRP, IS-IS and RIP once they are on (277 different
  commands) now has a place on the protocol pages. **BGP** has new places for the other address
  families (IPv4 and IPv6 labeled-unicast, multicast, MDT, MVPN, VPLS, link-state), SRv6, **peer
  session, peer and peer-policy templates**, **neighbors by prefix** (dynamic neighbors) and
  **BMP servers**, and new lines on the process, VRF, address-family and neighbor places (event
  history, `isolate`, graceful shutdown, BFD multihop, path-attribute rules, `peer-type`,
  `inherit`, the maximum paths kinds, next-hop delays and more). A setting **Back to the
  default** sends the `default ...` form of a line. **OSPF and OSPFv3** gain `isolate`,
  `discard-route`, event history, MPLS traffic engineering, `redistribute lisp`, `redistribute
  srv6`, IPsec authentication, and the authentication and demand-circuit lines of virtual and
  sham links. **EIGRP** gains `isolate`, `suppress-fib-pending` and a stub setting that takes
  the routes in any order (the switch lists them as `direct`, `static`, `summary`,
  `redistributed`). **IS-IS** gains `isolate`, event history, `distribute link-state`,
  `metric-style transition`, `queue-limit retransmit`, `advertise interface` and
  `multi-topology`. **RIP** gains `isolate`. Nothing was tried on a switch except reading its
  command list with each feature turned on and off again, so the lines follow that list.
- **Lines for Nexus hardware this switch does not have (#171).** Every one of the 235 commands
  the issue names has a place on a page, except two. **Switch-wide settings** has new places:
  **Virtual device context (VDC)** (resource limits, ports and FCoE VLANs given to it, what it does
  when a supervisor fails, boot order, allowed feature sets, module types), **VDC resource
  template**, **Fabric extender (FEX)** (the slow-port timers of the four FEX models),
  **Auxiliary serial port (`line com1`)** (data bits, parity, stop bits 1 or 2, hardware flow
  control), **Personality**, **VP group** (add, remove and move virtual ports, add and remove
  VLANs), **SRv6 locator** (made and removed) and **SRv6 encapsulation** (source address),
  **Virtual service (global)** (signing level) and **Spanning-tree pseudo-information**
  (designated and root priority for VLANs, bridge domains and MST instances, which the block had
  no lines for); and a group **Other Nexus hardware** of single lines: the delay of the ports
  to a fabric extender, FabricPath aggregate routes and MAC learning per port group, the three FCoE
  ECP settings, the chassis management instance, the fabric database override profiles and `vdc
  combined-hostname`. **Interface settings** has a new place, **Other interface type**, for an
  interface a Nexus 9000 does not have (`vethernet1`, `vfc1`, `fc1/1`, `Tunnel-te1`, a pseudowire
  and so on) with the lines the switch lists for them: `inherit port-profile`, `shutdown force`,
  `ip unnumbered`, `untagged cos` and the LLDP DCBX and TLV lines. The other interface lines the
  issue names (`ip arp`, `ipv6 mld`, `ipv6 nd`, `link debounce`, `switchport ...`, `l2protocol
  tunnel` and the rest, listed for the host ports of a fabric extender, `vethernet`, Gigabit
  Ethernet and the like) are the lines the Ethernet port place already sends (#164): a fabric
  extender's host port such as `Ethernet101/1/1` is an Ethernet port and takes them there. A
  network-qos class-map gained `match protocol fcoe|iscsi`. On the **Commands** page, **Actions**
  gained `switchto vdc`, `switchback`, `vdc-all`, `virtual-service move name` and
  `virtual-service reset force` (6 forms, 2 818 in all), each asking first. A line the switch
  refuses (no such VDC, feature set not enabled, no such interface type) is shown with the
  switch's own reason. Decided: the two commands not built are `attach module` and `attach console
  module`, which open a shell on a module and wait for typing the page cannot give them (as
  `bfshell` does). The entry lines of FEX (`fex <number>`) and of virtual-service (`virtual-service
  global`) are from Cisco's guide, because the switch lists no entry line for a feature that is off.
  Not tried on a switch: it has none of this hardware and is in production; the lines are built
  from the switch's own command list (`show cli list recurse`, NX-OS 9.3(16)).

- **Commands page: every debugging and troubleshooting command the switch lists (#170).** The
  **Commands** page has a third group, **Troubleshooting**: `debug`, `undebug`, `debug-filter`,
  `test`, the event-history and log-dump commands (`bloggerd`, `l2rib event-history`, `tac-pac`) and
  the other commands the issue names, built a word at a time from the switch's own list (23 643
  forms, kept in `app/troubleshooting_commands.txt.gz`, and `app/troubleshooting_config_commands.txt.gz`
  for the forms only the switch's configuration list has), with the same search and value fields as
  the other groups. It covers 1 102 of the 1 119 commands the issue names. Every command asks first
  and shows the two lines the switch will get (`terminal dont-ask` and the command), and says in
  plain words what it does: a `debug` turns on debug messages that do not show on the page and make
  the switch work harder (`undebug all` turns them off), `undebug` turns them off, `debug-filter`
  narrows what they record, a `test` is an internal test for Cisco's support staff that can disturb
  forwarding or crash the switch, `restart igmp` and `restart mld` restart that part of the
  software, `tac-pac` and `bloggerd` write files to the switch's storage and wait up to ten minutes.
  A command runs with the stored admin login only (it is a command outside configuration mode,
  which the limited and broad roles do not permit); with another role the page says so and sends
  nothing. A command only the switch's configuration list has (`bloggerd log-dump all`,
  `l2rib event-history mac size medium`, `terminal log-all` and about a hundred more) leaves the
  switch marked as having unsaved changes. Each run is written to the Activity log. Decided: 17 of
  the 1 119 are not on the page. Eight (`debug all`, `debug-filter all`, `dest`, `iif`, `l2 hg2`,
  `l4`, `pktmgr inband-frame`, `test forwarding pd-history`) have no form in the switch's list. Nine
  only open a shell, or take a command line for one (`bfshell`, `bfshell cmd`, `bfshell module`,
  `innoshell`, `innoshell cmd`, `innoshell module`, `bcm-shell module`, `dchal module`,
  `tahoe-python module`): a shell waits for typing the page cannot give it, and NXray never sends
  free text as a command. Four forms whose last value is a float, a range or a crossbar number
  (`test hardware internal forwarding L3 modify ... copp scale-factor`, `test hardware access-list lou
  expansion`, `test led <xbar>`) are left out because the page has no check for those values. Not
  tried on a switch beyond two plain-line sends of configuration-list commands: the forms are the
  switch's own list, a form the switch refuses is shown with its reason, and no debug, test or log
  dump was run through NXray.
- **Commands page: every action the switch lists (#169).** The **Commands** page has a second
  group, **Actions**: the commands that clear, copy, install, restart and the like, built a word at
  a time from the switch's own list (2 818 forms, kept in `app/action_commands.txt.gz`), with the
  same search and value fields as the show commands. It covers 368 of the 380 commands the issue
  names. Every action asks first and shows the two lines the switch will get (`terminal dont-ask`,
  so a question the command asks is answered yes, and the command), and says in plain words what
  it does: a restart (`reload`, `install all`, `factory-reset`, `system switchover`) cuts the
  switch off, `write erase` and `format` erase, `clear` cannot be taken back. An action runs with
  the stored admin login (it is a command outside configuration mode, which the limited and broad
  roles do not permit), so with another role the page says so and sends nothing. A restart that
  gets no answer is reported as sent; any other command that gets none is reported as possibly
  still running. An action that can change the running configuration (a rollback or replace, a
  copy into running-config) marks the switch as having unsaved changes. Each run is written to the
  Activity log. Decided: 12 of the 380 are not on the page. Six (`ip mpacket`, `ipv6 adjacency`,
  `ipv6 mpacket`, `ipv6 multicast route`, `ipv6 packet`, `security group-tag`) appear in the
  switch's list only inside the help text of debug lines and are no command of their own. Six end
  in a whole command line or a password, which NXray never sends as typed text (`guestshell run`,
  `send session`, `watch differences`, `watch differences interval`, `watch interval`, `terminal
  password`); so do the forms `terminal alias` has with a command line and the one-word command of
  `guestshell`. An address with a password in it (`scp://user:password@host`) is refused for every
  value of the page, show commands included. `terminal` settings last only for the one session
  NXray opens for them. Not tried on a switch: the 2 812 forms are the switch's own list, and a
  form the switch refuses is shown with its reason; no restart, erase or install was run.
- **Commands page: every show command the switch lists (#168).** A new **Commands** page
  (under Switch, for NXray admins) builds a show command a word at a time from the switch's own
  list of 17 815 forms (`show cli list` in exec mode, NX-OS 9.3(16)), which holds all 963 show
  commands the issue names: it shows the words and values that may come next, takes a value in a
  field that says what it accepts (a number in its range, an address, an interface, a name),
  offers a search over the commands' openings and, once the words make a whole command, a Run
  button. What the switch printed appears under the command (the first million characters of a
  longer answer), and a command the switch refuses is shown with the switch's reason. A command is
  never typed whole: every word is one of the list's, every value passes its slot's check, and a
  word is never shortened, so only a listed form is sent. A command that can run for minutes or
  print a great deal (`tech-support`, `internal`, `consistency-checker`, `forwarding`, `routing`,
  `logging onboard`, `running-config all`) asks once more first. NXray's own account runs it, or
  the stored admin login in the stored mode; a command the role refuses shows the refusal. Each
  run is written to the Activity log. Tried on cisco-25gb with a read-only login (2026-12-14):
  one bare form of each of 657 commands: 552 printed, 104 were refused with the switch's reason
  (feature off, not supported on this model, the saved configuration busy), 68 need a value, 238
  heavy ones were not sent, and one `show startup-config` read timed out. The pages themselves
  were not driven with every command.
- **Route-map, ACL, time-range, QoS and control-plane policing options (#167).** The
  **Routing policy** page's route-map entries gained the match lines `as-number` (also from an AS
  path list), `evpn route-type`, `extcommunity`, `ip` and `ipv6 multicast` (rendezvous point and
  its type, group, group range, source), `ip` and `ipv6 route-source`, `mac-list`, `ospf-area` and
  `source-protocol`, and the set lines `as-path tag`, `comm-list` and `extcomm-list ... delete`,
  `dampening`, `evpn gateway-ip`, `extcommunity` (4byteas-generic, color, cost, evpn rmac, rt),
  `forwarding-address`, `ip` and `ipv6 address prefix-list`, `ipv6 default next-hop`, `ipv6
  precedence`, `nssa-only` and `path-selection ... advertise`. The **ACLs** page's entries take
  `fragments`, `telemetry_queue`, `telemetry_path` and `capture session`, and an ACL (an ARP ACL
  too) takes `capture session`, `fragments`, `extension-header` (IPv6) and `ignore routable`.
  A time range on the Switch-wide settings page takes repeating entries on chosen days or from one
  day to another, and start and end dates. The **QoS** page's class-maps gained the matches on
  another class-map, discard class, MPLS experimental bits, packet length, RoCE ports and
  protocol, and the `not` form of each match; a class in a classification policy-map gained the
  discard class, type of service, MPLS experimental, MAC rewrite, out-interface, `goto-pmap`,
  `police pps`, `dpp set-qos-group` and the action lines (`action-drop-pkt`, `copy-action`,
  `divert-action`, `forward-normal` and others); a queuing class gained `afd`, `bandwidth`,
  `burst-detect`, congestion control, `random-detect`, `queue-limit`, `shape` and `logging drop
  threshold`; a network-qos class gained the `pause` lines. New places: class-maps of type
  queuing, classes of type psp and inline classes (with their own match lines), and table-maps.
  The **Control-plane policing** page now changes the control plane: class-maps and policy-maps
  of type control-plane (matches on exceptions, protocols, redirects and ACLs; a rate limit and
  CoS per class), the policy applied to the control plane (also the dynamic one) and its scale
  factor. These changes need the broad role or a stored admin login; Cisco's own `copp-system-p-`
  names are refused. None of the lines was tried on a switch: they are built from the switch's own
  command list, and a line the switch refuses is shown with its reason.
- **VLAN, MLD snooping, IPv6 first-hop security policy and multicast VLAN registration lines on
  the Switch-wide settings page (#166).** New places on the page: **VLAN** (`mac
  packet-classify`, `remote-span`, `permit vlan`; the page warns that entering a VLAN number the
  switch does not have makes that VLAN), **VLAN configuration** (per-VLAN MLD snooping on and off
  with its querier, timers, fast leave, report suppression and flooding, router ports, report and
  group filters, static groups, group timeout, proxy queries and optimised flood; `layer-2
  multicast lookup mac`; attaching an IPv6 snooping, DHCPv6 guard or RA guard policy; `untagged
  cos`), the lines inside an **IPv6 snooping policy** (trusted port, address tracking and
  lifetimes, device role, address limit, security level), a **DHCPv6 guard policy** (trusted
  port, device role, preference limits) and an **RA guard policy** (trusted port, device role,
  hop limits, managed and other configuration flags, router preference), each made and deleted
  from the page, and the **multicast VLAN registration** block (`mvr-vlan`, `mvr-group`,
  `mvr-suppress-query vlan`). A VLAN access map entry on the ACLs page can now also drop with a
  log (`action drop log`) or redirect to a port (`action redirect`). None of the lines was tried
  on a switch: they are built from the switch's own command list.
- **VLAN interfaces, loopbacks, tunnels and the NVE interface on the Interface settings page
  (#165).** Four new places next to the ports: pick a VLAN interface, a loopback, a tunnel or
  `nve1` to see and change its lines. The lines the page already had for routed ports (IPv4 ARP
  and proxy ARP, redirects and unreachables, reverse path check, IGMP, IPv6, MLD and neighbor
  discovery, site of origin, inherited port profile, shutdown force) are offered on each of
  them where the switch lists them, and the lines only these interfaces have are new: `autostate`,
  `carrier-delay` (seconds or milliseconds), `ip drop-glean`, `ip arp delete-adj-on-mac-delete`,
  `ip arp refresh-adj-on-mac-delete`, `ip arp unnum-svi-dup-ip-detection`, `ipv6 forward`, `ipv6
  nd delete-adj-on-mac-delete` and `ipv6 nd local-proxy` for a VLAN interface (also in a port
  profile of type interface-vlan), and `qos-mode pipe` for the NVE interface. The interface must
  exist: it is made on the Routing, Loopbacks, Tunnels or VXLAN page. A tunnel is not in the
  broad role's port list, so its changes need the stored admin login, as for mgmt0 and
  sub-interfaces. None of the lines was tried on a switch: they are built from the switch's own
  command list.

- **Interface settings page: every interface line the switch lists that no other page sends
  (#164).** New page **Interface settings** (Configure), for Ethernet ports, port-channels,
  sub-interfaces, mgmt0 and port profiles. The page has well over a hundred settings, so it draws
  the forms of one place at a time: pick a port, port-channel, sub-interface or port profile,
  then open a group. The places that already have a setting of the page are listed, and a table
  shows every line set. Groups: **Link and media** (beacon, buffer boost, receiver tuning delay,
  error-disable on an ACL exception, ingress MTU, link debounce, active jitter management,
  adaptive tuning, link loopback, MAC-up and bring-up timers, transmit reset skip, MDIX, media
  type, auto-negotiation, energy-efficient Ethernet, speed negotiation limits, speed group,
  time-stamp source IDs, send-only links, MAC classification, time tags, port type, medium,
  inherited bandwidth, CoS of untagged traffic, the sub-interface VLAN, ARP storm control,
  `shutdown force` and `shutdown lan`, site of origin), **Logging and SNMP**, **LLDP** (DCBX
  version, management addresses, the VLAN TLV), **Profiles and chassis**, **Switchport**
  (autostate exclusion, blocking unknown traffic, EtherType, host and isolated ports, MAC
  learning off, monitor ingress, phone priority, multi-tag trunks, virtual Ethernet bridge,
  voice VLAN), **VLAN mapping**, **Layer 2 protocol tunnelling** (protocols, double tags, drop
  and shutdown thresholds), **Spanning tree** (cost and priority per bridge domain, line-card
  upgrade mode), **IPv6 first-hop security** (DHCPv6 guard, RA guard, snooping), **Multicast VLAN
  registration**, **Tap aggregation and MPLS**, **Port-channel and LACP** (graceful convergence,
  most links, delay, suspend, vPC convergence, BFD for the port-channel, hash distribution, load
  defer), **IPv4** (gratuitous ARP, ARP timeout, directed broadcast, forwarding, per-packet
  load sharing, proxy ARP, redirects and unreachables, unnumbered, reverse path check),
  **IGMP**, **IPv6**, **MLD** and **IPv6 neighbor discovery** (duplicate address detection,
  flags, prefixes, router advertisements with DNS servers and search lists, timers, routes and
  router preference). A port profile takes the same lines (with its own `max-ports` and `state
  enabled`); a sub-interface can be made and deleted from the page. A line goes through the
  usual confirm page, and one the switch refuses is shown with the switch's reason. mgmt0 and
  sub-interfaces are not in the broad role's port list, so changes to them need the stored admin
  login. Left out: the 10 commands the switch lists for VLAN, NVE and loopback interfaces only
  (`autostate`, `carrier-delay`, `ip drop-glean`, `ip arp delete-adj-on-mac-delete`, `ip arp
  refresh-adj-on-mac-delete`, `ip arp unnum-svi-dup-ip-detection`, `ipv6 forward`, `ipv6 nd
  delete-adj-on-mac-delete`, `ipv6 nd local-proxy`, `qos-mode pipe`; #165), and the 8 `delay`
  and `threshold` lines of tracked objects, which the Tracked objects page has. None of the lines
  was tried on a switch: they are built from the switch's own command list.

- **Monitoring commands on the Switch-wide settings page and the Call Home, EEM, Tracked
  objects, Monitor sessions and Flow analytics pages (#163).** New groups on the Switch-wide
  settings page: **Logging** (the level of each of the 121 facilities the switch lists, link and
  trunk status events, the history, the ACL log cache, module messages, the origin of a message,
  rate limit, strict RFC 5424, secure logging with OCSP, and sharing logging settings over CFS),
  **NTP** (access groups, control and private queries, authentication keys and trusted keys,
  logging, master, passive, peers, the source address and interface), **SNMP** (users, traps,
  contexts, the counter cache, packet size, engine ID, source interfaces, TCP sessions and the
  other switch-wide lines), **sFlow** (counter interval, datagram and sampled sizes, extended
  switch data), **Diagnostics and ICAM** (boot-up level, health monitoring tests, intervals and
  syslog; ICAM's entries, interval, TCAMs, system alarms and 80 scale limits) and **Other
  monitoring** (the configuration archive, the analytics cluster, an EEM policy file and
  applying private VLAN changes). New places on the page: the configuration archive
  (`time-period`, `write-memory`, `archive config`), each VRF (permitted VRFs, VPN ID and the
  whole-switch lines of IP auto-discard, domain list, SSM translation, multicast RPF and service
  reflection typed inside the VRF) with its IPv4 and IPv6 `maximum routes`, port profiles
  (`max-ports`, `state enabled`) and the packet-drop profile. The `event manager` line is sent
  with the switch's admin login, asked for on the confirm page. **Call Home** gains an alert
  group's own show commands (up to five a group), the SMTP server form, the web and email
  addresses of the switch's own profiles without a number, and the `email` mail server.
  **EEM** applets gain the tag, period and priority of a syslog event, a tag for a counter event
  and the events for one module, a module failure, a GOLD test, internal link flaps, CDP
  neighbours, power over budget, an SNMP value, the system manager's memory and switchover,
  module and sensor temperature, and a test match. **Tracked objects** take a wait in
  milliseconds. **Monitor sessions** gain filters (IPv4 and IPv6 ACLs, two networks, control
  packets), automatic rate limit, forwarding drops and VSAN sources, the ERSPAN header type and
  marker packets, and the ERSPAN time-stamp precision. **Flow analytics** records can count
  packets and note the TCP flags, and an event can capture ACL, buffer and forwarding drops and
  latency over a limit. Left out, because the switch's list gives no way to reach them: the
  `profile` mode's `start-threshold` and `stop-threshold` and the `param-inst` mode's `verify
  profile`; `show current` and `show pending` are show commands with nothing to set. None of
  these lines was tried on a switch.
- **Management access and sign-in security on the Switch-wide settings page and the SSH and
  certificates page (#162).** New groups on the Switch-wide settings page: **SSH and Telnet**
  (weak ciphers, the ciphers, key exchange algorithms, host key types and message codes the SSH
  server offers, idle timeout, sign-in attempts and time, key renewal, Telnet sign-in attempts),
  **NX-API** (the HTTP and HTTPS listeners and ports, idle timeout, weak ciphers, TLS versions,
  the VRF it listens in, its certificate and key files, client certificates), **Passwords and
  sign-in rules** (password prompt, secure mode and strength check, password length and life,
  sign-ins at once per account, logs of successful and failed sign-ins, the banner after
  sign-in), **AAA and RADIUS** (ban after rejected sign-ins, accounts that skip AAA, directed
  requests, the message authenticator, the encrypted RADIUS key, the RADIUS test account and
  interval, role feature groups), **Key chains** (hide MACsec and tunnel encryption keys) and
  TrustSec. New places on the page: the terminal lines (`line vty` and `line console`: idle and
  longest session, logout warning, sessions at once, access lists, the console's data bits,
  parity, stop bits and screen width), mgmt0's ARP lifetime, RADIUS dynamic authorization (port,
  key and the servers that may send changes), a role's VLAN and VRF policies, and the fabric
  database's LDAP, XMPP and RADIUS servers with their database tables, accounts, JIDs and shared
  secrets. The lines that begin `aaa`, `radius-server` or `role` go only with the stored admin
  login; the page says so before sending. The **SSH and certificates** page gets the OCSP
  server and the other revocation checks of a trustpoint, deleting its revocation list, the
  certificate lookups (local, remote, over LDAP), fetching a revocation list, requesting a
  certificate, exporting to a PKCS#12 file, the SSH certificate sign-in and its maps, the trust
  pool (bundle address, source interface, VRF, web proxy) and certificate maps with their
  subject and alternative-name filters. None of these lines was tried on a switch.
- **Every switch-wide command on the Switch-wide settings page (#161).** The page now covers
  each switch-wide configuration command the switch lists that no other NXray page sends,
  about 290 settings in new groups: LLDP and CDP timers and what LLDP sends, port-channel
  hashing and the LACP system MAC, host names and the domain search list, the FTP, TFTP, SSH,
  Telnet, ping, traceroute and RADIUS source interfaces, boot lines, the command line's
  aliases and clock format, sign-in blocking and password recovery, configuration sync and
  profiles, CoPP profiles and rate limits, QoS, the hardware's TCAM and forwarding profiles,
  packet checks and queues, ARP and IPv6 neighbour discovery, IPv6 first-hop security
  policies and bindings, IGMP and MLD, multicast routing and service reflection, the MAC
  address table, BGP community lists, MPLS label stripping, VXLAN and EVPN, spanning-tree
  domains, routing templates, switch and module behaviour, and the event-history sizes. A
  family of on/off lines (the packet checks, the hardware profile switches) is one setting
  with a list to pick from. Settings that need a restart or can cut traffic say so on the
  confirm page; boot lines ask for the switch's admin login. A new **Set on the switch** table
  lists every line of the page the switch has, several host names or list entries included.
  The Priority flow control page gets the watchdog's interval, shutdown and restore
  multipliers and its forced mode. None of these lines was tried on a switch.
- **Power mode on the Dashboard and the Switch-wide settings page (#160).** When the switch is
  set to combined power mode, a supply left without power on purpose no longer turns the
  Dashboard's Power draw tile red: the tile reads "1 of 2 supplies in use, combined mode" and
  stays green as long as the supplies in use can carry the switch, and neither the Needs
  attention box nor the alert e-mails and webhooks report that supply or the fan inside it. A
  supply that has failed, or supplies that cannot cover the draw, are still reported, and in the
  backup modes (ps-redundant, insrc-redundant) all three work as before. The Power card's **All
  figures** shows the mode the switch is set to next to the mode it runs in. The Switch-wide
  settings page has a new **Power and fans** section to set the power redundancy mode (with what
  each choice means), add extra fan speed, and set the fan SPROM and module power-off lines. The switch refuses
  these four lines to NXray's own account ("Permission denied for the role"), so the confirm
  page asks for the switch's admin login for that one change (never stored), as the restart
  form does, and sends it with that login; with the stored admin login nothing is asked (#181).
  The same goes for the other Switch-wide lines the broad role refuses: boot lines, `aaa`,
  `radius-server`, `tacacs-server` and `role` lines, and `event manager` lines.
  The combined mode is read the way the switch prints it ("Non-Redundant(combined)" in the
  power report, `power redundancy-mode combined force` in the configuration), so the Power draw
  tile turns green and the Switch-wide settings page shows combined after the change (#181).

### Changed

- **The README is shorter and matches the project (#193).** The 50-line status sentence and the
  long Roadmap, with its per-stage notes, are replaced by a grouped *What it does* list and a short
  *What has not been tried* section. The test count badge now says 10685, and the README, AGENTS.md
  and the feature request template no longer describe the project as a list of stages to build.
- **The switch package carries a newer Python and newer libraries (#179, #180):** Python 3.15.3
  (python-build-standalone build 20261211, was 3.15.2 build 20261201), fastapi 0.168.1 (was
  0.168.0), uvicorn 0.57.0 (was 0.56.0) and pyyaml 6.0.5 (was 6.0.4). The package build checks
  the new Python against the checksum published with the release.

### Fixed

- **The NXray on the switch page showed only a refusal on the switch itself (#192).** NXray running
  on the switch asked for the stored admin login before it showed anything, and the red box told
  the reader to change the Switch page's role setting. The page now asks for the switch's admin
  username and password on the page; the switch checks them, and they are used for that one
  request and never stored. Start, stop, restart, update and remove ask for them again on their
  confirm page. An install with the stored login, or an NXray on another machine, works as before;
  the refusal for that case is reworded.
- **A Dashboard tile chart drew its line on the top edge (#184).** When the highest point was
  itself a round scale value, such as the Temperature tile at a steady 50°C (scale 0, 25, 50), the
  line lay along the top and the chart looked as if it had not rescaled. The scale now goes up to
  the next round value (0 to 100°C), so the line sits inside the chart.
- **"Unsaved changes" stayed in the top bar after the configuration was saved (#183).** The label
  is a note NXray keeps when it changes the switch, and only its own Save config cleared it, so a
  save made on the switch itself, or a change that was undone, left it on while the Config page
  said everything was saved. Opening the Config page (or the restart page) now clears the label
  when the switch says the running and saved configurations are the same.
- **NXray on the switch: the page refused connections after a reload (#178).** The start rule
  fired before the interface had its address, so nginx could not listen and stayed down while the
  program kept running. NXray now waits (up to three minutes, then starts anyway and logs what is
  missing) until its address is the switch's own, and stops the whole program when nginx or the
  app stops. `nxray-switch.sh status` gained a `page answers` line, checks the page, and exits
  with 1 when it does not answer. A switch that already has the old tool needs
  `nxray-switch.sh` updated (the update replaces it).

- **Switch-wide settings: the Interface lists were empty (#177).** The Logging, DNS and HTTP
  source interface forms offered no interface to pick, so none of the three could be set. The
  page now reads the switch's interfaces and VRFs and offers mgmt0, the ports, port-channels,
  VLAN interfaces and loopbacks.

## [0.4.3] - 2026-12-13

### Added

- **Dismiss a Needs attention line on the Dashboard (#156).** Each line has a **Dismiss** button,
  and **Dismiss all** appears when there are several. A dismissed line stays hidden for that
  NXray account while it is the same problem, and shows again when something new happens:
  another restart, another port, or a sensor going from its minor to its major limit. A
  dismissal is forgotten once its problem is over. **Show again** brings back every dismissed
  line.
- **Temperatures and power as headroom bars on the Dashboard (#152).** Each temperature sensor is
  a bar from 0°C with its minor and major limits drawn across it and how many degrees are left
  below the next limit. Each power supply is a bar of its output against its capacity, followed by
  **All supplies** against what the switch can count on in its power mode, with the watts to
  spare. Hovering over a bar gives its figures, and **All figures** under each card opens the full
  table as before; an open **All figures** stays open while the Dashboard refreshes. The Switch
  card now shows only the uptime and the last restart: the name, model and NX-OS version were the
  same as in the top bar.
- **One Needs attention box on the Dashboard (#151).** Besides hot sensors and failed fans or
  power supplies, it now lists a last restart that was not a normal one (for example a kernel
  panic), with when it happened by the switch's clock; ports whose errors, discards or CRC errors
  rose in the last hour; and ports whose link went up and down three times or more in the last
  hour. Each line links to where it can be looked into: the card further down, the switch's log
  or the port's page. A reload, a software install or upgrade, or the power being switched off and
  on count as a normal restart. History now also stores each port's link resets, one count a
  minute, for this. With history off, no port is listed.
- **Dashboard traffic cards all the same size (#150).** Each card keeps its own scale and shows
  the link's speed beside In and Out. Every card is the same size, three to a row, busiest
  first, and the cards of a last row that is not full share it, so the grid has no gaps; each
  chart keeps a calm height with its text at the page's size on any screen width, where it used
  to grow with the card and fill a wide screen (#154). The whole Dashboard is now about half its
  old height: smaller cards, text, tiles, port strip and charts, the legend on each card's figures
  line, and the Switch, CPU and memory, Power, Temperatures, Fans and CPU and memory chart cards
  side by side instead of one per row. The live part of each chart is now the
  average of the minute up to each point: the switch renews its byte counters only about every 2
  seconds, so single 2-second readings swung between nothing and double, which made a sharp jump
  where the stored one-a-minute samples ended.
- **Health tiles on the Dashboard, under the Ports card (#149).** The green "all OK" line is replaced by a
  row of tiles: CPU, memory, power draw, temperature and ports up. Each shows the figure now and
  the last 10 minutes as a small chart with its scale from zero on the right (0 to 100% for CPU
  and memory) and the times under it, like the traffic cards, drawn from the refresh's readings
  and, where there was none, the stored samples; hovering shows the lowest and highest of those minutes. A tile
  turns amber or red when its figure needs a look: CPU or memory at 70% or 90%, a power supply
  that is not OK, a sensor at or above its minor or major limit (that sensor is then the one
  shown, otherwise the hottest), or fewer ports up than earlier in the 10 minutes. The tiles
  refresh with the rest of the Dashboard. Each tile's chart stretches to fill the width the tile gives it, at a fixed height, with its
  text kept at one size.
- **The Dashboard draws every port (#148).** The Ports card used to give four counts (Ethernet
  ports, Up, Down, No transceiver). It is now a small front panel with every port in its place,
  coloured by **State** (link and speed) or **Traffic** (share of the link's speed in use,
  measured from the byte counters), with a count per colour. Hovering over a port shows its
  name, label, state, speed and In and Out; clicking it opens it on the Ports page with its side
  panel. It refreshes with the rest of the Dashboard and sits at the top of it, above the health
  tiles (#155). Opening the Dashboard now also reads every port, through the same shared reading
  as the refresh and the Ports page.

### Changed

- **The switch package carries newer libraries (#147):** fastapi 0.168.0 (was 0.165.2), uvicorn
  0.56.0 (was 0.55.0), uvloop 0.24.0 (was 0.23.0) and idna 3.22 (was 3.21).

## [0.4.2] - 2026-12-06

### Fixed

- **The switch package is on the release (#145).** v0.4.0 and v0.4.1 were published without
  `nxray-switch.tgz`, `nxray-switch.sh` and their signatures, and v0.4.1 without a container
  image, so the install links that follow `releases/latest` and **Update now** on the switch found
  no file. v0.4.2 carries the files and the image. Use v0.4.2 or newer; it also contains
  everything in v0.4.0 and v0.4.1.

## [0.4.1] - 2026-12-06

### Fixed

- **The switch package is missing from v0.4.0 and v0.4.1 (#142).** v0.4.0 was published without
  `nxray-switch.tgz`, `nxray-switch.sh` and their signatures, because the build tried to add them
  after the release was published and GitHub refuses that for an immutable release. The links in
  `docs/install-on-switch.md` that follow `releases/latest` and **Update now** on the switch
  therefore found no file. v0.4.1 was published the same way and has no files either; a release
  made on the releases page gets them only while GitHub's immutable releases setting is off.

## [0.4.0] - 2026-12-06

### Added

- **A sign-in has a longest life (#137).** A sign-in used to last as long as it was used: every
  click moved its end forward, so a copied session cookie stayed good for months for anyone who
  kept using it. A sign-in now also ends `NXRAY_SESSION_MAX_HOURS` after it began (default 168,
  7 days; 1 to 8760), however much it is used, and the sign-in page says why: "You were signed
  out because a sign-in lasts at most 7 days, however much it is used." The browser's cookie is
  kept no longer than that either. Sessions already open when this version starts count from
  the time they were signed in, so one older than the setting ends at its next click.
  `NXRAY_SESSION_HOURS` (idle time) is unchanged. Described in `SECURITY.md`,
  `docs/configuration.md` and `nxray.env.example`.

- **The switch package and the install tool are signed by the release build (#134).** An update
  on the switch runs as root and was checked only against a checksum published next to the
  package, so anyone who could replace a release's files could replace the checksum too. The
  release and beta workflows now sign `nxray-switch.tgz` and `nxray-switch.sh` (ECDSA P-256, with
  the secret `NXRAY_RELEASE_SIGNING_KEY`; they stop when it is missing) and attach the `.sig`
  files. The tool has the public key built in (also `switch/nxray-release.pub`, whose fingerprint
  is in the docs) and refuses an install or update, from the command line or from **Update now**,
  of a package it did not sign, before anything is stopped or replaced; the tool inside the package
  is covered by that signature. A package given with `--package` needs its `.sig` beside it, or
  `--allow-unsigned` for one you built yourself. The install steps now have you check the tool's
  signature before the first run. An install made before this updates once with its old tool
  (checksum only); that update brings the new tool. Tried with OpenSSL 1.0.2 on the switch (a
  throwaway key, nothing installed); the build of v0.4.0-beta.9 made the signatures and the
  tool's signature checks out against the built-in key, but an install or update on the switch
  from a signed release has not been tried.

- **An NXray on the switch sees new versions and updates itself (#126).** An NXray that runs on
  the Nexus switch (Python on the switch) never learned that a newer release was out, and its
  Settings page told the reader to run `docker compose`, which does not exist there. Its
  **Settings > Updates** card now checks GitHub's list of releases once a day (and on **Check
  now**), shows the version that runs and the newest one, and speaks of the switch instead of
  Docker. **Include beta versions** works as before. **Update now** has the install tool download
  the release's switch package, replace the one on bootflash and restart NXray; the accounts,
  saved switches and history stay, and if the download or the start fails the old package keeps
  running and the card says what the tool printed. The by-hand command is on the card and in
  [Running NXray on the switch itself](docs/install-on-switch.md#updating-from-the-settings-page).
  The tool writes `NXRAY_ON_SWITCH=true` into the settings it starts NXray with, and adds it to an
  install made before it existed. The check reads GitHub with certifi's list of certificate
  authorities, because the switch's Python found none of its own and every check failed. Tried on
  one switch (Nexus N9K-C92160YC-X, NX-OS 9.3(16)): the check, and Update now run as NXray's own
  user through `sudo` (a version with no package failed at the download and left NXray running);
  not yet an update to a newer release.

- **Run NXray on the Nexus switch itself (#125).** NXray needed a second machine (a Docker host
  or VM) to reach the switch, and had no web page when that machine was down. Each release (and
  beta) now carries `nxray-switch.tgz`: NXray's own Python, libraries and nginx, about 60 MB,
  built for the switch's older C library, plus `nxray-switch.sh`, a tool run in the switch's bash
  shell. `check` and `plan` look at the switch and list every change; `install` saves a copy of
  the running configuration, asks, gives a VLAN interface an address, keeps or adds the default
  route, moves NX-API to the default VRF (the install says it replaces the management listener),
  adds an EEM rule that starts NXray after "System ready" and starts it; `undo` puts back only
  what the install added. `start`, `stop`, `status` and `update` (with the old version put back if
  the new one does not answer) are there too. A new **NXray on the switch** page (Switch, NXray
  admin, stored admin login) shows whether it runs, its address and whether it starts after a
  reload, and starts, stops, restarts, updates and removes it. [Running NXray on the switch
  itself](docs/install-on-switch.md) covers the three ways (Python on the switch, the main way;
  Docker on another machine as before, the second choice; and Docker on the switch by hand, not recommended: the switch's Docker is
  too old, the page is not reachable on the management address without a relay program, and a
  scripted try ended in a kernel panic), a factory-default and a production switch, and the limits. Tried on one
  switch (Nexus N9K-C92160YC-X, NX-OS 9.3(16)); not on a factory-default one.

- **A time zone for the times NXray shows (#110).** Every time was in UTC with no way to
  change it, so graph labels, the activity log and alert times were hours off for anyone not on
  UTC. **Settings** now has a **Time zone** card: an admin picks a zone from the list and the
  graph labels, the activity log, the alert history, the times in alert e-mails and messages, the
  backups, the Traffic page and the update check all show that zone's clock, with its summer
  time. UTC stays the default. The notes under the graphs name the zone, and the activity CSV
  (`time_utc`) and the webhook times stay UTC. The switch's own clock is not changed.
- **Live traffic cards on the Dashboard (#107).** The Dashboard now opens with **Traffic, last 40
  minutes**: a card for each of the eight busiest ports and port-channels, drawn like TrueNAS's
  network interface cards, with the name, the newest In and Out, whether the link is up, and a
  chart with In as a filled area above the line and Out below it. A port-channel's card adds up
  its member ports. The newest part is measured from the byte counters at each refresh (every 2
  seconds on Live) and the part before it comes from the stored one-minute samples, so the cards
  are full as soon as the page opens. The Dashboard refreshes by itself (the Refresh box shows
  Live there, even for a browser set to Off); the health figures are then read at most every 10
  seconds, and the list of port-channels once a minute.

- **A 12-hour or 24-hour clock for every time NXray shows (#123).** **Settings** now has a
  **Clock** choice next to the time zone: 24-hour (18:30) or 12-hour (6:30 PM). The graph
  labels, the pages, the activity log, the alert messages and the "Updated" time at the top
  of a page all follow it and the chosen zone. The "Updated" time used the browser's own
  clock and zone before.
- **The switch's time zone is a drop-down, and its time can be set from NXray (#124).** Settings
  only changes how NXray writes times; the switch keeps its own zone. On Switch admin, under
  **Clock**, **Time zone** is now a list of zone names like the Settings one (starting at NXray's
  zone) that sets the switch's `clock timezone` and `clock summer-time` (for America/New_York:
  `clock timezone EST -5 0` and the US March-to-November rule), and **Set the time from NXray**
  sets the switch's clock from NXray's clock, written in the switch's own zone. Both show the
  lines on the confirm page. The old typed-in forms moved into **Zone and summer time, typed
  in**, for a zone the list cannot give the switch (one whose summer-time dates change from year
  to year, or that has no letters for a name, such as `-03`).

### Changed

- **NXray on the switch is the main way to run NXray; Docker on another machine is the second
  choice.** From this release the README, the Quick start, the requirements and the reading list
  lead with the install on the Nexus switch itself (Python, no Docker, no second machine), and
  Docker on another machine is described as the alternative that still works and is kept up to
  date. [Running NXray on the switch itself](docs/install-on-switch.md) now opens as the main
  install guide and orders the three ways Python on the switch, Docker on another machine, Docker
  on the switch (not recommended); [Installation](docs/installation.md) says which of its parts
  apply to an NXray on the switch too; [Configuration](docs/configuration.md) says where the
  settings live and how to apply a change in each way; the sFlow steps on the
  [Traffic](docs/traffic.md#measured-with-sflow) page and the threat model in
  [SECURITY.md](SECURITY.md) cover the switch; and the bug report form asks how NXray runs and
  where its log is.

- **The Dashboard explains Intake and Exhaust (#111).** With the fans blowing back-to-front, the
  Exhaust sensor can read a degree or two below Intake, which looked like a fault. When the
  switch reports its fans as back-to-front, a note under **Temperatures** now says that Intake
  and Exhaust are the switch's names for where the sensors sit, that air goes in at the power
  supplies and out at the ports, and that a colder Exhaust is not a fault.

### Fixed

- **The exact version is no longer shown to anyone who is not signed in (#136).** `/healthz`
  answered with the version, and the sign-in page's footer said `NXray v…`, so a scan of a
  network could pick out installs of a release with a known problem. `/healthz` now answers
  `{"status": "ok"}` only (the container health check and the install tool look at the status
  code, so they are unaffected) and the sign-in page has no footer. The version stays in the
  left-hand menu after sign-in and under Settings. The bug report template no longer points at
  `/healthz` for the version.

- **NXray on the switch answers on the address it was installed on only (#135).** Its sign-in
  page (plain HTTP and the built-in HTTPS) and the sFlow listener answered on every address the
  switch has in the default VRF, so every other VLAN interface and loopback was one more place to
  reach the sign-in page. The install tool now writes `NXRAY_LISTEN_ADDRESS` to the settings file;
  the web page, nginx and the sFlow listener bind to that address only, and the tool's own
  readiness check asks that address. An install made before this starts with its address from the
  tool's state file at its next start (set the line to nothing to go back to every address).
  Docker installs are unchanged: the setting is empty there. Not tried on a switch.

- **The package built for the switch is built and checked as carefully as the Docker image
  (#133).** Its nginx libraries were copied from a Debian image that was never upgraded, so the
  switch ran OpenSSL 3.5.9 where the image had 3.5.10; the build now runs the image's
  `apt-get upgrade` first. The standalone Python it carries is refused unless it matches a
  pinned SHA-256, and the libraries come from `switch/requirements.txt`, exact versions with the
  checksum of each file (made for the switch's older C library), so two builds of one version
  carry the same libraries and a changed download stops the build. pip is left out of the
  package after the install, as in the image. CI now scans the package's Python and libraries
  and nginx's Debian packages with Trivy (high and critical, same exceptions as the image), and
  Dependabot watches `switch/Dockerfile.package`, which it skipped, so its base images follow the
  image's. A weekly check opens an issue when the pinned Python or the library list is behind.
  Built and scanned in containers; the weekly check and Dependabot's new entry have not run yet.

- **On the switch install, the switch admin login typed to restart the switch was never checked.**
  The switch's own command line, which an NXray on the switch uses instead of SSH, never asks for
  a login, so **Config > Restart the switch** restarted the switch for any username and password
  typed in (the reload form accepted made-up ones). It now checks the typed login with the
  switch's NX-API first, as the switch's SSH sign-in would, and refuses a wrong login, an unknown
  account and an account without the `network-admin` role. SECURITY.md already said the login is
  asked each time; it now also says the on-switch install checks it. Checked with a pretend
  command line and a pretend switch; not tried on a real switch.

- **On the switch install, sFlow never reached NXray, and the page said it was already set up
  (#132).** A switch does not deliver sFlow to an address it has itself: with the collector set to
  the switch's own address in VRF default the switch counted the datagrams as sent, and none
  arrived (tried with the VLAN address, another VLAN address and 127.0.0.1 in VRF default, and
  the management port's address and 127.0.0.1 in VRF management). What does arrive is the setup
  where the collector is the address NXray is opened at, reached in VRF **management**: the
  samples leave through the management port and come back in over the network, from the
  management port's address, so that address also has to be the **agent address** or NXray
  ignores the samples. On an NXray that runs on the switch, **Send sFlow to NXray** now fills the
  form with that setup (the management port's address is read from the switch), also when the
  switch already sends to itself, so the page offers the change instead of "Nothing to change".
  A setup that cannot arrive (the switch's own address in a VRF other than management, the
  management port's address as the collector, or another agent address) is refused with the
  reason. A collector on another machine is left as it is. The hints under the form say why. The
  management port has to be on the same network as the switch's address. NXray on another
  machine is unchanged. Tried on one switch (Nexus N9K-C92160YC-X, NX-OS 9.3(16)): the setup
  made from the Traffic page filled the VLAN and device charts.

- **An NXray on the switch did not listen for sFlow, and the Traffic page told it to do Docker
  steps (#131).** On the Python install on the Nexus switch, **Send sFlow to NXray** set the
  switch up but NXray's collector stayed **Off**, and the page, the hint under **UDP port** and the
  "Done" message told the reader to edit `nxray.env` and `docker-compose.yml` and run `docker
  compose up -d`, none of which exist there. **Set up sFlow** now also makes NXray start
  listening on the UDP port in the form, at once and with no restart, and keeps
  `NXRAY_SFLOW_PORT` in `/bootflash/nxray-switch/settings` (the line `install --sflow` writes) so
  it listens again after a restart. It does this when the switch already has the sFlow lines, too
  ("Nothing to change"). If the port is taken, or the file cannot be written, the message says
  so and what to do. NXray on another machine keeps its text and behaviour: the port has to be
  published in its compose file, which NXray cannot change.

- **An NXray on the switch could not turn on port changes or do any other step that needs the
  admin login (#129).** Those steps type configuration lines into the switch over SSH, and the
  switch refuses a password SSH sign-in from itself, so **Turn on** on the Switch page stopped
  at "The switch refused the admin username or password over SSH" with the right password.
  An NXray that runs on the switch now types those lines into the switch's own command line
  instead, as the `admin` user it runs as, for the switch whose address is the one it runs on
  (`127.0.0.1` or its own address). That covers turning on port changes and the role upgrade at
  start, the Config page's restart, a pasted CA certificate, and the file copies, install
  checks and `show tech-support` of the Files and Software pages. Another switch added to the same NXray is still reached
  over SSH. Tried on one switch (Nexus N9K-C92160YC-X, NX-OS 9.3(16)) with a throwaway VLAN, a
  throwaway trust point with a pasted certificate, and a test file on bootflash, all removed
  afterwards; not tried: the Switch page's button itself, which would rewrite the role other
  installs use, and a real restart.

- **An NTP server added by name was dropped by the switch even with a DNS server set (#118).**
  On the Nexus 9300 here the name resolves, the line is taken and the switch then removes it,
  also with the DNS server set inside the management VRF and with **Preferred** ticked. After
  adding a name NXray now reads the configuration back and, when the name is gone, adds the
  IPv4 address it finds for the name (same VRF, same Preferred setting) and says so on the page.
- **The Time line on Switch admin fell back to the switch's own text once the switch had a
  summer-time rule (#124).** Its clock text then ends in the summer-time name; NXray now reads
  that name too and shows the time in the chosen zone.
- **Switch admin showed the switch's clock in the switch's own zone, not the one chosen under
  Settings (#121).** The Time line under Whole switch read, for example, `13:27:42 UTC` while the
  graphs read 08:27 in the chosen zone. It now shows the switch's clock in that zone, like the
  other pages (`2026-11-28 08:27:42 EST`). When the switch's own text cannot be turned into a
  moment safely (a summer-time rule on the switch, or a zone other than UTC and the one the
  switch is set to), the page keeps the switch's own text.
- **An NTP server added by name showed "Done" though the switch dropped it (#118).** The switch
  answers the command and then discards a name it cannot resolve in that VRF, so NXray reported
  success for a server that was never kept. After adding an NTP server NXray now reads the
  configuration back and, when the server is not there, shows that the switch did not keep it,
  what a name needs and to use the IPv4 address, instead of "Done"; nothing is then marked as
  unsaved. A server that is listed but has not answered (stratum 16, reach 0) now gets a note
  under the page's title: normal in the first minute; if it stays so, a name may have made the
  switch pick an IPv6 address, which never answers in a VRF with no IPv6 route.
- **There was no way to add a DNS server inside a VRF (#119).** The DNS card only added servers
  with `use-vrf`, which answer lookups from the default VRF; on a switch whose only default route
  is in the management VRF, a lookup made inside that VRF (an NTP server by name) found no
  server, and the help text said the two kinds work alike. **DNS servers set inside a VRF** now
  has an **Add** form (`vrf context <vrf>` then `ip name-server`), and the DNS texts say which
  kind answers which lookups. The limited role needs **Update** on the Switch page once (role
  version 22, which uses the last of the 256 rule numbers a role takes); the broad role needs
  nothing.
- **The NTP servers card said only "type its address" (#120).** It now says the Server box takes
  an IP address or a name, shows an example of each, and says the switch drops a name, so NXray
  adds the IPv4 address it finds for the name instead (#118).
- **"Set the time now" was refused with no way forward (#117).** The switch refuses `clock set`
  while its clock follows NTP or PTP, which is its default even with no NTP server set, and
  NXray only repeated the switch's message. The Switch admin page now says in plain words, above
  the forms, when the clock comes from NTP or PTP and the time cannot be set by hand; a refusal
  is explained the same way; and **Clock** has a new **Clock source** setting (none, ntp or ptp,
  with a warning that none stops NTP and PTP setting the clock) to make it possible. The limited
  role needs **Update** on the Switch page once (role version 21); the broad role needs nothing.
- **One oversized sFlow datagram stopped the sFlow collector for good (#113).** A datagram with an
  absurd sampling rate and frame length stood for more bytes than the database can hold, so
  writing the minute failed and ended the collector's thread: nothing more was stored until NXray
  restarted, while Traffic still said it was listening. A sample claiming a frame over 65,535
  bytes or a sampling rate over 1 in 1,000,000,000 is now refused as damaged, a stored figure
  is capped, and a failed write is logged and skipped so the next minute is still stored.
- **Alerts accepted an e-mail password or webhook secret ending in a line break (#114).** The check
  that refuses control characters let one through at the very end, so the value stored and used
  differed from the one meant. It is now refused like one in the middle.
- **Copying an NX-OS image failed with built-in HTTPS on (#112).** The nginx in front of NXray
  refused any upload over 2 MB with "413 Request Entity Too Large" before NXray saw it, so the
  Files page's **Copy a file to the switch** worked only for small files. Files up to 8 GB are
  now let through on that one page, handed on as they arrive instead of being stored by nginx
  first; every other form keeps the 2 MB limit. With built-in HTTPS off nothing changes.
- **Settings said an uploaded certificate was "in use" when it was only saved (#115).** If NXray
  could not tell nginx to load the new certificate, the page still said "Certificate saved and in
  use" and visitors kept getting the old one. The page now says the certificate is saved but not
  yet in use, and to restart the container.
- **Traffic bursts missing from the stored history (#109).** Each stored minute of a port's In
  and Out was the switch's average over the 30 seconds before the sample, so the other half of
  every minute was never counted: a burst of a few seconds at 25 Gb/s could show as a fraction of
  that, or not at all, on the Dashboard's traffic cards and the History page. Each minute now
  stores what the port's byte counters moved since the previous sample, so every byte is counted.
  The first sample after NXray starts still stores the switch's own figure.
- **Holes in the Dashboard's CPU and memory chart (#108).** The chart was drawn only from the
  readings taken while a Dashboard was open and in view, so each time the tab was in the
  background, or no page was open, left a hole in both lines. It now fills that time from the
  stored samples, one a minute, as the History page's Live window and the traffic cards do, so
  the lines run through the whole 10 minutes.
- **Live graphs on the Traffic and History pages (#106).** Both pages now open on a **Live, 40
  minutes** window and move by themselves, at the pace of the Refresh box in the top bar (it shows
  Live there, even for a browser set to Off). The Traffic page's VLAN cards are drawn from the
  sFlow samples NXray holds in memory, a point every 10 seconds, so a burst shows as it happens and
  the switch is not asked at all. The History page's charts take the newest part from the live
  readings (ports measured from the byte counters, temperatures, fans, power, CPU and memory) and
  the part before it from the stored samples. 1 hour to 30 days stay as they were, one point a
  minute. Live readings are kept in memory only, and only while a page is open.

## [0.3.0] - 2026-11-14

### Added

- **Change switch-wide settings (#102).** The new **Switch-wide settings** page (under
  Configure) sets the logging source interface, the DNS and HTTP source interfaces, TCP path MTU
  discovery, maximum segment size and connection wait, the XML server's session limit and schema
  validation, the ACL log level, the CPU rate limit (log only), onboard failure logging, SNMP
  long interface descriptions and time ranges (made, filled and deleted), and shows each one set.
  It also takes the settings that change forwarding or need a restart (`system default
  switchport`, `system routing max-mode`, `system urpf disable`, `mac-learn disable`,
  `switching-mode`, the `hardware` lines, `ip load-sharing`, `fips mode enable` and others),
  each with a warning; those were built from the switch's own command list and not tried on the
  production switch. `ip icmp-errors source-interface` is listed by the switch but refused, so
  it is not there. Needs the broad role or a stored admin login.
- **Finish the Features page (#101).** Privilege levels, segment routing traffic engineering, NTP and image
  signature checking now have Turn on / Turn off (turning on an MPLS feature installs and
  turns on the MPLS feature set first). The switch does not report NTP or signature checking in
  `show feature`, so those rows say "unknown" and offer both buttons; turning signature
  checking off warns that unsigned images would install. Every other feature without a button
  was tried on the switch one by one and refused (`poe`, `ofm`, `macsec`, `srv6`,
  `hardware-telemetry`, `frequency-synchronization`, `pong`, `mvpn`, `mpls ldp`, `mpls evpn`,
  `mpls oam`, `pnp`, `netflow`, `l2vpn`, `vni`, `evc`, `mvrp`, `bulkstat`, `onep` and the
  switch-internal ones such as `plb`, `rise` and `npiv`); the row now says so, and "not changed from NXray" reads "no
  feature command on this switch".
- **Set up the TWAMP server (#95).** The new **TWAMP server** page (under Configure) shows the
  server's state while `feature sla twamp-server` is on (turned on on the Features page),
  sets its port and idle time and puts the responder line in or takes it out. Tried on a
  switch where the feature was already on; everything put back. Needs the broad role or a
  stored admin login.
- **Make RMON events and alarms (#95).** The new **RMON** page (under Configure) lists the
  switch's events, alarms and high-capacity alarms and makes or deletes them: an event writes
  to the log, sends a trap to a community, or both; an alarm watches one SNMP object (given by
  its dotted number) and fires events when it rises past or falls below a threshold. The
  switch keeps an event's description and owner when it is entered again, so these can be
  changed but only emptied by deleting the event; the page says so. Tried on a switch with
  throwaway events and alarms, all removed. Needs the broad role or a stored admin login.
- **Set up flow analytics objects (#95).** The new **Flow analytics** page (under Configure)
  reads the switch's flow exporters, records, monitors, profiles, filters and events and the
  system settings (`feature analytics`, turned on on the Features page), and makes, changes
  and deletes them. Tried on a switch with throwaway objects, all removed: the Nexus 9200 takes
  the lines but cannot put a monitor on a port and keeps only the IPv4 5-tuple in a record, so
  the page only sets the objects up. Needs the broad role or a stored admin login.
- **See maintenance mode and take snapshots (#95).** The new **Maintenance mode** page (under
  Switch) shows the switch's mode and its maintenance profiles, sets how maintenance mode
  behaves (time limit, waits before the command line and the after-snapshot, the custom
  profile, and the restart reasons that start the switch in maintenance mode), takes and deletes
  snapshots of the switch's interfaces, VLANs and routes, and compares two. NXray never puts the
  switch into or out of maintenance mode, which takes it off the network: that is done at the
  switch. Taking and deleting a snapshot are commands outside configuration mode, so the broad
  role gets two rules for them (rules 41 and 42): Update the port list on the Switch page for a
  broad role written before. Tried on a switch with throwaway settings and snapshots, all
  removed; the profiles are shown only, since a profile cannot be opened over NX-API.
- **Set up LDAP sign-in on the AAA page (#95).** With `feature ldap` on, the **AAA** page also
  shows the LDAP servers (port, wait, bind account, TLS) and groups, and sets a server and its
  TLS, port, wait and bind account (the password is never shown back), the switch-wide wait,
  port and skip time, LDAP groups (servers, VRF, skip time, certificate DN match, group
  validation, search map) and search maps by name. Like the rest of AAA it needs the stored
  admin login and an NXray admin. Tried on a switch with a throwaway server, group and
  search map, all removed; a search map's attribute lines were refused as typed, so they are
  set on the switch, and the `no` forms of the server's port, wait, TLS and bind lines were
  not tried.
- **Manage Smart Licensing (#95).** The new **Smart Licensing** page (under Switch) shows the
  licence features and their use, and, while Smart Licensing is on, whether the switch is
  registered, what it may export and its identity (model and serial number), and reserves
  licences. Turning it on is done on the Features page, and the switch then writes a Call Home
  section to Cisco itself. Registering with a token, renewing and deregistering are not
  offered (they need a Cisco account). Needs the broad role or a stored admin login.
- **See and set gRPC, NETCONF and NX-SDK, and see RESTCONF, Container Tracker and OpenFlow
  (#95).** The new **Programmability** page (under Switch) shows which of the six is on and,
  for each that is, what the switch says of it, and sets the gRPC port, calls at once and
  certificate, NETCONF's sessions and idle time, and an NX-SDK application service. RESTCONF
  and Container Tracker have no setting on this switch beyond their feature; OpenFlow is shown
  only: the Nexus 9200 has no OpenFlow TCAM region, and carving one needs a restart, so its
  switch lines are refused. A feature is turned on on the Features page. Needs the broad role
  or a stored admin login.
- **Ping, traceroute and pathtrace across the VXLAN fabric (#95).** The new **VXLAN OAM**
  page (under Configure) runs VXLAN OAM's ping, traceroute and pathtrace from the switch, to
  an address in a VNI or a VRF, to a host found by its traffic, or to a MAC address, with the
  source port, source address, count, size, interval, timeout, hops, outgoing port, each
  hop's counters and full answers, and shows what the switch printed. It also makes and
  changes OAM profiles and their flows, sets the OAM access list, the authentication key
  (never shown back) and the cross connect heartbeat, turns loop detection on and runs its
  probe and bring-up, shows and clears the tools' counters. Each change and each run shows
  its lines and asks first. It needs the ngoam feature and works with the broad role or a
  stored admin login; a broad role written before needs Update the port list on the Switch
  page to run the tools. Tried on a switch without a VXLAN tunnel, so no OAM message was
  answered; loop detection is refused by a Nexus 9200, and the page says so; the OAM access
  list was not tried.
- **Encrypt VXLAN traffic between sites (#95).** The new **VXLAN tunnel encryption** page
  (under Configure) sets up CloudSec between the border gateways of a multi-site VXLAN
  fabric: key chains and keys (the key never shown back, its algorithm and send lifetime),
  the source loopback, encrypted traffic only, the integrity check, policies (cipher, replay
  window, rekey time), peers with their key chain and policy or certificates, and the links
  that encrypt, with the sessions, policies and keys in tables. Each change shows its lines
  and asks first. It needs the tunnel-encryption feature and works with the broad role or a
  stored admin login. Cisco supports it on the Nexus 9300-FX2 only; other switches refuse
  the feature, and the page says so plainly. The key chain lines were tried on a switch; the
  rest follows Cisco's guide and was not tried.
- **See the VMs servers announce over Edge Virtual Bridging (#95).** The new **Edge Virtual
  Bridging** page (under Configure) shows the switch's VDP role, address, timers and
  counters, and the hosts and virtual station interfaces the servers' virtual switches
  announced, and sets the VDP address, the answer wait, the keep-alive and batch answers.
  Each change shows its lines and asks first. It needs the evb feature and works with the
  broad role or a stored admin login. The page was read on a switch; the settings follow the
  switch's own command list and were not tried there.
- **Follow VMware VMs to their ports with VM Tracker (#95).** The new **VM Tracker** page
  (under Configure) shows each vCenter connection and its state and the VMs behind each
  port, and sets up a connection (its address, VRF, login, extension key, timers, whether it
  makes VLANs and which ones), connects it, syncs it now, turns VM Tracker off on a port and
  hands the VLANs to fabric auto-configuration. The vCenter password is never shown back.
  Each change shows its lines and asks first. It works with the broad role or a stored
  admin login; syncing now needs Update the port list on the Switch page for a broad role
  written before. Tried on a switch with a throwaway connection, without a vCenter:
  connecting and the VM list were not tried.
- **Pair a port with a backup that takes over at once: Flex Links (#95).** The new **Flex
  Links** page (under Configure) shows the pairs with their state and makes or deletes a
  pair of ports or port-channels, with its preemption mode and delay and multicast fast
  convergence. Each change shows its lines and asks first. It needs the flexlink feature and
  works with the broad role or a stored admin login. Cisco supports Flex Links on some Nexus
  9300 models only; a Nexus 9200 refuses the feature, and the page says so plainly. Built
  from Cisco's guide, not tried on a switch that takes it.
- **Route multicast across a VXLAN EVPN fabric (#95).** The new **Multicast over VXLAN**
  page (under Configure) sets up tenant routed multicast: the switch-wide choices (shortest
  path only, the distributed designated router, multicast in EVPN, an anycast border leaf),
  the NVE interface's multicast source, each layer 3 VNI's multicast group, each VRF's flow
  spreading and MVPN route-targets, and the BGP process's ipv4 mvpn and l2vpn evpn families
  (with advertise-pip for vPC border leafs), with a table of the layer 3 VNIs. The BGP page
  now also takes the ipv4 mvpn and l2vpn evpn families on a neighbor, with Rewrite
  route-targets' AS. Each change shows its lines and asks first. It needs the ngmvpn feature
  and works with the broad role or a stored admin login. The feature and the switch-wide,
  VRF and NVE lines were tried on a switch; the route-target, layer 3 VNI and BGP lines need
  BGP and EVPN running and were not.
- **Reserve bandwidth for media multicast with non-blocking multicast (#95).** The new
  **Non-blocking multicast** page (under Configure) shows NBM's defaults, flow policies, host
  policies, flows, defined flows and each interface's bandwidth left, and sets the mode and
  default flow bandwidth, DSCP and policer, the unicast share and ASM ranges, flow policies
  and their groups (with critical priority), which senders and receivers are allowed, flow
  definitions and external links, for the whole switch or an NBM VRF. It says plainly when
  VXLAN is on (Cisco does not support NBM with it) or the TCAM has no room for NBM. Each
  change shows its lines and asks first. It needs the nbm feature and works with the broad
  role or a stored admin login. Tried on a switch with throwaway policies.
- **Set up IGMP snooping (#95).** The new **IGMP snooping** page (under Configure) shows
  snooping switch-wide and in every VLAN, the queriers, router ports, the groups hosts
  joined with their ports, and each VLAN's static groups and report filters. It turns
  snooping on or off, sets report suppression, the general query proxy, group timeouts,
  event history and snooping in VXLAN VLANs for the whole switch, and per VLAN a querier
  with its timers and version, fast leave, explicit tracking, report flooding, router ports,
  static groups and report filters, and shows each VLAN's counters, with buttons that clear a
  VLAN's learned groups, counters or tracked IGMPv3 hosts. Each change shows its lines and
  asks first. It works with the broad role or a stored admin login; clearing needs Update
  the port list on the Switch page for a broad role written before. The VLAN lines and the
  clears were tried on a switch in a throwaway VLAN; the switch-wide lines were not (they
  follow Cisco's guide).
- **Steer traffic through firewalls and other appliances with enhanced policy-based routing
  (#95).** The new **Enhanced policy routing** page (under Configure) shows the ePBR
  services with their end-points, reverse end-points and health probes, the policies with
  their matches and service chains, which interfaces apply them (forward and reverse), the
  state of every end-point's probe, and each counting policy's packets per bucket. It makes
  and deletes services, end-points (with a reverse address for the traffic coming back),
  policies, matches for an IPv4 or IPv6 ACL and the steps of a chain (with what to do when
  a service is down), sets probes (ping, TCP, UDP, a web page, DNS or a tracked object), a
  service's interface and VRF, how traffic is spread over the end-points, turns counting on,
  applies a policy to an interface and clears the counters. A service or policy already in
  use is changed in an ePBR session that NXray commits, as the switch asks; what the switch
  will not change then is refused with the reason. Each change shows its lines and asks
  first. It works with the broad role or a stored admin login; clearing the counters needs a
  broad role written by this version, so the Switch page asks for Update the port list.
  Tried on a switch with throwaway services and policies.
- **Set up NAT from the web interface (#95).** The new **NAT** page (under Configure) shows
  the inside and outside interfaces, the static and dynamic translations, the address pools,
  the timeouts and limits, every translation in use with its packets and time left, the
  pools in use and the counters, and whether the switch has TCAM space for NAT: while its
  nat region is 0 the page says so plainly, since the switch then refuses inside and outside
  on interfaces. It marks an interface inside or outside, adds and deletes static
  translations (an address, or one TCP or UDP port, in a VRF, with a route), address pools,
  dynamic translations to a pool (sharing addresses by port if wanted) or to an interface's
  address, sets the timeouts and the most translations, and clears the translations or
  counters. Each change shows its lines and asks first. It works with the broad role or a
  stored admin login; clearing needs a broad role written by this version, so the Switch
  page asks for Update the port list. Tried on a switch with throwaway translations and
  pools, except inside and outside on an interface, which the switch refuses without NAT
  TCAM space.
- **Make tracked objects from the web interface (#95).** The new **Tracked objects** page
  (under Configure) shows every object with what it follows, its state, how often it
  changed and the lists that use it. It makes and deletes objects that follow an
  interface's link or routing, a route (in a VRF too) or an IP SLA entry, and lists of other
  objects (all up, any up, or enough by weight or percentage, with their thresholds), and
  sets how long an object waits before it changes state. Each change shows its lines and
  asks first. It works with the broad role or a stored admin login. The tracked object
  fields on the HSRP, VRRP and EEM pages now point to it. Tried on a switch with throwaway
  objects.
- **Fold the menu's groups shut (#94).** Pressing a group's heading in the left menu
  (Monitor, Configure, Switch, Admin) hides or shows its pages, so the groups not in use
  take no room. The browser remembers which groups are shut; the group holding the open
  page always opens, and the narrow menu still shows every page.
- **Manage the switch's SSH host key and certificates from the web interface (#88).** The new
  **SSH and certificates** page (under Switch) shows the SSH host key with its fingerprint,
  the RSA key pairs, the trustpoints and every certificate the switch holds (whose it is,
  subject, issuer, expiry, fingerprint). It makes a new SSH host key (RSA or ECDSA; SSH is
  turned off and on again around it, and back on even when the switch refuses the key),
  makes and deletes key pairs and trustpoints, sets a trustpoint's key pair, enrolment and
  revocation check, imports a certificate with its key from a PKCS#12 file on bootflash,
  deletes a trustpoint's certificates, and gives a trustpoint its CA certificate pasted in
  PEM form: NXray reads it, shows it, and accepts it on the switch only when the switch
  shows the same fingerprint. Each change shows its lines and asks first. It works with
  the broad role or a stored admin login, for an NXray admin. Tried on a switch with
  throwaway key pairs and trustpoints, except a new SSH host key.
- **Collect show tech-support from the web interface (#86).** The new **Tech support** page
  (under Switch) runs `show tech-support` in the background (over 100 MB, a few minutes;
  the page shows how far it got), keeps it gzipped in NXray, and offers it for download
  until it is collected again or removed. It needs the stored admin login and an NXray
  admin. Tried on a switch.
- **Browse and manage bootflash files from the web interface (#85).** The new **Files** page
  (under Switch) lists bootflash's files with their size and date and the space used and
  free, copies a file from your computer to bootflash or from bootflash to your computer,
  and deletes a file after asking. The image the switch runs or starts from is marked and
  never deleted, and an existing file is never replaced. Copies use SCP, which needs
  `scp-server` on (Features page). It needs the stored admin login and an NXray admin.
  Tried on a switch with a throwaway file.
- **Upgrade the NX-OS image from the web interface (#84).** The new **Software** page (under
  Switch) shows the running version and image, the image the switch starts from next, the
  images on bootflash and the last install or check. For a new image (copied there on the
  Files page) it checks the checksum pasted from Cisco's download page, runs the switch's
  own compatibility check (which says whether the install restarts the switch) and then
  installs it, only once both passed and after the switch's name is typed; each step runs
  in the background and the page follows it. It needs the stored admin login and an NXray
  admin. The checks were tried on a switch; the install itself was not, as it restarts the
  switch.
- **Manage AAA, TACACS+ and RADIUS from the web interface (#83).** The new **AAA** page
  (under Switch) shows how people sign in (default and console), whether a failed sign-in
  says why, accounting, command authorization, and the RADIUS and TACACS+ servers and
  server groups. It sets sign-in through up to three server groups or the switch's own
  accounts, the fallback to them, accounting, TACACS+ command authorization, servers
  (address, key, ports, timeout, tries), the switch-wide key, timeout, tries and dead time,
  and server groups with their servers, VRF and dead time. Each change shows its lines and
  asks first, with a warning where a change can lock everyone out. Keys are never shown
  back. It needs the stored admin login and an NXray admin: NXray's broad role still
  refuses these lines. The server and group lines were tried on a switch; the sign-in,
  accounting and authorization lines were not.
- **Manage streaming telemetry from the web interface (#75).** The new **Telemetry** page
  (under Switch) lists the destination profile, every destination group with its
  collectors, every sensor group with its data source and paths, and every subscription
  with its groups and intervals, plus each collector's connection state and how much data
  the switch has collected. It sets the profile's VRF, compression, source interface,
  retry buffer and node ID, makes and deletes destination groups, sensor groups and
  subscriptions, adds and removes collectors (address, port, protocol and encoding),
  paths (DME or YANG, or a show command for NX-API) and a subscription's groups. Each
  change shows its lines and asks first. It works with the broad role or a stored admin
  login. The lines and show output were tried on a switch.
- **Manage PTP from the web interface (#74).** The new **PTP** page (under Switch) shows
  the switch's PTP clock (its state, domain, source address, priorities, the grandmaster,
  the offset and path delay) and every port that runs PTP with its state and message
  counters. It sets the clock's source address, domain, priorities, correction and path
  delay limits and notifications, and on a port turns PTP on or off and sets its role,
  multicast or unicast transmission, PTP VLAN, message intervals and unicast masters and
  slaves. Each change shows its lines and asks first. It works with the broad role or a
  stored admin login. The lines and show output were tried on a switch.
- **Manage MPLS from the web interface: static labels and Layer 3 VPNs (#78).** The new
  **MPLS** page (under Configure) shows whether the MPLS feature set, static MPLS, segment
  routing and Layer 3 VPNs are on, the label range, the interfaces with MPLS forwarding,
  the static bindings, the segment routing block and prefix SIDs, each VPN VRF's route
  distinguisher and route-targets, the labels in use, and whether the switch has the VPN
  Fabric licence Cisco asks for. It turns MPLS on step by step (install the feature set,
  turn it on, then static MPLS, or segment routing and Layer 3 VPNs), sets the label range,
  turns MPLS forwarding on or off on an interface, adds and deletes bindings that swap a
  label, take it off, or have a backup path, starts and removes segment routing, sets its
  global block, adds and deletes prefix SIDs, and sets a VRF's route distinguisher and the
  route-targets it imports and exports. The **BGP** page gains the VPN address families
  (vpnv4 and vpnv6), labelled unicast and the VPN families for neighbors, and MPLS labels
  for every IPv4 route. Each change shows its lines and asks first. It works with the broad
  role or a stored admin login. The switch refuses static MPLS, segment routing and Layer 3
  VPNs while VXLAN is on; the page says so. Layer 3 VPNs over LDP are not offered: Cisco
  lists them only for other Nexus models, and this switch has no LDP. Built from Cisco's
  guide and not yet tried on a switch past the feature set.
- **Manage ITD from the web interface (#80).** The new **ITD** page (under Configure)
  lists the device groups with their nodes and health probe, the services with their
  state, virtual address and how they spread traffic, the nodes in service and, when
  counting is on, what each bucket got. It makes and deletes device groups, nodes and
  services, sets a group's probe (ping, TCP, UDP or DNS, with its timers), a node's
  weight, standby node or hot standby, a service's device group, ingress interfaces,
  virtual address, spreading method, what happens when a node fails, peer service, NAT
  and access lists, turns a service off or on, and turns counting on, off or clears it.
  Each change shows its lines and asks first. It works with the broad role or a stored
  admin login; the broad role now allows ITD's counters, so a broad role written by an
  older NXray needs **Update the port list** on the Switch page before counting.
- **Manage policy-based routing from the web interface (#81).** The new **Policy-based
  routing** page (under Configure) lists the route-maps with their entries (the ACL each
  matches, the next hops it sets), the interfaces each route-map is applied to and, when
  counting is on, the packets each entry sent. It adds and deletes route-map entries, sets
  an entry's description, IPv4 or IPv6 ACL, IPv4 or IPv6 next hops (with load sharing,
  order and drop-on-fail) or drop, turns counting on or off, deletes a route-map, and
  applies a route-map to a VLAN interface, routed port or routed port-channel. Each change
  shows its lines and asks first. It works with the broad role or a stored admin login.
  The lines and show output were tried on a switch.
- **Manage tunnel interfaces from the web interface (#79).** The new **Tunnels** page
  (under Configure) lists every GRE and IP-in-IP tunnel with whether it is up, its mode,
  source, destination, VRFs, address and MTU. It makes and deletes tunnels and sets a
  tunnel's mode, source (an address or an interface), destination, transport VRF, TTL,
  IPv4 address, description, MTU, VRF and path MTU discovery, and turns it off or on.
  Each change shows its lines and asks first. Changes need the stored admin login, and
  the switch's tunnel feature, which it refuses while VXLAN is on; the page says so.
  Built from Cisco's guide and not yet tried on a switch.
- **Manage loopback interfaces from the web interface (#82).** The new **Loopbacks** page
  (under Configure) lists every loopback with whether it is on, its description, VRF and
  IPv4 and IPv6 addresses. It makes and deletes loopbacks (0 to 1023) and sets a
  loopback's description, main and extra IPv4 addresses, IPv6 addresses and VRF, and turns
  it off or on. Each change shows its lines and asks first. It works with the broad role or
  a stored admin login; the broad role now names the loopbacks in its port list, so a
  broad role written by an older NXray needs **Update the port list** on the Switch page
  first. The lines and show output were tried on a switch.
- **Manage EEM applets from the web interface (#72).** The new **EEM** page (under Switch)
  lists the applets with their event and actions, the environment variables, the
  switch's own system policies and the recent EEM events. It makes and deletes applets
  (an applet may override a system policy), and sets an applet's description, its event
  (a command typed, a log message, a timer, a part put in or taken out, a temperature,
  fan or memory alarm, a module, a tracked object, a counter, storm control, or none) and
  its actions (log a message, send an SNMP trap, run the command typed, do what the
  system policy does, change a counter, restart the switch, or run a command). The
  commands an applet runs come from a fixed list: save the configuration, copy it to a
  bootflash file, turn a port off or on, clear a port's counters, or run a show command
  from a list; nothing is typed. An applet's commands run as the switch's admin, so EEM
  changes need the stored admin login. Each change shows its lines and asks first. Some
  lines were tried on a switch; the rest are from Cisco's guide.
- **Manage the scheduler from the web interface (#73).** The new **Scheduler** page (under
  Switch) makes jobs from the same fixed list of commands (for example a nightly copy of
  the configuration to bootflash) and schedules that run them every day, week or month,
  once, or again and again; it lists each job's commands, each schedule's time, last run
  and results, and the log of what the jobs printed. A job is made once with all its
  commands, as the switch takes them only then. It needs the scheduler feature (Features
  page). Each change shows its lines and asks first. It works with the broad role or a
  stored admin login; with the broad role the switch refuses the copy to bootflash and
  clearing counters. The lines and show output were tried on a switch.
- **Manage Smart Call Home from the web interface (#77).** The new **Call Home** page
  (under Switch) shows whether Call Home is on, the contact details, how messages are sent
  and every destination profile. It sets the contact email, phone, street address and
  contract, customer and site IDs, the switch priority, holding back repeated messages
  and the regular inventory, turns Call Home on or off and sends a test message; it sets
  the mail servers, the from and reply-to addresses, the web VRF and proxy; and it makes,
  changes and deletes destination profiles (format, email and web addresses, lowest
  level, largest message, alert groups). Each change shows its lines and asks first. It
  works with the broad role or a stored admin login. The contact, profile and transport
  lines were tried on a switch; turning it on and the test message were not.
- **Manage errdisable detection and recovery from the web interface (#87).** The new
  **Errdisable** page (under Configure) lists every cause with whether the switch detects
  it and recovers from it by itself, the recovery interval, and the ports err-disabled now
  with the reason. It turns recovery on or off per cause, sets the interval and turns
  detection on or off per cause. Each change shows its lines and asks first. It works with
  the broad role or a stored admin login. The recovery lines were tried on a switch.
- **Manage IP SLA from the web interface (#71).** The new **IP SLA** page (under Configure)
  makes IP SLA entries that measure from the switch: ping, UDP echo, UDP jitter (with an
  optional voice codec), TCP connect, DNS lookup and HTTP get, each with its frequency,
  threshold, timeout, VRF, type of service, packet size, tag, owner and history settings. It
  schedules an entry (start now, at a time, after a wait or when triggered; for a time or
  forever; every day if wanted), adds reactions to its results (round-trip time, timeout,
  jitter, packet loss and more, with thresholds and an SNMP trap or a trigger) and lets one
  entry start another. It lists every entry with what it measures, its state, its latest
  result, how many runs passed and failed, and its schedule and reactions. A scheduled entry
  cannot be changed: the page says to remove its schedule first. It needs the sla sender
  feature (Features page). Each change shows its lines and asks first. It works with the
  broad role or a stored admin login. The lines and show output were tried on a switch.
- **Manage 802.1X port authentication from the web interface (#68).** The new **802.1X**
  page (under Configure) sets the RADIUS server groups that check sign-ins and get
  accounting, turns 802.1X on or off for the switch, and per port sets port control (auto,
  force-authorized, force-unauthorized), the host mode (single-host, multi-host,
  multi-auth), MAC authentication bypass, regular sign-in, the timers and the retries. It
  lists the ports set up for 802.1X and every device signed in, with its port, MAC address,
  method, who checked it and the VLAN it was given. NX-OS has no guest VLAN and no
  auth-fail VLAN, so the page has neither; the RADIUS servers themselves are still made on
  the switch. It needs the dot1x feature (Features page). Each change shows its lines and
  asks first. It works with the broad role or a stored admin login. Written from Cisco's
  guide; not tried on a switch.
- **Manage VTP from the web interface (#67).** The new **VTP** page (under Configure) shows
  the switch's VTP status, the ports taking part and the message counters, and sets the VTP
  mode (transparent or off), domain, version (1 or 2) and password, and VTP on or off per
  port. A Nexus 9000 runs VTP in transparent mode only, so it never takes its VLAN list
  from another switch; the password that is set is never shown. It needs the vtp feature
  (Features page). Each change shows its lines and asks first. It works with the broad role
  or a stored admin login. Written from Cisco's guide; not tried on a switch.
- **Manage UDLD from the web interface (#66).** The new **UDLD** page (under Configure)
  turns UDLD on or off per port, sets aggressive mode per port or for every fibre port, and
  sets the message interval. It lists each port's setting, state and whether its link
  passes traffic both ways, and the neighbour each port hears. It needs the udld feature
  (Features page), which starts UDLD on every fibre port at once. Each change shows its
  lines and asks first. It works with the broad role or a stored admin login. Written from
  Cisco's guide; not tried on a switch.
- **Set up private VLANs from the web interface (#65).** The new **Private VLANs** page
  (under Configure) makes a VLAN a primary, isolated or community VLAN, gives a primary
  VLAN its secondary VLANs, sets a port's private VLAN mode (host, promiscuous, trunk
  promiscuous or trunk secondary) with its host association, mapping or trunk lines, and
  maps secondary VLANs to the primary VLAN's VLAN interface. It lists each primary and
  secondary VLAN with its host and promiscuous ports, and every port in a private VLAN
  mode. It needs the private-vlan feature (Features page). Each change shows its lines and
  asks first. It works with the broad role or a stored admin login; the limited role has
  no room left for it. The lines and show output were tried on a switch.
- **See control-plane policing (CoPP) from the web interface (#64).** The new
  **Control-plane policing** page (under Configure) names the CoPP policy applied to the
  control plane and lists its classes, with what each matches, its CoS, rate limit and
  burst, the traffic it passed and dropped, and its 5-minute offered and drop rates. The
  page only shows; every role can look. Read from a switch. Its table uses the whole
  width of the page, as does any page whose only card is a table, and only the matches
  wrap onto more lines.
- **See and set priority flow control (PFC) from the web interface (#63).** The new
  **Priority flow control** page (under Configure) lists every port's PFC mode and
  whether it is working, with the pause frames received and sent, and the pause counts
  per priority (CoS) for ports that have any. It sets a port's mode (on, off or auto) and
  watchdog, and the switch-wide watchdog and "force PFC off" setting. Each change shows
  its lines and asks first. It works with the broad role or a stored admin login; the
  limited role has no room left for it. The pause counters were read from a switch; the
  configuration lines are written from Cisco's NX-OS 9.3 guide and were not tried on one.
- **Manage QoS from the web interface (#62).** The new **QoS** page (under Configure)
  shows the class-maps and policy-maps that were made, what is applied to each port and
  to the whole switch, the switch's own default policies and the output queue counters
  (packets sent and dropped per port and QoS group). It makes class-maps that match
  DSCP, CoS, IP precedence, an ACL or RTP ports; makes policy-maps and adds classes that
  set a QoS group, DSCP, CoS or precedence or limit the rate; applies a policy to a
  port's incoming traffic; and makes network-qos policies (MTU, pause) and queuing
  policies (bandwidth, priority, shaping, queue limit) and applies them to the system.
  Each change shows its lines and asks first. It works with the broad role or a stored
  admin login; the limited role has no room left for it. The class-map, policy-map and
  port lines were tried on a switch with throwaway objects; applying a network-qos or
  queuing policy to the system changes the whole switch and was not tried.
- **Set up and monitor port mirroring (SPAN and ERSPAN) from the web interface (#61).**
  The new **Monitor sessions** page (under Configure) lists every monitor session with
  its state, sources and destination. It makes local (SPAN) and ERSPAN source sessions
  and ERSPAN destination sessions and sets their source ports and VLANs with a direction,
  the VLAN filter, the destination port or address, ERSPAN ID, VRF, time to live, DSCP,
  the largest packet copied, a description and on/off; marks a port as a monitor destination; and sets the
  ERSPAN source address. Each change shows its lines and asks first. It works with the
  broad role or a stored admin login; the limited role has no room left for it. The
  lines were tried on a switch with throwaway sessions, except ERSPAN destination
  sessions, which the switch refuses while the nve (VXLAN) feature is on; a session
  coming up was not seen, because the test ports were down.
- **Set up and monitor VXLAN and EVPN from the web interface (#60).** The new
  **VXLAN** page (under Configure) shows the NVE interface (state, source
  address, host reachability), its peers, and every VNI with its type, mode and
  state. It makes the NVE interface and sets its source interface, host
  reachability through BGP, on/off state and the flooding of every VNI; ties a
  VLAN to a VNI; adds layer 2 and layer 3 VNIs to the NVE interface with
  suppress-ARP, multicast group and ingress replication; sets a VNI's EVPN route
  distinguisher and route-targets; gives a VRF its layer 3 VNI and EVPN
  route-targets; and turns the EVPN control plane and the anycast gateway MAC
  on. Each change shows its lines and asks first. It needs the nve and
  vnseg_vlan features (Features page) and NXray's role at version 20: admins
  turn the features on, then press **Update the port list** on the Switch page,
  which now also names the NVE interface in the role's port list. The lines
  it sends were tried on a switch with throwaway objects; the role rules and EVPN with
  a real BGP neighbor were not. The EVPN settings need the bgp feature and EVPN turned
  on first.
- **Set up and monitor vPC from the web interface (#59).** The new **vPC** page
  (under Configure) shows the vPC domain (peer status, peer keepalive, which
  switch is primary, whether the two agree), the peer-link and every vPC with
  its state and consistency. It makes the vPC domain and sets its peer
  keepalive, role and system priority, peer switch, peer gateway, layer 3 peer
  router, ARP and IPv6 neighbor synchronization, auto-recovery and delay
  restore; marks a port-channel as the peer-link; and gives a port-channel a
  vPC number. Each change shows its lines and asks first. It needs the vpc and
  lacp features (Features page) and NXray's role at version 19: admins press
  **Update the port list** on the Switch page. Written from Cisco's NX-OS 9.3
  guides and not yet tried on a switch.

### Changed

- **Moving between pages is faster (#98).** A page you open now reuses what the switch
  answered for the page before, for 15 seconds (`NXRAY_PAGE_READ_SECONDS`, 0 turns it off):
  the switch answers one request at a time and needs up to a second for one command, so the
  same lists (features, interface brief, VRFs, the all-ports reads, one port's settings) were
  read again by page after page. Tried on a Nexus 92160YC-X: 15 pages in a row took 17.5 to
  18.2 s before and 6.1 to 6.7 s with it, and a port's page after the Ports page 0.7 to 1.0 s
  instead of 2.0 to 3.4 s. CPU, memory, temperatures, fans, power, uptime and the queue counters are
  always read fresh; port states and rates can be up to 15 seconds old on a page you open
  (the Live choice in the top bar is unchanged). Sending a form, or reloading the page in the browser (F5), reads the
  switch again; a change made at the switch's own command line shows after those seconds or
  after a reload. The self-refreshing pages are unchanged.
- **The dashboard, VXLAN OAM, Tunnel encryption and Flex Links open about 1.4 seconds faster
  (#97).** They asked the switch for `show version`, which it needs about 1.5 seconds to
  answer; they now ask for the commands that give the same facts (`show hostname`,
  `show inventory`, `show module`, `show system uptime`, `show system reset-reason`), which
  take about 0.1 second together. The Software and Files pages still need `show version` for
  the image the switch is running, so they keep it, and reuse the answer for five minutes.
- **A "turn it on on the Features page" link opens that feature's row (#93).** When a
  page says a feature is off (Telemetry, PTP, VXLAN, LACP, LLDP, VLAN interfaces and the
  other pages that need one), its Features link now scrolls to that feature on the
  Features page and picks out its row, instead of opening the top of the list.
- **The Ports page switch picture shows each port's speed in its normal view
  (#58).** A port that is up is now coloured by the speed it runs at (1G, 10G,
  25G, 40G, 100G), the same colours as the Speed view (40G is now pink, no longer
  orange, so it cannot be mistaken for amber), and the small light in
  its top right corner shows that it is up. Amber (down with something plugged
  in), grey (turned off) and empty ports are unchanged. The
  legends of the State, Speed, Traffic and Errors views always list every
  colour, with a count of 0 when no port has it. VLAN and Port-channel keep
  listing only the colours in use.

### Fixed

- **The Ports table no longer scrolls sideways in a window 1700 to 1800 pixels wide (#100).**
  The room kept free for the side panel left the table too narrow there, so it was squeezed
  and had a scroll bar. The room is now kept from 1840 pixels; in a narrower window the panel
  opens over the right of the page, as it already did below 1700.
- **The Ports page names the kind of error, not just the total (#99).** The Errors column and a
  port's side panel showed one number (41, 32) and the kinds were only on the port's own page,
  among sixteen counters. Each now says what the number is made of ("CRC errors 41", "Output
  errors 32", also runts, giants, other input errors and discards), and on the port's own page
  the error counters that are not zero are picked out in red.
- **Restart the switch no longer stops at "Permission denied for the role" (#96).** When the
  switch refuses to let NXray's own account restart it (NX-OS lets only the network-admin
  role do that), the page now asks for the switch admin login and restarts with it over SSH,
  instead of ending on the error. With a switch admin login stored on the Switch page, the
  restart uses it and asks for nothing.

- **Pages that need every configuration command work with the admin login stored
  (#92).** With **Limited role, and store the switch admin login**, the Monitor sessions,
  QoS, Priority flow control, Private VLANs, UDLD, VTP, 802.1X and IP SLA pages offered
  their changes but sent them with NXray's own account, whose limited rules have none for
  them, so the switch refused them. They now send their changes with the stored admin
  login in that mode; they still read the switch with NXray's account.
- **The Ports page keeps its room for the side panel again (#91).** On a screen 1700px
  or wider, the front panel picture and the port table stretched to the right edge, so
  a port's side panel covered their right end. They again stop short of the panel's
  place, open or shut.
- **The broad role now also denies EEM applets.** An EEM applet's commands run as the
  switch's admin, not as the account that made it, so NXray's account with the broad
  role could get past its own deny list (accounts, roles, AAA, boot) through an applet.
  The role now denies `event manager` configuration too. A broad role written by an
  older NXray is flagged on the Switch page and in a banner for admins: press **Update
  the port list** there to add the deny.
- **A page shows an update's new look without a forced reload (#90).** Browsers kept
  the old stylesheet and scripts for a while after NXray was updated, so a changed
  layout showed only after Ctrl+Shift+R. NXray now tells the browser to check them on
  every load; an unchanged file costs a short answer.
- **Table columns are no longer squeezed (#89).** In tables whose text wraps (the
  protocol, QoS, PFC, Monitor sessions, Activity, Alerts, Routing, Neighbors and
  Port-channels pages, among others) the first column took almost the whole width and
  every cell had extra space above and below. Columns now size to their content, so long
  text such as matches, messages and addresses gets the room.
- **The Spanning tree page needs far less scrolling (#57).** Its tables (Trees,
  Ports in the trees, Port settings) no longer stretch across the whole page.
  They sit in the page's columns like the other cards, and a long table keeps
  a fixed height and scrolls inside its card with the column names kept in
  view. On a 1920px-wide screen the page is about 40% shorter.

- **Neighbors no longer shows the text "null" for LLDP fields a neighbor did not
  send (#56).** A name, port, model, address or VLAN that the switch prints as
  `null` is now treated like "not advertised": the cell is empty, or the
  chassis ID or port ID is shown, as it already was for a missing name.

- **The release and beta workflows pin their Docker actions to commit SHAs
  (#46).** `release.yml` and `beta.yml` used moving tags for `setup-buildx`,
  `login`, `metadata` and `build-push` while `ci.yml` was already pinned; the
  version stays in a comment beside each SHA.

- **The container health check reads `NXRAY_ENABLE_HTTPS` the way the app does
  (#54).** It had its own looser copy, so a value the app refuses to start with
  (such as `maybe`) was read as "HTTPS off". It now uses `env_bool` from
  `app/config.py` and reports unhealthy for such a value.

- **A MAC address is read, and tested for being a group address, in one place
  (#53).** The static-entry check, the gateway-MAC check and the sFlow
  collector each had their own spelling rules and group-bit test. They all use
  `normalize_mac` and `is_group_mac` in `app/oui.py` now.

- **Which roles may change the switch is now decided in one place (#52).**
  Four pages each had their own copy of the operator/admin check, and three
  more wrote the role list out again. They all ask `may_change`, which asks
  `User.can_change`, so a new role only has to be added there.

- **A duration on the OSPF and multicast pages is now read one way (#51).**
  The two pages each had their own formatter; the multicast one kept a zero
  part such as `0d` and left a fractional-seconds time unchanged. Both use
  `duration_text` in `app/switch.py` now.

- **The small helpers that read a value from the switch's JSON now exist once
  (#50).** `text`, whole-number, true/yes and VRF-name readers were copied
  across a dozen modules and disagreed on what they accept. They now live in
  `app/switch.py`, with the stricter variants named for what they do
  (`digits_int`, `is_enabled`, `row_vrf`), so the same value reads the same way
  on every page.

- **Hiding a password or key in a message is now done one way (#49).** Seven
  places each had their own copy of the code; they all use `scrub_secrets`
  now, so an empty secret is handled the same everywhere.

- **Signing in now returns you to the page you asked for, query string
  included (#48).** A signed-out request to `/config?a=1&b=2` used to come back
  to `/config` only, and the address was put in `?next=` unencoded, so a `&` or
  `#` in it would have cut it short. The whole path and query are now kept and
  URL-encoded; only a local address is still accepted.

- **HTTPS responses now carry `Strict-Transport-Security` (#47).** With
  `NXRAY_ENABLE_HTTPS` or `NXRAY_HTTPS` on, the browser is told to keep to
  https:// for a year after its first visit, so a later typed `http://` address
  can no longer be intercepted before the redirect. Browsers ignore the
  header on a certificate they do not trust (the built-in self-signed one), but
  for a trusted certificate that later expires they offer no click-through.

- **Sign-ins are now logged (#45).** The container log records a wrong
  password or code, a lockout, a refused disabled account, a successful
  sign-in and a sign-out, each with the address and the account name, so an
  admin or a log watcher such as fail2ban can see who is guessing. The name is
  quoted and cut short, and no password or code is ever written.

- **The data folder and the database are now private to NXray's user (#44).**
  The folder is set to mode 700 and the database files (with the stored switch
  configurations) to 600 from the moment they exist, and the session key is
  created 600 instead of being restricted after it is written. Existing
  installs are tightened at the next start; a bind-mounted folder NXray does
  not own is left as it is, so set its mode on the host.

- **The sFlow collector no longer trusts the agent address written inside a
  datagram (#43).** A datagram now counts only when it was also sent from an
  address of that same switch, so a packet from another host that names a
  switch as its agent is ignored and its sender is listed on the Traffic page.

- **A trailing line break is no longer accepted in a switch password, account
  name, port name or switch host (#42).** The checks now refuse a value that
  ends in a line break, like any other character outside the allowed set.

## [0.2.1] - 2026-11-08

**A small release: choose how much access NXray's switch account gets, a Restart button that needs no admin login, and two fixes.** Run **Update the port list** on the Switch page once per switch to pick up the new role rules (role version 18). No `docker-compose.yml` change is needed.

### Added

- **Choose how much access NXray's switch account gets, per switch (#40).**
  Pick it in the setup form or later on the Switch page: the **limited role**
  (default, as before), a **broad role with a deny list** (any configuration
  and show command on the listed ports except accounts, roles, AAA, TACACS+,
  RADIUS and the boot image, so new features need no role update), or the
  limited role with the **switch admin login stored** (encrypted), so NXray
  adds new rules itself when it starts. Changing the choice asks for the admin
  login and removes the rules the new choice does not have; **Delete the
  stored admin login** returns to the limited role. The broad role's denies for
  `role`, `aaa`, `tacacs-server`, `radius-server` and `boot` are not yet tried
  on a real switch.

- **A "Restart" button in the top bar and at the foot of the menu** (admins
  only), so restarting the switch no longer needs a trip to the Config page.
  Both open the same confirm page (#38). That page now asks "Do you want to
  save the changes first?" when something is unsaved, and "Are you sure you
  want to restart the switch?" (without the Save first box) when nothing is.

- **Restart needs no admin login any more, and goes straight ahead when
  nothing is unsaved (#39).** NXray's role gets the restart rules (role
  version 18): run Update the port list on the Switch page once to pick them
  up. Until then the restart page asks for the admin login as before. With
  unsaved changes it still asks whether to save first. Not yet tried on a
  real switch.

### Changed

- **The Light / Dark / System choice is now in the top bar**, to the right of
  the Refresh control, instead of at the bottom of the menu. It also shows
  when the menu is narrowed (#37).

### Fixed

- **Selected text on a self-refreshing page is kept (#41).** On the Config page
  and the other pages that refresh whole, text selected with the mouse was
  cleared within a second or two, so it could not be copied. A refresh now waits
  while text in the page is selected.

- **Switching a port from trunk to access now clears its trunk settings.** The
  port kept its trunk native VLAN and trunk allowed VLANs in the running
  config, and the VLAN form kept showing them. NXray now sets them back to the
  defaults (native VLAN 1, every VLAN carried), which the switch leaves out of
  the configuration. The confirm page lists it, and the bulk port change does
  the same. An access port that still carries such leftovers gets them cleared
  the next time its VLANs are changed (#35).

## [0.2.0] - 2026-11-05

**A feature release: traffic per VLAN and per device with sFlow, live figures
on every page, NXray users with their own switch accounts, and Include beta
versions for self-update.** Coming from 0.1.1 on `:latest`, run
`docker compose pull` and `docker compose up -d`; on `:0.1.1`, put `:0.2.0`
in the compose file's `image:` line first. Coming from a beta, replace
`:beta` with `:latest` or `:0.2.0`. The data volume carries over and the
database upgrades itself on first start. On each switch, open the Switch page
and press **Update the port list** so NXray's role gains the new rules (the
banner on every page says when a switch is behind).

### Added

- **Refresh, last-updated time and Pause on every page.** The top bar's
  **Refresh** choice, the *Updated* time and **Pause** were only on the
  dashboard, Ports, a port's page and Neighbors. They are now on every page.
  VLANs, Port-channels, Traffic, Spanning tree, Routing, Protocols, Security,
  Features, Switch admin, Alerts, History, Activity, Config and Switch
  refresh by reading the page again, with sections that were open and wide
  tables scrolled staying as they were, and pausing while a field is changed
  and not yet sent. Pages with nothing to refresh (Settings, Users, Account)
  show the control and say so, so the top bar no longer changes from page to
  page. The switch is read through the shared cache, so many open pages still
  cost it one read per interval, and refreshing still does not keep a sign-in
  alive. See [Live figures](docs/live.md) (#33).

- **Make or delete an NXray user and a switch account separately.** The Users
  page can now make a switch account on its own (**Add a switch account
  only**: a local account for someone who uses SSH or the console, with the
  role you pick, on the switches you tick), and delete either side. **Delete**
  beside a user opens a page naming their switch accounts: tick none to delete
  the NXray user only (their switch accounts stay, linked to no one), or tick
  some to delete those too. **Delete** beside an account in *Local accounts
  on …* deletes it from the switches you tick, whether or not an NXray user is
  linked to it (the user stays, only the link goes). Each asks to confirm, uses
  the switch admin login once and never stores it, and saves the switch
  configuration. If a switch refuses, the NXray user is kept so you can try
  again. NXray's own account, the switch's `admin` and the other reserved
  names, your own account and the last active admin are never deleted (#31).
- **A banner on every page when the switch's permissions are behind.** After
  an NXray update adds a kind of change, an admin sees a notice at the top of
  every page (not only the Switch page) naming the switch and what it can't
  yet do, with a link to the Switch page where **Turn on …** brings it up to
  date. It shows only for admins, only for a switch that already had changes
  turned on, and one banner per switch that is behind. NXray still does not
  keep the switch's admin login.
- **Setting up a switch turns changes on in the same step.** The Switch
  page's setup form (and Add another switch) has a new **Also turn on
  changes** box, ticked by default, and an **SSH port** field. With it
  ticked, once NXray's account is made, setup gives it the `nxray-ports`
  role over SSH with the same admin login, so a new switch no longer needs
  the admin login typed a second time under **Turn on … changes**. The
  usual wait of about 11 minutes follows. If that step fails (SSH off or
  unreachable, a refused line), the switch stays set up with a read-only
  account, the page says why, and the Turn on button tries again. Untick
  the box to keep the account read-only. An already connected switch still
  needs the Turn on button after an update that adds rules. See
  [What setup does on the switch](docs/switch-setup.md#what-setup-does-on-the-switch)
  (#22).

- **Reset a port, several ticked ports or a port-channel to its defaults.**
  A port's own page and its side panel now have a **Reset to defaults**
  button, the Ports page's **Change several ports** card a **Reset the
  ticked ports to their defaults** button, and the Port-channels page a
  **Reset `<name>` to defaults** button for each port-channel. Each sends
  `default interface <name>` after a confirm page listing everything it
  removes (description, VLANs, speed, MTU, FEC, flow control, storm control,
  layer, any IP address) — or says there is nothing to remove when it is
  already a plain, unconfigured access port; a port-channel's reset names
  its member ports and says they keep their channel-group membership, which
  is set on the member, not the port-channel. Warns when a port or
  port-channel is up, since whatever is plugged in may lose its connection
  while it resets. This adds rule 232 to role version 16. See
  [Reset to defaults](docs/switch-setup.md#port-changes) (#21).

- **Traffic per VLAN and per device, measured with sFlow.** NXray can now be
  the switch's sFlow collector, which gives real traffic per VLAN and per
  device, trunks and ports with several devices behind them included, on a
  new **Traffic** page under Monitor: the busiest VLANs with their share, a
  chart of them over time, and the busiest devices by MAC address (sends and
  receives, with maker, IP addresses and port) with each one's traffic over
  time. Off by default: set `NXRAY_SFLOW_PORT=6343` in nxray.env and publish
  `"6343:6343/udp"` in docker-compose.yml (an older compose file needs the
  line added). Then, with traffic measuring changes on, the page's **Send
  sFlow to NXray** form sets the switch up (the sflow feature, the collector
  and its VRF, the agent address, the sampling rate and the ports), asks
  first and sends only what changes; **Turn sFlow off on the switch** undoes
  it. A port in a port-channel is sampled through its port-channel (the
  switch refuses the port itself), and a refusal part-way marks the switch as
  having unsaved changes, since the lines before it took effect. This adds
  rules 230 and 231 to role version 15. NXray counts only
  datagrams whose agent address is one of its switches and names any other
  sender. Minutes are kept `NXRAY_SFLOW_KEEP_DAYS` days (7), each with every
  VLAN and the 100 busiest devices each way. The switch-side lines follow
  Cisco's NX-OS 9.3 guide; the front-port lines have been tried on an
  N9K-C92160YC-X, the port-channel line not yet. See
  [Traffic per VLAN and per device](docs/traffic.md#measured-with-sflow) (#18, #23).

- **The last few minutes, drawn live.** While a refresh is on, a port's page
  has a **Last 10 minutes** chart of its In and Out (measured from the byte
  counters on **Live**, the switch's averages otherwise) and the dashboard a
  **CPU and memory, last 10 minutes** chart, both moving with the figures.
  The readings are kept in memory only, never written to the history, for as
  long as someone has a refreshing page open, and a page opened meanwhile
  draws what is already kept. See [Live figures](docs/live.md) (#19).

- **How long a port averages its rates.** The switch's In and Out are its own
  average over 30 seconds. A port's page and its side panel now show that
  average and, with the new **traffic measuring changes** on, have a **Rate
  average** card to set it to 5, 10 or 15 seconds, 1, 2 or 5 minutes, or back
  to the default (`load-interval counter 1`). It asks first, changes only the
  figures (never the traffic), and is not saved until Save config. The rate
  notes now name the real average instead of always saying 30 seconds. Turning
  it on adds rules 228 and 229 to NXray's role (role version 15) with no wait:
  an admin presses **Turn on traffic measuring changes** on the Switch page.
  The values follow Cisco's NX-OS 9.3 guide and have not yet been tried on a
  switch; a value the switch refuses is shown with its own words (#19).

- **Live figures.** The dashboard, the Ports page, a port's page and the
  Neighbors page can refresh their figures by themselves: pick **Live, 3 s, 5 s,
  10 s, 15 s, 30 s, 60 s** or **Off** (the default) in the top bar, kept per
  browser. Only the numbers, bars, front panel and table rows change, so an
  open side panel, scroll position and what you are typing stay; it pauses in a
  background tab, while a field has the cursor or unsent input, and on
  **Pause**, and shows when it last updated. NXray reads each switch once per
  floor however many browsers watch (`NXRAY_LIVE_MIN_INTERVAL`, 2 s;
  `NXRAY_LIVE_CLIENTS_MIN_INTERVAL`, 10 s for the MAC, ARP and neighbour
  tables), only with `show` commands, and backs off and says so when the switch
  does not answer. **Live** works In and Out out from the byte counters
  between two readings instead of the switch's 30-second average, and labels
  it. Refreshing does not keep a sign-in alive. See
  [Live figures](docs/live.md) (#19).

- **Traffic per VLAN and per device, estimated.** The switch counts traffic
  per port only, so NXray now works out two estimates from the port figures
  it already reads, and labels them as such. A device alone on an access
  port gets that port's traffic as its own (sends and receives): on the new
  **Busiest devices** card and a **Traffic now** column of the MAC address
  table on the Neighbors page, on a port's Connected devices card and in its
  side panel. Each VLAN's access ports that are up are added up: a **Traffic
  now** column on the VLANs page, from history's newest sample, and two
  **Traffic per VLAN** charts on the History page. Trunks, port-channels and
  ports with several devices behind them are left out, and the pages say so;
  [Traffic per VLAN and per device](docs/traffic.md) explains each figure and
  lists the read-only checks for measuring it instead (VLAN interface and
  VLAN counters, sFlow). History now reads `show interface status` as well,
  four read-only commands a sample instead of three, and the Neighbors page
  reads `show interface` once more (#18).

- **Switch accounts for NXray users.** An NXray user still exists only in
  NXray by default, but an admin can now also give them a local account on a
  switch with the same name and password, so people who use the command line
  can sign in over SSH too: tick the switches when adding someone, or use the
  new **Switch accounts** page of an existing user to make one, link an
  account already on the switch, set one new password for NXray and the
  switch, change its role, lock it or remove it. The role follows the NXray
  role (viewer `network-operator`, operator `network-operator` +
  `nxray-ports`, admin `network-admin`) and is shown to confirm before
  anything is sent. The switch admin login is typed on each form and never
  stored; the switch's password rules are checked first; each change saves
  the switch configuration so a restart does not undo it. The Users page
  lists the switch's local accounts and shows when a switch account is out
  of step (role, password, disabled), and the Account page says when your
  own switch password no longer matches. NXray's own switch account and the
  switch's `admin` are never touched. The docs say when TACACS+ or RADIUS
  suits better (#17).

- **Change several ports: one whole configuration for every ticked port.**
  Ticking a port on the Ports page now opens a **Change several ports** side
  panel on the right, laid out like a port's own panel: one section per kind
  of change, all in view. Its top lists the ticked ports; press one there, or
  its box in the table, to untick it, and the panel stays open while you tick
  more. It sets everything a
  port's own page can share, on any set of ticked ports, next to each other
  or not: on or off and a description, VLANs (access or trunk, access VLAN,
  native VLAN, VLANs carried), port settings (switched or routed, speed,
  MTU, FEC, flow control, storm-control levels and action), CDP and LLDP,
  and clearing the learned MAC addresses. Every setting starts at "Leave as
  it is" and only what you fill in is sent, so changing the MTU leaves the
  VLANs alone. Each port is checked as on its own page, including the
  trunk-carries-its-native-VLAN rule; if one cannot take it, nothing is sent
  and NXray names it and why. The confirm page lists each port's old → new
  values, leaves out ports already set as asked and warns about anything that
  cuts traffic; the result names what changed, what was refused and what was
  not tried. **Start from port** fills the form from an existing port, to copy
  a known-good one. An IPv4 address, the label and breakout stay per port.
  The form's fields changed: `action` is now `power` and `set_description`
  (#16).

- **Include beta versions, from the Settings page.** With self-update on,
  **Settings → Updates** has an **Include beta versions** switch (admin
  only) that moves NXray onto the beta channel and back without editing
  `docker-compose.yml` on the host. Saving it installs nothing: it checks
  again, and **Update now** does the move. With betas on, NXray goes to
  `:beta` while the newest beta is ahead of the latest release and back to
  `:latest` once a release has caught up; with betas off it follows
  `:latest` as before. Versions are ranked from the GitHub releases list, a
  release above every beta of its version, and only a newer version is ever
  offered: an older beta is never offered after its release, and turning
  betas off on a beta that is newer than the latest release stays on it
  until a newer release is out. A beta image now reports its own name
  (`0.2.0-beta.1`) in the page footer and `/healthz`. If the compose file
  names a fixed tag and so ignores the choice, the Updates card says so and
  shows the line to change instead of reporting success (#15).

  **Upgrading from 0.1.x: edit `docker-compose.yml` once.** Your compose file
  is your own and no update changes it. For the switch to work, change its
  `image:` line from `ghcr.io/acebmxer/nxray:latest` (or `:beta`, or a pinned
  `:0.1.0`) to `ghcr.io/acebmxer/nxray:${NXRAY_TAG:-latest}`, then run
  `docker compose pull` and `docker compose up -d`. Without the edit NXray
  still updates and runs as before; only the beta switch cannot move it. New
  installs copy `docker-compose.yml.example`, which already has the line.
  `nxray.env` and the data volume carry over either way.

### Changed

- **Traffic per VLAN is drawn as a small card for each VLAN, with a filled
  chart.** On the Traffic page each of the busiest VLANs now has a card of its
  own: the VLAN's name, its latest figure in large type with the highest and
  the average beneath, and beside them a short, wide chart of the traffic as a
  filled area with the scale on the right, instead of one chart with a thin
  line per VLAN. The cards sit two or three across on a wide screen. sFlow
  counts each frame once, so there is one figure per VLAN, not an in and an
  out (#29).
- **The Switch page keeps "Update the port list" in view while new functions
  wait to be turned on.** The two jobs used to share one card: when an update
  added rules the card read **Turn on …**, and once they were on it turned
  into **Update the port list** in the same place, which looked as if nothing
  had happened. Now **Turn on …** is a card of its own, shown only while the
  switch's permissions lack rules this version knows, and **Update the port
  list** stays below it, with its own explanation (#27).
- **Cards sit two or three across on a wide screen, on every page.** Each
  card used to take a full-width row of its own, so a wide screen showed mostly
  empty space and the page ran far down. From 1300 pixels wide a page's cards
  flow down two columns, and three from 2350 pixels, like newspaper columns, so
  a short card does not leave a gap beside a tall one; narrower screens stack
  them. The front panel, long tables (as many columns as the column fits, or
  over 20 rows), code blocks, messages and notes still take the whole row, and
  the places on a protocol or spanning tree card (one per VLAN, port or
  instance) fill the card in columns. On the Alerts page **Open now** now comes
  after **What to alert on** and **E-mail**, beside them on a wide screen. No
  table scrolls sideways any more: cells wrap, the VLAN grid squeezes its
  columns, and the Ports table drops its Transceiver and Activity columns under
  1500 pixels wide, and Description and Connected under 1200 (#28).

### Fixed

- **The Ports page no longer shifts when a port's panel opens, and the panel
  no longer covers the top bar.** The front panel picture and the port list
  used to shrink to make room when a port (or the ticked ports) opened its
  side panel, and grow back when it closed. On a screen 1700 pixels wide or
  more the page now keeps that room on the right all the time, empty while the
  panel is shut, so nothing moves. On a narrower screen the panel is laid over
  the page and nothing moves either. The panel now starts below the top bar,
  so the Refresh choice and the switch picker stay in reach (#32).
- **The buttons at the foot of a port's panel line up.** **Reset to defaults**
  sat lower than **Turn off** because its form carried a top margin of its own;
  both now share one line (#32).
- **Busiest VLANs no longer lumps untagged traffic under "VLAN not given".**
  A frame that comes in without a VLAN tag (on an access port, or on a trunk's
  native VLAN) has no VLAN in the sample the switch sends, so all of it was
  counted together and VLAN 2's own row came out far too low. NXray now reads
  each port's access or native VLAN from the switch (about once a minute, with
  the history sample) and counts such frames in that VLAN. "VLAN not given" is
  left for a port NXray has not read, such as in the first minute after it
  starts, or a routed port (#30).
- **Charts are no longer huge on a wide screen.** A chart stretched to the
  full page width, so on a wide screen it was taller than the screen and its
  labels were oversized. A chart is now at most 960 pixels wide. On the
  History and port pages the charts sit two to a row, and on the Traffic page
  the Busiest VLANs table sits beside its chart, whenever the screen leaves
  each at least 680 pixels, and the Send sFlow to NXray form there is no wider
  than 680 pixels. Narrower screens stack them as before (#26).

- **The Traffic page's sFlow card can read the switch's sFlow status.** It
  showed "The switch refused a command: 'show sflow': % Permission denied for
  the role", because the `nxray-ports` role permitted configuring sFlow but
  never `show sflow`. The role now has rule 233 for it (role version 17); an
  install already connected gets a **Turn on sFlow status changes** card on the
  Switch page, which adds the rule with no wait (#25).

- **A ticked port stays ticked while the page refreshes by itself.** With
  Refresh on anything but Off, a refresh that was already on its way when a
  tick box was pressed could land afterwards and redraw the rows without
  the tick, so it took two or three clicks. The page now checks again when
  the answer arrives and drops it if a box was changed meanwhile (#24).

- **A port's side panel no longer covers the right of the Ports page.**
  Opening a port from the front panel or the table used to lay its panel over
  the page, hiding the right-hand ports of the front panel. The page now moves
  aside for it, as it does for the **Change several ports** panel, so every
  port stays in view and can be clicked.

## [0.1.1] - 2026-11-01

**A fix release: every port change can now be made from the port's side
panel on the Ports page.** Coming from 0.1.0 on `:latest`, run
`docker compose pull` and `docker compose up -d`; on `:0.1.0`, put `:0.1.1`
in the compose file's `image:` line first. Coming from a beta, replace
`:beta` with `:latest` or `:0.1.1`. The data volume carries over.

### Fixed

- **The bar at the bottom of the Ports page points to the settings.** Its
  **Change the ticked ports** button looked like the whole form; the settings
  (VLANs, port settings, CDP and LLDP) are in the **Change several ports** card
  further down. The bar now has a **Choose what to change** link to it.

- **Ticked ports stay ticked when you switch the front-panel colour, change
  the filter or press Read again** on the Ports page. They were cleared
  before, so ticking two ports and then looking at the VLAN colours lost them.

- **The port side panel makes every change to the port.** On the Ports page,
  a port's side panel used to change only its description and turn it off or
  on; everything else needed **All of this port →**, which left the Ports
  page, and even a description change ended on the port's own page. The panel
  now has the same forms as the port's own page: VLANs, speed, MTU, FEC, flow
  control, storm control, layer and address, splitting or joining a 100G
  port, CDP and LLDP, the label, and clearing the addresses learned on the
  port. After the confirm page, a refusal or the result, the Ports page comes
  back with the same filter, colour mode and panel open, and the message and a
  Save config button are shown in the panel. Cancel on the confirm page goes
  back to the panel too. What each change sends to the switch, the confirm
  steps and the role checks are unchanged; **All of this port →** stays for
  the charts, counters and full device tables (#14).

## [0.1.0] - 2026-11-01

**The first stable release of NXray: all 20 stages of the roadmap, from the
dashboard and the ports to VLANs, layer 3, spanning tree, security, alerts and
several switches in one NXray.** A new install needs only
`docker-compose.yml` and `nxray.env` (see `docs/installation.md`). Coming from
a beta: put `ghcr.io/acebmxer/nxray:latest` (or `:0.1.0`) in the compose
file's `image:` line in place of `:beta`, then `docker compose pull` and
`docker compose up -d`; the data volume carries over.

### Added

- **VLAN grid.** The VLANs page shows every VLAN against every port and
  port-channel: **U** where the port carries it untagged (its access VLAN, or
  a trunk's native VLAN) and **T** where a trunk carries it tagged.

- **Change several ports at once.** With port changes on, the Ports page has
  a tick box on each row for operators and admins, a **Tick every port
  shown** link (which follows the Up, Down and With errors filters), and a
  **Change several ports** card that turns the ticked ports off or on or gives
  them all one description. The confirm page lists every port and what
  happens to it, warns for each up port about to be turned off, and leaves
  out ports already as asked. NXray changes the ports one request at a time;
  if the switch refuses one, it stops there and the page names the ports that
  changed, the one refused and the ones not tried, with the ticks kept. Each
  change is in the Activity log. The Ports page now shows the unsaved-changes
  reminder with a Save config button that stays on the Ports page (#3).

- **Several switches in one NXray.** Once a switch is set up, the Switch page
  (admins only) has **Add another switch**, the same setup as the first, and
  lists every switch NXray has. With two or more, the top bar has a switch
  picker, for every role: every page shows the switch picked there, and every
  change goes to that switch only. The choice is kept per browser. A page left
  open for one switch refuses its forms once another switch was picked in
  another tab (reload it and try again), so a change never lands on a switch
  the page did not show. Each switch has its own NXray account, port changes,
  history, port labels, config backups (a backup is never compared with or
  rolled back onto another switch) and open alerts; history reads every
  switch each minute, one after the other, and every alert names its switch
  (also in the alert log on the Alerts page). NXray refuses a second switch
  at an address it already has, and moving one onto another's address.
  **Forget this switch** now also deletes the history, port labels, config
  backups and open alerts NXray kept for that switch. An existing install
  keeps its switch and everything recorded for it.

- **Restart the switch.** The Config page (admins only) has **Restart the
  switch**: a confirm page warns that every port goes down for several
  minutes, says how much of the running configuration is unsaved, offers
  **Save first** (on by default), and asks for the switch admin login and
  SSH port. NXray saves with its own account when asked, then types
  `terminal dont-ask` and `reload` over SSH with the admin login, once; the
  password is never stored, and NXray's own role has no rule to restart the
  switch. A restart is in the Activity log. It is also how new TCAM region
  sizes take effect.

- **ACLs page: MAC ACLs, object groups, VLAN access maps and TCAM regions.**
  Operators and admins can now also make MAC ACLs (entries matching a source
  and destination MAC address, an EtherType, a CoS and a VLAN) and apply them
  in on a switched port (`mac port access-group`); make IPv4 and IPv6
  address groups and port groups, which an IPv4 or IPv6 entry names as
  `addrgroup <name>` or `portgroup <name>`; make VLAN access maps whose
  entries match an IPv4, IPv6 or MAC ACL and then forward or drop, and apply
  a map to VLANs with a VLAN filter; and size the TCAM regions. The page
  lists the TCAM regions with their size now and the size set, and which wait
  for a restart: on a Nexus 9000 port ACLs and VLAN ACLs have no space until
  their region is given some. These need NXray's role version 14.

- **DHCP and ARP.** A new **DHCP and ARP** page, linked from ACLs and Port
  security, shows and changes, after a confirm page that shows the lines and
  warns when devices can be cut off: DHCP snooping (on or off, its VLANs,
  option 82, checking client MAC addresses), each switched port's trust and
  DHCP rate limit, the DHCP relay (on or off, option 82, across VRFs) and the
  DHCP and DHCPv6 servers of each VLAN interface or routed port, dynamic ARP
  inspection (its VLANs, extra checks, log buffer, trusted ports) and ARP
  ACLs for hosts with fixed addresses, and IP Source Guard per port with
  fixed bindings. A table lists the addresses DHCP snooping learned (`show
  ip dhcp snooping binding`) and the fixed ones. It needs the dhcp feature.
  NXray's `nxray-ports` role gets rules 191 to 227 (role version 14); an older
  role gets a **Turn on layer 2 security changes** button, with no wait. The
  lines and rules follow Cisco's NX-OS 9.3 Security Configuration Guide and
  have not yet been tried on a switch.

- **Alerts by e-mail and webhook.** A new **Alerts** page (admins only, in
  the menu) sends an e-mail, a webhook or both when the switch needs
  attention, and again when the problem is over: NXray cannot reach the
  switch (two reads in a row), a temperature at its minor or major limit, a
  fan or power supply that is not OK, and, when turned on, CPU or memory at
  a limit for three checks in a row, a port that goes down from up while it
  is turned on (every port, or only those with a description or a label), a
  number of new errors on a port, and every change made through NXray. Each
  problem is sent once when it starts and once when it ends, also across a
  restart, and what one check finds goes out together. It is checked
  against each history sample, so it asks nothing more of the switch; with
  history off only changes are sent. E-mail goes through your mail server
  (STARTTLS, SSL/TLS, or none for a trusted relay, with the certificate
  checked and a password never sent unencrypted) to up to ten addresses;
  up to ten webhooks get NXray's own JSON (optionally signed with
  `X-NXray-Signature`), Slack's or Discord's format. The SMTP password and
  the webhook URLs and secrets are stored encrypted and never shown again.
  The page lists the problems open now and the alerts sent in the last 90
  days with how each delivery went, and has test buttons.

- **Activity log.** A new **Activity** page (admins only, in the menu) lists
  every change made through NXray, newest first: who made it, on which page,
  the change in plain words (passwords and SNMP communities masked) and the
  switch's address. It covers port, VLAN, port-channel, routing, protocol,
  spanning tree, switch admin, ACL, port security, neighbor and feature
  changes, Save config, backups and rollbacks, the Switch page's actions, and
  changes to NXray's own accounts and settings. Filter it by account, page or
  text, or download it as CSV. Lines are kept for a year.

- **Config: backups, comparing and rollback.** A new **Config** page (admins
  only) shows whether the running configuration differs from the saved one,
  line by line, with a Save config button. **Take a backup now** keeps the
  running configuration in NXray with a note, and the switch keeps a
  checkpoint of the same moment (`nxray-<number>`). Backups can be downloaded,
  compared with the running or saved configuration or with each other, and
  deleted with their checkpoint. **Roll back to this** shows what changes and
  asks for the switch admin login, used once and never stored: NXray's own
  account may not roll the switch back. NXray first backs up the
  configuration it replaces, so a rollback can be undone; NX-OS rolls back all
  or nothing.

- **ACLs and port security.** A new **Security** menu opens the **ACLs** page:
  every IPv4 and IPv6 ACL with its entries and where it applies. Operators and
  admins can, after a confirm page that shows the lines, make and delete ACLs,
  add and remove entries (permit or deny, protocol, source and destination as
  any, a network or one address, TCP, UDP and SCTP ports, logging) and
  remarks, count matches, and apply an ACL in or out on a VLAN interface or
  routed port, or in on a switched port or port-channel. The **Port
  security** page sets, for each switched front port, port security on or off,
  the most addresses, what happens on a violation, sticky learning, known
  addresses and aging; it needs the port-security feature. NXray's
  `nxray-ports` role gets rules 171 to 190 (role version 13); an older role
  gets a **Turn on security and config changes** button, with no wait. The
  lines follow Cisco's NX-OS 9.3 guides and have not yet been tried on a
  switch.

- **Switch admin.** A new **Switch admin** page (in the menu) shows the
  switch's hostname, its time and where it comes from, and the NTP servers it
  talks to; once switch admin changes are on, also its time zone and summer
  time, DNS domain, lookups and servers, logging settings and servers, SNMP
  contact, location, trap receivers and communities (never shown, only
  whether each is read-only) and login banner. Operators and admins can,
  after a confirm page that shows the lines, change the hostname (NXray
  stores the new name too), set a one-line login banner, the time zone,
  summer time and the time now (`clock set`, which leaves nothing to save),
  add and delete NTP servers (by address or name, in any VRF, preferred or
  not), set the DNS domain, turn lookups on and off, add and delete DNS
  servers (also delete those typed inside a VRF), set the log file's level
  and size, console and terminal logging and timestamps, add and delete
  syslog servers, and set the SNMP contact and location, add and remove
  read-only SNMP communities and SNMP v2c trap receivers. A new **Switch
  log** page shows the newest 50, 200 or 1000 lines of the switch's own log,
  newest first, with a search and a severity filter, for every role.
  NXray's `nxray-ports` role gets rules 135 to 170 (role version 12), which
  also let it read the running configuration; they allow only read-only SNMP
  communities and no SNMP users, so NXray's account cannot give itself
  more. An older role gets a **Turn on switch admin changes** button, with
  no wait. The lines and the shapes of `show clock` and `show ntp
  peer-status` follow Cisco's NX-OS 9.3 documentation and have not yet been
  tried on a switch.

- **Spanning tree.** A new **Spanning tree** page shows the switch's mode,
  every tree (per VLAN, or per MST instance) with its root bridge, root
  port, cost, topology changes and timers, every port in each tree with its
  role, state, cost and priority, the spanning tree settings of every front
  port and port-channel, and the ports that are blocked, inconsistent or in
  a dispute. Operators and admins can, after a confirm
  page that shows the lines and warns when traffic can stop, change the
  mode, the path cost method, Bridge Assurance, the defaults for ports
  (edge, network, BPDU guard and filter, loop guard), PVST simulation and
  the MST timers; each VLAN's priority, root primary or secondary and
  timers, or turn spanning tree off for it; the MST region's name, revision
  and VLAN mapping and each instance's priority; and on a front port or
  port-channel its port type (edge, edge trunk, network, normal), BPDU guard
  and filter, root or loop guard, cost, port priority (also per VLAN or MST
  instance) and link type. NXray's `nxray-ports` role gets rules 129 to 134
  (role version 11), which also let it read the spanning tree lines of the
  running configuration, the only place a down port's settings show; an
  older role gets a **Turn on spanning tree changes** button, with no wait.
  The per-VLAN, MST region and port lines were tried on an N9K-C92160YC-X
  with NX-OS 9.3(16) with a throwaway account on an unused port and VLAN.
  Spanning tree is in the menu, which now wraps between names on a narrower
  window instead of splitting them.

- **Routing protocols.** A new **Routing protocols** page (Protocols in the
  menu) lists every routing protocol the switch has with whether its feature
  is on, and the switch's whole route table per VRF. Each protocol has its
  own page: OSPF, OSPFv3, BGP, EIGRP, RIP, IS-IS, HSRP, VRRP, VRRPv3, PIM,
  PIM6, IGMP, MSDP and BFD, plus **Routing policy** for route-maps, IPv4 and
  IPv6 prefix-lists and key chains. Each page shows the processes,
  neighbors, interfaces or groups the switch reports, and operators and
  admins can, after a confirm page that shows the exact lines sent, make and
  delete processes, VRF parts, address families, neighbors and groups and
  set or remove each of their settings (router ID, areas, redistribution,
  summaries, timers, authentication, BFD, interface costs and more).
  Passwords and keys are never shown back. A protocol whose feature is off
  links to the Features page. NXray's `nxray-ports` role gets rules 63 to
  128 (role version 10); an older role gets a **Turn on routing protocol
  changes** button, with no wait. The rules were tried on an N9K-C92160YC-X
  with NX-OS 9.3(16) with a throwaway account on an unused port.

- **Routing page: static routes.** The Routing page lists the IPv4 and IPv6
  static routes of every VRF, with whether the switch uses each IPv4 one.
  Operators and admins can, after a confirm page, add a static route (a VRF,
  a destination network and a next-hop address; `0.0.0.0/0` or `::/0` for a
  default route) and remove one. The confirm page warns for a default route
  and when no interface in the VRF reaches the next hop. Routes in management
  are shown but never changed, and a VRF that has static routes cannot be
  deleted until they are removed. NXray's `nxray-ports` role gets rules 55
  to 62 (`ip route *`, `ipv6 route *` and their `no` forms, in default and
  inside `vrf context *`; role version 9); an older role gets a **Turn on
  static route changes** button, with no wait. The rules were tried on an
  N9K-C92160YC-X with NX-OS 9.3(16) with a throwaway account.
- **Routing page: VRFs.** The Routing page lists the VRFs (separate routing
  tables), each with its state and the interfaces in it; default and
  management (mgmt0) are marked as the switch's own and never changed.
  Operators and admins can, after a confirm page, make a VRF, delete one
  (refused while interfaces are in it, naming them), move a VLAN interface
  or routed port into another VRF or back to default, and make a new VLAN
  interface straight into a VRF. The switch deletes an interface's addresses
  when its VRF changes, so the confirm page lists the ones that will go.
  NXray's `nxray-ports` role gets rules 51 to 54 (`vrf context * ;
  description *`, so the account may make a VRF, `no vrf context *`, `vrf
  member *`, `no vrf member *`; role version 8); an older role gets a **Turn
  on VRF changes** button, with no wait. The rules were tried on an
  N9K-C92160YC-X with NX-OS 9.3(16) with a throwaway account on an unused
  port.
- **Routing page: VLAN interfaces.** A new **Routing** page lists the VLAN
  interfaces (which give the switch its own address in a VLAN, so devices
  there can use it as their gateway) and the routed ports, each with its
  state, VRF and IPv4 and IPv6 addresses. Every role can look, and each VLAN
  on the VLANs page links to its VLAN interface. Operators and admins can,
  after a confirm page, make a VLAN interface for a VLAN (with an IPv4 and an
  IPv6 address, a description, an MTU, on or off), change it, delete it
  (never Vlan1), and add and remove IPv4 (main or extra) and IPv6 addresses
  on VLAN interfaces and routed ports. NXray refuses an address in a network
  another interface in the same VRF has and link-local IPv6 addresses, which
  the switch makes by itself. The VLANs page refuses to delete a VLAN that
  has a VLAN interface. VLAN interfaces need the interface-vlan feature; with
  it off the page says so and points to the Features page. A routed port's
  page now shows its extra IPv4 and IPv6 addresses and takes them off when
  the port goes back to switched. NXray's `nxray-ports` role gets rules 48
  to 50 (`ipv6 address *`, `no ipv6 address *`, `no interface Vlan *`) and
  `permit interface Vlan1-254` in its port list (role version 7), so NXray
  makes and changes VLAN interfaces of VLANs 1 to 254 only: the switch stores
  the range as one line per VLAN interface, and all 4094 took it minutes and
  stopped NX-API answering (#11); an older
  role gets a **Turn on VLAN interface and VRF changes** button, with no wait,
  checked and saved over SSH. The switch takes the VLAN interfaces into the
  port list only while interface-vlan is on, so with it off NXray leaves
  that line out and says so; once an admin turns interface-vlan on, **Update
  the port list** adds it (#10). The rules were tried on an N9K-C92160YC-X with
  NX-OS 9.3(16) with a throwaway account on an unused port and VLAN.
- **Port-channels page.** A new **Port-channels** page lists every
  port-channel with its ports, each port's state and how it joined (LACP
  active, LACP passive or static) and, while LACP is on, each port's LACP
  rate and port priority, the device at the other end with its maker, and
  the switch's own LACP priority. Every role can look; the Ports page and a
  port's page link a port to its port-channel. Operators and admins can,
  after a confirm page, make a port-channel from free front ports (with an
  optional fast LACP rate and description), add and take out ports, delete
  an empty one (NXray refuses while it still has ports and names them, where
  the switch would quietly pull them out), set its description and LACP
  minimum links, set one port's LACP rate and priority, and set the switch's
  LACP priority, which warns that every LACP port-channel agrees on its ports
  again. The switch changes a member's LACP rate only while the port is off,
  so NXray says so instead of sending it. LACP active and passive need LACP
  on; with it off the page offers static port-channels only. Changes wait for
  **Save config**, which the page has too. NXray's `nxray-ports` role gets
  rules 41 to 47 (`channel-group *`, `no channel-group`, `lacp rate *`, `lacp
  port-priority *`, `lacp min-links *`, `no interface port-channel *`, `lacp
  system-priority *`) and `permit interface port-channel1-4096` in its port
  list, which also lets its port rules act on port-channels (role version
  6). A new install turns everything on with **Turn on port, VLAN, port
  settings, feature, neighbor and port-channel changes**; an older role gets
  a button such as **Turn on port-channel changes**, with no wait. Adding the
  port-channels to the role is checked and saved over SSH rather than NX-API,
  which once stopped answering for about 15 minutes right after such a
  change on NX-OS 9.3(16). These rules were tried on an N9K-C92160YC-X with
  NX-OS 9.3(16) with a throwaway account on two unused ports, except `lacp
  system-priority`, which touches every port-channel on the switch.
- **Neighbor changes.** Operators and admins can now change CDP, LLDP and
  the MAC address table. On a port's page, a **CDP and LLDP** card shows whether the port
  speaks CDP and, while LLDP is on for the switch, whether it sends and
  listens for LLDP, each with its own tick box; only what changes is sent,
  after a confirm page that warns a device stops showing as a neighbor once
  its hold time runs out. With LLDP off for the switch, the LLDP boxes are
  left out and the card says to turn LLDP on on the Features page. The
  port's **Connected devices** card gets a button that clears the addresses
  learned on that port. The Neighbors page gets a **Static addresses** card
  listing the entries fixed by hand, each with **Remove**, and a form that
  adds one: a MAC address in any common form, a VLAN that exists on the
  switch, and the front port its traffic always goes to, or dropped to block
  the address. Multicast, broadcast and all-zero addresses are refused, and
  the confirm page warns when the address was learned on another port. A
  **Change the MAC address table** card sets how long learned addresses are
  kept (120 to 918000 seconds in steps of 5, or 0 for never; the switch
  quietly rounds other values down, so NXray refuses them) and clears
  learned addresses: all of them, one port's, one VLAN's, or one address.
  Clearing changes no configuration, so it leaves nothing to save; the other
  changes wait for **Save config**, which the Neighbors page now has too.
  NXray's `nxray-ports` role gets rules 30 to 40 (`cdp enable`, `lldp
  transmit`, `lldp receive` and their `no` forms on the front ports, `mac
  address-table aging-time *`, `mac address-table static *` and its `no`
  form, `clear mac address-table dynamic`; role version 5). A new install
  turns everything on with **Turn on port, VLAN, port settings, feature and
  neighbor changes** (one wait, as before); an install whose role is older
  gets a button named for what it lacks, such as **Turn on neighbor
  changes**, with no wait. The CDP, aging-time, static-address and clearing
  rules were tried on an N9K-C92160YC-X with NX-OS 9.3(16) with a throwaway
  account on an unused port; the LLDP lines need LLDP on and have not been
  tried on a switch yet, nor has the shape of `show lldp interface`, which
  NXray reads from the field names in Cisco's guides.
- **Features page.** A new **Features** page lists every feature the switch
  reports (130 on an N9K-C92160YC-X with NX-OS 9.3), grouped into routing,
  gateway redundancy, multicast, layer 2, VXLAN and MPLS, management,
  security, monitoring, programmability and other, each with a one-line
  description and whether it is on. It shows the command you would type
  (`ssh`, `hsrp`, `nv overlay`) rather than the switch's internal name. Every
  role can look; an admin turns a feature on or off after a confirm page, and
  the change waits for **Save config** like any other. NXray refuses to turn
  off a feature it can see in use (LACP while an LACP port-channel exists,
  naming it and its ports; VLAN interfaces while one exists), never turns
  off NX-API or SSH, which it needs itself, and leaves alone the features
  that have no `feature` command on the switch (services NX-OS runs itself,
  and the NX-SDK app slots, shown as one line). Turning one off warns that
  its settings are deleted. The Neighbors page's "LLDP is off" note now
  points to the Features page.
- **Feature changes on the Switch page.** NXray's `nxray-ports` role gets
  rules 28 and 29 (`conf t ; feature *` and `conf t ; no feature *`, role
  version 4). A new install turns everything on with one button (one wait,
  as before; now **Turn on port, VLAN, port settings, feature and neighbor
  changes**, see neighbor changes above); an install whose role is older
  gets a button named for what it lacks, with no wait. The Save config button on the Features
  page answers on that page.

- **Neighbors page.** A new **Neighbors** page, open to every role, lists
  what the switch knows about the devices around it, read live: the devices
  that announce themselves over CDP or LLDP (port, name, their port, model,
  management address, what they can act as, VLAN); the MAC address table
  (every device address the switch has learned, its VLAN, the port it came in
  on, its IPv4 address when the ARP table has one, and how long an address is
  kept without traffic), with a search box for part of a MAC address in any
  form, a maker, a port or a VLAN; and the ARP table of every VRF. The page
  says whether CDP and LLDP are on. With LLDP off, only CDP devices can
  appear, and the page says so; LLDP neighbors appear by themselves once LLDP
  is turned on.
- **What is plugged into a port.** Each port's page has a **Connected
  devices** card with the neighbors on that port and the addresses learned on
  it, and the front panel's tooltips name the CDP or LLDP neighbor and up to
  three learned addresses. For a port in a port-channel these are the
  port-channel's addresses, because the switch learns them on the bundle; the
  card says so and names the other ports in it. The Ports page and a port's
  page ask the switch for these in two more requests; if the switch refuses
  them, the rest of the page still shows.
- **Device makers from the MAC address.** Every learned address shows the
  company its block was assigned to, from the IEEE's public MA-L, MA-M and
  MA-S lists (the smallest matching block wins), downloaded each time the
  image is built. An address a VM, a container or a phone made up for itself
  (locally administered) is labelled as such instead. When the build cannot
  reach the IEEE, the copy in the repository is used.
- **Port settings.** Each port's page has a **Port settings** card showing
  the port's layer (switched, or routed with its IPv4 address), speed,
  duplex, MTU, FEC, flow control and storm control, and **Change settings**
  sets them after a confirm page that sends only what changed: switched or
  routed (`no switchport`, with an address typed as `192.0.2.1/24`), the
  speed (Auto or one the port can run at), the MTU (1500 or 9216 jumbo frames
  on a switched port, 576 to 9216 on a routed one), the FEC mode, flow control
  in each direction, and storm-control levels for broadcast, multicast and
  unknown unicast with the action above them (drop, SNMP trap or turn the port
  off). Duplex is shown only: the switch offers full duplex alone. The
  confirm page warns when the link goes down for a moment, when a layer change
  removes the VLANs or the address, when a smaller MTU drops large frames and
  when the shutdown action is picked. NXray's account may not read the
  running configuration, so the settings come from show commands; for a port
  that is up the switch reports the speed it runs at.
- **Splitting a 100G port.** Ethernet1/50 and 1/52 can be split into four
  ports (4 x 10G or 4 x 25G) from their page, and one of the four ports joins
  them again. The confirm page says the port's settings are removed and the
  new ports start with the switch's defaults.
- **Port settings changes on the Switch page.** NXray's `nxray-ports` role
  gets rules 12 to 27 for those settings and for splitting ports (role
  version 3), turned on from the Switch page with the other changes (see
  Feature changes on the Switch page for the button names). **Update the
  port list** adds the ports a split or join made to the role, which names
  every port it covers;
  until then the switch refuses NXray's changes to them and the page says
  where to go.
- **Front panel picture on the Ports page.** A drawing of the switch's front
  panel sits above the port table, with every port in its place: in pairs with
  the odd number on top, the 48 small SFP cages in blocks of six pairs and the
  six wide QSFP cages after them. Which cages are wide comes from what the
  switch reports for each port (40 Gb/s or more), and a QSFP port split into
  four (breakout) is drawn as one cage cut into four. Buttons above it colour
  the ports by **State** (up; down with something plugged in; empty; turned
  off), **Traffic** (the busier direction as a share of the link's speed: under
  1 %, 1 to 10 %, 10 to 50 %, 50 % or more), **Errors** (errors or discards
  counted since the counters were cleared) or **VLAN** (one colour per access
  VLAN, trunks hatched, routed ports grey, ports without a link faded; colours
  repeat after eight VLANs). A legend under the picture counts the ports in
  each colour. Hovering over a port shows its name, label, state, speed, VLAN,
  description, transceiver, traffic and errors; clicking it opens the port's
  page. The picture is inline SVG drawn on the server with no script, like the
  History charts. State, Traffic and Errors use the same single request to the
  switch as before; VLAN adds `show vlan brief` and `show interface
  switchport` to that request for the VLAN names.
- **Port labels.** Each port's page has a **Label** card for your own note on
  the port, such as "Proxmox node 2, NIC 1" (up to 64 characters, one line).
  Labels are kept in NXray's database only and never sent to the switch, so
  they can hold any text, need no confirm step and work while port changes are
  off. They show on the port's page, under the port's name in the Ports table,
  in the front panel's tooltip, and as a dot on the picture. Operators and
  admins can set them; viewers see them. Schema version 9 adds the
  `port_labels` table.
- **History: graphs of the switch over time.** NXray now reads the switch
  once a minute (`NXRAY_HISTORY_INTERVAL`, 10 to 3600 seconds, `0` for off) and
  keeps 30 days. A background thread runs `show environment`, `show system
  resources` and `show interface` in one NX-API request, the same three
  commands the dashboard runs when it opens, and stores temperatures per
  sensor, total power draw, fan speed, CPU and memory use, the traffic of all
  ports together, and for each port that is up its in and out rate, plus each
  port's new errors and discards. A new **History** page draws them as line
  charts for the last hour, 6 hours, 24 hours, 7 days or 30 days, and every
  port's page gets its own traffic and error charts under the same range
  links. The charts are drawn on the server as inline SVG with no script and
  no chart library, so the strict Content-Security-Policy stays as it is; the
  colours come from CSS classes. Times are UTC. Longer ranges average the
  stored samples into at most 500 points per line. A line breaks where
  samples are missing, which is how a stretch when the switch could not be
  reached shows. A port's errors are stored as the increase since the
  previous sample (the switch's counters only ever grow until cleared), so the
  first sample after NXray starts stores none and a counter that went down
  stores none. The sampler leaves the switch alone while NXray waits for a new
  role to apply (the pause after **Turn on port, VLAN, port settings, feature and neighbor changes**), logs a failure
  when it starts and when it ends rather than every minute, and deletes rows
  older than 30 days once an hour. Opening the pages reads only the database
  and never contacts the switch. About 7 MB a day is stored with a dozen
  ports up. Schema version 8 adds the `history` table.
- **Self-update, off by default.** Set `NXRAY_ENABLE_SELF_UPDATE=true` in
  `nxray.env` and uncomment the `docker.sock` mount and `group_add` lines in
  `docker-compose.yml`, and the Settings page gets an Updates card: NXray
  checks ghcr.io once a day (and on **Check now**) for a newer image under the
  tag the container runs, and an admin presses **Update now** to have Docker
  replace the container with it. Without the setting NXray never contacts
  ghcr.io or Docker, and the card only explains how to turn it on. What runs
  is read from Docker (`docker inspect`) and compared by image digest, so a
  manual `docker compose pull && up -d` cannot leave the page wrong; the pull
  and restart are done by a short-lived `nxray_updater` container started from
  the same image, because a container cannot replace itself, and it learns the
  compose project, folder and files from the labels compose puts on the
  container, so no path has to be configured. The replacement container
  records the success when it starts. The update is admin-only and
  CSRF-protected like the other Settings actions. An image built from a clone
  (`docker-compose.dev.yml`, which now passes `NXRAY_DEV_BUILD`) is never
  reported out of date, since its digest differs from the published one
  whether it is behind or ahead. The image now includes the Docker CLI and
  Compose plugin from Docker's own apt repository (client only, no daemon;
  Debian's Compose is too old to read the sample's `env_file` with
  `format: raw`). Its buttons use the same row layout as the Switch page's, so the quiet and
  primary buttons line up (the second form was being pushed 20px down by the
  rule that spaces stacked forms apart). Schema version 7 adds the `update_state` table. The CI image
  job gained a step checking that the update controls are absent with the
  setting off and that the Docker client is in the image; Trivy flags one
  HIGH in the Compose plugin's bundled `golang.org/x/net` (CVE-2026-78669,
  HTTP/2 denial of service, fixed upstream but not yet in a Compose release),
  accepted in `.trivyignore` with the reasoning, since the plugin serves
  nothing.

  The sample's `getent group docker` hint sat on its own commented line
  directly above `group_add`, so uncommenting the block took the shell command
  with it and Compose refused the file (`did not find expected '-'
  indicator`). The command is now part of the comment's sentence, and the two
  `group_add` lines are the only ones below it to uncomment.
- **Published image on GitHub Container Registry.** A new workflow,
  `.github/workflows/release.yml`, builds the image and pushes it to
  `ghcr.io/acebmxer/nxray` whenever a version tag is pushed (as `:X.Y.Z`,
  `:X.Y` and `:latest`). A second workflow, `.github/workflows/beta.yml`, is
  run by hand from the Actions tab on the `dev` branch and publishes a beta
  as `:beta` (the beta channel, which moves with every beta),
  `:X.Y.Z-beta.N` and `:dev-<short sha>`, never touching `:latest`, and
  creates a GitHub pre-release `vX.Y.Z-beta.N` with the `[Unreleased]` notes.
  A container started from `ghcr.io/acebmxer/nxray:beta` follows the beta
  channel, and Settings > Updates there compares against `:beta`.
  `docker-compose.yml.example` now pulls
  `ghcr.io/acebmxer/nxray:latest`, so the compose file and `nxray.env` are a
  whole install with no clone and no build; updating is `docker compose pull`
  then `docker compose up -d`, and a version can be pinned in the `image:`
  line. To build from a clone, the new `docker-compose.dev.yml` is added to
  every command (`docker compose -f docker-compose.yml -f
  docker-compose.dev.yml up -d --build`). A `docker-compose.yml` copied from
  the older sample keeps building from its folder until it is replaced. No
  image exists on GHCR until the first version tag is pushed.
- **Built-in HTTPS, off by default.** Set `NXRAY_ENABLE_HTTPS=true` in
  `nxray.env` (and keep the new `8443:8443` line in `docker-compose.yml`)
  and NXray serves its pages over HTTPS on port 8443 with an nginx inside
  the container, no reverse proxy of your own needed; plain-HTTP visits to
  port 8080 are sent there. On the first start it makes a self-signed
  certificate, so browsers warn until an admin uploads a certificate they
  trust on the new Settings page; it is checked (matching key, in date, no
  passphrase) and used at once, with no restart. nginx runs as the same
  non-root user, allows TLS 1.2 and 1.3 only, and passes on the visitor's
  address so failed sign-ins are still counted per address. The session
  cookie is marked Secure by itself. `NXRAY_HTTPS_PORT` tells NXray the
  port if you publish HTTPS on another one. With the setting off, nothing
  changes. A `docker-compose.yml` copied before this has no `8443` line;
  add it before turning HTTPS on.
- **Two-factor sign-in, optional, per account.** On the Account page, Set up
  two-factor sign-in shows a QR code to scan with an authenticator app
  (Google Authenticator, Microsoft Authenticator, Authy, 1Password and
  others), or a key to type in by hand; it turns on once you type a right
  code from the app, and then shows ten one-time backup codes, once. After
  that, signing in asks for the app's six-digit code after the password,
  or a backup code if the phone is lost. A code works only once, wrong codes
  count towards the sign-in lockout, and turning it on signs your other
  sessions out. Turning it off or making new backup codes needs your
  password. Admins see who has it on, on the Users page, and can turn it off
  for someone who lost their phone and their backup codes; the only admin
  can do that for themselves from the Docker host with
  `docker compose exec nxray python -m app.resetpw --2fa-off <username>`.
  The key is stored encrypted and the backup codes only as hashes. Off for
  everyone until they turn it on, so nothing changes when you upgrade. The
  codes depend on the clock of the machine NXray runs on being right.
- **More NXray accounts, with roles.** Admins add sign-in accounts on a new
  Users page and give each a role: admin (everything, including the Switch
  page and the Users page), operator (turn ports on or off, edit
  descriptions, change VLANs, Save config) or viewer (look only). Pages
  hide the buttons a role can't use, and NXray refuses those forms if they
  are sent anyway. Admins can change roles, disable an account (it is signed
  out at once) and set a new password (it is signed out everywhere);
  NXray always keeps at least one active admin. Everyone changes their own
  password on the new Account page (click your name at the top). The
  account in `nxray.env` becomes the first admin at the first start after
  upgrading, so you keep signing in as before; after that, changing
  `NXRAY_ADMIN_USER` or `NXRAY_ADMIN_PASSWORD_HASH` no longer changes who
  can sign in. A forgotten password can be reset from the Docker host with
  `docker compose exec nxray python -m app.resetpw <username>`.
- **Switch settings on the Switch page.** Change the switch address lets
  NXray follow a switch whose management address or NX-API port changed: it
  signs in at the new address with its own account first and keeps the old
  address if that fails, with no admin login needed. Run setup again repairs
  NXray's switch login with the admin login when it stopped working (the
  account's password was changed or the account was removed on the switch,
  or NXray can no longer read its stored copy after a secret key change): it
  gives the same account a new password, or makes it again under the same
  name, and keeps its port and VLAN permissions; the address can be changed
  in the same step. Before, the only way out was to forget the switch and
  set it up again under a new account name. If the account had lost the
  nxray-ports role, it gets it back (an account that was still there means
  the usual 11-minute wait, once); if the role is gone from the switch,
  port changes are turned off with a note to turn them on again. The
  messages for a refused NXray login and a changed secret key now point to
  Run setup again.
- **VLANs.** A new VLANs page lists every VLAN with the ports that use it,
  and creates, renames and deletes VLANs; deleting asks to confirm, and a
  VLAN a port still uses is not deleted (the page names the ports to move
  first). Each port's own page now shows its mode and VLANs and can set
  them: access or trunk, the access or native VLAN, and the VLANs a trunk
  carries, with a confirm step that warns when a port switches between
  access and trunk, moves to another VLAN or stops carrying VLANs. A trunk
  always carries its native VLAN: NXray adds it to the VLANs carried when
  the form leaves it out, and the confirm page says so, since NX-OS drops a
  trunk's untagged traffic when its native VLAN is not carried (native VLAN 2
  with only 253-254 carried gave the device on the port no DHCP address). A
  port page flags a trunk already set up that way on the switch (#12). VLAN
  names are checked before they reach the switch, which silently ignores
  names longer than 32 characters. Turning on port changes now also allows
  these VLAN changes: on a new install, one button turns on both (and the
  port settings, feature and neighbor changes above), with a single wait of
  about 11 minutes, and the Switch page says so. An install that turned port
  changes on before this shows a Turn on VLAN, port settings, feature and
  neighbor changes button on the Switch page: it asks for the admin login once more to add the rules to NXray's role,
  with no wait this time. The unsaved-changes reminder now says NXray changed the
  switch, as it also covers VLAN changes.
- **Port changes.** Each port's own page can now turn the port on or off and
  change or remove its description, with a confirm step that warns when a
  port that is up is about to be turned off. A Save config button keeps the
  changes over a restart of the switch, and the pages remind you while
  changes are unsaved. Port changes are off until you turn them on on the
  Switch page with the switch's admin login: NXray then signs in to the
  switch over SSH once to create a role (`nxray-ports`) that lets its
  account do only that, on the front-panel ports only, and gives it to the
  account; the switch keeps refusing it everything else, including mgmt0
  and accounts. The admin password is never stored. Because
  the switch applies a new role only to an account it has not heard from
  for a while, NXray then waits about 11 minutes before contacting the
  switch again and says so on every page. Needs SSH reachable from the
  machine running NXray.

  Save config pressed on a port's page (or on the VLANs page) used to jump
  to the Switch page after saving; it now stays on that page and shows
  that the configuration was saved, or why saving failed.

  Pressing Save config twice in quick succession used to show "another
  request for config change is already in progress" although the switch
  had saved; NXray now runs one save at a time, so both presses save.
- **Ports page.** A new Ports page lists every front-panel port with its
  description, state (with the switch's reason when it is down), speed,
  VLAN, transceiver, traffic in and out over the last 30 seconds, and its
  error count, with filters for up, down and ports with errors. Each port
  has its own page with its MAC address, MTU, last link change, the
  transceiver's vendor, part and serial number, totals sent and received,
  and every error and discard counter. Read-only.
- **Switch setup.** The new Switch page connects NXray to a switch. It signs
  in to NX-API once with the switch's admin login, creates NXray's own
  read-only account (role `network-operator`) with a long random password,
  checks that account can sign in, and saves the switch configuration so
  the account survives a restart; the page warns that this also saves any
  other unsaved changes. The admin password is never stored. Each install
  picks its own account name, and setup stops if the name already exists on
  the switch. The new account's password is stored encrypted. The dashboard
  and the Test connection button say plainly when the switch can't be
  reached or refuses the login, and Forget this switch removes the stored
  login. Forms that change anything are protected against cross-site
  forgery.

  When setup fails after the new account has signed in (for example,
  storing its login fails), the switch refuses to remove the account again
  for about 10 minutes. The page used to say it was removed anyway; it now
  says the account is still on the switch, and how to remove it or set up
  again with another name.
- **Sign in.** NXray runs as a Docker container and asks for a username and
  password before showing anything. The password is stored only as an
  Argon2id hash in `nxray.env`, made with `python -m app.hashpw`; NXray
  refuses to start without one and has no default password. Sessions are
  kept on the server, so logging out ends them at once, and repeated wrong
  passwords from one address are blocked for a while.
- **Dashboard.** After signing in you see the dashboard. With no switch set
  up it points to the Switch page; once one is, it reads the switch live
  and shows its hostname, model, NX-OS version, uptime and last restart
  reason; every temperature sensor against the switch's own minor and
  major limits; each fan and the fan speed; each power supply with its
  input, output and capacity, the total draw and the power mode; CPU and
  memory use; and how many Ethernet ports are up, down or empty. Anything
  the switch reports as too hot or failed is listed at the top under
  "Needs attention". If the switch can't be reached or refuses NXray's
  login, the page says so instead.
- **Protection for the pages.** Every page except sign-in and the health check
  needs a session, other sites cannot frame NXray, and the pages run no
  inline scripts.
- **Health check.** `GET /healthz` answers without a session, for Docker's
  health check.

### Changed

- **A new look for every page.** A menu down the left side, grouped as
  Monitor, Configure, Switch and Admin, with the current page lit; **Narrow
  the menu** shrinks it to icons. A strip across the top names the switch
  shown, its address, model and NX-OS version (stored when the dashboard or
  Test connection reads them), whether the last connection test worked, and
  **Unsaved changes** when NXray changed the switch since the last Save
  config; the switch picker moved into it. Square corners, thin borders,
  denser tables, and port names, addresses and numbers in a fixed-width
  font. The colours follow the computer's light or dark setting, or the
  **Light** or **Dark** button at the foot of the menu; the choice is kept per
  browser. Still no script and no inline style on any page.
- **The Ports page is built around the front panel.** The panel is drawn as
  the switch's metal front across the page, with the model at the left, a
  light on each port that is lit while it has a link, and the name of the
  device plugged in (from CDP or LLDP) above or below each port. The small
  ports are drawn in three blocks of sixteen (1-16, 17-32, 33-48), as on the
  Nexus 92160YC-X; they were drawn in four blocks of twelve. Two new colour
  views: **Speed** (1G, 10G, 25G, 40G, 100G) and **Port-channel**. Above the
  table: the port count, how many are up, down, turned off and with errors,
  and the traffic now; quick filters for turned-off ports, each speed,
  trunks and ports in a port-channel, each with its count. The table adds
  the connected device and small bars showing in and out traffic as a share
  of the link's speed. Clicking a port, on the panel or in the table, opens
  a side panel with its traffic graph, what is connected, its settings and
  transceiver, the description and on/off buttons (operators and admins),
  arrows to the next and previous port, and a link to the port's own page.
  **Change several ports** is now a bar under the table.
- **Pages use the full width of the browser window.** Every page used to sit
  in a centred column at most 1100 px wide, and intro lines wrapped at about
  65 characters, so a PC screen had empty space on both sides and tables
  wrapped. The column now fills the window (with its side padding), and
  intro lines run the width of their card. The sign-in box and form fields
  keep their own widths (#9).
