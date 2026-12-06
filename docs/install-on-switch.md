# Running NXray on the switch itself

[← back to the README](../README.md)

NXray can run in three ways. You choose when you install it, and the app is the
same in all three:

| | Where it runs | How it is built | Status |
| --- | --- | --- | --- |
| **1. Docker on another machine** | A Docker host or VM that reaches the switch | The published image, as in [Installation](installation.md) | The way NXray was designed; nothing on this page applies |
| **2. Docker on the switch** | In a container on the Nexus switch | The same image, run by a current Docker added to the switch | Run once and its pages loaded; no start-after-reload yet |
| **3. Python on the switch** | As a program on the Nexus switch, no Docker | A package of NXray, its own Python and its own nginx, built on a PC | Tested through a real reload |

Ways 2 and 3 are tried on one switch only: a Nexus N9K-C92160YC-X running
NX-OS 9.3(16). They are installed by hand for now; a packaged install and a
page for it are planned in [#125](https://github.com/acebmxer/nxray/issues/125).
Nothing on this page was tried on a factory-default switch: those steps follow
Cisco's usual commands and are marked as such.

## What running on the switch changes

Read this before you start, especially on a switch other people depend on.

- **NX-API moves to one VRF.** NXray on the switch can only reach NX-API in the
  switch's default VRF, because nothing on the switch can reach the management
  VRF's listener. `nxapi use-vrf default` **replaces** the management one (only
  one VRF is possible), so anything else that talks to NX-API on the
  management address (another NXray, Ansible, scripts) stops working and has to
  use the new address.
- **A new address.** NXray is reached on an address you give a VLAN interface
  (or a routed port) in the default VRF, plus a default route in that VRF. The
  management address does not serve NXray.
- **Memory and disk.** NXray used about 120 to 160 MB of the switch's 16 GB, and
  its package is about 60 MB on bootflash.
- **The first start waits about a minute.** The switch has very little random
  data on hand and Python waits for it once.
- **One sFlow collector.** The Traffic page's sFlow listener works on the
  switch, but a switch takes one sFlow collector, so pointing it at NXray
  replaces any collector already set.

## Requirements

- A Nexus 9000 switch with `feature bash-shell`, `feature nxapi` and `feature
  interface-vlan` (or a routed port), and an account with the `network-admin`
  role. Only NX-OS 9.3(16) was tried.
- A PC with Docker or Podman and internet access, to build the package.
- SSH from the PC to the switch.

## Before you start

### A switch already in production

1. Save the configuration so you can go back:

       copy running-config bootflash:before-nxray.cfg

2. See what uses NX-API today. If `nxapi use-vrf` is not listed it is
   `management`:

       show running-config | include nxapi
       show nxapi

   Everything that reaches NX-API on the management address must be moved to
   the new address after step 4 below.
3. Pick the address NXray will answer on. It must be free (ping it) and on a
   network your users reach through a port the switch already uses. On the
   tested switch the uplink to the router carries VLAN 1 untagged, so the
   `Vlan1` interface got an address on that LAN.
4. Do the steps in "Give the switch an address and move NX-API" below. A change
   to NX-API can leave it unreachable for a few minutes. If it stays down,
   turn it off and on over SSH: `no feature nxapi`, then `feature nxapi`.

None of the steps changes a port's own configuration.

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
3. Turn on the features:

       feature bash-shell
       feature nxapi
       feature interface-vlan

4. Connect a port to your network and give it an address (below). A routed port
   is the shortest way on a switch with no VLANs yet:

       interface Ethernet1/1
         no switchport
         ip address 10.0.0.252/24
         no shutdown

   Use a port that is cabled to your network.

### Give the switch an address and move NX-API

On the switch, in `configure terminal`. The example is the tested one: change
the VLAN interface, the address and the gateway to yours.

    feature bash-shell
    feature nxapi
    feature interface-vlan
    interface Vlan1
      ip address 10.100.1.252/24
      no shutdown
    ip route 0.0.0.0/0 10.100.1.254
    nxapi use-vrf default

Check that the switch reaches its gateway (`ping 10.100.1.254`) and that
`show nxapi` says `nxapi enabled`.

## Way 3: Python on the switch

### 1. Build the package (on the PC)

Make an empty folder and run these in it. Nothing is installed on the PC; the
work happens in containers. Replace `docker` with `podman` if you use Podman.

    mkdir nxray-switch && cd nxray-switch && mkdir out

Save this as `build-python.py` in that folder. It downloads a standalone Python
(3.15.2) and installs NXray's libraries as wheels the switch's older C library
accepts:

    """Download a standalone Python and install NXray's libraries for the switch's C library."""
    import os
    import subprocess
    import sys
    import tarfile
    import urllib.request

    OUT = "/out"
    PYTHON_URL = (
        "https://github.com/astral-sh/python-build-standalone/releases/download/20261201/"
        "cpython-3.15.2%2B20261201-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz"
    )
    LIBRARIES = [
        "fastapi>=0.115", "uvicorn[standard]>=0.32", "jinja2>=3.1", "python-multipart>=0.0.12",
        "itsdangerous>=2.2", "argon2-cffi>=23.1", "httpx>=0.27", "cryptography>=43",
        "paramiko>=4", "segno>=1.6", "tzdata>=2024.1",
    ]

    archive = OUT + "/python.tar.gz"
    urllib.request.urlretrieve(PYTHON_URL, archive)
    with tarfile.open(archive) as tar:
        tar.extractall(OUT, filter="data")
    os.remove(archive)

    # The switch's C library is glibc 2.22, so only wheels built for that or older are accepted.
    platforms = []
    for tag in ("manylinux_2_22_x86_64", "manylinux_2_17_x86_64", "manylinux2014_x86_64",
                "manylinux_2_5_x86_64", "manylinux1_x86_64", "linux_x86_64"):
        platforms += ["--platform", tag]
    result = subprocess.run(
        [OUT + "/python/bin/python3", "-m", "pip", "install", "--no-cache-dir",
         "--target", OUT + "/lib", "--only-binary=:all:",
         "--python-version", "3.15", "--implementation", "cp", "--abi", "cp315",
         *platforms, *LIBRARIES],
        check=False,
    )
    sys.exit(result.returncode)

Then:

    docker run --rm --user "$(id -u):$(id -g)" --security-opt label=disable -e HOME=/tmp -v "$PWD/out:/out" -v "$PWD/build-python.py:/build-python.py:ro" python:3.13-slim python /build-python.py

    docker run --rm --user "$(id -u):$(id -g)" --security-opt label=disable -v "$PWD/out:/out" --entrypoint sh ghcr.io/acebmxer/nxray:latest -c 'set -e; mkdir -p /out/nginx/sbin /out/nginx/lib /out/nginx/etc; cp -r /srv/nxray/app /out/app; cp /usr/sbin/nginx /out/nginx/sbin/; ldd /usr/sbin/nginx | awk "/=>/ {print \$3}" | while read f; do cp -L "$f" /out/nginx/lib/; done; cp -L /lib64/ld-linux-x86-64.so.2 /out/nginx/lib/; cp /etc/nginx/mime.types /etc/nxray/nginx.conf.template /out/nginx/etc/'

    tar --exclude=__pycache__ -czf nxray-native.tgz -C out python lib app nginx

The second command takes NXray's code and a current nginx (with the libraries
it needs) from the published image. To build a version other than the latest,
put its tag on the image name.

### 2. Save the two scripts (on the PC)

`nxray-native-ctl.sh` starts, stops and checks NXray. It unpacks the package
into the switch's memory disk (`/volatile`, empty after every reload) and runs
NXray as the user `admin`, not root:

    #!/bin/sh
    # NXray on the switch.   sh /bootflash/nxray-native-ctl.sh start | stop | status
    # Run as root (sudo). The program is unpacked into /volatile (memory, empty after a restart)
    # from /bootflash/nxray-native.tgz; its data stays in /bootflash/nxray-native-data.
    # It runs as the user admin, not root. After a start the web page can take a minute to appear:
    # the switch has very little random data on hand and Python waits for it once.
    B=/bootflash
    R=/volatile/nxray
    D=$B/nxray-native-data
    pids() { ps -eo pid,args | grep -E '[u]vicorn app.main|[n]ginx -p /tmp/nginx|[n]xray-native-run.sh' | awk '{print $1}'; }
    case "$1" in
    start)
        if ps -eo args | grep -q '[u]vicorn app.main'; then echo "NXray is already running"; exit 0; fi
        if [ ! -x $R/python/bin/python3 ]; then
            mkdir -p $R && tar -xzf $B/nxray-native.tgz -C $R || { echo "could not unpack $B/nxray-native.tgz"; exit 1; }
        fi
        mkdir -p $D /etc/nxray /etc/nginx /tmp/nginx
        cp $R/nginx/etc/nginx.conf.template /etc/nxray/nginx.conf.template
        [ -f /etc/nginx/mime.types ] || cp $R/nginx/etc/mime.types /etc/nginx/mime.types
        chown -R admin $D /tmp/nginx
        nohup setsid su -s /bin/sh admin -c "bash $B/nxray-native-run.sh >> $D/nxray.log 2>&1 < /dev/null" > /dev/null 2>&1 &
        for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25; do
            sleep 1
            if ss -ltn | grep -qE ':(8080|8443) '; then echo "NXray is running"; exit 0; fi
        done
        echo "NXray is starting; see $D/nxray.log"; exit 0 ;;
    stop)
        for p in $(pids); do kill $p 2>/dev/null; done; sleep 3
        for p in $(pids); do kill -9 $p 2>/dev/null; done
        echo "NXray stopped" ;;
    status)
        if ss -ltn | grep -qE ':(8080|8443) '; then echo "NXray is running"; else echo "NXray is not running"; exit 1; fi ;;
    *)  echo "usage: $0 start|stop|status"; exit 2 ;;
    esac

`nxray-native-run.sh` is what it runs: the same steps as the container's
`docker/entrypoint.sh` (plain HTTP, or HTTPS with nginx in front):

    #!/bin/bash
    # NXray on the switch, in the foreground (nxray-native-ctl.sh starts it). Same steps as the
    # container's docker/entrypoint.sh: plain HTTP from the app, or built-in HTTPS with nginx in front.
    cd /volatile/nxray || exit 1
    set -a
    . /bootflash/nxray-native.env
    set +a
    export PYTHONPATH=/volatile/nxray/lib:/volatile/nxray PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
    PY=/volatile/nxray/python/bin/python3
    mode="$($PY -m app.tls)" || exit 1
    if [ "$mode" != "https" ]; then
        exec $PY -m uvicorn app.main:app --host 0.0.0.0 --port 8080 --no-proxy-headers
    fi
    $PY -m uvicorn app.main:app --host 127.0.0.1 --port 8081 --proxy-headers --forwarded-allow-ips 127.0.0.1 &
    app_pid=$!
    N=/volatile/nxray/nginx
    $N/lib/ld-linux-x86-64.so.2 --library-path $N/lib $N/sbin/nginx -p /tmp/nginx/ -c /tmp/nginx/nginx.conf -g "daemon off;" &
    nginx_pid=$!
    trap 'kill -TERM $app_pid $nginx_pid 2>/dev/null; wait; exit 0' TERM INT
    wait -n $app_pid $nginx_pid
    status=$?
    echo "nxray: the app or nginx stopped (status $status); stopping the other" >&2
    kill -TERM $app_pid $nginx_pid 2>/dev/null
    wait
    exit $status

### 3. Make the settings file (on the PC)

Make the sign-in hash. It asks for the password twice and prints a line that
starts with `NXRAY_ADMIN_PASSWORD_HASH=`:

    docker run --rm -it ghcr.io/acebmxer/nxray:latest python -m app.hashpw

Save this as `nxray-native.env`, with the printed hash **inside single quotes**
(the file is read by `sh`, and the `$` signs in a hash would otherwise be
taken as variables):

    NXRAY_ADMIN_USER=admin
    NXRAY_ADMIN_PASSWORD_HASH='$argon2id$...'
    NXRAY_DATA_DIR=/bootflash/nxray-native-data
    NXRAY_ENABLE_HTTPS=true
    NXRAY_SFLOW_PORT=6343
    NXRAY_LOG_LEVEL=INFO

Every setting is in [Configuration](configuration.md). Leave out
`NXRAY_ENABLE_HTTPS` for plain HTTP on port 8080, and leave out
`NXRAY_SFLOW_PORT` if you will not use the Traffic page's sFlow.

### 4. Copy the four files to the switch (from the PC)

`scp` to a switch is often refused for the admin account, so stream the files
through SSH. Use your switch's management or new address and your admin
account:

    ssh admin@10.100.1.253 "run bash cat > /bootflash/nxray-native.tgz" < nxray-native.tgz
    ssh admin@10.100.1.253 "run bash cat > /bootflash/nxray-native-ctl.sh" < nxray-native-ctl.sh
    ssh admin@10.100.1.253 "run bash cat > /bootflash/nxray-native-run.sh" < nxray-native-run.sh
    ssh admin@10.100.1.253 "run bash cat > /bootflash/nxray-native.env" < nxray-native.env

Then make the settings file private, on the switch:

    ssh admin@10.100.1.253 "run bash chmod 600 /bootflash/nxray-native.env"

(`/bootflash` cannot run programs, which is why the scripts are started with
`sh`.)

### 5. Start it (on the switch)

    run bash sudo sh /bootflash/nxray-native-ctl.sh start

The first page can take a minute to appear. If it does not, read the log:

    run bash tail -20 /bootflash/nxray-native-data/nxray.log

Then open `https://10.100.1.252:8443` (use your address; the browser warns
about the self-signed certificate until you upload your own on the Settings
page) or, without HTTPS, `http://10.100.1.252:8080`.

### 6. Start it after a reload (on the switch)

In `configure terminal`:

    event manager applet NXRAY-START-BOOT
      event syslog pattern "System ready"
      action 1.0 cli run bash sudo sh /bootflash/nxray-native-ctl.sh start

The switch logs `System ready` when it has loaded its configuration after a
reload, and the rule starts NXray then. Save everything:

    copy running-config startup-config

On the tested switch NXray started 8 seconds after `System ready` in the log
after a real reload.

### 7. Connect NXray to the switch

Sign in with the account from step 3, open **Switch** and set up the switch
as usual ([Switch setup](switch-setup.md)), with the address `127.0.0.1`, port
`443` and an admin login. The account name must not already exist on the
switch. Setup saves the switch configuration.

## Way 2: Docker on the switch

Experimental. It ran once and its pages loaded, but nothing starts it after a
reload, and Docker's start is done by hand.

The switch's own Docker (1.13.1) cannot pull from ghcr.io (it answers
"image not found"), so a current static Docker is unpacked into the memory
disk; it pulls the image. Docker needs a store for images: the script below uses a 2 GB
file on bootflash, as the switch's own Docker does. Save this as `d27.sh` and
copy it to `/bootflash` as in step 4 above:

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
to `/bootflash/nxray.env` as in step 4. Write the hash in it **without** quotes
(a Docker `--env-file` takes the text as it is). The container uses
the switch's own network (`--net=host`) in the default VRF, so NXray is on port
8080 of the address you gave the switch, and reaches NX-API at `127.0.0.1`.
Connect it as in step 7 above. `/volatile` is emptied by a reload, so the
steps from `mkdir` on have to be repeated by hand after one.

## Updating

Build the package again (step 1), copy `nxray-native.tgz` (step 4), then on
the switch:

    run bash sudo sh /bootflash/nxray-native-ctl.sh stop
    run bash sudo rm -rf /volatile/nxray
    run bash sudo sh /bootflash/nxray-native-ctl.sh start

NXray's data stays in `/bootflash/nxray-native-data`.

## Taking it off the switch

On the switch, in `configure terminal`, put NX-API back on the management VRF
and remove the start rule, the address and the route (use your own):

    no event manager applet NXRAY-START-BOOT
    nxapi use-vrf management
    interface Vlan1
      no ip address
      shutdown
    no ip route 0.0.0.0/0 10.100.1.254

Then stop NXray and delete its files:

    run bash sudo sh /bootflash/nxray-native-ctl.sh stop
    run bash sudo rm -rf /volatile/nxray /bootflash/nxray-native.tgz /bootflash/nxray-native-ctl.sh /bootflash/nxray-native-run.sh /bootflash/nxray-native.env /bootflash/nxray-native-data

Finally remove NXray's account from the switch (see
[Switch setup](switch-setup.md)) and save with `copy running-config
startup-config`.

## If it does not work

- **The page shows 502 Bad Gateway.** NXray is still starting; wait a minute.
- **Nothing answers on the new address.** Check `show ip interface brief` and
  `ping` the gateway from the switch, and `run bash ss -ltn` for `8080` or
  `8443`.
- **NXray cannot reach the switch.** `show nxapi` must say `nxapi enabled`, and
  `show running-config | include nxapi` must show `nxapi use-vrf default`.
- **It does not start after a reload.** Run `show logging | include System
  ready` and `show running-config eem`; the rule must be there and saved.
