"""The on-switch tool (``switch/nxray-switch.sh``), run with ``sh`` against a pretend switch.

The pretend switch is a folder of fake commands (``vsh``, ``ss``, ``ping``, ``df``, ``id``,
``su``, ``curl``) and a fake package whose "Python" only opens a pretend listening port. The
real thing was run on a Nexus switch; these tests keep the steps and the lines it sends in order.
"""

# ruff: noqa: E501
from __future__ import annotations

import io
import os
import shutil
import subprocess
import tarfile
import textwrap
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "switch" / "nxray-switch.sh"

pytestmark = pytest.mark.skipif(shutil.which("sh") is None, reason="needs a POSIX shell")

PRODUCTION = """\
feature bash-shell
feature nxapi
feature interface-vlan
ip route 0.0.0.0/0 10.0.0.254
nxapi use-vrf management
interface Vlan1
  no shutdown
  ip address 10.0.0.2/24
"""

FACTORY = """\
feature bash-shell
interface mgmt0
  ip address 192.0.2.10/24
"""

FAKES = {
    "vsh": """\
        #!/bin/sh
        cmds=$2
        case "$cmds" in
        "show running-config") cat "$FAKE/running-config" ;;
        "show vlan id "*)
            n=${cmds#show vlan id }
            if grep -qx "$n" "$FAKE/vlans"; then echo "$n VLAN$n active"; else echo "VLAN $n not found in current VLAN database"; fi ;;
        "copy running-config bootflash:"*)
            cp "$FAKE/running-config" "$NXRAY_BOOTFLASH/${cmds#copy running-config bootflash:}"; echo "Copy complete" ;;
        "copy running-config startup-config") touch "$FAKE/saved"; echo "Copy complete" ;;
        "show startup-config"*) cat "$FAKE/startup-config" 2>/dev/null ;;
        "configure terminal"*)
            case "$cmds" in *"$FAKE_REFUSE"*) if [ -n "$FAKE_REFUSE" ]; then echo "% Invalid command at '^' marker."; exit 0; fi ;; esac
            echo "$cmds" >> "$FAKE/config.log" ;;
        *) echo "unexpected: $cmds" >&2; exit 1 ;;
        esac
        """,
    "ss": """\
        #!/bin/sh
        case "$*" in *-ltn*) [ -f "$FAKE/listening" ] && echo "LISTEN 0 128 *:8080 *:*" ;; esac
        exit 0
        """,
    "ping": """\
        #!/bin/sh
        [ -f "$FAKE/ping-answers" ]
        """,
    "df": """\
        #!/bin/sh
        printf 'Filesystem 1024-blocks Used Available Capacity Mounted\\nx 9000000 1 %s 1%% /\\n' "${FAKE_FREE_KB:-9000000}"
        """,
    "id": "#!/bin/sh\necho 0\n",
    "su": '#!/bin/sh\nexec sh -c "$5"\n',
    "curl": """\
        #!/bin/sh
        # curl -fsSL -m N -o FILE URL   or   curl -fsSL -m N URL
        out=
        while [ $# -gt 0 ]; do
            case "$1" in -o) out=$2; shift 2 ;; -*) shift; case "$1" in [0-9]*) shift ;; esac ;; *) url=$1; shift ;; esac
        done
        case "$url" in
        *healthz*) if [ -f "$FAKE/listening" ]; then printf 200; else printf 000; exit 7; fi ;;
        *api*) echo '{"tag_name": "v9.9.9"}' ;;
        *) f="$FAKE/web/${url##*/}"; [ -f "$f" ] || exit 22; if [ -n "$out" ]; then cp "$f" "$out"; else cat "$f"; fi ;;
        esac
        """,
}

# What the pretend package's "Python" does: answer the three questions the tool asks it.
FAKE_PYTHON = """\
#!/bin/sh
grep -q "^# BROKEN" "$0" && exit 1
case "$*" in
*app.tls*) echo http ;;
*app.hashpw*) echo; echo "NXRAY_ADMIN_PASSWORD_HASH=made-hash" ;;
*uvicorn*)
    touch "$FAKE/listening"
    trap 'rm -f "$FAKE/listening"; exit 0' TERM INT
    while :; do sleep 1; done ;;
esac
"""


def make_package(path: Path, version: str, *, broken: bool = False) -> Path:
    """A package the tool accepts: the files it looks for and a fake Python."""
    files = {
        "python/bin/python3": (FAKE_PYTHON + ("# BROKEN\n" if broken else ""), 0o755),
        "app/__init__.py": ("", 0o644),
        "nginx/etc/nginx.conf.template": ("", 0o644),
        "nginx/etc/mime.types": ("", 0o644),
        "VERSION": (version + "\n", 0o644),
        "tool/nxray-switch.sh": (SCRIPT.read_text() + f"\n# packaged with {version}\n", 0o755),
    }
    with tarfile.open(path, "w:gz") as tar:
        for name, (content, mode) in files.items():
            data = content.encode()
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = mode
            tar.addfile(info, io.BytesIO(data))
    return path


class Switch:
    """A pretend switch in a temporary folder, and a way to run the tool against it."""

    def __init__(self, root: Path, running_config: str) -> None:
        self.root = root
        self.fake = root / "fake"
        self.bin = root / "bin"
        self.boot = root / "bootflash"
        self.vol = root / "volatile"
        for folder in (self.fake, self.bin, self.boot, self.vol, self.fake / "web"):
            folder.mkdir(parents=True)
        for name, body in FAKES.items():
            tool = self.bin / name
            tool.write_text(textwrap.dedent(body))
            tool.chmod(0o755)
        (self.fake / "running-config").write_text(running_config)
        (self.fake / "vlans").write_text("1\n")
        self.home = self.boot / "nxray-switch"

    def run(
        self, *args: str, extra_env: dict[str, str] | None = None
    ) -> subprocess.CompletedProcess[str]:
        env = {
            **os.environ,
            "PATH": f"{self.bin}:{os.environ['PATH']}",
            "FAKE": str(self.fake),
            "NXRAY_BOOTFLASH": str(self.boot),
            "NXRAY_VOLATILE": str(self.vol),
            "NXRAY_ETC": str(self.root / "etc"),
            "NXRAY_RELEASE_BASE": "https://example.invalid/releases",
            "NXRAY_API_LATEST": "https://api.example.invalid/latest",
            "NXRAY_START_WAIT": "10",
            **(extra_env or {}),
        }
        return subprocess.run(
            ["sh", str(SCRIPT), *args],
            env=env,
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            timeout=120,
            check=False,
        )

    @property
    def config_log(self) -> list[str]:
        log = self.fake / "config.log"
        return log.read_text().splitlines() if log.exists() else []

    def state(self) -> dict[str, str]:
        text = (self.home / "state").read_text()
        return dict(line.split("=", 1) for line in text.splitlines() if "=" in line)

    def stop(self) -> None:
        self.run("stop")


@pytest.fixture
def production(tmp_path: Path) -> Switch:
    return Switch(tmp_path, PRODUCTION)


@pytest.fixture
def factory(tmp_path: Path) -> Switch:
    return Switch(tmp_path, FACTORY)


ARGS = ("--interface", "Vlan250", "--address", "10.0.250.1/24", "--http")


def test_check_passes_on_a_switch_with_a_default_route(production: Switch) -> None:
    result = production.run("check", *ARGS)
    assert result.returncode == 0, result.stdout
    assert "Nothing is in the way." in result.stdout
    assert "a default route exists" not in result.stdout  # no --gateway was given
    assert "NX-API answers in the management VRF now" in result.stdout


def test_check_names_each_problem(factory: Switch) -> None:
    result = factory.run("check", "--interface", "Ethernet1/1", "--address", "10.0.0.300/24")
    assert result.returncode == 1
    out = result.stdout
    assert "must be a VLAN interface" in out
    assert "not an address with a prefix length" in out
    assert "no default route: give --gateway" in out
    assert "feature nxapi is off: install turns it on" in out


def test_check_refuses_an_address_already_answering(production: Switch) -> None:
    (production.fake / "ping-answers").touch()
    result = production.run("check", *ARGS)
    assert result.returncode == 1
    assert "answers a ping" in result.stdout


def test_check_refuses_to_replace_an_address(production: Switch) -> None:
    result = production.run("check", "--interface", "Vlan1", "--address", "10.0.0.50/24")
    assert result.returncode == 1
    assert "already has the address 10.0.0.2/24" in result.stdout


def test_check_wants_space(production: Switch) -> None:
    result = production.run("check", *ARGS, extra_env={"FAKE_FREE_KB": "1000"})
    assert result.returncode == 1
    assert "bootflash has 0 MB free; 300 MB are needed" in result.stdout


def test_plan_lists_every_change_and_makes_none(factory: Switch) -> None:
    result = factory.run("plan", *ARGS, "--gateway", "10.0.250.254")
    assert result.returncode == 0, result.stdout
    for line in (
        "feature nxapi",
        "feature interface-vlan",
        "vlan 250",
        "interface Vlan250",
        "ip address 10.0.250.1/24",
        "no shutdown",
        "ip route 0.0.0.0/0 10.0.250.254",
        "nxapi use-vrf default",
        "event manager applet NXRAY-START-BOOT",
        'event syslog pattern "System ready"',
        "action 1.0 cli run bash sudo sh " + str(factory.home / "nxray-switch.sh") + " start",
    ):
        assert line in result.stdout, line
    assert factory.config_log == []
    assert not factory.home.exists()


def test_plan_has_only_the_start_rule_when_the_rest_is_set(tmp_path: Path) -> None:
    config = PRODUCTION.replace("management", "default") + (
        "interface Vlan250\n  no shutdown\n  ip address 10.0.250.1/24\n"
    )
    switch = Switch(tmp_path, config)
    (switch.fake / "vlans").write_text("1\n250\n")
    result = switch.run("plan", *ARGS)
    assert result.returncode == 0, result.stdout
    assert "no address, route or NX-API change" in result.stdout
    assert "event manager applet NXRAY-START-BOOT" in result.stdout


def test_check_refuses_a_start_rule_that_is_not_its_own(tmp_path: Path) -> None:
    switch = Switch(tmp_path, PRODUCTION + "event manager applet NXRAY-START-BOOT\n")
    result = switch.run("check", *ARGS)
    assert result.returncode == 1
    assert "an EEM rule NXRAY-START-BOOT already exists" in result.stdout


def test_install_without_a_yes_or_a_terminal_changes_nothing(production: Switch) -> None:
    make_package(production.root / "p.tgz", "1.2.3")
    result = production.run(
        "install", *ARGS, "--package", str(production.root / "p.tgz"), "--password-hash", "h"
    )
    assert result.returncode != 0
    assert "needs a yes" in result.stderr
    assert production.config_log == [] and not (production.home / "state").exists()


def test_install_and_undo_put_the_switch_back(production: Switch) -> None:
    package = make_package(production.root / "p.tgz", "1.2.3")
    result = production.run(
        "install", *ARGS, "--package", str(package), "--password-hash", "h$ash", "--yes", "--save"
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "saved a copy of the running configuration" in result.stdout
    assert "NXray is running" in result.stdout
    assert (production.fake / "saved").exists()
    backups = list((production.home / "backups").glob("before-install-*.cfg"))
    assert len(backups) == 1 and backups[0].read_text() == PRODUCTION
    first, second = production.config_log
    assert first == (
        "configure terminal ; vlan 250 ; exit ; interface Vlan250 ; ip address 10.0.250.1/24"
        " ; no shutdown ; exit ; nxapi use-vrf default"
    )
    assert second.startswith(
        "configure terminal ; event manager applet NXRAY-START-BOOT ; event syslog"
    )
    settings = (production.home / "settings").read_text()
    assert "NXRAY_ADMIN_PASSWORD_HASH=h$ash\n" in settings
    assert "NXRAY_ENABLE_HTTPS=false" in settings
    assert oct((production.home / "settings").stat().st_mode & 0o777) == "0o600"
    state = production.state()
    assert state["nxapi_before"] == "management" and state["vlan_added"] == "yes"
    assert state["url"] == "http://10.0.250.1:8080" and state["version"] == "1.2.3"

    status = production.run("status")
    assert "running: yes" in status.stdout and "version: 1.2.3" in status.stdout

    production.run("stop")
    assert not (production.fake / "listening").exists()
    production.run("start")
    assert (production.fake / "listening").exists()

    (production.fake / "config.log").unlink()
    undone = production.run("undo", "--yes")
    assert undone.returncode == 0, undone.stdout + undone.stderr
    assert production.config_log == [
        "configure terminal ; no event manager applet NXRAY-START-BOOT ; nxapi use-vrf management"
        " ; no interface Vlan250 ; no vlan 250"
    ]
    assert not (production.fake / "listening").exists()
    assert not (production.home / "state").exists()
    assert not (production.home / "package.tgz").exists()
    assert (production.home / "data").is_dir()  # data stays unless --delete-data
    assert list((production.home / "backups").glob("before-undo-*.cfg"))


def test_a_refused_line_stops_the_install_and_undo_still_works(production: Switch) -> None:
    package = make_package(production.root / "p.tgz", "1.2.3")
    result = production.run(
        "install", *ARGS, "--package", str(package), "--password-hash", "h", "--yes",
        extra_env={"FAKE_REFUSE": "no shutdown"},
    )  # fmt: skip
    assert result.returncode == 1
    assert "the switch refused a line" in result.stdout
    assert production.state()["done"] == "yes"
    assert "NXray is running" not in result.stdout


def test_install_asks_the_package_for_a_password_hash(production: Switch) -> None:
    # No --password-hash and no terminal: refused before anything changes.
    package = make_package(production.root / "p.tgz", "1.2.3")
    result = production.run("install", *ARGS, "--package", str(package), "--yes")
    assert result.returncode != 0 and "--password-hash" in result.stderr
    assert not (production.home / "state").exists()


def test_install_downloads_the_package_and_checks_it(production: Switch) -> None:
    import hashlib

    package = make_package(production.fake / "web" / "nxray-switch.tgz", "4.5.6")
    digest = hashlib.sha256(package.read_bytes()).hexdigest()
    (production.fake / "web" / "nxray-switch.tgz.sha256").write_text(
        f"{digest}  nxray-switch.tgz\n"
    )
    result = production.run("install", *ARGS, "--password-hash", "h", "--yes")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Downloading NXray 9.9.9" in result.stdout and "checksum matches" in result.stdout
    assert production.state()["version"] == "4.5.6"
    production.stop()


def test_a_download_that_does_not_match_is_not_installed(production: Switch) -> None:
    make_package(production.fake / "web" / "nxray-switch.tgz", "4.5.6")
    (production.fake / "web" / "nxray-switch.tgz.sha256").write_text("0" * 64 + "  x\n")
    result = production.run("install", *ARGS, "--password-hash", "h", "--yes")
    assert result.returncode == 1
    assert "does not match its checksum" in result.stdout
    assert not (production.home / "state").exists() and production.config_log == []


def test_update_swaps_the_package_and_keeps_the_data(production: Switch) -> None:
    old = make_package(production.root / "old.tgz", "1.0.0")
    production.run("install", *ARGS, "--package", str(old), "--password-hash", "h", "--yes")
    (production.home / "data").mkdir(exist_ok=True)
    (production.home / "data" / "nxray.db").write_text("mine")
    new = make_package(production.root / "new.tgz", "2.0.0")
    result = production.run("update", "--package", str(new))
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Updated to NXray 2.0.0." in result.stdout
    assert production.state()["version"] == "2.0.0"
    assert (production.home / "data" / "nxray.db").read_text() == "mine"
    assert "packaged with 2.0.0" in (production.home / "nxray-switch.sh").read_text()
    assert not (production.home / "package-previous.tgz").exists()
    production.stop()


def test_a_new_version_that_does_not_start_is_rolled_back(production: Switch) -> None:
    old = make_package(production.root / "old.tgz", "1.0.0")
    production.run("install", *ARGS, "--package", str(old), "--password-hash", "h", "--yes")
    bad = make_package(production.root / "bad.tgz", "2.0.0", broken=True)
    result = production.run("update", "--package", str(bad), extra_env={"NXRAY_START_WAIT": "3"})
    assert result.returncode == 1
    assert "did not start; putting the old one back" in result.stdout
    assert production.state()["version"] == "1.0.0"
    assert (production.fake / "listening").exists()  # the old one runs again
    production.stop()


def test_install_tells_nxray_it_runs_on_a_switch(production: Switch) -> None:
    package = make_package(production.root / "p.tgz", "1.2.3")
    production.run("install", *ARGS, "--package", str(package), "--password-hash", "h", "--yes")
    assert "NXRAY_ON_SWITCH=true\n" in (production.home / "settings").read_text()
    production.stop()


def test_start_adds_that_to_settings_made_before_it_existed(production: Switch) -> None:
    package = make_package(production.root / "p.tgz", "1.2.3")
    production.run("install", *ARGS, "--package", str(package), "--password-hash", "h", "--yes")
    production.stop()
    settings = production.home / "settings"
    settings.write_text(settings.read_text().replace("NXRAY_ON_SWITCH=true\n", ""))
    result = production.run("start")
    assert result.returncode == 0, result.stdout + result.stderr
    assert settings.read_text().count("NXRAY_ON_SWITCH=true") == 1
    production.run("start")
    assert settings.read_text().count("NXRAY_ON_SWITCH=true") == 1, "once, not on every start"
    production.stop()


def test_a_file_that_is_not_a_package_is_refused(production: Switch) -> None:
    junk = production.root / "junk.tgz"
    junk.write_bytes(b"not a package")
    result = production.run(
        "install", *ARGS, "--package", str(junk), "--password-hash", "h", "--yes"
    )
    assert result.returncode == 1 and "is not an NXray package" in result.stdout
    assert production.config_log == []
