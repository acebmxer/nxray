# Running NXray on the switch itself

[← back to the README](../README.md)

**From v0.4.0 this is the main way to run NXray: as a program on the Nexus
switch it manages, with no Docker and no second machine.** The web interface is
there whenever the switch is, and an update is a button on NXray's own Settings
page. Running NXray in Docker on another machine works too and is kept up to
date, but it is the second choice.

NXray can run in three ways. You choose when you install it, and the app is the
same in all three:

| | Where it runs | How it is installed | Status |
| --- | --- | --- | --- |
| **1. Python on the switch** (the main way) | As a program on the Nexus switch, no Docker | `nxray-switch.sh`, below | Installed, started, updated and removed on a real switch; a reload was tried with the earlier by-hand steps |
| **2. Docker on another machine** (the second choice) | A Docker host or VM that reaches the switch | The published image, as in [Installation](installation.md) | Works as before; nothing on this page applies |
| **3. Docker on the switch** | In a container on the Nexus switch | By hand, below | Run by hand and it worked, but the switch's Docker is too old, and the page is not reachable on the management address without a relay; **not recommended** |

Way 1 has a package built for the switch with each release and an install tool
that checks the switch first, saves a copy of the running configuration before
it changes anything, shows every change it will make, and has an undo. After
the install the **NXray on the switch** page (under Switch) shows whether it
runs and starts, stops, updates and removes it.

Everything the other pages say about accounts, roles, HTTPS, history and
alerts applies to NXray on the switch too; [Installation](installation.md)
describes them. What differs is where the settings live (see
[Configuration](configuration.md#where-the-settings-live)) and how it is
updated and restarted, both below.

Everything on this page was tried on one switch only: a Nexus N9K-C92160YC-X
running NX-OS 9.3(16), already in production. Nothing was tried on a
factory-default switch: those steps follow Cisco's usual commands and are
marked as such.

## What running on the switch changes

Read this before you start, especially on a switch other people depend on.

- **NX-API moves to one VRF.** NXray on the switch can only reach NX-API in the
  switch's default VRF, because nothing on the switch can reach the management
  VRF's listener. `nxapi use-vrf default` **replaces** the management one (only
  one VRF is possible), so anything else that talks to NX-API on the
  management address (another NXray, Ansible, scripts) stops working and has to
  use the new address. The install tells you which VRF NX-API answers in now.
- **A new address.** NXray is reached on an address you give a VLAN interface
  in the default VRF, plus a default route in that VRF (an existing one is
  kept). The management address does not serve NXray, and neither does any
  other address the switch has: the sign-in page and the sFlow port answer on
  the address you gave only (`NXRAY_LISTEN_ADDRESS` in the settings file).
- **Memory and disk.** NXray used about 120 to 160 MB of the switch's 16 GB, and
  its package is about 60 MB on bootflash (unpacked, about 220 MB in the memory
  disk `/volatile`, which a reload empties; NXray unpacks itself at every
  start). Its data stays on bootflash.
- **The first start waits about a minute.** The switch has very little random
  data on hand and Python waits for it once.
- **One sFlow collector.** The Traffic page's sFlow listener (`--sflow`) works
  on the switch, but a switch takes one sFlow collector, so pointing it at
  NXray replaces any collector already set. The install notes an existing one.
  A switch does not deliver sFlow to an address it has itself, so **Send sFlow
  to NXray** on the Traffic page sends it out of the management port (VRF
  management) and back in over the network to NXray's address, with the
  management port's address as the agent address; it fills this in. The
  management port must be on the same network as the switch's address.
- **NXray runs as `admin`, not root.** The switch's bash user `admin` runs the
  program; only the install tool itself runs as root.
- **Admin steps use the switch's own command line, not SSH.** The switch refuses
  a password SSH sign-in from itself, so NXray on the switch types the lines that
  need the admin login (turning on port changes, updating the port list, the
  Switch admin and Config steps that need it, switch accounts, file copies, a
  pasted CA certificate and restarting the switch) into the switch's command
  line directly, as the `admin` user it runs as. It does this only for the
  switch whose address is the switch NXray runs on (`127.0.0.1` or its own
  address); another switch added to this NXray is still reached over SSH. The
  command line itself never asks for a password, so NXray checks the admin login
  you type on a page first, with the switch's NX-API, and refuses a wrong one or
  an account without the `network-admin` role, as an SSH sign-in would. A stored
  admin login is used as stored.

## Requirements

- A Nexus 9000 switch with `feature bash-shell` and an account with the
  `network-admin` role. Only NX-OS 9.3(16) was tried.
- About 300 MB free on bootflash and 400 MB in `/volatile`; the tool checks.
- The package: either the switch can reach github.com (it was tried over a
  default route), or you copy it from a PC (below).

## Before you start

### A switch already in production

1. See what uses NX-API today. If `nxapi use-vrf` is not listed it is
   `management`:

       show running-config | include nxapi
       show nxapi

   Everything that reaches NX-API on the management address must be moved to
   the new address after the install.
2. Pick the address NXray will answer on. It must be free and on a network your
   users reach through a port the switch already uses. On the tested switch the
   uplink to the router carries VLAN 1 untagged, so the `Vlan1` interface got
   an address on that LAN. The install pings the address first and refuses one
   that answers.

The install does not change any port's own configuration. It never replaces an
address a VLAN interface already has.

### A factory-default switch

Not tried on a factory-default switch; these are Cisco's usual first steps.

1. On the console, answer `yes` to abort Power On Auto Provisioning and `no` to
   the basic configuration dialog, and set the `admin` password when asked.
2. Give the management port an address so the PC can reach the switch over SSH:

       configure terminal
       interface mgmt0
         ip address 192.0.2.10/24
       vrf context management
         ip route 0.0.0.0/0 192.0.2.1

   Use your own address and gateway.
3. Turn on the bash shell:

       feature bash-shell

4. Connect a port to your network, put it in a VLAN (for example VLAN 1, the
   default, as an access port) and use that VLAN's interface for the address
   below. A new switch has no default route in the default VRF: give the tool
   `--gateway`.

## Install it

### 1. Get the tool and the package onto the switch

**If the switch reaches github.com**, in the switch's own command line:

    run bash curl -fL -o /bootflash/nxray-switch.sh https://github.com/acebmxer/nxray/releases/latest/download/nxray-switch.sh
    run bash curl -fL -o /bootflash/nxray-switch.sh.sig https://github.com/acebmxer/nxray/releases/latest/download/nxray-switch.sh.sig

(`latest` is the newest release, not a beta; for a beta put its tag instead:
`.../releases/download/v0.4.0-beta.7/nxray-switch.sh`.) The tool downloads the
package itself during the install and checks it (see [How the downloads are
checked](#how-the-downloads-are-checked)). Check the tool itself before the
first run, because it runs as root:

    run bash curl -fL -o /bootflash/nxray-release.pub https://raw.githubusercontent.com/acebmxer/nxray/main/switch/nxray-release.pub
    run bash sha256sum /bootflash/nxray-release.pub
    run bash openssl dgst -sha256 -verify /bootflash/nxray-release.pub -signature /bootflash/nxray-switch.sh.sig /bootflash/nxray-switch.sh

The second command must print `83b9d7dc3bf9ed1651f327488e8218086086f9806542be8f4a1f6e64d25e4ff2`
(the fingerprint of the project's release key; it is the same here, in the
repository and in the tool), and the third must print `Verified OK`. If either
differs, delete the file and do not run it.

**If it does not**, download `nxray-switch.sh`, `nxray-switch.sh.sig`,
`nxray-switch.tgz` and `nxray-switch.tgz.sig` from the
[release page](https://github.com/acebmxer/nxray/releases) on a PC and stream
them through SSH (`scp` to a switch is often refused for the admin account).
Use your switch's address and admin account:

    ssh admin@10.100.1.253 "run bash cat > /bootflash/nxray-switch.sh" < nxray-switch.sh
    ssh admin@10.100.1.253 "run bash cat > /bootflash/nxray-switch.sh.sig" < nxray-switch.sh.sig
    ssh admin@10.100.1.253 "run bash cat > /bootflash/nxray-switch.tgz" < nxray-switch.tgz
    ssh admin@10.100.1.253 "run bash cat > /bootflash/nxray-switch.tgz.sig" < nxray-switch.tgz.sig

and add `--package /bootflash/nxray-switch.tgz` to the install below; the tool
looks for `nxray-switch.tgz.sig` beside it. Check the tool as above, or on the
PC with `openssl dgst -sha256 -verify switch/nxray-release.pub -signature
nxray-switch.sh.sig nxray-switch.sh`.

To build the package yourself instead, see "Build the package" at the end.

### How the downloads are checked

Each release carries the package and the tool with a signature made by the
project's release build (an ECDSA P-256 key; the signing key is held by the
project's release workflow and its public half is built into the tool, in
`switch/nxray-release.pub`). A checksum alone only shows a file arrived whole:
anyone who could replace a release's files could replace its checksum file too.

- **Install and update** download the package, its checksum and its signature
  and refuse anything the release key did not sign, before anything is stopped
  or replaced. This is also how **Update now** on the Settings page and the
  update on the **NXray on the switch** page work, since both run the tool. The
  tool inside the package is covered by the package's signature.
- **`--package FILE`** wants `FILE.sig` beside it. A package you built yourself
  has no signature: add `--allow-unsigned` and the tool says it did not check.
- The first run of the tool cannot check itself, which is why the steps above
  check it with the key from the repository. The key and its fingerprint come
  from this project, so this proves a release's files are the release build's,
  not that the project's own account or repository is intact.
- An install made before signatures existed updates once with its old tool,
  which checks only the checksum; that update brings the new tool, and every
  later one is checked.

### 2. Look first

On the switch (the tool is run in the switch's bash shell, as root; `sudo` does
that). Use your own interface, address and gateway. Nothing is changed by
`check` or `plan`:

    run bash sudo sh /bootflash/nxray-switch.sh plan --interface Vlan1 --address 10.100.1.252/24

`plan` checks the switch (bash shell on, free space, free ports, whether the
address answers, whether a default route exists, where NX-API answers, an
existing sFlow collector, an existing start rule) and then lists every
configuration line and every file the install will add. Add `--gateway
10.100.1.254` if the switch has no default route in the default VRF.

### 3. Install

Signed in to the switch over SSH (`ssh admin@10.100.1.253`) or on the console, at
its command line, so it can ask for NXray's sign-in password and for your yes
(a command sent through `ssh` with no terminal cannot answer them):

    run bash sudo sh /bootflash/nxray-switch.sh install --interface Vlan1 --address 10.100.1.252/24

It then, in this order:

1. runs the same checks and stops if anything is in the way;
2. shows the plan and asks **Make these changes?**: type `yes`;
3. downloads the package (or uses `--package`) and checks its checksum and
   its signature;
4. asks for the NXray sign-in password, twice (the name is `admin`; `--user`
   changes it);
5. saves a copy of the running configuration to
   `bootflash:nxray-switch/backups/before-install-<date>.cfg`;
6. makes the changes to the running configuration (the VLAN interface, its
   address, the default route if you gave `--gateway`, `nxapi use-vrf
   default`, and the EEM rule `NXRAY-START-BOOT`), and starts NXray;
7. asks whether to save the configuration. Saving also saves any other
   unsaved change on the switch; if you say no, a reload forgets the address
   and the start rule.

Options: `--http` for plain HTTP on port 8080 instead of HTTPS on 8443,
`--sflow` to listen for sFlow on UDP 6343, `--version 0.5.0` for a release
other than the newest, `--yes` to not ask (with `--password-hash` for the
sign-in; and `--save` to also save the configuration). Every option is listed
by `run bash sudo sh /bootflash/nxray-switch.sh help`.

### 4. Connect NXray to the switch

Open `https://10.100.1.252:8443` (use your address; the browser warns about the
self-signed certificate until you upload your own on the Settings page) or,
with `--http`, `http://10.100.1.252:8080`. The first page can take a minute to
appear. Sign in with the name `admin` (or your `--user`) and the password you
chose during the install. Then open **Switch** and fill in the form ([Switch
setup](switch-setup.md)): **Switch address** `127.0.0.1`, **NX-API port**
`443`, the switch's own **admin username and password**, and a **Name for
NXray's account on the switch** that does not exist there yet (for example
`nxray`). Tick the box that confirms the save and press **Create the account
and connect**. Setup saves the switch configuration.

### Start after a reload

The install adds an EEM rule on the switch's `System ready` message that
starts NXray, so it comes back after a reload once the configuration is saved.
On the tested switch NXray started 8 seconds after `System ready` in the log
after a real reload (with the same rule entered by hand).

After a reload the interface can get its address some seconds after `System
ready`. NXray waits (up to three minutes) until the address it answers on exists
before it starts, and `status` has a line `page answers`, which says whether the
web page itself answers, not only whether the program is running.

## The NXray on the switch page

**Switch > NXray on the switch** (an NXray admin) shows what the install tool says: how it runs, the
version, whether it runs now, the address, whether it starts after a reload (and
whether the start rule is saved) and which VRF NX-API answers in. It starts,
stops, restarts, updates and removes NXray on the switch, over SSH as the
switch's admin:

- **Update** downloads the newest release (or the version you type) onto the
  switch, replaces the package and restarts. Settings and data stay. If the new
  version does not answer, the old one is put back. (From the NXray that runs
  on the switch, the [Settings page](#updating-from-the-settings-page) does the
  same without the stored admin login.)
- **Remove** is the install's undo, below.

An NXray on another machine needs the switch's admin login stored on the Switch
page ("Limited role, and store the switch admin login"). The NXray that runs on
the switch needs nothing stored: the page asks for the switch's admin username
and password, the switch checks them, and they are used for that one request and
never kept. Start, stop, restart, update and remove ask for them again. If you
use it from the NXray that runs on the switch, stop, restart, update and remove
take that page away for a minute or two.

## Updating from the Settings page

An NXray that runs on the switch this way (the tool turns it on with
`NXRAY_ON_SWITCH=true` in its settings) checks GitHub's list of releases once a
day. **Settings > Updates** shows the version that runs, the newest one and when it
last looked, and **Check now** looks at once. **Include beta versions** works as
it does on a Docker install: with it on, a beta is offered while it is newer
than the latest release.

When a newer version is out, **Update now** has the switch download that
release's package (`nxray-switch.tgz`, about 65 MB, checked against its
checksum and the release signature), replace the one on bootflash, and restart
NXray. The page is gone for
a minute or two and then comes back by itself. The accounts, the saved switches,
the history and the settings are in NXray's data folder and stay. If the
download fails, or the new version does not answer, the old package is put back
and keeps running, and the card says what the tool printed.

It needs two things from the switch: the switch can reach github.com (the same
as the by-hand update below), and NXray's own Linux user (`admin`) can run
`sudo` without a password, as it does for the start rule after a reload. If
either is missing the card shows the reason, and the by-hand steps below still
work. The tool's output of the last update is in
`/bootflash/nxray-switch/data/update.log`.

An install made before this page knew about the switch gets the setting the next
time NXray starts through the tool (`start`, `restart` or the start after a
reload).

## Updating, stopping and taking it off by hand

On the switch:

    run bash sudo sh /bootflash/nxray-switch.sh status
    run bash sudo sh /bootflash/nxray-switch.sh stop
    run bash sudo sh /bootflash/nxray-switch.sh start
    run bash sudo sh /bootflash/nxray-switch.sh update

`update` takes `--version` or `--package` like the install. To take NXray off
the switch:

    run bash sudo sh /bootflash/nxray-switch.sh undo

It lists what it will do and asks. It saves a copy of the running
configuration, stops NXray, removes only what the install added (the start
rule, a default route it added, the address it gave the interface or the
interface it created, the VLAN, a feature it turned on) and puts NX-API back on
the VRF it answered in before. Anything that was already there stays. NXray's
data (`/bootflash/nxray-switch/data`) stays unless you add `--delete-data`, and
the saved copies of the configuration stay. NXray's own account on the switch
is not removed: delete it first on the Switch page in NXray. Add `--save` to
save the configuration.

## Changing a setting

NXray on the switch reads its settings from `/bootflash/nxray-switch/settings`
(the file the install wrote, owned by `admin`, which NXray runs as, and
readable only by it and root, as it holds the sign-in password's hash). The
names and meanings are those in [Configuration](configuration.md). One value
per line, as `NAME=value`, with no quotes and no spaces around the `=`: the
tool takes each line as it stands.

To add a setting, for example `NXRAY_SFLOW_PORT=6343` so NXray listens for sFlow
(the Traffic page's collector; `install --sflow` writes the same line, and
**Set up sFlow** on the Traffic page adds it and starts listening with no
restart, so this is only needed to do it by hand), in the switch's command
line:

    run bash sudo -u admin sh -c 'echo NXRAY_SFLOW_PORT=6343 >> /bootflash/nxray-switch/settings'

Then restart, so NXray reads the file again (the page is gone for a minute or
two):

    run bash sudo sh /bootflash/nxray-switch.sh restart

Use `sudo -u admin`, not plain `sudo`, so the file stays `admin`'s: NXray runs
as `admin` and cannot read a file only root owns. To change a line that is
already there, edit the file the same way: `run bash sudo -u admin vi
/bootflash/nxray-switch/settings` (`vi` and `vim` are on the switch, `nano` is
not). There is no compose file to change. The same setting on a Docker install
is in [Traffic per VLAN and per device](traffic.md#measured-with-sflow).

Tried on the switch: the append line on the real settings file, then the
restart (NXray was back in about half a minute, the page answered and UDP 6343
was listening), then the original file put back and a second restart. Not
tried: changing an existing line with `vi`.

## A forgotten password

Another NXray admin can set a new one on the Users page. If nobody who can is
able to sign in, the command Docker installs use (`python -m app.resetpw`,
[Installation](installation.md#forgotten-password)) is not wrapped by the
install tool yet, and has not been tried on a switch.

## If it does not work

- **The page shows 502 Bad Gateway.** NXray is still starting; wait a minute.
- **The install stops at a check.** Each line that says `FAIL` names what to
  fix; `check` runs the same checks again.
- **Nothing answers on the new address.** Check `show ip interface brief` and
  `ping` the gateway from the switch, and `run bash ss -ltn` for `8080` or
  `8443`. A VLAN interface comes up only when a port carries its VLAN.
- **NXray cannot reach the switch.** `show nxapi` must say `nxapi enabled`, and
  `show running-config | include nxapi` must show `nxapi use-vrf default`.
- **It does not start after a reload.** Run `show logging | include System
  ready` and `show running-config eem`; the rule must be there and saved. If it
  started but the page refuses connections, `status` says `page answers: no`;
  the end of the log (below) tells why, and `restart` starts it again.
- **The log.** `run bash tail -20 /bootflash/nxray-switch/data/nxray.log`.
- **Go back.** The copy of the configuration from before the install is in
  `bootflash:nxray-switch/backups`; `undo` is the safer way back.

## Build the package

The release carries `nxray-switch.tgz`. To build one from a checkout (for a
version of your own), on a PC with Docker or Podman and internet access:

    sh switch/build-package.sh

(`CONTAINER_ENGINE=podman` for Podman.) Nothing is installed on the PC: the
work happens in containers, and the result is `switch/out/nxray-switch.tgz`
with its checksum and the tool. It is not signed, so install it with
`--package` and `--allow-unsigned`. The release workflows sign with the key in
the repository secret `NXRAY_RELEASE_SIGNING_KEY` (`switch/sign-package.sh`)
and stop when it is missing; a signed release is the only kind the tool
installs without `--allow-unsigned`. The package carries NXray's own Python
(python-build-standalone 3.15.3, checked against its published checksum, with
the libraries installed as wheels the switch's older C library accepts) and its
own nginx 1.26 for HTTPS, because the switch has Python 3.4, glibc 2.22 and an
nginx 1.7 that belongs to NX-API and is left alone. The libraries are the exact
versions listed, with their checksums, in `switch/requirements.txt`, so two
builds of one version carry the same libraries; nginx's libraries get the same
Debian security upgrade as the container image. Each build in CI is scanned for
known vulnerabilities (high and critical) before it counts as good, and a weekly
check opens an issue when the pinned Python or libraries are behind.

## Way 3: Docker on the switch

**Not recommended.** It ran by hand and its pages loaded, but it needs more than
way 1 does:

- The switch's own Docker is too old to pull the image, so a current Docker is
  added by hand (below).
- The switch has two separate networks: the management network, where mgmt0 and
  its address are, and the default network. NX-API answers on the switch only in
  the default network, so the container has to run there (`--net=host`). A
  container in the default network does not listen on the management address, so
  the page is not reachable at the address people use. The only way found to
  make it work was a relay program on the switch (two small Python scripts) that
  joins the two networks. The relay is not part of the steps below, and nothing
  starts it after a reload. Way 1 needs no relay.
- A try at packaging it into the install tool (a script that mounts a 2 GB file
  as Docker's store and starts Docker in its own mount namespace) ended in a
  kernel panic and the switch restarted, so it is not part of the tool. Nothing
  starts Docker after a reload either. If you try the steps below, do it only on
  a switch that may restart.

The switch's own Docker (1.13.1) cannot pull from ghcr.io (it answers "image
not found"), so a current static Docker is unpacked into the memory disk; it
pulls the image. Docker needs a store for images: the script below uses a 2 GB
file on bootflash, as the switch's own Docker does. The address, route and NX-API
setting are the same as for way 1 (run `plan` for the lines; `install` is for
way 1). Save this as `d27.sh` and copy it to `/bootflash` as in step 1 above:

    # usage: sh d27.sh start mgmt|default | stop
    export PATH=/volatile/dnew/docker:$PATH
    DS=/bootflash/dockerpart
    case "$1" in
    start)
      if ! mountpoint -q /var/lib/docker; then
        loopd=$(losetup -j $DS | cut -d: -f1); [ -z "$loopd" ] && { loopd=$(losetup -f); losetup $loopd $DS; }
        mkdir -p /var/lib/docker; mount -t ext4 $loopd /var/lib/docker
      fi
      PRE=""; [ "$2" = mgmt ] && PRE="ip netns exec management"
      unshare -m -- $PRE dockerd --data-root /var/lib/docker/d27 --exec-root /var/run/d27 \
        -H unix:///var/run/d27.sock --pidfile /var/run/d27.pid --bridge=none --iptables=false \
        --ip-forward=false --ip-masq=false --containerd-namespace d27 --containerd-plugins-namespace d27p \
        > /var/log/d27.log 2>&1 &
      for i in 1 2 3 4 5 6 7 8 9 10 11 12; do [ -S /var/run/d27.sock ] && break; sleep 1; done; ls /var/run/d27.sock ;;
    stop)
      [ -f /var/run/d27.pid ] && kill $(cat /var/run/d27.pid); sleep 4; pkill -f 'containerd.*d27' ; rm -f /var/run/d27.sock /var/run/d27.pid
      losetup -j $DS | cut -d: -f1 | while read l; do umount /var/lib/docker; losetup -d $l; done ;;
    esac

On the PC, download Docker's static build and copy it over:

    curl -O https://download.docker.com/linux/static/stable/x86_64/docker-27.5.1.tgz
    ssh admin@10.100.1.253 "run bash cat > /bootflash/docker-27.5.1.tgz" < docker-27.5.1.tgz

On the switch (the store file is made the first time Docker starts with the
switch's own script; make it once with `run bash sudo service docker start`
and then `run bash sudo service docker stop`):

    run bash sudo mkdir -p /volatile/dnew
    run bash sudo tar -xzf /bootflash/docker-27.5.1.tgz -C /volatile/dnew
    run bash sudo sh /bootflash/d27.sh start default
    run bash sudo mkdir -p /bootflash/nxray-data
    run bash sudo chown 10001:10001 /bootflash/nxray-data
    run bash sudo /volatile/dnew/docker/docker -H unix:///var/run/d27.sock run -d --name nxray --net=host --memory 1g --env-file /bootflash/nxray.env -v /bootflash/nxray-data:/data ghcr.io/acebmxer/nxray:latest

`nxray.env` is the settings file from [Installation](installation.md); copy it
to `/bootflash/nxray.env`. Write the hash in it **without** quotes (a Docker
`--env-file` takes the text as it is). The container uses the switch's own
network (`--net=host`) in the default VRF, so NXray is on port 8080 of the
address you gave the switch (not the management address, which needs a relay),
and reaches NX-API at `127.0.0.1`. Connect it as
in step 4 above. `/volatile` is emptied by a reload, so the steps from `mkdir`
on have to be repeated by hand after one.

## What was and was not tried

Tried on a real Nexus N9K-C92160YC-X, NX-OS 9.3(16), in production: `plan`,
`install` (with a throwaway VLAN, address and start rule, from a package copied
to the switch), start, stop, update, `undo`, and a configuration identical to
the one before afterwards; NXray on the switch answering on its own address with
HTTPS; a real reload with the by-hand version of the start rule; the admin steps
through the switch's own command line (configuration lines in one session with a
throwaway VLAN, a refused line, a pasted CA certificate on a throwaway trust
point, a file written to and read from bootflash, a command's output).

Not tried: a factory-default switch; other models or NX-OS releases; the
download from GitHub (a release with the package files is needed first); a
reload after an install made by the tool; the password prompt; the NXray page
against a real switch; a line of the settings file changed with `vi`; the Switch page's Turn on button and a restart from the
Config page on the switch itself; Docker on the switch started by a script (it ended in a kernel
panic and a restart of the switch).
