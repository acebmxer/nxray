# Messages from the switch: syslog and SNMP traps

NXray reads the switch once a minute, so a link that goes down and comes back between two
reads is missed, and a failing power supply is noticed up to a minute late. The switch can
tell NXray the moment something happens instead, in two ways:

- **Syslog.** A line of text for each event the switch logs, such as
  `%ETHPORT-5-IF_UP: Interface Ethernet1/5 is up`.
- **SNMP traps.** A short message for events such as a link going down or up, a power supply
  or fan changing state, a sensor passing a limit, or the configuration changing. NXray reads
  SNMP version 1 and 2c traps. Version 3 traps and informs (which want an answer) are not read.

NXray keeps what it receives on the **Messages** page (Monitor menu), next to the switch's
own log. For the kinds you choose it also raises an **alert** and **reads the switch at once**,
so the Dashboard, Changes and the alert rules see the new state without waiting for the next
minute.

## Turning it on

1. **Settings, Messages from the switch** (an NXray admin): tick **Listen for syslog** and/or
   **Listen for SNMP traps**, check the ports, tick the kinds that should alert, and press
   Save. NXray says at once whether it could open each port.
2. **Switch admin, Send the switch's messages to NXray** (an operator or admin): check NXray's
   address as the switch reaches it and the VRF, then press **Send syslog to NXray** and/or
   **Send SNMP traps to NXray**. NXray shows the lines first and asks. They are not saved on
   the switch until you press Save config.

The ports default to **5514** (syslog) and **1162** (traps), not the usual 514 and 162, which
only a program with special rights may open. Use the usual ones if your install may. The
forms above send the switch to whatever ports Settings holds.

| Install | What else to do |
| --- | --- |
| On the switch | Nothing: NXray listens on the switch itself. The form's VRF starts as management, as the sFlow form's does. |
| Docker | Publish the same UDP ports in the compose file, for example `"5514:5514/udp"` and `"1162:1162/udp"`. |

## What NXray believes

Syslog and SNMP version 2c have no real password, so NXray is strict about what it keeps:

- A message counts only when it is **sent from an address of one of NXray's switches**: the
  address NXray reaches the NX-API at, or the agent address the Traffic page set for sFlow.
  The Messages page counts the others and names the last address it heard from, so a switch
  that sends from another interface can be fixed.
- A trap counts only with the **community** NXray holds. NXray makes one when traps are turned
  on (or you type your own under Settings); it is stored encrypted and never shown again. The
  Switch admin form puts it on the switch for you.
- More than 200 messages a second from one switch are dropped and counted.
- Keep the ports on a network you trust: anyone who can reach a port and spoof a switch's
  address can still add lines to the Messages page.

## What raises an alert

Under Settings you choose any of these kinds. A message of a chosen kind raises one alert (the
same channels as the [Alerts](installation.md#alerts) page: e-mail, webhooks, phone push), at
most one a minute for each switch and kind, and asks for a read of the switch, at most one
every ten seconds. Every message is kept on the Messages page whatever you choose.

| Kind | Syslog (the tag) | Trap |
| --- | --- | --- |
| A link went down or came up | `ETHPORT-*-IF_UP`, `IF_DOWN*`, `IF_ADMIN_UP`, `ETH_PORT_CHANNEL-*-PORT_UP`/`PORT_DOWN` | linkDown, linkUp, cieLinkDown, cieLinkUp |
| A power supply | a mnemonic with `PS`, `PSU`, `POWER` or `PWR` as a word | cefcPowerStatusChange, cefcPowerSupplyOutputChange |
| A fan | a mnemonic with `FAN`, `FANS` or `FANTRAY` as a word | cefcFanTrayStatusChange |
| A temperature | a mnemonic with `TEMP`, `TEMPERATURE`, `OVERTEMP`, `THERMAL` or `OVERHEAT` as a word | entSensorThresholdNotification |
| The configuration was changed | `VSHD-*-VSHD_SYSLOG_CONFIG_I`, except for changes by the account NXray reads the switch with | ccmCLIRunningConfigChanged, ciscoConfigManEvent |

The switch sends link and power-supply traps by default. The one for a configuration change
is off: turn it on under Switch-wide settings, `snmp-server enable traps` (group `config`).
A message of another kind is kept and shown, never alerted on.

## What it costs

Nothing on the switch beyond sending the messages. NXray keeps messages for 14 days, at most
50 000 per switch, and writes them to its database every couple of seconds. A read of the
switch started by a message is the same read history takes each minute, so it needs
`NXRAY_HISTORY_INTERVAL` above 0.
