# Configuration

[← back to the README](../README.md)

## Where the settings live

NXray reads its settings from the environment when it starts. Where that comes
from depends on how it runs:

| | Settings file | Apply a change | Where the log is |
| --- | --- | --- | --- |
| **On the switch** (the main way) | `/bootflash/nxray-switch/settings`, written by the install | `run bash sudo sh /bootflash/nxray-switch.sh restart` | `/bootflash/nxray-switch/data/nxray.log` |
| **Docker on another machine** | `nxray.env`, next to `docker-compose.yml`; the commented template is `nxray.env.example` | `docker compose up -d` | `docker compose logs nxray` |

The names and meanings below are the same in both. The install tool writes only
the settings it needs (the sign-in name and password hash, the data folder,
HTTPS, sFlow if asked, the log level, `NXRAY_ON_SWITCH` and `NXRAY_LISTEN_ADDRESS`); add any other
line to the settings file in the same `NAME=value` form. Not every setting
below has been tried on the switch. `NXRAY_ENABLE_SELF_UPDATE` is for Docker installs only (it needs the Docker
socket); on the switch leave `NXRAY_HTTPS_PORT` at `8443`, the port its HTTPS
uses. See [Running NXray on the
switch itself](install-on-switch.md#changing-a-setting).

NXray checks every value at start. A missing or invalid one stops it with a
message naming the setting; see the log.

| Setting | Default | What it does |
| --- | --- | --- |
| `NXRAY_ADMIN_USER` | `admin` | The name of the first NXray account, an admin, made on the very first start. Read only while NXray has no accounts yet; later accounts are added on the Users page. |
| `NXRAY_ADMIN_PASSWORD_HASH` | none, required | Argon2id hash of that first account's password, from `docker compose run --rm nxray python -m app.hashpw` (on the switch the install asks for the password and writes the hash itself). Never the password itself. Like the name, it is used once: changing it later does not change any password (use the Account page, the Users page, or `python -m app.resetpw`, see [Installation](installation.md#forgotten-password)). |
| `NXRAY_SECRET_KEY` | generated | Signs session cookies. Left blank, one is generated on first start and kept in `/data/secret_key`. Changing it logs everyone out and makes the stored switch login unreadable, so the switch has to be set up again (a stored switch admin login becomes unreadable too: type it again on the Switch page). Two-factor keys become unreadable too: those accounts sign in with a backup code, or an admin turns two-factor off for them on the Users page. So do the alert e-mail password and webhooks: type the password and add the webhooks and push channels again on the Alerts page. |
| `NXRAY_ENABLE_HTTPS` | `false` | Built-in HTTPS. When `true`, NXray makes a self-signed certificate on its first start (kept in `/data/tls`; upload your own on the Settings page), answers HTTPS on port 8443 and redirects plain HTTP on 8080 there. Needs the `8443:8443` line in the compose file's ports. Also turns on `NXRAY_HTTPS`. See [Installation](installation.md#https). |
| `NXRAY_HTTPS_PORT` | `8443` | The port browsers use for HTTPS, where plain-HTTP visits are sent: the left number of the `8443` line in the compose file. Only change it when you change that number. |
| `NXRAY_HTTPS` | `false`, or `true` with built-in HTTPS | Set to `true` when NXray is served over HTTPS by a reverse proxy of your own, so the session cookie is marked Secure and every response tells the browser to keep to HTTPS for a year (`Strict-Transport-Security`; a browser that trusts the certificate offers no click-through if it later expires). Left `true` on plain HTTP, signing in appears to fail. |
| `NXRAY_ENABLE_SELF_UPDATE` | `false` | Self-update. When `true`, NXray checks ghcr.io once a day for a newer image and an admin can press **Update now** on the Settings page, and choose **Include beta versions** there (stored in the database, not here). Needs the `docker.sock` mount and `group_add` lines in the compose file. The Docker socket is root on the host: see [Installation](installation.md#self-update). |
| `NXRAY_ON_SWITCH` | `false` | Written by `nxray-switch.sh` when NXray runs on the Nexus switch itself; leave it out anywhere else. NXray then checks GitHub's list of releases once a day (the one call it makes besides the switch), shows the newest on **Settings → Updates**, and **Update now** has the install tool download that release's switch package, replace the one on bootflash and restart NXray, with the old package put back if the new one does not answer. Needs no Docker socket. See [Running NXray on the switch itself](install-on-switch.md#updating-from-the-settings-page). |
| `NXRAY_HISTORY_INTERVAL` | `60` | Seconds between history samples, 10 to 3600; `0` turns history off. Each sample is four read-only commands the dashboard and the Ports page run, sent to every switch NXray has, one after the other, and what alerts are checked against: with `0`, no problem is alerted on. 30 days are kept. See [Installation](installation.md#history) and [Alerts](installation.md#alerts). |
| `NXRAY_LIVE_MIN_INTERVAL` | `2` | Fewest seconds, 1 to 60, between two reads of a switch for the self-refreshing switch health and port figures. Applies to all browsers together: ten pages open still cost the switch one read per interval. What a browser picks below this is raised to it. See [Live figures](live.md). |
| `NXRAY_LIVE_CLIENTS_MIN_INTERVAL` | `10` | The same for the MAC address and ARP tables on the Neighbors page, 1 to 300, kept slower because they cost the switch more and change less often. |
| `NXRAY_PAGE_READ_SECONDS` | `15` | How many seconds a page you open reuses what the switch answered for the page before, 0 to 120; `0` reads the switch for every page. The switch answers one request at a time and spends up to a second on one command, so this is most of what makes moving between pages fast. A change made through NXray, and a browser reload (F5), always read the switch again; a change made at the switch's own command line shows after these seconds. See [Live figures](live.md#what-it-costs-the-switch). |
| `NXRAY_LISTEN_ADDRESS` | empty | The one IPv4 address the web page (plain HTTP and built-in HTTPS) and the sFlow listener answer on; empty answers on every address of the machine. `nxray-switch.sh` writes the address NXray was installed on, so on the switch the sign-in page and the sFlow port do not answer on the switch's other VLAN interfaces or loopbacks; an install made before this setting existed gets it at its next start. Leave it empty in Docker: the published ports decide who can reach the container. If the address is not on the machine, NXray does not start (the log says so). |
| `NXRAY_SFLOW_PORT` | `0` | The UDP port NXray listens on for sFlow from the switch, for measured traffic per VLAN and per device on the Traffic page; `0` is off. Usually `6343`; in Docker publish the same port in the compose file (`"6343:6343/udp"`), on the switch `install --sflow` sets it. sFlow has no password: NXray counts only datagrams whose agent address is one of its switches, but keep the port on a network you trust. See [Traffic per VLAN and per device](traffic.md#measured-with-sflow). |
| `NXRAY_SFLOW_KEEP_DAYS` | `7` | How many days of measured sFlow traffic are kept, 1 to 90. Each minute keeps every VLAN and the 100 busiest devices each way. |
| `NXRAY_ENABLE_METRICS` | `false` | Turns on `GET /metrics`, the figures in the Prometheus text format, for Prometheus, Grafana Agent or Home Assistant. Off, `/metrics` does not exist (404). On, it still answers only to an [API token](metrics-and-api.md) made on an account's Account page, never to a sign-in. The figures are the latest history sample of each switch, so with `NXRAY_HISTORY_INTERVAL=0` there are none. The JSON API under `/api/v1` does not need this setting. See [Metrics and the API](metrics-and-api.md). |
| `NXRAY_DEV_BUILD` | empty | Set by `docker-compose.dev.yml` when the image is built from a clone, never by hand. An image built from source is not compared with the published one. |
| `NXRAY_SESSION_HOURS` | `12` | How long a session lasts without use, 1 to 720 hours. |
| `NXRAY_SESSION_MAX_HOURS` | `168` | The longest a session lasts however much it is used, 1 to 8760 hours (`168` is 7 days). When it is reached, the next click goes to the sign-in page, which says why, and the person signs in again. Sessions already open when this is first set count from the time they were signed in. |
| `NXRAY_LOGIN_MAX_ATTEMPTS` | `5` | Failed sign-ins from one address before it is blocked, 1 to 100. |
| `NXRAY_LOGIN_LOCKOUT_MINUTES` | `15` | How long that block lasts, and the window failures are counted in, 1 to 1440 minutes. |
| `NXRAY_DATA_DIR` | `/data` | Where the database, session key and certificate live inside the container. Normally left alone; change the volume in the compose file instead. On the switch the install sets it to `/bootflash/nxray-switch/data`. |
| `NXRAY_LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING` or `ERROR`. |

The switch address and NXray's switch account are not set here. They are
entered on the Switch page, which can also change the address later; see
[Switch setup](switch-setup.md).

The mail server, the addresses, the webhooks and the push channels alerts go to are not set
here either: an admin sets them, and what is alerted on, on the Alerts page;
see [Installation](installation.md#alerts).
