---
name: Bug report
about: Something in NXray does not work as documented
title: '[Bug] '
labels: bug
assignees: ''
---

## What happened

<!-- A clear description of what went wrong. Paste error messages exactly. -->

## What you expected

## Steps to reproduce

1. Open NXray and go to `...`
2. Click / enter `...`
3. See error

## Logs

<!-- On the switch: the end of /bootflash/nxray-switch/data/nxray.log. In Docker:
     docker compose logs nxray. Remove addresses, usernames and anything else
     sensitive. -->

```
(paste output here)
```

## Environment

| Field | Value |
|-------|-------|
| NXray version | <!-- bottom of the left-hand menu or Settings > Updates, e.g. "NXray v0.3.0" --> |
| Switch model & NX-OS version | <!-- from `show version` --> |
| How NXray runs | <!-- on the switch (Python), or Docker on another machine (and the output of `docker --version`) --> |
| Host OS | <!-- Docker only: e.g. Fedora 45, Ubuntu 26.04 --> |
| Page affected | <!-- e.g. Dashboard, Ports, VLANs, Settings --> |

## Does the same happen on the switch itself?

<!-- If you can, run the matching command in the switch CLI. This tells us
     whether the problem is in NXray or on the switch. -->

- [ ] Same result on the switch CLI
- [ ] The switch CLI is right, only NXray is wrong
- [ ] Not tried

## Additional context

<!-- Screenshots or anything else that might help. -->
