"""NXray on the switch: reading and driving an install of NXray that runs on the switch itself.

The install is made by ``switch/nxray-switch.sh`` (see docs/install-on-switch.md). This
module reads what that tool says (``status``) and runs its few actions over SSH with the
stored admin login: start, stop, restart, update and remove. Every command is built here
from a fixed menu and a checked version, never from free text.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from app.switch_jobs import Job
from app.switch_ssh import Session, SshCommandError

TOOL = "/bootflash/nxray-switch/nxray-switch.sh"
# The settings the install tool starts NXray with, one NAME=value per line (the file is owned by
# the user NXray runs as, in a folder only root writes to, so it can be changed in place only).
SETTINGS_FILE = Path("/bootflash/nxray-switch/settings")
STATUS_TIMEOUT = 60.0
# The first start waits about a minute for the switch's random data, and an update downloads
# 65 MB, so the actions get a generous time.
ACTION_TIMEOUT = 600.0

ACTIONS = ("start", "stop", "restart", "update", "remove")
_TOOL_WORD = {
    "start": "start",
    "stop": "stop",
    "restart": "restart",
    "update": "update",
    "remove": "undo --yes",
}
ACTION_WORDS = {
    "start": "Start",
    "stop": "Stop",
    "restart": "Restart",
    "update": "Update",
    "remove": "Remove",
}
# What the tool prints when an action went through.
_DONE = {
    "start": ("NXray is running", "NXray is already running"),
    "stop": ("NXray stopped",),
    "restart": ("NXray is running", "NXray is already running"),
    "update": ("Updated to NXray",),
    "remove": ("NXray is removed",),
}
_VERSION_RE = re.compile(r"\d+\.\d+\.\d+(-beta\.\d+)?")


@dataclass(frozen=True)
class OnSwitch:
    """What the tool says about NXray on this switch (``nxray-switch.sh status``)."""

    installed: bool
    way: str = ""
    version: str = ""
    running: bool = False
    rule: bool = False  # the EEM rule that starts NXray after a reload
    rule_saved: bool = False  # ... and it is in the startup configuration
    interface: str = ""
    address: str = ""
    url: str = ""
    nxapi_vrf: str = ""
    package: bool = False

    @property
    def way_words(self) -> str:
        return {"python": "Python on the switch"}.get(self.way, self.way or "-")


def status_command() -> str:
    return f"run bash sudo sh {TOOL} status"


def action_command(action: str, version: str = "") -> str:
    """The command for one action. Raises ValueError for an unknown action or a version that
    is not a version number."""
    if action not in ACTIONS:
        raise ValueError(f"unknown action {action!r}")
    command = f"run bash sudo sh {TOOL} {_TOOL_WORD[action]}"
    if action == "update" and version:
        if not _VERSION_RE.fullmatch(version):
            raise ValueError(f"{version!r} is not a version such as 0.4.0 or 0.5.0-beta.1")
        command += f" --version {version}"
    return command


def local_update_command(version: str) -> list[str]:
    """The command an NXray that runs on the switch itself uses to update itself, run as root
    with no password prompt. Raises ValueError for a version that is not a version number."""
    if not _VERSION_RE.fullmatch(version):
        raise ValueError(f"{version!r} is not a version such as 0.4.0 or 0.5.0-beta.1")
    return ["sudo", "-n", "sh", TOOL, "update", "--version", version]


def save_sflow_port(port: int, path: Path = SETTINGS_FILE) -> str | None:
    """Keep ``NXRAY_SFLOW_PORT=port`` in the settings file, so the collector the Traffic page
    started comes back after a restart. A line already there is replaced, otherwise one is added
    at the end. None when it is saved, else why it could not be."""
    line = f"NXRAY_SFLOW_PORT={port}"
    try:
        text = path.read_text()
        if any(old.startswith("NXRAY_SFLOW_PORT=") for old in text.splitlines()):
            kept = [old for old in text.splitlines() if not old.startswith("NXRAY_SFLOW_PORT=")]
            path.write_text("\n".join([*kept, line]) + "\n")
        else:
            with path.open("a") as out:
                out.write(("" if not text or text.endswith("\n") else "\n") + line + "\n")
    except OSError as exc:
        return exc.strerror or str(exc)
    return None


def parse_status(printed: str) -> OnSwitch | None:
    """The status lines (``key: value``) as a result, an install that is not there as
    ``OnSwitch(installed=False)``, or None when the tool is not on the switch at all."""
    values: dict[str, str] = {}
    for line in printed.splitlines():
        key, sep, value = line.partition(": ")
        if sep and key in _KEYS:
            values[key] = value.strip()
    if "installed" not in values:
        return None
    if values["installed"] != "yes":
        return OnSwitch(installed=False)
    return OnSwitch(
        installed=True,
        way=values.get("way", ""),
        version=values.get("version", ""),
        running=values.get("running") == "yes",
        rule=values.get("start-after-reload rule") == "yes",
        rule_saved=values.get("rule saved") == "yes",
        interface=values.get("interface", ""),
        address=values.get("address", ""),
        url=values.get("url", ""),
        nxapi_vrf=values.get("nxapi vrf", ""),
        package=values.get("package") == "present",
    )


_KEYS = {
    "tool",
    "installed",
    "way",
    "version",
    "running",
    "start-after-reload rule",
    "rule saved",
    "interface",
    "address",
    "url",
    "nxapi vrf",
    "package",
    "data",
}


def _collect(stream: object) -> str:
    return b"".join(stream).decode("utf-8", errors="replace")  # type: ignore[call-overload]


def read_on_switch(session: Callable[[], Session]) -> OnSwitch | None:
    """Ask the switch. ``OnSwitch(installed=False)`` when the tool is there and NXray is not,
    None when the tool is not on the switch (nothing was installed with it)."""
    ssh = session()
    try:
        try:
            printed = _collect(ssh.stream(status_command(), STATUS_TIMEOUT))
        except SshCommandError as exc:
            printed = str(exc)
    finally:
        ssh.close()
    return parse_status(printed)


def action_work(
    session: Callable[[], Session], action: str, version: str = ""
) -> Callable[[Job], str]:
    """The job that runs one action and checks that the tool said it went through."""
    command = action_command(action, version)

    def work(job: Job) -> str:
        job.progress = {
            "start": "The first start can take a minute or two.",
            "restart": "The first start can take a minute or two.",
            "update": "The switch downloads the new version, then NXray restarts.",
        }.get(action, "")
        ssh = session()
        try:
            printed = _collect(ssh.stream(command, ACTION_TIMEOUT))
        finally:
            ssh.close()
        job.output = printed.strip()
        if not any(done in printed for done in _DONE[action]):
            lines = [line for line in printed.splitlines() if line.strip()]
            raise ValueError(lines[-1].strip() if lines else "the switch printed nothing")
        return {
            "start": "NXray is running.",
            "stop": "NXray is stopped.",
            "restart": "NXray is running again.",
            "update": next(
                (line.strip() for line in printed.splitlines() if "Updated to NXray" in line),
                "NXray is updated.",
            ),
            "remove": "NXray is removed from the switch.",
        }[action]

    return work
