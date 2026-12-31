#!/bin/sh
# nxray-switch.sh: install, start, stop, update and remove NXray on a Cisco Nexus switch.
#
# Run it in the switch's bash shell as root, from the NX-OS prompt:
#
#     run bash sudo sh /bootflash/nxray-switch.sh <command> [options]
#
# Commands
#   check      Look at the switch and say what is in the way. Changes nothing.
#   plan       Like check, then list every change install would make. Changes nothing.
#   install    Check, save a copy of the running configuration, show the plan, ask, change the
#              switch, and start NXray.
#   undo       Put back what install changed and remove NXray's files.
#   start | stop | restart | status
#   update     Replace NXray with a newer package; settings and data stay.
#
# Options (install, plan, check)
#   --interface Vlan1      the VLAN interface that gets the address (default Vlan1)
#   --address 10.0.0.252/24   the address NXray answers on (default VRF)
#   --gateway 10.0.0.254   the default route in the default VRF; leave out if one exists
#   --package FILE         a package already on the switch (python way); its signature, FILE.sig,
#                          must be beside it
#   --allow-unsigned       use --package without a signature (a package you built yourself)
#   --version X.Y.Z        the release to download (default: the newest release)
#   --user NAME            NXray's sign-in name (default admin)
#   --password-hash HASH   NXray's sign-in password as an Argon2 hash; asked for if left out
#   --http                 plain HTTP on port 8080 instead of HTTPS on 8443
#   --sflow                listen for sFlow on UDP 6343
#   --yes                  do not ask (install, undo); with --save also save the configuration
#   --save                 save the configuration (copy running-config startup-config)
#   --delete-data          undo: also delete NXray's data (its database, users and settings)
#
# Everything NXray puts on the switch is in /bootflash/nxray-switch (and the memory disk
# /volatile, which a reload empties). Nothing outside those is touched except the
# configuration lines that "plan" lists.

TOOL_VERSION=1
REPO=${NXRAY_REPO:-acebmxer/nxray}
RELEASE_BASE=${NXRAY_RELEASE_BASE:-https://github.com/$REPO/releases}
API_LATEST=${NXRAY_API_LATEST:-https://api.github.com/repos/$REPO/releases/latest}
BOOT=${NXRAY_BOOTFLASH:-/bootflash}
VOL=${NXRAY_VOLATILE:-/volatile}
VSH=${NXRAY_VSH:-vsh}
APPLET=${NXRAY_APPLET:-NXRAY-START-BOOT}
RUN_USER=${NXRAY_RUN_USER:-admin}
ETC=${NXRAY_ETC:-/etc}
START_WAIT=${NXRAY_START_WAIT:-150}
# After a reload the interface gets its address some seconds after the start rule fires: how long
# NXray waits for it before it starts anyway, and the kernel's list of the switch's own addresses.
ADDRESS_WAIT=${NXRAY_ADDRESS_WAIT:-180}
FIB_TRIE=${NXRAY_FIB_TRIE:-/proc/net/fib_trie}

HOME_DIR=$BOOT/nxray-switch
TOOL=$HOME_DIR/nxray-switch.sh
PKG=$HOME_DIR/package.tgz
SETTINGS=$HOME_DIR/settings
STATE=$HOME_DIR/state
DATA=$HOME_DIR/data
LOG=$DATA/nxray.log
R=$VOL/nxray
FAILS=0

# ---- Output ---------------------------------------------------------------------------------

say() { printf '%s\n' "$*"; }
ok() { printf '  ok    %s\n' "$*"; }
info() { printf '  note  %s\n' "$*"; }
warn() { printf '  WARN  %s\n' "$*"; }
fail() {
    printf '  FAIL  %s\n' "$*"
    FAILS=$((FAILS + 1))
}
die() {
    printf 'nxray-switch: %s\n' "$*" >&2
    exit 1
}

usage() {
    sed -n '2,/^TOOL_VERSION/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'
}

# ---- Arguments ------------------------------------------------------------------------------

cmd=${1:-help}
[ $# -gt 0 ] && shift
IFACE=Vlan1
ADDR=
GW=
PKG_FILE=
VER=
NX_USER="admin"
HASH=${NXRAY_ADMIN_PASSWORD_HASH:-}
HTTPS=yes
SFLOW=no
YES=no
SAVE=no
DELDATA=no
UNSIGNED=no
while [ $# -gt 0 ]; do
    case "$1" in
        --http)
            HTTPS=no; shift; continue
            ;;
        --sflow)
            SFLOW=yes; shift; continue
            ;;
        --yes)
            YES=yes; shift; continue
            ;;
        --save)
            SAVE=yes; shift; continue
            ;;
        --delete-data)
            DELDATA=yes; shift; continue
            ;;
        --allow-unsigned)
            UNSIGNED=yes; shift; continue
            ;;
        --interface | --address | --gateway | --package | --version | --user | --password-hash)
            [ $# -ge 2 ] || die "$1 needs a value"
            case "$1" in
                --interface) IFACE=$2 ;;
                --address) ADDR=$2 ;;
                --gateway) GW=$2 ;;
                --package) PKG_FILE=$2 ;;
                --version) VER=$2 ;;
                --user) NX_USER=$2 ;;
                --password-hash) HASH=$2 ;;
            esac
            shift 2
            continue
            ;;
        *) die "unknown option $1 (see: sh nxray-switch.sh help)" ;;
    esac
done

# ---- State: what install changed, so undo can put it back -------------------------------------

get() { [ -f "$STATE" ] && sed -n "s/^$1=//p" "$STATE" | head -n 1; }
put() {
    mkdir -p "$HOME_DIR"
    {
        [ -f "$STATE" ] && grep -v "^$1=" "$STATE"
        printf '%s=%s\n' "$1" "$2"
    } >"$STATE.new" 2>/dev/null
    mv "$STATE.new" "$STATE"
}
installed() { [ -f "$STATE" ] && [ "$(get "done")" = yes ]; }

# ---- Talking to NX-OS -------------------------------------------------------------------------

# One show command (or several, joined with " ; "); its text.
nxos() { "$VSH" -c "$1" 2>&1; }

# Configuration lines, each as its own argument, run in one configure session. Prints what the
# switch said; returns 1 when it refused a line (its lines start with "%" or say Invalid or ERROR).
# No "end" closes the chain: an EEM "action" line takes everything after it as its command, so a
# following "; end" made the switch refuse it (tried on a Nexus 9000, NX-OS 9.3). The session
# ends with the command anyway.
nxos_config() {
    joined="configure terminal"
    for line in "$@"; do joined="$joined ; $line"; done
    out=$("$VSH" -c "$joined" 2>&1)
    status=$?
    [ -n "$out" ] && printf '%s\n' "$out"
    if printf '%s\n' "$out" | grep -qE '^%|[Ii]nvalid|^ERROR|[Cc]annot|[Ff]ailed'; then return 1; fi
    return $status
}

load_config() { RUNCFG=$(nxos "show running-config"); }
cfg_has() { printf '%s\n' "$RUNCFG" | grep -qE "$1"; }
cfg_value() { printf '%s\n' "$RUNCFG" | sed -n "s/$1/\\1/p" | head -n 1; }

iface_block() {
    printf '%s\n' "$RUNCFG" | awk -v n="interface $IFACE" '$0 == n { f = 1; next } f && /^[^ ]/ { exit } f { print }'
}

# ---- Checks of what is typed ------------------------------------------------------------------

valid_ip() {
    printf '%s\n' "$1" | awk -F. 'NF == 4 { for (i = 1; i <= 4; i++) if ($i !~ /^[0-9]+$/ || $i + 0 > 255) exit 1; exit 0 } { exit 1 }'
}

valid_address() {
    valid_ip "${1%/*}" || return 1
    case "$1" in */*) ;; *) return 1 ;; esac
    p=${1#*/}
    case "$p" in '' | *[!0-9]*) return 1 ;; esac
    [ "$p" -ge 8 ] && [ "$p" -le 30 ]
}

vlan_number() { printf '%s\n' "$IFACE" | sed -n 's/^Vlan\([0-9][0-9]*\)$/\1/p'; }

# ---- Which version ---------------------------------------------------------------------------

latest_version() {
    tag=$(curl -fsSL -m 30 "$API_LATEST" 2>/dev/null | sed -n 's/.*"tag_name"[^"]*"v\{0,1\}\([^"]*\)".*/\1/p' | head -n 1)
    [ -n "$tag" ] && printf '%s\n' "$tag"
}

ask() {
    # ask "question": yes when the answer is yes; no terminal and no --yes is an error.
    [ "$YES" = yes ] && return 0
    [ -t 0 ] || die "this needs a yes: run it in a terminal (ssh -t) or add --yes"
    printf '%s (yes/no) ' "$1"
    read -r answer
    [ "$answer" = yes ]
}

# ---- Check ------------------------------------------------------------------------------------

do_check() {
    load_config
    say "Looking at the switch (nothing is changed):"
    if [ "$(id -u)" = 0 ]; then ok "running as root"; else fail "not root: run it as: run bash sudo sh $0 $cmd"; fi

    if installed; then
        info "NXray is already installed here ($(get way) way, version $(get version)); use update, or undo first"
    fi

    if cfg_has '^feature bash-shell$'; then ok "feature bash-shell is on"; else fail "feature bash-shell is off"; fi
    if cfg_has '^feature nxapi$'; then ok "feature nxapi is on"; else info "feature nxapi is off: install turns it on"; fi

    case "$IFACE" in Vlan[0-9]*) ;; *) fail "--interface must be a VLAN interface such as Vlan1" ;; esac
    n=$(vlan_number)
    if [ -z "$n" ] || [ "$n" -lt 1 ] || [ "$n" -gt 4094 ]; then
        fail "$IFACE is not a VLAN interface between Vlan1 and Vlan4094"
    fi
    if [ -z "$ADDR" ]; then
        fail "--address is needed: the address NXray answers on, such as 10.0.0.252/24"
    elif ! valid_address "$ADDR"; then
        fail "--address $ADDR is not an address with a prefix length from /8 to /30"
    fi
    [ -n "$GW" ] && ! valid_ip "$GW" && fail "--gateway $GW is not an address"

    if iface_block | grep -q .; then
        have=$(iface_block | sed -n 's/^  ip address \([0-9.]*\/[0-9]*\).*/\1/p' | head -n 1)
        if [ -z "$have" ]; then
            ok "$IFACE exists and has no address"
        elif [ "$have" = "$ADDR" ]; then
            ok "$IFACE already has $ADDR"
        else
            fail "$IFACE already has the address $have: NXray does not replace an address; pick another interface"
        fi
    else
        ok "$IFACE does not exist yet: install creates it"
    fi
    if [ -n "$ADDR" ] && valid_address "$ADDR" && ! iface_block | grep -q "ip address ${ADDR%/*}/"; then
        if ping -c 1 -W 2 "${ADDR%/*}" >/dev/null 2>&1; then
            fail "${ADDR%/*} answers a ping: another device already uses it"
        else
            ok "${ADDR%/*} does not answer a ping, so it looks free"
        fi
    fi

    if cfg_has '^ip route 0\.0\.0\.0/0 [0-9]'; then
        ok "the default VRF has a default route ($(cfg_value '^ip route 0\.0\.0\.0\/0 \([0-9.]*\).*'))"
        [ -n "$GW" ] && info "--gateway is ignored: a default route exists and install does not change it"
    elif [ -n "$GW" ]; then
        ok "install adds the default route to $GW in the default VRF"
    else
        fail "the default VRF has no default route: give --gateway"
    fi

    current=$(cfg_value '^nxapi use-vrf \(.*\)$')
    [ -z "$current" ] && current=management
    if [ "$current" = default ]; then
        ok "NX-API already answers in the default VRF"
    else
        warn "NX-API answers in the $current VRF now. NXray on the switch can only reach it in the default VRF, and only one VRF is possible: install moves it, so anything else that uses NX-API on the management address stops working"
    fi

    cfg_has "^event manager applet $APPLET\$" && ! installed \
        && fail "an EEM rule $APPLET already exists; remove it first (no event manager applet $APPLET)"

    if cfg_has '^sflow collector-ip'; then
        if [ "$SFLOW" = yes ]; then
            warn "the switch already has an sFlow collector, and it takes one: pointing it at NXray replaces it"
        else
            info "the switch has an sFlow collector; --sflow was not given, so it is left alone"
        fi
    fi

    free_boot=$(df -Pk "$BOOT" | awk 'NR == 2 { print int($4 / 1024) }')
    free_vol=$(df -Pk "$VOL" | awk 'NR == 2 { print int($4 / 1024) }')
    need_boot=300
    if [ "${free_boot:-0}" -ge "$need_boot" ]; then ok "bootflash has ${free_boot} MB free"; else fail "bootflash has ${free_boot} MB free; $need_boot MB are needed"; fi
    if [ "${free_vol:-0}" -ge 400 ]; then ok "the memory disk has ${free_vol} MB free"; else fail "the memory disk (/volatile) has ${free_vol} MB free; 400 MB are needed"; fi

    for p in 8080 8443; do
        if ss -ltn 2>/dev/null | grep -qE "[:.]$p "; then
            installed || fail "port $p is already in use on the switch"
        fi
    done
    if [ "$SFLOW" = yes ] && ss -lun 2>/dev/null | grep -qE '[:.]6343 '; then
        installed || fail "UDP port 6343 is already in use on the switch"
    fi
    command -v curl >/dev/null 2>&1 || info "curl is missing: the package cannot be downloaded here; copy it to the switch"
    if [ -n "$PKG_FILE" ]; then
        if [ -f "$PKG_FILE" ]; then ok "package $PKG_FILE found"; else fail "package $PKG_FILE not found"; fi
        if [ "$UNSIGNED" = yes ]; then
            warn "--allow-unsigned: the package's signature is not checked"
        elif [ -f "$PKG_FILE" ] && [ ! -f "$PKG_FILE.sig" ]; then
            fail "its signature $PKG_FILE.sig is not there (a package you built yourself needs --allow-unsigned)"
        fi
    elif [ -f "$PKG" ]; then
        ok "package already on the switch"
    else
        info "the package is downloaded from GitHub (${VER:-the newest release}) during install, and its signature is checked"
    fi
    say
    if [ "$FAILS" -gt 0 ]; then
        say "$FAILS problem(s) must be fixed first."
        return 1
    fi
    say "Nothing is in the way."
    return 0
}

# ---- Plan -------------------------------------------------------------------------------------

compute_plan() {
    load_config
    n=$(vlan_number)
    P_FEATURE_VLAN=no
    P_FEATURE_NXAPI=no
    P_VLAN=no
    P_IFACE=no
    P_ADDR=no
    P_NOSHUT=no
    P_ROUTE=no
    P_NXAPI=no
    P_APPLET=yes
    NXAPI_BEFORE=$(cfg_value '^nxapi use-vrf \(.*\)$')
    [ -z "$NXAPI_BEFORE" ] && NXAPI_BEFORE=management
    cfg_has '^feature interface-vlan$' || P_FEATURE_VLAN=yes
    cfg_has '^feature nxapi$' || P_FEATURE_NXAPI=yes
    if [ "$n" != 1 ] && ! printf '%s\n' "$(nxos "show vlan id $n")" | grep -qE "^$n +"; then P_VLAN=yes; fi
    iface_block | grep -q . || P_IFACE=yes
    iface_block | grep -q "^  ip address ${ADDR%/*}/" || P_ADDR=yes
    iface_block | grep -q '^  no shutdown' || P_NOSHUT=yes
    cfg_has '^ip route 0\.0\.0\.0/0 [0-9]' || { [ -n "$GW" ] && P_ROUTE=yes; }
    [ "$NXAPI_BEFORE" = default ] || P_NXAPI=yes
    cfg_has "^event manager applet $APPLET\$" && P_APPLET=no
    return 0
}

config_lines() {
    # The NX-OS lines the plan needs, one per line (applet lines are added by the caller).
    [ "$P_FEATURE_NXAPI" = yes ] && say "feature nxapi"
    [ "$P_FEATURE_VLAN" = yes ] && say "feature interface-vlan"
    [ "$P_VLAN" = yes ] && {
        say "vlan $(vlan_number)"
        say "exit"
    }
    if [ "$P_IFACE" = yes ] || [ "$P_ADDR" = yes ] || [ "$P_NOSHUT" = yes ]; then
        say "interface $IFACE"
        [ "$P_ADDR" = yes ] && say "ip address $ADDR"
        [ "$P_NOSHUT" = yes ] && say "no shutdown"
        say "exit"
    fi
    [ "$P_ROUTE" = yes ] && say "ip route 0.0.0.0/0 $GW"
    [ "$P_NXAPI" = yes ] && say "nxapi use-vrf default"
    return 0
}

applet_start_line() { say "action 1.0 cli run bash sudo sh $TOOL start"; }

print_plan() {
    say
    say "What install will change on the switch (the running configuration):"
    lines=$(config_lines)
    if [ -n "$lines" ]; then printf '%s\n' "$lines" | sed 's/^/    /'; else say "    (no address, route or NX-API change: all of it is already set)"; fi
    if [ "$P_APPLET" = yes ]; then
        say "    event manager applet $APPLET"
        say "      event syslog pattern \"System ready\""
        say "      $(applet_start_line)"
    fi
    say
    say "What install will put on the switch:"
    say "    $HOME_DIR/  (the tool, settings, data, the saved copy of the configuration)"
    say "    $VOL/nxray  (NXray itself, unpacked at every start; a reload empties it)"
    say
    say "NXray will answer on https://${ADDR%/*}:8443 (http://${ADDR%/*}:8080 without HTTPS)."
    [ "$P_NXAPI" = yes ] && say "NX-API moves from the $NXAPI_BEFORE VRF to the default VRF: other tools using NX-API on the management address stop working."
    say "Nothing is saved to the startup configuration unless you say so; undo puts the changes back."
}

# ---- Package ----------------------------------------------------------------------------------

fetch() {
    # fetch URL FILE: download, following redirects, replacing FILE only when whole.
    curl -fsSL -m 900 -o "$2.part" "$1" || {
        rm -f "$2.part"; return 1
    }
    mv "$2.part" "$2"
}

# The public half of the key the release build signs the package and this tool with
# (switch/sign-package.sh). Anything not signed by its private half is refused. The same key is in
# switch/nxray-release.pub, and docs/install-on-switch.md gives its fingerprint.
release_key() {
    cat <<'KEY'
-----BEGIN PUBLIC KEY-----
MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAErOpSxVGGBJN7mI8M4tIR99BEuIbj
ua5aT0h8B93rlpVBRZ4lVkpdYzkdRqjH7PXBaWRbBmfA0epi2Zyoa/yR1Q==
-----END PUBLIC KEY-----
KEY
}

verify_signature() {
    # verify_signature FILE SIGNATURE: succeeds when the release key signed FILE.
    command -v openssl >/dev/null 2>&1 || {
        say "openssl is missing, so the signature cannot be checked"; return 1
    }
    mkdir -p "$VOL"
    keyfile=$(mktemp "$VOL/nxray-key.XXXXXX") || return 1
    release_key >"$keyfile"
    openssl dgst -sha256 -verify "$keyfile" -signature "$2" "$1" >/dev/null 2>&1
    status=$?
    rm -f "$keyfile"
    return $status
}

get_package() {
    # Puts the package to install at $1 (from --package, else a download), after checking that
    # the release build signed it. A package that is not signed by the release key is removed.
    dest=$1
    if [ -n "$PKG_FILE" ]; then
        [ "$PKG_FILE" = "$dest" ] || cp "$PKG_FILE" "$dest" || return 1
        if [ "$UNSIGNED" = yes ]; then
            warn "the package's signature was not checked (--allow-unsigned)"
            return 0
        fi
        if [ -f "$PKG_FILE.sig" ] && verify_signature "$dest" "$PKG_FILE.sig"; then
            ok "signature is the release build's"
            return 0
        fi
        [ "$PKG_FILE" = "$dest" ] || rm -f "$dest"
        say "$PKG_FILE is not signed by the NXray release key (its signature is $PKG_FILE.sig); nothing was installed"
        return 1
    fi
    command -v curl >/dev/null 2>&1 || {
        say "curl is missing; copy the package to the switch and use --package"; return 1
    }
    v=$VER
    if [ -z "$v" ]; then
        v=$(latest_version) || {
            say "could not find the newest release on GitHub; use --version or --package"; return 1
        }
    fi
    say "Downloading NXray $v (about 65 MB)..."
    url=$RELEASE_BASE/download/v$v
    fetch "$url/nxray-switch.tgz" "$dest" || {
        say "could not download $url/nxray-switch.tgz"; return 1
    }
    if fetch "$url/nxray-switch.tgz.sha256" "$dest.sha256"; then
        want=$(awk '{ print $1 }' "$dest.sha256")
        got=$(sha256sum "$dest" | awk '{ print $1 }')
        rm -f "$dest.sha256"
        [ "$want" = "$got" ] || {
            rm -f "$dest"
            say "the download does not match its checksum; try again"; return 1
        }
        ok "checksum matches"
    else
        rm -f "$dest" "$dest.sha256"
        say "could not download the checksum file; nothing was installed"
        return 1
    fi
    # The checksum only shows the file arrived whole. The signature shows the release build made it.
    if fetch "$url/nxray-switch.tgz.sig" "$dest.sig" && verify_signature "$dest" "$dest.sig"; then
        rm -f "$dest.sig"
        ok "signature is the release build's"
    else
        rm -f "$dest" "$dest.sig"
        say "the download is not signed by the NXray release key (or its signature could not be downloaded); nothing was installed"
        return 1
    fi
}

check_package() {
    tar -tzf "$1" 2>/dev/null | grep -qE '^(\./)?python/bin/python3$' || {
        say "$1 is not an NXray package"; return 1
    }
    tar -tzf "$1" 2>/dev/null | grep -qE '^(\./)?app/__init__\.py$' || {
        say "$1 is not an NXray package"; return 1
    }
}

package_version() { tar -xzOf "$1" VERSION 2>/dev/null | head -n 1; }

# ---- Settings and processes -------------------------------------------------------------------

write_settings() {
    mkdir -p "$DATA"
    {
        say "NXRAY_ADMIN_USER=$NX_USER"
        say "NXRAY_ADMIN_PASSWORD_HASH=$HASH"
        say "NXRAY_DATA_DIR=$DATA"
        say "NXRAY_ENABLE_HTTPS=$([ "$HTTPS" = yes ] && echo true || echo false)"
        [ "$SFLOW" = yes ] && say "NXRAY_SFLOW_PORT=6343"
        say "NXRAY_LOG_LEVEL=INFO"
        say "NXRAY_ON_SWITCH=true"
        # The web page and the sFlow listener answer on this address only, not on every
        # address the switch has in the default VRF.
        say "NXRAY_LISTEN_ADDRESS=${ADDR%/*}"
    } >"$SETTINGS"
    chmod 600 "$SETTINGS"
    chown "$RUN_USER" "$SETTINGS" 2>/dev/null
    return 0
}

web_up() { ss -ltn 2>/dev/null | grep -qE '[:.](8080|8443) '; }
# shellcheck disable=SC2009 # pgrep is not known to be on every switch; ps is used throughout
app_running() { ps -eo args 2>/dev/null | grep -qE '[u]vicorn app\.main'; }

# NXray answers: its own health page says 200. nginx listens a moment before the app does (the
# page shows 502 until then), so listening alone is not enough.
web_ready() {
    command -v curl >/dev/null 2>&1 || {
        web_up; return
    }
    host=$(sed -n 's/^NXRAY_LISTEN_ADDRESS=//p' "$SETTINGS" 2>/dev/null | head -n 1)
    [ -n "$host" ] || host=127.0.0.1
    if grep -qx 'NXRAY_ENABLE_HTTPS=true' "$SETTINGS" 2>/dev/null; then url=https://$host:8443/healthz; else url=http://$host:8080/healthz; fi
    [ "$(curl -sk -m 5 -o /dev/null -w '%{http_code}' "$url" 2>/dev/null)" = 200 ]
}

wait_for_ready() {
    # The first start waits about a minute: the switch has little random data and Python
    # waits for it once.
    i=0
    while [ "$i" -lt "${1:-150}" ]; do
        web_ready && return 0
        sleep 1
        i=$((i + 1))
    done
    return 1
}

# The switch answers on this IPv4 address (a "/32 host LOCAL" line under it in the kernel's list).
address_is_up() {
    awk -v a="$1" '$1 == "|--" { cur = $2 } $1 == "/32" && $2 == "host" && $3 == "LOCAL" && cur == a { found = 1 } END { exit !found }' "$FIB_TRIE" 2>/dev/null
}

# Wait until the address NXray listens on exists. Started by the rule after a reload, NXray comes
# before the interface has its address; nginx then cannot listen and stays down. Waiting is bounded:
# after that NXray starts anyway and says in the log what is missing.
wait_for_address() {
    [ -n "$1" ] || return 0
    i=0
    while ! address_is_up "$1"; do
        if [ "$i" -ge "$ADDRESS_WAIT" ]; then
            echo "nxray: $1 is still not an address of this switch after ${ADDRESS_WAIT}s; starting anyway" >&2
            return 1
        fi
        [ "$i" -eq 0 ] && echo "nxray: waiting for $1 to be an address of this switch" >&2
        sleep 1
        i=$((i + 1))
    done
    return 0
}

unpack() {
    [ -x "$R/python/bin/python3" ] && return 0
    [ -f "$PKG" ] || {
        say "the package $PKG is missing"; return 1
    }
    if ! { mkdir -p "$R" && tar -xzf "$PKG" -C "$R"; }; then
        say "could not unpack $PKG into $R"
        return 1
    fi
}

start_python() {
    if app_running; then
        say "NXray is already running"; return 0
    fi
    unpack || return 1
    # An install made before NXray knew it runs on a switch: tell it, so its Settings page
    # checks for new versions and updates through this tool.
    if [ -f "$SETTINGS" ] && ! grep -q '^NXRAY_ON_SWITCH=' "$SETTINGS"; then say "NXRAY_ON_SWITCH=true" >>"$SETTINGS"; fi
    # Likewise an install made before NXray answered on its own address only: it listened on every
    # address. The address it was installed on is in the state file. A line that is there, even
    # an empty one, is left alone.
    if [ -f "$SETTINGS" ] && ! grep -q '^NXRAY_LISTEN_ADDRESS=' "$SETTINGS"; then
        listen=$(get address)
        [ -n "$listen" ] && say "NXRAY_LISTEN_ADDRESS=${listen%/*}" >>"$SETTINGS"
    fi
    mkdir -p "$DATA" "$ETC/nxray" "$ETC/nginx" /tmp/nginx
    cp "$R/nginx/etc/nginx.conf.template" "$ETC/nxray/nginx.conf.template"
    [ -f "$ETC/nginx/mime.types" ] || cp "$R/nginx/etc/mime.types" "$ETC/nginx/mime.types"
    chown -R "$RUN_USER" "$DATA" /tmp/nginx 2>/dev/null
    nohup setsid su -s /bin/sh "$RUN_USER" -c "sh $TOOL run >> $LOG 2>&1 < /dev/null" >/dev/null 2>&1 &
    if wait_for_ready "$START_WAIT"; then say "NXray is running"; else say "NXray is starting; see $LOG"; fi
}

stop_python() {
    # shellcheck disable=SC2009 # as in app_running
    pids() { ps -eo pid,args | grep -E '[u]vicorn app\.main|[n]ginx -p /tmp/nginx|[n]xray-switch\.sh run' | awk '{ print $1 }'; }
    for p in $(pids); do kill "$p" 2>/dev/null; done
    sleep 3
    for p in $(pids); do kill -9 "$p" 2>/dev/null; done
    say "NXray stopped"
}

# The program itself, in the foreground (start launches it as the run user). Same steps as the
# container's docker/entrypoint.sh: plain HTTP from the app, or built-in HTTPS with nginx in front.
run_foreground() {
    cd "$R" || exit 1
    while IFS='=' read -r k v; do
        case "$k" in '' | '#'*) continue ;; esac
        export "$k=$v"
    done <"$SETTINGS"
    export PYTHONPATH="$R/lib:$R" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
    PY=$R/python/bin/python3
    wait_for_address "${NXRAY_LISTEN_ADDRESS:-}"
    mode=$($PY -m app.tls) || exit 1
    if [ "$mode" != https ]; then
        exec $PY -m uvicorn app.main:app --host "${NXRAY_LISTEN_ADDRESS:-0.0.0.0}" --port 8080 --no-proxy-headers
    fi
    $PY -m uvicorn app.main:app --host 127.0.0.1 --port 8081 --proxy-headers --forwarded-allow-ips 127.0.0.1 &
    app_pid=$!
    N=$R/nginx
    "$N/lib/ld-linux-x86-64.so.2" --library-path "$N/lib" "$N/sbin/nginx" -p /tmp/nginx/ -c /tmp/nginx/nginx.conf -g "daemon off;" &
    nginx_pid=$!
    trap 'kill -TERM $app_pid $nginx_pid 2>/dev/null; wait; exit 0' TERM INT
    # Both must stay up: when one stops, stop the other, so "running" is never half true.
    while kill -0 $app_pid 2>/dev/null && kill -0 $nginx_pid 2>/dev/null; do sleep 1; done
    echo "nxray: the app or nginx stopped; stopping the other" >&2
    kill -TERM $app_pid $nginx_pid 2>/dev/null
    wait
    exit 1
}

# ---- start, stop, status ----------------------------------------------------------------------

do_start() {
    [ -f "$SETTINGS" ] || die "NXray is not installed here (no $SETTINGS)"
    start_python
}

do_stop() {
    stop_python
}

do_status() {
    load_config
    running=no
    app_running && running=yes
    rule=no
    cfg_has "^event manager applet $APPLET\$" && rule=yes
    saved=no
    nxos "show startup-config | include \"event manager applet $APPLET\"" | grep -q "applet $APPLET" && saved=yes
    page=no
    [ "$running" = yes ] && web_ready && page=yes
    nxvrf=$(cfg_value '^nxapi use-vrf \(.*\)$')
    [ -z "$nxvrf" ] && nxvrf=management
    echo "tool: $TOOL_VERSION"
    echo "installed: $(installed && echo yes || echo no)"
    echo "way: $(get way)"
    echo "version: $(get version)"
    echo "running: $running"
    echo "page answers: $page"
    echo "start-after-reload rule: $rule"
    echo "rule saved: $saved"
    echo "interface: $(get interface)"
    echo "address: $(get address)"
    echo "url: $(get url)"
    echo "nxapi vrf: $nxvrf"
    echo "package: $([ -f "$PKG" ] && echo present || echo missing)"
    echo "data: $DATA"
    [ "$running" = yes ] && [ "$page" = yes ] || return 1
    return 0
}

# ---- install ----------------------------------------------------------------------------------

do_install() {
    installed && die "NXray is already installed here; use update, or undo first"
    do_check || exit 1
    if [ -z "$HASH" ]; then
        [ -t 0 ] || die "give --password-hash (made with: python -m app.hashpw) or run this in a terminal (ssh -t)"
    fi
    mkdir -p "$HOME_DIR/backups"
    compute_plan
    print_plan
    say
    ask "Make these changes?" || {
        say "Nothing was changed."; exit 0
    }

    # 1. The package: everything that can fail without touching the switch comes first.
    if [ ! -f "$PKG" ] || [ -n "$PKG_FILE" ]; then
        get_package "$PKG.new" || exit 1
        check_package "$PKG.new" || {
            rm -f "$PKG.new"; exit 1
        }
        mv "$PKG.new" "$PKG"
    fi
    version=$(package_version "$PKG")
    [ -n "$version" ] || version=$VER

    # 2. The password hash (made by NXray's own Python, so the package is unpacked first).
    if [ -z "$HASH" ]; then
        unpack || exit 1
        HASH=$(PYTHONPATH="$R/lib:$R" "$R/python/bin/python3" -m app.hashpw | sed -n 's/^NXRAY_ADMIN_PASSWORD_HASH=//p')
        [ -n "$HASH" ] || die "no password hash was made"
    fi

    # 3. A copy of the running configuration, before any change.
    stamp=$(date +%Y%m%d-%H%M%S)
    backup=nxray-switch/backups/before-install-$stamp.cfg
    out=$(nxos "copy running-config bootflash:$backup")
    [ -f "$BOOT/$backup" ] || die "could not save a copy of the running configuration: $out"
    ok "saved a copy of the running configuration to bootflash:$backup"

    # 4. The tool itself, where the start rule and the page expect it.
    if [ "$(cd "$(dirname "$0")" && pwd)/$(basename "$0")" != "$TOOL" ]; then cp "$0" "$TOOL"; fi

    put way python
    put version "$version"
    put interface "$IFACE"
    put address "$ADDR"
    put backup "$backup"
    put nxapi_before "$NXAPI_BEFORE"
    put feature_nxapi_added "$P_FEATURE_NXAPI"
    put feature_vlan_added "$P_FEATURE_VLAN"
    put vlan_added "$P_VLAN"
    put iface_added "$P_IFACE"
    put addr_added "$P_ADDR"
    put noshut_added "$P_NOSHUT"
    put route_added "$P_ROUTE"
    put gateway "$GW"
    put nxapi_changed "$P_NXAPI"
    put applet_added "$P_APPLET"
    put url "$([ "$HTTPS" = yes ] && echo "https://${ADDR%/*}:8443" || echo "http://${ADDR%/*}:8080")"
    put installed "$(date +%Y-%m-%dT%H:%M:%S)"
    write_settings

    # 5. The switch's configuration.
    oldifs=$IFS
    IFS='
'
    # shellcheck disable=SC2046
    set -- $(config_lines)
    IFS=$oldifs
    if [ $# -gt 0 ]; then
        nxos_config "$@" || {
            say "the switch refused a line; nothing more is changed. Undo with: sh $TOOL undo"
            put "done" yes; exit 1
        }
    fi
    if [ "$P_APPLET" = yes ]; then
        nxos_config "event manager applet $APPLET" "event syslog pattern \"System ready\"" "$(applet_start_line)" \
            || {
                say "the switch refused the start rule. Undo with: sh $TOOL undo"
                put "done" yes; exit 1
            }
    fi
    put "done" yes
    sleep 3
    ok "the switch's configuration is changed"

    do_start
    echo
    if [ "$SAVE" = yes ] || { [ "$YES" != yes ] && ask "Save the switch configuration so this survives a reload? (copy running-config startup-config; it also saves any other unsaved change)"; }; then
        nxos "copy running-config startup-config" >/dev/null && ok "configuration saved"
    else
        info "not saved: a reload forgets the address and the start rule. Save with: copy running-config startup-config"
    fi
    say
    say "NXray is at $(get url). Sign in as $NX_USER, open Switch and set up the switch with the address"
    say "127.0.0.1, port 443 and an admin login. The first page can take a minute to appear."
}

# ---- undo -------------------------------------------------------------------------------------

do_undo() {
    [ -f "$STATE" ] || die "NXray was not installed with this tool (no $STATE)"
    load_config
    say "What undo will do:"
    say "    stop NXray"
    [ "$(get applet_added)" = yes ] && say "    remove the start rule: no event manager applet $APPLET"
    [ "$(get nxapi_changed)" = yes ] && say "    put NX-API back on the $(get nxapi_before) VRF: nxapi use-vrf $(get nxapi_before)"
    [ "$(get route_added)" = yes ] && say "    remove the default route: no ip route 0.0.0.0/0 $(get gateway)"
    if [ "$(get iface_added)" = yes ]; then
        say "    remove the interface: no interface $(get interface)"
    else
        [ "$(get addr_added)" = yes ] && say "    remove the address: interface $(get interface) / no ip address"
        [ "$(get noshut_added)" = yes ] && say "    shut the interface again: shutdown"
    fi
    [ "$(get vlan_added)" = yes ] && say "    remove the VLAN: no vlan $(vlan_number_of "$(get interface)")"
    [ "$(get feature_vlan_added)" = yes ] && say "    turn off feature interface-vlan (only if no other VLAN interface is left)"
    [ "$(get feature_nxapi_added)" = yes ] && say "    turn off feature nxapi"
    say "    delete NXray's files$([ "$DELDATA" = yes ] && echo ', including its data' || echo " (its data in $DATA stays)")"
    say
    ask "Undo these changes?" || {
        say "Nothing was changed."; exit 0
    }
    do_stop
    stamp=$(date +%Y%m%d-%H%M%S)
    nxos "copy running-config bootflash:nxray-switch/backups/before-undo-$stamp.cfg" >/dev/null
    ok "saved a copy of the running configuration to bootflash:nxray-switch/backups/before-undo-$stamp.cfg"
    set --
    [ "$(get applet_added)" = yes ] && set -- "$@" "no event manager applet $APPLET"
    [ "$(get nxapi_changed)" = yes ] && set -- "$@" "nxapi use-vrf $(get nxapi_before)"
    [ "$(get route_added)" = yes ] && set -- "$@" "no ip route 0.0.0.0/0 $(get gateway)"
    if [ "$(get iface_added)" = yes ]; then
        set -- "$@" "no interface $(get interface)"
    else
        { [ "$(get addr_added)" = yes ] || [ "$(get noshut_added)" = yes ]; } && set -- "$@" "interface $(get interface)"
        [ "$(get addr_added)" = yes ] && set -- "$@" "no ip address"
        [ "$(get noshut_added)" = yes ] && set -- "$@" "shutdown"
        { [ "$(get addr_added)" = yes ] || [ "$(get noshut_added)" = yes ]; } && set -- "$@" "exit"
    fi
    [ "$(get vlan_added)" = yes ] && set -- "$@" "no vlan $(vlan_number_of "$(get interface)")"
    if [ "$(get feature_vlan_added)" = yes ]; then
        mine=$(get interface)
        others=$(printf '%s\n' "$RUNCFG" | grep -E '^interface Vlan' | grep -vx "interface $mine")
        [ -z "$others" ] && set -- "$@" "no feature interface-vlan"
    fi
    [ "$(get feature_nxapi_added)" = yes ] && set -- "$@" "no feature nxapi"
    if [ $# -gt 0 ]; then nxos_config "$@" || say "the switch refused a line; the rest of the undo went on"; fi
    # Files last: the state file is how the next undo finds out what is left.
    rm -rf "$R" 2>/dev/null
    rm -f "$PKG" "$PKG.new" "$SETTINGS"
    [ "$DELDATA" = yes ] && rm -rf "$DATA"
    rm -f "$STATE"
    ok "NXray is removed"
    info "NXray's own account on the switch is not removed: delete it on the Switch page in NXray first, or with: no username <name>"
    info "the saved copies in $HOME_DIR/backups stay"
    if [ "$SAVE" = yes ]; then nxos "copy running-config startup-config" >/dev/null && ok "configuration saved"; else info "not saved: save with: copy running-config startup-config"; fi
}

vlan_number_of() { printf '%s\n' "$1" | sed -n 's/^Vlan\([0-9][0-9]*\)$/\1/p'; }

# ---- update -----------------------------------------------------------------------------------

do_update() {
    installed || die "NXray is not installed here"
    get_package "$PKG.new" || exit 1
    check_package "$PKG.new" || {
        rm -f "$PKG.new"; exit 1
    }
    new=$(package_version "$PKG.new")
    do_stop
    [ -f "$PKG" ] && mv "$PKG" "$HOME_DIR/package-previous.tgz"
    mv "$PKG.new" "$PKG"
    rm -rf "$R"
    # The tool itself comes with the package, which get_package found signed by the release build,
    # so it stays in step with it.
    if tar -xzOf "$PKG" tool/nxray-switch.sh >"$TOOL.new" 2>/dev/null && [ -s "$TOOL.new" ]; then mv "$TOOL.new" "$TOOL"; else rm -f "$TOOL.new"; fi
    start_python
    if web_ready; then
        put version "$new"
        rm -f "$HOME_DIR/package-previous.tgz"
        say "Updated to NXray $new."
    else
        say "The new version did not start; putting the old one back."
        do_stop
        rm -rf "$R"
        [ -f "$HOME_DIR/package-previous.tgz" ] && mv "$HOME_DIR/package-previous.tgz" "$PKG"
        start_python
        exit 1
    fi
}

# ---- Main -------------------------------------------------------------------------------------

case "$cmd" in
    help | -h | --help) usage ;;
    check) do_check ;;
    plan)
        do_check || exit 1
        compute_plan
        print_plan
        ;;
    install) do_install ;;
    undo) do_undo ;;
    start) do_start ;;
    stop) do_stop ;;
    restart)
        do_stop
        do_start
        ;;
    status) do_status ;;
    update) do_update ;;
    run) run_foreground ;;
    *) die "unknown command $cmd (see: sh nxray-switch.sh help)" ;;
esac
