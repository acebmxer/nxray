# Live figures

[← back to the README](../README.md)

Every page has the **Refresh** control in the top bar, and every page that
shows figures from the switch can refresh them by themselves, so you do not
reload. It is off until you ask for it, except on the Dashboard and the Live
window of the Traffic and History pages, which move by themselves (see below).

## Turning it on

The top bar has a **Refresh** box on every page: **Off, Live, 3 s, 5 s, 10 s,
15 s, 30 s, 60 s**. The choice is kept for this browser (a cookie, like the
theme) and applies to every page. Next to it the page shows *Read 7 seconds
ago* and a **Pause** button. The words are there on every page that shows
figures from the switch, even with Refresh off, and count up by themselves;
with a refresh on they start again from 0 each time the figures are read.
Point at them to see the time of day. A page opened a few seconds after
another that read the same lists (`NXRAY_PAGE_READ_SECONDS`) says how old
those lists are, not 0.

Three kinds of page:

- **The dashboard, the Ports page, a port's own page and the Neighbors page**
  change only their figures: the numbers, bars, front panel and table rows.
  An open side panel, your place on the page and anything you are typing stay
  as they are.
- **VLANs, Port-channels, Traffic, Spanning tree, Routing, Protocols,
  Security, Features, Switch admin, Alerts, History, Activity, Config and
  Switch** read the page again and replace its content. Which sections are
  open and how far a wide table is scrolled stay as they are, but a choice you
  have made and not yet sent (a changed field, a ticked box) or text you have
  selected to copy stops the refresh until you send it, clear the selection or
  reload.
- **Settings, Users, Account and the other pages with nothing to refresh**
  show the control too, so the top bar is the same on every page; with a
  refresh chosen it says *Nothing on this page refreshes*.

Without JavaScript, or with it blocked, the pages work as they always did.

Refreshing stops by itself:

- while the browser tab is in the background (it catches up when you return);
- while a field on the page has the cursor, or has been changed and not sent
  (the Ports page's tick boxes, a search, a form in the side panel);
- when you press **Pause**;
- when you are signed out (the box says so).

Result and confirm pages, and a page shown after a refused change, never
refresh.

## What it costs the switch

NX-API on a Nexus can stop answering everyone when it is kept busy, so the
browsers never ask the switch directly. NXray keeps the newest reading per
switch and kind of figure and reads the switch again only when that reading is
older than a floor:

| Figures | Floor (default) | Setting |
| --- | --- | --- |
| Switch health (CPU, memory, temperatures, fans, power), ports (state, rates, errors) | 2 s | `NXRAY_LIVE_MIN_INTERVAL` |
| MAC address table, ARP, neighbours | 10 s | `NXRAY_LIVE_CLIENTS_MIN_INTERVAL` |
| Which ports make up each port-channel (the Dashboard's traffic cards) | 60 s | |

A page that refreshes whole reads the switch through the same kind of shared
reading: each command is kept per switch and read again only after the floor
above (the slower one for printed text such as the running configuration).
Opening a page yourself reads the switch too, but reuses what it answered a few seconds ago
for the page before (`NXRAY_PAGE_READ_SECONDS`, 15 s): the switch answers one request at a
time and needs up to a second on a single command, so clicking through pages would otherwise
ask it for the same lists again and again. Sending a form, or reloading the page in the
browser (F5), reads the switch itself; a change made at the switch's own command line shows
on a page you open after those seconds, or after a reload.

Ten browsers on **Live** cost the switch what one does. Nothing is read when
nobody has a page open with a refresh on: reads happen only when a page asks,
and a reading nobody asked for in five minutes is dropped. Choosing less than
the floor gives the floor; **Live** means "as often as the floor allows".

Only `show` commands are sent. If the switch does not answer, NXray keeps
showing the last good figures with a red note saying so, and waits longer
before trying again (2, 4, 8 ... at most 60 seconds) until it answers.

The Ports page and the port pages share one reading of the ports. The
Connected column, port-channels and a port's devices come from the slower
neighbour reading. The Neighbors page reads its ports (for the busiest
devices) at the slower pace too.

Refreshing does not count as using NXray: it does not extend your sign-in, so
a page left open on **Live** is signed out after `NXRAY_SESSION_HOURS` like any
other, and after `NXRAY_SESSION_MAX_HOURS` at the latest, as every sign-in is.

## What "In" and "Out" mean

- With **Off** or an interval, In and Out are the **switch's own average over
  the last 30 seconds**, as on a page you open, so they move slowly.
- With **Live**, the Ports page and a port's page work them out from how far
  the port's byte counters moved between two readings, and say so: *measured
  over the last N s, from the byte counters*. The first reading after opening
  a page, a port that was down, and a port whose counters were just cleared
  keep the switch's figure.

The Neighbors page's traffic per device always uses the switch's averages.

### A shorter average on the switch

The 30 seconds are the switch's own setting, per port (`load-interval counter
1`). With traffic measuring changes on, a port's page has a **Rate average**
card that sets it to 5, 10 or 15 seconds, 1, 2 or 5 minutes, or back to the
default; see [Switch setup](switch-setup.md#port-changes). The switch's In and
Out then follow that average on the pages and in the alerts (history stores
what the byte counters moved between its samples, see
[History](installation.md#history)), and a port's page names it. It changes only the figures, never the
traffic. **Live** keeps measuring from the byte counters, whatever the
average.

## What does not refresh

- The VLAN colours of the front panel: they need the VLAN tables, so with that
  colouring the panel stays until you reload (the rows still refresh).
- The filter counts above the port table, and anything in the side panel.
- The History charts for 1 hour to 30 days, which come from the stored samples
  (`NXRAY_HISTORY_INTERVAL`), not from live readings. The **Live, 40 minutes**
  window of the History and Traffic pages (below) and the small charts of the
  last few minutes are the live ones.

## The Live window of Traffic and History

The **Dashboard** opens with its **Ports** card (below), then a row of health
tiles: **CPU**, **Memory**, **Power
draw**, **Temperature** and **Ports up**. Each shows the figure now, one line
under it and the last 10 minutes as a small chart, with its scale on the right
starting from zero (0 to 100% for CPU and memory) and the times under it; hover over a tile for
the lowest and highest of those minutes. The trend lines are drawn from the
readings of the refresh and, where there was none, from the stored samples, one
a minute, so they run through the whole 10 minutes. A tile turns amber or red
when its figure needs a look: CPU or memory at 70% or 90% (the marks of the
meters in the CPU and memory card), a power supply that is not OK, a sensor at
or above its minor or major limit, or fewer ports up than earlier in the 10
minutes. The temperature tile shows the hottest sensor, or a sensor at or above
its limit when there is one. Under the tiles, the **Needs attention** box
gathers everything worth a look, each line with a link to where it can be looked
into: a hot sensor, failed fan or power supply (linked to its card further down);
a last restart that was not a normal one, such as a kernel panic, with when it
happened by the switch's clock (linked to the switch's log; a reload, a software
install or upgrade, or the power being switched off and on count as normal);
ports whose errors or discards rose in the last hour; and ports whose link was
reset three times or more in the last hour, that is going up and down (each
linked to the port's page). The ports' part comes from the stored samples
(`NXRAY_HISTORY_INTERVAL`), so with history off no port is listed. When nothing
needs a look, the box is replaced by one grey line saying so. Each line has a
**Dismiss** button (and **Dismiss all** when there are several) that hides it
for your NXray account once you have read it. It stays hidden while it is the
same problem (a sensor's reading moving, or more errors on the same port) and
shows again when it is a new one: another restart, another port, or a sensor
going from its minor to its major limit. Once a dismissed problem is over, it
is forgotten, so it shows again if it comes back. **Show again** brings back
everything you dismissed.

Further down, the **Temperatures** card draws each sensor as a bar from 0°C
with its minor limit (amber line) and major limit (red line) across it, and
says how many degrees are left below the next limit. The **Power** card draws
each supply's output against its capacity, then **All supplies** against what
the switch can count on in its power mode (in a redundant mode, one supply's
worth), with the watts to spare. Hover over a bar for its figures; **All
figures** under each card opens the full table. The **Switch** card keeps the
uptime and the last restart: the switch's name, model and NX-OS version are in
the top bar of every page. These lower cards sit side by side, as many as the
width of the screen takes, so the whole Dashboard fits on about one screen.

Below the tiles comes **Traffic, last 40 minutes**: a card for each of the
eight busiest ports and port-channels, drawn like a network interface in
TrueNAS, busiest first. Every card is the same size, three to a row; the cards
of a last row that is not full share it equally. Each chart keeps the same height and its text the size of the
page's at any screen width, stretching only across. Each card has the name, the newest **In** and **Out**, whether
the link is up and its speed, and the last 40 minutes with In as a filled area
above the line and Out below it. A port-channel's card adds up its member ports,
which then get no card of their own; its speed is that of its member ports that
are up. Each card is drawn on its own scale. The newest
part is measured from the byte counters at each refresh (every 2 seconds on
Live), each point being the average of the minute up to it: the switch renews
its counters only about every 2 seconds, so a single 2-second reading swings
between nothing and double the real rate. The part before NXray had those
readings is the stored samples, one a minute, so the cards are full as soon as
the page opens and the two parts meet without a jump. The Dashboard refreshes by itself: the Refresh box shows
**Live** there, even for a browser set to **Off**, and then the health figures
(CPU, memory, temperatures, fans, power) are read at most every 10 seconds while
the ports are read every 2. Pick another interval to slow it, or **Pause**.

At the top of the page, the Dashboard's **Ports** card draws every port in its place on
a small front panel: **State** colours each port by its link (up and at which
speed, down with something plugged in, empty, turned off), **Traffic** by the
share of the link's speed its busier direction uses, measured from the byte
counters. The legend counts the ports in each colour. Hovering over a port
shows its name, label, state, speed and In and Out; clicking it opens it on the
Ports page with its side panel. The strip moves with the rest of the Dashboard.
If the switch does not give the ports' details, the card shows the port counts
instead.

The Traffic and History pages open on **Live, 40 minutes**, the first of their
range links, and their charts move by themselves (the Refresh box shows **Live**
there, even for a browser set to **Off**; pick another time to slow it, or a
longer range to go back to the stored samples).

- **Traffic**, *Traffic per VLAN, measured*: each card is drawn from the sFlow
  samples NXray has in memory, a point every 10 seconds, each the average of the
  last 30 seconds (one sampled frame stands for thousands, so a shorter average
  would jump from nothing to a spike on a quiet VLAN). The newest point is at
  most 10 seconds old. This asks the switch for nothing.
- **History**: the part of the 40 minutes NXray has readings for is drawn from
  them: the ports' In and Out measured from the byte counters, and the dashboard
  reading's temperatures, fans, power, CPU and memory (read at most every 10
  seconds). Before that it is the stored samples, one a minute, so a chart is
  not empty just after NXray starts. Traffic per VLAN is each VLAN's access
  ports added up, as in the stored samples.

These are kept in memory only (the last 40 minutes, and only while a page with a
refresh is open), like the small charts below. A longer range is drawn from the
database, as before, and refreshes the whole page.

## The last few minutes, drawn

While a refresh is on, a port's page has a **Last 10 minutes** chart of its In
and Out, and the dashboard a **CPU and memory, last 10 minutes** chart and the
trend lines of its health tiles. They
fill in at each reading and move with the figures. On **Live** the port chart
draws the rates measured from the byte counters, otherwise the switch's
averages.

These readings are **kept in memory only**, not written to the database: the
stored history stays one sample every `NXRAY_HISTORY_INTERVAL`. NXray keeps the
last 10 minutes of each switch's readings for as long as someone has a page
with a refresh open, and drops them five minutes after the last one closes, or
when NXray restarts. A page opened meanwhile draws what is already kept, so a
second browser sees the same chart at once. On the port chart a gap in a line
means nobody was watching, the port was down or the switch did not answer. The
dashboard chart fills the time with no reading (no page open, or its tab in the
background) from the stored samples, one a minute, so its lines run through the
whole 10 minutes. Times are in the chosen time zone, as on the History page.

The refresh is read-only; nothing in it changes a switch.

## A newer NXray, and the search box

Two more things sit in the top bar of every page.

- **A newer version.** When the daily check finds a newer NXray, an NXray admin sees a green
  *v0.5.0 available* next to the Refresh box on every page. It links to **Settings, Updates**,
  where **Update now** applies it. It goes away once the update is applied, and nobody else sees it.
  It needs self-update turned on (`NXRAY_ENABLE_SELF_UPDATE`, or NXray on the switch); with it off
  nothing is checked.
- **Search.** The box at the top finds a page, a setting or a switch command by word, in any
  order and any case, so *ntp*, *storm control* and *Storm-Control* all work. The answer lists the
  pages of the menu, every setting form of the settings pages (each links to the section that
  holds it, such as *Switch-wide settings, Interface*), NXray's own settings, and, for an NXray
  admin, the show commands, actions and troubleshooting commands of the Commands page. It reads
  nothing from the switch.
