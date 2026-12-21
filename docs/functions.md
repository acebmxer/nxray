# Function index

[← back to the README](../README.md)

Every public function in `app/`, in one place, so the same thing does not get
written three different ways.

**Read this before writing a new function.** If something here already does
the job, call it. If you genuinely need a second implementation, say so in its
`Does` column and in a comment on the function itself, *deliberately not
`<the other one>`, because `<reason>`*, so the next reader can tell a decision
from an accident.

`tests/test_function_index.py` checks that every public function has a row and
that no row names a function that has been removed. It does not check the
prose columns; those are a reviewer's job.

---

## Where to look first

| I need to… | Look at |
| --- | --- |
| Read a setting | `app/config.py`, the only module that reads `os.environ` |
| Talk to the database | `app/db.py`, `open_db` |
| Hash or check a password | `app/security.py` |
| Add, change or check an NXray account | `app/users.py` |
| Limit a route to a role | `app/dependencies.py`, `operator_required` / `admin_required` |
| Create, read or end a session | `app/security.py` |
| Throttle or count login failures | `app/security.py` |
| Show a time, or draw a time axis, in the time zone an admin chose (Settings) | `app/display_time.py` (`local_time`, `time_of_day`, `clock`, `zone_name`); the `local_time` template filter and `time_zone_name()` global; never `time.gmtime` for a time people read |
| Reuse a switch answer read a few seconds ago, or stop doing so | `app/page_reads.py` (`PageReads`, `lifetime`); the middleware is `dependencies.reuse_page_reads`, the setting `NXRAY_PAGE_READ_SECONDS` |
| Two-factor sign-in codes, backup codes, the setup QR code | `app/totp.py`; per account in `app/users.py` |
| Built-in HTTPS: the certificate and nginx's config | `app/tls.py`; started by `docker/entrypoint.sh` |
| Require a login on a route | `app/dependencies.py`, `login_required` |
| Redirect after a POST, or to a `?next=` | `app/dependencies.py`, `redirect` and `safe_next` |
| Render a page | `app/dependencies.py`, `templates` |
| Add a route | `app/routes/`, one module per area |
| Run a command on the switch | `app/nxapi.py`, `NxapiClient.show` (and the guarded config methods) |
| Run any show command, action or debugging and troubleshooting command the switch lists, built from its own list a word at a time | `app/show_commands.py` (`step`, `parse_line`, `find_commands`, `is_heavy`; the group is `show`, `actions` or `troubleshoot`), `app/troubleshooting_commands.py` (what a debugging or troubleshooting command does), `app/action_commands.py` (what an action does), the Commands page `app/routes/commands.py`; a show line is sent by `NxapiClient.show_line`, an action by `NxapiClient.run_action` |
| Get NXray's stored switch login | `app/switch_connection.py`, `load_target` |
| Know which of NXray's switches a page is for | `app/switch_choice.py`, `selected_switch_id`; every per-switch table (history, port labels, backups, open problems) is keyed by that id |
| Check NXray can reach the switch | `app/switch_setup.py`, `check_connection` |
| Give NXray's account a new password, or make it again | `app/switch_repair.py`, `run_repair` |
| Encrypt a secret for the database | `app/crypto.py` |
| Protect a form against forgery | `app/dependencies.py`, `require_csrf`; token from `security.csrf_token` |
| Turn switch output into page data | `app/switch.py` (health), `app/ports.py` (ports), `app/neighbors.py` (neighbors and tables) |
| Read the switch with NXray's account from a route | `dependencies.stored_switch`, then `switch_setup.read_switch` |
| Show a byte count or a bit rate | the `bytes` and `rate` template filters (`ports.human_bytes`, `ports.human_rate`) |
| Change a port on the switch | `app/nxapi.py`, `NxapiClient.configure_port` (checked by `validate_port_name`, `validate_description`); several at once, with one shared configuration: `app/port_bulk.py`, `plan_bulk` |
| Read or change a port's speed, MTU, FEC, flow control, storm control, layer, or split it | `app/port_settings.py` (`plan_port_settings`, `plan_breakout`); commands from `NxapiClient.configure_port_settings`, `breakout_port`, `join_port` |
| Type configuration lines NX-API refuses (they contain `;`) | `app/switch_ssh.py`, `run_config` |
| Give NXray's account the port-changes role | `app/port_changes.py`, `enable_port_changes` |
| Draw the front panel, or colour a port by state, speed, VLAN, port-channel, traffic or errors | `app/face.py`, `draw_face` (the Dashboard's compact strip: `routes/live.dashboard_ports`) |
| Refresh figures on a page by themselves, or share one switch reading between browsers | `app/live.py`, `LiveCache.get`; the answers are in `app/routes/live.py`; `app/static/live.js` is the browser side ([Live figures](live.md)) |
| Know a browser's theme (system, light, dark) or menu width | `app/preferences.py`, `ui_preferences` (a template global) |
| Fold the menu's groups shut and open, and remember which are shut in the browser | `app/static/nav.js` (the headings and `nav-group-here` are in `base.html`) |
| Read CDP and LLDP neighbors, the MAC address table, ARP, or what is plugged into a port | `app/neighbors.py`, `load_neighbors` and `NeighborView.for_port` |
| Write a MAC address, or name the maker it belongs to | `app/oui.py`, `format_mac` and `mac_maker` |
| Turn CDP or LLDP on or off on a port, set the MAC aging time, add or remove a static MAC address, clear learned ones | `app/neighbor_changes.py` (`plan_port_discovery`, `plan_mac_aging`, `plan_static_mac`, `plan_static_removal`, `plan_clear`); commands from `NxapiClient.set_port_discovery`, `set_mac_aging`, `add_static_mac`, `remove_static_mac`, `clear_learned_macs` |
| Read port-channels and LACP, or make, change and delete them | `app/port_channels.py` (`load_channels`; `plan_create`, `plan_add`, `plan_remove`, `plan_delete`, `plan_channel_settings`, `plan_port_lacp`, `plan_system_priority`); commands from `NxapiClient.join_port_channel`, `leave_port_channel`, `delete_port_channel`, `configure_port_channel`, `set_port_lacp`, `set_lacp_system_priority` |
| Read VLAN interfaces and routed ports with their IPv4 and IPv6 addresses, or make, change and delete them | `app/routing.py` (`load_routing`; `plan_create_vlan_interface`, `plan_vlan_interface_settings`, `plan_delete_vlan_interface`, `plan_add_address`, `plan_remove_address`); commands from `NxapiClient.configure_vlan_interface`, `delete_vlan_interface`, `set_interface_addresses` |
| Read a routing protocol (OSPF, BGP, HSRP, ...) or change one of its settings | `app/routing_protocols.py` (`load_protocol_page`, `build_protocol_change`); each protocol is data in `app/protocols_*.py` on `app/protocols.py`; command from `NxapiClient.configure_protocol` |
| Read vPC (domain, peer-link, vPCs) or change it: the domain and its settings, a port-channel's peer-link and vPC number | `app/vpc.py` (`load_vpc_page`, `build_vpc_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_vpc` |
| Read priority flow control (each port's mode and pause counters) or change it: a port's PFC mode and watchdog, the switch-wide watchdog, its timers and override | `app/pfc.py` (`load_pfc_page`, `build_pfc_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_pfc` |
| Read priority flow control (each port's mode and pause counters) or change it: a port's PFC mode and watchdog, the switch-wide watchdog and override | `app/pfc.py` (`load_pfc_page`, `build_pfc_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_pfc` |
| Read private VLANs (primary, isolated and community VLANs, the ports and VLAN interfaces in them) or change them: a VLAN's type and secondary VLANs, a port's private VLAN mode, host association, mapping and trunk lines, a VLAN interface's mapping | `app/private_vlans.py` (`load_private_vlan_page`, `build_private_vlan_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_private_vlans` |
| Read UDLD (the switch-wide mode and message interval, each port's state and neighbours) or change it: a port's UDLD state and aggressive mode, the switch-wide message interval and aggressive mode | `app/udld.py` (`load_udld_page`, `build_udld_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_udld` |
| Read VTP (the status, the ports taking part, the message counters) or change it: the VTP mode, domain, version and password, VTP on a port | `app/vtp.py` (`load_vtp_page`, `build_vtp_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_vtp` |
| Read 802.1X (the switch-wide state, the ports set up for it, the devices signed in) or change it: the RADIUS server groups and switch-wide lines, a port's port control, host mode, MAC authentication bypass, timers and retries | `app/dot1x.py` (`load_dot1x_page`, `build_dot1x_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_dot1x` |
| Read IP SLA (the entries, their latest results, schedules and reactions) or change it: what an entry measures and its timing, packet, label and history settings, its schedule, its reactions and reaction trigger | `app/ip_sla.py` (`load_ip_sla_page`, `build_ip_sla_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_ip_sla` |
| Read errdisable (the causes the switch detects and recovers from, the recovery interval, the ports err-disabled now) or change it: recovery for a cause, the interval, detection for a cause | `app/errdisable.py` (`load_errdisable_page`, `build_errdisable_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_errdisable` |
| Read Call Home (on or off, the contact details, the transport, the destination profiles) or change it: the contact lines, the mail server, proxy and VRF, a profile's format, addresses, level and alert groups, an alert group's own show commands, the SMTP server, Call Home on or off, a test message | `app/callhome.py` (`load_callhome_page`, `build_callhome_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_callhome` |
| Read the scheduler (jobs, schedules, the log) or change it: make a job from the command menu, a schedule's jobs and time, the log size | `app/scheduler.py` (`load_scheduler_page`, `build_scheduler_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_scheduler` |
| Read EEM (applets, environment variables, system policies, recent events) or change it, with the stored admin login: an applet's description, event and actions (commands from the menu), an environment variable | `app/eem.py` (`load_eem_page`, `build_eem_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_eem` |
| Read the loopbacks (state, description, VRF, addresses) or change them: make or delete one, its description, main and extra IPv4 addresses, IPv6 addresses, VRF, on or off | `app/loopbacks.py` (`load_loopback_page`, `build_loopback_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_loopbacks` |
| Read the tunnel interfaces (state, mode, source, destination, VRFs, address) or change them, with the stored admin login: make or delete one, its mode, source, destination, transport VRF, TTL, IPv4 address, description, MTU, VRF, path MTU discovery, on or off | `app/tunnels.py` (`load_tunnel_page`, `build_tunnel_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_tunnels` |
| Read PTP (the clock's state, the grandmaster, each PTP port's state and counters) or change it: the clock's source address, domain, priorities, limits and notifications; on a port PTP on or off, transmission, role, VLAN, message intervals, unicast source, masters and slaves | `app/ptp.py` (`load_ptp_page`, `build_ptp_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_ptp` |
| Read telemetry (destination profile, destination groups with their collectors' state, sensor groups, subscriptions, data collected) or change it: the profile's settings, make or delete a group or subscription, collectors, paths and show-command paths, a subscription's groups and interval | `app/telemetry.py` (`load_telemetry_page`, `build_telemetry_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_telemetry` |
| Read AAA (sign-in and accounting methods, the RADIUS, TACACS+ and LDAP servers and groups) or change it, with the stored admin login and as an NXray admin: sign-in through server groups or local accounts, the fallback, accounting, TACACS+ command authorization, a server, a switch-wide key, timeout, tries or dead time, a server group's servers, VRF and dead time, an LDAP server's TLS, port, wait and bind account, an LDAP group's search map and certificate DN match, an LDAP search map | `app/aaa.py` (`load_aaa_page`, `build_aaa_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_aaa` |
| Read the licence features, whether the switch is registered with Cisco and its identity, or reserve licences | `app/licensing.py` (`load_licensing_page`, `build_licensing_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_licensing` |
| Read which of gRPC, NETCONF, RESTCONF, NX-SDK, Container Tracker and OpenFlow are on and what the switch says of them, or change gRPC's port, calls at once, certificate and VRF, NETCONF's sessions and idle time, an NX-SDK service, port and profiles, and OpenFlow logical switches and sub-switches | `app/programmability.py` (`load_programmability_page`, `build_programmability_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_programmability` |
| Read or change the switch-wide settings (logging source, TCP, DNS, HTTP, XML server, ACL log level, power redundancy mode, fans, and every other switch-wide command the switch lists that no other page sends: LLDP and CDP timers, port-channel hashing, host names, boot lines, hardware profiles, queues and checks, ARP, IPv6 neighbour discovery, multicast, MAC address table, community lists, MPLS stripping, VXLAN, spanning-tree domains, routing templates, event-history sizes, the management access and sign-in security lines: SSH, Telnet, NX-API, password rules, sign-in logs, AAA and RADIUS lines, terminal lines, role policies, fabric database servers, and the monitoring lines: logging levels and options, NTP peers, keys and access groups, SNMP users, traps and sources, sFlow limits, diagnostics, ICAM, the configuration archive, the lines of a VRF, port profiles, the packet-drop profile, and the lines for hardware this switch does not have: VDCs and their templates, fabric extenders, the second serial port, personality, VP groups, SRv6 locators, virtual-service signing, spanning-tree pseudo-information, FabricPath, FCoE and chassis lines) | `app/system_settings.py` with `app/system_settings_more.py`, `app/system_settings_access.py`, `app/system_settings_monitor.py`, `app/system_settings_vlan.py` and `app/system_settings_hardware.py` (`load_system_settings_page`, `build_system_settings_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_system_settings` |
| Read or change the interface lines no other page sends (link and media, power saving, logging and LLDP, switchport, VLAN mapping, layer 2 tunnelling, spanning tree per bridge domain, IPv6 first-hop security, multicast VLAN registration, LACP and port-channel, IPv4, IGMP, IPv6, MLD and neighbour discovery) for Ethernet ports, port-channels, sub-interfaces, mgmt0, port profiles, VLAN interfaces, loopbacks, tunnels, the NVE interface and the interface types of other Nexus hardware (vethernet, vfc, fc, Tunnel-te, pseudowire) | `app/interface_settings.py` with `app/interface_settings_link.py`, `app/interface_settings_layer2.py`, `app/interface_settings_ip.py` and `app/interface_settings_virtual.py` (`load_interface_settings_page`, `build_interface_settings_change`), on the same parts as the protocol pages (`app/protocols.py`, scopes with `pick` set); command from `NxapiClient.configure_interface_settings` |
| Read the TWAMP server (its state, port and idle time, the responder line) or change it | `app/twamp.py` (`load_twamp_page`, `build_twamp_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_twamp` |
| Read RMON (events, alarms, high-capacity alarms) or make and delete them | `app/rmon.py` (`load_rmon_page`, `build_rmon_change`), on the same parts as the protocol pages; command from `NxapiClient.configure_rmon` |
| Read flow analytics (the exporters, records, monitors, profiles, filters and events, the system settings) or change them | `app/analytics.py` (`load_analytics_page`, `build_analytics_change`), on the same parts as the protocol pages; command from `NxapiClient.configure_analytics` |
| Read the switch's mode, how maintenance mode behaves, the profiles and the snapshots, change the settings, take, delete and compare snapshots (never enter maintenance mode) | `app/maintenance.py` (`load_maintenance_page`, `build_maintenance_change`), on the same parts as the protocol pages; command from `NxapiClient.configure_maintenance` |
| Read the SSH host key, key pairs, trustpoints and certificates, or change them as an NXray admin: a new SSH host key (SSH off and on around it), make or delete a key pair or trustpoint, a trustpoint's key pair, enrolment, revocation check and OCSP server, import a PKCS#12 file, delete its certificates and revocation list, paste a CA certificate (over SSH), the certificate lookups and requests, the trust pool and certificate maps | `app/pki.py` (`load_pki_page`, `build_pki_change`, `check_ca_certificates`), on the same parts as the protocol pages; command from `NxapiClient.configure_pki`; the paste from `switch_ssh.authenticate_ca` |
| Read the files on bootflash, or (stored admin login, NXray admin) copy one to or from the switch with SCP, or delete one (never the image in use) | `app/switch_files.py` (`load_files_page`, `check_delete`, `check_upload`, `upload_work`); `NxapiClient.list_files`, `NxapiClient.delete_file`; copies through `switch_ssh.Session` |
| Read the running and boot images and the last install, or (stored admin login, NXray admin) check an image's checksum, run the compatibility check and install it | `app/switch_files.py` (`load_software_page`, `checksum_work`, `impact_work`, `ready_to_install`, `install_work`), as background jobs (`app/switch_jobs.py`) |
| Collect `show tech-support` (stored admin login, NXray admin), keep it gzipped and download it | `app/switch_files.py` (`tech_work`, `tech_file`), as a background job (`app/switch_jobs.py`) |
| Read NXray running on the switch itself (installed with `switch/nxray-switch.sh`), or (stored admin login, NXray admin) start, stop, restart, update or remove it | `app/on_switch.py` (`read_on_switch`, `action_work`, `action_command`), as a background job (`app/switch_jobs.py`); the on-switch tool is `switch/nxray-switch.sh` |
| Run slow switch work after the page has answered, one job of each kind per switch | `app/switch_jobs.py` (`Jobs.start`, `Jobs.get`) |
| Read policy-based routing (route-maps, where they are applied, their counters) or change it: a route-map entry's ACL match, next hops or drop, a route-map's counters or deletion, an interface's IPv4 or IPv6 policy | `app/pbr.py` (`load_pbr_page`, `build_pbr_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_pbr` |
| Read ITD (device groups, nodes, services, counters) or change it: a device group's probe, a node's weight, standby or hot standby, a service's device group, ingress, virtual address, spreading and state, a service's counters | `app/itd.py` (`load_itd_page`, `build_itd_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_itd` |
| Read MPLS (the feature set, label range, interfaces with MPLS, bindings, segment routing and prefix SIDs, VPN VRFs, labels in use, the VPN Fabric licence) or change it: install and turn on MPLS, static MPLS, segment routing and Layer 3 VPNs, the label range, MPLS forwarding on an interface, a binding's swap, pop or backup next hop, the global block, a prefix SID, a VRF's route distinguisher and route-targets | `app/mpls.py` (`load_mpls_page`, `build_mpls_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_mpls` |
| Read NAT (the inside and outside interfaces, static and dynamic translations, pools, timeouts and limits, the translations, the pools in use, the counters, whether the switch has TCAM space for NAT) or change it: an interface's side, a static translation (an address or one TCP or UDP port, in a VRF, with a route), an address pool, a dynamic translation to a pool or to an interface's address, a timeout or limit, clearing the translations or counters | `app/nat.py` (`load_nat_page`, `build_nat_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_nat` |
| Read enhanced policy-based routing (the services with their end-points, reverse end-points and probes, the policies with their matches and service chains, where they are applied, each end-point's probe state, the counters) or change it: a service's probe, service interface and VRF, an end-point and its reverse end-point and probes, a policy's counting, a match and its spreading, a step of a chain, an interface's IPv4 or IPv6 policy (forward or reverse), clearing a policy's counters; a service or policy in use goes through an ePBR session | `app/epbr.py` (`load_epbr_page`, `build_epbr_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_epbr` |
| Read the tracked objects (each one's state, changes and the lists using it) or change them: make or delete an object that follows an interface, a route or an IP SLA entry, or a list of others, and set its wait, VRF, list members or thresholds | `app/track.py` (`load_track_page`, `build_track_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_track` |
| Read IGMP snooping (switch-wide and per VLAN, the queriers, router ports, static groups, report filters, the groups hosts joined, each VLAN's counters) or change it: snooping on or off, report suppression, the general query proxy, group timeouts, event history and snooping in VXLAN VLANs for the whole switch; a VLAN's querier and its timers, version, fast leave, explicit tracking, report flooding, router ports, static groups and report filters; clearing a VLAN's learned groups, counters or tracked IGMPv3 hosts | `app/igmp_snooping.py` (`load_snooping_page`, `build_snooping_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_igmp_snooping` |
| Read non-blocking multicast (the defaults, flow policies, host policies, flows, defined flows, interface bandwidth, whether VXLAN or the TCAM rule it out) or change it: the mode and default flow settings (per NBM VRF too), flow policies and their groups, sender and receiver entries and defaults, flow definitions, external links | `app/nbm.py` (`load_nbm_page`, `build_nbm_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_nbm` |
| Read multicast over VXLAN (tenant routed multicast: the switch-wide lines, the layer 3 VNIs' groups, the VRFs' MVPN settings, BGP's overlay families) or change it | `app/trm.py` (`load_trm_page`, `build_trm_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_trm`; the neighbors' `ipv4 mvpn` and `l2vpn evpn` families are on the BGP page (`app/protocols_bgp.py`) |
| Read Flex Links (the pairs, their state and preemption; on a Nexus 9200 the page says the switch does not do them) or change them: make or delete a pair, its preemption mode and delay, multicast fast convergence | `app/flexlink.py` (`load_flexlink_page`, `build_flexlink_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_flexlink` |
| Read VM Tracker (the vCenter connections and their state, the VMs on each port, the ports it is off on) or change it: fabric auto-configuration, a connection's address, login (the password never shown back), connect, extension key, timers, automatic VLANs and the VLANs allowed, VM Tracker on a port, syncing a connection now | `app/vmtracker.py` (`load_vmtracker_page`, `build_vmtracker_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_vmtracker` |
| Read Edge Virtual Bridging (the VDP role, address, timers and counters, the hosts and VSIs servers announced) or change it: the VDP address, the answer wait and keep-alive, batch answers | `app/evb.py` (`load_evb_page`, `build_evb_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_evb` |
| Read VXLAN tunnel encryption (the key chains and keys, the switch-wide settings, policies, peers, encrypted links, the sessions; on a switch other than a Nexus 9300-FX2 the page says it does not do it) or change it: a key chain, a key's string (never shown back), algorithm and send lifetime, the source loopback, encrypted traffic only, the integrity check, a policy's cipher, replay window and rekey time, a peer's key chain and policy or certificates, encryption on a link | `app/tunnel_encryption.py` (`load_tunnel_encryption_page`, `build_tunnel_encryption_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_tunnel_encryption` |
| Run VXLAN OAM's ping, traceroute and pathtrace (to an address in a VNI or VRF, a host found by its traffic, or a MAC address, with their options) and show what the switch printed; read NGOAM (the profiles and flows, the switch-wide settings, loop detection, the tools' counters) or change it: the OAM access list, the authentication key (never shown back), the cross connect heartbeat, a profile's and flow's lines, loop detection and its probe and bring-up, clearing the counters | `app/ngoam.py` (`load_ngoam_page`, `build_ngoam_change`, `tool_wait`), on the same parts as the protocol pages (`app/protocols.py`); command (and a tool's printed answer) from `NxapiClient.configure_ngoam` |
| Turn a command a scheduler job or an EEM applet runs into its lines, from the fixed menu (never typed) | `app/command_menu.py` (`menu_lines`) |
| Read control-plane policing (the CoPP policy, its classes, rate limits and counters) or change it: control-plane class-maps and policy-maps with their classes and rate limits, the policy applied to the control plane and its scale factor | `app/copp.py` (`load_copp_page`, `build_copp_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_copp` |
| Read monitor sessions (SPAN and ERSPAN source) or change them: a local or ERSPAN session's sources, filters, destination, tunnel settings, ERSPAN header type and marker packets, and state, a destination port, the ERSPAN source address and time-stamp precision | `app/monitor.py` (`load_monitor_page`, `build_monitor_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_monitor` |
| Read QoS (class-maps, policy-maps of the three types, what is applied to each port and the system, the queue counters) or change it: a class-map's matches, a policy-map and its classes, a port's incoming policy, the queuing and network-qos policies and what is applied to the system | `app/qos.py` (`load_qos_page`, `build_qos_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_qos` |
| Read VXLAN and EVPN (NVE interface, peers, VNIs) or change it: the NVE interface and its member VNIs, a VLAN's VNI, the EVPN settings of a VNI, a VRF's VNI and route-targets | `app/vxlan.py` (`load_vxlan_page`, `build_vxlan_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_vxlan` |
| Read spanning tree (trees, ports, the MST region) or change it for the whole switch, a VLAN, the MST region or a port | `app/spanning_tree.py` (`load_spanning_tree_page`, `build_stp_change`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_spanning_tree` |
| Read or change the switch's hostname, banner, clock and NTP, DNS, logging or SNMP settings, or read its log | `app/switch_admin.py` (`load_switch_admin_page`, `build_admin_change`, `load_switch_log`, `parse_log`), on the same parts as the protocol pages (`app/protocols.py`); command from `NxapiClient.configure_switch_admin` |
| Read, make, change or apply IPv4, IPv6 and MAC ACLs, object groups and VLAN access maps, or size the TCAM regions | `app/acls.py` (`load_acls_page`, `build_acl_change`, `parse_acl_config`), on the same parts as the protocol pages; command from `NxapiClient.configure_acl` |
| Read or change DHCP snooping, the DHCP relay, ARP inspection or IP Source Guard | `app/dhcp_security.py` (`load_dhcp_page`, `build_dhcp_change`); command from `NxapiClient.configure_dhcp` |
| Restart the switch | `app/switch_ssh.py`, `reload_switch`, with the admin login the Config page asks for |
| Read or change a port's port security | `app/port_security.py` (`load_port_security_page`, `build_port_security_change`); command from `NxapiClient.configure_port_security` |
| Keep a backup of the switch's configuration, compare two configurations, or roll back | `app/config_tools.py` (`store_backup`, `config_diff`, `load_configs`); commands from `NxapiClient.create_checkpoint`, `delete_checkpoint`, `rollback_to_checkpoint` |
| Split a configuration's text into its top-level lines and the lines under them | `app/config_tools.py`, `config_sections` |
| Record a change in the activity log, or list the log | `dependencies.note_activity` from a route; `app/activity.py` (`record_activity`, `list_activity`) |
| Send an alert by e-mail, webhook or push (ntfy, Telegram, Pushover), notice a problem in a sample, or keep the alert settings | `app/alerts.py` (`AlertMonitor`, `dispatch`, `notify_change`, `deliver`, `send_test`); checked from `history.Sampler` |
| Read the switch's route table | `app/routing_protocols.py`, `load_overview` / `parse_routes` |
| Read, add or remove static routes | `app/routing.py` (`load_routing`, `plan_add_static_route`, `plan_remove_static_route`); command from `NxapiClient.set_static_route` |
| Read the VRFs, make or delete one, or move an interface into another | `app/routing.py` (`load_routing`, `plan_create_vrf`, `plan_delete_vrf`, `plan_interface_vrf`); commands from `NxapiClient.create_vrf`, `delete_vrf`, `set_interface_vrf` |
| List the switch's features, or turn one on or off | `app/features.py`, `load_features` and `Feature.refusal`; the command from `NxapiClient.set_feature` |
| Read or set a port's label (NXray only, never the switch) | `app/port_labels.py` |
| Record or draw history | `app/history.py` (`Sampler`, `system_charts`, `port_charts`, `vlan_charts`); the Live window's charts `app/live_history.py`; the Dashboard's traffic cards `app/dashboard_traffic.py`; the Dashboard's health tiles `app/dashboard_tiles.py`, `health_tiles`; its Needs attention box `app/dashboard_attention.py`, `needs_attention`; its temperature and power headroom bars `app/dashboard_headroom.py`; the SVG itself is `app/charts.py`, `line_chart` (`in_out_chart` for In above the line and Out below, `sparkline` for a tile's trend line) |
| Estimate a device's or a VLAN's traffic from the ports' | `app/traffic.py` (`device_traffic`, `port_device`, `vlan_traffic`); each VLAN's over time is stored by `history.build_rows` |
| Check for a newer image, or replace this container with it; on the switch, check GitHub's releases and have the install tool replace the package | `app/update.py`, `check_for_updates` / `apply_update`, `apply_switch_update` |
| Rank NXray versions, or pick between the `:beta` and `:latest` tags | `app/update.py`, `parse_version` / `pick_target` |

---

## `app/config.py` — settings

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `env_bool` | `(name: str, default: bool = False) -> bool` | A true/false environment setting (true/yes/on/1, false/no/off/0); raises `ConfigError` for any other word | `load_settings`, `healthcheck.https_enabled` | v0.1.0 |
| `load_settings` | `() -> Settings` | Reads and validates the environment; raises `ConfigError` with the fix | `main.create_app` | v0.1.0 |

`Settings` is a frozen dataclass; `ConfigError` means the app must not start.

## `app/db.py` — SQLite

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `connect` | `(db_path: Path) -> Connection` | Opens a connection with WAL and foreign keys on; creates a new file mode 600 | `db.open_db` | v0.1.0 |
| `current_version` | `(conn) -> int` | The applied schema version, 0 for a new file | `db.migrate` | v0.1.0 |
| `init_db` | `(db_path: Path) -> int` | Creates or upgrades the database, returns its version | `main.lifespan` | v0.1.0 |
| `migrate` | `(conn) -> int` | Applies pending migrations in order | `db.init_db` | v0.1.0 |
| `open_db` | `(db_path: Path) -> Iterator[Connection]` | Context manager: one connection per unit of work, always closed | routes, `security.current_user`, `main.lifespan` | v0.1.0 |
| `restrict_files` | `(db_path: Path) -> None` | Sets the database and its `-wal`/`-shm` files to mode 600 (owner only); skips a file it does not own | `db.init_db` | v0.3.0 |

Migrations are append-only. Editing an applied one leaves existing databases
behind.

## `app/security.py` — authentication

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `clear_login_failures` | `(conn, ip: str) -> None` | Forgets an address's failures after success | `routes/auth.login_submit` | v0.1.0 |
| `client_ip` | `(request) -> str` | The peer address login throttling counts against | `routes/auth.login_submit` | v0.1.0 |
| `create_session` | `(conn, username: str, session_hours: int) -> str` | Records a session, returns its id | `routes/auth.login_submit` | v0.1.0 |
| `csrf_token` | `(request) -> str` | This session's anti-forgery token, derived from the session id and the switch the page is for (`switch_choice.selected_switch_id`), so a form shown for one switch is refused once another is picked | routes rendering forms | v0.1.0 |
| `csrf_valid` | `(request, token: str) -> bool` | True when a form carries this session's token for the switch this request is for | `dependencies.require_csrf` | v0.1.0 |
| `csrf_valid_any_switch` | `(request, token, switch_ids) -> bool` | True when the token is this session's for any of those switches or none; only for forms that change no switch (the switch picker, the theme and menu buttons) | `routes/switch_page.switches_select`, `routes/preferences.preferences` | v0.1.0 |
| `current_user` | `(request, *, touch=True) -> str \| None` | Resolves the cookie to a username and slides the expiry (not with `touch=False`) | `dependencies.login_required`, `routes/auth.login_form` | v0.1.0 |
| `destroy_session` | `(conn, session_id: str) -> None` | Deletes a session immediately | `routes/auth.logout`, `security.get_session_user` | v0.1.0 |
| `destroy_user_sessions` | `(conn, username, *, keep=None) -> int` | Signs an account out everywhere except one session | `users.set_password`, `users.set_disabled` | v0.1.0 |
| `get_session_user` | `(conn, session_id: str, max_hours: int \| None = None) -> str \| None` | Username for a live session; ends one that expired or whose account is gone or disabled; raises `SessionTooOld` (after ending it) when it is older than `max_hours` | `security.current_user` | v0.1.0 |
| `hash_password` | `(plain: str) -> str` | Argon2id hash for storage | `hashpw.main`, `users.create_user`, `users.set_password` | v0.1.0 |
| `is_rate_limited` | `(conn, ip, max_attempts, window_minutes) -> bool` | True when an address has failed too often | `routes/auth.login_submit` | v0.1.0 |
| `pending_matches` | `(mark: str, password_hash: str) -> bool` | True when a pending-2FA cookie belongs to this password hash | `routes/auth` | v0.1.0 |
| `purge_expired_sessions` | `(conn) -> int` | Deletes expired sessions | `main.lifespan` | v0.1.0 |
| `purge_old_login_attempts` | `(conn, window_minutes: int) -> int` | Drops attempts older than the window | `main.lifespan` | v0.1.0 |
| `read_pending_2fa` | `(cookie_value: str, secret_key: str) -> tuple[str, str] \| None` | Name and password mark from a pending-2FA cookie; None if forged or older than 5 minutes | `routes/auth` | v0.1.0 |
| `record_login_failure` | `(conn, ip: str) -> None` | Records a failed login | `routes/auth.login_submit` | v0.1.0 |
| `session_id_from_request` | `(request) -> str \| None` | The session id in the signed cookie | `security.csrf_token`, `security.csrf_valid` | v0.1.0 |
| `sign_pending_2fa` | `(username, password_hash, secret_key) -> str` | The short-lived cookie between the password and code steps of a two-factor sign-in | `routes/auth.login_submit` | v0.1.0 |
| `sign_session_id` | `(session_id: str, secret_key: str) -> str` | Wraps a session id in a signed cookie value | `routes/auth` | v0.1.0 |
| `touch_session` | `(conn, session_id: str, session_hours: int) -> None` | Slides the expiry forward on use | `security.current_user` | v0.1.0 |
| `unsign_session_id` | `(cookie_value: str, secret_key: str) -> str \| None` | Recovers an id, None if forged | `security.current_user`, `routes/auth.logout` | v0.1.0 |
| `verify_password` | `(plain: str, stored_hash: str) -> bool` | Checks a password against its hash | `users.authenticate`, `routes/users.account_password` | v0.1.0 |

`SESSION_COOKIE` is the cookie name (`PENDING_2FA_COOKIE`, valid `PENDING_2FA_MINUTES`, the one between the two sign-in steps); `DUMMY_HASH` is what `users.authenticate`
checks a password against when there is no such account. Sessions are stored server-side so logout
really invalidates rather than merely asking the browser to forget.

## `app/dependencies.py` — shared route plumbing

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `add_security_headers` | `(request, call_next) -> Response` | HTTP middleware adding `SECURITY_HEADERS` to every response | `main.create_app` | v0.1.0 |
| `admin_required` | `(request) -> str` | FastAPI dependency for the Switch, Users, Config and Activity pages; raises `Forbidden` for other roles | `routes/switch_page`, `routes/users`, `routes/config_page`, `routes/activity` | v0.1.0 |
| `current_account` | `(request) -> User \| None` | The signed-in account, looked up once per request | the role guards, `current_role`, `routes/users` | v0.1.0 |
| `current_role` | `(request) -> str \| None` | The signed-in account's role; a template global so pages hide buttons the role can't use | templates, `main.create_app` | v0.1.0 |
| `may_change` | `(request) -> bool` | True when the signed-in account may change the switch (`User.can_change`: operator or admin); a page adds its own `*_changes_enabled` flag | `routes/routing`, `routes/protocols`, `routes/port_channels`, `routes/neighbors`, `routes/live`, `routes/traffic` | v0.2.1 |
| `request_target` | `(request) -> str` | The request's path plus query string, kept in `?next=` across sign-in | `dependencies.login_required`, `dependencies.live_login_required` | v0.2.1 |
| `login_required` | `(request) -> str` | FastAPI dependency; sends anonymous callers to `/login` | every protected route | v0.1.0 |
| `share_switch_reads` | `(request, call_next) -> Response` | HTTP middleware: a whole-page refresh (`X-Requested-With: nxray-live` on a page `refreshes_whole_page` names) reads the switch through the live cache, so many open pages cost one read per interval; any other request reads the switch itself | `main.create_app` | v0.2.0 |
| `reuse_page_reads` | `(request, call_next) -> Response` | HTTP middleware: a page a person opens reads the switch through the recent answers (`page_reads.PageReads`), so moving between pages does not ask for the same things again; a request that is not a GET, and a browser reload, forget them all; pages refreshing themselves are left alone | `main.create_app` | v0.3.0 |
| `reload_asked` | `(request) -> bool` | True when the browser reloaded the page (`Cache-Control: max-age=0` or `no-cache`) | `dependencies.reuse_page_reads` | v0.3.0 |
| `update_badge` | `(request) -> str` | The top bar's update badge words (`v0.5.0 available`) for an admin when the check found a newer NXray, else empty; a template global | `base.html` | v0.5.0 |
| `read_age` | `(request) -> float \| None` | Seconds since the oldest switch answer the page shows was read (`PageReads.reader`'s `ages`), or `None` when it read nothing; a template global | `base.html` | v0.5.0 |
| `live_login_required` | `(request) -> str` | Like `login_required` for self-refreshing figures: does not slide the session | `routes/live` | v0.2.0 |
| `token_account` | `(request) -> User` | FastAPI dependency for the read-only API routes: the account whose API token (`Authorization: Bearer`) the request carries; 401 for none, an unknown one or a disabled account | `routes/api` | v0.5.0 |
| `note_activity` | `(request, username, area, what, switch="") -> None` | Records one change in the activity log after it worked (`activity.record_activity`), and sends it as an alert when the Alerts page asks for changes (`alerts.notify_change`) | every route that changes something | v0.1.0 |
| `operator_required` | `(request) -> str` | FastAPI dependency for forms that change the switch (port, VLAN, Save config); operator or admin | `routes/ports`, `routes/vlans`, `switch_save` | v0.1.0 |
| `paused_message` | `(seconds: int) -> str` | What the pages say while NXray leaves the switch alone after a role change | `stored_switch`, Switch page | v0.1.0 |
| `redirect` | `(url: str, status_code: int = 303) -> RedirectResponse` | Redirect, defaulting to see-other | `routes/auth` | v0.1.0 |
| `selected_connection` | `(request) -> SwitchConnection \| None` | The switch this request is for, without its login | `routes/alerts` | v0.1.0 |
| `stored_switch` | `(request) -> tuple[SwitchConnection \| None, SwitchTarget \| None, str \| None]` | The switch this request is for (`switch_choice.selected_switch_id`), its decrypted login, or why it can't be used (key changed, waiting after a role change) | dashboard, ports routes, Save config | v0.1.0 |
| `switch_picker` | `(request) -> tuple[list[SwitchConnection], int \| None]` | Every switch and the one this page is for; a template global for the top bar's picker | `base.html` | v0.1.0 |
| `role_behind` | `(request) -> list[tuple[SwitchConnection, str]]` | Switches whose NXray role lacks rules this version can use, with the missing kinds of change in words; admins only, empty on the Switch page; a template global for the banner | `base.html` | v0.2.0 |
| `broad_behind` | `(request) -> list[SwitchConnection]` | Switches whose broad role was written before its EEM denies (`SwitchConnection.broad_role_behind`); admins only, empty on the Switch page; a template global for the banner | `base.html` | v0.2.1 |
| `require_csrf` | `(request, token: str) -> None` | Raises `CsrfFailed` (a 403 page) unless the form carries the session's token | every state-changing POST | v0.1.0 |
| `safe_next` | `(target: str) -> str` | A `?next=` destination on this site only, else `/` | `routes/auth` | v0.1.0 |

`templates` is the shared Jinja environment (its global `form_token` is
`security.csrf_token`, for the top bar's own form); `RedirectToLogin` is the
exception `login_required` raises, `Forbidden` the one the role guards raise
(a 403 page naming the role needed) and `CsrfFailed` the one `require_csrf`
raises, all handled in `main.create_app`.

## `app/nxapi.py` — the NX-API client

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `breakout_numbers` | `(name: str) -> tuple[int, int]` | Module and port of a port or split port: Ethernet1/50/2 gives (1, 50) | `NxapiClient.breakout_port`, `join_port` | v0.1.0 |
| `build_payload` | `(commands: list[str], method="cli") -> list[dict]` | The JSON-RPC request body for running commands in order; `method="cli_ascii"` asks for the printed text instead | `NxapiClient._send`, `show_text` | v0.1.0 |
| `check_switch_password` | `(password: str) -> str` | A password NXray may send to the switch: 8 to 64 letters and digits; the message never repeats it | `NxapiClient.create_person_account`, `set_person_password`, `switch_accounts.check_switch_side_password` | v0.2.0 |
| `error_message` | `(error) -> str` | The most specific message in a JSON-RPC error | `nxapi.parse_response` | v0.1.0 |
| `is_valid_host` | `(value: str) -> bool` | True for a bare hostname or IP, nothing attached | `routes/switch_page` (setup, address, repair) | v0.1.0 |
| `format_vlan_list` | `(vlans: Iterable[int]) -> str` | `[1, 10, 11, 12]` -> `1,10-12`, as the switch writes it; `[]` -> `none` | `NxapiClient.configure_port_vlans`, `vlans` | v0.1.0 |
| `parse_response` | `(payload, commands, labels=None, allow_text=False) -> list[dict]` | One body per command, in request order; raises on errors; `labels` keep passwords out of messages | `NxapiClient._send` | v0.1.0 |
| `parse_vlan_list` | `(text: str) -> list[int]` | A typed VLAN list (`10,20-30`, `all`, `none`) as numbers; refuses anything else | `vlans` | v0.1.0 |
| `validate_channel_number` | `(value: int \| str) -> int` | A port-channel number 1-4096, else `ValueError` | port-channel client methods, `port_channels` | v0.1.0 |
| `validate_account_name` | `(name: str) -> str` | Refuses a switch account name NXray would not use (format, reserved names) | `NxapiClient.create_user`, `give_role`, `delete_user`, `switch_setup.run_setup`, `switch_repair.run_repair`, `port_changes.role_lines` | v0.1.0 |
| `validate_device_mac` | `(text: str) -> str` | One device's MAC address in any common form, written as the switch writes it (`0200.0000.0001`); refuses multicast, broadcast and all-zero | `NxapiClient.add_static_mac`, `remove_static_mac`, `clear_learned_macs`, `neighbor_changes` | v0.1.0 |
| `validate_description` | `(text: str) -> str` | A port description as the switch stores it; refuses non-ASCII, `?`, `;`, over 254 characters | `NxapiClient.configure_port`, `routes/ports.port_change` | v0.1.0 |
| `validate_mac_aging` | `(value: int \| str) -> int` | A MAC address aging time: 0 (never forget) or 120 to 918000 seconds in steps of 5, as the switch takes it | `NxapiClient.set_mac_aging`, `neighbor_changes.plan_mac_aging` | v0.1.0 |
| `validate_port_name` | `(name: str) -> str` | Refuses anything but a front-panel Ethernet port name | `NxapiClient.configure_port`, `port_changes` | v0.1.0 |
| `validate_lacp_priority` | `(value: int \| str) -> int` | An LACP priority (the switch's or a port's) 1-65535, else `ValueError` | `NxapiClient.set_port_lacp`, `set_lacp_system_priority`, `port_channels` | v0.1.0 |
| `validate_min_links` | `(value: int \| str) -> int` | A port-channel's LACP minimum links 1-32, else `ValueError` | `NxapiClient.configure_port_channel`, `port_channels.plan_channel_settings` | v0.1.0 |
| `address_line` | `(address: str, secondary: bool = False) -> str` | The interface line that puts an address on (`ip address A [secondary]`, `ipv6 address A`); its `no` form takes it off | `NxapiClient.configure_vlan_interface`, `set_interface_addresses`, `configure_port_settings` | v0.1.0 |
| `validate_interface_address` | `(text: str) -> str` | An IPv4 or IPv6 address with its prefix, checked by `validate_ip_interface` or `validate_ipv6_interface` | `address_line`, `routing` | v0.1.0 |
| `validate_ipv6_interface` | `(text: str) -> str` | An IPv6 address with its prefix (`2001:db8::1/64`), written short; refuses link-local (the switch makes its own), multicast, loopback and unspecified | `validate_interface_address`, `routing` | v0.1.0 |
| `validate_routed_interface` | `(name: str) -> str` | A name an address can go on: `Vlan1`-`Vlan4094`, a front port or a port-channel; never mgmt0 | `NxapiClient.set_interface_addresses`, `routing` | v0.1.0 |
| `validate_ip_interface` | `(text: str) -> str` | An IPv4 address with its prefix length a port can have (`192.0.2.1/24`); refuses the network and broadcast address | `NxapiClient.configure_port_settings`, `port_settings.plan_port_settings` | v0.1.0 |
| `validate_show_command` | `(command: str) -> str` | Refuses anything but a single `show` command | `NxapiClient.show` | v0.1.0 |
| `validate_checkpoint_name` | `(name: str) -> str` | Refuses any checkpoint name but NXray's own, `nxray-<number>` | `NxapiClient.create_checkpoint`, `delete_checkpoint`, `rollback_to_checkpoint` | v0.1.0 |
| `sflow_data_source` | `(name) -> str` | `Ethernet1/5` -> `ethernet 1/5` and `port-channel41` -> `port-channel 41`, as `sflow data-source interface` takes them | `NxapiClient.configure_sflow` | v0.2.0 |
| `validate_sflow_address` | `(text) -> str` | An IPv4 address for sFlow's collector or agent; refuses 0.0.0.0, broadcast, multicast and loopback | `NxapiClient.configure_sflow`, `sflow_switch.plan_sflow` | v0.2.0 |
| `validate_sflow_vrf` | `(name) -> str` | The VRF the switch reaches the collector in: `default`, `management` or a VRF name | `NxapiClient.configure_sflow`, `sflow_switch.plan_sflow` | v0.2.0 |
| `validate_storm_level` | `(value) -> str` | A storm-control level 0-100 with up to two decimals, written as the switch writes it (`10.00`) | `NxapiClient.configure_port_settings`, `port_settings` | v0.1.0 |
| `validate_vlan_id` | `(value: int \| str) -> int` | A VLAN number 1-4094, else `ValueError` | VLAN client methods, `vlans`, `routes/vlans` | v0.1.0 |
| `validate_vlan_name` | `(name: str) -> str` | A VLAN name the switch stores: 1-32 letters, digits, `.`, `-`, `_` | `NxapiClient.configure_vlan`, `routes/vlans` | v0.1.0 |
| `validate_next_hop` | `(text: str) -> str` | A static route's next hop: one IPv4 or IPv6 address a router can have; never link-local IPv6, multicast, loopback or unspecified | `static_route_line`, `routing` | v0.1.0 |
| `validate_route_prefix` | `(text: str) -> str` | A static route's destination network with its prefix length (`0.0.0.0/0` allowed); refuses an address that is not the start of its network, naming the one meant | `static_route_line`, `routing` | v0.1.0 |
| `static_route_line` | `(prefix: str, next_hop: str) -> str` | `ip route P NH` or `ipv6 route P NH`, both of one family; its `no` form removes the route | `NxapiClient.set_static_route` | v0.1.0 |
| `validate_vrf_name` | `(name: str) -> str` | A VRF name NXray may create, delete or move interfaces into: 1-32 letters, digits, `-`, `_`; never `default`, `management` or `all` | VRF client methods, `routing` | v0.1.0 |

`NxapiClient(target).show(*commands)` runs show commands in one request.
The only configuration methods are `create_user(name, password, role)`
(letters-and-digits password, role `network-operator` only),
`give_role(name, role)` (role `nxray-ports` only), `delete_user(name)`
(those three for NXray's own account only), `create_person_account(name,
password, roles)`, `set_person_password(name, password)`,
`set_person_roles(name, add=, remove=)` and `remove_person_account(name)`
(a person's switch account; letters-and-digits password, roles from
`PERSON_ROLES` only; app/switch_accounts.py refuses NXray's own account and
reserved names before calling them),
`configure_port(name, description=, enabled=)` (one
port's description and on/off, nothing else), `configure_vlan(vlan_id,
name=None)` (create or rename), `delete_vlan(vlan_id)` (never VLAN 1),
`configure_port_vlans(name, mode=, access_vlan=, native_vlan=,
allowed_vlans=)` (one port's mode and VLANs), `configure_port_settings(name,
layer=, remove_ip=, ip_address=, speed=, mtu=, fec=, flow_receive=,
flow_send=, storm_levels=, storm_action=, old_storm_action=)` (one port's
settings, only the ones given), `breakout_port(name, mapping)` and
`join_port(name, mapping)` (split a 100G port into four, or join them;
`10g-4x` or `25g-4x` only), `set_load_interval(name, seconds)` (how long one
port averages its In and Out over: `load-interval counter 1 <seconds>` for one
of `LOAD_INTERVALS`, or `no load-interval counter 1` for None),
`configure_sflow(sampling_rate=, collector=, vrf=, collector_port=, agent=,
add_ports=, remove_ports=)` (where the switch sends its sFlow samples, how
often, and which front ports and port-channels it samples; only the values given; the collector
with its VRF), `set_feature(command, enabled)` (`feature X` or
`no feature X` for a name in `FEATURE_COMMANDS`; never `no feature nxapi` or
`no feature ssh`), `set_port_discovery(name, cdp=, lldp_transmit=,
lldp_receive=)` (CDP and LLDP on one port, only the ones given),
`set_mac_aging(seconds)`, `add_static_mac(mac, vlan, port)` and
`remove_static_mac(mac, vlan, port)` (on a front port, or `drop` when `port`
is None), `clear_learned_macs(port=, vlan=, mac=)` (everything, one port, one
VLAN or one address; not a configuration change), `join_port_channel(number,
ports, mode, fast_rate=, description=)` (ports into a port-channel, which the
switch creates when needed; `active`, `passive` or `on`), `leave_port_channel(port)`,
`delete_port_channel(number)`, `configure_port_channel(number, description=,
min_links=)`, `set_port_lacp(port, rate=, priority=)`,
`set_lacp_system_priority(priority)`, `configure_vlan_interface(vlan,
description=, mtu=, enabled=, remove=, add=, vrf=)` (make or change one VLAN
interface: its VRF first, addresses off, addresses on, description, MTU,
on/off last), `delete_vlan_interface(vlan)` (never VLAN 1),
`set_interface_addresses(name, remove=, add=)` (IPv4 and IPv6 addresses on a
VLAN interface or routed port), `create_vrf(name)`, `delete_vrf(name)`,
`set_interface_vrf(name, vrf, current=)` (`no vrf member` the old VRF, `vrf
member` the new one; the switch deletes the interface's addresses),
`set_static_route(vrf, prefix, next_hop, add=)` (one static route in default,
or inside `vrf context`; never management),
`configure_protocol(protocol, scope, setting, action, ident, values)` (one
change on a routing protocol page; the lines come from
`routing_protocols.build_protocol_change`),
`configure_spanning_tree(scope, setting, action, ident, values)` (one change on
the Spanning tree page; the lines come from `spanning_tree.build_stp_change`),
`configure_switch_admin(scope, setting, action, ident, values)` (one change on
the Switch admin page; the lines come from `switch_admin.build_admin_change`),
`configure_acl(...)`, `configure_port_security(...)` and `configure_dhcp(...)`
(the same for the ACLs, Port security and DHCP and ARP pages, from
`acls.build_acl_change`, `port_security.build_port_security_change` and
`dhcp_security.build_dhcp_change`), `create_checkpoint(name)` and
`delete_checkpoint(name)` (NXray's own `nxray-<n>` switch checkpoints),
`rollback_to_checkpoint(name)` (sent only with the switch admin login the
Config page asks for; NX-OS rolls back all or nothing),
`reset_ports(names)` (`default interface <name>` for one or more front
ports: back to how they came out of the box) and `reset_port_channel(number)`
(the same for a port-channel's own settings; its members keep their
channel-group membership)
and `save_config()`; each builds its commands from checked values.
`configure_tunnel_encryption(...)` and `configure_ngoam(...)` (the VXLAN tunnel
encryption and VXLAN OAM pages, from `tunnel_encryption.build_tunnel_encryption_change`
and `ngoam.build_ngoam_change`; for a ping, traceroute or pathtrace `configure_ngoam`
sends the one command as text and returns what the switch printed, waiting as long as
`ngoam.tool_wait` says).
`show_text(command)` runs one show command whose answer NX-API gives only as
printed text (`show running-config spanning-tree`, `show running-config`, `show
logging last <n>`, `show hardware access-list tcam region`, `show ip dhcp
snooping binding`, through the `cli_ascii` method).
`show_line(command, timeout)` is `show_text` for the Commands page: any show command the page built from the switch's list, never shared with another page's read, waiting up to `timeout` seconds.
`run_action(words, timeout, group="actions")` is the Commands page's action sender (the same for the debugging and troubleshooting commands with `group="troubleshoot"`): `terminal dont-ask` and then the command as two commands of one request, checked again against the switch's list for the group (only a whole listed form is sent), printed as the CLI prints it; needs the admin login.
`SwitchTarget` holds the address and login; its `repr` never shows the
password. Errors are `NxapiUnreachable`, `NxapiAuthError`, `NxapiCommandError`
and `NxapiProtocolError`, all subclasses of `NxapiError`. The switch's
self-signed certificate is accepted on purpose.

## `app/switch.py` — switch output to page data

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `fan_speed_percent` | `(zone_speed) -> int \| None` | Fan zone speed (`"0x80"`) as a percentage | `switch.parse_environment` | v0.1.0 |
| `health_problem_items` | `(dashboard: Dashboard) -> list[tuple[str, str]]` | Hot sensors and failed fans or power supplies as (kind, words), the kind one of `TEMPERATURE_PROBLEM`, `FAN_PROBLEM`, `POWER_PROBLEM` | `switch.health_problems`, `dashboard_attention.needs_attention` | v0.4.3 |
| `health_problems` | `(dashboard: Dashboard) -> list[str]` | Plain-words list of hot sensors and failed fans or power supplies (`health_problem_items` without the kinds) | tests | v0.1.0 |
| `load_dashboard` | `(client: NxapiClient) -> Dashboard` | Everything the dashboard shows, from one request | `switch_setup.load_dashboard_status` | v0.1.0 |
| `parse_environment` | `(body) -> Environment` | Temperatures, fans, power supplies from `show environment`, with the total drawn, the total output and the usable capacity in the power mode | `switch.load_dashboard` | v0.1.0 |
| `parse_port_summary` | `(body) -> PortSummary` | Ethernet port counts from `show interface brief` | `switch.load_dashboard` | v0.1.0 |
| `parse_resources` | `(body) -> Resources` | CPU and memory use from `show system resources` | `switch.load_dashboard` | v0.1.0 |
| `parse_version` | `(body) -> SystemInfo` | Hostname, model, NX-OS version, uptime from `show version` | `switch_setup`, `switch_repair` | v0.1.0 |
| `parse_identity` | `(hostname, inventory, module, uptime, reset) -> SystemInfo` | The same hostname, model, NX-OS version, uptime and last restart reason, from five quick commands instead of the 1.5 second `show version` | `switch.load_dashboard` | v0.3.0 |
| `uptime_words` | `(days, hours, minutes) -> str` | "3 days, 2 hours, 5 minutes" from an uptime's numbers | `switch.parse_version`, `switch.parse_identity` | v0.3.0 |
| `chassis_row` | `(inventory) -> dict` | The chassis row of `show inventory`: the one named "Chassis", else the first | `switch.chassis_description`, `switch.chassis_model` | v0.3.0 |
| `chassis_description` | `(inventory) -> str` | The chassis as the inventory words it ("Nexus9000 C92160YC-X chassis"); "" when it names none | `switch.parse_identity` | v0.3.0 |
| `chassis_model` | `(inventory) -> str` | The chassis description and product id together, what the pages that depend on the model look for a model name in | `ngoam.loop_refused`, `flexlink.model_note`, `tunnel_encryption.model_note` | v0.3.0 |
| `module_version` | `(module) -> str` | The NX-OS version the active module runs, from `show module` | `switch.parse_identity` | v0.3.0 |
| `last_reset_reason` | `(reset) -> str` | The newest restart reason, from `show system reset-reason` | `switch.parse_identity` | v0.3.0 |
| `last_reset_time` | `(reset) -> str` | When the newest restart happened by the switch's clock ("Sun Dec 6 06:16:55 2026"), from `show system reset-reason`; "" when it names none | `switch.parse_identity` | v0.4.3 |
| `rows` | `(body, table: str, row: str) -> list[dict]` | An NX-OS table's rows as a list, one row or many | every parser | v0.1.0 |
| `section` | `(body, key: str) -> dict` | A nested object of an NX-OS body, or `{}` | `switch.parse_environment` | v0.1.0 |
| `text` | `(value) -> str` | A value from NX-OS JSON as stripped text; `""` for missing or null | every parser | v0.2.1 |
| `int_or` | `(value, default=0) -> int` | A whole number from text such as `"10"`; `default` if it is not one (a sign is fine) | `vlans`, `ports` | v0.2.1 |
| `digits_int` | `(value) -> int \| None` | A whole number from text made only of digits; None for anything else, a sign included | `routing` | v0.2.1 |
| `duration_text` | `(value) -> str` | An ISO 8601 duration (`P7DT11H59M45S`) as `7d 11h 59m 45s`: zero parts left out, seconds may be fractional, anything else unchanged | `protocols_ospf`, `protocols_multicast` | v0.2.1 |
| `is_true` | `(value) -> bool` | True only for the word `true`, in any case | `protocols_igp`, `protocols_ospf` | v0.2.1 |
| `is_enabled` | `(value) -> bool` | True for `true`, `yes` or `enabled`, in any case | `protocols_bgp` | v0.2.1 |
| `row_vrf` | `(row, *keys) -> str` | The VRF a row names, from the first of `keys` that holds text; `default` if none | `protocols_bgp`, `protocols_multicast` | v0.2.1 |
| `to_int` | `(value) -> int \| None` | A number from NX-OS text such as `"650 W"` | every parser | v0.1.0 |

NX-OS JSON holds a one-row table as an object and only a several-row table as
a list; `rows` hides that.

## `app/ports.py` — the front-panel ports

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `human_bytes` | `(count: int) -> str` | `1536` -> `1.5 KB` (powers of 1024) | `bytes` template filter | v0.1.0 |
| `human_rate` | `(bits_per_second: int) -> str` | `12500000` -> `12.5 Mb/s` (powers of 1000) | `rate` template filter | v0.1.0 |
| `load_ports` | `(client: NxapiClient) -> list[Port]` | Every port, from one request of `PORTS_COMMANDS` | `routes/ports` | v0.1.0 |
| `parse_ports` | `(interface_body, status_body, transceiver_body) -> list[Port]` | Every Ethernet port in front-panel order, mgmt0 left out | `ports.load_ports` | v0.1.0 |
| `parse_transceivers` | `(body) -> dict[str, Transceiver]` | What is plugged into each port | `ports.parse_ports` | v0.1.0 |
| `port_sort_key` | `(name: str) -> tuple[int, ...]` | Sorts Ethernet1/2 before Ethernet1/10 | `ports.parse_ports` | v0.1.0 |

`Port.errors` adds up `ERROR_COUNTERS`; `COUNTER_LABELS` names the counters a
port's own page shows.

## `app/crypto.py` — secrets in the database

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `decrypt` | `(stored: str, secret_key: str) -> str` | Recovers a secret; raises `DecryptionError` for a changed key or tampering | `switch_connection.load_target` | v0.1.0 |
| `encrypt` | `(plaintext: str, secret_key: str) -> str` | AES-GCM with a key derived from the secret key | `switch_connection.save_connection`, `replace_login` | v0.1.0 |

## `app/switch_connection.py` — the stored switches

Each switch is a row named by its `id`; every function takes that id, so
none reads or changes "the" switch by default.

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `delete_connection` | `(conn, switch_id) -> bool` | Forgets a switch: its login, history, port labels, config backups, open problems, account links, sFlow traffic and dismissed Dashboard problems; the switch account stays | `routes/switch_page.switch_forget` | v0.1.0 |
| `find_by_address` | `(conn, host, port) -> int \| None` | The id of the switch stored at that address and NX-API port (host in any case) | `save_connection`, `routes/switch_page` (setup, address, repair) | v0.1.0 |
| `get_connection` | `(conn, switch_id) -> SwitchConnection \| None` | One stored switch without its password; None for no such switch (or `None`) | Switch page, dashboard | v0.1.0 |
| `list_connections` | `(conn) -> list[SwitchConnection]` | Every stored switch, in the order they were added | `history.Sampler`, the switch picker, Switch page | v0.1.0 |
| `load_target` | `(conn, switch_id, secret_key) -> SwitchTarget` | A switch's login, decrypted; `LookupError` / `DecryptionError` | Switch page test, dashboard | v0.1.0 |
| `record_test_result` | `(conn, switch_id, *, ok, message) -> None` | Remembers the last connection test | Switch page | v0.1.0 |
| `replace_login` | `(conn, switch_id, *, host, port, password, switch_hostname, secret_key) -> None` | Stores the new password Run setup again gave the account, and the address it worked at | `routes/switch_page.switch_repair` | v0.1.0 |
| `save_connection` | `(conn, *, host, port, username, password, switch_hostname, config_saved, secret_key) -> int` | Stores a new switch, password encrypted; its id. Refuses one at an address already stored | `routes/switch_page.switch_setup` | v0.1.0 |
| `set_address` | `(conn, switch_id, *, host, port, switch_hostname) -> None` | Stores a new switch address NXray's account already signed in at | `routes/switch_page.switch_address` | v0.1.0 |
| `set_switch_identity` | `(conn, connection, system: SystemInfo) -> None` | Stores the model and NX-OS version the switch just reported (for the strip at the top of every page); writes only when they changed | `routes/dashboard`, `routes/switch_page` (test, address) | v0.1.0 |
| `set_switch_hostname` | `(conn, switch_id, switch_hostname) -> None` | Stores the switch's new name after NXray renamed it on the Switch admin page | `routes/switch_admin` (the site's `after`) | v0.1.0 |
| `set_changes_enabled` | `(conn, switch_id, *, pause_seconds, role_version, vlan_interfaces=None, role_mode=None, nve=None) -> None` | Records that port changes are on with that role version, and whether its port list names the VLAN interfaces and the NVE interface (None keeps each), and the role mode (None keeps it; a broad role is stored with `BROAD_ROLE_VERSION`), and pauses switch calls; never shortens a running pause | `routes/switch_page.switch_enable_changes`, `switch_setup` | v0.1.0 |
| `set_changes_off` | `(conn, switch_id) -> None` | Records that port changes are off (role version 0) | `routes/switch_page.switch_repair` | v0.1.0 |
| `set_admin_login` | `(conn, switch_id, *, admin_user, admin_password, ssh_port, secret_key) -> None` | Keeps the switch admin login, encrypted, for the stored-login role mode | `routes/switch_page.switch_enable_changes`, `switch_setup` | v0.1.0 |
| `delete_admin_login` | `(conn, switch_id) -> None` | Forgets the stored admin login; a switch in the stored-login mode goes back to the limited mode | `routes/switch_page.switch_forget_admin_login`, `switch_enable_changes` | v0.1.0 |
| `stored_admin_login` | `(conn, switch_id, secret_key) -> (user, password, ssh_port) \| None` | The stored admin login, decrypted; None when none is stored, `DecryptionError` when the secret key changed | `routes/switch_page`, `role_upgrade.upgrade_stored_roles` | v0.1.0 |
| `set_config_saved` | `(conn, switch_id, saved: bool) -> None` | Records whether the switch config was saved after setup or Run setup again | `routes/switch_page.switch_setup`, `switch_repair` | v0.1.0 |
| `set_sflow_agent` | `(conn, switch_id, agent) -> None` | Remembers the sFlow agent address NXray set on a switch, so the collector knows its datagrams | `routes/traffic.traffic_sflow_setup` | v0.2.0 |
| `set_unsaved_changes` | `(conn, switch_id, unsaved: bool) -> None` | Remembers whether NXray changed the switch since the last Save config | `routes/ports`, `routes/vlans`, `routes/features`, `routes/neighbors`, `routes/port_channels`, `routes/switch_page.switch_save` | v0.1.0 |

`SwitchConnection.changes_enabled` and `paused_seconds()` say whether port
changes are on and how long NXray still waits before calling the switch;
`vlan_changes_enabled` says whether the role includes the VLAN rules
(`role_version` 2 or later), `settings_changes_enabled`,
`feature_changes_enabled`, `neighbor_changes_enabled`,
`channel_changes_enabled`, `layer3_changes_enabled`, `vrf_changes_enabled` and
`route_changes_enabled` the later rule sets (3, 4, 5, 6, 7, 8 and 9). `vlan_interface_changes_enabled` also needs
`role_vlan_interfaces`: the role's port list names the VLAN interfaces, which
the switch takes only while interface-vlan is on. `vxlan_changes_enabled` needs role
version 20 and `role_nve`: the port list names the NVE interface, which the switch is
expected to take only while the nve feature is on.

## `app/switch_choice.py` — which switch a browser is looking at

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `choose_switch` | `(request, switch_id) -> None` | Makes that switch the one for the rest of this request (after adding, forgetting or picking one) | `routes/switch_page` | v0.1.0 |
| `remember_switch` | `(request, response) -> Response` | Sets the `nxray_switch` cookie to the switch the request ended on (deletes it with none) | `routes/switch_page` | v0.1.0 |
| `resolve_switch_id` | `(conn, wanted) -> int \| None` | `wanted` when that switch exists, else the first one added; None with none | `selected_switch_id`, `routes/switch_page.switch_forget` | v0.1.0 |
| `selected_switch_id` | `(request) -> int \| None` | The switch this request is for, from the cookie; looked up once per request | `dependencies.stored_switch`, `security.csrf_token`, every route that stores something per switch | v0.1.0 |

`SWITCH_COOKIE` is the cookie's name.

## `app/preferences.py` — how a browser wants NXray to look

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `remember_preferences` | `(request, response, *, theme="", menu="", live="") -> Response` | Sets the `nxray_theme` / `nxray_menu` / `nxray_live` cookie for whichever value is known; ignores anything else | `routes/preferences.preferences` | v0.1.0 |
| `ui_preferences` | `(request) -> UiPreferences` | The theme (`system`, `light`, `dark`), menu width (`wide`, `narrow`) and refresh interval (`LIVE_CHOICES`, default `off`) this browser picked; the defaults for anything unknown | `base.html` (template global) | v0.1.0 |

## `app/display_time.py` — the time zone times are shown in

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `abbreviation` | `(moment) -> str` | The zone's short name at that moment (`UTC`, `EST`, `CEST`) | `local_time` | v0.4.0 |
| `clock_format` | `() -> str` | How a time of day is written: `24` or `12`; the `clock_format()` template global, read by the live "Read N seconds ago" time | templates, `settings_page` | v0.4.1 |
| `clock` | `(moment, pattern) -> str` | A Unix time written with a strftime pattern on the zone's clock | `local_time`, `charts.time_label` | v0.4.0 |
| `load_zone` | `(conn) -> str` | Takes the stored zone and clock format into use at start; a name this machine lacks falls back to UTC, a format it does not know to 24-hour | `main.lifespan` | v0.4.0 |
| `local_seconds` | `(moment) -> float` | A Unix time shifted so reading it as UTC gives the zone's clock | `clock`, `charts.time_ticks`, `charts.time_label` | v0.4.0 |
| `local_time` | `(at, *, seconds=True) -> str` | A stored time as the pages show it, `2026-11-01 14:30:05 EST` (`2026-11-01 2:30:05 PM EST` on a 12-hour clock); the `local_time` template filter | `dependencies` (the filter), `alerts.compose`, `settings_page` | v0.4.0 |
| `moment_of` | `(local) -> float` | The Unix time at which the zone's clock read `local` (the reverse of `local_seconds`) | `charts.time_ticks` | v0.4.0 |
| `offset_at` | `(moment) -> int` | Seconds the zone is ahead of UTC at that moment, summer time included | `local_seconds`, `moment_of` | v0.4.0 |
| `save_clock_format` | `(conn, value) -> None` | Stores the clock format (24 or 12) and uses it; `ValueError` for another value | `settings_page.settings_time_zone` | v0.4.1 |
| `save_zone` | `(conn, name) -> None` | Stores the choice and uses it; `ValueError` for an unknown name | `settings_page.settings_time_zone` | v0.4.0 |
| `set_clock_format` | `(value) -> None` | Writes times of day in 24 or 12 hours from now on; `ValueError` for another value | `save_clock_format`, `load_zone` | v0.4.1 |
| `set_zone` | `(name) -> None` | Uses a zone from now on; `ValueError` for an unknown name | `save_zone`, `load_zone` | v0.4.0 |
| `time_of_day` | `(moment, *, seconds=False) -> str` | The time of day on the zone's clock in the chosen format: `18:27` or `6:27 PM` | `local_time`, `charts.time_label` | v0.4.1 |
| `zone_choices` | `() -> list[str]` | The names for the pick list, UTC first | `settings_page` | v0.4.0 |
| `zone_name` | `() -> str` | The zone in use; the `time_zone_name()` template global, used in the notes under the graphs | `live`, templates, `settings_page` | v0.4.0 |

## `app/switch_setup.py` — creating NXray's account

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `account_names` | `(user_account_body) -> set[str]` | Lower-cased local account names from `show user-account` | `switch_setup.run_setup`, `switch_repair.run_repair` | v0.1.0 |
| `password_strong_enough` | `(password) -> bool` | True when NX-OS's password strength check takes it: upper, lower, digits, no runs like `aaa` or `abc` | `generate_password`, `switch_accounts.check_switch_side_password` | v0.2.0 |
| `check_connection` | `(target, transport=None) -> ConnectionStatus` | Signs in with NXray's account and reads `show version` | Switch page Test connection | v0.1.0 |
| `connection_error` | `(exc, target) -> str` | The message for a failed call with NXray's own account, password scrubbed | `check_connection`, `read_switch` | v0.1.0 |
| `describe_error` | `(exc, host, port, who) -> str` | Plain-words message for an NX-API failure, with the fix | `run_setup`, `connection_error` | v0.1.0 |
| `load_dashboard_status` | `(target, transport=None) -> tuple[ConnectionStatus, Dashboard \| None]` | The whole dashboard from one request, or why it failed | `routes/dashboard.dashboard` | v0.1.0 |
| `read_switch` | `(target, reader, transport=None) -> tuple[ConnectionStatus, T \| None]` | Runs `reader(client)` with NXray's account; result or the failure message | `load_dashboard_status`, `routes/ports` | v0.1.0 |
| `generate_password` | `() -> str` | 32 random letters and digits that pass NX-OS's strength check | `switch_setup.run_setup`, `switch_repair.run_repair` | v0.1.0 |
| `run_setup` | `(*, host, port, admin_user, admin_password, account_name, store, transport=None) -> SetupResult` | Creates the account, checks it signs in, stores it, saves the config; undoes the account if a later step fails | `routes/switch_page.switch_setup` | v0.1.0 |
| `redact_secrets` | `(text, *secrets_to_hide) -> str` | The text with every secret given replaced by `***`, for a page or a log | `run_setup`, `connection_error`, `switch_accounts.run_as_admin`, `switch_repair`, `port_changes`, `protocols`, `routes/protocols`, `routes/config_page` | v0.2.0 |
| `verify_account` | `(host, port, name, password, transport) -> None` | Signs in with a login NXray just set, retrying briefly; raises the `NxapiError` if it never works | `run_setup`, `switch_repair.run_repair` | v0.1.0 |

`SetupError` carries the message the page shows. The admin login lives only
inside `run_setup`.

## `app/switch_repair.py` — Run setup again

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `role_names` | `(role_body) -> set[str]` | Every role name in `show role` | `run_repair` | v0.1.0 |
| `run_repair` | `(*, host, port, admin_user, admin_password, account_name, port_changes, store, transport=None) -> RepairResult` | Gives NXray's account a new password (or makes it again under the same name), gives back the port-changes role if the switch still has it, checks the login, stores it, saves the config | `routes/switch_page.switch_repair` | v0.1.0 |

`RepairResult.port_role` is `ROLE_KEPT`, `ROLE_GIVEN`, `ROLE_MISSING` or
None (port changes were off); `pause_seconds` is non-zero only when an
existing account had to be given the role again. The admin login lives
only inside `run_repair`.

## `app/switch_ssh.py` — SSH, for lines NX-API refuses, long commands and file copies

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `open_paramiko_shell` | `(host, port, username, password, timeout) -> ParamikoShell` | Signs in over SSH with a password only (no local keys or agent) and opens the NX-OS command line | `run_config` (the default opener) | v0.1.0 |
| `refused` | `(output: str) -> str \| None` | The switch's complaint in a command's output, or None | `run_config` | v0.1.0 |
| `reload_switch` | `(*, host, port, username, password, timeout, opener=None) -> None` | Types `terminal dont-ask` and `reload`; the session dropping means the switch is restarting, a prompt coming back raises SshCommandError | `routes/config_page.config_reload` | v0.1.0 |
| `run_commands` | `(*, host, port, username, password, lines, timeout, opener=None) -> list[str]` | Types fixed commands outside configuration mode and returns their output | `port_changes.enable_port_changes` (saving over SSH) | v0.1.0 |
| `run_config` | `(*, host, port, username, password, lines, timeout, opener=None, then=()) -> list[str]` | Types checked lines between `configure terminal` and `end`, stopping at the first refusal, then the fixed `then` commands in the same session, returning their output | `port_changes.enable_port_changes` | v0.1.0 |
| `open_paramiko_session` | `(host, port, username, password, timeout) -> ParamikoSession` | Signs in like `open_paramiko_shell` for one long command (`stream`) or one SCP copy (`download`, `upload`) at a time | the switch file pages (the default session opener) | v0.2.1 |
| `authenticate_ca` | `(*, host, port, username, password, trustpoint, pem_lines, fingerprints, timeout, opener=None) -> None` | Types `crypto ca authenticate`, the PEM lines and `END OF INPUT`, then yes only when every fingerprint the switch shows is one of `fingerprints` (else no) | `routes/pki.pki_authenticate` | v0.2.1 |

Errors are `SshUnreachable`, `SshAuthError` and `SshCommandError`, all
subclasses of `SshError`. The switch's host key is accepted unchecked, as its
NX-API certificate is. Tests pass a pretend opener through
`app.state.ssh_opener`, and a pretend session opener through
`app.state.ssh_session_opener`.

## `app/switch_local.py` — the switch NXray runs on: its command line and files, with no SSH

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `is_this_switch` | `(host) -> bool` | Whether an address or name is this machine: a loopback address or one the kernel lists as its own (`/proc/net/fib_trie`) | `open_local_shell`, `open_local_session` | v0.4.0 |
| `check_admin_login` | `(host, port, username, password, *, timeout, transport=None) -> None` | Raises SshAuthError unless the login is a `network-admin` account on the switch's NX-API (`show user-account`), SshUnreachable when NX-API does not answer: the check the switch's SSH makes itself and the local command line does not | `routes/config_page.config_reload` | v0.4.0 |
| `open_local_shell` | `(host, port, username, password, timeout) -> Shell` | The NX-OS command line through a `vsh` process when `host` is this switch (no password asked: it runs as the switch's own admin user, so a typed login must go through `check_admin_login` first), else `open_paramiko_shell` | `main.create_app` (`app.state.ssh_opener`, only when `NXRAY_ON_SWITCH` is on) | v0.4.0 |
| `open_local_session` | `(host, port, username, password, timeout) -> Session` | One long command (`vsh -c`) and the copies to and from bootflash as file reads and writes when `host` is this switch, else `open_paramiko_session` | `main.create_app` (`app.state.ssh_session_opener`, only when `NXRAY_ON_SWITCH` is on) | v0.4.0 |

An NXray on the switch cannot sign in to the switch over SSH (the switch refuses a password
sign-in from itself), so it passes these openers instead; every caller of `switch_ssh` takes them
unchanged. The command line never asks for a password, so a page that asks for the admin login
checks it with `check_admin_login` first (the restart does).

## `app/port_changes.py` — turning on port changes

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `account_roles` | `(user_account_body, account_name) -> set[str]` | The roles `show user-account` lists for one account | `enable_port_changes`, `switch_repair.run_repair` | v0.1.0 |
| `enable_port_changes` | `(*, host, nxapi_port, ssh_port, admin_user, admin_password, account_name, role_version=0, vlan_interfaces_listed=False, nve_listed=False, mode="limited", previous_mode=None, transport=None, ssh_opener=None) -> EnableResult` | Creates the `nxray-ports` role over SSH in the role `mode` (limited, broad or stored; `previous_mode` is the one it has now), gives it to NXray's account, checks it took, saves the config; reads `show feature` and names the VLAN interfaces only while interface-vlan is on and the NVE interface only while nve is on; when the port list gains a line (`role_version` below 7, or the VLAN interfaces or the NVE interface for the first time) the check and save go over SSH, which does not depend on NX-API answering | `routes/switch_page.switch_enable_changes`, `switch_setup` | v0.1.0 |
| `front_ports` | `(interface_brief_body) -> list[str]` | Every front-panel Ethernet port name | `enable_port_changes` | v0.1.0 |
| `pause_seconds` | `(nxapi_body) -> int` | NX-API's idle timeout plus a minute: how long NXray waits for the switch to apply the role | `enable_port_changes`, `switch_repair.run_repair` | v0.1.0 |
| `missing_changes` | `(role_version: int) -> str` | The kinds of change a role of that version lacks, in words (`neighbor and port-channel changes`); `""` when none | `routes/switch_page` (button names, notices) | v0.1.0 |
| `role_lines` | `(ports, account_name, vlan_interfaces=True, mode="limited", previous_mode=None, nve=False) -> list[str]` | The configuration lines for the role and for giving it to the account, from checked values; a changed mode first removes every rule of the old one (`no rule N`); the VLAN interfaces' port-list line only with `vlan_interfaces` (the switch refuses it while interface-vlan is off), the NVE interface's only with `nve`; the broad role's port list also names every loopback (`LOOPBACK_PERMIT`), and a role leaving the broad mode has that line taken out | `enable_port_changes` | v0.1.0 |
| `rules_for_mode` | `(mode) -> tuple[str, ...]` | The role's command rules in a mode: the broad set, or the listed rules (shared by the limited and stored-login modes); `ValueError` for an unknown mode | `role_lines` | v0.1.0 |
| `check_role_mode` | `(mode) -> str` | `mode` when it is a role mode, else `ValueError` | `rules_for_mode` | v0.1.0 |

`ROLE_RULES` (ports), `VLAN_RULES`, `SETTINGS_RULES`, `FEATURE_RULES`,
`NEIGHBOR_RULES`, `CHANNEL_RULES`, `LAYER3_RULES`, `VRF_RULES`, `ROUTE_RULES`,
`PROTOCOL_RULES`, `STP_RULES`, `ADMIN_RULES`, `SECURITY_RULES`, `LAYER2_RULES` and
`TRAFFIC_RULES` are the role's only rules, and its port list names the front ports one by one plus every
port-channel (`CHANNEL_PERMIT`) and every VLAN interface
(`VLAN_INTERFACE_PERMIT`); `ROLE_NAME` is `nxray-ports`, shared by every NXray
install on a switch. `ROLE_VERSION` counts the rule sets (1 ports, 2 ports and
VLANs, 3 also port settings, 4 also features, 5 also CDP and LLDP per port and
the MAC address table, 6 also port-channels and LACP, 7 also VLAN interfaces
and IPv4 and IPv6 addresses, with `VLAN_INTERFACE_PERMIT` in the port list, 8
also VRFs, 9 also static routes, 10 also routing protocols, 11 also spanning
tree, 12 also switch admin and reading the running configuration, 13 also ACLs,
port security, reading the saved configuration and NXray's checkpoints, 14 also
DHCP snooping and relay, ARP inspection, IP Source Guard, MAC ACLs, object
groups, VLAN access maps and TCAM regions, 15 also how long the front ports
average their rates over, `TRAFFIC_RULES`; 21 also choosing the clock source, `CLOCK_SOURCE_RULES`; 22 also adding a DNS server inside a VRF, `CONTEXT_DNS_RULES`). `EnableResult.had_role`
is true when the account already had the role, so only its rules changed and
the switch applies them at once and there is no wait.

## `app/role_upgrade.py` — new role rules with the stored admin login

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `needs_upgrade` | `(connection) -> bool` | True when the switch is in the stored-login mode and its role lacks rules this version knows | `upgrade_stored_roles` | v0.1.0 |
| `upgrade_stored_roles` | `(settings, *, transport=None, ssh_opener=None, alert_transport=None) -> int` | Adds the new rules to the role of every such switch with the stored admin login, at start-up; logs a failure and never raises | `main.lifespan` | v0.1.0 |

## `app/features.py` — switch features

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `feature_anchor` | `(name: str) -> str` | The id of a feature's row on the Features page (`feature-lldp`), so a page that says a feature is off links straight to it | templates (`protocol.html`, `routing.html`, `port_channels.html`, `_devices.html`, `ports.html`, `_port_forms.html`, `features.html`) | v0.3.0 |
| `feature_states` | `(body) -> dict[str, bool]` | Every feature name in `show feature` and whether any instance of it is on | `parse_features` | v0.1.0 |
| `lacp_channels` | `(channel_body) -> list[str]` | Port-channels running LACP, with their ports, from `show port-channel summary` | `parse_features` | v0.1.0 |
| `load_features` | `(client) -> FeatureView` | The Features page, from one request of `FEATURE_COMMANDS_TO_READ` | `routes/features` | v0.1.0 |
| `parse_features` | `(feature_body, channel_body, brief_body) -> FeatureView` | Every feature with its command, group, description, state and what uses it; the NX-SDK app slots as one line | `load_features` | v0.1.0 |
| `vlan_interfaces` | `(brief_body) -> list[str]` | VLAN interfaces (`Vlan10`) in `show interface brief` | `parse_features` | v0.1.0 |

`CATALOG` maps the name `show feature` uses (`sshServer`) to the command
(`ssh`), a group and a description. `Feature.refusal(turn_on)` says why NXray
will not make a change: no feature command on this switch, NX-API or SSH
(`KEEP_ON`), or something still using it (`used_by`: LACP port-channels, VLAN
interfaces). `ON_WARNINGS` and `OFF_WARNING` go on the confirm page.

## `app/vlans.py` — VLANs

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `describe_port_vlans` | `(current, change) -> tuple[list[str], list[str]]` | A port's VLAN change in words, plus warnings (mode change, VLANs dropped, port moved) | `routes/ports.port_vlans_change` | v0.1.0 |
| `load_ports_with_vlans` | `(client) -> tuple[list[Port], VlanView]` | Everything a port's own page shows, from one request | `routes/ports` | v0.1.0 |
| `load_vlan_page` | `(client) -> VlanView` | Like `load_vlans`, plus which VLANs have a VLAN interface (`VlanView.interfaces`), in the same request | `routes/vlans` | v0.1.0 |
| `load_vlans` | `(client) -> VlanView` | The VLAN list and every port's VLAN settings, from one request | `routes/neighbors` | v0.1.0 |
| `parse_switchports` | `(body) -> dict[str, PortVlans]` | Each Ethernet port's mode, access, native and carried VLANs from `show interface switchport` | `load_vlans`, `load_ports_with_vlans` | v0.1.0 |
| `parse_vlans` | `(body) -> list[Vlan]` | Every VLAN from `show vlan brief`, lowest first | `load_vlans`, `load_ports_with_vlans` | v0.1.0 |
| `plan_port_vlans` | `(current, view, *, mode, access_vlan, native_vlan, allowed) -> PortVlanChange` | Checks a port's VLAN form against the switch (VLANs must exist), adds a trunk's native VLAN to the VLANs it carries (`PortVlanChange.native_added`), sets an access port's leftover trunk native and allowed VLANs back to the defaults (`trunk_reset`) and keeps only what changes | `routes/ports.port_vlans_change` | v0.1.0 |
| `vlan_grid` | `(view) -> tuple[list[str], list[tuple[Vlan, list[str]]]]` | The VLANs page's grid: the ports that carry VLANs (Ethernet in front-panel order, then port-channels) and each VLAN's mark on each | `routes/vlans` | v0.1.0 |
| `vlan_interface_ids` | `(brief_body) -> frozenset[int]` | The VLANs that have a VLAN interface, from `show interface brief` | `load_vlan_page` | v0.1.0 |
| `vlan_mark` | `(port, vlan_id) -> str` | How a port carries a VLAN: `U` untagged (access VLAN, or a trunk's native VLAN it carries), `T` tagged, `""` not at all | `vlan_grid` | v0.1.0 |

`PortVlans.uses(vlan_id)` says whether deleting a VLAN would cut a port off
(access VLAN, native VLAN, or a trunk naming it; a trunk carrying every VLAN
does not count); `VlanView.ports_using(vlan_id)` lists those ports.
`PortVlans.native_carried` is False for a trunk whose native VLAN is not
among the VLANs it carries, so the switch drops its untagged traffic.

## `app/port_settings.py` — port settings and breakout

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `describe_port_settings` | `(current, change, *, up) -> tuple[list[str], list[str]]` | A port's settings change in words, plus warnings (link drops, layer change, smaller MTU, shutdown action) | `routes/ports.port_settings_change` | v0.1.0 |
| `guess_breakout_map` | `(sibling_speeds: list[str]) -> str \| None` | The split four ports were made with (`10g-4x`, `25g-4x`) from their speed column, or None | `routes/ports` | v0.1.0 |
| `load_interval_label` | `(seconds: int) -> str` | `30` -> `30 seconds (the switch's default)`, `60` -> `1 minute`, `0` -> `unknown` | `plan_load_interval`, port page | v0.2.0 |
| `load_port_settings` | `(client, port, vlans) -> PortSettings` | One port's settings, from one request of `settings_commands` | `try_load_port_settings` | v0.1.0 |
| `parse_ip_addresses` | `(body) -> dict[str, tuple[str, str]]` | Each port's IPv4 address with prefix, and its VRF, from `show ip interface vrf all` | `parse_port_settings` | v0.1.0 |
| `parse_port_settings` | `(port, vlans, capabilities_body, flowcontrol_body, storm_body, ip_body, ipv6_body=None) -> PortSettings` | One port's speed, duplex, MTU, FEC, flow control, storm control, layer, addresses (main and extra IPv4, IPv6) and breakout | `load_port_settings` | v0.1.0 |
| `plan_breakout` | `(settings, action, mapping) -> BreakoutPlan` | Checks a split or join against the port, with its lines and warnings for the confirm page | `routes/ports.port_breakout` | v0.1.0 |
| `plan_load_interval` | `(name, current, choice) -> LoadIntervalPlan` | Checks a rate-average choice (one of `LOAD_INTERVALS`, or `default`) against what the port has; `empty` when it already has it, else the confirm page's line and a warning for a shorter average | `routes/ports.port_rate_interval_change` | v0.2.0 |
| `plan_port_settings` | `(current, form) -> SettingsChange` | Checks the settings form against the port (speeds it can run, MTU for its layer, FEC, levels) and keeps only what changes | `routes/ports.port_settings_change` | v0.1.0 |
| `settings_form` | `(current) -> dict[str, str]` | The settings form filled with what the switch reports now (empty storm level = no limit), as `plan_port_settings` takes it | `routes/ports.port_forms`, `port_bulk.plan_port` | v0.2.0 |
| `settings_commands` | `(name: str) -> tuple[str, ...]` | The per-port show commands a port's settings need | `load_port_settings` | v0.1.0 |
| `speed_label` | `(mbps: str) -> str` | `10000` -> `10 Gb/s`, `auto` -> `Auto` | `describe_port_settings`, port page | v0.1.0 |
| `speed_mbps` | `(text: str) -> str` | The switch's speed words as the `speed` command takes them: `10G` -> `10000` | `parse_port_settings`, `guess_breakout_map` | v0.1.0 |
| `try_load_port_settings` | `(client, port, vlans) -> PortSettings \| None` | Like `load_port_settings`, None when the switch refuses a command | `routes/ports` | v0.1.0 |

NXray's account may not read the running configuration, so the settings come
from show commands. While a port is up the switch reports the speed it runs
at, which may come from Auto; the form starts from that, so leaving it alone
sends nothing. A switched port's MTU is 1500 or 9216 (`system jumbomtu`).

## `app/logging_conf.py` — application logging

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `configure_logging` | `(level: str = "INFO") -> Logger` | Sends app logs to stdout | `main.lifespan` | v0.1.0 |

## `app/main.py` — application assembly

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `create_app` | `(settings: Settings \| None = None) -> FastAPI` | Builds and wires the app | module `__getattr__`, tests | v0.1.0 |
| `lifespan` | `(app: FastAPI)` | Migrates the database, creates the first account from nxray.env once, purges stale rows on start | `main.create_app` | v0.1.0 |

## `app/routes/` — HTTP endpoints

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `account_page` | `(request, username) -> Response` | `GET /account`, your name, role, password form and two-factor sign-in | router | v0.1.0 |
| `account_2fa_codes` | `(request, username, csrf, current_password) -> Response` | `POST /account/2fa/codes`: ten new backup codes, needs your password | router | v0.1.0 |
| `account_2fa_confirm` | `(request, username, csrf, code) -> Response` | `POST /account/2fa/confirm`: turns two-factor on once the app's code is right, shows the backup codes once | router | v0.1.0 |
| `account_2fa_off` | `(request, username, csrf, current_password) -> Response` | `POST /account/2fa/off`: turns your own two-factor off, needs your password | router | v0.1.0 |
| `account_2fa_setup` | `(request, username, csrf) -> Response` | `POST /account/2fa/setup`: a new key and its QR code; nothing changes until confirmed | router | v0.1.0 |
| `account_password` | `(request, username, csrf, current_password, new_password, confirm_password) -> Response` | `POST /account/password`: needs the current password (throttled like sign-in), signs out your other sessions | router | v0.1.0 |
| `account_token_create` | `(request, username, csrf, name, current_password) -> Response` | `POST /account/tokens/create`: needs the current password; makes an API token and shows it once | router | v0.5.0 |
| `account_token_revoke` | `(request, username, csrf, token_id) -> Response` | `POST /account/tokens/revoke`: deletes one of your own API tokens | router | v0.5.0 |
| `dashboard` | `(request, username, color="state") -> Response` | `GET /?color=state\|traffic`, the switch's health read live, with the strip of ports coloured by `color` | router | v0.1.0 |
| `dashboard_attention` | `(request, username, csrf, action, problem, back) -> Response` | `POST /dashboard/attention`: dismisses Needs attention lines (`action=dismiss`, one `problem` per line) or shows every dismissed one again (`action=show`) for the signed-in account and switch, then goes back to the Dashboard; any role | router | v0.4.3 |
| `change_refused` | `(exc, target) -> str` | The message for a port, VLAN or settings change the switch did not make; a port the role does not name points to Update the port list | `port_change`, `ports_bulk_change`, `port_vlans_change`, `port_settings_change`, `port_breakout`, `port_discovery_change`, `routes/vlans`, `routes/features`, `routes/neighbors` | v0.1.0 |
| `feature_set` | `(request, username, csrf, name, state, confirm) -> Response` | `POST /features/set`: asks to confirm, then turns one feature on or off; admin only; refuses what `Feature.refusal` names | router | v0.1.0 |
| `features_page` | `(request, username) -> Response` | `GET /features`: every switch feature by group with its state, read live; every role looks, admins change | router | v0.1.0 |
| `device_rows` | `(sends, receives, neighbors) -> list[DeviceRow]` | The Traffic page's busiest devices both ways, with each one's maker, IP addresses and port from the MAC and ARP tables | `routes/traffic._render` | v0.2.0 |
| `render_traffic_page` | `(request, username, *, error=None, notice=None) -> Response` | Reads the switch fresh and shows the Traffic page with a message | `routes/switch_page.switch_save` | v0.2.0 |
| `traffic_page` | `(request, username) -> Response` | `GET /traffic?range=&mac=`: traffic per VLAN and per device measured with sFlow, the collector's state and sFlow on the switch; every role looks | router | v0.2.0 |
| `traffic_sflow_off` | `(request, username, csrf, confirm) -> Response` | `POST /traffic/sflow-off`: asks to confirm, then turns the sflow feature off; needs traffic measuring changes | router | v0.2.0 |
| `traffic_sflow_setup` | `(request, username, csrf, collector, vrf, collector_port, agent, sampling_rate, scope, ports, confirm) -> Response` | `POST /traffic/sflow`: asks to confirm, then turns sflow on if needed and sends only what changes; stores the agent address; on an install on the switch also starts NXray listening on the port (no restart) and keeps it in the settings file; needs traffic measuring changes | router | v0.2.0 |
| `healthz` | `() -> dict[str, str]` | `GET /healthz`, unauthenticated liveness; answers `status` only, never the version | router, container healthcheck | v0.1.0 |
| `settings_certificate` | `(request, username, csrf, cert_file, key_file) -> Response` | `POST /settings/certificate`: checks and installs an uploaded certificate, admin only | router | v0.1.0 |
| `settings_page` | `(request, username) -> Response` | `GET /settings`, built-in HTTPS, its certificate and self-update, admin only | router | v0.1.0 |
| `settings_time_zone` | `(request, username, csrf, time_zone) -> Response` | `POST /settings/time-zone`: stores the time zone every page, graph and alert message shows times in | router | v0.4.0 |
| `settings_messages` | `(request, username, form) -> Response` | `POST /settings/messages`: turns the syslog and SNMP trap listeners on or off, moves their ports, sets the community and the kinds that alert; says so when a port cannot be opened | router | v0.5.0 |
| `settings_netbox` | `(request, username, form) -> Response` | `POST /settings/netbox`: keeps NetBox's address, API token, certificate check, the site and role for a device NXray makes and how often the sync runs; an empty address turns it off | router | v0.5.1 |
| `settings_netbox_test` | `(request, username, csrf) -> Response` | `POST /settings/netbox/test`: NetBox's version and one read with the saved address and token | router | v0.5.1 |
| `settings_netbox_sync` | `(request, username, csrf) -> Response` | `POST /settings/netbox/sync`: copies every switch into NetBox now and shows what each sync did | router | v0.5.1 |
| `settings_update_beta` | `(request, username, csrf, include_beta) -> Response` | `POST /settings/update/beta`: stores **Include beta versions** and checks again; refused while an update runs | router | v0.2.0 |
| `settings_update_apply` | `(request, username, csrf) -> Response` | `POST /settings/update/apply`: refuses unless an update is waiting and none is running, then starts it | router | v0.1.0 |
| `settings_update_check` | `(request, username, csrf) -> Response` | `POST /settings/update/check`: compares ghcr.io with this container now | router | v0.1.0 |
| `settings_update_dismiss` | `(request, username, csrf) -> Response` | `POST /settings/update/dismiss`: hides the last update result | router | v0.1.0 |
| `login_2fa_form` | `(request, next: str = "/") -> Response` | `GET /login/2fa`, the code step; back to `/login` without a recent password step | router | v0.1.0 |
| `login_2fa_submit` | `(request, code, next) -> Response` | `POST /login/2fa`: an app code (once) or a backup code, throttled like sign-in | router | v0.1.0 |
| `login_form` | `(request, next: str = "/") -> Response` | `GET /login` | router | v0.1.0 |
| `login_submit` | `(request, username, password, next) -> Response` | `POST /login`; for an account with two-factor, on to `/login/2fa` without a session | router | v0.1.0 |
| `logout` | `(request) -> Response` | `POST /logout` | router | v0.1.0 |
| `learned_macs_clear` | `(request, username, csrf, scope, port, vlan, mac, back, show, color, confirm) -> Response` | `POST /neighbors/clear`: asks to confirm, then clears learned addresses (all, one port, one VLAN or one address); `back=port` answers on that port's page, `back=ports` on the Ports page with its side panel open | router | v0.1.0 |
| `mac_aging_change` | `(request, username, csrf, aging, confirm) -> Response` | `POST /neighbors/aging`: asks to confirm, then sets how long learned addresses are kept | router | v0.1.0 |
| `neighbors_page` | `(request, username, q) -> Response` | `GET /neighbors?q=`: CDP and LLDP neighbors, the MAC address table (narrowed by the search), static addresses and ARP, read live; every role; operators and admins also get the MAC table's change forms | router | v0.1.0 |
| `macs_download` | `(request, username, q) -> Response` | `GET /neighbors/macs.csv?q=`: the MAC address table, narrowed by the same search as the page, as a CSV file | router | v0.5.0 |
| `arp_download` | `(request, username) -> Response` | `GET /neighbors/arp.csv`: the ARP table as a CSV file | router | v0.5.0 |
| `neighbors_download` | `(request, username) -> Response` | `GET /neighbors/devices.csv`: the CDP and LLDP neighbors as a CSV file | router | v0.5.0 |
| `channel_add` | `(request, username, csrf, number, port, mode, fast_rate, confirm) -> Response` | `POST /port-channels/add`: asks to confirm, then puts a free port into a port-channel, joining the way its ports did | router | v0.1.0 |
| `channel_create` | `(request, username, csrf, number, ports, mode, fast_rate, description, confirm) -> Response` | `POST /port-channels/create`: asks to confirm, then makes a port-channel from free ports | router | v0.1.0 |
| `channel_delete` | `(request, username, csrf, number, confirm) -> Response` | `POST /port-channels/delete`: refuses a port-channel that still has ports (naming them), else asks to confirm and deletes it | router | v0.1.0 |
| `channel_remove` | `(request, username, csrf, port, confirm) -> Response` | `POST /port-channels/remove`: asks to confirm, then takes a port out of its port-channel | router | v0.1.0 |
| `channel_reset` | `(request, username, csrf, number, confirm) -> Response` | `POST /port-channels/reset`: asks to confirm, then resets a port-channel's own settings (`default interface`); needs reset changes (role version 16) | router | v0.2.0 |
| `channel_settings` | `(request, username, csrf, number, description, min_links, confirm) -> Response` | `POST /port-channels/settings`: asks to confirm, then sets a port-channel's description and LACP minimum links | router | v0.1.0 |
| `port_channels_page` | `(request, username) -> Response` | `GET /port-channels`: every port-channel with its ports, how they joined, their LACP rate and priority and the device at the other end, read live; operators and admins change them | router | v0.1.0 |
| `port_lacp` | `(request, username, csrf, port, rate, priority, confirm) -> Response` | `POST /port-channels/port-lacp`: asks to confirm, then sets one member's LACP rate and port priority; a rate change only while the port is off | router | v0.1.0 |
| `render_port_channels_page` | `(request, username, *, error=None, notice=None) -> Response` | Reads the switch and shows the Port-channels page with a message | `switch_save` | v0.1.0 |
| `system_priority` | `(request, username, csrf, priority, confirm) -> Response` | `POST /port-channels/system-priority`: asks to confirm, then sets the switch's LACP priority | router | v0.1.0 |
| `port_breakout` | `(request, username, csrf, name, action, mapping, back, show, color, confirm) -> Response` | `POST /ports/breakout`: asks to confirm, then splits a 100G port into four or joins them, and shows the port that replaced it (its page, or its side panel when `back=ports`) | router | v0.1.0 |
| `port_change` | `(request, username, csrf, name, action, description, back, show, color, confirm) -> Response` | `POST /ports/change`: asks to confirm, then changes one port's description or on/off; `back=ports` answers on the Ports page with the port's side panel open | router | v0.1.0 |
| `port_discovery_change` | `(request, username, csrf, name, cdp, lldp_transmit, lldp_receive, lldp_shown, back, show, color, confirm) -> Response` | `POST /ports/discovery`: asks to confirm, then turns CDP and LLDP sending and listening on or off on one port; an unticked box means off | router | v0.1.0 |
| `port_detail` | `(request, name, username) -> Response` | `GET /ports/detail?name=`, one port with its VLANs, settings and connected devices; 404 for an unknown name | router | v0.1.0 |
| `port_rate_interval_change` | `(request, username, csrf, name, seconds, back, show, color, confirm) -> Response` | `POST /ports/rate-interval`: asks to confirm, then sets how long the switch averages one port's In and Out over; needs traffic measuring changes (role version 15) | router | v0.2.0 |
| `port_reset` | `(request, username, csrf, name, back, show, color, confirm) -> Response` | `POST /ports/reset`: asks to confirm, then resets one port to how it came out of the box (`default interface`); needs reset changes (role version 16); `back=ports` answers on the Ports page with the port's side panel open | router | v0.2.0 |
| `ports_reset_bulk` | `(request, username, csrf, names, show, color, confirm) -> Response` | `POST /ports/reset-bulk`: asks to confirm, naming every ticked port and what it removes, then resets each; needs reset changes (role version 16) | router | v0.2.0 |
| `port_settings_change` | `(request, username, csrf, name, layer, ip_address, speed, mtu, fec, flow_receive, flow_send, storm_broadcast, storm_multicast, storm_unicast, storm_action, back, show, color, confirm) -> Response` | `POST /ports/settings`: asks to confirm, then sends only the settings that change | router | v0.1.0 |
| `port_vlans_change` | `(request, username, csrf, name, mode, access_vlan, native_vlan, allowed, back, show, color, confirm) -> Response` | `POST /ports/vlans`: asks to confirm, then sets one port's mode and VLANs | router | v0.1.0 |
| `port_label` | `(request, username, csrf, name, label, back, show, color) -> Response` | `POST /ports/label`: stores or removes a port's label in NXray, operator or admin; the switch is not called to change anything | router | v0.1.0 |
| `ports_origin` | `(back, show, color) -> PortsOrigin \| None` | For `back=ports`, the Ports page filter and colour mode a change from a port's side panel answers on (unknown values fall back to the defaults); else None, the port's own page | the `routes/ports` change routes, `learned_macs_clear`, `switch_save` | v0.1.1 |
| `port_forms` | `(request, name, ports, view, port_settings, neighbors, discovery, *, description=None, vlan_form=None, settings_form=None, label=None) -> dict` | What the forms that change one port need (`_port_forms.html`), for its own page and its side panel alike; the keyword values keep what was typed after a refusal | `_render_port`, `render_ports_page` | v0.1.1 |
| `answer_port_change` | `(request, username, name, origin, found=None, **kwargs) -> Response` | The page a change of one port answers on: its own page, or the Ports page with its side panel open when `origin` is set | the `routes/ports` change routes, `learned_macs_clear` | v0.1.1 |
| `change_back` | `(origin, name) -> tuple[str, str]` | Where a confirm page's Cancel goes for a change of one port, and its words: the side panel or the port's page | the `routes/ports` change routes, `learned_macs_clear` | v0.1.1 |
| `live_ports_link` | `(show, color, port="") -> str` | The address of the Ports page's refreshing figures for the same filter, colour and open panel | `render_ports_page` | v0.2.0 |
| `ports_summary` | `(ports, neighbors, show) -> (channels, shown, counts)` | Each port's port-channel, the ports a filter keeps and how many each filter keeps | `render_ports_page`, `routes/live.live_ports` | v0.2.0 |
| `ports_link` | `(show, color, port="") -> str` | The Ports page's address with a filter, a colour mode and the port whose side panel is open | `render_ports_page`, `ports.html` | v0.1.0 |
| `ports_page` | `(request, username, show, color, select, port, tick) -> Response` | `GET /ports?show=<filter>&color=state\|speed\|vlan\|channel\|traffic\|errors&select=all&tick=<name>&port=<name>`: the front panel and the table (`select=all` ticks every port shown; each `tick` keeps that port ticked, as `static/keep-ticks.js` asks when a colour tab, filter or Read again is followed; `port` opens that port's side panel); only `vlan` and an open side panel also read the VLANs (the panel also its port's settings and CDP/LLDP); every mode reads the neighbors and MAC address table | router | v0.1.0 |
| `ports_download` | `(request, username, show) -> Response` | `GET /ports.csv?show=`: the ports the page shows for that filter, as a CSV file | router | v0.5.0 |
| `preferences` | `(request, username, csrf, theme, menu, live, next) -> Response` | `POST /preferences`, the theme, menu-width and refresh buttons (any role): sets the cookie and goes back to `next` | router | v0.1.0 |
| `ports_bulk_change` | `(request, username, csrf, names, power, set_description, description, mode, access_vlan, native_vlan, allowed, layer, speed, mtu, fec, flow_receive, flow_send, storm_broadcast, storm_multicast, storm_unicast, storm_action, cdp, lldp_transmit, lldp_receive, clear_macs, start, fill, show, color, confirm) -> Response` | `POST /ports/bulk`: applies one shared configuration (see `app/port_bulk.py`) to every ticked port; each kind of change needs its own switch on the Switch page; asks to confirm, listing every port with old → new, then sends each port's changes one request per kind, through the same `NxapiClient` methods as a single port; the first refusal stops the rest and the page names what changed (in part, too), what was refused and what was not tried. With `fill=yes`, fills the form from the port named in `start` and changes nothing | router | v0.2.0 |
| `render_ports_page` | `(request, username, *, show="all", color="state", error=None, notice=None, tick_all=False, ticked=None, bulk=None, selected="", form_values=None, found=None, status_code=200) -> Response` | Reads the switch and shows the Ports page with a message, keeping ticked ports and what the shared form holds after a refusal or a fill from one port; with `selected`, that port's side panel is open with every change form, `form_values` keeping what was typed in one after a refusal | `ports_page`, `ports_bulk_change`, `answer_port_change`, `switch_save` | v0.1.0 |
| `render_port_page` | `(request, username, name, *, error=None, notice=None) -> Response` | Reads the switch and shows one port's page with a message | `port_detail`, `switch_save` | v0.1.0 |
| `render_neighbors_page` | `(request, username, *, error=None, notice=None) -> Response` | Reads the switch and shows the Neighbors page with a message | `switch_save` | v0.1.0 |
| `render_features_page` | `(request, username, *, error=None, notice=None) -> Response` | Reads the switch and shows the Features page with a message | `switch_save` | v0.1.0 |
| `form_fields` | `(request) -> dict[str, str]` | The posted form as plain strings, for the protocol forms whose field names vary | `protocol_change`, `spanning_tree_change`, `switch_admin_change` | v0.1.0 |
| `render_protocols_page` | `(request, username, *, error=None, notice=None) -> Response` | Reads the switch and shows the Routing protocols overview with a message | `protocols_page`, `switch_save` | v0.1.0 |
| `protocols_page` | `(request, username) -> Response` | `GET /routing/protocols`: every protocol with whether its feature is on, and the route table per VRF | router | v0.1.0 |
| `render_protocol_page` | `(request, username, key, *, error=None, notice=None, form=None) -> Response` | Reads the switch and shows one protocol's page with a message; `form` keeps what was typed (never secrets) | `protocol_page`, `protocol_change`, `switch_save` | v0.1.0 |
| `protocol_page` | `(key, request, username) -> Response` | `GET /routing/protocols/<key>`: one protocol read live; every role looks, operators and admins change | router | v0.1.0 |
| `protocol_change` | `(key, request, username, form) -> Response` | `POST /routing/protocols/<key>/change`: checks the role version, feature, interface and VRF, asks to confirm showing the lines, then sends them; switch errors have secrets masked | router | v0.1.0 |
| `render_site_page` | `(request, username, proto, site, *, error=None, notice=None, form=None, output=None) -> Response` | Reads the switch and shows a page built from `app/protocols.py` (a protocol page, Spanning tree or Switch admin) with a message, and `output`, what the switch printed for the command just run, as printed; the `ProtocolSite` says where it lives and how it reads, checks and sends | `render_protocol_page`, `render_spanning_tree_page`, `render_switch_admin_page`, `site_change` | v0.1.0 |
| `site_change` | `(request, username, form, proto, site) -> Response` | One change on such a page: CSRF, role version, feature, the place's identity values, confirm page with the lines, then sends (with the stored admin login, for a site marked `stored_login` on a switch in the stored mode, or with an admin login typed on the confirm page for that one change and never kept, for a site marked `admin_login_once` whose `needs` names the line) and runs the site's `after`; switch errors have secrets masked; a change that is no configuration (`clock set`) asks for no save; what the site's `send` returns (a VXLAN OAM tool's answer) is shown on the page; the site's `verify`, when it has one, reads the change back, and a change the switch took but did not keep (an NTP server by a name it cannot resolve) is shown as an error instead of "Done", with nothing marked unsaved | `protocol_change`, `spanning_tree_change`, `switch_admin_change` | v0.1.0 |
| `render_spanning_tree_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch and shows the Spanning tree page with a message | `spanning_tree_page`, `switch_save` | v0.1.0 |
| `check_vpc_place` | `(page, ident) -> None` | Refuses a port-channel the switch lacks (naming it would make one) and a second vPC domain | the vPC `ProtocolSite` | v0.2.1 |
| `render_vpc_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the vPC page, with a message | `vpc_page`, `switch_save` | v0.2.1 |
| `vpc_page` | `(request, username) -> Response` | `GET /vpc`: the domain, peer-link and vPCs, read live; every role looks, operators and admins change | router | v0.2.1 |
| `vpc_change` | `(request, username, form) -> Response` | `POST /vpc/change`: one change, after a confirm page | router | v0.2.1 |
| `check_vxlan_place` | `(page, ident) -> None` | Refuses a VLAN or VRF the switch lacks (naming it would make one) | the VXLAN `ProtocolSite` | v0.2.1 |
| `render_vxlan_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the VXLAN page, with a message | `vxlan_page`, `switch_save` | v0.2.1 |
| `vxlan_page` | `(request, username) -> Response` | `GET /vxlan`: the NVE interface, peers and VNIs, read live; every role looks, operators and admins change | router | v0.2.1 |
| `check_pfc_place` | `(page, ident) -> None` | Refuses a port the switch lacks | the Priority flow control `ProtocolSite` | v0.2.1 |
| `render_pfc_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the Priority flow control page, with a message | `pfc_page`, `switch_save` | v0.2.1 |
| `pfc_page` | `(request, username) -> Response` | `GET /pfc`: each port's PFC mode and pause counters, read live; every role looks, operators and admins change | router | v0.2.1 |
| `pfc_change` | `(request, username, form) -> Response` | `POST /pfc/change`: one change, after a confirm page; needs the broad role or a stored admin login | router | v0.2.1 |
| `check_pfc_place` | `(page, ident) -> None` | Refuses a port the switch lacks | the Priority flow control `ProtocolSite` | v0.2.1 |
| `render_pfc_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the Priority flow control page, with a message | `pfc_page`, `switch_save` | v0.2.1 |
| `pfc_page` | `(request, username) -> Response` | `GET /pfc`: each port's PFC mode and pause counters, read live; every role looks, operators and admins change | router | v0.2.1 |
| `pfc_change` | `(request, username, form) -> Response` | `POST /pfc/change`: one change, after a confirm page; needs the broad role or a stored admin login | router | v0.2.1 |
| `check_private_vlan_place` | `(page, ident) -> None` | Refuses a VLAN or VLAN interface the switch lacks (naming it would make one) and a port it lacks | the Private VLANs `ProtocolSite` | v0.2.1 |
| `render_private_vlans_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the Private VLANs page, with a message | `private_vlans_page`, `switch_save` | v0.2.1 |
| `private_vlans_page` | `(request, username) -> Response` | `GET /private-vlans`: the private VLANs, ports and VLAN interface mappings, read live; every role looks, operators and admins change | router | v0.2.1 |
| `private_vlans_change` | `(request, username, form) -> Response` | `POST /private-vlans/change`: one change, after a confirm page; needs the broad role or a stored admin login | router | v0.2.1 |
| `check_udld_place` | `(page, ident) -> None` | Refuses a port that is not a front port of the switch (UDLD is not set on a port-channel) | the UDLD `ProtocolSite` | v0.2.1 |
| `render_udld_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the UDLD page, with a message | `udld_page`, `switch_save` | v0.2.1 |
| `udld_page` | `(request, username) -> Response` | `GET /udld`: each port's UDLD state and neighbours, read live; every role looks, operators and admins change | router | v0.2.1 |
| `udld_change` | `(request, username, form) -> Response` | `POST /udld/change`: one change, after a confirm page; needs the broad role or a stored admin login | router | v0.2.1 |
| `check_vtp_place` | `(page, ident) -> None` | Refuses a port that is not a switched front port or port-channel of the switch | the VTP `ProtocolSite` | v0.2.1 |
| `render_vtp_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the VTP page, with a message | `vtp_page`, `switch_save` | v0.2.1 |
| `vtp_page` | `(request, username) -> Response` | `GET /vtp`: the VTP status, ports and counters, read live; every role looks, operators and admins change | router | v0.2.1 |
| `vtp_change` | `(request, username, form) -> Response` | `POST /vtp/change`: one change, after a confirm page; needs the broad role or a stored admin login | router | v0.2.1 |
| `check_dot1x_place` | `(page, ident) -> None` | Refuses a port that is not a switched front port (802.1X is not for port-channels or routed ports) | the 802.1X `ProtocolSite` | v0.2.1 |
| `render_dot1x_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the 802.1X page, with a message | `dot1x_page`, `switch_save` | v0.2.1 |
| `dot1x_page` | `(request, username) -> Response` | `GET /dot1x`: the ports set up for 802.1X and the devices signed in, read live; every role looks, operators and admins change | router | v0.2.1 |
| `dot1x_change` | `(request, username, form) -> Response` | `POST /dot1x/change`: one change, after a confirm page; needs the broad role or a stored admin login | router | v0.2.1 |
| `check_ip_sla_place` | `(page, ident) -> None` | Refuses a schedule or reaction for an entry the switch does not have | the IP SLA `ProtocolSite` | v0.2.1 |
| `render_ip_sla_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the IP SLA page, with a message | `ip_sla_page`, `switch_save` | v0.2.1 |
| `ip_sla_page` | `(request, username) -> Response` | `GET /ip-sla`: the IP SLA entries with their results, schedules and reactions, read live; every role looks, operators and admins change | router | v0.2.1 |
| `ip_sla_change` | `(request, username, form) -> Response` | `POST /ip-sla/change`: one change, after a confirm page; needs the broad role or a stored admin login | router | v0.2.1 |
| `check_errdisable_place` | `(page, ident) -> None` | Nothing: the page's only place is the switch | the Errdisable `ProtocolSite` | v0.2.1 |
| `render_errdisable_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the Errdisable page, with a message | `errdisable_page`, `switch_save` | v0.2.1 |
| `errdisable_page` | `(request, username) -> Response` | `GET /errdisable`: the detection and recovery tables and the err-disabled ports, read live; every role looks, operators and admins change | router | v0.2.1 |
| `errdisable_change` | `(request, username, form) -> Response` | `POST /errdisable/change`: one change, after a confirm page; needs the broad role or a stored admin login (sent with that login in the stored mode) | router | v0.2.1 |
| `check_callhome_place` | `(page, ident) -> None` | Nothing: a new profile name makes a new profile | the Call Home `ProtocolSite` | v0.2.1 |
| `render_callhome_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the Call Home page, with a message | `callhome_page`, `switch_save` | v0.2.1 |
| `callhome_page` | `(request, username) -> Response` | `GET /callhome`: Call Home's state, contact details, transport and destination profiles, read live; every role looks, operators and admins change | router | v0.2.1 |
| `callhome_change` | `(request, username, form) -> Response` | `POST /callhome/change`: one change, after a confirm page; needs the broad role or a stored admin login (sent with that login in the stored mode) | router | v0.2.1 |
| `check_scheduler_place` | `(page, ident) -> None` | Nothing: a new job or schedule name makes a new one | the Scheduler `ProtocolSite` | v0.2.1 |
| `render_scheduler_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the Scheduler page, with a message | `scheduler_page`, `switch_save` | v0.2.1 |
| `scheduler_page` | `(request, username) -> Response` | `GET /scheduler`: the jobs, schedules and log, read live; every role looks, operators and admins change | router | v0.2.1 |
| `scheduler_change` | `(request, username, form) -> Response` | `POST /scheduler/change`: one change, after a confirm page; needs the broad role or a stored admin login (sent with that login in the stored mode) | router | v0.2.1 |
| `check_eem_place` | `(page, ident) -> None` | Refuses a system policy the switch does not have | the EEM `ProtocolSite` | v0.2.1 |
| `render_eem_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the EEM page, with a message | `eem_page`, `switch_save` | v0.2.1 |
| `eem_page` | `(request, username) -> Response` | `GET /eem`: the applets, variables, system policies and recent events, read live; every role looks, operators and admins change | router | v0.2.1 |
| `eem_change` | `(request, username, form) -> Response` | `POST /eem/change`: one change, after a confirm page; needs the stored admin login (sent with that login in the stored mode) | router | v0.2.1 |
| `check_loopback_place` | `(page, ident) -> None` | Nothing: naming a loopback the switch lacks makes it, as the switch does | the Loopbacks `ProtocolSite` | v0.2.1 |
| `loopback_needs` | `(connection, scope, setting) -> str` | Refuses changes while the broad role was written before its port list named the loopbacks (`SwitchConnection.broad_role_without_loopbacks`) | the Loopbacks `ProtocolSite` | v0.2.1 |
| `render_loopbacks_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the Loopbacks page, with a message | `loopbacks_page`, `switch_save` | v0.2.1 |
| `loopbacks_page` | `(request, username) -> Response` | `GET /loopbacks`: every loopback with its state, VRF and addresses, read live; every role looks, operators and admins change | router | v0.2.1 |
| `loopbacks_change` | `(request, username, form) -> Response` | `POST /loopbacks/change`: one change, after a confirm page; needs the broad role or a stored admin login (sent with that login in the stored mode) | router | v0.2.1 |
| `check_tunnel_place` | `(page, ident) -> None` | Nothing: naming a tunnel the switch lacks makes it, as the switch does | the Tunnels `ProtocolSite` | v0.2.1 |
| `render_tunnels_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the Tunnels page, with a message | `tunnels_page`, `switch_save` | v0.2.1 |
| `tunnels_page` | `(request, username) -> Response` | `GET /tunnels`: every tunnel with its state, mode, ends and address, read live; every role looks, operators and admins change | router | v0.2.1 |
| `tunnels_change` | `(request, username, form) -> Response` | `POST /tunnels/change`: one change, after a confirm page; needs the stored admin login (sent with that login) | router | v0.2.1 |
| `check_ptp_place` | `(page, ident) -> None` | Refuses a port that is not one of the switch's front ports | the PTP `ProtocolSite` | v0.2.1 |
| `render_ptp_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the PTP page, with a message | `ptp_page`, `switch_save` | v0.2.1 |
| `ptp_page` | `(request, username) -> Response` | `GET /ptp`: the PTP clock and the ports that run PTP, read live; every role looks, operators and admins change | router | v0.2.1 |
| `ptp_change` | `(request, username, form) -> Response` | `POST /ptp/change`: one change, after a confirm page; needs the broad role or a stored admin login (sent with that login in the stored mode) | router | v0.2.1 |
| `check_telemetry_place` | `(page, ident) -> None` | Nothing: naming a group the switch lacks makes it, as the switch does | the Telemetry `ProtocolSite` | v0.2.1 |
| `render_telemetry_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the Telemetry page, with a message | `telemetry_page`, `switch_save` | v0.2.1 |
| `telemetry_page` | `(request, username) -> Response` | `GET /telemetry`: the telemetry groups and collectors, read live; every role looks, operators and admins change | router | v0.2.1 |
| `telemetry_change` | `(request, username, form) -> Response` | `POST /telemetry/change`: one change, after a confirm page; needs the broad role or a stored admin login (sent with that login in the stored mode) | router | v0.2.1 |
| `admin_login` | `(request, connection) -> tuple[str, str, int] \| None` | The stored switch admin login (username, password, SSH port), or None when none is stored or it cannot be decrypted | `site_change`, `routes/pki`, `routes/switch_files` | v0.2.1 |
| `reading_target` | `(request, connection, target) -> SwitchTarget \| None` | The login a page reads with: the stored admin login in the stored mode, else NXray's own account (for pages some of whose reads network-operator is refused) | `render_site_page`, `site_change` (sites marked `stored_read`), `routes/switch_files` | v0.2.1 |
| `check_aaa_place` | `(page, ident) -> None` | Nothing: a group or server named here is made by the change | the AAA `ProtocolSite` | v0.2.1 |
| `render_aaa_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the AAA page, with a message | `aaa_page`, `switch_save` | v0.2.1 |
| `aaa_page` | `(request, username) -> Response` | `GET /aaa`: sign-in and accounting, the RADIUS and TACACS+ servers and groups, read live; every role looks, NXray admins change | router | v0.2.1 |
| `aaa_change` | `(request, username, form) -> Response` | `POST /aaa/change`: one change, after a confirm page; NXray admins only, with the stored admin login | router | v0.2.1 |
| `check_pki_place` | `(page, ident) -> None` | Nothing: a key pair or trustpoint named here is made by the change | the SSH and certificates `ProtocolSite` | v0.2.1 |
| `render_pki_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the SSH and certificates page, with a message | `pki_page`, `pki_authenticate`, `switch_save` | v0.2.1 |
| `pki_page` | `(request, username) -> Response` | `GET /pki`: the SSH host key, key pairs, trustpoints and certificates, read live; every role looks, NXray admins change | router | v0.2.1 |
| `pki_change` | `(request, username, form) -> Response` | `POST /pki/change`: one change, after a confirm page; NXray admins only, with the broad role or a stored admin login | router | v0.2.1 |
| `pki_authenticate` | `(request, username, form) -> Response` | `POST /pki/authenticate`: reads the pasted CA certificates, shows them, and on confirm types them to the switch over SSH, accepting only the same fingerprints | router | v0.2.1 |
| `render_files_page` | `(request, username, *, error=None, notice=None) -> Response` | Reads the switch fresh and shows the Files page, with a message | the Files routes | v0.2.1 |
| `files_page` | `(request, username) -> Response` | `GET /files`: the files on bootflash and the space left; every role looks | router | v0.2.1 |
| `files_delete` | `(request, username, csrf, name, confirm) -> Response` | `POST /files/delete`: deletes one file after a confirm page (never the image in use); NXray admins, with the stored admin login | router | v0.2.1 |
| `files_upload` | `(request, username, csrf, upload) -> Response` | `POST /files/upload`: keeps the uploaded file in the data folder and copies it to bootflash with SCP as a job; refuses an existing name or too little room | router | v0.2.1 |
| `files_download` | `(request, username, name) -> Response` | `GET /files/download`: copies one file off bootflash with SCP straight to the browser | router | v0.2.1 |
| `render_software_page` | `(request, username, *, error=None, notice=None) -> Response` | Reads the switch fresh and shows the Software page, with the jobs and whether an image may be installed | the Software routes | v0.2.1 |
| `software_page` | `(request, username) -> Response` | `GET /software`: the running and boot images, the images on bootflash, the last install; every role looks | router | v0.2.1 |
| `software_checksum` | `(request, username, csrf, image, checksum) -> Response` | `POST /software/checksum`: has the switch work out an image's checksum and compare it, as a job | router | v0.2.1 |
| `software_check` | `(request, username, csrf, image) -> Response` | `POST /software/check`: runs `show install all impact` for an image, as a job | router | v0.2.1 |
| `software_install` | `(request, username, csrf, image, hostname, confirm) -> Response` | `POST /software/install`: once the image's checksum and check passed, asks with the switch's name typed, then installs as a job | router | v0.2.1 |
| `render_tech_page` | `(request, username, *, error=None, notice=None) -> Response` | Shows the Tech support page with the last collected file and the job | the Tech support routes | v0.2.1 |
| `tech_page` | `(request, username) -> Response` | `GET /tech-support`: the last collected tech-support; every role looks | router | v0.2.1 |
| `tech_collect` | `(request, username, csrf) -> Response` | `POST /tech-support/collect`: runs `show tech-support` as a job | router | v0.2.1 |
| `tech_download` | `(request, username) -> Response` | `GET /tech-support/download`: the last one, gzipped | router | v0.2.1 |
| `tech_delete` | `(request, username, csrf) -> Response` | `POST /tech-support/delete`: removes it from NXray | router | v0.2.1 |
| `render_pbr_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the Policy-based routing page, with a message | `pbr_page`, `switch_save` | v0.2.1 |
| `pbr_page` | `(request, username) -> Response` | `GET /pbr`: the route-maps, applied policies and counters, read live; every role looks, operators and admins change | router | v0.2.1 |
| `pbr_change` | `(request, username, form) -> Response` | `POST /pbr/change`: one change, after a confirm page; needs the broad role or a stored admin login (sent with that login in the stored mode) | router | v0.2.1 |
| `itd_needs` | `(connection, scope, setting) -> str` | Refuses the counters while the broad role was written before it allowed them (`SwitchConnection.broad_role_without_itd_statistics`) | the ITD `ProtocolSite` | v0.2.1 |
| `render_itd_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the ITD page, with a message | `itd_page`, `switch_save` | v0.2.1 |
| `itd_page` | `(request, username) -> Response` | `GET /itd`: the device groups, services and counters, read live; every role looks, operators and admins change | router | v0.2.1 |
| `itd_change` | `(request, username, form) -> Response` | `POST /itd/change`: one change, after a confirm page; needs the broad role or a stored admin login (sent with that login in the stored mode) | router | v0.2.1 |
| `render_mpls_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the MPLS page, with a message | `mpls_page`, `switch_save` | v0.2.1 |
| `mpls_page` | `(request, username) -> Response` | `GET /mpls`: whether MPLS is on, the label range, interfaces and bindings, read live; every role looks, operators and admins change | router | v0.2.1 |
| `mpls_change` | `(request, username, form) -> Response` | `POST /mpls/change`: one change, after a confirm page; needs the broad role or a stored admin login (sent with that login in the stored mode) | router | v0.2.1 |
| `nat_needs` | `(connection, scope, setting) -> str` | Refuses clearing while the broad role was written before it allowed it (`SwitchConnection.broad_role_without_nat_clear`) | the NAT `ProtocolSite` | v0.3.0 |
| `render_nat_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the NAT page, with a message | `nat_page`, `switch_save` | v0.3.0 |
| `nat_page` | `(request, username) -> Response` | `GET /nat`: the NAT setup, translations and counters and the TCAM space, read live; every role looks, operators and admins change | router | v0.3.0 |
| `nat_change` | `(request, username, form) -> Response` | `POST /nat/change`: one change, after a confirm page; needs the broad role or a stored admin login (sent with that login in the stored mode) | router | v0.3.0 |
| `epbr_needs` | `(connection, scope, setting) -> str` | Refuses clearing the counters while the broad role was written before it allowed it (`SwitchConnection.broad_role_without_epbr_clear`) | the Enhanced policy-based routing `ProtocolSite` | v0.3.0 |
| `snooping_needs` | `(connection, scope, setting) -> str` | Refuses clearing a VLAN's groups or counters while the broad role was written before it allowed it (`SwitchConnection.broad_role_without_snooping_clear`) | the IGMP snooping `ProtocolSite` | v0.3.0 |
| `vmtracker_needs` | `(connection, scope, setting) -> str` | Refuses syncing a connection now while the broad role was written before it allowed it (`SwitchConnection.broad_role_without_vmtracker_refresh`) | the VM Tracker `ProtocolSite` | v0.3.0 |
| `ngoam_needs` | `(connection, scope, setting) -> str` | Refuses a tool, a counters' clear or loop detection's probe and bring-up while the broad role was written before it allowed them (`SwitchConnection.broad_role_without_ngoam_tools`) | the VXLAN OAM `ProtocolSite` | v0.3.0 |
| `render_epbr_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the Enhanced policy-based routing page, with a message | `epbr_page`, `switch_save` | v0.3.0 |
| `epbr_page` | `(request, username) -> Response` | `GET /epbr`: the ePBR services, policies, where they apply, the chains' state and the counters, read live; every role looks, operators and admins change | router | v0.3.0 |
| `epbr_change` | `(request, username, form) -> Response` | `POST /epbr/change`: one change, after a confirm page; needs the broad role or a stored admin login (sent with that login in the stored mode) | router | v0.3.0 |
| `render_track_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the Tracked objects page, with a message | `track_page`, `switch_save` | v0.3.0 |
| `track_page` | `(request, username) -> Response` | `GET /track`: the tracked objects with their state, read live; every role looks, operators and admins change | router | v0.3.0 |
| `track_change` | `(request, username, form) -> Response` | `POST /track/change`: one change, after a confirm page; needs the broad role or a stored admin login (sent with that login in the stored mode) | router | v0.3.0 |
| `render_snooping_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the IGMP snooping page, with a message | `snooping_page`, `switch_save` | v0.3.0 |
| `snooping_page` | `(request, username) -> Response` | `GET /igmp-snooping`: snooping's settings, queriers, router ports and groups, read live; every role looks, operators and admins change | router | v0.3.0 |
| `snooping_change` | `(request, username, form) -> Response` | `POST /igmp-snooping/change`: one change, after a confirm page; needs the broad role or a stored admin login (sent with that login in the stored mode) | router | v0.3.0 |
| `render_nbm_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the Non-blocking multicast page, with a message | `nbm_page`, `switch_save` | v0.3.0 |
| `nbm_page` | `(request, username) -> Response` | `GET /nbm`: NBM's settings, policies, flows and bandwidth, read live; every role looks, operators and admins change | router | v0.3.0 |
| `nbm_change` | `(request, username, form) -> Response` | `POST /nbm/change`: one change, after a confirm page; needs the broad role or a stored admin login (sent with that login in the stored mode) | router | v0.3.0 |
| `render_trm_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the Multicast over VXLAN page, with a message | `trm_page`, `switch_save` | v0.3.0 |
| `trm_page` | `(request, username) -> Response` | `GET /trm`: the TRM settings and layer 3 VNIs, read live; every role looks, operators and admins change | router | v0.3.0 |
| `trm_change` | `(request, username, form) -> Response` | `POST /trm/change`: one change, after a confirm page; needs the broad role or a stored admin login (sent with that login in the stored mode) | router | v0.3.0 |
| `render_flexlink_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the Flex Links page, with a message | `flexlink_page`, `switch_save` | v0.3.0 |
| `flexlink_page` | `(request, username) -> Response` | `GET /flexlink`: the Flex Link pairs and their state, read live; every role looks, operators and admins change | router | v0.3.0 |
| `flexlink_change` | `(request, username, form) -> Response` | `POST /flexlink/change`: one change, after a confirm page; needs the broad role or a stored admin login (sent with that login in the stored mode) | router | v0.3.0 |
| `render_vmtracker_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the VM Tracker page, with a message | `vmtracker_page`, `switch_save` | v0.3.0 |
| `vmtracker_page` | `(request, username) -> Response` | `GET /vmtracker`: the vCenter connections and the VMs on each port, read live; every role looks, operators and admins change | router | v0.3.0 |
| `vmtracker_change` | `(request, username, form) -> Response` | `POST /vmtracker/change`: one change, after a confirm page; needs the broad role or a stored admin login (sent with that login in the stored mode) | router | v0.3.0 |
| `render_evb_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the Edge Virtual Bridging page, with a message | `evb_page`, `switch_save` | v0.3.0 |
| `evb_page` | `(request, username) -> Response` | `GET /evb`: EVB's settings, hosts and VSIs, read live; every role looks, operators and admins change | router | v0.3.0 |
| `evb_change` | `(request, username, form) -> Response` | `POST /evb/change`: one change, after a confirm page; needs the broad role or a stored admin login (sent with that login in the stored mode) | router | v0.3.0 |
| `render_licensing_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the Smart Licensing page, with a message | `licensing_page`, `switch_save` | v0.3.0 |
| `licensing_page` | `(request, username) -> Response` | `GET /licensing`: the licences and the registration, read live; every role looks, operators and admins change | router | v0.3.0 |
| `licensing_change` | `(request, username, form) -> Response` | `POST /licensing/change`: one change, after a confirm page; needs the broad role or a stored admin login (sent with that login in the stored mode) | router | v0.3.0 |
| `render_programmability_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the Programmability page, with a message | `programmability_page`, `switch_save` | v0.3.0 |
| `programmability_page` | `(request, username) -> Response` | `GET /programmability`: the interfaces, read live; every role looks, operators and admins change | router | v0.3.0 |
| `programmability_change` | `(request, username, form) -> Response` | `POST /programmability/change`: one change, after a confirm page; needs the broad role or a stored admin login (sent with that login in the stored mode) | router | v0.3.0 |
| `render_system_settings_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the Switch-wide settings page, with a message | `system_settings_page`, `switch_save` | v0.3.0 |
| `system_settings_page` | `(request, username) -> Response` | `GET /system-settings`: read live; every role looks, operators and admins change | router | v0.3.0 |
| `system_settings_change` | `(request, username, form) -> Response` | `POST /system-settings/change`: one change, after a confirm page; needs the broad role or a stored admin login (sent with that login in the stored mode) | router | v0.3.0 |
| `system_settings_needs` | `(connection, scope, setting) -> str` | Why a line needs the switch's admin login: a boot, sign-in, event manager, or power and fan line, as the broad role or the switch refuses it to NXray's own account ("" when it may be sent as is); the confirm page then asks for that login | the page's `ProtocolSite` | v0.5.0 |
| `render_interface_settings_page` | `(request, username, *, error=None, notice=None, form=None, place=None) -> Response` | Reads the switch fresh and shows the Interface settings page, with a message; `place` is the port, port-channel, sub-interface or port profile whose forms to draw | `interface_settings_page`, `switch_save` | v0.5.0 |
| `interface_settings_page` | `(request, username) -> Response` | `GET /interface-settings`: read live; every role looks, operators and admins change; `?scope=<key>&id_<name>=<value>` draws one place's forms | router | v0.5.0 |
| `interface_settings_change` | `(request, username, form) -> Response` | `POST /interface-settings/change`: one change, after a confirm page; needs the broad role or a stored admin login | router | v0.5.0 |
| `interface_settings_needs` | `(connection, scope, setting) -> str` | Why a line cannot be sent: mgmt0, sub-interfaces and tunnels are not in the broad role's port list, so they need the stored admin login ("" when it may) | the page's `ProtocolSite` | v0.5.0 |
| `commands_url` | `(words, **more) -> str` | The Commands page's address for the command being built (`?line=show+ntp`) | `render_commands_page` | v0.5.0 |
| `render_commands_page` | `(request, username, *, words, reached, find, query, error, notice, result, confirm, group) -> Response` | Shows the Commands page at the words of a group (`show`, `actions` or `troubleshoot`), with a message, the last run's answer and, for a heavy command or an action, the question before it. Reads nothing from the switch | `commands_page`, `commands_run`, `commands_act` | v0.5.0 |
| `commands_page` | `(request, username, line, value, find, q, group) -> Response` | `GET /commands`: the command being built and what may follow; admins only. `value` is a value typed into a field, added when it fits; `group=actions` builds an action, `group=troubleshoot` a debugging or troubleshooting command, anything else a show command | router | v0.5.0 |
| `commands_run` | `(request, username, csrf, line, confirm) -> Response` | `POST /commands/run`: builds the show command again from the words, sends it with `NxapiClient.show_line` (the stored admin login in the stored mode) and shows what the switch printed; a heavy command asks first | router | v0.5.0 |
| `commands_act` | `(request, username, csrf, line, confirm) -> Response` | `POST /commands/act`: builds the action (or, with `group=troubleshoot`, the debugging or troubleshooting command) again from the words and always asks first, showing the lines; then sends it with `NxapiClient.run_action` and the stored admin login (refused in any other role mode), marks a configuration-changing action unsaved, counts no answer to a restart as sent | router | v0.5.0 |
| `render_twamp_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the TWAMP server page, with a message | `twamp_page`, `switch_save` | v0.3.0 |
| `twamp_page` | `(request, username) -> Response` | `GET /twamp`: read live; every role looks, operators and admins change | router | v0.3.0 |
| `twamp_change` | `(request, username, form) -> Response` | `POST /twamp/change`: one change, after a confirm page; needs the broad role or a stored admin login (sent with that login in the stored mode) | router | v0.3.0 |
| `render_rmon_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the RMON page, with a message | `rmon_page`, `switch_save` | v0.3.0 |
| `rmon_page` | `(request, username) -> Response` | `GET /rmon`: read live; every role looks, operators and admins change | router | v0.3.0 |
| `rmon_change` | `(request, username, form) -> Response` | `POST /rmon/change`: one change, after a confirm page; needs the broad role or a stored admin login (sent with that login in the stored mode) | router | v0.3.0 |
| `render_analytics_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the Flow analytics page, with a message | `analytics_page`, `switch_save` | v0.3.0 |
| `analytics_page` | `(request, username) -> Response` | `GET /analytics`: read live; every role looks, operators and admins change | router | v0.3.0 |
| `analytics_change` | `(request, username, form) -> Response` | `POST /analytics/change`: one change, after a confirm page; needs the broad role or a stored admin login (sent with that login in the stored mode) | router | v0.3.0 |
| `render_maintenance_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the Maintenance mode page, with a message | `maintenance_page`, `switch_save` | v0.3.0 |
| `maintenance_page` | `(request, username) -> Response` | `GET /maintenance`: read live; every role looks, operators and admins change | router | v0.3.0 |
| `maintenance_change` | `(request, username, form) -> Response` | `POST /maintenance/change`: one change, after a confirm page; needs the broad role or a stored admin login (sent with that login in the stored mode) | router | v0.3.0 |
| `maintenance_needs` | `(connection, scope, setting) -> str` | Refuses taking or deleting a snapshot while the broad role was written before it allowed them ("" when it may); comparing is a show command | the Maintenance mode `ProtocolSite` | v0.3.0 |
| `render_tunnel_encryption_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the VXLAN tunnel encryption page, with a message | `tunnel_encryption_page`, `switch_save` | v0.3.0 |
| `tunnel_encryption_page` | `(request, username) -> Response` | `GET /tunnel-encryption`: the key chains, policies, peers, links and sessions, read live; every role looks, operators and admins change | router | v0.3.0 |
| `tunnel_encryption_change` | `(request, username, form) -> Response` | `POST /tunnel-encryption/change`: one change, after a confirm page; needs the broad role or a stored admin login (sent with that login in the stored mode) | router | v0.3.0 |
| `render_ngoam_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the VXLAN OAM page, with a message | `ngoam_page`, `switch_save` | v0.3.0 |
| `ngoam_page` | `(request, username) -> Response` | `GET /ngoam`: the tools' forms, profiles, settings and counters, read live; every role looks, operators and admins change and run the tools | router | v0.3.0 |
| `ngoam_change` | `(request, username, form) -> Response` | `POST /ngoam/change`: one change or tool run, after a confirm page; a tool's printed answer is shown on the page; needs the broad role or a stored admin login (sent with that login in the stored mode) | router | v0.3.0 |
| `render_copp_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the Control-plane policing page, with a message | `copp_page`, `switch_save` | v0.2.1 |
| `copp_page` | `(request, username) -> Response` | `GET /copp`: the control-plane policy and its counters, read live; every role looks, operators and admins change | router | v0.2.1 |
| `check_copp_place` | `(page, ident) -> None` | Refuses a class-map or policy-map name Cisco's control-plane profiles keep for their own | the CoPP `ProtocolSite` | v0.5.0 |
| `copp_change` | `(request, username, form) -> Response` | `POST /copp/change`: one change, after a confirm page; needs the broad role or a stored admin login | router | v0.5.0 |
| `check_monitor_place` | `(page, ident) -> None` | Refuses a port the switch lacks | the Monitor sessions `ProtocolSite` | v0.2.1 |
| `render_monitor_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the Monitor sessions page, with a message | `monitor_page`, `switch_save` | v0.2.1 |
| `monitor_page` | `(request, username) -> Response` | `GET /monitor`: the SPAN and ERSPAN sessions, read live; every role looks, operators and admins change | router | v0.2.1 |
| `monitor_change` | `(request, username, form) -> Response` | `POST /monitor/change`: one change, after a confirm page; needs the broad role or a stored admin login | router | v0.2.1 |
| `check_qos_place` | `(page, ident) -> None` | Refuses a port the switch lacks, a class-map it lacks, and a name the switch keeps for its own defaults | the QoS `ProtocolSite` | v0.2.1 |
| `render_qos_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch fresh and shows the QoS page, with a message | `qos_page`, `switch_save` | v0.2.1 |
| `qos_page` | `(request, username) -> Response` | `GET /qos`: the class-maps, policy-maps, what is applied and the queue counters, read live; every role looks, operators and admins change | router | v0.2.1 |
| `qos_change` | `(request, username, form) -> Response` | `POST /qos/change`: one change, after a confirm page; needs the broad role or a stored admin login | router | v0.2.1 |
| `vxlan_change` | `(request, username, form) -> Response` | `POST /vxlan/change`: one change, after a confirm page; needs role version 20 and the NVE interface in the role's port list | router | v0.2.1 |
| `spanning_tree_page` | `(request, username) -> Response` | `GET /spanning-tree`: the trees, the ports in them and every setting, read live; every role looks, operators and admins change | router | v0.1.0 |
| `spanning_tree_change` | `(request, username, form) -> Response` | `POST /spanning-tree/change`: one change, after a confirm page showing the lines (role version 11) | router | v0.1.0 |
| `render_switch_admin_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch and shows the Switch admin page with a message | `switch_admin_page`, `switch_save` | v0.1.0 |
| `switch_admin_page` | `(request, username) -> Response` | `GET /switch-admin`: the hostname, clock, NTP, DNS, logging, SNMP and banner, read live; every role looks, operators and admins change | router | v0.1.0 |
| `switch_admin_change` | `(request, username, form) -> Response` | `POST /switch-admin/change`: one change, after a confirm page showing the lines (role version 12); a new hostname is stored too | router | v0.1.0 |
| `send_to_nxray_card` | `(request) -> dict` | What the Switch admin page's "Send to NXray" forms need: NXray's likely address, the VRF, and whether NXray listens for syslog and for traps; a template global | `_send_to_nxray.html` | v0.5.0 |
| `switch_admin_send_to_nxray` | `(request, username, form) -> Response` | `POST /switch-admin/send-to-nxray`: points the switch's logging, or its SNMP traps, at NXray's listener, after a confirm page with the lines (community masked); refused while NXray is not listening for it | router | v0.5.0 |
| `check_admin_place` | `(page, ident) -> None` | Refuses a VRF the switch lacks, and the default VRF where a VRF's own configuration is meant | `SITE.check_place` in `routes/switch_admin` | v0.1.0 |
| `admin_needs` | `(connection, scope, setting) -> str` | Why the role may not make a newer change yet: choosing the clock source needs a limited role of version 21, adding a DNS server inside a VRF version 22 ("" when it may, and always on the broad role) | `SITE.needs` in `routes/switch_admin` | v0.4.1 |
| `switch_log_page` | `(request, username, lines, search, level) -> Response` | `GET /switch-admin/log?lines=&search=&level=`: the newest 50, 200 or 1000 lines of the switch's log, newest first, kept to those containing `search` and of `level` or worse; every role | router | v0.1.0 |
| `render_acls_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch and shows the ACLs page with a message | `acls_page`, `switch_save` | v0.1.0 |
| `acls_page` | `(request, username) -> Response` | `GET /security/acls`: the IPv4 and IPv6 ACLs, their entries and where they apply, read live; every role looks, operators and admins change | router | v0.1.0 |
| `acls_change` | `(request, username, form) -> Response` | `POST /security/acls/change`: one change, after a confirm page showing the lines (role version 13) | router | v0.1.0 |
| `check_acl_place` | `(page, ident) -> None` | Refuses a layer 3 interface or switched port the switch lacks, or of the other kind | `ACL_SITE.check_place` in `routes/security` | v0.1.0 |
| `render_port_security_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch and shows the Port security page with a message | `port_security_page`, `switch_save` | v0.1.0 |
| `port_security_page` | `(request, username) -> Response` | `GET /security/port-security`: each port's port security, read live; every role looks, operators and admins change | router | v0.1.0 |
| `port_security_change` | `(request, username, form) -> Response` | `POST /security/port-security/change`: one change, after a confirm page (role version 13, the port-security feature on) | router | v0.1.0 |
| `check_port_security_place` | `(page, ident) -> None` | Refuses a port that is not a switched front port | `PORT_SECURITY_SITE.check_place` in `routes/security` | v0.1.0 |
| `render_dhcp_page` | `(request, username, *, error=None, notice=None, form=None) -> Response` | Reads the switch and shows the DHCP and ARP page with a message | `dhcp_page`, `switch_save` | v0.1.0 |
| `dhcp_page` | `(request, username) -> Response` | `GET /security/dhcp`: DHCP snooping and relay, ARP inspection, IP Source Guard and the bindings, read live; every role looks, operators and admins change | router | v0.1.0 |
| `dhcp_change` | `(request, username, form) -> Response` | `POST /security/dhcp/change`: one change, after a confirm page showing the lines (role version 14, the dhcp feature on) | router | v0.1.0 |
| `check_dhcp_place` | `(page, ident) -> None` | Refuses a switched port or layer 3 interface the switch lacks, or of the other kind | `DHCP_SITE.check_place` in `routes/security` | v0.1.0 |
| `dhcp_needs` | `(connection, scope, setting) -> str` | Why the DHCP and ARP page may not make a change yet: the IPv6 relay options and the subnet selection address have no rule in the limited role ("" when the broad role or the stored admin login is in use) | `DHCP_SITE.needs` in `routes/security` | v0.5.0 |
| `acl_needs` | `(connection, scope, setting) -> str` | Why the ACLs page may not make a change yet: MAC ACLs, object groups, VLAN access maps and TCAM regions need role version 14; "" when it may | `ACL_SITE.needs` in `routes/security` | v0.1.0 |
| `render_config_page` | `(request, username, *, error=None, notice=None, a="", b="") -> Response` | Reads the switch and shows the Config page: running against saved, the backups with their checkpoints, and a comparison of `a` with `b` | the `routes/config_page` routes, `switch_save` | v0.1.0 |
| `config_page` | `(request, username, a, b) -> Response` | `GET /config?a=&b=`: the Config page, comparing two of `running`, `startup` and `backup-<n>`; admins only | router | v0.1.0 |
| `config_download` | `(number, request, username) -> Response` | `GET /config/backup/<n>.txt`: one backup's text as a file; admins only | router | v0.1.0 |
| `config_backup` | `(request, username, csrf, note) -> Response` | `POST /config/backup`: store the running configuration, and make its `nxray-<n>` checkpoint when the role allows | router | v0.1.0 |
| `config_schedule` | `(request, username, csrf, frequency, hour, weekday, keep) -> Response` | `POST /config/schedule`: set when NXray takes a backup of this switch by itself | router | v0.5.0 |
| `config_accept` | `(request, username, csrf) -> Response` | `POST /config/accept`: take the running configuration as the one NXray knows, so the outside-change notice goes; changes nothing on the switch | router | v0.5.0 |
| `config_backup_delete` | `(request, username, csrf, id, confirm) -> Response` | `POST /config/backup/delete`: delete a backup and its checkpoint on the switch, after a confirm page | router | v0.1.0 |
| `config_rollback` | `(request, username, csrf, id, admin_user, admin_password, confirm) -> Response` | `POST /config/rollback`: shows what changes and asks for the switch admin login, then takes a backup of the configuration it replaces and rolls back with that login (never stored) | router | v0.1.0 |
| `config_reload` | `(request, username, csrf, admin_user, admin_password, ssh_port, save, confirm) -> Response` | `POST /config/reload`: with the restart rules in the role (v18) and nothing unsaved, restarts at once over NX-API; otherwise shows what is unsaved, saves first when asked (NXray's account) and restarts over NX-API, or over SSH with the switch admin login (never stored) while the role is older; admins only | router | v0.1.0 |
| `activity_page` | `(request, username, user, area, search) -> Response` | `GET /activity?user=&area=&search=`: who changed what through NXray, newest first; admins only | router | v0.1.0 |
| `activity_download` | `(request, username, user, area, search) -> Response` | `GET /activity.csv`: the same list as a CSV file | router | v0.1.0 |
| `changes_page` | `(request, username, kind, when, search) -> Response` | `GET /changes?kind=&when=&search=`: what changed on the switch, newest first, with what is new since this account's last visit; opening it counts as a visit | router | v0.5.0 |
| `alerts_page` | `(request, username) -> Response` | `GET /alerts`: the problems open now, the rules, e-mail, webhooks, push channels and the alerts sent; admins only | router | v0.1.0 |
| `alerts_rules` | `(request, username) -> Response` | `POST /alerts/rules`: what NXray alerts on | router | v0.1.0 |
| `alerts_email` | `(request, username, csrf, host, port, security, smtp_username, smtp_password, clear_password, sender, recipients) -> Response` | `POST /alerts/email`: the mail server and addresses; an empty password keeps the stored one | router | v0.1.0 |
| `alerts_email_delete` | `(request, username, csrf) -> Response` | `POST /alerts/email/delete`: forgets the e-mail settings | router | v0.1.0 |
| `alerts_email_test` | `(request, username, csrf) -> Response` | `POST /alerts/email/test`: sends a test e-mail now | router | v0.1.0 |
| `alerts_webhook_add` | `(request, username, csrf, name, url, format, secret) -> Response` | `POST /alerts/webhook/add`: keeps a webhook, URL and secret encrypted | router | v0.1.0 |
| `alerts_webhook_delete` | `(request, username, csrf, id) -> Response` | `POST /alerts/webhook/delete`: forgets one webhook | router | v0.1.0 |
| `alerts_webhook_test` | `(request, username, csrf, id) -> Response` | `POST /alerts/webhook/test`: sends a test to one webhook now | router | v0.1.0 |
| `alerts_channel_add` | `(request, username) -> Response` | `POST /alerts/channel/add`: keeps an ntfy, Telegram or Pushover channel, its tokens, keys and topic encrypted | router | v0.5.0 |
| `alerts_channel_delete` | `(request, username, csrf, id) -> Response` | `POST /alerts/channel/delete`: forgets one push channel | router | v0.5.0 |
| `alerts_channel_test` | `(request, username, csrf, id) -> Response` | `POST /alerts/channel/test`: sends a test to one push channel now | router | v0.5.0 |
| `check_stp_place` | `(page, ident) -> None` | Refuses a port that is not a switched front port or port-channel on the switch, or a VLAN the switch lacks | `SITE.check_place` | v0.1.0 |
| `render_routing_page` | `(request, username, *, error=None, notice=None) -> Response` | Reads the switch and shows the Routing page with a message | `switch_save` | v0.1.0 |
| `routing_page` | `(request, username) -> Response` | `GET /routing?vlan=`: VLAN interfaces and routed ports with their addresses, the VRFs and the static routes, read live; every role looks, operators and admins change; `vlan` picks that VLAN in the make form | router | v0.1.0 |
| `vlan_interface_create` | `(request, username, csrf, vlan, ipv4, ipv6, description, mtu, enabled, vrf, confirm) -> Response` | `POST /routing/vlan-interface/create`: asks to confirm, then makes a VLAN interface for a VLAN that has none, in the default VRF or another one | router | v0.1.0 |
| `vlan_interface_delete` | `(request, username, csrf, vlan, confirm) -> Response` | `POST /routing/vlan-interface/delete`: asks to confirm, then deletes a VLAN interface (never Vlan1); the VLAN stays | router | v0.1.0 |
| `vlan_interface_settings` | `(request, username, csrf, vlan, ipv4, description, mtu, state, confirm) -> Response` | `POST /routing/vlan-interface/settings`: asks to confirm, then sets a VLAN interface's main IPv4 address, description, MTU and on/off | router | v0.1.0 |
| `address_add` | `(request, username, csrf, name, address, confirm) -> Response` | `POST /routing/address/add`: asks to confirm, then puts an IPv4 (main or extra) or IPv6 address on a VLAN interface or routed port | router | v0.1.0 |
| `address_remove` | `(request, username, csrf, name, address, confirm) -> Response` | `POST /routing/address/remove`: asks to confirm, then takes one address off; the main IPv4 address only once the extra ones are gone | router | v0.1.0 |
| `route_add` | `(request, username, csrf, vrf, prefix, next_hop, confirm) -> Response` | `POST /routing/route/add`: asks to confirm (warning for a default route or an unreachable next hop), then adds a static route in default or a VRF | router | v0.1.0 |
| `route_remove` | `(request, username, csrf, vrf, prefix, next_hop, confirm) -> Response` | `POST /routing/route/remove`: asks to confirm, then removes a static route; never one in management | router | v0.1.0 |
| `vrf_create` | `(request, username, csrf, name, confirm) -> Response` | `POST /routing/vrf/create`: asks to confirm, then makes an empty VRF | router | v0.1.0 |
| `vrf_delete` | `(request, username, csrf, name, confirm) -> Response` | `POST /routing/vrf/delete`: refuses a VRF interfaces are in (naming them), else asks to confirm, then deletes it | router | v0.1.0 |
| `vrf_move` | `(request, username, csrf, name, vrf, confirm) -> Response` | `POST /routing/vrf/move`: asks to confirm, naming the addresses the switch deletes, then moves a VLAN interface or routed port into another VRF | router | v0.1.0 |
| `render_vlans_page` | `(request, username, *, error=None, notice=None) -> Response` | Reads the switch and shows the VLANs page with a message | `switch_save` | v0.1.0 |
| `switch_address` | `(request, username, csrf, host, port) -> Response` | `POST /switch/address`: signs in at the new address with NXray's account, then stores it; keeps the old one on failure | router | v0.1.0 |
| `switch_enable_changes` | `(request, username, csrf, admin_user, admin_password, ssh_port, confirm_save, role_mode) -> Response` | `POST /switch/enable-changes` and `POST /switch/role-mode` (the same handler), also the role mode change (blank `role_mode` keeps it; with the login stored and none typed, the stored one signs in), the Turn on port, VLAN, port settings, feature and neighbor changes button, the Turn on button for whatever an older role lacks (for example Turn on neighbor changes), and Update the port list | router | v0.1.0 |
| `switch_forget` | `(request, username, csrf) -> Response` | `POST /switch/forget`: forgets the switch shown, with what NXray kept about it; the pages then show the first switch left | router | v0.1.0 |
| `switch_forget_admin_login` | `(request, username, csrf) -> Response` | `POST /switch/forget-admin-login`: deletes the stored switch admin login; the switch goes from the stored-login mode back to the limited role, the role on the switch untouched | router | v0.1.0 |
| `switch_page` | `(request, username) -> Response` | `GET /switch`, the setup form, or the switch shown with every switch listed and a form to add another | router | v0.1.0 |
| `switches_select` | `(request, username, csrf, switch_id, next) -> Response` | `POST /switches/select`, the top bar's switch picker (any role): remembers the switch and goes back to `next` | router | v0.1.0 |
| `switch_repair` | `(request, username, csrf, host, port, admin_user, admin_password, confirm_save) -> Response` | `POST /switch/repair`, the Run setup again button; one switch change at a time | router | v0.1.0 |
| `switch_save` | `(request, username, csrf, back, port, protocol, show, color) -> Response` | `POST /switch/save`, the Save config button; answers on the page it was pressed on (a port's page, Ports with its filter, colour mode and open side panel, VLANs, Features, Neighbors, Port-channels, Routing, else Switch) | router | v0.1.0 |
| `switch_setup` | `(request, username, csrf, host, port, admin_user, admin_password, account_name, confirm_save, turn_on_changes, ssh_port) -> Response` | `POST /switch/setup`, one at a time: adds a switch (never one at an address already stored) and shows it; with Also turn on changes ticked, also gives the account the `nxray-ports` role with the same admin login, keeping the switch set up read-only if that step fails | router | v0.1.0 |
| `switch_test` | `(request, username, csrf) -> Response` | `POST /switch/test`, the Test connection button | router | v0.1.0 |
| `users_create` | `(request, username, csrf, new_username, password, confirm_password, role, switches, admin_user, admin_password, confirm_switch) -> Response` | `POST /users/create`, admin only; with switches ticked ("NXray and the switch") also makes a local account on each with the same name and password, after checking the switch's rules first and asking to confirm the role | router | v0.1.0 |
| `switch_status` | `(conn, user) -> list[dict]` | The user's switch accounts, each with its connection, link and what is out of step | `_render_users`, `account_page`, `account_password` | v0.2.0 |
| `user_switch_page` | `(request, user_id, username) -> Response` | `GET /users/switch`: one user's accounts on every switch, with the forms that change them; admin only | router | v0.2.0 |
| `render_user_switch` | `(request, username, user_id, *, error=None, notice=None, status_code=200) -> Response` | Reads each switch's local accounts with NXray's own account and shows the user's Switch accounts page | the `/users/switch` routes | v0.2.0 |
| `read_accounts` | `(request, connection) -> tuple[list[SwitchAccount] \| None, str \| None]` | A switch's local accounts read with NXray's own account, or why not | `render_user_switch`, `user_switch_link`, `routes/users._render_users` | v0.2.0 |
| `user_switch_create` | `(request, username, csrf, user_id, switch_id, password, confirm_password, admin_user, admin_password, confirm_roles) -> Response` | `POST /users/switch/create`: makes an existing user's account on one switch; the password typed becomes the NXray one too | router | v0.2.0 |
| `user_switch_link` | `(request, username, csrf, user_id, switch_id, account_name) -> Response` | `POST /users/switch/link`: links an account already on the switch; changes nothing there | router | v0.2.0 |
| `user_switch_password` | `(request, username, csrf, user_id, password, confirm_password, admin_user, admin_password) -> Response` | `POST /users/switch/password`: one new password for NXray and every linked switch account, both sides' rules checked first; opens a locked account; a switch that refuses stays out of step | router | v0.2.0 |
| `user_switch_roles` | `(request, username, csrf, user_id, switch_id, admin_user, admin_password) -> Response` | `POST /users/switch/roles`: gives the switch account the role its NXray role maps to; other roles stay | router | v0.2.0 |
| `user_switch_lock` | `(request, username, csrf, user_id, switch_id, admin_user, admin_password, confirm) -> Response` | `POST /users/switch/lock`: a random password nobody knows, saved so a restart keeps it locked | router | v0.2.0 |
| `user_switch_remove` | `(request, username, csrf, user_id, switch_id, admin_user, admin_password, confirm) -> Response` | `POST /users/switch/remove`: removes the account from the switch and the link; the NXray user stays | router | v0.2.0 |
| `user_switch_unlink` | `(request, username, csrf, user_id, switch_id) -> Response` | `POST /users/switch/unlink`: forgets the link; the switch is not touched | router | v0.2.0 |
| `create_with_switches` | `(request, username, user, password, switch_ids, admin_user, admin_password) -> tuple[list[str], list[str]]` | After an NXray user was added with switches ticked: makes its account on each; what was made, and what was not and why | `users_create` | v0.2.0 |
| `switch_account_create` | `(request, username, csrf, account_name, password, confirm_password, role, switches, admin_user, admin_password, confirm_switch) -> Response` | `POST /users/switch-account/create`: a local account on the ticked switches with no NXray user, checked on the switch's side first; the role is an NXray role's switch roles | router | v0.2.0 |
| `switch_account_delete_page` | `(request, name, switch_id, username) -> Response` | `GET /users/switch-account/delete`: every switch that has the account, who it is linked to there, and the confirm form | router | v0.2.0 |
| `switch_account_delete` | `(request, username, csrf, name, switches, admin_user, admin_password, confirm) -> Response` | `POST /users/switch-account/delete`: deletes a local account from the ticked switches; a linked NXray user stays, only the link goes | router | v0.2.0 |
| `render_switch_account_delete` | `(request, username, name, *, ticked=None, error=None, notice=None, status_code=200) -> Response` | The delete-a-switch-account page | `switch_account_delete_page`, `switch_account_delete` | v0.2.0 |
| `delete_on_switches` | `(request, username, name, connections, admin_user, admin_password) -> tuple[list[str], list[str]]` | Removes the account from each switch and any link to an NXray user there; what went and what stayed with why | `switch_account_delete`, `user_delete` | v0.2.0 |
| `user_delete_page` | `(request, user_id, username) -> Response` | `GET /users/delete`: what deleting an NXray user takes with it, with their linked switch accounts to tick | router | v0.2.0 |
| `user_delete` | `(request, username, csrf, user_id, switches, admin_user, admin_password, confirm) -> Response` | `POST /users/delete`: deletes the ticked switch accounts first, then the NXray user; a refusing switch keeps the user | router | v0.2.0 |
| `render_user_delete` | `(request, username, user_id, *, error=None, status_code=200) -> Response` | The delete-an-NXray-user page | `user_delete_page`, `user_delete` | v0.2.0 |
| `own_session` | `(request, target) -> str \| None` | This session's id when the target is the signed-in account, so a new password leaves it signed in | `routes/users`, `user_switch_create`, `user_switch_password` | v0.1.0 |
| `switch_ids` | `(values) -> list[int]` | The ticked switches of the Add an account form, as ids | `users_create` | v0.2.0 |
| `users_2fa_off` | `(request, username, csrf, user_id) -> Response` | `POST /users/2fa-off`: an admin turns off someone else's two-factor, no code needed | router | v0.1.0 |
| `users_disable` | `(request, username, csrf, user_id, disabled) -> Response` | `POST /users/disable`: disables (signs out) or enables an account; not your own | router | v0.1.0 |
| `users_page` | `(request, username) -> Response` | `GET /users`, every account, admin only | router | v0.1.0 |
| `users_password` | `(request, username, csrf, user_id, new_password, confirm_password) -> Response` | `POST /users/password`: an admin sets an account's password and signs it out | router | v0.1.0 |
| `users_role` | `(request, username, csrf, user_id, role) -> Response` | `POST /users/role`; not your own, never the last active admin | router | v0.1.0 |
| `static_mac_add` | `(request, username, csrf, mac, vlan, where, confirm) -> Response` | `POST /neighbors/static`: asks to confirm, then adds a static MAC address on a front port or dropped | router | v0.1.0 |
| `static_mac_remove` | `(request, username, csrf, mac, vlan, confirm) -> Response` | `POST /neighbors/static/remove`: asks to confirm, then removes a static entry the table shows | router | v0.1.0 |
| `vlan_create` | `(request, username, csrf, vlan_id, name) -> Response` | `POST /vlans/create`; refuses a VLAN that exists | router | v0.1.0 |
| `vlan_delete` | `(request, username, csrf, vlan_id, confirm) -> Response` | `POST /vlans/delete`: refuses VLAN 1, a VLAN with a VLAN interface and a VLAN a port uses, else asks to confirm, then deletes | router | v0.1.0 |
| `vlan_rename` | `(request, username, csrf, vlan_id, name) -> Response` | `POST /vlans/rename`; not VLAN 1 | router | v0.1.0 |
| `vlans_page` | `(request, username) -> Response` | `GET /vlans`, every VLAN and the ports using it | router | v0.1.0 |

## `app/tls.py` — built-in HTTPS

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `current_certificate` | `(tls_dir) -> CertificateInfo \| None` | The certificate nginx serves, read from disk | `routes/settings_page` | v0.1.0 |
| `ensure_certificate` | `(tls_dir) -> bool` | Makes a self-signed certificate and key (EC P-256, ten years) unless both exist | `tls.main` | v0.1.0 |
| `install_certificate` | `(tls_dir, cert_pem, key_pem) -> tuple[CertificateInfo, bool]` | Checks, stores and loads an uploaded pair; the bool is whether nginx was told to load it; raises `CertificateError` | `routes/settings_page.settings_certificate` | v0.1.0 |
| `main` | `() -> int` | Entrypoint helper: prints `http`, or prepares the certificate and nginx's config and prints `https` | `docker/entrypoint.sh` (`python -m app.tls`) | v0.1.0 |
| `reload_nginx` | `(pid_file=NGINX_PID_FILE) -> bool` | Sends nginx SIGHUP so it loads the new certificate | `install_certificate` | v0.1.0 |
| `validate_certificate_pair` | `(cert_pem, key_pem) -> CertificateInfo` | Raises `CertificateError` unless the certificate (chain allowed) and unencrypted key match and are in date | `install_certificate` | v0.1.0 |
| `write_nginx_config` | `(https_port, tls_dir, template, target, listen_address="") -> None` | nginx's config from `docker/nginx.conf.template`, its two ports on `listen_address` only (every address when empty) | `tls.main` | v0.1.0 |

## `app/healthcheck.py` — the container health check

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `https_enabled` | `() -> bool` | `NXRAY_ENABLE_HTTPS` read by `config.env_bool`, so a value the app refuses is also refused here | `healthcheck.main` | v0.1.0 |
| `main` | `() -> int` | 0 when `/healthz` answers, over HTTPS through nginx when that is on | Dockerfile `HEALTHCHECK` | v0.1.0 |

## `app/totp.py` — two-factor codes

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `code_at` | `(secret_b32, step) -> str` | The six-digit code for one 30-second step (tests) | tests | v0.1.0 |
| `generate_backup_codes` | `() -> list[str]` | Ten one-time codes as XXXXX-XXXXX | `users.confirm_two_factor`, `users.new_backup_codes` | v0.1.0 |
| `generate_secret` | `() -> str` | A new random base32 key | `users.begin_two_factor` | v0.1.0 |
| `hash_backup_code` | `(code) -> str` | SHA-256 of a backup code, case, spaces and dash ignored | `users` | v0.1.0 |
| `matching_step` | `(secret_b32, code, *, at=None) -> int \| None` | The step a typed code belongs to, one step either side of now | `users.confirm_two_factor`, `users.check_second_factor` | v0.1.0 |
| `provisioning_uri` | `(secret_b32, username) -> str` | The `otpauth://` text in the QR code | `routes/users` | v0.1.0 |
| `qr_svg` | `(text) -> str` | A QR code as inline `<svg>` (segno) | `routes/users` | v0.1.0 |
| `spaced_secret` | `(secret_b32) -> str` | The key in groups of four, for typing by hand | `routes/users` | v0.1.0 |
| `time_step` | `(at=None) -> int` | The 30-second step a moment falls in | `matching_step`, tests | v0.1.0 |

## `app/users.py` — NXray's own accounts

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `authenticate` | `(conn, username, password) -> User \| None` | Checks a sign-in in constant time; raises `AccountDisabled` for the right password on a disabled account | `routes/auth.login_submit` | v0.1.0 |
| `bootstrap_admin` | `(conn, admin_user, admin_password_hash) -> bool` | Makes the nxray.env account the first admin, only while there are no accounts | `main.lifespan` | v0.1.0 |
| `begin_two_factor` | `(conn, user_id, secret_key) -> str` | Stores a new two-factor key (encrypted), still off; refused while it is on | `routes/users.account_2fa_setup` | v0.1.0 |
| `check_new_password` | `(password, confirm) -> None` | Raises `UserError` unless a new password is long enough and typed twice the same | `create_user`, `routes/users`, `resetpw.main` | v0.1.0 |
| `check_second_factor` | `(conn, user, code, secret_key) -> str \| None` | `"app"` or `"backup"` for a right code, each usable once; None for wrong | `routes/auth.login_2fa_submit` | v0.1.0 |
| `confirm_two_factor` | `(conn, user_id, code, secret_key, *, keep_session=None) -> list[str] \| None` | Turns two-factor on for a right code, returns ten backup codes, signs out other sessions | `routes/users.account_2fa_confirm` | v0.1.0 |
| `create_user` | `(conn, username, password, confirm, role) -> User` | Adds an account after checking name, role and password | `routes/users.users_create` | v0.1.0 |
| `get_user` | `(conn, username) -> User \| None` | An account by name, case ignored | `dependencies.current_account`, `routes/users`, `resetpw.main` | v0.1.0 |
| `get_user_by_id` | `(conn, user_id) -> User \| None` | An account by id | `routes/users`, the setters below | v0.1.0 |
| `list_users` | `(conn) -> list[User]` | Every account, oldest first | `routes/users.users_page` | v0.1.0 |
| `new_backup_codes` | `(conn, user_id) -> list[str]` | Ten new backup codes; the old ones stop working | `routes/users.account_2fa_codes` | v0.1.0 |
| `set_disabled` | `(conn, user_id, disabled) -> User` | Disables (and signs out) or enables an account; keeps the last active admin | `routes/users.users_disable`, `resetpw.main` | v0.1.0 |
| `check_can_delete` | `(conn, user_id) -> User` | The account, or UserError when it is gone or is the only active admin | `delete_user`, `routes/switch_accounts.user_delete` | v0.2.0 |
| `delete_user` | `(conn, user_id) -> User` | Deletes an account, its links to switch accounts and its sessions; keeps the last active admin | `routes/switch_accounts.user_delete` | v0.2.0 |
| `set_password` | `(conn, user_id, password, *, keep_session=None) -> None` | Stores a new password and signs the account out everywhere but `keep_session` | `routes/users`, `resetpw.main` | v0.1.0 |
| `set_role` | `(conn, user_id, role) -> User` | Changes an account's role; keeps the last active admin | `routes/users.users_role` | v0.1.0 |
| `turn_off_two_factor` | `(conn, user_id) -> User` | Turns two-factor off and forgets the key and backup codes | `routes/users`, `resetpw.main` | v0.1.0 |
| `two_factor_secret` | `(user, secret_key) -> str \| None` | The key in plain text, None if missing or unreadable | `users.check_second_factor`, `routes/users.account_2fa_confirm` | v0.1.0 |

`ROLES` is the three roles, `ROLE_HELP` says what each may do in words, and
`User.can_change` / `User.is_admin` are what the route guards test.
`User.backup_codes_left` is how many unused backup codes an account has.

## `app/switch_accounts.py` — switch accounts for NXray users

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `bring_roles_in_step` | `(client, name, wanted) -> tuple[str, ...]` | Adds the wanted roles the account lacks and takes off the other roles NXray gives people; any other role stays | `routes/switch_accounts.user_switch_roles` | v0.2.0 |
| `check_switch_name` | `(name) -> str` | The NXray username as a switch account name, or `ValueError` naming the switch's rule (format, reserved names) | `routes/users.users_create`, `routes/switch_accounts` | v0.2.0 |
| `check_switch_side_password` | `(password) -> None` | Raises `ValueError` saying it is the switch's rule: letters and digits only, and its strength check | `routes/users.users_create`, `routes/switch_accounts` | v0.2.0 |
| `create_on_switch` | `(client, name, password, roles) -> None` | Makes the account, unless the switch already has one by that name (to be linked instead, never overwritten) | `routes/switch_accounts` | v0.2.0 |
| `get_link` | `(conn, user_id, switch_id) -> AccountLink \| None` | One user's account on one switch, as NXray last left it | `routes/switch_accounts` | v0.2.0 |
| `guard_account` | `(name, connection) -> None` | Refuses NXray's own account on that switch and the names the switch keeps for itself (its admin among them) | every switch account change | v0.2.0 |
| `list_links` | `(conn, *, user_id=None) -> list[AccountLink]` | Every link, or one user's | `routes/users`, `routes/switch_accounts` | v0.2.0 |
| `load_switch_accounts` | `(client) -> list[SwitchAccount]` | The switch's local accounts from `show user-account` | `create_on_switch`, `bring_roles_in_step`, `routes/switch_accounts.read_accounts` | v0.2.0 |
| `remove_from_switch` | `(client, name) -> None` | Removes a local account, or says the switch has none by that name | `routes/switch_accounts.delete_on_switches` | v0.2.0 |
| `lock_password` | `() -> str` | A random password nobody sees, which locks a switch account | `routes/switch_accounts.user_switch_lock` | v0.2.0 |
| `out_of_step` | `(user, link, connection) -> list[str]` | What differs between the NXray user and its switch account (role, password, disabled versus locked), in words | `routes/users`, `routes/switch_accounts` | v0.2.0 |
| `parse_user_accounts` | `(body) -> list[SwitchAccount]` | Every local account and its roles from `show user-account`, by name | `load_switch_accounts` | v0.2.0 |
| `remove_link` | `(conn, user_id, switch_id) -> None` | Forgets a link; the switch is not touched | `routes/switch_accounts` | v0.2.0 |
| `reserved` | `(name) -> bool` | True for a name NX-OS keeps for itself, or the switch's own admin account | `check_switch_name`, `guard_account`, the Users pages | v0.2.0 |
| `run_as_admin` | `(connection, admin_user, admin_password, change, *, secrets=(), transport=None) -> AccountChange` | Signs in with the admin login typed on the form, makes the change, saves the configuration; secrets scrubbed from every message; a failed save is returned, not raised | `routes/switch_accounts` | v0.2.0 |
| `save_link` | `(conn, user_id, switch_id, account_name, roles, *, password_set) -> None` | Records which switch account belongs to the user; refuses one another user has | `routes/switch_accounts` | v0.2.0 |
| `save_words` | `(change, connection) -> str` | What the page says about saving the switch configuration after a change (a restart undoes an unsaved one) | `routes/switch_accounts` | v0.2.0 |
| `switch_roles` | `(role, changes_on) -> tuple[str, ...]` | The switch roles for an NXray role: viewer network-operator, operator network-operator + nxray-ports (where changes are on), admin network-admin | `routes/users`, `routes/switch_accounts`, `out_of_step` | v0.2.0 |
| `update_link` | `(conn, user_id, switch_id, *, roles=None, password_set=False, locked=None) -> None` | Notes what NXray just changed on a linked account | `routes/switch_accounts` | v0.2.0 |

The commands come from `NxapiClient.create_person_account`,
`set_person_password`, `set_person_roles` and `remove_person_account`, kept
apart from `create_user` and `delete_user`, which exist only for NXray's own
account. Each takes only the roles in `PERSON_ROLES`. No switch password is
stored: `switch_accounts.password_set_at` and `users.password_changed_at` are
times, so out of step is worked out without one.

## `app/resetpw.py` — password reset from the command line

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `main` | `(argv=None) -> int` | Prompts for a new password for a named account, stores it, enables the account; with `--2fa-off`, turns off its two-factor instead | `python -m app.resetpw [--2fa-off] <username>` | v0.1.0 |

## `app/hashpw.py` — password hash helper

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `main` | `() -> int` | Prompts for a password, prints the env line with its hash | `python -m app.hashpw` | v0.1.0 |

## `app/update.py` — self-update

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `apply_update` | `(db_path) -> str \| None` | Marks an update running, starts the throwaway container that pulls and recreates, and watches it on a thread; an error text or `None` | `routes/settings_page.settings_update_apply` | v0.1.0 |
| `apply_switch_update` | `(db_path) -> str \| None` | `apply_update` for an NXray on the switch: starts the install tool's update and watches it on a thread; an error text or `None` | `routes/settings_page.settings_update_apply` | v0.4.0 |
| `check_for_updates` | `(conn, *, dev_build=False, on_switch=False) -> str` | Compares ghcr.io's digest for this container's tag with what runs, or, with betas on or a beta running, ranks the GitHub releases with `pick_target`; on the switch always the releases, and the newest one is stored for the page; `"available"`, `"current"` or why nothing was compared | `routes/settings_page.settings_update_check`, `settings_update_beta`, `start_background_checker` | v0.1.0 |
| `clear_result` | `(conn) -> None` | Forgets the last update result | `routes/settings_page.settings_update_dismiss` | v0.1.0 |
| `current_state` | `(conn) -> UpdateState` | The update row, with an old success hidden | `routes/settings_page`, `watch_update` | v0.1.0 |
| `update_on_offer` | `(conn) -> tuple[bool, str]` | Whether a newer NXray is on offer and its version, read only, false while an update runs | `dependencies.update_badge` | v0.5.0 |
| `deployed_digests` | `(image_id) -> set[str] \| None` | Registry digests of the image the container runs; `None` for an image built locally | `check_for_updates` | v0.1.0 |
| `deployment` | `() -> Deployment \| None` | Asks Docker what this container was made from and which compose project owns it | `check_for_updates`, `start_update` | v0.1.0 |
| `finish_pending_update` | `(conn, *, switch_log=None) -> None` | At start: an update still running means this is its replacement, so record success; on the switch, success only when the version chosen runs, else what the install tool printed | `main.lifespan` | v0.1.0 |
| `github_releases` | `() -> list[str] \| None` | The version names of NXray's published releases and betas from api.github.com, drafts left out; `None` on any failure | `check_for_updates` | v0.2.0 |
| `ghcr_digest` | `(tag) -> str \| None` | The digest ghcr.io has for a tag; `None` on any failure | `check_for_updates` | v0.1.0 |
| `is_beta` | `(text) -> bool` | Whether a version names a beta (`0.2.0-beta.1`) | `check_for_updates`, `routes/settings_page` | v0.2.0 |
| `own_container` | `() -> str` | The name Docker knows this container by (its hostname) | `deployment` | v0.1.0 |
| `parse_version` | `(text) -> Version \| None` | A sortable key for `0.2.0`, `v0.2.0` or `0.2.0-beta.3`: numbers first, a release above its betas; `None` for anything else | `pick_target`, `is_beta` | v0.2.0 |
| `pick_target` | `(running, releases, include_beta) -> Target \| None` | The tag to move to (`:beta` while a beta is ahead of the latest release and betas are on, else `:latest`) and its version; `None` unless it is newer than `running` | `check_for_updates` | v0.2.0 |
| `reap_stalled_update` | `(conn, *, on_switch=False) -> None` | Fails an update that never replaced the container (on the switch, this NXray) | `routes/settings_page` | v0.1.0 |
| `running_version` | `() -> str` | The version of the code in this container (`app.__version__`, which a beta image carries with its beta name) | `check_for_updates`, `routes/settings_page` | v0.2.0 |
| `set_include_beta` | `(conn, include) -> None` | Stores the **Include beta versions** choice; installs nothing | `routes/settings_page.settings_update_beta` | v0.2.0 |
| `start_background_checker` | `(settings) -> None` | Checks once a day on a thread; does nothing unless self-update is on or NXray runs on the switch | `main.lifespan` | v0.1.0 |
| `start_update` | `(conn) -> str \| None` | Refuses an image or container compose did not make, else marks the update running and launches the recreator with the chosen tag as `NXRAY_TAG` | `apply_update` | v0.1.0 |
| `start_switch_update` | `(conn, log_path) -> (Popen \| None, str \| None)` | Marks the update running and starts the install tool's `update --version <chosen>` as root through `sudo -n`, in its own session and a clean environment, its output in `log_path`; the process, or an error text | `apply_switch_update` | v0.4.0 |
| `watch_update` | `(db_path) -> None` | Waits for the recreator; records a failure (or a no-op success) if this container is still alive | `apply_update` | v0.1.0 |
| `switch_update_log` | `(data_dir) -> Path` | Where the install tool's output of an update on the switch is kept | `apply_switch_update`, `main.lifespan` | v0.4.0 |
| `watch_switch_update` | `(db_path, proc, log_path) -> None` | Waits for the tool and records a failure; a tool that works stops this NXray first | `apply_switch_update` | v0.4.0 |

## `app/live.py` — figures that refresh themselves

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `health_figures` | `(value) -> (cpu, memory)` | What the trail keeps of a dashboard reading: CPU and memory in use, in percent (None when not given) | `routes/live.live_dashboard` | v0.2.0 |
| `health_trail_chart` | `(trail, *, now, floor, stored=((), ())) -> ChartView` | The dashboard's CPU and memory chart of the last `TRAIL_CHART_SECONDS` (10 minutes), from the trail, with the `stored` one-a-minute samples wherever the trail has no reading within half a minute; says it fills in at each refresh when empty | `routes/dashboard`, `routes/live.live_dashboard` | v0.2.0 |
| `stored_health` | `(conn, switch_id, now) -> (cpu, memory)` | The stored one-a-minute CPU and memory samples of the dashboard chart's 10 minutes, for `health_trail_chart` | `routes/dashboard`, `routes/live.live_dashboard` | v0.4.0 |
| `health_trail_figures` | `(value) -> HealthFigures` | What the trail keeps of a dashboard reading for the History page's Live window: `health_figures` plus the power, fan speed and each temperature (deliberately not a change to `health_figures`, whose two numbers the Dashboard's chart and its tests use) | `routes/live.read_health` | v0.4.0 |
| `live_window_context` | `(request, period, url) -> dict` | The template variables of the Live window of the Traffic and History pages: the small answer to ask, and Refresh shown as Live for a browser set to Off; nothing for another range or a page shown after a form | `routes/traffic._render`, `routes/history.history_page` | v0.4.0 |
| `measure_rates` | `(previous, ports, now, *, longest=120) -> PortReading` | A reading of every port with In and Out also worked out from how far the byte counters moved since `previous`; a port that was down or whose counters were cleared keeps the switch's figure; no rate after a gap of over `longest` seconds | `routes/live.shared_readings`, `history.Sampler` | v0.2.0 |
| `port_figures` | `(reading) -> dict[str, PortFigures]` | What the trail keeps of one port reading: each port's state, the switch's averages and the measured rates (None without an earlier reading) | `routes/live.shared_readings` | v0.2.0 |
| `port_trail_chart` | `(trail, name, *, measured, now, floor) -> ChartView` | One port's In and Out over the last `TRAIL_CHART_SECONDS` (10 minutes) from the trail, measured (Live) or the switch's averages; a down port or an unmeasured reading leaves a gap | `routes/ports._render_port`, `routes/live.live_port` | v0.2.0 |
| `refreshes_whole_page` | `(method, path) -> bool` | True for a page shown by GET that reads the switch and nothing else changes on (VLANs, Traffic, Routing, Switch ...), which the Refresh box re-reads as a whole; a template global | `base.html`, `dependencies.share_switch_reads` | v0.2.0 |
| `shared_show_reads` | `(cache, floor, text_floor) -> share` | The function `nxapi.shared_reads` holds for one whole-page refresh: each switch, account and command is read at most once per floor (`text_floor` for printed text), a rejected command is remembered as rejected, and each caller gets its own copy | `dependencies.share_switch_reads` | v0.2.0 |
| `pick_interval` | `(choice, floor) -> int` | Seconds between refreshes for a picked choice, never below the floor; 0 for Off or anything unknown | tests; `live.js` repeats the rule in the browser | v0.2.0 |

| `trail_spacing` | `(trail, floor) -> float` | The usual gap between a trail's readings (the median, never below `floor`), so a chart breaks its line only at a real gap | `port_trail_chart`, `health_trail_chart` | v0.2.0 |

`PortReading` (class) is one reading: `ports` (the switch's 30 s averages), `live` (counter-based rates), `window` seconds between the two readings, `at`.

`LiveCache` (class) keeps the newest reading per (switch id, kind):
`get(switch_id, kind, floor, reader)` runs `reader(previous)` only when the
reading is older than `floor`, one read at a time per key, keeps the last good
value and waits longer after each failure; with `figures=`, each fresh reading
also puts `figures(value)` on the entry's trail, the last `TRAIL_SECONDS` kept in
memory only and handed back as `LiveAnswer.trail`. `trail(switch_id, kind)`
returns that trail without reading the switch or counting as someone watching
(for a page opened while another browser's refresh runs), and `latest(switch_id,
kind)` the newest good value the same way. `LIVE_CHOICES` is the
list shown in the top bar. Held in `app.state.live_cache`.

## `app/routes/live.py` — the refresh answers

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `live_neighbors` | `(request, username, q) -> Response` | `GET /live/neighbors`: who announces themselves, the busiest devices and the MAC table narrowed by `q`; ports and tables read at the slower clients pace | router, `live.js` | v0.2.0 |
| `live_port` | `(request, username, name, rates) -> Response` | `GET /live/port`: one port's state, rates, counters and devices; 204 for an unknown port | router, `live.js` | v0.2.0 |
| `live_ports` | `(request, username, show, color, port, rates) -> Response` | `GET /live/ports`: the Ports page's counts, front panel and port rows (no VLAN colouring) | router, `live.js` | v0.2.0 |
| `live_dashboard` | `(request, username, color="state") -> Response` | `GET /live/dashboard`: the dashboard's figures, strip of ports (coloured by `color`) and traffic cards alone, read through the cache (the ports at the floor, the dashboard reading at most every 10 s for a browser set to Off, since the page then refreshes by itself); 204 with no switch | router, `live.js` | v0.2.0 |
| `live_problem_message` | `(answer) -> str` | The banner for a failed read, saying the figures shown are older and when NXray tries again | `live_dashboard` | v0.2.0 |
| `read_health` | `(request, switch_id, target, floor) -> LiveAnswer` | The newest dashboard reading (CPU, memory, temperatures, fans, power) through the cache, shared by the Dashboard and the History page's Live window | `live_dashboard`, `history_live_view` | v0.4.0 |
| `read_port_answer` | `(request, switch_id, target, floor) -> LiveAnswer` | The newest reading of every port, with rates measured from the byte counters, through the cache | `shared_readings`, `history_live_view`, `live_dashboard`, `routes/dashboard.dashboard` | v0.4.0 |
| `read_port_channels` | `(request, switch_id, target) -> list[PortChannel]` | The switch's port-channels and members through the cache, read at most once a minute (`CHANNELS_SECONDS`); empty when the switch did not give them | `live_dashboard`, `routes/dashboard.dashboard` | v0.4.0 |
| `dashboard_traffic` | `(request, switch_id, trail, reading, channels, now) -> list[TrafficCard]` | The Dashboard's traffic cards from the ports trail and the stored minutes, each port's NXray label (or else its description) as its note and its link speed from the newest reading | `live_dashboard`, `routes/dashboard.dashboard` | v0.4.0 |
| `dashboard_ports` | `(request, switch_id, reading, color) -> Face \| None` | The Dashboard's strip of ports: every port on a compact front panel (`draw_face(compact=True)`) coloured by state or traffic, In and Out measured from the byte counters, each port linking to the Ports page with its side panel open; None without a reading | `live_dashboard`, `routes/dashboard.dashboard` | v0.4.3 |
| `strip_mode` | `(value) -> str` | A valid colour for the Dashboard's strip (`STRIP_MODES`: state or traffic); `state` for anything else | `dashboard_ports`, `live_dashboard`, `routes/dashboard.dashboard` | v0.4.3 |
| `dashboard_query` | `(color, *, keep=False) -> str` | The Dashboard strip's colour as a query string, left out at the one it opens with unless `keep` (for the buttons that pick it) | `live_dashboard`, `routes/dashboard.dashboard`, `_dashboard_live.html`, `_traffic_cards.html` | v0.4.3 |
| `history_live_view` | `(request, connection, target, now) -> dict` | The History page's Live window: its charts (the trails plus the stored minutes before them), when the switch was last read and why the newest read failed | `routes/history.history_page`, `live_history` | v0.4.0 |
| `live_history` | `(request, username) -> Response` | `GET /live/history`: the History page's Live window charts alone; 204 with no switch | router, `live.js` | v0.4.0 |
| `live_traffic` | `(request, username) -> Response` | `GET /live/traffic`: the Traffic page's VLAN cards for the Live window, from the sFlow collector's memory and the stored minutes; the switch is not asked | router, `live.js` | v0.4.0 |
| `shared_readings` | `(request, switch_id, target, ports_floor=None) -> (LiveAnswer, NeighborView \| None)` | The newest port reading and neighbour/MAC reading through the cache, shared by every live page; `ports_floor` slows the port read for pages that need it less often | `live_ports`, `live_port`, `live_neighbors` | v0.2.0 |
| `no_cache` | `(response) -> Response` | Marks a response not to be stored by the browser | `live_dashboard` | v0.2.0 |

## `app/page_reads.py` — recent switch answers for the pages a person opens

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `lifetime` | `(command: str, seconds: int) -> int` | How many seconds the answer to a show command is kept: `seconds` for the listed whole-switch and per-port reads, longer for `show version`, 0 for everything else (counters, running figures, state a page is opened to look at) | `page_reads.PageReads` | v0.3.0 |

`PageReads` keeps the answers per switch, account and command; `reader(seconds, ages)` is the function `nxapi.page_reads` holds for one page being opened (it adds how old the oldest answer it used was to `ages`, for the top bar's "read N seconds ago"), asking the switch only for the commands it has no recent answer to and handing each page its own copy. `clear()` forgets everything (a form sent, a browser reload). Held in `app.state.page_reads`; the lifetime is `NXRAY_PAGE_READ_SECONDS`.

## `app/switch_health.py` — the Health check

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `check_ntp` | `(reading, config) -> Check` | NTP is set and the clock follows it: fail with no server, warning with a server the clock does not follow yet | `run_checks` | v0.5.0 |
| `check_logging` | `(reading, config) -> Check` | A logging server is set (warning when none) | `run_checks` | v0.5.0 |
| `check_telnet` | `(reading, config) -> Check` | Telnet is off, from `show feature` or the `feature telnet` line (fail when on) | `run_checks` | v0.5.0 |
| `check_snmp` | `(reading, config) -> Check` | No SNMP v1/v2c community is a default name (`DEFAULT_COMMUNITIES`, fail) or can change the switch (warning) | `run_checks` | v0.5.0 |
| `check_saved` | `(reading, config) -> Check` | The running and saved configurations are the same (`config_tools.config_diff`; warning when not) | `run_checks` | v0.5.0 |
| `check_banner` | `(reading, config) -> Check` | A login banner is set (warning when none) | `run_checks` | v0.5.0 |
| `check_password_rules` | `(reading, config) -> Check` | The password strength check is on (fail on `no password strength-check`) | `run_checks` | v0.5.0 |
| `check_unused_ports` | `(reading, config) -> Check` | Ports with no link are shut down and not left in VLAN 1 (warning otherwise) | `run_checks` | v0.5.0 |
| `check_spanning_tree` | `(reading, config) -> Check` | A bridge priority is set (`spanning_tree.parse_stp_config`; warning when none) | `run_checks` | v0.5.0 |
| `check_two_factor` | `(reading, config) -> Check` | Every NXray admin has two-factor sign-in on (warning naming those without) | `run_checks` | v0.5.0 |
| `run_checks` | `(reading) -> list[Check]` | Every check, in the order the page lists them | `routes/switch_health.health_check_page`, `history.Sampler._watch_health` | v0.5.0 |
| `summarize` | `(checks, checked_at) -> Summary` | The totals of one run and the titles of the failing checks | the same two | v0.5.0 |
| `admin_accounts` | `(users) -> list[tuple[str, bool]]` | The admins that can sign in, each with whether two-factor is on | the same two | v0.5.0 |
| `load_reading` | `(client, admins, running=None, ports=None) -> Reading` | Read what the checks need (NTP, features, saved configuration, and the configuration and ports when the caller has none); what the switch refuses stays `None` | the same two | v0.5.0 |
| `store_summary` | `(conn, switch_id, summary) -> None` | Keep the totals of the latest run for a switch | the same two | v0.5.0 |
| `load_summary` | `(conn, switch_id) -> Summary \| None` | The totals of the latest run; `None` before the first | `dashboard_attention.health_attention`, `refresh_due` | v0.5.0 |
| `refresh_due` | `(conn, switch_id, now) -> bool` | Whether the sampler's background run is due (`REFRESH_SECONDS`) | `history.Sampler._watch_health` | v0.5.0 |
| `health_check_page` | `(request, username) -> Response` | `GET /health-check`: reads the switch, runs the checks, stores the totals and lists each with where to fix it | the router | v0.5.0 |
| `health_attention` | `(conn, switch_id) -> Attention \| None` | The Needs attention line for failing Health checks, kept under their titles | `dashboard_attention.needs_attention` | v0.5.0 |

## `app/history.py` — history

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `bucket_seconds` | `(span: int) -> int` | How wide one chart point is: a minute at least, and at most 500 points | `system_charts`, `port_charts` | v0.1.0 |
| `build_rows` | `(environment, resources, ports, previous_totals) -> (rows, totals)` | The rows one sample stores; a port's errors and link resets as the increase since the last sample (`PORT_ERRORS`, `PORT_RESETS`; the totals keep link resets under `RESETS_KEY` + the port's name) | `Sampler.sample_switch` | v0.1.0 |
| `chart_view` | `(title, lines, *, start, end, bucket, fmt, summarize=None, note="", empty=..., zero_based=True, y_max=None, anchor="") -> ChartView` | One chart's card: the SVG with a legend (now and highest unless `summarize` says otherwise), or the `empty` words when no line has a point | `system_charts`, `port_charts`, `vlan_charts`, `live.port_trail_chart`, `live.health_trail_chart` | v0.2.0 |
| `fill_zeros` | `(points, start, end, bucket) -> list` | Every bucket of a range, 0 where there is no point | `port_charts` | v0.1.0 |
| `last_sample_time` | `(conn, switch_id) -> float \| None` | When a switch's newest row was stored | `routes/history.history_page`, `latest_vlan_traffic` | v0.1.0 |
| `latest_vlan_traffic` | `(conn, switch_id, *, now, max_age) -> dict[int, (in, out)]` | Each VLAN's estimated traffic in a switch's newest sample; empty when that sample is older than `max_age` | `routes/vlans._vlan_traffic` | v0.2.0 |
| `percent_text` | `(value: float) -> str` | An axis value in percent, at most one decimal: `45.56` -> `45.6%` | the charts | v0.2.0 |
| `port_charts` | `(conn, switch_id, port, key, now) -> list[ChartView]` | One port's traffic and errors charts for a range | `routes/ports._render_port` | v0.1.0 |
| `recent_totals` | `(conn, switch_id, metric, *, since, now) -> dict[str, float]` | Each item's rows of a count (errors, link resets) added up over a time, items with none left out | `dashboard_attention.needs_attention` | v0.4.3 |
| `purge` | `(conn, now, keep_days=30) -> int` | Deletes every switch's rows older than the retention; how many went | `start_sampler` | v0.1.0 |
| `rate_text` | `(value: float) -> str` | An axis rate: `500000000` -> `500 Mb/s` | the charts | v0.2.0 |
| `range_key` | `(value) -> str` | A valid `?range=` name; the default for anything else | `routes/history`, `routes/ports` | v0.1.0 |
| `page_range_key` | `(value) -> str` | The `?range=` of the Traffic and History pages: the Live window when none is given, otherwise as `range_key` | `routes/history`, `routes/traffic` | v0.4.0 |
| `range_seconds` | `(key) -> int` | How many seconds back a range reaches, the Live window (40 minutes) included | `system_charts`, `port_charts`, `vlan_charts`, `sflow.vlan_cards` | v0.4.0 |
| `stitch` | `(older, newer) -> list[Point]` | `older` up to where `newer` begins, then `newer`: the Live window's stored part followed by its in-memory part | `live_history`, `sflow.vlan_cards` | v0.4.0 |
| `fill_gaps` | `(older, newer, reach) -> list[Point]` | `newer` plus the points of `older` with no point of `newer` within `reach` seconds, in time order: the stored samples also fill a hole in the middle of the in-memory part | `live.health_trail_chart` | v0.4.0 |
| `vlan_chart_views` | `(found, common) -> list[ChartView]` | The two Traffic per VLAN charts from each VLAN's points by metric, the busiest in the same colours on both | `vlan_charts`, `live_history.live_vlan_charts` | v0.4.0 |
| `read_series` | `(conn, switch_id, metric, *, start, end, bucket, item=None, total=False) -> dict` | A switch's rows of a metric averaged (or added up) into buckets, by item | `system_charts`, `port_charts` | v0.1.0 |
| `record` | `(conn, switch_id, moment, rows) -> None` | Stores one sample's rows for a switch | `Sampler.sample_switch` | v0.1.0 |
| `start_sampler` | `(settings, transport, alert_transport=lambda: None, sflow_collector=None, snapshots=None, rereads=None) -> Event \| None` | Samples on a thread every `NXRAY_HISTORY_INTERVAL` seconds, checking the alerts against each sample and purging hourly, and reads at once any switch `rereads` asks for; `None` when history is off | `main.lifespan` | v0.1.0 |
| `system_charts` | `(conn, switch_id, key, now) -> list[ChartView]` | The History page's charts of a switch for a range | `routes/history.history_page` | v0.1.0 |
| `vlan_charts` | `(conn, switch_id, key, now) -> list[ChartView]` | Each VLAN's estimated traffic in and out for a range, the busiest `MAX_VLAN_LINES` VLANs in the same colours on both charts | `routes/history.history_page` | v0.2.0 |

`Sampler` (class) samples every switch in turn: `sample_once(now=None)` reads
each one and returns what failed in words (None when all went well), and
`sample_switch(switch_id, now=None)` reads one. It keeps each switch's error and
link-reset totals, its previous port reading and `alerts.AlertMonitor` apart: each port's
stored In and Out are what its byte counters moved since the previous sample
(`measure_rates`), the switch's 30-second average only when there is no
usable previous sample.

## `app/traffic.py` — traffic per device and per VLAN, estimated

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `busiest_devices` | `(traffic, limit=10) -> list[DeviceTraffic]` | The devices with the most traffic, busiest first; idle ones left out | `routes/neighbors._render` | v0.2.0 |
| `device_traffic` | `(ports, neighbors) -> dict[str, DeviceTraffic]` | By MAC address: every device alone on an access port that is up, with that port's rates as its own | `load_device_traffic`, `routes/ports` | v0.2.0 |
| `load_device_traffic` | `(client, neighbors) -> dict[str, DeviceTraffic]` | `device_traffic` with the ports read fresh (`show interface` only); empty when the switch refuses it | `routes/neighbors._read` | v0.2.0 |
| `port_device` | `(port, devices) -> (MacEntry \| None, str)` | The one device a port's traffic belongs to, or why there is none (trunk, port-channel, several addresses) in words | `device_traffic`, `routes/ports._render_port` | v0.2.0 |
| `vlan_traffic` | `(ports) -> dict[int, VlanTraffic]` | By VLAN: the access ports that are up, added up; trunks and routed ports left out | `history.build_rows` | v0.2.0 |

These are estimates from per-port counters; what each leaves out is in
[Traffic per VLAN and per device](traffic.md). `DeviceTraffic` names the rates
from the device's side (it *sends* what comes in on the port).

## `app/sflow.py` — the sFlow collector: traffic per VLAN and per device, measured

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `agent_addresses` | `(connections) -> dict[str, int]` | Which agent address is which switch, from (id, host, stored agent): the stored agent, else the host when it is an IP address | `load_agents` | v0.2.0 |
| `sender_addresses` | `(connections) -> dict[str, int]` | Every address a switch's sFlow datagrams may be sent from: its stored agent and its NX-API host, when they are IP addresses | `load_agents` | v0.3.0 |
| `decode_datagram` | `(data: bytes) -> Datagram` | One sFlow version 5 datagram's flow samples (formats 1 and 3: raw header, Ethernet frame and extended switch records), bounds-checked; raises `SflowError` | `SflowCollector.receive` | v0.2.0 |
| `device_label` | `(item) -> str` | A device item in words (`Other devices` for the left-over) | the Traffic page | v0.2.0 |
| `item_series` | `(conn, switch_id, kind, items, *, start, end, bucket) -> dict` | Each item's traffic in bits per second per bucket, 0 for quiet buckets between its first and last | `sflow_charts`, `vlan_cards` | v0.2.0 |
| `latest_minute` | `(conn, switch_id) -> float \| None` | When a switch's newest stored minute began | `routes/traffic` | v0.2.0 |
| `load_agents` | `(db_path) -> tuple[dict[str, int], dict[str, int]]` | `agent_addresses` and `sender_addresses` for every stored switch | `run_collector`, `routes/traffic` | v0.2.0 |
| `minute_rows` | `(switch_id, minute, totals) -> list[SflowRow]` | One minute's rows: every VLAN, the busiest `MAX_DEVICES_PER_MINUTE` devices each way, the rest as `other` | `SflowCollector.drain` | v0.2.0 |
| `parse_frame_header` | `(header: bytes) -> dict` | MAC addresses, 802.1Q VLAN and IPv4 or IPv6 addresses from the first bytes of an Ethernet frame | `decode_datagram` | v0.2.0 |
| `purge_sflow` | `(conn, now, keep_days) -> int` | Deletes rows older than `NXRAY_SFLOW_KEEP_DAYS` | `run_collector` | v0.2.0 |
| `run_collector` | `(sock, collector, db_path, keep_days, stop, clock=time.time) -> None` | The listener's loop: receive, write the minutes that are over every 10 s, look the switches up again every 30 s, purge hourly; writes what is left when stopped | `start_collector` | v0.2.0 |
| `sflow_charts` | `(conn, switch_id, key, now, mac="") -> list[ChartView]` | One device's sends and receives over a range when `mac` is given, else none | `routes/traffic` | v0.2.0 |
| `start_collector` | `(port, collector, db_path, keep_days, address="") -> Event \| None` | Listens on UDP `port` on a thread, on `address` only (every address when empty); None when the port is 0 or cannot be opened (logged) | `main.lifespan` | v0.2.0 |
| `store_rows` | `(conn, rows) -> None` | Adds rows to `sflow_traffic`; a minute written twice adds up | `run_collector` | v0.2.0 |
| `top_items` | `(conn, switch_id, kind, *, start, end, limit=20) -> list[TopItem]` | The busiest VLANs or devices over a range, with their average in bits per second | `sflow_charts`, `vlan_cards`, `routes/traffic` | v0.2.0 |
| `vlan_cards` | `(conn, switch_id, key, now, collector=None) -> list[VlanCard]` | A card per busiest VLAN over a range, busiest first: latest, highest and average figures and a filled-area chart; the Live window is drawn from `collector.recent_vlans` with the stored minutes before it | `routes/traffic`, `routes/live.live_traffic` | v0.2.0 |
| `vlan_label` | `(item) -> str` | `VLAN 10`, or `VLAN not given` | the Traffic page, `vlan_cards` | v0.2.0 |

`SflowCollector` (class, `app.state.sflow_collector`) adds samples up in memory
per switch and minute: `receive(data, now=None)` counts a datagram only when its
agent address is one of NXray's switches (`set_agents`), else notes the address
(`unknown_agents()`); `drain(now, everything=False)` hands out the minutes that
are over; `status(switch_id)` is what was heard since NXray started. Kinds are
`VLAN` (`vlan`), `MAC_SENDS` (`mac_out`) and `MAC_RECEIVES` (`mac_in`).

It also keeps each VLAN's bytes per 10-second slot for the last 45 minutes (the
Traffic page's Live window): `recent_vlans(switch_id, now=None)` returns each
VLAN's bits per second at 10-second steps, every point the average of the 30
seconds up to it, as `RecentVlans(since, series)`.

## `app/sflow_ports.py` — which VLAN an untagged frame belongs to

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_port_vlans` | `(switchport, ifindex) -> dict[int, int]` | SNMP ifIndex -> the VLAN of an untagged frame on that port (an access port's VLAN, a trunk's native VLAN) from `show interface switchport` and `show interface snmp-ifindex`; routed ports have none | `load_port_vlans` | v0.2.0 |
| `load_port_vlans` | `(client) -> dict[int, int]` | `parse_port_vlans` over what the switch says now, in one request | `history.Sampler` | v0.2.0 |

## `app/sflow_switch.py` — sFlow on the switch

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `load_sflow_config` | `(client, *, management=False) -> SflowConfig` | `show feature` and `show port-channel summary`, then `show sflow` as text while the feature is on; with `management` also mgmt0's address from `show ip interface vrf all` (an NXray on the switch) | `routes/traffic._read` | v0.2.0 |
| `management_address` | `(body) -> str` | mgmt0's IPv4 address from `show ip interface vrf all`, "" when it has none | `load_sflow_config` | v0.4.0 |
| `parse_sflow_text` | `(text, port_channels=()) -> SflowConfig` | `show sflow`'s sampling rate, collector and VRF, port, agent and sampled ports and port-channels (ranges expanded); 0.0.0.0 reads as not set | `load_sflow_config` | v0.2.0 |
| `plan_sflow` | `(current, ports, form, *, own_addresses=()) -> SflowPlan` | Checks the setup form (addresses, VRF, port, rate, which ports) and keeps only what changes, with the confirm page's lines and warnings; a port in a port-channel is sampled through its port-channel; with `own_addresses` (an NXray on the switch) refuses a collector the switch cannot deliver to, with the reason | `routes/traffic.traffic_sflow_setup` | v0.2.0 |
| `sflow_form` | `(current, *, collector, agent, port, front=(), on_switch=False) -> dict` | The setup form filled with what the switch has, else with NXray's guesses; every front port sampled reads as "every front port"; on the switch install a switch sending to itself (or nowhere) gets VRF management and mgmt0's address as agent | `routes/traffic._render` | v0.2.0 |

## `app/charts.py` — SVG line charts

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `area_chart` | `(points, *, start, end, bucket, fmt, colour=0, label="") -> Markup` | One series as a short filled-area SVG from zero, the value axis on the right, breaking at gaps | `sflow.vlan_cards` | v0.2.0 |
| `in_out_chart` | `(ins, outs, *, start, end, bucket, fmt, label="", scale=None, ticks=4) -> Markup` | In as a filled area above the zero line and Out below it on one scale, the value axis on the right without minus signs, breaking at gaps (TrueNAS's network interface graphs); `scale` (highest In, highest Out) puts several charts on one scale; the chart fills the box CSS gives it, its text at the page's size (#154), `ticks` is about how many values the axis writes | `dashboard_traffic.traffic_cards` | v0.4.0 |
| `line_chart` | `(lines, *, start, end, bucket, fmt, zero_based=True, y_max=None, label="") -> Markup` | Draws lines over a time range as inline SVG, breaking a line where samples are missing | `history._chart` | v0.1.0 |
| `nice_ticks` | `(low, high, target=5) -> list[float]` | Round axis values covering a range | `line_chart` | v0.1.0 |
| `sparkline` | `(points, *, start, end, bucket, min_span, colour="s0", label="") -> Markup \| None` | One series as a small filled trend line with no axes, its scale widened to at least `min_span` so a steady figure draws flat, breaking at gaps; None for no points | `dashboard_tiles.health_tiles` | v0.4.3 |
| `time_label` | `(moment, step) -> str` | An axis label in the shown time zone: the clock time, or the date for a midnight or labels a day apart | `line_chart` | v0.1.0 |
| `time_ticks` | `(start, end) -> (list[float], int)` | Round times on the shown zone's clock to label an axis (at most seven) and the step between them | `line_chart` | v0.1.0 |

## `app/face.py` — the front-panel picture

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `channel_colours` | `(neighbors) -> dict[str, int]` | A colour number (0-7, repeating) per port-channel, in name order | `draw_face` | v0.1.0 |
| `color_mode` | `(value) -> str` | A valid `?color=` name; `state` for anything else | `draw_face`, `routes/ports.ports_page` | v0.1.0 |
| `detail_link` | `(name) -> str` | A port's own page, `draw_face`'s default link | `draw_face` | v0.1.0 |
| `device_lines` | `(devices: PortDevices) -> list[str]` | The tooltip lines for what is plugged into a port: neighbors, its port-channel, then up to three learned addresses with their makers | `tooltip` | v0.1.0 |
| `draw_face` | `(ports, mode, labels=None, vlan_names=None, neighbors=None, *, model="", link=detail_link, selected="", compact=False) -> Face` | The front panel as inline SVG, drawn as the switch's metal front: each port a link (`link(name)`) with a tooltip and a light that is lit while up; with `neighbors` the device's name next to each port; the model at the left; the `selected` port outlined; `compact` leaves out the room for device names (the Dashboard's strip); plus a legend with a count per colour | `routes/ports.render_ports_page`, `routes/live.live_ports`, `routes/live.dashboard_ports` | v0.1.0 |
| `panel_layout` | `(ports, left=12, *, bands=True) -> tuple[list[Cage], float, float]` | Where each port sits: pairs with the odd port on top, SFP cages in blocks of eight pairs (1-16, 17-32, 33-48), then QSFP cages (40 Gb/s or more, or broken out); plus width and height; without `bands`, no room above and below the cages for device names | `draw_face` | v0.1.0 |
| `port_colour` | `(port, mode, colours, vlan_names=None, channel="") -> tuple[str, str]` | A port's CSS classes and legend words in one colour mode | `draw_face` | v0.1.0 |
| `short_device_name` | `(name) -> str` | A neighbor's name without its domain or CDP serial | `draw_face`, `routes/ports` (the table) | v0.1.0 |
| `speed_class` | `(port) -> tuple[str, str]` | The CSS class and words (1G ... 100G) for the speed a port runs at; `f-none` without a link | `port_colour`, `routes/ports` (the table) | v0.1.0 |
| `tooltip` | `(port, label="", vlan_names=None, devices=None) -> str` | What hovering over a port shows, one fact per line | `draw_face` | v0.1.0 |
| `vlan_colours` | `(ports) -> dict[str, int]` | A colour number (0-7, repeating) per access VLAN in use, lowest first | `draw_face` | v0.1.0 |

The colours are CSS classes (`f-up`, `f-t2`, `f-vlan s3`, ...) in
`static/style.css`; the SVG carries no inline style, so the strict
Content-Security-Policy holds.

## `app/port_bulk.py` — one shared configuration for several ports

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `bulk_kinds` | `(form) -> set[str]` | Which kinds of change the shared form asks for: `port` (on/off, description), `vlans`, `settings`, `discovery`, `macs`; each needs its own switch on the Switch page | `check_bulk_form`, `plan_port`, `routes/ports.ports_bulk_change` | v0.2.0 |
| `change_summary` | `(port, action, description) -> tuple[str, str \| None]` | A change of one port's on/off or description in words, and a warning when turning off an up port | `plan_port`, `routes/ports.port_change` | v0.1.0 |
| `check_bulk_form` | `(form) -> dict[str, str]` | Checks what does not depend on the port (choices offered, description, VLAN numbers and list, storm levels, no VLANs with routed) and returns the form cleaned up; empty means leave as it is | `routes/ports.ports_bulk_change` | v0.2.0 |
| `empty_bulk_form` | `() -> dict[str, str]` | The shared form with every setting at "leave as it is" | `routes/ports.render_ports_page`, `form_from_port` | v0.2.0 |
| `form_from_port` | `(port, settings, vlans, discovery) -> dict[str, str]` | The shared form filled with one port's VLANs, settings and CDP/LLDP ("Start from port"); never on/off, description, address, or the speed of an up port | `routes/ports.ports_bulk_change` | v0.2.0 |
| `group_warnings` | `(plans) -> list[str]` | Each confirm-page warning once, naming the ports it is about | `routes/ports.ports_bulk_change` | v0.2.0 |
| `plan_bulk` | `(ports, names, form, *, view, settings, discovery, neighbors) -> tuple[list[PortPlan], list[str]]` | Plans the shared form for every ticked port, in front-panel order, and the ports already as asked; raises naming every port that cannot take it, so nothing is sent | `routes/ports.ports_bulk_change` | v0.2.0 |
| `plan_port` | `(port, form, *, view, settings, discovery, neighbors, port_names) -> PortPlan` | Plans the shared form for one port with the single-port planners (`plan_port_settings`, `plan_port_vlans`, `plan_port_discovery`, `plan_clear`): its steps (one request each, settings first so a layer change sets what the VLANs start from), lines, warnings and notes | `plan_bulk` | v0.2.0 |

Each `PortPlan.steps` entry is a `BulkStep` that calls one of the existing
`NxapiClient` methods (`configure_port_settings`, `configure_port_vlans`,
`set_port_discovery`, `configure_port`, `clear_learned_macs`), so the bulk
form sends nothing a port's own page could not, and the role NXray's
account is given already allows all of it. Not offered for several ports:
an IPv4 address (two ports cannot share one), the label and breakout.

## `app/port_labels.py` — port labels

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `get_labels` | `(conn, switch_id) -> dict[str, str]` | Every port's label on a switch, by port name | `routes/ports`, `history.Sampler` | v0.1.0 |
| `set_label` | `(conn, switch_id, port, label, username) -> str` | Checks and stores a label (empty removes it); returns what was stored | `routes/ports.port_label` | v0.1.0 |
| `validate_label` | `(text: str) -> str` | Trims a label; refuses over 64 characters or control characters (any other text is fine, the switch never sees it) | `set_label` | v0.1.0 |

## `app/neighbors.py` — neighbors, the MAC address table and ARP

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `cdp_enabled` | `(body) -> bool` | Whether CDP is on for the whole switch, from `show cdp global` | `load_neighbors`, `parse_neighbor_view` | v0.1.0 |
| `feature_enabled` | `(body, name: str) -> bool` | Whether `show feature` lists a feature as enabled | `load_neighbors`, `parse_neighbor_view` | v0.1.0 |
| `filter_macs` | `(macs, query: str) -> list[MacEntry]` | The MAC table entries matching a search: a VLAN number, a port (any spelling), part of a MAC address (any form) or of a maker's name | `routes/neighbors.neighbors_page` | v0.1.0 |
| `load_neighbors` | `(client) -> NeighborView` | The tables from one request of `NEIGHBOR_COMMANDS`, then the neighbor lists of whichever of CDP and LLDP is on | `routes/neighbors`, `try_load_neighbors` | v0.1.0 |
| `long_port_name` | `(name: str) -> str` | `Eth1/3` -> `Ethernet1/3`, `Po43` -> `port-channel43` | every parser here | v0.1.0 |
| `parse_aging_time` | `(body) -> int \| None` | Seconds a learned address is kept, from `show mac address-table aging-time` | `parse_neighbor_view` | v0.1.0 |
| `parse_arp` | `(body) -> list[ArpEntry]` | Every VRF's ARP entries from `show ip arp detail vrf all` | `parse_neighbor_view` | v0.1.0 |
| `parse_cdp_neighbors` | `(body) -> list[Neighbor]` | Neighbors from `show cdp neighbors detail` | `parse_neighbor_view` | v0.1.0 |
| `parse_lldp_neighbors` | `(body) -> list[Neighbor]` | Neighbors from `show lldp neighbors detail`, capability letters as words, "not advertised" as nothing | `parse_neighbor_view` | v0.1.0 |
| `parse_mac_table` | `(body) -> list[MacEntry]` | The MAC address table with each maker, by port then VLAN, the switch's own address last | `parse_neighbor_view` | v0.1.0 |
| `parse_neighbor_view` | `(feature, cdp_global, mac, aging, arp, channel, cdp=None, lldp=None) -> NeighborView` | Everything the Neighbors page shows, from the bodies | `load_neighbors` | v0.1.0 |
| `parse_port_channels` | `(body) -> list[PortChannel]` | Port-channels and their member ports from `show port-channel summary` | `parse_neighbor_view` | v0.1.0 |
| `load_port_channels` | `(client) -> list[PortChannel]` | Only the port-channels and their members, from `show port-channel summary` alone | `routes/live.read_port_channels` | v0.4.0 |
| `readable_duration` | `(value) -> str` | `PT1M41S` -> `1m 41s` | `parse_arp` | v0.1.0 |
| `try_load_neighbors` | `(client) -> NeighborView \| None` | Like `load_neighbors`, None when the switch refuses a command, so the Ports and port pages keep the rest | `routes/ports` | v0.1.0 |

`NeighborView.for_port(name)` gives a port's neighbors and the addresses
learned on it; for a port in a port-channel those are the port-channel's,
because the switch learns addresses on the bundle. `ips_of(mac)` looks a MAC
address up in the ARP table. With the lldp feature off every `show lldp`
command is an error, so the LLDP list is asked for only when it is on. The
LLDP field names come from Cisco's NX-API reference; LLDP has been off on the
switch NXray was built against.

## `app/neighbor_changes.py` — CDP and LLDP per port, and the MAC address table

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `aging_words` | `(seconds: int) -> str` | `1800` -> `1800 seconds (30 minutes)`, `0` -> never | `plan_mac_aging` | v0.1.0 |
| `describe_port_discovery` | `(port, change) -> tuple[list[str], list[str]]` | A port's CDP and LLDP change in words, plus a warning for each thing turned off | `routes/ports.port_discovery_change` | v0.1.0 |
| `load_port_discovery` | `(client, port, lldp_on) -> PortDiscovery \| None` | What one port does with CDP (and LLDP, while it is on), from one request; None when refused | `routes/ports` | v0.1.0 |
| `parse_cdp_interface` | `(body) -> bool \| None` | Whether CDP is on for the port in `show cdp interface <port>` | `load_port_discovery` | v0.1.0 |
| `parse_lldp_interface` | `(body) -> tuple[bool \| None, bool \| None]` | Sending and listening from `show lldp interface <port>`, wherever `tx_enabled` and `rx_enabled` sit | `load_port_discovery` | v0.1.0 |
| `plan_clear` | `(view, *, scope, ports, port="", vlan="", mac="") -> tuple[ClearRequest, list[str], list[str]]` | Clearing learned addresses (all, one port, one VLAN, one address), checked, with how many go and the relearn warning | `routes/neighbors.learned_macs_clear` | v0.1.0 |
| `plan_mac_aging` | `(view, text) -> tuple[int, list[str], list[str]]` | A new aging time, checked, in words; refuses the one in use | `routes/neighbors.mac_aging_change` | v0.1.0 |
| `plan_port_discovery` | `(current, *, cdp, lldp_transmit, lldp_receive, lldp_shown) -> DiscoveryChange` | The CDP and LLDP settings that differ from the port's; LLDP only when the page showed it | `routes/ports.port_discovery_change` | v0.1.0 |
| `plan_static_mac` | `(view, *, mac, vlan, where, vlan_ids, ports) -> tuple[StaticMac, list[str], list[str]]` | A new static entry checked against the switch's VLANs and front ports (or `drop`), with a warning when the address was learned elsewhere | `routes/neighbors.static_mac_add` | v0.1.0 |
| `plan_static_removal` | `(view, *, mac, vlan) -> tuple[StaticMac, list[str], list[str]]` | Removing a static entry the table shows, with the port or drop it was made with | `routes/neighbors.static_mac_remove` | v0.1.0 |
| `static_entries` | `(view) -> list[MacEntry]` | The static entries someone added, not the switch's own address | `routes/neighbors`, `plan_static_mac` | v0.1.0 |
| `static_target` | `(entry) -> str \| None` | Where a static entry sends traffic as NXray names it (a front port or `drop`); None for one NXray does not remove | `routes/neighbors`, `plan_static_removal` | v0.1.0 |

`PortDiscovery` holds a port's CDP and LLDP state; its LLDP values are None
while LLDP is off on the switch, when they can be neither read nor set. The
LLDP field names come from Cisco's guides; LLDP has been off on the switch
NXray was built against. Clearing learned addresses is not a configuration
change, so it leaves nothing to save.

## `app/port_channels.py` — port-channels and LACP

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `load_channels` | `(client) -> ChannelView` | Every port-channel with its ports and how they joined, the front ports, and while LACP is on each port's LACP rate, priority and partner and the switch's LACP priority; two requests at most | `routes/port_channels` | v0.1.0 |
| `parse_brief` | `(brief_body) -> tuple[list[str], frozenset[str], frozenset[str], set[str]]` | Front ports in panel order, those turned off, those up, and routed port-channels, from `show interface brief` | `load_channels` | v0.1.0 |
| `parse_channels` | `(summary_body, modes, descriptions, routed, lacp_ports=None, partners=None) -> list[Channel]` | The port-channels in `show port-channel summary`, with each member's state letter and what the other commands add | `load_channels` | v0.1.0 |
| `parse_descriptions` | `(description_body) -> dict[str, str]` | Interface -> description from `show interface description` | `load_channels` | v0.1.0 |
| `parse_lacp_ports` | `(lacp_interface_body) -> dict[str, tuple[str, int \| None]]` | Port -> (LACP rate, port priority) from `show lacp interface`; "Short" is fast | `load_channels` | v0.1.0 |
| `parse_modes` | `(database_body) -> dict[str, str]` | Port -> how it joined (`active`, `passive`, `on`) from `show port-channel database` | `load_channels` | v0.1.0 |
| `parse_partners` | `(lacp_neighbor_body) -> dict[str, Partner]` | Port -> the device at its other end (address, priority, port, flags) from `show lacp neighbor` | `load_channels` | v0.1.0 |
| `plan_add` | `(view, *, number, port, mode, fast_rate) -> tuple[Join, list[str], list[str]]` | One free port joining an existing port-channel the way its ports did | `routes/port_channels.channel_add` | v0.1.0 |
| `plan_channel_settings` | `(view, *, number, description, min_links) -> tuple[ChannelSettings, list[str], list[str]]` | A port-channel's description and LACP minimum links (empty keeps it); warns when the minimum takes it down | `routes/port_channels.channel_settings` | v0.1.0 |
| `plan_create` | `(view, *, number, ports, mode, fast_rate, description) -> tuple[Join, list[str], list[str]]` | A new port-channel from free front ports: a free number, LACP only while LACP is on, with the matching-settings and link-drop warnings | `routes/port_channels.channel_create` | v0.1.0 |
| `plan_delete` | `(view, *, number) -> tuple[int, list[str], list[str]]` | Deleting a port-channel; refuses one that still has ports, naming them | `routes/port_channels.channel_delete` | v0.1.0 |
| `plan_port_lacp` | `(view, *, port, rate, priority) -> tuple[PortLacp, list[str], list[str]]` | A member's LACP rate and port priority, only what differs; a rate change only while the port is off | `routes/port_channels.port_lacp` | v0.1.0 |
| `plan_remove` | `(view, *, port) -> tuple[str, list[str], list[str]]` | Taking a port out of its port-channel, warning when it carries traffic or is the last one | `routes/port_channels.channel_remove` | v0.1.0 |
| `plan_system_priority` | `(view, text) -> tuple[int, list[str], list[str]]` | The switch's LACP priority, warning that every LACP port-channel agrees on its ports again | `routes/port_channels.system_priority` | v0.1.0 |

A port-channel's LACP minimum links appears only in `show running-config`,
which NXray's role may not read, so its form has no current value.
NXray refuses to delete a port-channel that still has ports; the switch itself
would take them out silently.

## `app/port_reset.py` — resetting a port or a port-channel to its defaults

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `port_reset_summary` | `(port, settings, vlans) -> tuple[str, list[str]]` | The confirm line for resetting one port: everything it removes (description, VLANs, speed, MTU, FEC, flow control, storm control, layer, IP address), or that it is already a plain access port; a warning when it is up | `routes/ports.port_reset`, `plan_bulk_reset` | v0.2.0 |
| `plan_bulk_reset` | `(ports, names, view, settings) -> tuple[list[Port], list[str], list[str]]` | Every ticked port, in front-panel order, with one confirm line each and every warning once; `ValueError` naming any ticked port the switch does not have | `routes/ports.ports_reset_bulk` | v0.2.0 |
| `channel_reset_summary` | `(channel) -> tuple[str, list[str]]` | The confirm line for resetting a port-channel's own settings (its description); warns which member ports it affects and that they keep their channel-group membership | `routes/port_channels.channel_reset` | v0.2.0 |

`NxapiClient.reset_ports` and `reset_port_channel` (app/nxapi.py) send
`default interface <name>`; the role rule for it is `RESET_RULES`
(app/port_changes.py, `ROLE_VERSION` 16).

## `app/protocols.py` — routing protocols as data: fields, settings, scopes

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `check_value` | `(spec: Field, raw: str) -> str` | One field's value as the switch should get it (address, network, area, AS number, name, secret, interface, VRF, server name or address, domain, VRF to reach a server in, time of day, web address, IP SLA life and start time, an interface's IPv4 or IPv6 address with its prefix length, any interface by name to read its state, the page an HTTP probe fetches, an IPv4 address or any (0.0.0.0), a tunnel encryption key ID in hexadecimal, an SNMP object's dotted number, any MAC address, a number with a fraction, a hexadecimal number, a file on the switch or a server, ...), "" for an empty optional field; ValueError naming the field otherwise | `build_change` | v0.1.0 |
| `render` | `(template: str, values: dict[str, str]) -> str` | Fills a setting's line: `{name}` blanks, `[...]` parts dropped when a value inside is empty | `build_change` | v0.1.0 |
| `blanks` | `(template: str) -> set[str]` | The field names a template uses | `Setting`, `Scope` checks | v0.1.0 |
| `setting_pattern` | `(setting: Setting) -> re.Pattern` | The pattern of a setting's line as `show running-config` prints it, built from its template: each blank a named group, each `[...]` part optional | `find_setting_lines` | v0.5.0 |
| `find_setting_lines` | `(settings, config: str) -> list[FoundLine]` | Every top-level line of the configuration one of the settings makes, with its values; a `no` line of a setting that is on by default is found too, marked `off` | `system_settings.parse_system_config`, `system_settings.set_lines` | v0.5.0 |
| `found_values` | `(settings, lines) -> dict[str, dict[str, str]]` | The settings of one place that its indented lines (stripped) set, as values by setting key: what an instance of a place shows | `system_settings_access.access_instances`, `system_settings_access.fabric_instances`, `system_settings_monitor.monitor_instances` | v0.5.0 |
| `build_change` | `(protocol, scope_key, setting_key, action, ident, values) -> ProtocolChange` | The checked lines for one change (set, remove, create, delete), secrets masked in the labels, with a plain-words description | `routing_protocols.build_protocol_change` | v0.1.0 |
| `route_age` | `(value: str) -> str` | An age as the switch writes it (`P1DT13H30M23S`) in short words (`1d 13h 30m`) | `routing_protocols.parse_routes`, `protocols_bgp` | v0.1.0 |
| `table_rows` | `(body, table: str, row: str) -> list[dict]` | The rows of an NX-OS table, one row or many, also when the table is a list; deliberately not a change to `switch.rows` | `protocols_*` parsers, `routing_protocols.parse_routes` | v0.1.0 |
| `vrf_field` | `(optional=True) -> Field` | The VRF identity field protocol scopes share | `protocols_*` | v0.1.0 |
| `interface_field` | `() -> Field` | The interface identity field of interface scopes | `protocols_*` | v0.1.0 |
| `channel_field` | `() -> Field` | The port-channel identity field of the vPC page's port-channel scope (field kind `channel`: a port-channel number, written `port-channel20` or `po20`) | `vpc` | v0.2.1 |
| `port_field` | `() -> Field` | The port identity field of spanning-tree port scopes: a switched front port or port-channel (field kind `port`) | `spanning_tree` | v0.1.0 |
| `number_field` | `(name, label, low, high, hint="", optional=False) -> Field` | A whole number from `low` to `high` (None: no limit NXray knows of) | `system_settings_more`, `system_settings_access`, `system_settings_monitor`, `interface_settings_*` | v0.5.0 |
| `choice_field` | `(name, label, choices, hint="", optional=False) -> Field` | One of `choices`, sent as written | `system_settings_more`, `system_settings_access`, `system_settings_monitor`, `interface_settings_*` | v0.5.0 |
| `source_field` | `(name="source", label="Source interface") -> Field` | A field for an interface whose address a protocol uses, loopbacks included (BGP update source, PIM register source, MSDP connect source) | `protocols_bgp`, `protocols_multicast` | v0.1.0 |

## `app/routing_protocols.py` — the Routing protocols pages and the route table

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `protocol` | `(key: str) -> Protocol \| None` | The protocol a page key names | `routes/protocols`, `switch_save` | v0.1.0 |
| `build_protocol_change` | `(key, scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for a protocol named by its key | `NxapiClient.configure_protocol`, `routes/protocols.protocol_change` | v0.1.0 |
| `feature_command` | `(name: str) -> str` | The word typed after `feature` for a `show feature` name (`hsrp_engine` -> `hsrp`) | protocol pages | v0.1.0 |
| `parse_routes` | `(body) -> list[Route]` | Every route of `show ip route vrf all` or `show ipv6 route vrf all`, with its source, next hops, distance, metric and age | `load_overview` | v0.1.0 |
| `load_overview` | `(client) -> ProtocolsOverview` | Which protocols' features are on, and the route table; one request | `routes/protocols` | v0.1.0 |
| `load_protocol_page` | `(client, proto) -> ProtocolPage` | The features, layer 3 interfaces and VRFs in one request, then the protocol's own show commands when it is on | `routes/protocols` | v0.1.0 |
| `layer3_interfaces` | `(brief, members) -> tuple[str, ...]` | The VLAN interfaces up to Vlan254 and the routed front ports and port-channels in `show interface brief`, none in the management VRF | `load_protocol_page`, `load_pbr_page`, `load_itd_page`, `load_epbr_page`, `load_mpls_page`, `load_nat_page`, `nbm.load_nbm_page` | v0.2.1 |

## `app/protocols_ospf.py` — OSPF and OSPFv3 pages

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_ospf` | `(bodies: list[dict]) -> ProtocolView` | The OSPF page from show ip ospf / interface / neighbors / summary-address vrf all: processes, VRF parts, interfaces with prefilled values; neighbor, interface, area and summary tables | `OSPF.parse` (`routing_protocols.load_protocol_page`) | v0.1.0 |
| `parse_ospfv3` | `(bodies: list[dict]) -> ProtocolView` | The OSPFv3 page from show ospfv3 / interface / neighbors vrf all: processes, VRF parts, IPv6 address families, interfaces; neighbor, interface and area tables | `OSPFV3.parse` (`routing_protocols.load_protocol_page`) | v0.1.0 |

## `app/protocols_bgp.py` — BGP: the process, VRF parts, address families and neighbors

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_bgp` | `(bodies: list[dict]) -> ProtocolView` | The BGP page from `show bgp process`, `show bgp all summary vrf all`, `show bgp vrf all all neighbors`, `show bgp sessions vrf all` and `show bgp ipv6 unicast vrf all`: process, VRF parts, address families, VPN address families (vpnv4, vpnv6), neighbors and their address families (labelled unicast and VPN included) with the settings the output tells; neighbor, session and IPv6 BGP tables | `BGP.parse` | v0.1.0 |

## `app/protocols_igp.py` — EIGRP, RIP and IS-IS pages

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_eigrp` | `(bodies: list[dict]) -> ProtocolView` | EIGRP processes, interfaces and neighbors from the five EIGRP reads | `EIGRP.parse` | v0.1.0 |
| `parse_rip` | `(bodies: list[dict]) -> ProtocolView` | RIP processes, families, interfaces and neighbors from the five RIP reads | `RIP.parse` | v0.1.0 |
| `parse_isis` | `(bodies: list[dict]) -> ProtocolView` | IS-IS processes, families, interfaces and adjacencies from the three IS-IS reads | `ISIS.parse` | v0.1.0 |

## `app/protocols_fhrp.py` — gateway backup: HSRP, VRRP and VRRPv3 groups

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_hsrp` | `(bodies: list[dict]) -> ProtocolView` | HSRP interfaces and groups, with a groups table, from `show hsrp` | `HSRP.parse` | v0.1.0 |
| `parse_vrrp` | `(bodies: list[dict]) -> ProtocolView` | VRRP groups and a groups table from `show vrrp detail` (falls back to `show vrrp`) | `VRRP.parse` | v0.1.0 |
| `parse_vrrpv3` | `(bodies: list[dict]) -> ProtocolView` | VRRPv3 groups per address family and a groups table from `show vrrpv3 detail` (falls back to `show vrrpv3`) | `VRRPV3.parse` | v0.1.0 |

## `app/protocols_multicast.py` — PIM, PIM6, IGMP, MSDP and BFD pages

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_pim` | `(bodies: list[dict]) -> ProtocolView` | PIM's VRFs (RPs, SSM range, policies) and interfaces, plus tables of interfaces, neighbors, RPs, group ranges, multicast routes | `PIM.parse` | v0.1.0 |
| `parse_pim6` | `(bodies: list[dict]) -> ProtocolView` | PIM6's VRFs (RPs) and interfaces, plus tables of interfaces and RPs | `PIM6.parse` | v0.1.0 |
| `parse_igmp` | `(bodies: list[dict]) -> ProtocolView` | IGMP interfaces with their version and timers, plus a table | `IGMP.parse` | v0.1.0 |
| `parse_msdp` | `(bodies: list[dict]) -> ProtocolView` | MSDP's VRFs and peers with their settings, plus a peer table | `MSDP.parse` | v0.1.0 |
| `parse_bfd` | `(bodies: list[dict]) -> ProtocolView` | The switch-wide BFD place, interfaces with sessions, and a session table (the two-row form is merged) | `BFD.parse` | v0.1.0 |

## `app/protocols_policy.py` — Routing policy: route-maps, prefix-lists, key chains

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_policy` | `(bodies: list[dict]) -> ProtocolView` | Routing policy page from show route-map / ip / ipv6 prefix-list / key chain | `POLICY.parse` | v0.1.0 |
| `check_prefix_entry` | `(prefix: str, ge: str = "", le: str = "") -> tuple[str, str, str]` | Checks a prefix-list entry's length < ge <= le <= 32/128 | the prefix-list entry setting's `check` | v0.1.0 |

## `app/spanning_tree.py` — Spanning tree: the trees, the ports, and every setting

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `expand_vlans` | `(spec: str) -> list[int]` | A VLAN list as the switch writes it (`1-2,10`) as numbers; `[]` for anything else. Deliberately not `nxapi.parse_vlan_list`, which raises on bad input and takes `all`/`none`: here the text is the switch's own and a line it does not match is skipped | `parse_stp_config` | v0.1.0 |
| `parse_stp_config` | `(config: str) -> StpConfig` | `show running-config spanning-tree` text sorted by where each line applies: switch-wide lines, per-VLAN values, VLANs with spanning tree off, the MST region, MST instance priorities, each port's lines | `parse_spanning_tree` | v0.1.0 |
| `parse_spanning_tree` | `(bodies, config_text=None) -> ProtocolView` | The page from the five reads and the configuration text (None when the role may not read it): the switch, each VLAN, the MST region and instances, each port in a tree or with settings, with values prefilled; trees, ports and problem ports tables | `SPANNING_TREE.parse`, `load_spanning_tree_page` | v0.1.0 |
| `switch_port_names` | `(brief) -> list[str]` | The front ports and port-channels in `show interface brief` that are not routed | `parse_spanning_tree`, `load_spanning_tree_page` | v0.1.0 |
| `stp_vlan_numbers` | `(vlan_brief) -> list[int]` | The VLAN numbers in `show vlan brief` up to 3967, lowest first | `parse_spanning_tree`, `load_spanning_tree_page`, `port_security.load_port_security_page` | v0.1.0 |
| `load_spanning_tree_page` | `(client) -> SpanningTreePage` | One request for the reads, then the configuration text (`show_text`); a role that may not read it gives the page without it | `routes/spanning_tree` | v0.1.0 |
| `build_stp_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the Spanning tree page | `NxapiClient.configure_spanning_tree`, `routes/spanning_tree` | v0.1.0 |

## `app/vpc.py` — vPC: the domain, the peer-link, the vPCs, and every setting

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_vpc_config` | `(config: str) -> VpcConfig` | `show running-config vpc` text sorted by where each line applies: the domain number, the lines inside `vpc domain`, and each port-channel's `vpc` lines | `load_vpc_page` | v0.2.1 |
| `domain_values` | `(lines) -> dict[str, dict[str, str]]` | The vPC domain's settings the configured lines show, by setting key, as field values (peer keepalive, priorities, delay restore, auto-recovery) | `VpcConfig.values`, `parse_vpc` | v0.2.1 |
| `channel_name` | `(value: str) -> str` | `Po43` (how `show vpc` writes a port-channel) as `port-channel43`; other names unchanged | `parse_vpc` | v0.2.1 |
| `parse_vpc` | `(bodies, config=None) -> ProtocolView` | The page from `show vpc` and the configuration (None when the role may not read it): the domain with its facts, the peer-link and the vPCs, as tables and port-channel places | `VPC.parse`, `load_vpc_page` | v0.2.1 |
| `load_vpc_page` | `(client) -> VpcPage` | One request for the features, port-channels and VRFs, then `show vpc` and the configuration text (`show_text`) while the features are on; a role that may not read the text gives the page without it | `routes/vpc` | v0.2.1 |
| `build_vpc_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the vPC page | `NxapiClient.configure_vpc`, `routes/vpc` | v0.2.1 |

## `app/monitor.py` — Monitor sessions: SPAN and ERSPAN source sessions, and every setting

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_origin` | `(config: str) -> str` | The ERSPAN source address in `show running-config monitor` text ('' for none) | `load_monitor_page` | v0.2.1 |
| `parse_monitor` | `(bodies, origin="") -> ProtocolView` | The page from `show monitor session all` and the ERSPAN source address: a place per local or ERSPAN source session, the address, and a table of every session | `MONITOR.parse`, `load_monitor_page` | v0.2.1 |
| `load_monitor_page` | `(client) -> MonitorPage` | One request for the ports and features, one for the sessions (no session is a note, not a table), one for the configuration text | `routes/monitor` | v0.2.1 |
| `build_monitor_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the Monitor sessions page | `NxapiClient.configure_monitor`, `routes/monitor` | v0.2.1 |
| `all_port_names` | `(brief) -> tuple[str, ...]` | Every front port and port-channel in `show interface brief`, routed ports too | `load_monitor_page`, `load_qos_page`, `track.track_interfaces`, `igmp_snooping.load_snooping_page` | v0.2.1 |

## `app/qos.py` — QoS: class-maps, policy-maps (qos, network-qos, queuing), where they are applied, the counters, and every setting

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `is_built_in` | `(name: str) -> bool` | True for a class-map or policy-map the switch has by itself (`c-out-8q-q3`, `default-8q-out-policy`) | `parse_applied`, `routes/qos` | v0.2.1 |
| `parse_applied` | `(brief) -> dict` | What is applied to each port from `show policy-map interface brief`, leaving out the switch's own policies | `parse_qos` | v0.2.1 |
| `parse_system` | `(system) -> list` | The policies applied to the whole switch from `show policy-map system`, as (kind, name) | `parse_qos` | v0.2.1 |
| `parse_counters` | `(body) -> list` | The output queues that sent or dropped packets from `show queuing interface`, unicast and multicast added | `parse_qos` | v0.2.1 |
| `parse_qos` | `(bodies, counters=None, config=None) -> ProtocolView` | The page from the answers: a place per class-map, policy-map, class, port with a policy and the system, and the tables of what is applied, the switch's own policies and the counters | `QOS.parse`, `load_qos_page` | v0.2.1 |
| `load_qos_page` | `(client) -> QosPage` | One request for the ports and the network-qos, queuing and applied policies, then one each for the qos class-maps, qos policy-maps, counters and the configuration text (nothing made is an empty answer, not a warning) | `routes/qos` | v0.2.1 |
| `build_qos_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the QoS page | `NxapiClient.configure_qos`, `routes/qos` | v0.2.1 |

## `app/qos_more.py` — QoS: the class-map, policy-map, queuing, network-qos and table-map lines the QoS page and the CoPP page add

Settings and scopes written from the switch's own command list (#167): more `match` lines for class-maps (and their `not` forms), the lines of a class in a queuing or network-qos policy, a class-map of type queuing, a policy-map class of another kind (`class type psp`, `class __inline__`) with its own match lines, and table-maps. `app/qos.py` adds them to its scopes.

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `name_field` | `(key, label, hint="") -> Field` | A class-map, policy-map or table-map name field (up to 40 letters, digits, `.`, `_` or `-`) | `app/qos.py`, `app/copp.py` | v0.5.0 |
| `extra_places` | `(config) -> list[Instance]` | The queuing class-maps and table-maps of `show running-config` as places of the QoS page | `parse_qos` | v0.5.0 |

## `app/copp.py` — Control-plane policing: the CoPP policy, its classes and counters

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_copp` | `(bodies, config=None) -> ProtocolView` | The page from `show policy-map interface control-plane`: a note naming the policy (and Cisco's profile), and a table of its classes with their matches, CoS, rate limit, burst, bytes passed and dropped and 5-minute rates, every module added up | `COPP.parse`, `load_copp_page` | v0.2.1 |
| `load_copp_page` | `(client) -> CoppPage` | One request for the control-plane policy and its counters, one for the configuration text (the places the page changes) | `routes/copp` | v0.2.1 |
| `parse_places` | `(config) -> list[Instance]` | The control-plane lines of `show running-config`: the policy on the control plane, the control-plane class-maps and policy-maps that are not Cisco's own, the classes of each policy-map | `parse_copp` | v0.5.0 |
| `build_copp_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the Control-plane policing page | `NxapiClient.configure_copp`, `routes/copp` | v0.5.0 |

## `app/pfc.py` — Priority flow control: a port's PFC mode and watchdog, the pause counters

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_pfc` | `(bodies) -> ProtocolView` | The page from `show interface priority-flow-control detail`: a table of every port's mode, state and pause counts, a table of pause counts per priority, and a place for each port not on auto | `PFC.parse`, `load_pfc_page` | v0.2.1 |
| `load_pfc_page` | `(client) -> PfcPage` | One request for the ports and one for the PFC state and counters | `routes/pfc` | v0.2.1 |
| `build_pfc_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the Priority flow control page | `NxapiClient.configure_pfc`, `routes/pfc` | v0.2.1 |

## `app/pfc.py` — Priority flow control: a port's PFC mode and watchdog, the pause counters

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_pfc` | `(bodies) -> ProtocolView` | The page from `show interface priority-flow-control detail`: a table of every port's mode, state and pause counts, a table of pause counts per priority, and a place for each port not on auto | `PFC.parse`, `load_pfc_page` | v0.2.1 |
| `load_pfc_page` | `(client) -> PfcPage` | One request for the ports and one for the PFC state and counters | `routes/pfc` | v0.2.1 |
| `build_pfc_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the Priority flow control page | `NxapiClient.configure_pfc`, `routes/pfc` | v0.2.1 |

## `app/private_vlans.py` — Private VLANs: primary, isolated and community VLANs, their ports and VLAN interfaces

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_pvlan_ports` | `(body) -> list[PvlanPort]` | The ports with any private VLAN setting in `show interface switchport`: mode, host association, mapping, trunk pairs, plain and native VLANs on a private VLAN trunk | `parse_private_vlans` | v0.2.1 |
| `parse_private_vlans` | `(bodies, mapping=None) -> ProtocolView` | The page from `show vlan private-vlan type`, `show vlan private-vlan`, `show interface switchport` and `show interface private-vlan mapping`: a place per private VLAN, port and mapped VLAN interface, and the tables of the pairs with their ports and of the ports in private VLAN modes | `PRIVATE_VLANS.parse`, `load_private_vlan_page` | v0.2.1 |
| `load_private_vlan_page` | `(client) -> PrivateVlanPage` | One request for the features, VLANs and ports; while private-vlan is on, one for the private VLANs and ports' settings and one for the VLAN interface mappings | `routes/private_vlans` | v0.2.1 |
| `build_private_vlan_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the Private VLANs page | `NxapiClient.configure_private_vlans`, `routes/private_vlans` | v0.2.1 |

## `app/udld.py` — UDLD: the switch-wide mode and message interval, each port's state and neighbours

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_udld_global` | `(text_out) -> dict[str, str]` | `show udld global` as `{"mode": ..., "interval": ...}`; a line worded differently is left out | `parse_udld` | v0.2.1 |
| `parse_udld_ports` | `(text_out) -> list[UdldPort]` | The ports in `show udld`: one block per port with its `label: value` lines and one `Entry` per neighbour | `parse_udld` | v0.2.1 |
| `parse_udld` | `(global_text, ports_text) -> ProtocolView` | The page: the switch-wide place, the tables of ports and neighbours, and a place per port not on its default | `load_udld_page` | v0.2.1 |
| `load_udld_page` | `(client) -> UdldPage` | One request for the feature and the ports; while udld is on, one for the switch-wide state and one for every port's (text) | `routes/udld` | v0.2.1 |
| `build_udld_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the UDLD page | `NxapiClient.configure_udld`, `routes/udld` | v0.2.1 |

## `app/vtp.py` — VTP: the mode, domain, version and password, the ports taking part

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_pairs` | `(text_out) -> list[tuple[str, str]]` | Every `label : value` line of a show command's text, in order; headings and a time of day's colons are not taken for one | `parse_vtp` | v0.2.1 |
| `parse_vtp_ports` | `(text_out) -> list[tuple[str, str]]` | The ports in `show vtp interface` with Enabled or Disabled, short names (`Eth1/7`, `Po3`) written out | `parse_vtp` | v0.2.1 |
| `parse_vtp` | `(status_text, interface_text="", counters_text="") -> ProtocolView` | The page: the switch's VTP place (mode, domain, version), the status lines as printed, the ports and the counters | `load_vtp_page` | v0.2.1 |
| `load_vtp_page` | `(client) -> VtpPage` | One request for the feature and the ports; while vtp is on, one each for the status, the ports and the counters (text); never reads the password | `routes/vtp` | v0.2.1 |
| `build_vtp_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the VTP page | `NxapiClient.configure_vtp`, `routes/vtp` | v0.2.1 |

## `app/dot1x.py` — 802.1X: the switch-wide state, the ports set up for it, the devices signed in

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_dot1x_global` | `(*texts) -> dict[str, str]` | The switch-wide lines of `show dot1x` (and the top of `show dot1x all`): system auth control, protocol version, MAC move | `parse_dot1x` | v0.2.1 |
| `parse_dot1x_ports` | `(text_out) -> list[Dot1xPort]` | The ports in `show dot1x all details` with their `Label = Value` settings and the devices in the authenticator client list; a port's supplicant block is left out | `parse_dot1x` | v0.2.1 |
| `parse_dot1x` | `(global_text, details_text) -> ProtocolView` | The page: the switch-wide place, a place and row per port with 802.1X, and the table of signed-in devices | `load_dot1x_page` | v0.2.1 |
| `load_dot1x_page` | `(client) -> Dot1xPage` | One request for the feature and the ports; while dot1x is on, one for the switch-wide state and one for the ports and devices (text) | `routes/dot1x` | v0.2.1 |
| `build_dot1x_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the 802.1X page | `NxapiClient.configure_dot1x`, `routes/dot1x` | v0.2.1 |

## `app/ip_sla.py` — IP SLA: the entries that measure from the switch, their results, schedules and reactions

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_sla_config` | `(config) -> dict[int, SlaConfig]` | The entries in `show running-config sla sender` text, by number: the measuring line, the other lines, the schedule, the reactions and triggers | `parse_ip_sla` | v0.2.1 |
| `entry_values` | `(config) -> dict[str, dict[str, str]]` | An entry's settings as field values (what it measures, timing, packets, labels, history), for the "set" marks | `parse_ip_sla` | v0.2.1 |
| `schedule_values` | `(schedule) -> dict[str, str]` | What follows `ip sla schedule <n>` as field values: life, start, ageout, recurring | `parse_ip_sla` | v0.2.1 |
| `parse_ip_sla` | `(bodies, config=None) -> ProtocolView` | The page from `show ip sla configuration`, `show ip sla statistics details` and the configuration text: a place per entry, schedule and set of reactions, and the table of entries with their latest results | `IP_SLA.parse`, `load_ip_sla_page` | v0.2.1 |
| `load_ip_sla_page` | `(client) -> IpSlaPage` | One request for the features and VRFs; while sla sender is on, one for the entries and results and the configuration text | `routes/ip_sla` | v0.2.1 |
| `build_ip_sla_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the IP SLA page | `NxapiClient.configure_ip_sla`, `routes/ip_sla` | v0.2.1 |

## `app/errdisable.py` — errdisable: detection, recovery and the err-disabled ports

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `recovery_interval` | `(body) -> str` | The recovery interval in seconds from `show errdisable recovery` (the row that carries `time_interval`); "" when none does | `parse_errdisable` | v0.2.1 |
| `parse_err_disabled` | `(text_out) -> list[tuple[str, str, str]]` | The ports in `show interface status err-disabled`: port, description and reason, split at the status word | `parse_errdisable` | v0.2.1 |
| `parse_errdisable` | `(bodies, ports_text="") -> ProtocolView` | The page: the switch's place (interval, causes it recovers from), the err-disabled ports, and every cause with detection and recovery on or off | `load_errdisable_page` | v0.2.1 |
| `load_errdisable_page` | `(client) -> ErrdisablePage` | One request for the detection and recovery tables; one for the err-disabled ports' text | `routes/errdisable` | v0.2.1 |
| `build_errdisable_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the Errdisable page | `NxapiClient.configure_errdisable`, `routes/errdisable` | v0.2.1 |

## `app/callhome.py` — Smart Call Home: contact details, transport, destination profiles

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_label_lines` | `(text_out) -> list[tuple[str, str]]` | Every `label:value` line of a Call Home show command, in order | `parse_callhome` | v0.2.1 |
| `parse_profiles` | `(text_out) -> list[Profile]` | Every profile in `show callhome destination-profile` with its values and its email, web and alert-group lists | `parse_callhome` | v0.2.1 |
| `config_lines` | `(config) -> list[str]` | The lines inside `callhome` in `show running-config callhome`, stripped | `parse_callhome` | v0.2.1 |
| `parse_callhome` | `(status, profiles_text, transport, config="") -> ProtocolView` | The page: Call Home's place (on or off, contact details), the transport, a place per destination profile, the mail servers | `load_callhome_page` | v0.2.1 |
| `load_callhome_page` | `(client) -> CallhomePage` | One request for the VRFs; then the four Call Home texts | `routes/callhome` | v0.2.1 |
| `build_callhome_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the Call Home page | `NxapiClient.configure_callhome`, `routes/callhome` | v0.2.1 |

## `app/command_menu.py` — the commands a scheduler job or an EEM applet may run

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `menu_lines` | `(entry, port="", file="", show="") -> list[str]` | The command lines of one menu entry, from checked values; ValueError for a value it lacks or an entry not on the menu | `build_scheduler_change`, `build_eem_change` | v0.2.1 |
| `port_and_channel_names` | `(brief) -> list[str]` | Every front port and port-channel in `show interface brief`, switched or routed | `load_scheduler_page`, `load_eem_page` | v0.2.1 |

## `app/scheduler.py` — the scheduler: jobs, schedules and their log

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_jobs` | `(config) -> dict[str, list[str]]` | Each job's lines in `show scheduler config` | `parse_scheduler` | v0.2.1 |
| `parse_scheduler` | `(bodies) -> ProtocolView` | The page from `show scheduler config`, `schedule` and `logfile`: the log size, a place per job and schedule (time, last run, each job's result), the log table | `SCHEDULER.parse`, `load_scheduler_page` | v0.2.1 |
| `load_scheduler_page` | `(client) -> SchedulerPage` | One request for the feature and the ports; while scheduler is on, one for the configuration, schedules and log | `routes/scheduler` | v0.2.1 |
| `build_scheduler_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the Scheduler page; making a job turns the picked menu entries into its lines, all in one request | `NxapiClient.configure_scheduler`, `routes/scheduler` | v0.2.1 |

## `app/eem.py` — EEM: applets, environment variables, system policies, recent events

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_eem_config` | `(config) -> tuple[list[Applet], list[tuple[str, str]]]` | The applets (with their lines) and environment variables in `show running-config eem` | `parse_eem` | v0.2.1 |
| `parse_history` | `(history) -> list[tuple[str, ...]]` | The rows of `show event manager history events`, newest first, the last 10 | `parse_eem` | v0.2.1 |
| `parse_eem` | `(bodies, config) -> ProtocolView` | The page: a place per applet and variable, the recent events and the system policies | `load_eem_page` | v0.2.1 |
| `load_eem_page` | `(client) -> EemPage` | One request for the ports, system policies and event history; the configuration as text | `routes/eem` | v0.2.1 |
| `build_eem_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the EEM page; a picked command becomes its `action ... cli` lines (labels n.1, n.2... for one of several lines) | `NxapiClient.configure_eem`, `routes/eem` | v0.2.1 |

## `app/loopbacks.py` — loopback interfaces: state, description, VRF and addresses

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_loopbacks` | `(bodies) -> list[Loopback]` | Every loopback in number order from `show interface brief`, `show ip interface vrf all`, `show ipv6 interface vrf all`, `show vrf` and `show vrf interface`: on or off, description, VRF, IPv4 (main first) and IPv6 addresses | `parse_loopback_view`, `load_nat_page`, `track.track_interfaces` (from the brief alone, for the names) | v0.2.1 |
| `parse_loopback_view` | `(bodies) -> ProtocolView` | The page: one place per loopback with its facts and current values | `LOOPBACKS.parse`, `load_loopback_page` | v0.2.1 |
| `load_loopback_page` | `(client) -> LoopbackPage` | One request for every read; the VRFs a loopback can move into (never default or management) | `routes/loopbacks` | v0.2.1 |
| `build_loopback_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the Loopbacks page | `NxapiClient.configure_loopbacks`, `routes/loopbacks` | v0.2.1 |

## `app/tunnels.py` — tunnel interfaces: GRE and IP-in-IP, their ends, mode and address

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_tunnel_config` | `(config) -> dict[int, list[str]]` | Each `interface TunnelN` block of `show running-config` with its lines | `parse_tunnels` | v0.2.1 |
| `parse_tunnels` | `(brief, config) -> list[Tunnel]` | Every tunnel in number order from the configuration text and `show interface brief`: state, mode, source, destination, transport VRF, VRF, address, MTU, TTL, path MTU discovery | `parse_tunnel_view` | v0.2.1 |
| `parse_tunnel_view` | `(brief, config) -> ProtocolView` | The page: one place per tunnel with its facts and current values (a source address or a source interface), and a note at the switch's 16 tunnels | `load_tunnel_page` | v0.2.1 |
| `load_tunnel_page` | `(client) -> TunnelPage` | One request for the features and VRFs; while tunnel is on, the brief and the configuration text (a role that may not read the text gives the tunnels without their settings); says VXLAN must go first when it is on | `routes/tunnels` | v0.2.1 |
| `build_tunnel_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the Tunnels page | `NxapiClient.configure_tunnels`, `routes/tunnels` | v0.2.1 |

## `app/pbr.py` — policy-based routing: route-maps that set the next hop, and where they apply

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_policies` | `(ip_body, ipv6_body) -> list[Policy]` | The route-maps applied to interfaces from `show ip policy` and `show ipv6 policy`, IPv4 first | `parse_pbr`, `load_pbr_page` | v0.2.1 |
| `parse_statistics` | `(body) -> list[tuple[str, str, str, str]]` | `show route-map <name> pbr-statistics`: the packets per entry, then those the routing table routed | `parse_pbr` | v0.2.1 |
| `parse_pbr` | `(bodies, statistics=None) -> ProtocolView` | The page: each route-map and entry (its ACL match, next hops with their options, drop), each interface's policies, the applied policies and counters as tables | `PBR.parse`, `load_pbr_page` | v0.2.1 |
| `load_pbr_page` | `(client) -> PbrPage` | One request for the features and layer 3 interfaces; while pbr is on, the route-maps and policies, then each applied route-map's counters | `routes/pbr` | v0.2.1 |
| `check_pbr_place` | `(page, ident) -> None` | Refuses an interface that is not a VLAN interface, routed port or routed port-channel on the switch | the Policy-based routing `ProtocolSite` | v0.2.1 |
| `build_pbr_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the Policy-based routing page | `NxapiClient.configure_pbr`, `routes/pbr` | v0.2.1 |

## `app/itd.py` — ITD: device groups, nodes, services and their counters

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_itd_config` | `(config) -> ItdConfig` | The `itd device-group` blocks (with their nodes) and `itd` service blocks of `show running-config` | `parse_itd` | v0.2.1 |
| `parse_itd` | `(body, config, statistics=None) -> ProtocolView` | The page from `show itd`, the configuration text and each service's statistics: groups, nodes, services and counters as places, the nodes in service and the bucket counters as tables | `ITD.parse`, `load_itd_page` | v0.2.1 |
| `load_itd_page` | `(client) -> ItdPage` | One request for the features and layer 3 interfaces; while pbr and itd are on, `show itd`, the configuration text and each service's counters | `routes/itd` | v0.2.1 |
| `check_itd_place` | `(page, ident) -> None` | Nothing: a new device group, node or service name makes one | the ITD `ProtocolSite` | v0.2.1 |
| `build_itd_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the ITD page | `NxapiClient.configure_itd`, `routes/itd` | v0.2.1 |

## `app/mpls.py` — MPLS: the feature set, label range, interfaces, bindings, segment routing and Layer 3 VPNs

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_feature_set` | `(output) -> str` | The MPLS feature set's state in `show feature-set` (enabled, disabled, installed, uninstalled), or "" | `load_mpls_page` | v0.2.1 |
| `parse_mpls_config` | `(config) -> MplsConfig` | The label range, the interfaces with `mpls ip forwarding`, the static bindings (both the nested and the one-line form), the segment routing block (also the pre-9.3(1) `segment-routing mpls` line) with its global block and prefix SIDs, and each VRF's route distinguisher and non-EVPN route-targets in `show running-config` | `parse_mpls` | v0.2.1 |
| `licence_installed` | `(body) -> bool \| None` | Whether `show license usage` lists the VPN Fabric licence as installed; None when it is not listed | `load_mpls_page` | v0.2.1 |
| `parse_mpls` | `(switching, config, feature_set, static_on, *, sr_on=False, l3vpn_on=False, licence=None) -> ProtocolView` | The page: the switch-wide lines, interfaces, bindings, segment routing, prefix SIDs and (with Layer 3 VPNs on) VPN VRFs and their route-targets as places, the labels in use as a table, a note when the licence is missing | `MPLS.parse`, `load_mpls_page` | v0.2.1 |
| `load_mpls_page` | `(client) -> MplsPage` | One request for the features, layer 3 interfaces, VRFs and licences, the feature set as text; while static MPLS or segment routing is on, `show mpls switching`; while either or Layer 3 VPNs are on, the configuration text; says VXLAN must go first when it is on | `routes/mpls` | v0.2.1 |
| `check_mpls_place` | `(page, ident) -> None` | Refuses bindings while static MPLS is off, interfaces while static MPLS and segment routing are off, prefix SIDs while segment routing is off (and an index or absolute label out of range), VPN VRFs while Layer 3 VPNs are off, and an interface or VRF the switch lacks | the MPLS `ProtocolSite` | v0.2.1 |
| `build_mpls_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the MPLS page | `NxapiClient.configure_mpls`, `routes/mpls` | v0.2.1 |

## `app/nat.py` — NAT: inside and outside interfaces, translations, pools, timeouts, counters

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_nat_config` | `(config) -> NatConfig` | The `ip nat` lines of `show running-config` (statics with their ports, VRF and options, pools with a length or netmask, dynamic translations to a pool or an interface, timeouts and limits) and each interface's side | `parse_nat` | v0.3.0 |
| `nat_regions` | `(tcam_text) -> list[tuple[str, str, str]]` | The `nat`, `tcp-nat` and `mcast-nat` regions of `show hardware access-list tcam region`, read with the ACLs page's `parse_tcam_regions` | `load_nat_page` | v0.3.0 |
| `parse_translations` | `(body) -> list[tuple[str, ...]]` | `show ip nat translations verbose`: protocol, the four addresses (with ports), VRF, packets each way and the time left (never, for a static) | `parse_nat` | v0.3.0 |
| `parse_statistics` | `(statistics, maxima) -> list[tuple[str, str]]` | `show ip nat statistics` and `show ip nat max` as (what, value) rows in plain words | `parse_nat` | v0.3.0 |
| `parse_lists_in_use` | `(statistics) -> list[tuple[str, ...]]` | The dynamic translations `show ip nat statistics` lists, with each pool's size, addresses in use and misses | `parse_nat` | v0.3.0 |
| `parse_nat` | `(bodies, config, regions=None) -> ProtocolView` | The page: interfaces, statics, pools, dynamic translations, the timeouts and limits and clearing as places (only the state when the configuration could not be read), and the TCAM, translations, lists in use and counters tables | `NAT.parse`, `load_nat_page` | v0.3.0 |
| `load_nat_page` | `(client) -> NatPage` | One request for the feature, layer 3 interfaces, loopbacks and VRFs, the TCAM regions as text (a plain warning when the nat region is 0); while nat is on, the translations, counters and maxima and the configuration text | `routes/nat` | v0.3.0 |
| `check_nat_place` | `(page, ident) -> None` | Refuses an interface or VRF the switch does not have (the switch takes a static in an unknown VRF silently) | the NAT `ProtocolSite` | v0.3.0 |
| `build_nat_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the NAT page; when a translation or pool is made, refuses ports without TCP or UDP, a VRF option without a VRF, an option on the side that does not take it, and a pool whose last address comes first | `NxapiClient.configure_nat`, `routes/nat` | v0.3.0 |

## `app/epbr.py` — enhanced policy-based routing: services, policies, chains and counters

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_epbr_config` | `(config) -> EpbrConfig` | The `epbr service` blocks (lines, probe, end-points with their probe and reverse end-point), `epbr policy` blocks (counting, matches with their spreading and steps) and the interfaces' `epbr ip\|ipv6 policy` lines of `show running-config`, read by keyword since the switch indents probes unevenly; which services and policies are in use | `parse_epbr`, `load_epbr_page` | v0.3.0 |
| `probe_values` | `(line) -> dict[str, dict[str, str]]` | A `probe ...` line (icmp, tcp, udp, http, dns, track, with their options) as its setting's field values | `parse_epbr` | v0.3.0 |
| `parse_chains` | `(body, direction) -> list[tuple[str, ...]]` | `show epbr policy [<name>] [reverse]`: one row per end-point of each step, with its tracked object and probe state | `parse_epbr` | v0.3.0 |
| `parse_counters` | `(body, direction, steps=None) -> list[tuple[str, ...]]` | `show epbr statistics policy <name> [reverse]`: the packets per bucket and service, a service used twice told apart by its step number | `parse_epbr` | v0.3.0 |
| `parse_epbr` | `(body, config, reverse_bodies=None, counters=None) -> ProtocolView` | The page: services, end-points, reverse end-points, policies, matches, steps, interfaces and counting policies as places (only the policies when the configuration could not be read), and the applied, chain and counter tables | `EPBR.parse`, `load_epbr_page` | v0.3.0 |
| `load_epbr_page` | `(client) -> EpbrPage` | One request for the feature, layer 3 interfaces and VRFs; while epbr is on, `show epbr policy`, the configuration text, and per applied policy its reverse chain and counters | `routes/epbr` | v0.3.0 |
| `check_epbr_place` | `(page, ident) -> None` | Refuses an interface the switch does not have, and marks in `ident` whether the service or policy is in use (`SERVICE_IN_USE`, `POLICY_APPLIED`) | the Enhanced policy-based routing `ProtocolSite` | v0.3.0 |
| `build_epbr_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the page; an end-point's family from its address; a change to a service in use or an applied policy wrapped in `epbr session` ... `commit`, and what a session does not take refused with the reason | `NxapiClient.configure_epbr`, `routes/epbr` | v0.3.0 |

`NxapiClient.configure_epbr` sends the lines and, when a session line is refused, closes the
session the switch left open with `epbr session` + `abort`.

## `app/track.py` — tracked objects: interfaces, routes, IP SLA entries and lists

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_track_state` | `(body) -> list[TrackState]` | `show track`: each object's kind, what it follows, state, changes, VRF, the lists using it, a list's members and thresholds, in number order | `parse_track` | v0.3.0 |
| `parse_track_config` | `(config) -> list[TrackConfig]` | The `track` blocks of `show running-config`: each object's kind and identity (an IP SLA object with no word follows `state`) and its lines | `parse_track` | v0.3.0 |
| `parse_track` | `(body, config) -> ProtocolView` | The page: one place per object with its state, wait, VRF, members and thresholds (none when the configuration could not be read), and the state table | `TRACK.parse`, `load_track_page` | v0.3.0 |
| `track_interfaces` | `(brief) -> tuple[str, ...]` | Every interface an object can follow: front ports and port-channels, VLAN interfaces, loopbacks | `load_track_page` | v0.3.0 |
| `load_track_page` | `(client) -> TrackPage` | One request for the interfaces and VRFs, one for `show track`, one for the configuration text | `routes/track` | v0.3.0 |
| `check_track_place` | `(page, ident) -> None` | Refuses an interface the switch does not have, unless an object already follows it (objects outlive their interface) | the Tracked objects `ProtocolSite` | v0.3.0 |
| `build_track_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the page; a route object's network must be of its family | `NxapiClient.configure_track`, `routes/track` | v0.3.0 |

`TRACK_MAX` (512, checked on the switch) and `TRACK_HINT` are shared with the HSRP and VRRP
pages (`app/protocols_fhrp.py`) and the EEM page, whose fields name an object by number.

## `app/igmp_snooping.py` — IGMP snooping: switch-wide, per VLAN, queriers, router ports and groups

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_snooping_config` | `(config) -> list[VlanConfig]` | The `vlan configuration <n>` blocks of `show running-config`: each VLAN's snooping lines as setting values (the default-on ones read from their `no` forms) and its router ports, static groups, report flooding ports and report filters | `parse_snooping` | v0.3.0 |
| `parse_mrouter` | `(output) -> list[tuple[str, ...]]` | `show ip igmp snooping mrouter` as text: VLAN, port, how it was learned, up for, expires | `parse_snooping` | v0.3.0 |
| `parse_snooping_counters` | `(body) -> list[tuple[str, ...]]` | Each VLAN's counters from `show ip igmp snooping statistics`: reports, queries and leaves received, reports forwarded, invalid packets, since when | `parse_snooping` | v0.3.0 |
| `parse_snooping` | `(bodies, config, mrouter=None) -> ProtocolView` | The page: the whole switch, each VLAN (with its current values), its places and its Clear buttons, and the VLAN, group, querier, router port and counter tables | `IGMP_SNOOPING.parse`, `load_snooping_page` | v0.3.0 |
| `load_snooping_page` | `(client) -> SnoopingPage` | One request for the ports and snooping's state, groups, queriers and counters; the router ports and the configuration as text | `routes/igmp_snooping` | v0.3.0 |
| `check_snooping_place` | `(page, ident) -> None` | Refuses a VLAN or port the switch does not have (it takes them silently), unless a line on the page already names the port | the IGMP snooping `ProtocolSite` | v0.3.0 |
| `build_snooping_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the page | `NxapiClient.configure_igmp_snooping`, `routes/igmp_snooping` | v0.3.0 |

## `app/nbm.py` — non-blocking multicast: flow and host policies, flows and bandwidth

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_nbm_config` | `(config) -> dict[str, NbmConfig]` | The NBM lines of `show running-config`, per VRF (the top level and each `nbm vrf` block): its own lines, flow policies and their groups, host policy entries, flow definitions | `parse_nbm` | v0.3.0 |
| `parse_nbm` | `(bodies, config) -> ProtocolView` | The page: the settings per VRF, policies, groups, entries, definitions and external links as places, and the defaults, policies, host policies, flows, defined flows and interface bandwidth tables | `NBM.parse`, `load_nbm_page` | v0.3.0 |
| `load_nbm_page` | `(client) -> NbmPage` | One request for the feature, interfaces and VRFs, the TCAM regions as text (whether VXLAN is on or the `ing-nbm` region is empty); while nbm is on, its state and the configuration text | `routes/nbm` | v0.3.0 |
| `check_nbm_place` | `(page, ident) -> None` | Refuses a VRF the switch does not have (`nbm vrf` would make it) and an interface that is not a routed front port | the Non-blocking multicast `ProtocolSite` | v0.3.0 |
| `build_nbm_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the page; a flow policy's name is letters and digits only | `NxapiClient.configure_nbm`, `routes/nbm` | v0.3.0 |

## `app/trm.py` — multicast over VXLAN EVPN (tenant routed multicast)

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_trm_config` | `(config, ngmvpn_on=True) -> TrmConfig` | The TRM lines of `show running-config`: the switch-wide ones, the NVE interface's multicast source and layer 3 VNIs with their groups, the VRFs' VNI, flow spreading and MVPN route-targets, the BGP process's AS and overlay families | `parse_trm`, `load_trm_page` | v0.3.0 |
| `parse_trm` | `(config, ngmvpn_on=True) -> ProtocolView` | The page: its places and the layer 3 VNI table | `TRM.parse`, `load_trm_page` | v0.3.0 |
| `load_trm_page` | `(client) -> TrmPage` | One request for the features and VRFs; while ngmvpn is on, the configuration text | `routes/trm` | v0.3.0 |
| `check_trm_place` | `(page, ident) -> None` | Refuses a VRF the switch lacks, an NVE interface or layer 3 VNI the VXLAN page has not made, and an AS other than the BGP process's | the Multicast over VXLAN `ProtocolSite` | v0.3.0 |
| `build_trm_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the page; advertise-pip goes in the l2vpn evpn family only | `NxapiClient.configure_trm`, `routes/trm` | v0.3.0 |

## `app/flexlink.py` — Flex Links: pairs of an active and a backup port

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_flexlink_config` | `(config) -> list[Pair]` | The ports with `switchport backup interface` lines in `show running-config`, and the preemption and multicast options in them | `parse_flexlink` | v0.3.0 |
| `parse_backup_state` | `(output) -> list[tuple[str, str, str]]` | `show interface switchport backup` as text: active port, backup port, state (Eth and Po names written out) | `parse_flexlink` | v0.3.0 |
| `parse_flexlink` | `(config, state) -> ProtocolView` | The page: a place per pair with its state and settings, and the pairs table | `FLEXLINK.parse`, `load_flexlink_page` | v0.3.0 |
| `model_note` | `(version) -> str` | The plain refusal for a Nexus 9200 (from `show version`), which does not do Flex Links; "" for any other model | `load_flexlink_page` | v0.3.0 |
| `load_flexlink_page` | `(client) -> FlexlinkPage` | One request for the features, model and ports; while Flex Links are on, the pairs' state and the configuration as text | `routes/flexlink` | v0.3.0 |
| `check_flexlink_place` | `(page, ident) -> None` | Refuses a port the switch lacks as a layer 2 port (unless a pair names it) and a port backing itself up | the Flex Links `ProtocolSite` | v0.3.0 |
| `build_flexlink_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the page; a setting's line carries the backup port, so the pair's own line is not typed again before it | `NxapiClient.configure_flexlink`, `routes/flexlink` | v0.3.0 |

## `app/vmtracker.py` — VM Tracker: vCenter connections and the VMs on each port

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_vmtracker_config` | `(config) -> VmtrackerConfig` | The VM Tracker lines of `show running-config`: fabric auto-configuration, each connection's settings (which have a password, never the password) and the ports with `no vmtracker enable` | `parse_vmtracker` | v0.3.0 |
| `parse_status` | `(body) -> dict[str, tuple[str, str]]` | `show vmtracker status`: each connection's vCenter address and state | `parse_vmtracker` | v0.3.0 |
| `parse_vm_info` | `(output) -> list[tuple[str, ...]]` | `show vmtracker info detail` as text: port, host, host NIC, VM, state, port group, VLANs | `parse_vmtracker` | v0.3.0 |
| `parse_vmtracker` | `(config, status=None, info=None) -> ProtocolView` | The page: the whole switch, a place per connection with its state and settings, the ports it is off on, Sync now per connection, and the connection and VM tables | `VMTRACKER.parse`, `load_vmtracker_page` | v0.3.0 |
| `load_vmtracker_page` | `(client) -> VmtrackerPage` | One request for the feature and ports; while vmtracker is on, the status, the VMs as text and the configuration text | `routes/vmtracker` | v0.3.0 |
| `check_vmtracker_place` | `(page, ident) -> None` | Refuses a port the switch lacks (unless listed) and a fifth vCenter connection | the VM Tracker `ProtocolSite` | v0.3.0 |
| `build_vmtracker_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the page | `NxapiClient.configure_vmtracker`, `routes/vmtracker` | v0.3.0 |

## `app/evb.py` — Edge Virtual Bridging: VDP, its hosts and VSIs

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `wait_time` | `(exponent) -> str` | An EVB timer exponent in words: 25 -> "25 (about 335 seconds)" | `parse_evb` | v0.3.0 |
| `parse_rows` | `(output, first, width) -> list[tuple[str, ...]]` | The rows of an EVB table printed as text, under the heading starting with `first` | `parse_hosts`, `parse_vsis` | v0.3.0 |
| `parse_hosts` | `(output) -> list[tuple[str, ...]]` | `show evb hosts` as text: host, VNI, VLAN, bridge domain, MAC, IP address, port | `parse_evb` | v0.3.0 |
| `parse_vsis` | `(output) -> list[tuple[str, ...]]` | `show evb vsi` as text: manager, VSI, port, profile, M-state, E-state, wait/keep-alive | `parse_evb` | v0.3.0 |
| `parse_evb_config` | `(config) -> dict[str, dict[str, str]]` | The switch-wide `evb` lines of `show running-config`, as setting values | `parse_evb` | v0.3.0 |
| `parse_evb` | `(state, hosts=None, vsis=None, config=None) -> ProtocolView` | The page: the whole switch with its role, address, timers and counters, and the host and VSI tables | `EVB.parse`, `load_evb_page` | v0.3.0 |
| `load_evb_page` | `(client) -> EvbPage` | `show feature`; while evb is on, `show evb`, its hosts and VSIs as text and the configuration text | `routes/evb` | v0.3.0 |
| `check_evb_place` | `(page, ident) -> None` | Nothing to check: the page's one scope is the whole switch | the Edge Virtual Bridging `ProtocolSite` | v0.3.0 |
| `build_evb_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the page | `NxapiClient.configure_evb`, `routes/evb` | v0.3.0 |

## `app/tunnel_encryption.py` — VXLAN tunnel encryption (CloudSec) between multi-site border gateways

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_key_chains` | `(output) -> tuple[list[str], list[Key]]` | The tunnel encryption key chains and their keys (ID, algorithm, whether a string is set, send lifetime) in `show key chain` text; never the key's string; other key chains are skipped | `parse_tunnel_encryption` | v0.3.0 |
| `parse_sessions` | `(output) -> list[tuple[str, ...]]` | `show tunnel-encryption session` as text: peer, policy, key chain, receive and send state; a wrapped row joined first | `parse_tunnel_encryption` | v0.3.0 |
| `parse_policies` | `(output) -> list[tuple[str, str, str, str]]` | `show tunnel-encryption policy` as text: policy, cipher, replay window, rekey time | `parse_tunnel_encryption` | v0.3.0 |
| `parse_info` | `(output) -> dict[str, str]` | `show tunnel-encryption info global`: each `name: value` line | `parse_tunnel_encryption` | v0.3.0 |
| `parse_tunnel_encryption_config` | `(config) -> TunnelEncryptionConfig` | The tunnel encryption lines of `show running-config`: the switch-wide ones, policies, peers and the interfaces that encrypt | `parse_tunnel_encryption` | v0.3.0 |
| `parse_tunnel_encryption` | `(config, keys_text=None, sessions=None, policies_text=None, info=None) -> ProtocolView` | The page: the whole switch with its mode and settings, a place per key chain, key, policy, peer and link, and the session, policy and key tables | `TUNNEL_ENCRYPTION.parse`, `load_tunnel_encryption_page` | v0.3.0 |
| `model_note` | `(version) -> str` | The plain refusal for a switch other than a Nexus 9300-FX2 (from `show version`); "" for a 9300-FX2 or an unknown model | `load_tunnel_encryption_page` | v0.3.0 |
| `load_tunnel_encryption_page` | `(client) -> TunnelEncryptionPage` | One request for the features, model and routed interfaces; while the feature is on, the configuration, key chains, sessions, policies and global state as text | `routes/tunnel_encryption` | v0.3.0 |
| `check_tunnel_encryption_place` | `(page, ident) -> None` | Refuses a VLAN interface and an interface the switch lacks as a routed port or port-channel (unless it already encrypts) | the VXLAN tunnel encryption `ProtocolSite` | v0.3.0 |
| `build_tunnel_encryption_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the page | `NxapiClient.configure_tunnel_encryption`, `routes/tunnel_encryption` | v0.3.0 |

## `app/ngoam.py` — VXLAN OAM: ping, traceroute and pathtrace, profiles, loop detection

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_ngoam_config` | `(config) -> NgoamConfig` | The NGOAM lines of `show running-config`: the OAM access list, whether an authentication key is set (never the key), the cross connect heartbeat, each profile's and flow's settings, loop detection | `parse_ngoam` | v0.3.0 |
| `parse_counters` | `(bodies) -> tuple[tuple[str, ...], ...]` | The three `show ngoam ... statistics summary` bodies: per tool, sent, answers, timed out, not sent, asked by others, answered others, last cleared | `parse_ngoam` | v0.3.0 |
| `parse_acl_status` | `(output) -> str` | `show ngoam acl status`: the VLANs (bridge domains) the OAM access list is on | `parse_ngoam` | v0.3.0 |
| `parse_ngoam` | `(config, counters=None, acl=None, loop_refused=False) -> ProtocolView` | The page: a place per tool, the whole switch, each profile and flow, loop detection when on, the counters, and the counters table | `NGOAM.parse`, `load_ngoam_page` | v0.3.0 |
| `loop_refused` | `(version) -> bool` | True for a Nexus 9200 (from `show version`), which refuses loop detection | `load_ngoam_page` | v0.3.0 |
| `load_ngoam_page` | `(client) -> NgoamPage` | One request for the features, model and ports; while ngoam is on, one for the counters, and the ACL status and configuration as text | `routes/ngoam` | v0.3.0 |
| `check_ngoam_place` | `(page, ident) -> None` | Nothing to refuse before the lines are built: the switch names a VRF, port or profile it lacks | the VXLAN OAM `ProtocolSite` | v0.3.0 |
| `tool_wait` | `(line) -> float` | How long a tool's line may take: its count, interval, timeout and max-ttl (the switch's defaults where not given), plus room to answer | `NxapiClient.configure_ngoam` | v0.3.0 |
| `build_ngoam_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the page; a tool, clear or loop detection run is described as run, not set | `NxapiClient.configure_ngoam`, `routes/ngoam` | v0.3.0 |

## `app/ptp.py` — PTP: the switch's clock and the ports that run PTP

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_ptp_config` | `(config) -> PtpConfig` | The `ptp` lines at the top of `show running-config`, and each `interface` block's `ptp` lines | `parse_ptp_view` | v0.2.1 |
| `parse_ptp_view` | `(clock, parent, prop, brief, counters, config) -> ProtocolView` | The page: the clock with its state and current settings, one place per PTP port with its settings, and a table of each port's state and message counters | `load_ptp_page` | v0.2.1 |
| `load_ptp_page` | `(client) -> PtpPage` | One request for the feature, ports and VRFs; while ptp is on, one for the clock and ports and the configuration text (a role that may not read the text gives empty forms) | `routes/ptp` | v0.2.1 |
| `build_ptp_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the PTP page | `NxapiClient.configure_ptp`, `routes/ptp` | v0.2.1 |

## `app/telemetry.py` — streaming telemetry: destination groups, sensor groups, subscriptions

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_telemetry_config` | `(config) -> TelemetryConfig` | The `telemetry` block of `show running-config`: the destination profile's lines and each group's and subscription's, by number | `parse_telemetry_view` | v0.2.1 |
| `parse_telemetry_view` | `(transport, sensor_groups, collectors, config) -> ProtocolView` | The page: the profile, a place per destination group, sensor group and subscription with their current values, and tables of the collectors with their state, the running sensor groups and the data collected (the collectors from the transport list alone when the text is missing) | `load_telemetry_page` | v0.2.1 |
| `load_telemetry_page` | `(client) -> TelemetryPage` | One request for the feature and VRFs; while telemetry is on, one for the collectors, sensor groups and data collectors, and the configuration text | `routes/telemetry` | v0.2.1 |
| `build_telemetry_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the Telemetry page | `NxapiClient.configure_telemetry`, `routes/telemetry` | v0.2.1 |

## `app/aaa.py` — AAA: sign-in and accounting methods, RADIUS and TACACS+ servers and groups

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_aaa` | `(bodies, radius_groups, tacacs, ldap=None) -> ProtocolView` | The page from the AAA, RADIUS and VRF reads and the TACACS+ reads (None while TACACS+ is off): the methods, the switch-wide settings, a place per server group (not the built-in radius group), tables of the servers and groups | `load_aaa_page` | v0.2.1 |
| `parse_ldap_servers` | `(output) -> tuple[dict, list[dict]]` | `show ldap-server` as text: the switch-wide timeout, port and skip time, and each server's address, port, wait, bind DN and TLS | `_ldap_view` | v0.3.0 |
| `parse_ldap_groups` | `(output) -> list[dict]` | `show ldap-server groups` as text: each group's name, VRF, servers, search map and whether certificate DN match and group validation are on | `_ldap_view` | v0.3.0 |
| `parse_ldap_config` | `(config) -> tuple[list[str], dict[str, str]]` | `show running-config \| section ldap` as text: the search maps and each group's skip time | `_ldap_view` | v0.3.0 |
| `load_aaa_page` | `(client) -> AaaPage` | One request for the AAA, RADIUS and VRF reads; one for TACACS+, which the switch refuses while it is off | `routes/aaa` | v0.2.1 |
| `build_aaa_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the AAA page; refuses the switch's own radius group | `NxapiClient.configure_aaa`, `routes/aaa` | v0.2.1 |

## `app/licensing.py` — Smart Licensing: the licences and the registration

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_summary` | `(output) -> tuple[tuple[str, str], ...]` | `show license summary` as text: whether Smart Licensing is on, the registration, export control and licence authorization | `parse_licensing` | v0.3.0 |
| `parse_udi` | `(output) -> str` | The model and serial number after `UDI:` in `show license udi` | `parse_licensing` | v0.3.0 |
| `parse_usage` | `(output) -> tuple[tuple[str, ...], ...]` | The rows of `show license usage`: feature, installed, count, status, expiry and comments | `parse_licensing` | v0.3.0 |
| `parse_licensing` | `(on, usage, summary=None, udi=None, config=None) -> ProtocolView` | The page: the usage table, and while it is on the registration facts and the reservation setting | `SMART_LICENSING.parse`, `load_licensing_page` | v0.3.0 |
| `load_licensing_page` | `(client) -> LicensingPage` | `show feature` and `show license usage`; while it is on, the summary, the UDI and the licence lines of the configuration | `routes/licensing` | v0.3.0 |
| `check_licensing_place` | `(page, ident) -> None` | Nothing to check: the page's one scope is the whole switch | the Smart Licensing `ProtocolSite` | v0.3.0 |
| `build_licensing_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the page | `NxapiClient.configure_licensing`, `routes/licensing` | v0.3.0 |

## `app/programmability.py` — gRPC, NETCONF, RESTCONF, NX-SDK, Container Tracker, OpenFlow

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_facts` | `(output) -> tuple[tuple[str, str], ...]` | The `Name : value` lines of a command's text as (name, value) pairs | `parse_programmability` | v0.3.0 |
| `parse_programmability_config` | `(config) -> dict` | The top-level `grpc`, `netconf` and `nxsdk` lines of `show running-config` as setting values by scope | `parse_programmability` | v0.3.0 |
| `parse_programmability` | `(states, config=None, grpc=None, nxsdk=None, openflow=None) -> ProtocolView` | The page: a place for each interface whose feature is on, a note naming those off and a table of all six | `PROGRAMMABILITY.parse`, `load_programmability_page` | v0.3.0 |
| `openflow_instances` | `(config) -> list[Instance]` | Each OpenFlow logical switch and sub-switch the configuration has (`openflow` > `switch N` > `sub-switch M`), with the lines set in it | `parse_programmability` | v0.5.0 |
| `load_programmability_page` | `(client) -> ProgrammabilityPage` | `show feature`; for each feature that is on, the configuration text and its own show command as text | `routes/programmability` | v0.3.0 |
| `check_programmability_place` | `(page, ident) -> None` | Nothing to check: every scope is the whole switch | the Programmability `ProtocolSite` | v0.3.0 |
| `build_programmability_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the page | `NxapiClient.configure_programmability`, `routes/programmability` | v0.3.0 |

## `app/system_settings.py` — the switch-wide settings

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_system_config` | `(config) -> dict` | The page's lines (logging source, DNS and HTTP source, TCP, XML server, ACL log level and the other switch-wide lines) from `show running-config` text, as setting values, the last one where the switch holds several; indented lines are left alone | `parse_system_settings` | v0.3.0 |
| `set_lines` | `(config) -> tuple[tuple[str, str, str], ...]` | (group, setting, line) for every line of the configuration the page sets, `no` lines of settings on by default included, in the page's group order | `parse_system_settings` | v0.5.0 |
| `parse_time_ranges` | `(config) -> list[tuple[str, list[str], dict[str, str]]]` | Each `time-range NAME` of the configuration with its entries and its first repeating entry as setting values | `parse_system_settings` | v0.3.0 |
| `parse_system_settings` | `(config) -> ProtocolView` | The page from the configuration text (None: not read, with a note): the settings, each time range and the table of lines set | `SYSTEM_SETTINGS.parse`, `load_system_settings_page` | v0.3.0 |
| `load_system_settings_page` | `(client) -> SystemSettingsPage` | `show interface brief` and `show vrf` for the interfaces, ports and VRFs the forms offer, then `show running-config` as text | `routes/system_settings` | v0.3.0 |
| `check_system_settings_place` | `(page, ident) -> None` | Nothing to check: the one scope is the whole switch | the page's `ProtocolSite` | v0.3.0 |
| `build_system_settings_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the page, after checking that a fabric LDAP or XMPP server is named by its address or its name (`check_fabric_server`) | `NxapiClient.configure_system_settings`, `routes/system_settings` | v0.3.0 |

## `app/system_settings_access.py` — management access and sign-in security on the switch-wide settings page

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `access_instances` | `(config) -> tuple[Instance, ...]` | The terminal lines, mgmt0 and RADIUS dynamic authorization the configuration has lines for, and each role, with the settings they have (a place with nothing set is not listed) | `parse_system_settings` | v0.5.0 |
| `fabric_instances` | `(config) -> tuple[Instance, ...]` | Each fabric database LDAP, XMPP and RADIUS server of the configuration, by database type and address, with the settings under it | `parse_system_settings` | v0.5.0 |
| `check_fabric_server` | `(scope, values) -> None` | Refuses a fabric LDAP or XMPP server given by both an address and a name, or by neither | `build_system_settings_change` | v0.5.0 |

## `app/system_settings_monitor.py` — logging, NTP, SNMP, sFlow, diagnostics, ICAM, archive, VRF lines and port profiles on the switch-wide settings page

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `monitor_instances` | `(config) -> tuple[Instance, ...]` | The archive, each VRF and its IPv4 and IPv6 address family, each port profile and the packet-drop profile the configuration has lines for, with the settings they have (a place with nothing set is not listed) | `parse_system_settings` | v0.5.0 |

## `app/system_settings_vlan.py` — VLAN lines, first-hop security policies and multicast VLAN registration on the switch-wide settings page

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `vlan_instances` | `(config) -> tuple[Instance, ...]` | Each VLAN with a line of this page, each `vlan configuration`, each IPv6 snooping, DHCPv6 guard and RA guard policy and the `mvr-config` block the configuration has lines for, with the settings they have (a place with nothing set is not listed) | `parse_system_settings` | v0.5.0 |

## `app/system_settings_hardware.py` — VDCs, fabric extenders, SRv6 and other hardware lines on the switch-wide settings page

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `hardware_instances` | `(config) -> tuple[Instance, ...]` | Each VDC, VDC resource template, fabric extender, VP group and SRv6 locator the configuration has, and the fixed places (`line com1`, personality, the global virtual-service block, the spanning-tree pseudo-information block, the SRv6 source address) that have a line of this page, with the settings they have (a fixed place with nothing set is not listed) | `parse_system_settings` | v0.5.0 |


## `app/system_settings_modes.py` — HSRP anycast, EVPN multisite, ESI and EVI, NGOAM connect check, 802.1X profile, fabric database profile maps, VRRS pathways and MDT places on the switch-wide settings page

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `mode_instances` | `(config) -> tuple[Instance, ...]` | Each HSRP anycast group, EVPN multisite border gateway, NGOAM connect check, 802.1X sign-in profile and EVPN instance the configuration has, the Ethernet-segment block, each fabric profile map, the static-host block, each VRRS pathway and each VRF with MDT lines, with the settings they have | `parse_system_settings` | v0.5.0 |


## `app/system_settings_srte.py` — segment-routing traffic engineering on the switch-wide settings page

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `srte_instances` | `(config) -> tuple[Instance, ...]` | Each on-demand color, policy, segment list, candidate path and what is set inside it (dynamic, metric, constraints, disjoint paths, affinities), the PCC, the affinity map and the interface affinities the configuration has | `parse_system_settings` | v0.5.0 |

## `app/show_commands.py` — the show commands of the Commands page

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_token` | `(word) -> frozenset[str] \| Slot` | One word of a form in `show_commands.txt.gz`: a keyword, the keywords of `<a\|b>`, or the `Slot` a value such as `<int:1-4094>` or `<if>` stands for | `catalog` | v0.5.0 |
| `catalog` | `(group="show") -> tuple[tuple[Token, ...], ...]` | Every form of a group, read once: the show commands the switch lists in exec mode (24 484, `app/show_commands.txt.gz`) the actions (5 661, `app/action_commands.txt.gz`) or the debugging and troubleshooting commands (25 841, two files: the forms of the switch's exec list and the forms only its configuration list has) | `step`, `find_commands` | v0.5.0 |
| `parse_line` | `(text, group="show") -> tuple[str, ...]` | The words of a command line the page was sent; ValueError for one that is too long or holds a control character, or, in the show group, does not start with `show` (an action line may be empty: the first word is not chosen yet) | the Commands routes | v0.5.0 |
| `step` | `(words, group="show") -> Step \| None` | What may follow the words (keywords, value slots) and whether they are a whole command; None when no listed form starts with them. Each value must pass its slot's check and no word is shortened, so a line it accepts is a listed form | the Commands routes | v0.5.0 |
| `in_configuration_list` | `(words) -> bool` | True when the words are a whole troubleshooting command that only the switch's configuration list has, not its exec list: it can change the running configuration | `troubleshooting_commands.changes_configuration` | v0.5.0 |
| `find_commands` | `(query, limit=60, group="show") -> tuple[list[str], bool]` | The openings of a group's listed commands that hold every word of the query, shortest first, and whether more matched | the Commands page | v0.5.0 |
| `is_heavy` | `(words) -> bool` | True for a command that can run for minutes or print a great deal (tech-support, internal, consistency-checker, forwarding, routing, logging onboard, running-config all): the page asks before sending it | `commands_run`, `render_commands_page` | v0.5.0 |
| `clip_output` | `(text) -> tuple[str, int]` | The part of an answer the page shows (up to 1 000 000 characters, cut at a line) and how many characters were left out | `commands_run` | v0.5.0 |

## `app/action_commands.py` — what the Commands page's actions do

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `restarts` | `(words) -> bool` | True for an action that restarts the switch (`reload` except `reload cancel`, `factory-reset`, `install all`, `install epld`, `install reset`, `system switchover`): no answer to it is the answer | `commands_act`, `warnings` | v0.5.0 |
| `changes_configuration` | `(words) -> bool` | True for an action that can change the running configuration (`rollback`, `configure replace` except abort, `configure sync`, a copy into running-config): the switch is then marked as having unsaved changes | `commands_act`, `warnings` | v0.5.0 |
| `warnings` | `(words) -> tuple[str, ...]` | What the action does, in plain words, for the question before it runs (restart, erase, clear, unsaved change, session-only setting) | `render_commands_page` | v0.5.0 |
| `confirm_lines` | `(words) -> tuple[str, str]` | The two lines the switch gets, in order: `terminal dont-ask` and the command | `render_commands_page` | v0.5.0 |
| `timeout` | `(words) -> float` | Seconds to wait for the action's answer: two minutes, ten for the slow openings (`install`, `copy`, `tar`, `format`, `factory-reset` and the like) | `commands_act` | v0.5.0 |

## `app/troubleshooting_commands.py` — what the Commands page's debugging and troubleshooting commands do

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `restarts` | `(words) -> bool` | Always False: none of these commands restarts the whole switch by itself (a `test` command that does is reported as possibly still running) | `commands_act` | v0.5.0 |
| `changes_configuration` | `(words) -> bool` | True for a command only the switch's configuration list has (`bloggerd log-dump all`, `l2rib event-history ... size ...`): the switch is then marked as having unsaved changes | `commands_act`, `warnings` | v0.5.0 |
| `warnings` | `(words) -> tuple[str, ...]` | What the command does, in plain words, for the question before it runs (debug on, debug off, debug filter, internal test, restart of a process, a stopped job, a file written, a script run, unsaved change) | `render_commands_page` | v0.5.0 |
| `timeout` | `(words) -> float` | Seconds to wait for the answer: two minutes, ten for `tac-pac` and `bloggerd` | `commands_act` | v0.5.0 |

## `app/interface_settings.py` — the interface settings page

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `interface_places` | `(config) -> tuple[Instance, ...]` | The ports, port-channels, sub-interfaces, mgmt0, port profiles, VLAN interfaces, loopbacks, tunnels and the NVE interface of `show running-config` text that have a line of this page set, with the settings they have (one with nothing set is not listed) | `parse_interface_settings`, `pick_interface_place` | v0.5.0 |
| `parse_interface_settings` | `(config) -> ProtocolView` | The page from the configuration text (None: not read, with a note): the places that have a setting and the table of every line set | `INTERFACE_SETTINGS.parse`, `load_interface_settings_page` | v0.5.0 |
| `load_interface_settings_page` | `(client) -> InterfaceSettingsPage` | `show interface brief` for the ports, then `show running-config` as text | `routes/interface_settings` | v0.5.0 |
| `pick_interface_place` | `(page, place) -> InterfaceSettingsPage` | The page with the place named in `place` (`scope` and `id_<name>`) drawn with its forms and what it has set; a place the switch does not have is said on the page | the page's `ProtocolSite` | v0.5.0 |
| `check_interface_settings_place` | `(page, ident) -> None` | Refuses a port, port-channel, parent port, VLAN interface, loopback, tunnel or NVE interface the switch does not have | the page's `ProtocolSite`, `pick_interface_place` | v0.5.0 |
| `build_interface_settings_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the page | `NxapiClient.configure_interface_settings`, `routes/interface_settings` | v0.5.0 |

## `app/interface_settings_kit.py` — what the interface settings modules share

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `row` | `(kinds, key, label, line, *fields, no=None, group, help="", warning="", check=None, settable=True, removable=True) -> Row` | One setting paired with the kinds of interface it belongs on (`E` port, `P` port-channel, `S` sub-interface, `M` mgmt0, `R` port profile) | `interface_settings_link`, `interface_settings_layer2`, `interface_settings_ip` | v0.5.0 |
| `flag` | `(name, word, label="") -> Field` | A tick box whose word is part of the line | `interface_settings_*` | v0.5.0 |
| `at_least_one` | `(*names, label) -> Callable` | A check that one of several optional fields is filled in | `interface_settings_*` | v0.5.0 |
| `lifetime` | `(value, label) -> None` | Refuses a lifetime that is neither a number of seconds nor `infinite` | `interface_settings_ip` | v0.5.0 |

## `app/twamp.py` — the TWAMP server

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_twamp_config` | `(config) -> dict` | `ip sla server twamp` with its `port` and `timer inactivity` lines, and `ip sla responder twamp`, from the configuration text as setting values by scope | `parse_twamp` | v0.3.0 |
| `parse_standards` | `(output) -> tuple[tuple[str, ...], ...]` | The rows of `show ip sla twamp standards`: feature, organization, standard | `parse_twamp` | v0.3.0 |
| `parse_twamp` | `(config, session=None, standards=None) -> ProtocolView` | The page: the server and the responder, the state the switch prints and the standards table | `TWAMP.parse`, `load_twamp_page` | v0.3.0 |
| `load_twamp_page` | `(client) -> TwampPage` | `show feature`; while the feature is on, the configuration section, the session state and the standards as text | `routes/twamp` | v0.3.0 |
| `check_twamp_place` | `(page, ident) -> None` | Nothing to check: both scopes are the whole switch | the TWAMP `ProtocolSite` | v0.3.0 |
| `build_twamp_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the page | `NxapiClient.configure_twamp`, `routes/twamp` | v0.3.0 |

## `app/rmon.py` — RMON events and alarms

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_events` | `(output) -> list[RmonEvent]` | The events of `show rmon events`: number, log, trap community, description, owner, last fired | `parse_rmon` | v0.3.0 |
| `parse_alarms` | `(output) -> list[RmonAlarm]` | The alarms of `show rmon alarms` or `show rmon hcalarms`: object, interval, samples, thresholds with their events, owner, start-up alarm | `parse_rmon` | v0.3.0 |
| `parse_rmon` | `(events, alarms, hcalarms, info) -> ProtocolView` | The page: a place for each event, alarm and high-capacity alarm, and the alarm count table | `RMON.parse`, `load_rmon_page` | v0.3.0 |
| `load_rmon_page` | `(client) -> RmonPage` | The four `show rmon` reads, as text | `routes/rmon` | v0.3.0 |
| `check_rmon_place` | `(page, ident) -> None` | Nothing to check: every scope is the whole switch | the RMON `ProtocolSite` | v0.3.0 |
| `build_rmon_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the page; an alarm's falling threshold must be below its rising one | `NxapiClient.configure_rmon`, `routes/rmon` | v0.3.0 |

## `app/analytics.py` — flow analytics objects

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_analytics_config` | `(config) -> dict` | The flow exporters, records, monitors, profiles, filters and events and `flow system config` from `show running-config analytics all`, with each one's setting values | `parse_analytics` | v0.3.0 |
| `parse_analytics` | `(config) -> ProtocolView` | The page: a place for each object (none, with a note, while the configuration could not be read) | `ANALYTICS.parse`, `load_analytics_page` | v0.3.0 |
| `load_analytics_page` | `(client) -> AnalyticsPage` | `show feature` and `show vrf`; while the feature is on, the configuration text | `routes/analytics` | v0.3.0 |
| `check_analytics_place` | `(page, ident) -> None` | Nothing to check: every identity is a name the user makes | the Flow analytics `ProtocolSite` | v0.3.0 |
| `build_analytics_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the page | `NxapiClient.configure_analytics`, `routes/analytics` | v0.3.0 |

## `app/maintenance.py` — maintenance mode settings and snapshots

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_mode` | `(output) -> str` | The mode in `show system mode` ("Normal"), or "" when not read | `parse_maintenance` | v0.3.0 |
| `parse_reasons` | `(output) -> list[str]` | The reset reasons that start the switch in maintenance mode, from `show maintenance on-reload reset-reasons` | `parse_maintenance` | v0.3.0 |
| `parse_profiles` | `(output) -> list[tuple[str, str]]` | The profiles of `show maintenance profile` with their lines | `parse_maintenance` | v0.3.0 |
| `parse_snapshots` | `(output) -> list[tuple[str, str, str]]` | The rows of `show snapshots`: name, time, description | `parse_maintenance` | v0.3.0 |
| `parse_maintenance` | `(mode, timeout, maint_delay, snapshot_delay, reasons, profiles, snapshots) -> ProtocolView` | The page: the mode and the settings set, a place for each snapshot, the profiles table and the note that NXray never enters maintenance mode | `MAINTENANCE.parse`, `load_maintenance_page` | v0.3.0 |
| `load_maintenance_page` | `(client) -> MaintenancePage` | The seven reads, as text | `routes/maintenance` | v0.3.0 |
| `check_maintenance_place` | `(page, ident) -> None` | Nothing to check: every scope is the whole switch | the Maintenance mode `ProtocolSite` | v0.3.0 |
| `build_maintenance_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the page; taking or deleting a snapshot is marked as no configuration | `NxapiClient.configure_maintenance`, `routes/maintenance` | v0.3.0 |

## `app/pki.py` — SSH and certificates: the host key, key pairs, trustpoints, certificates

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_certificate` | `(trustpoint, role, block) -> Certificate` | One certificate from its printed `subject=`, `issuer=`, `notAfter=` and `SHA1 Fingerprint=` lines | `parse_certificates` | v0.2.1 |
| `parse_certificates` | `(body) -> list[Certificate]` | Every trustpoint's CA and own certificates from `show crypto ca certificates` (all trustpoints, or one) | `parse_pki` | v0.2.1 |
| `config_places` | `(config) -> tuple[Instance, ...]` | The certificate lookups, the trust pool and each certificate map the configuration (`show running-config \| section crypto`) has lines for, with the settings they have | `parse_pki` | v0.5.0 |
| `parse_pki` | `(bodies, config=None) -> ProtocolView` | The page: the SSH key, a place per key pair and trustpoint with its current settings, the lookups, trust pool and certificate maps from the configuration text, and the certificates table | `load_pki_page` | v0.2.1 |
| `pkcs12_files` | `(listing) -> tuple[str, ...]` | The `.p12` and `.pfx` files of a `dir bootflash:` body | `load_pki_page` | v0.2.1 |
| `load_pki_page` | `(client) -> PkiPage` | One request for the key, key pairs, trustpoints and certificates; the crypto part of the configuration as text (when the account may read it); the file list | `routes/pki` | v0.2.1 |
| `build_pki_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the page, with SSH off and on around a new host key and the trustpoint left before an import | `NxapiClient.configure_pki`, `routes/pki` | v0.2.1 |
| `check_ca_certificates` | `(pasted) -> PastedCa` | Reads pasted PEM CA certificates (refusing other text, a non-CA or more than 10) and writes them again with their SHA1 fingerprints | `routes/pki.pki_authenticate` | v0.2.1 |

## `app/switch_files.py` — bootflash files, the NX-OS image and install, tech-support

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_listing` | `(body) -> Listing` | `dir bootflash:`: the files and folders with size and date, files first, and the space used, free and total | `load_files_page`, `load_software_page` | v0.2.1 |
| `parse_software` | `(version, boot) -> Software` | The version, the running image and the boot images from `show version` and `show boot` | `load_files_page`, `load_software_page` | v0.2.1 |
| `scp_on` | `(feature_body) -> bool` | Whether `show feature` has the SCP server on | `load_files_page` | v0.2.1 |
| `load_files_page` | `(client) -> FilesPage` | The listing, the images in use (never deleted) and whether SCP is on | `routes/switch_files` | v0.2.1 |
| `check_delete` | `(page, name) -> None` | ValueError for a name that is not a plain file on bootflash, or an image in use | `files_delete` | v0.2.1 |
| `check_upload` | `(page, name, size) -> None` | ValueError for a bad or existing name, an empty file, or too little room left | `files_upload` | v0.2.1 |
| `upload_work` | `(session, local, size, name) -> Callable` | The job copying an upload to bootflash with SCP, removing NXray's copy either way | `files_upload` | v0.2.1 |
| `save_upload` | `(source, data_dir) -> tuple[Path, int]` | Copies an uploaded file into the data folder, as the request's own copy goes once it ends | `files_upload` | v0.2.1 |
| `parse_install_status` | `(body) -> InstallStatus` | `show install all status`: the images and versions, the compatibility result and the steps | `load_software_page` | v0.2.1 |
| `load_software_page` | `(client) -> SoftwarePage` | The version and boot images, the `.bin` images on bootflash, the free space and the last install | `routes/switch_files` | v0.2.1 |
| `check_image` | `(page, name) -> None` | ValueError unless `name` is an image on bootflash | the Software routes | v0.2.1 |
| `checksum_word` | `(expected) -> tuple[str, str]` | The pasted checksum in lower case and `md5sum`, `sha256sum` or `sha512sum` for its length | `checksum_work`, `software_checksum` | v0.2.1 |
| `checksum_work` | `(session, image, expected) -> Callable` | The job having the switch work out the image's checksum and comparing it | `software_checksum` | v0.2.1 |
| `parse_impact` | `(printed) -> dict[str, str]` | The compatibility check's result, versions and notes from what `show install all impact` prints | `impact_work` | v0.2.1 |
| `impact_work` | `(session, image) -> Callable` | The job running the switch's compatibility check for an image | `software_check` | v0.2.1 |
| `ready_to_install` | `(checksum, impact, image) -> str` | Why an image may not be installed yet: both jobs must have passed for it | `render_software_page`, `software_install` | v0.2.1 |
| `install_work` | `(session, image) -> Callable` | The job running `install all nxos ... non-interruptive`; the session dropping after the restart message is a good end | `software_install` | v0.2.1 |
| `tech_path` | `(data_dir, switch_id) -> Path` | Where a switch's collected tech-support is kept | the Tech support routes | v0.2.1 |
| `tech_file` | `(data_dir, switch_id) -> TechFile \| None` | The collected tech-support with its size and time, if any | the Tech support routes | v0.2.1 |
| `tech_work` | `(session, target) -> Callable` | The job running `show tech-support` into a gzipped file, replacing the last one once whole | `tech_collect` | v0.2.1 |

`app/switch_jobs.py` holds the background jobs (`Jobs`, `Job`): one of each kind per
switch at a time, in memory only, run at once in tests (`Jobs(background=False)`).

## `app/on_switch.py` — NXray running on the switch itself

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `status_command` | `() -> str` | The command that has the install tool print its status | `read_on_switch` | v0.4.0 |
| `action_command` | `(action, version="") -> str` | The command for start, stop, restart, update (newest release or a checked version) or remove (the tool's `undo --yes`); ValueError for anything else | `action_work` | v0.4.0 |
| `local_update_command` | `(version) -> list[str]` | The command an NXray on the switch runs to update itself: the tool's `update --version` through `sudo -n`; ValueError for a version that is not a version number | `start_switch_update` | v0.4.0 |
| `save_sflow_port` | `(port, path=SETTINGS_FILE) -> str \| None` | Keep `NXRAY_SFLOW_PORT=port` in the settings file the install tool starts NXray with (replace the line, or add one), so the sFlow collector comes back after a restart; None when saved, else why not | `_collector_words` (Traffic page) | v0.4.0 |
| `parse_status` | `(printed) -> OnSwitch \| None` | The tool's `key: value` lines as a result; not installed, or None when the tool is not on the switch | `read_on_switch` | v0.4.0 |
| `read_on_switch` | `(session) -> OnSwitch \| None` | Asks the switch over SSH what the tool says | `routes/on_switch` | v0.4.0 |
| `action_work` | `(session, action, version="") -> Callable` | The job running one action; it ends well only when the tool printed that it went through | `on_switch_action` | v0.4.0 |
| `on_switch_page` | `(request, username) -> Response` | `GET /on-switch`: what the install tool says about NXray on this switch; NXray admin only | router | v0.4.0 |
| `on_switch_read` | `(request, username, csrf, admin_user, admin_password) -> Response` | `POST /on-switch/read`: shows the install, read with the admin login typed on the page (NXray on this switch, no stored login); used once, never kept | router | v0.5.0 |
| `on_switch_action` | `(request, action, username, csrf, confirm, version, admin_user, admin_password) -> Response` | `POST /on-switch/<action>`: starts the job, asking first for everything but start (and for the admin login when NXray on this switch has none stored) | router | v0.4.0 |

## `app/vxlan.py` — VXLAN and EVPN: the NVE interface, VNIs, EVPN settings, and every setting

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_vxlan_config` | `(config: str) -> VxlanConfig` | `show running-config vxlan` text as a tree by its indentation (`children(*path)`, `has(*path)`) | `load_vxlan_page`, and other pages' configuration readers (`nat.parse_nat_config`, `track.parse_track_config`, `igmp_snooping.parse_snooping_config`, `nbm.parse_nbm_config`, `trm.parse_trm_config`, ...) | v0.2.1 |
| `parse_vxlan` | `(bodies, config=None) -> ProtocolView` | The page from `show nve interface`, `show nve peers`, `show nve vni` and the configuration (None when the role may not read it): the NVE interface, VLAN to VNI lines, member VNIs, EVPN blocks and VRF lines as places, the peers and VNIs as tables | `VXLAN.parse`, `load_vxlan_page` | v0.2.1 |
| `load_vxlan_page` | `(client) -> VxlanPage` | One request for the features, VLANs and VRFs, then the `show nve` commands and the configuration text (`show_text`) while the features are on; a role that may not read the text gives the page without it | `routes/vxlan` | v0.2.1 |
| `build_vxlan_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the VXLAN page | `NxapiClient.configure_vxlan`, `routes/vxlan` | v0.2.1 |
| `target_field` | `(label="Value") -> Field` | A route distinguisher or route-target value field | the VXLAN EVPN and VRF settings, `mpls` VPN VRFs | v0.2.1 |
| `check_target` | `(values) -> None` | Refuses a `target` that is not auto, ASN:number or address:number | the VXLAN EVPN and VRF settings, `mpls` VPN VRFs | v0.2.1 |

## `app/switch_zone.py` — the switch's own time zone, from a zone name

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `zone_for_switch` | `(name, year) -> SwitchZone` | The `clock timezone` name, hours and minutes and the `clock summer-time` rule for a zone name such as `America/New_York`, read from the time zone database and checked against the other years; `ValueError` in plain words for a zone the switch cannot hold | `switch_admin._zone_match_change` | v0.4.1 |

## `app/switch_admin.py` — Switch admin: name, clock and NTP, DNS, logging, SNMP, banner, and the log

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_admin_config` | `(config: str) -> AdminConfig` | `show running-config` text: the hostname, banner (one line or several), time zone, summer time, domain name and lookups, name servers (also those inside a `vrf context`), NTP servers, logging settings and servers, SNMP contact, location, communities and trap receivers | `parse_switch_admin` | v0.1.0 |
| `parse_ntp_status` | `(body) -> list[NtpPeer]` | `show ntp peer-status`: each server with its VRF, stratum, reach, delay and whether the clock follows it | `parse_switch_admin` | v0.1.0 |
| `ntp_server_kept` | `(client, address, vrf) -> bool \| None` | Whether the running configuration now holds `ntp server <address>` in that VRF; None when the role may not read it | the Switch admin `ProtocolSite`'s `verify` | v0.4.1 |
| `clock_text` | `(body) -> tuple[str, str]` | `show clock`: the time as the switch writes it and its source | `parse_switch_admin` | v0.1.0 |
| `switch_clock_offset` | `(switch_time, zone, summer=None) -> int | None` | Seconds the switch's clock is ahead of UTC, from the zone name its `show clock` text ends its time with (UTC, the zone set on the switch, or its summer-time name); None for another name | `switch_clock_moment`, `_clock_now_values` | v0.4.1 |
| `switch_clock_moment` | `(switch_time, zone, summer=None) -> float | None` | The Unix time the switch's `show clock` text names; None when its zone cannot be told | `clock_in_zone` | v0.4.1 |
| `clock_in_zone` | `(switch_time, zone, summer=None) -> str` | The switch's `show clock` text written on the clock of the zone chosen under Settings (`2026-11-28 08:27:42 EST`); the text unchanged when its zone cannot be told | `_time_fact` | v0.4.0 |
| `clock_follows_a_source` | `(source: str) -> bool` | True when the clock's source is NTP or PTP, which makes the switch refuse `clock set` | `parse_switch_admin` | v0.4.1 |
| `parse_switch_admin` | `(bodies, ntp_body=None, config_text=None) -> ProtocolView` | The page from the reads, NTP status (None when refused) and the configuration text (None when the role may not read it): the switch's facts and current values, each NTP, DNS and logging server and SNMP trap receiver; SNMP communities masked | `SWITCH_ADMIN.parse`, `load_switch_admin_page` | v0.1.0 |
| `load_switch_admin_page` | `(client) -> SwitchAdminPage` | One request for the reads, one for NTP, one for the configuration text (`show_text`); a role that may not read it gives the page without it | `routes/switch_admin` | v0.1.0 |
| `build_admin_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the Switch admin page; the two buttons, the Clock group's "Time zone" list (the switch's zone and summer-time lines for the picked zone) and "Set the time from NXray" (`clock set` with NXray's clock in the switch's zone) are worked out here | `NxapiClient.configure_switch_admin`, `routes/switch_admin` | v0.1.0 |
| `vrf_choices` | `(vrf_body) -> tuple[str, ...]` | The VRFs in `show vrf` for a VRF field's list: default, management, then the others | `load_switch_admin_page`, `dhcp_security.load_dhcp_page`, `ip_sla.load_ip_sla_page`, `nat.load_nat_page`, `epbr.load_epbr_page`, `track.load_track_page`, `nbm.load_nbm_page`, `trm.load_trm_page` | v0.1.0 |
| `log_command` | `(lines: int) -> str` | `show logging last <n>` for 50, 200 or 1000; ValueError otherwise | `load_switch_log` | v0.1.0 |
| `parse_log` | `(output, search="", worst=None) -> list[LogLine]` | The log's lines newest first, each with its severity from `%FACILITY-5-NAME:`, kept to those containing `search` and of `worst` or more urgent | `routes/switch_admin.switch_log_page` | v0.1.0 |
| `load_switch_log` | `(client, lines) -> str` | The last lines of the switch's log as it prints them (`show_text`) | `routes/switch_admin.switch_log_page` | v0.1.0 |

## `app/acls.py` — ACLs: IPv4, IPv6 and MAC access lists, object groups, VLAN access maps, TCAM

Described with the parts of `app/protocols.py`: scopes for each kind of ACL (made
and deleted from the page, entries as settings) and for applying one to a layer
3 interface or a switched port; from role version 14 also MAC ACLs, object
groups, VLAN access maps and filters, and the TCAM regions. New field kinds in
`app/protocols.py`: `aclnet4` and `aclnet6` (any, a network, one address as /32
or /128, or `addrgroup <name>`), `l4port` (22, 1024-65535, >1023, <1024, !=23
as `eq`, `range`, `gt`, `lt`, `neq`, or `portgroup <name>`), `aclmac` (any, an
address, or an address and mask), `ethertype` (0x0600-0xffff), and `arpip` and
`arpmac` (any or `host <address>`, for ARP ACLs).

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `capture_field` | `(name="session") -> Field` | The ACL capture session field (1 to 48): an ACL's own `capture session` line or an optional entry option; the ARP ACL setting uses it too | `_entry_settings`, `dhcp_security.ARP_ACL` | v0.5.0 |
| `parse_acl_config` | `(config) -> AclConfig` | The IPv4, IPv6 and MAC ACLs, their entry lines and statistics, the object groups, VLAN access maps and filters, the TCAM sizes set, and the interfaces and ports the ACLs apply on, from `show running-config` | `parse_acls` | v0.1.0 |
| `parse_tcam_regions` | `(text) -> list[tuple[str, str, str]]` | `show hardware access-list tcam region` as text: each region's name, what it is for and its size in entries | `parse_acls`, `nat.nat_regions`, `nbm.load_nbm_page` | v0.1.0 |
| `parse_acls` | `(bodies, config_text=None, tcam_text=None) -> ProtocolView` | The ACLs page: each IPv4, IPv6 and MAC ACL with its entries and where it applies, each object group, VLAN access map entry and VLAN filter, each interface with its ACLs, a table of every ACL, one of the groups and maps, and one of the TCAM regions; a note when the configuration cannot be read | `ACLS.parse`, `load_acls_page` | v0.1.0 |
| `needs_v14` | `(scope, setting) -> bool` | Whether an ACLs page change needs role version 14 (MAC ACLs, object groups, VLAN access maps and filters, TCAM, MAC port ACLs) | `routes/security.acl_needs` | v0.1.0 |
| `layer3_names` | `(brief) -> tuple[str, ...]` | VLAN interfaces up to Vlan254 and routed ports and port-channels in `show interface brief` | `load_acls_page` | v0.1.0 |
| `load_acls_page` | `(client) -> AclPage` | One request for the interfaces and VLANs, one for the configuration text, one for the TCAM regions (`show_text`; None when refused) | `routes/security` | v0.1.0 |
| `build_acl_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the ACLs page | `NxapiClient.configure_acl`, `routes/security` | v0.1.0 |

## `app/dhcp_security.py` — DHCP and ARP: DHCP snooping and relay, ARP inspection, IP Source Guard

Described with the parts of `app/protocols.py`: a switch-wide scope, a switched
port scope, a layer 3 interface scope for the DHCP servers, and ARP ACLs (made
and deleted from the page).

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_dhcp_config` | `(config) -> DhcpConfig` | The DHCP snooping, relay, ARP inspection and IP Source Guard lines of `show running-config`, switch-wide and per interface, with NX-OS's defaults for missing lines, and the ARP ACLs | `parse_dhcp` | v0.1.0 |
| `parse_bindings` | `(text) -> list[tuple[str, ...]]` | `show ip dhcp snooping binding` as text: MAC, IP address, lease, type, VLAN and interface per binding | `parse_dhcp` | v0.1.0 |
| `parse_dhcp` | `(bodies, config_text=None, binding_text=None) -> ProtocolView` | The DHCP and ARP page: the switch-wide settings, each port, each relaying interface and ARP ACL, and tables of the ports, the relays and the bindings (learned and fixed); a note when the configuration cannot be read | `DHCP.parse`, `load_dhcp_page` | v0.1.0 |
| `load_dhcp_page` | `(client) -> DhcpPage` | One request for the feature, ports, VLANs and VRFs, one for the configuration text, one for the bindings (while the dhcp feature is on) | `routes/security` | v0.1.0 |
| `build_dhcp_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the DHCP and ARP page | `NxapiClient.configure_dhcp`, `routes/security` | v0.1.0 |

## `app/port_security.py` — Port security on the switched front ports

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `parse_port_security_config` | `(config) -> dict[str, PortSecurity]` | Every port with a `switchport port-security` line, and its settings and known addresses | `parse_port_security` | v0.1.0 |
| `parse_port_security` | `(bodies, config_text=None) -> ProtocolView` | The Port security page: each port's settings with NX-OS's defaults filled in, and a table | `PORT_SECURITY.parse`, `load_port_security_page` | v0.1.0 |
| `load_port_security_page` | `(client) -> PortSecurityPage` | One request for the feature, ports and VLANs, one for the configuration text; the page names the port-security feature when it is off | `routes/security` | v0.1.0 |
| `build_port_security_change` | `(scope, setting, action, ident, values) -> ProtocolChange` | `build_change` for the Port security page | `NxapiClient.configure_port_security`, `routes/security` | v0.1.0 |

## `app/config_tools.py` — backups, checkpoints, comparing and rolling back

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `clean_config` | `(config) -> list[str]` | A configuration's lines without the `!Time:` and similar lines about when it was printed | `config_diff` | v0.1.0 |
| `config_sections` | `(config) -> list[tuple[str, list[str]]]` | Each top-level line with the indented lines under it, stripped | `acls.parse_acl_config`, `port_security.parse_port_security_config`, `dhcp_security.parse_dhcp_config` | v0.1.0 |
| `config_diff` | `(first, second, context=3) -> list[DiffLine]` | What changes from one configuration to another, with unchanged lines around each change and gaps between | `routes/config_page` | v0.1.0 |
| `diff_counts` | `(diff) -> tuple[int, int]` | Lines removed and added in a comparison | `routes/config_page` | v0.1.0 |
| `parse_checkpoints` | `(output) -> list[str]` | The checkpoint names in `show checkpoint summary` | `load_configs` | v0.1.0 |
| `checkpoint_name` | `(backup_id) -> str` | `nxray-<id>`, the switch checkpoint of a backup | `routes/config_page` | v0.1.0 |
| `validate_note` | `(note) -> str` | A backup's note: one printable line of at most 200 characters | `store_backup`, `routes/config_page` | v0.1.0 |
| `store_backup` | `(conn, switch_id, *, config, created_by, switch, note="", now=None) -> int` | Stores a configuration of a switch; its backup number | `routes/config_page` | v0.1.0 |
| `set_backup_checkpoint` | `(conn, switch_id, backup_id, checkpoint) -> None` | Notes the switch checkpoint made with a backup | `routes/config_page` | v0.1.0 |
| `list_backups` | `(conn, switch_id, limit=200) -> list[Backup]` | A switch's backups, newest first, without their text | `routes/config_page` | v0.1.0 |
| `get_backup` | `(conn, switch_id, backup_id) -> tuple[Backup, str] \| None` | One backup of that switch and its text; None for another switch's, so it is never compared with or rolled back onto the wrong one | `routes/config_page` | v0.1.0 |
| `delete_backup` | `(conn, switch_id, backup_id) -> bool` | Deletes a backup of that switch from NXray | `routes/config_page` | v0.1.0 |
| `list_checkpoints` | `(client) -> list[str]` | The checkpoint names on the switch (`show checkpoint summary`) | `load_configs`, `config_auto.prune_scheduled` | v0.5.0 |
| `create_backup_checkpoint` | `(target, backup_id, transport=None) -> str` | Makes the switch checkpoint that goes with a backup; its name, `NxapiError` when refused | `routes/config_page`, `config_auto.scheduled_backup` | v0.5.0 |
| `load_configs` | `(client) -> SwitchConfigs` | The running and saved configurations and the checkpoints, as text; None for what the role may not read | `routes/config_page` | v0.1.0 |
| `load_running` | `(client) -> str` | `show running-config` as text | `routes/config_page` | v0.1.0 |

## `app/config_auto.py` — automatic backups and the outside-change notice

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `load_schedule` | `(conn, switch_id) -> Schedule` | A switch's automatic-backup schedule; off until set | `backup_due`, `scheduled_backup`, `routes/config_page` | v0.5.0 |
| `save_schedule` | `(conn, switch_id, schedule) -> None` | Stores a switch's schedule | `routes/config_page` | v0.5.0 |
| `parse_schedule` | `(form) -> Schedule` | The schedule typed on the Config page; `ValueError` says what is wrong | `routes/config_page` | v0.5.0 |
| `last_slot` | `(schedule, now) -> float \| None` | The newest moment up to now the schedule asks for a backup, on the chosen time zone's clock | `backup_due` | v0.5.0 |
| `last_scheduled_backup` | `(conn, switch_id) -> float \| None` | When the newest automatic backup of a switch was taken | `backup_due`, `routes/config_page` | v0.5.0 |
| `backup_due` | `(conn, switch_id, now) -> bool` | Whether a scheduled moment has passed with no automatic backup since | `scheduled_backup` | v0.5.0 |
| `hour_words` | `(hour) -> str` | An hour as the pages write a time, `02:00` or `2:00 AM` | `schedule_words`, `routes/config_page` | v0.5.0 |
| `schedule_words` | `(schedule) -> str` | The schedule in words | `routes/config_page` | v0.5.0 |
| `prune_scheduled` | `(db_path, switch_id, keep, target, transport) -> int` | Deletes automatic backups beyond the newest `keep`, with their switch checkpoints; one whose checkpoint stays on the switch is kept | `scheduled_backup` | v0.5.0 |
| `scheduled_backup` | `(db_path, switch_id, host, running, now, target, transport, *, checkpoints) -> int \| None` | Takes the automatic backup when one is due, from a configuration just read; its number | `history.Sampler` | v0.5.0 |
| `mark_nxray_change` | `(conn, switch_id, now) -> None` | Notes that NXray just changed the switch, so the difference is not an outside change | `dependencies.note_activity`, `role_upgrade` | v0.5.0 |
| `outside_change` | `(conn, switch_id) -> OutsideChange \| None` | The change made outside NXray that is open on a switch | `dashboard_attention.config_attention`, `routes/config_page` | v0.5.0 |
| `known_config` | `(conn, switch_id) -> str \| None` | The configuration NXray last knew of a switch | `routes/config_page` | v0.5.0 |
| `accept_changes` | `(conn, switch_id, running, now) -> None` | Takes the running configuration as the one NXray knows; the notice goes | `routes/config_page` | v0.5.0 |
| `check_running` | `(conn, switch_id, running, started) -> OutsideChange \| None` | Compares one read of the running configuration with the one NXray knew; a difference counts as outside once a second read still sees it and NXray made no change since | `history.Sampler` | v0.5.0 |

## `app/switch_events.py` — what changed on the switch since anyone last looked

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `read_events` | `(client, ports) -> Reading` | One read of the tables the comparison needs (features, MAC table, port-channels, last restart, CDP and LLDP neighbors) plus each interface's link state from the sample | `history.Sampler` | v0.5.0 |
| `port_title` | `(name, description, labels) -> str` | A port's name with its NXray label, else its description: `Ethernet1/5 (NAS)` | `watch`, `dashboard_attention` | v0.5.0 |
| `port_page` | `(name) -> str` | A port's own page's address | `compare`, `address_events`, `dashboard_attention` | v0.5.0 |
| `compare` | `(old, new, title) -> list[Event]` | The differences between two states: restart, links, port-channel members, neighbors, features; a part either state does not know is not a change | `watch` | v0.5.0 |
| `address_events` | `(known, macs, title) -> tuple[list[Event], dict]` | New and moved addresses against those the switch has had, at most `MAC_LINES_PER_READ` lines and one summing up the rest; the table to remember | `watch` | v0.5.0 |
| `load_state` | `(conn, switch_id) -> State \| None` | What the last read found; None for a switch not read before | `watch` | v0.5.0 |
| `load_known_macs` | `(conn, switch_id) -> dict` | Each (address, VLAN) a switch has had and the port it was last seen on | `watch` | v0.5.0 |
| `watch` | `(conn, switch_id, reading, labels, now) -> list[Event]` | Compares a read with the one before, stores the lines and remembers the read; the first read stores nothing but what is there | `history.Sampler` | v0.5.0 |
| `purge` | `(conn, now, keep_days=30) -> int` | Deletes the lines, and the addresses not seen in that long, of every switch | `history.purge` | v0.5.0 |
| `list_events` | `(conn, switch_id, *, kind="", since=0.0, search="", limit=500) -> list[Recorded]` | A switch's lines newest first, filtered by kind, time and text (taken literally) | `dashboard_changes`, `routes/changes` | v0.5.0 |
| `last_visit` | `(conn, user_id, switch_id) -> float` | When an account last opened the Changes page; 0 when never | `dashboard_changes`, `routes/changes` | v0.5.0 |
| `mark_visited` | `(conn, user_id, switch_id, now) -> None` | Notes that an account opened the Changes page | `routes/changes` | v0.5.0 |
| `count_since` | `(conn, switch_id, since) -> int` | How many lines are newer than a time | `dashboard_changes` | v0.5.0 |
| `dashboard_changes` | `(conn, user_id, switch_id, limit=5) -> tuple[list[Recorded], int]` | The Dashboard's newest lines of the last seven days, and how many are new since the account's last visit | `routes/dashboard`, `routes/live` | v0.5.0 |

## `app/switch_messages.py` — syslog lines and SNMP traps from the switch

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `decode_syslog` | `(data) -> Message` | A syslog datagram (NX-OS, RFC 3164 or 5424) as a message with its `FACILITY-SEVERITY-MNEMONIC` tag and text; `MessageError` for an empty or too long one | `message_listener.MessageListeners.receive` | v0.5.0 |
| `decode_trap` | `(data) -> Trap` | An SNMP version 1 or 2c trap, bounds-checked, as the community it carried and a message; `MessageError` for version 3, informs and anything damaged | `message_listener.MessageListeners.receive` | v0.5.0 |
| `category_of` | `(message, own_users=()) -> str` | Which kind the Settings page can act on a message is: link, power, fan, temperature, configuration change ("" for none); a configuration change by NXray's own account is none | `with_category` | v0.5.0 |
| `with_category` | `(message, own_users=()) -> Message` | The message with its kind worked out | `message_listener.MessageListeners.receive` | v0.5.0 |
| `load_message_settings` | `(conn) -> MessageSettings` | Whether NXray listens for syslog and traps, on which ports, and which kinds act | `message_listener`, `routes/settings_page`, `routes/messages`, `routes/switch_admin` | v0.5.0 |
| `save_message_settings` | `(conn, secret_key, form) -> MessageSettings` | Checks and keeps the Settings page's form (ports, community, kinds); makes the trap community when traps are turned on without one | `routes/settings_page.settings_messages` | v0.5.0 |
| `trap_community` | `(conn, secret_key) -> str` | The community a trap must carry, decrypted; "" when none | `message_listener`, `routes/switch_admin` | v0.5.0 |
| `new_community` | `() -> str` | A random trap community of 24 letters and digits | `save_message_settings` | v0.5.0 |
| `store_messages` | `(conn, rows) -> None` | Keeps received messages | `message_listener.MessageListeners` | v0.5.0 |
| `purge_messages` | `(conn, now, keep_days=KEEP_DAYS) -> int` | Deletes messages older than 14 days and, per switch, all but the newest 50 000 | `message_listener.MessageListeners` | v0.5.0 |
| `list_messages` | `(conn, switch_id, *, source="", worst=None, category="", since=0.0, search="", limit=500) -> list[StoredMessage]` | A switch's messages newest first, filtered (text taken literally) | `routes/messages` | v0.5.0 |
| `count_messages` | `(conn, switch_id) -> int` | How many messages are kept for a switch | tests | v0.5.0 |

## `app/netbox.py` — the NetBox settings and client

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `load_netbox_settings` | `(conn) -> NetBoxSettings` | The saved NetBox address, certificate check, device-making choice, site, role and schedule; never the token | `routes/settings_page`, `netbox_sync` | v0.5.1 |
| `netbox_token` | `(conn, secret_key) -> str` | The API token, decrypted; "" when none or the secret key changed | `routes/settings_page.settings_netbox_test`, `netbox_sync._run` | v0.5.1 |
| `clean_url` | `(text) -> str` | NetBox's address as kept: http or https, a host, no user name, query or trailing `/` or `/api`; `NetBoxSettingsError` otherwise | `save_netbox_settings` | v0.5.1 |
| `save_netbox_settings` | `(conn, secret_key, form) -> NetBoxSettings` | Checks and keeps the Settings page's NetBox form (token encrypted; empty token keeps the old one; empty address forgets it all) | `routes/settings_page.settings_netbox` | v0.5.1 |
| `slugify` | `(text) -> str` | A NetBox slug for a name | `netbox_sync._device` | v0.5.1 |
| `check_connection` | `(client) -> str` | Proves the address and token work (NetBox's version, one read); the sentence the page shows, or `NetBoxError` | `routes/settings_page.settings_netbox_test` | v0.5.1 |

## `app/netbox_sync.py` — copying a switch into NetBox

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `interface_type` | `(hardware, bandwidth_bits=0) -> str` | NetBox's interface type for a port, from the fastest speed the switch says it can run | `build_facts` | v0.5.1 |
| `speed_kbps` | `(port) -> int \| None` | A port's speed for NetBox: what the link runs while up, else the speed set; `None` on automatic speed while down | `build_facts` | v0.5.1 |
| `build_facts` | `(hostname, inventory, ports, vlans, routing, channels) -> Facts` | What NetBox should hold about a switch: the device, VLANs, interfaces (ports, port channels, VLAN interfaces), addresses and inventory items; pure | `read_facts`, tests | v0.5.1 |
| `read_facts` | `(client) -> Facts` | Reads a switch with `show` commands only and builds its facts | `sync_switch` | v0.5.1 |
| `sync_facts` | `(nb, facts, settings) -> Report` | Writes the facts into NetBox, adding and changing only (never deleting); a failure of the device stops it, any other part is a problem in the report | `sync_switch` | v0.5.1 |
| `store_result` | `(conn, result) -> None` | Keeps a switch's latest sync result | `sync_switch` | v0.5.1 |
| `load_results` | `(conn) -> dict[int, SyncResult]` | The latest sync result of each switch | `routes/settings_page`, `due_switches` | v0.5.1 |
| `sync_switch` | `(settings, switch_id, *, nxapi_transport=None, netbox_transport=None, now=time.time) -> SyncResult \| None` | Syncs one switch and keeps the result; `None` when another sync is running | `sync_all`, `start_netbox_scheduler` | v0.5.1 |
| `sync_all` | `(settings, *, nxapi_transport=None, netbox_transport=None) -> list[SyncResult] \| None` | Syncs every switch; `[]` with none set up, `None` when another sync is running | `routes/settings_page.settings_netbox_sync` | v0.5.1 |
| `due_switches` | `(conn, now) -> list[int]` | The switches whose automatic sync is due (a failed one is retried after 15 minutes) | `start_netbox_scheduler` | v0.5.1 |
| `start_netbox_scheduler` | `(settings, nxapi_transport=..., netbox_transport=...) -> threading.Event` | Runs the due syncs on a thread of its own until the event is set | `main.lifespan` | v0.5.1 |

## `app/messages_setup.py` — pointing the switch at NXray's listeners

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `default_address` | `(*candidates) -> str` | The first candidate that is one host's IPv4 address, for the "Send to NXray" form | `routes/switch_admin.send_to_nxray_card` | v0.5.0 |
| `plan_send` | `(what, address, vrf, settings, community) -> list[Step]` | The Switch admin changes that make the switch send syslog (level 5) or SNMP traps (2c, with the community) to NXray; `SetupError` while NXray is not listening for it | `routes/switch_admin.switch_admin_send_to_nxray` | v0.5.0 |

## `app/routes/messages.py` — the Messages page

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `messages_page` | `(request, username, source, level, kind, when, search) -> Response` | `GET /messages`: what the switch sent NXray, filtered, with how each listener stands and what was not kept | the router | v0.5.0 |

## `app/activity.py` — the activity log

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `record_activity` | `(conn, username, area, what, switch="", now=None) -> None` | Records one change and deletes lines older than `KEEP_DAYS` | `dependencies.note_activity` | v0.1.0 |
| `list_activity` | `(conn, *, username="", area="", search="", limit=500) -> list[Activity]` | The changes newest first, filtered by account, area and text (taken literally) | `routes/activity` | v0.1.0 |
| `activity_choices` | `(conn) -> tuple[list[str], list[str]]` | The accounts and areas in the log, for the filters | `routes/activity` | v0.1.0 |
| `activity_csv` | `(entries) -> str` | The entries as CSV, with cells that start like a formula made inert | `routes/activity` | v0.1.0 |

## `app/exports.py` — CSV downloads

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `csv_text` | `(header, rows) -> str` | A header line and rows as CSV, a cell that starts like a formula (`=`, `+`, `-`, `@`) made inert | `activity.activity_csv`, the CSV builders below | v0.5.0 |
| `csv_response` | `(text, filename) -> Response` | The CSV as a file for the browser to save | `routes/ports.ports_download`, `routes/neighbors` downloads | v0.5.0 |
| `ports_csv` | `(ports, channels) -> str` | The ports as CSV: state, speed, VLAN, port-channel, rates, errors and the transceiver's type, vendor, part number and serial | `routes/ports.ports_download` | v0.5.0 |
| `macs_csv` | `(macs) -> str` | The MAC address table as CSV | `routes/neighbors.macs_download` | v0.5.0 |
| `arp_csv` | `(arps) -> str` | The ARP table as CSV | `routes/neighbors.arp_download` | v0.5.0 |
| `neighbors_csv` | `(neighbors) -> str` | The CDP and LLDP neighbors as CSV | `routes/neighbors.neighbors_download` | v0.5.0 |

## `app/api_tokens.py` — API tokens

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `check_token_name` | `(name) -> str` | The token's name with its spaces tidied; raises `TokenError` for an empty, too long or unprintable one | `create_token` | v0.5.0 |
| `create_token` | `(conn, user_id, name, now=None) -> tuple[str, ApiToken]` | Makes a token for an account (at most `MAX_TOKENS`): the token, never available again, and its record; only its SHA-256 is stored | `routes/users.account_token_create` | v0.5.0 |
| `list_tokens` | `(conn, user_id) -> list[ApiToken]` | An account's tokens, oldest first, without the tokens | `routes/users` | v0.5.0 |
| `revoke_token` | `(conn, user_id, token_id) -> ApiToken \| None` | Deletes one of the account's own tokens; None when it has no such token | `routes/users.account_token_revoke` | v0.5.0 |
| `bearer_token` | `(header) -> str \| None` | The token in an `Authorization: Bearer` header; None for anything else | `dependencies.token_account` | v0.5.0 |
| `account_for_token` | `(conn, token, now=None) -> User \| None` | The account a token belongs to (None for an unknown token or a disabled account), noting the use at most once a minute | `dependencies.token_account` | v0.5.0 |

## `app/metrics.py` — the figures for other programs

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `snapshot_max_age` | `(settings) -> float` | How old a switch's newest sample may be before its figures are no longer offered: three sample intervals, at least three minutes | `collect` | v0.5.0 |
| `collect` | `(conn, store, settings, now) -> list[SwitchFigures]` | Each switch's newest sample (from the `SnapshotStore` the sampler fills, nothing read from the switch) and its open alerts | `routes/api` | v0.5.0 |
| `render_prometheus` | `(version, figures) -> str` | The figures in the Prometheus text format | `routes/api.metrics` | v0.5.0 |
| `switches_json` | `(figures) -> list[dict]` | Each switch's system figures as plain values, null without a recent sample | `routes/api.api_switches` | v0.5.0 |
| `ports_json` | `(snapshot) -> dict` | A switch's ports as plain values, with when they were read | `routes/api.api_ports` | v0.5.0 |
| `alerts_json` | `(conn) -> list[dict]` | The problems open now, on every switch | `routes/api.api_alerts` | v0.5.0 |

## `app/routes/api.py` — `/metrics` and the JSON API

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `metrics_enabled` | `(request) -> None` | Makes `/metrics` a 404, for every caller, unless `NXRAY_ENABLE_METRICS` is set | `metrics` | v0.5.0 |
| `metrics` | `(request) -> Response` | `GET /metrics`: the figures as Prometheus text; needs an API token | router | v0.5.0 |
| `api_switches` | `(request) -> Response` | `GET /api/v1/switches`: each switch with its system figures and open alerts; needs an API token | router | v0.5.0 |
| `api_ports` | `(request, switch_id) -> Response` | `GET /api/v1/switches/<id>/ports`: a switch's ports from its latest sample; needs an API token | router | v0.5.0 |
| `api_alerts` | `(request) -> Response` | `GET /api/v1/alerts`: the problems open now; needs an API token | router | v0.5.0 |


## `app/alerts.py` — alerts by e-mail, webhook and push

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `load_rules` | `(conn) -> AlertRules` | What NXray alerts on; the defaults (unreachable, temperatures, fans, power) until changed | `AlertMonitor`, `notify_change`, `routes/alerts` | v0.1.0 |
| `save_rules` | `(conn, rules) -> None` | Stores the rules, dropping without a "resolved" alert the open problems of a check turned off | `routes/alerts.alerts_rules` | v0.1.0 |
| `parse_rules` | `(form) -> AlertRules` | The rules from the form: ticked boxes, numbers where blank is off; raises `AlertSettingsError` | `routes/alerts.alerts_rules` | v0.1.0 |
| `load_email` | `(conn) -> EmailSettings` | The e-mail settings, with only whether a password is stored | `deliver`, `routes/alerts` | v0.1.0 |
| `split_addresses` | `(text) -> list[str]` | Addresses typed with commas, semicolons, spaces or new lines between them | `load_email`, `validate_email` | v0.1.0 |
| `validate_email` | `(*, host, port, security, username, password, keep_password, sender, recipients) -> EmailSettings` | Checks the e-mail form; refuses a password over an unencrypted connection and CR/LF anywhere | `routes/alerts.alerts_email` | v0.1.0 |
| `save_email` | `(conn, email, password, secret_key) -> None` | Stores checked e-mail settings, the password encrypted; empty keeps or removes the stored one | `routes/alerts.alerts_email` | v0.1.0 |
| `delete_email` | `(conn) -> None` | Forgets the e-mail settings and password | `routes/alerts.alerts_email_delete` | v0.1.0 |
| `shown_url` | `(url) -> str` | A webhook URL cut to scheme and host (`https://hooks.slack.com/…`), never its path or query | `add_webhook`, `post_webhook` | v0.1.0 |
| `validate_webhook` | `(name, url, fmt, secret) -> tuple` | Checks a webhook's name, http(s) URL, format and signing secret (JSON only) | `routes/alerts.alerts_webhook_add` | v0.1.0 |
| `add_webhook` | `(conn, name, url, fmt, secret, secret_key) -> int` | Stores a webhook with its URL and secret encrypted, at most `MAX_WEBHOOKS` | `routes/alerts.alerts_webhook_add` | v0.1.0 |
| `list_webhooks` | `(conn) -> list[Webhook]` | The webhooks without their URLs and secrets | `routes/alerts` | v0.1.0 |
| `delete_webhook` | `(conn, webhook_id) -> Webhook \| None` | Deletes one webhook | `routes/alerts.alerts_webhook_delete` | v0.1.0 |
| `validate_channel` | `(kind, name, values) -> tuple[str, dict, str]` | Checks a push channel (ntfy, Telegram or Pushover): name, its settings and what the page may show of it; refuses a token over plain http | `routes/alerts.alerts_channel_add` | v0.5.0 |
| `add_channel` | `(conn, kind, name, config, shown, secret_key) -> int` | Stores a push channel with its settings encrypted, at most `MAX_CHANNELS` | `routes/alerts.alerts_channel_add` | v0.5.0 |
| `list_channels` | `(conn) -> list[Channel]` | The push channels without their tokens, keys and topics | `routes/alerts` | v0.5.0 |
| `delete_channel` | `(conn, channel_id) -> Channel \| None` | Deletes one push channel | `routes/alerts.alerts_channel_delete` | v0.5.0 |
| `list_open` | `(conn, switch_id=None) -> list[OpenProblem]` | The problems open now on one switch or (None) every switch, oldest first; each names its switch when there are several | `AlertMonitor`, `save_rules`, `routes/alerts` | v0.1.0 |
| `update_open` | `(conn, switch_id, now, found) -> list[AlertEvent]` | Stores the problems found now on a switch: new ones are alerts, open ones not found are resolved | `AlertMonitor` | v0.1.0 |
| `log_alerts` | `(conn, now, events, delivery, switch="") -> list[int]` | Keeps events in the alert log with the switch they name, and deletes lines older than `KEEP_DAYS` | `dispatch`, `send_test` | v0.1.0 |
| `set_delivery` | `(conn, ids, delivery) -> None` | Notes how logged alerts were delivered | `dispatch` | v0.1.0 |
| `list_sent` | `(conn, limit=100) -> list[SentAlert]` | The newest alerts with their delivery | `routes/alerts` | v0.1.0 |
| `find_problems` | `(rules, environment, resources, ports, *, labels, new_errors, was_up, open_keys) -> dict[str, str]` | Every problem the rules ask about in one reading, by key; a watched port only once it went down from up | `AlertMonitor.checked` | v0.1.0 |
| `duration_words` | `(seconds) -> str` | `3 minutes`, `2 hours 5 minutes`, `1 day 3 hours` | `event_line` | v0.1.0 |
| `event_line` | `(event, now) -> str` | One event in words (`Problem: ...`, `Resolved after 5 minutes: ...`) | `compose` | v0.1.0 |
| `compose` | `(events, switch, now) -> tuple[str, str]` | The subject and text of one alert | `deliver`, `webhook_payload` | v0.1.0 |
| `webhook_payload` | `(fmt, events, switch, now) -> dict` | The JSON body: NXray's own (text and events), Slack's `text` or Discord's `content` | `post_webhook` | v0.1.0 |
| `signature` | `(secret, body) -> str` | `sha256=<HMAC-SHA256 of the body>`, the `X-NXray-Signature` header | `post_webhook` | v0.1.0 |
| `send_email` | `(email, password, subject, text, now=None) -> None` | Sends one e-mail over STARTTLS, SSL/TLS or plain, checking the certificate; raises on failure | `deliver` | v0.1.0 |
| `channel_request` | `(kind, config, events, switch, now) -> tuple[str, dict, dict]` | The address, JSON body and headers that send an alert to ntfy, Telegram or Pushover, cut to each service's length limit | `post_channel` | v0.5.0 |
| `post_channel` | `(kind, config, events, switch, now, transport=None) -> None` | Sends one alert to a push channel; raises with the service's own reason and without the address, token or keys | `deliver` | v0.5.0 |
| `post_webhook` | `(url, fmt, secret, events, switch, now, transport=None) -> None` | POSTs one alert, signed when there is a secret; raises without the URL in the message | `deliver` | v0.1.0 |
| `deliver` | `(conn, secret_key, events, switch, now, transport=None, *, webhook_id=None, channel_id=None, email_only=False) -> str` | Sends by e-mail, to every webhook and to every push channel (or one, for a test); how it went, in words | `dispatch`, `send_test` | v0.1.0 |
| `switch_label` | `(connection: SwitchConnection \| None) -> str` | A switch as alerts name it, `leaf1 (192.0.2.10)`; empty for none | `history.Sampler`, `dependencies.note_activity`, `routes/alerts` | v0.1.0 |
| `dispatch` | `(settings, events, switch, transport=None, *, background=True, now=None) -> None` | Logs events about the switch named `switch` and sends them on a thread of their own; never raises | `history.Sampler`, `notify_change` | v0.1.0 |
| `notify_change` | `(settings, username, area, what, switch="", transport=None, *, background=True) -> None` | Sends a change made through NXray to that switch (empty: to NXray itself) when the rules ask for it; never raises | `dependencies.note_activity` | v0.1.0 |
| `send_test` | `(settings, transport=None, *, switch="", webhook_id=None, channel_id=None, email_only=False) -> str` | Sends a test alert naming that switch now and waits for it | `routes/alerts` | v0.1.0 |

`AlertMonitor(switch_id)` (class) remembers, for one switch, between samples which ports were up, how long
CPU or memory has been over its limit and how many reads failed in a row:
`checked(conn, now, reading, new_errors, labels)` and `failed(conn, now,
reason)` return the alerts a sample starts or resolves.

## `app/routing.py` — VLAN interfaces, routed ports, their addresses, VRFs and static routes

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `load_routing` | `(client) -> RoutingView` | Whether interface-vlan is on, the VLANs, the VRFs, the static routes, every VLAN interface and routed port with its VRF and addresses; one request, plus one for the VLAN interfaces | `routes/routing` | v0.1.0 |
| `long_name` | `(name: str) -> str` | `Eth1/3` (as `show ip interface` writes it) -> `Ethernet1/3` | `parse_ipv4`, `parse_ipv6` | v0.1.0 |
| `parse_brief` | `(brief_body) -> tuple[list[str], list[dict]]` | VLAN interface names, and the rows of routed front ports and port-channels, from `show interface brief` | `load_routing`, `track.track_interfaces` | v0.1.0 |
| `parse_ipv4` | `(body) -> dict[str, tuple[str, list[Address], dict]]` | Interface -> (VRF, IPv4 addresses with the main one first, row) from `show ip interface vrf all` | `load_routing`, `port_settings.parse_port_settings` | v0.1.0 |
| `parse_ipv6` | `(body) -> dict[str, tuple[str, list[Address], str]]` | Interface -> (VRF, IPv6 addresses, link-local address) from `show ipv6 interface vrf all` | `load_routing`, `port_settings.parse_port_settings` | v0.1.0 |
| `parse_routed_port` | `(row, ipv4, ipv6, descriptions) -> L3Interface` | One routed front port or port-channel from its `show interface brief` row and the address tables | `load_routing` | v0.1.0 |
| `parse_vlan_interface` | `(name, svi_body, ipv4, ipv6, descriptions) -> L3Interface` | One VLAN interface: on/off, up/down, MTU, description and addresses, from `show interface vlan<n>` and the address tables | `load_routing` | v0.1.0 |
| `parse_ipv4_static` | `(body) -> list[StaticRoute]` | IPv4 static routes per VRF from `show ip static-route vrf all`, with whether the switch uses each | `load_routing` | v0.1.0 |
| `parse_ipv6_static` | `(body) -> list[StaticRoute]` | IPv6 static routes from `show ipv6 static-route vrf all` (a list of tables; the VRF is the next hop's) | `load_routing` | v0.1.0 |
| `parse_vrf_members` | `(body) -> dict[str, str]` | Interface -> its VRF from `show vrf interface`, interfaces without an address too | `load_routing` | v0.1.0 |
| `parse_vrfs` | `(vrf_body, members) -> list[Vrf]` | The VRFs from `show vrf`, up or down, each with its interfaces; default, management, then the others | `load_routing` | v0.1.0 |
| `plan_add_static_route` | `(view, *, vrf, prefix, next_hop) -> tuple[RouteChange, list[str], list[str]]` | A new static route in default or a VRF made on the switch; refuses a duplicate and management; warns for a default route and a next hop no interface in the VRF reaches | `routes/routing.route_add` | v0.1.0 |
| `plan_remove_static_route` | `(view, *, vrf, prefix, next_hop) -> tuple[RouteChange, list[str], list[str]]` | Removing a static route that exists; never one in management | `routes/routing.route_remove` | v0.1.0 |
| `plan_create_vrf` | `(view, *, name) -> tuple[str, list[str], list[str]]` | A new, empty VRF; refuses a name the switch has (any case) or keeps | `routes/routing.vrf_create` | v0.1.0 |
| `plan_delete_vrf` | `(view, *, name) -> tuple[str, list[str], list[str]]` | Deleting a VRF; refuses one interfaces are in or that has static routes, naming them | `routes/routing.vrf_delete` | v0.1.0 |
| `plan_interface_vrf` | `(view, *, name, vrf) -> tuple[VrfMove, list[str], list[str]]` | Moving a VLAN interface or routed port into another VRF, naming the addresses the switch deletes; never into or out of management | `routes/routing.vrf_move` | v0.1.0 |
| `plan_add_address` | `(view, *, name, address) -> tuple[AddressChange, list[str], list[str]]` | One more address on a VLAN interface or routed port: IPv6, or IPv4 (the main one when it has none, else extra); refuses a network another interface in the VRF has | `routes/routing.address_add` | v0.1.0 |
| `plan_create_vlan_interface` | `(view, *, vlan, ipv4, ipv6, description, mtu, enabled, vrf="default") -> tuple[VlanInterfaceChange, list[str], list[str]]` | A new VLAN interface: interface-vlan on, the VLAN exists and has none, the VRF exists, addresses checked against that VRF | `routes/routing.vlan_interface_create` | v0.1.0 |
| `plan_delete_vlan_interface` | `(view, *, vlan) -> tuple[int, list[str], list[str]]` | Deleting a VLAN interface, naming the addresses that go with it; never Vlan1 | `routes/routing.vlan_interface_delete` | v0.1.0 |
| `plan_remove_address` | `(view, *, name, address) -> tuple[AddressChange, list[str], list[str]]` | Taking one address off; the main IPv4 address only once the extra ones are gone | `routes/routing.address_remove` | v0.1.0 |
| `plan_vlan_interface_settings` | `(view, *, vlan, ipv4, description, mtu, enabled) -> tuple[VlanInterfaceChange, list[str], list[str]]` | A VLAN interface's main IPv4 address, description, MTU and on/off; only what differs | `routes/routing.vlan_interface_settings` | v0.1.0 |

VLAN interfaces exist only while the interface-vlan feature is on; turning it
on makes Vlan1 by itself, turned off. NXray changes VLAN interfaces of VLANs 1
to `nxapi.VLAN_INTERFACE_MAX` (254) only, the range its role names. A port becomes routed on its own page;
the Routing page puts extra IPv4 and IPv6 addresses on it. An extra address
may share its main address's network, but not another interface's in the same
VRF. Link-local IPv6 addresses are never typed: the switch makes one on every
IPv6 interface. The switch's own VRFs, default and management (mgmt0), are
never created, deleted or moved into; moving an interface between VRFs makes
the switch delete its addresses, which the confirm page says.

## `app/oui.py` — MAC addresses and their makers

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `format_mac` | `(text: str) -> str` | `0cea.1439.bb3a` -> `0c:ea:14:39:bb:3a`; other text as is | `neighbors.parse_mac_table`, `parse_arp` | v0.1.0 |
| `is_group_mac` | `(text: str) -> bool` | A group (multicast or broadcast) address, which no one device owns or receives | `validate_device_mac`, `protocols._mac`, `sflow` | v0.1.0 |
| `is_local_mac` | `(text: str) -> bool` | A locally administered address (made up by a VM, a container or a phone), which has no maker | `mac_maker`, `neighbors.parse_mac_table` | v0.1.0 |
| `mac_maker` | `(text: str) -> str` | The organisation the IEEE assigned the address block to (the smallest matching MA-S, MA-M or MA-L block), or "" | `neighbors.parse_mac_table` | v0.1.0 |
| `normalize_mac` | `(text: str) -> str \| None` | The 12 hex digits of a MAC address written any common way, or None | everything here, `NeighborView.ips_of` | v0.1.0 |

The list lives in `app/oui.tsv.gz` and is read once, on first use.
`scripts/update_oui.py` downloads it from the IEEE; the image build runs it,
and keeps the committed copy when the IEEE cannot be reached.

## `app/live_history.py` — the History page's Live window

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `live_system_charts` | `(conn, switch_id, health, ports, now) -> list[ChartView]` | Temperatures, CPU and memory, power, fans and traffic through all ports for the last 40 minutes: the live trails for the newest part, the stored samples before them | `routes/live.history_live_view` | v0.4.0 |
| `live_vlan_charts` | `(conn, switch_id, ports, now) -> list[ChartView]` | The two Traffic per VLAN charts for the last 40 minutes, each VLAN's access ports added up from the ports trail (measured rates), the stored samples before it | `routes/live.history_live_view` | v0.4.0 |
| `health_points`, `temperature_points` | `(trail, pick) -> list[Point]`, `(trail) -> dict[str, list[Point]]` | One figure, or each temperature sensor, from the health trail's readings | `live_system_charts`, `dashboard_tiles.health_tiles` | v0.4.0 |

## `app/dashboard_tiles.py` — the Dashboard's health tiles

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `health_tiles` | `(conn, switch_id, data, health, ports, *, now, floor) -> list[HealthTile]` | The CPU, memory, power draw, temperature and ports up tiles for a dashboard reading, each with the last 10 minutes as a trend line (`charts.sparkline`) from the health and ports trails, the stored samples filling the time with no reading; amber or red when a figure needs a look; in combined power mode a supply unplugged on purpose does not turn the power tile red (`Environment.unplugged_by_choice`) | `routes/dashboard.dashboard`, `routes/live.live_dashboard` | v0.4.3 |
| `percent_level` | `(value) -> str` | ok, warn (from `PERCENT_WARN`, 70) or crit (from `PERCENT_CRIT`, 90) for a CPU or memory figure; unknown for None | `health_tiles` | v0.4.3 |
| `shown_sensor` | `(sensors) -> TempSensor \| None` | The sensor the temperature tile shows: one at or above a limit (major first), otherwise the hottest | `health_tiles` | v0.4.3 |

`HealthTile` (class) is one tile: `key`, `label`, `value`, `detail`, `level` (ok, warn, crit, unknown), `svg`, `summary` (the window's lowest and highest, on hover).

## `app/dashboard_headroom.py` — the Dashboard's headroom bars

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `power_bars` | `(environment) -> list[HeadroomBar]` | A bar for each power supply, then All supplies when the switch gave the totals; none without a supply | `_dashboard_live.html` (template global) | v0.4.3 |
| `supply_bar` | `(supply) -> HeadroomBar` | What a supply gives the switch against its capacity, the watts to spare, red with the switch's own word when it is not OK | `power_bars` | v0.4.3 |
| `temperature_bar` | `(sensor) -> HeadroomBar` | A sensor's reading on a bar from 0°C to past its major limit, its minor and major limits drawn across it, and how far it is below (or over) the next limit | `temperature_bars` | v0.4.3 |
| `temperature_bars` | `(environment) -> list[HeadroomBar]` | A bar for each temperature sensor | `_dashboard_live.html` (template global) | v0.4.3 |
| `total_power_bar` | `(environment) -> HeadroomBar \| None` | Every supply's output together against what the switch can count on in its power mode (`Environment.total_capacity_w`); None when the switch gave neither | `power_bars` | v0.4.3 |

`HeadroomBar` (class) is one bar: `name`, `value`, `fill` (percent of the bar), `level` (ok, warn, crit, unknown), `status` (the badge's word, "" for none), `room` (what is left, in words), `title` (every figure, on hover), `marks` (`Mark`: `at`, `level`, `label`, a limit drawn across the bar). Drawn by `_headroom.html`.

## `app/dashboard_attention.py` — the Dashboard's Needs attention box

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `dismiss` | `(conn, user_id, switch_id, problems, *, now) -> None` | Hides these problems from an account's box on a switch (`attention_dismissed`) | `routes/dashboard.dashboard_attention` | v0.4.3 |
| `dismissed_problems` | `(conn, user_id, switch_id) -> set[str]` | The problems an account dismissed on a switch | `shown_attention` | v0.4.3 |
| `environment_problem` | `(kind, words) -> str` | What an alarm is about: its words without the temperatures, so a moving reading stays the same problem and minor to major does not | `needs_attention` | v0.4.3 |
| `needs_attention` | `(conn, switch_id, data, ports, labels, *, now, admin=False) -> list[Attention]` | Every line of the box, most urgent first: the switch's own alarms (`switch.health_problem_items`), an abnormal last restart, for an admin a change made outside NXray to the configuration (`config_attention`), then the ports with new errors or a flapping link in the last hour (`WINDOW_SECONDS`) from the stored samples (`history.recent_totals`) | `routes/dashboard.dashboard`, `routes/live.live_dashboard` | v0.4.3 |
| `normal_restart` | `(reason) -> bool` | Whether a restart reason is a normal one (a reload, a software install or upgrade, or the power switched off and on: `NORMAL_RESTART_WORDS`); an empty reason counts as normal | `restart_attention` | v0.4.3 |
| `port_attention` | `(errors, resets, ports, labels) -> list[Attention]` | A line per port with new errors or discards, and per port with `FLAP_RESETS` (3) link resets or more, in front-panel order, named by its label or description and linked to its page | `needs_attention` | v0.4.3 |
| `config_attention` | `(conn, switch_id) -> Attention \| None` | The line for a change made outside NXray to the switch's configuration, linked to the comparison of the configuration NXray knew with the running one; kept under the moment it was first seen | `needs_attention` | v0.5.0 |
| `port_page` | `(name) -> str` | A port's own page's address; defined in `switch_events` and imported by `dashboard_attention` | `port_attention`, `switch_events.compare` | v0.4.3 |
| `restart_attention` | `(system) -> Attention \| None` | The line for a last restart that was not a normal one, with when it happened by the switch's clock, linked to the switch's log | `needs_attention` | v0.4.3 |
| `shown_attention` | `(conn, user_id, switch_id, lines) -> tuple[list[Attention], int]` | The lines an account has not dismissed and how many it has; forgets a dismissal whose problem is no longer in `lines`, so it shows again if it comes back | `routes/dashboard.dashboard`, `routes/live.live_dashboard` | v0.4.3 |
| `undismiss` | `(conn, user_id, switch_id) -> None` | Shows every problem an account dismissed on a switch again | `routes/dashboard.dashboard_attention` | v0.4.3 |

`Attention` (class) is one line: `words`, `href` (where to look into it), `link_text`, `problem` (what it is about, the same while it is the same problem: `restart:<reason>:<time>`, `flapping:<port>`, `errors:<port>`, or the alarm's kind and words; what a dismissal is kept under).

## `app/dashboard_traffic.py` — the Dashboard's traffic cards

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `card_items` | `(ports, channels) -> dict[str, tuple[str, ...]]` | Each card's name and the ports it adds up: a port-channel stands for its members, every other port for itself | `traffic_cards` | v0.4.0 |
| `card_places` | `(count) -> list[str]` | Where each card sits in the grid, busiest first: every card the same size, three to a row (`""`); a last row that is not full is shared, two cards taking half each (`half`) or one taking all of it (`full`) | `traffic_cards` | v0.4.3 |
| `minute_average` | `(stored, live, *, start, span=AVERAGE_SECONDS, bucket=STORED_BUCKET) -> list[Point]` | A point at the end of each live reading: the average of the minute up to it, each reading weighted by the time it covers, the stored samples filling in before the first reading; so the live part matches the stored minutes (the switch renews its byte counters only about every 2 s) | `traffic_cards` | v0.4.3 |
| `traffic_cards` | `(conn, switch_id, trail, *, channels, notes, now, speeds=None) -> list[TrafficCard]` | A card for each of the busiest (`MAX_CARDS`) ports and port-channels over the last 40 minutes: the ports trail's measured In and Out averaged over a minute (`minute_average`) for the newest part, the stored minutes before it and in every stretch it does not cover (`with_stored_minutes`), each drawn by `charts.in_out_chart` on its own scale; no card for one down all along | `routes/live.dashboard_traffic` | v0.4.0 |
| `window_average` | `(points) -> float` | A series' average over the time it covers (each point weighted by how long it lasts), so a stored minute counts as much as a minute of live readings and the cards keep their places | `traffic_cards` | v0.4.0 |
| `with_stored_minutes` | `(stored, live) -> list[Point]` | ``live`` with the stored minutes in every stretch it does not cover: all of them before the first live point, then those with no live point within half a minute, so a card has no hole where no Dashboard page was refreshing and runs on to the present | `traffic_cards` | v0.5.1 |

`TrafficCard` (class) is one card: `name`, `note`, `up` (None before a reading), `now_in`, `now_out`, `svg`, `speed` (the link's), `place` (see `card_places`).

## `app/routes/history.py` — the History page

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `history_page` | `(request, username, period) -> Response` | `GET /history`: the charts for the chosen range, from the database; the Live window (the default) also reads the switch through the live cache | the router | v0.1.0 |

## `app/search.py` — the top bar's search box

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `normalise` | `(text) -> str` | Lower case, everything but letters and digits read as one space, so `storm control` finds `storm-control` | `find`, `page_entries`, `setting_entries` | v0.5.0 |
| `page_entries` | `() -> list[Entry]` | The menu's pages (`app/navigation.py`) and NXray's own settings (`NXRAY_SETTINGS`), with what finds each | `routes/search._entries` | v0.5.0 |
| `setting_entries` | `(pages) -> list[Entry]` | Every setting form of the given `(Protocol, address)` pages, found by label, group, help and the words of its line, linked to its scope's section | `routes/search._entries` | v0.5.0 |
| `find` | `(entries, query, kind, limit) -> tuple[list[Hit], int]` | The best entries of one kind holding every word of the query, and how many matched | `routes/search.search_page` | v0.5.0 |

## `app/routes/search.py` — the search page

| Function | Signature | Does | Used by | Since |
| --- | --- | --- | --- | --- |
| `settings_pages` | `() -> list[tuple[Protocol, str]]` | Every page of settings with its address: the routing protocol pages, and each route module's `Protocol` paired with its `ProtocolSite`; read from the loaded modules | `_entries`, `tests/test_top_bar.py` | v0.5.0 |
| `command_hits` | `(query) -> list[tuple[str, list[Hit], bool, str]]` | For an admin, the show commands, actions and troubleshooting commands that hold the words (`show_commands.find_commands`), each linked to the Commands page | `search_page` | v0.5.0 |
| `search_page` | `(request, username, q) -> Response` | `GET /search`: pages, settings and (admins) switch commands holding the words typed; reads nothing from the switch | the router | v0.5.0 |
