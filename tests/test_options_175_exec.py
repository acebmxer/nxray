"""The exec commands of issue #175 (options NXray did not send for commands it already has):
the copy, install, ping, traceroute, rollback and clear commands the Commands page now builds
with every option the switch lists, or leaves out with the reason.

The command list was read on the switch (cisco-25gb, NX-OS 9.3(16)); nothing here was tried
there."""

from __future__ import annotations

import gzip

import pytest

from app import action_commands
from app.show_commands import ACTIONS, DATA_FILES, step

# Issue #175, exec commands: the command's fixed words and the options the issue says were not
# sent. ``show`` commands of the issue are in the show list whole (every form of it).
EXEC_OPTIONS = {
    "clear counters interface": ("snmp",),
    "clear ip igmp": (
        "all",
        "bridge-domain",
        "event-history",
        "mac-oifs",
        "proxy",
        "querier",
        "report-policy",
    ),
    "clear mac address-table": ("local", "multicast-entries", "not-notified", "peer-ip"),
    "copy": (
        "compact",
        "echo-commands",
        "ignore-certificate",
        "recursive",
        "scheduled-config",
        "source-interface",
        "use-kstack",
        "use-tls1.0",
    ),
    "copy running-config": ("source-interface", "use-kstack", "vdc-all"),
    "copy running-config startup-config": ("vdc-all",),
    "core": ("backtrace",),
    "install all nxos": (
        "bios",
        "bios-force",
        "compact",
        "epld",
        "kickstart",
        "no-reload",
        "no-save",
        "override",
        "package",
        "serial",
        "system",
    ),
    "ping": ("df-bit",),
    "rollback running-config checkpoint": (
        "atomic",
        "best-effort",
        "stop-at-first-failure",
        "verbose",
    ),
    "ssh": ("source-ip",),
    "telnet": ("source",),
    "traceroute": ("source-interface",),
}

# Not built, with the reason (also written in the CHANGELOG).
LEFT_OUT = {
    "slot <n> quoted": "its last value is a command line for the module to run",
}


def _forms() -> list[list[str]]:
    forms = []
    for files in DATA_FILES.values():
        for path in files:
            with gzip.open(path, "rt", encoding="utf-8") as handle:
                forms += [line.lower().split() for line in handle if line.strip()]
    return forms


FORMS = _forms()


def _has(command: str, option: str) -> bool:
    words = command.split()
    return any(
        form[: len(words)] == words and option in form[len(words) :]
        for form in FORMS
    )


@pytest.mark.parametrize(
    ("command", "option"),
    [(c, o) for c, options in EXEC_OPTIONS.items() for o in options],
)
def test_every_exec_option_of_the_issue_is_a_form_of_the_commands_page(
    command: str, option: str
) -> None:
    assert _has(command, option), (command, option)


def test_the_issue_names_44_exec_options() -> None:
    assert sum(len(options) for options in EXEC_OPTIONS.values()) == 44


def test_a_command_line_for_a_module_is_not_built() -> None:
    assert not any(form[:1] == ["slot"] for form in FORMS)
    assert LEFT_OUT


@pytest.mark.parametrize(
    "line",
    [
        "copy bootflash:a bootflash:b compact ignore-certificate source-interface mgmt0",
        "copy running-config bootflash:a vrf management vdc-all use-kstack",
        "copy running-config startup-config vdc-all",
        "core 1 backtrace",
        "clear counters interface Ethernet1/1 snmp",
        "clear mac address-table dynamic address 0011.2233.4455 multicast-entries not-notified",
        "ping 10.1.1.1 source-interface mgmt0 count 5 packet-size 64 vrf management df-bit",
        "traceroute 10.1.1.1 source-interface Vlan1",
        "rollback running-config checkpoint nxray-1 atomic verbose",
    ],
)
def test_an_option_line_is_built_by_the_page(line: str) -> None:
    reached = step(tuple(line.split()), ACTIONS)
    assert reached is not None
    assert reached.complete, line


def test_a_copy_onto_the_running_configuration_is_marked_and_every_copy_says_it_replaces() -> None:
    onto = ("copy", "bootflash:a", "running-config")
    assert action_commands.changes_configuration(onto)
    assert action_commands.CHANGES_RUNNING in action_commands.warnings(onto)
    assert not action_commands.changes_configuration(("copy", "running-config", "bootflash:a"))
    assert action_commands.COPY_REPLACES in action_commands.warnings(
        ("copy", "running-config", "bootflash:a")
    )
    assert action_commands.COPY_REPLACES not in action_commands.warnings(("clear", "arp"))


def test_ping_and_traceroute_get_the_long_wait_and_an_install_is_a_restart() -> None:
    long = action_commands.LONG_TIMEOUT
    assert action_commands.timeout(("ping", "10.1.1.1", "df-bit")) == long
    assert action_commands.timeout(("traceroute", "10.1.1.1")) == long
    assert action_commands.restarts(("install", "all", "nxos", "bootflash:n.bin", "no-reload"))
