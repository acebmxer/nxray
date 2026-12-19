# Metrics, the API and CSV downloads

NXray's figures can be read by other programs: Prometheus and Grafana, Home Assistant,
a script. Nothing here changes a switch, and nothing here asks a switch for anything:
every answer comes from the latest history sample NXray already took (see
[History](installation.md#history)), so a program reading every few seconds costs the
switch nothing. With `NXRAY_HISTORY_INTERVAL=0` there are no samples and so no switch
figures.

## API tokens

A token lets a program read without signing in. Each account makes its own on the
**Account** page (**API tokens**): give it a name (the program that will use it), enter
your current password, and copy the token that is shown. **It is shown once.** NXray keeps
only a fingerprint (a SHA-256), so a lost token cannot be shown again: revoke it and make
another.

- A token **only reads**, whatever the role of the account that made it. It opens the
  routes below and nothing else: no page, no download, no form, no change to a switch.
- It stops working when its account is disabled or deleted, and at once when it is revoked
  (the **Revoke** button beside it). Changing the account's password does not revoke it.
- An account can have 10 tokens. The Account page shows when each was made and last used.
- Making and revoking a token is written to the Activity page, with the token's name and
  never the token.

Send it as a header:

```bash
curl -H "Authorization: Bearer nxr_..." http://nxray.example:8080/api/v1/switches
```

Use HTTPS (see [Installation](installation.md)) when the program is not on the same
machine: a token sent over plain HTTP can be read on the way.

## `/metrics` for Prometheus

Off by default. Set `NXRAY_ENABLE_METRICS=true` (see [Configuration](configuration.md)) and
restart NXray. Without it `/metrics` does not exist (404, for everyone). With it, it needs a
token. A Prometheus job:

```yaml
scrape_configs:
  - job_name: nxray
    scrape_interval: 60s
    authorization:
      credentials: nxr_...
    static_configs:
      - targets: ["nxray.example:8080"]
```

NXray samples a switch once a minute by default, so scraping faster than
`NXRAY_HISTORY_INTERVAL` only repeats the same figures.

| Metric | Type | Labels | Meaning |
| --- | --- | --- | --- |
| `nxray_info` | gauge | `version` | The NXray version |
| `nxray_alerts_open` | gauge | `switch` | Problems open now on the switch (the Alerts page) |
| `nxray_switch_last_sample_timestamp_seconds` | gauge | `switch` | When NXray last read the switch (Unix time) |
| `nxray_cpu_used_percent`, `nxray_memory_used_percent` | gauge | `switch` | CPU and memory in use |
| `nxray_power_draw_watts` | gauge | `switch` | Power drawn from the mains by every supply together |
| `nxray_fan_speed_percent` | gauge | `switch` | Fan speed |
| `nxray_temperature_celsius` | gauge | `switch`, `sensor` | One temperature sensor |
| `nxray_port_up` | gauge | `switch`, `port` | `1` when the link is up |
| `nxray_port_admin_up` | gauge | `switch`, `port` | `1` when the port is turned on |
| `nxray_port_receive_bytes_total`, `nxray_port_transmit_bytes_total` | counter | `switch`, `port` | Bytes, as the switch counts them |
| `nxray_port_errors_total` | counter | `switch`, `port` | Input and output errors and discards |
| `nxray_port_link_resets_total` | counter | `switch`, `port` | Times the link went down or came up |

`switch` is the switch's name and address as alerts name it, such as `leaf1 (192.0.2.10)`.
When a switch has not answered for three sample intervals (at least three minutes), its
figures are left out rather than shown stale, and only `nxray_alerts_open` remains: alert
on the missing series, or on `nxray_switch_last_sample_timestamp_seconds`. After NXray
restarts there are no figures until its first sample.

## The JSON API

Always available to a token (no setting). Every answer is JSON with `Cache-Control: no-store`.

| Route | Answers |
| --- | --- |
| `GET /api/v1/switches` | `{"switches": [...]}`: for each switch its `id`, `name`, `host`, `sampled_at` (Unix time of the sample), `cpu_used_percent`, `memory_used_percent`, `power_draw_watts`, `fan_speed_percent`, `temperatures` (`sensor`, `celsius`) and `alerts_open`. The figures are `null` without a recent sample. |
| `GET /api/v1/switches/<id>/ports` | `{"sampled_at": ..., "ports": [...]}`: each port's `name`, `description`, `up`, `admin_up`, `speed`, `vlan`, `mode`, `in_bytes`, `out_bytes`, `in_bits_per_second`, `out_bits_per_second`, `errors` and `link_resets`. 404 for a switch NXray does not have. |
| `GET /api/v1/alerts` | `{"alerts": [...]}`: the problems open now, each with `switch_id`, `switch`, `key`, `since` and `message`. |

A missing, wrong or revoked token, or one of a disabled account, is answered `401` with
`WWW-Authenticate: Bearer`.

## CSV downloads

A **Download CSV** button, signed in, on:

| Page | File | What it holds |
| --- | --- | --- |
| Ports | `nxray-ports.csv` | The ports the chosen filter shows: state, speed, VLAN, port-channel, rates in bits per second, errors, link resets and the transceiver's type, vendor, part number and serial (the hardware inventory of the switch's ports) |
| Neighbors, MAC address table | `nxray-mac-table.csv` | The table, narrowed by the page's search |
| Neighbors, ARP table | `nxray-arp.csv` | The ARP table |
| Neighbors, devices that announce themselves | `nxray-neighbors.csv` | The CDP and LLDP neighbors |

Each reads the switch like its page does, so it is as current as the page. Times and rates
are plain values, not the words the page uses, so a spreadsheet can add them up. A cell that
starts with `=`, `+`, `-` or `@` gets a quote in front so a spreadsheet does not run it as
a formula. The Activity page keeps its own download.
