"""app/switch_local.py: the switch's own command line and files, for an NXray on the switch.

``vsh`` is replaced by a small program that behaves like the one on the switch as far as
NXray uses it: no prompt when its input is a pipe, a ``% ...``/``Syntax error`` line for a
line it refuses, ``configure terminal`` holding for the lines after it, and the same
question-and-answer for ``crypto ca authenticate``.
"""

from __future__ import annotations

import io
import re
import stat
import sys
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import switch_local
from app.config import Settings
from app.switch_local import (
    LocalSession,
    LocalShell,
    is_this_switch,
    open_local_session,
    open_local_shell,
)
from app.switch_ssh import (
    TERMINAL_WIDTH,
    SshCommandError,
    SshUnreachable,
    authenticate_ca,
    reload_switch,
    run_commands,
    run_config,
)
from tests.conftest import with_settings

FAKE_VSH = f"""#!{sys.executable}
import sys, time

if len(sys.argv) > 1 and sys.argv[1] == "-c":
    command = sys.argv[2]
    if command == "show clock":
        print("07:36:11.335 UTC Sun Dec 06 2026")
    elif command == "silent failure":
        sys.exit(16)
    elif command == "refused":
        print("Syntax error while parsing 'refused'")
        sys.exit(16)
    elif command == "big":
        sys.stdout.write("x" * 700000)
    elif command == "hang":
        time.sleep(30)
    elif command == "environment":
        import os
        print(",".join(sorted(os.environ)))
    else:
        print("ran: " + command)
    sys.exit(0)

# The terminal's line discipline echoes what is typed, as it does for the real vsh.
sys.stdout.reconfigure(line_buffering=True)
print("Cisco Nexus Operating System (NX-OS) Software")
mode = "exec"


def prompt():
    sys.stdout.write("cisco-25gb# " if mode == "exec" else "cisco-25gb(config)# ")
    sys.stdout.flush()


prompt()
for raw in sys.stdin:
    line = raw.rstrip("\\n")
    if line == "configure terminal":
        mode = "config"
        print("Enter configuration commands, one per line. End with CNTL/Z.")
    elif line == "end":
        mode = "exec"
    elif line == "show mode":
        print(mode)
    elif line == "show width":
        import fcntl, struct, termios
        rows, columns = struct.unpack("HHHH", fcntl.ioctl(0, termios.TIOCGWINSZ, bytes(8)))[:2]
        print(columns)
    elif line == "reload":
        sys.exit(0)
    elif line == "slow":
        time.sleep(30)
    elif line.startswith("bogus"):
        print("% Invalid command at '^' marker.")
    elif line.startswith("crypto ca authenticate"):
        print("input (cut & paste) CA certificate (chain) in PEM format;")
        print("end the input with a line containing only END OF INPUT :")
        pasted = []
        for pem in sys.stdin:
            if pem.rstrip("\\n") == "END OF INPUT":
                break
            pasted.append(pem)
        print("Fingerprint(s): SHA1 Fingerprint=AA:BB:CC")
        print()
        sys.stdout.write("Do you accept this certificate? [yes/no]:")
        sys.stdout.flush()
        answer = sys.stdin.readline().strip()
        print("accepted " + str(len(pasted)) + " lines" if answer == "yes" else "declined")
    elif line.startswith("show "):
        print("output of " + line)
    prompt()
"""


@pytest.fixture
def vsh(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "vsh"
    path.write_text(FAKE_VSH)
    path.chmod(path.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setattr(switch_local, "VSH", str(path))
    return path


@pytest.fixture
def bootflash(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "bootflash"
    path.mkdir()
    monkeypatch.setattr(switch_local, "BOOTFLASH", path)
    return path


def _login(**extra: object) -> dict:
    return {
        "host": "127.0.0.1",
        "port": 22,
        "username": "admin",
        "password": "not-used-here",
        "timeout": 10.0,
        **extra,
    }


# ---- which address is this switch -------------------------------------------------------

FIB_TRIE = """Main:
  +-- 0.0.0.0/1 2 0 2
     +-- 10.100.1.0/24 2 0 2
        |-- 10.100.1.0
           /32 link BROADCAST
           /24 link UNICAST
        +-- 10.100.1.252/30 2 0 1
           |-- 10.100.1.252
              /32 host LOCAL
           |-- 10.100.1.254
              /32 link UNICAST
     +-- 127.0.0.0/15 3 0 4
        |-- 127.0.0.0
           /32 link BROADCAST
           /16 host LOCAL
        |-- 127.0.0.1
           /32 host LOCAL
"""


@pytest.fixture
def fib_trie(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "fib_trie"
    path.write_text(FIB_TRIE)
    monkeypatch.setattr(switch_local, "FIB_TRIE", path)
    return path


def test_the_switchs_own_addresses_are_this_switch(fib_trie: Path) -> None:
    assert is_this_switch("127.0.0.1")
    assert is_this_switch("localhost")
    assert is_this_switch("10.100.1.252")


def test_another_address_is_not_this_switch(fib_trie: Path) -> None:
    # 10.100.1.254 is the gateway (a route, not an address of this machine); .253 is the
    # management port, which lives in another VRF.
    assert not is_this_switch("10.100.1.254")
    assert not is_this_switch("10.100.1.253")
    assert not is_this_switch("192.0.2.7")


def test_a_name_that_does_not_resolve_is_not_this_switch(fib_trie: Path) -> None:
    assert not is_this_switch("no-such-switch.invalid")


def test_without_a_routing_table_only_loopback_is_this_switch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(switch_local, "FIB_TRIE", tmp_path / "missing")
    assert is_this_switch("127.0.0.1")
    assert not is_this_switch("10.100.1.252")


# ---- the command line ---------------------------------------------------------------------


def test_configuration_lines_run_in_one_session_and_come_back(vsh: Path) -> None:
    printed = run_config(
        **_login(),
        lines=["role name nxray-ports", "rule 1 permit read"],
        then=("show mode", "show user-account nxray"),
        opener=open_local_shell,
    )
    # `end` was typed before the fixed commands, so they ran outside configuration mode.
    assert printed == ["exec", "output of show user-account nxray"]


def test_lines_are_typed_after_configure_terminal(vsh: Path) -> None:
    shell = LocalShell(10.0)
    try:
        assert shell.run("show mode") == "exec"
        shell.run("configure terminal")
        assert shell.run("show mode") == "config"
        shell.run("end")
        assert shell.run("show mode") == "exec"
    finally:
        shell.close()


def test_what_the_switch_prints_before_the_first_command_is_not_returned(vsh: Path) -> None:
    shell = LocalShell(10.0)
    try:
        assert shell.run("show clock") == "output of show clock"
    finally:
        shell.close()


def test_a_refused_line_is_named(vsh: Path) -> None:
    with pytest.raises(SshCommandError, match="bogus line.*Invalid command"):
        run_config(
            **_login(),
            lines=["role name x", "bogus line", "never typed"],
            opener=open_local_shell,
        )


def test_fixed_commands_outside_configuration_mode(vsh: Path) -> None:
    printed = run_commands(**_login(), lines=("show a", "show mode"), opener=open_local_shell)
    assert printed == ["output of show a", "exec"]


def test_restarting_the_switch_is_the_session_ending(vsh: Path) -> None:
    # The pretend vsh exits at `reload`, as the real one goes down with the switch.
    reload_switch(**_login(), opener=open_local_shell)


def test_a_command_that_never_finishes_ends_with_unreachable(vsh: Path) -> None:
    shell = LocalShell(0.5)
    try:
        with pytest.raises(SshUnreachable, match="stopped answering within"):
            shell.run("slow")
    finally:
        shell.close()


def test_a_missing_vsh_is_unreachable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(switch_local, "VSH", str(tmp_path / "nothing-here"))
    with pytest.raises(SshUnreachable, match="could not start"):
        LocalShell(1.0)


def test_a_ca_certificate_is_pasted_when_the_fingerprint_is_known(vsh: Path) -> None:
    shell_calls: list[str] = []
    real = switch_local.LocalShell

    class Spy(real):  # type: ignore[valid-type, misc]
        def converse(self, line: str, expect: re.Pattern[str]) -> str:
            shell_calls.append(line)
            return super().converse(line, expect)

    authenticate_ca(
        **_login(),
        trustpoint="ca1",
        pem_lines=["-----BEGIN CERTIFICATE-----", "MIIB", "-----END CERTIFICATE-----"],
        fingerprints=frozenset({"aa:bb:cc"}),
        opener=lambda *args: Spy(args[4]),
    )
    assert shell_calls == ["crypto ca authenticate ca1", "END OF INPUT"]


def test_a_ca_certificate_with_another_fingerprint_is_declined(vsh: Path) -> None:
    with pytest.raises(SshCommandError, match="different certificate"):
        authenticate_ca(
            **_login(),
            trustpoint="ca1",
            pem_lines=["MIIB"],
            fingerprints=frozenset({"11:22:33"}),
            opener=open_local_shell,
        )


def test_a_command_that_ends_with_no_question_returns_at_the_prompt(vsh: Path) -> None:
    shell = LocalShell(10.0)
    try:
        answer = shell.converse("bogus crypto", re.compile(r"END OF INPUT\s*:\s*$"))
        assert "Invalid command" in answer
        # The shell is still usable afterwards.
        assert shell.run("show mode") == "exec"
    finally:
        shell.close()


def test_the_terminal_is_as_wide_as_ssh_makes_it(vsh: Path) -> None:
    shell = LocalShell(10.0)
    try:
        assert shell.run("show width") == str(TERMINAL_WIDTH)
    finally:
        shell.close()


def test_a_closed_command_line_is_reported(vsh: Path) -> None:
    shell = LocalShell(10.0)
    try:
        with pytest.raises(SshUnreachable, match="closed the command line"):
            shell.run("reload")
    finally:
        shell.close()


# ---- one long command ---------------------------------------------------------------------


def _collect(chunks) -> bytes:  # noqa: ANN001
    return b"".join(chunks)


def test_a_command_streams_what_it_prints(vsh: Path) -> None:
    session = open_local_session("127.0.0.1", 22, "admin", "x", 10.0)
    try:
        assert _collect(session.stream("show clock", 10.0)) == b"07:36:11.335 UTC Sun Dec 06 2026\n"
        assert len(_collect(session.stream("big", 10.0))) == 700000
    finally:
        session.close()


def test_a_command_with_an_error_status_and_no_output_is_refused(vsh: Path) -> None:
    with pytest.raises(SshCommandError, match="error status 16"):
        _collect(LocalSession(10.0).stream("silent failure", 10.0))


def test_an_error_the_switch_prints_is_part_of_the_output(vsh: Path) -> None:
    printed = _collect(LocalSession(10.0).stream("refused", 10.0))
    assert printed.startswith(b"Syntax error")


def test_a_command_that_stops_answering_is_unreachable(vsh: Path) -> None:
    with pytest.raises(SshUnreachable, match="stopped answering"):
        _collect(LocalSession(10.0).stream("hang", 0.5))


def test_the_command_gets_no_nxray_settings(vsh: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NXRAY_SECRET_KEY", "do-not-pass-on")
    names = _collect(LocalSession(10.0).stream("environment", 10.0)).decode().strip().split(",")
    assert "NXRAY_SECRET_KEY" not in names
    assert {"PATH", "HOME", "TERM"} <= set(names)


# ---- copies to and from bootflash -----------------------------------------------------------


def test_a_file_on_bootflash_is_read_with_its_size(bootflash: Path) -> None:
    (bootflash / "config.cfg").write_bytes(b"hostname x\n" * 50000)
    size, chunks = LocalSession(10.0).download("bootflash:config.cfg")
    assert size == 550000
    assert len(_collect(chunks)) == 550000


def test_a_missing_file_is_refused(bootflash: Path) -> None:
    with pytest.raises(SshCommandError, match="copying bootflash:nope.bin"):
        LocalSession(10.0).download("bootflash:nope.bin")


def test_a_file_is_written_to_bootflash_and_progress_is_reported(bootflash: Path) -> None:
    data = bytes(range(256)) * 3000
    sent: list[int] = []
    LocalSession(10.0).upload(io.BytesIO(data), len(data), "bootflash:image.bin", sent.append)
    assert (bootflash / "image.bin").read_bytes() == data
    assert sent[-1] == len(data)
    assert sent == sorted(sent)
    assert stat.S_IMODE((bootflash / "image.bin").stat().st_mode) & 0o600 == 0o600


def test_a_file_already_on_bootflash_is_never_written_over(bootflash: Path) -> None:
    (bootflash / "image.bin").write_bytes(b"old")
    with pytest.raises(SshCommandError, match="copying to bootflash:image.bin"):
        LocalSession(10.0).upload(io.BytesIO(b"new"), 3, "bootflash:image.bin", lambda _: None)
    assert (bootflash / "image.bin").read_bytes() == b"old"


def test_a_copy_that_stops_early_leaves_no_half_file(bootflash: Path) -> None:
    with pytest.raises(SshCommandError, match="ended early"):
        LocalSession(10.0).upload(io.BytesIO(b"abc"), 10, "bootflash:image.bin", lambda _: None)
    assert list(bootflash.iterdir()) == []


@pytest.mark.parametrize(
    "remote",
    [
        "bootflash:../etc/passwd",
        "bootflash:sub/file",
        "bootflash:",
        "usb1:file",
        "/bootflash/file",
        "bootflash:a..b",
        "bootflash:.hidden",
    ],
)
def test_only_a_plain_name_on_bootflash_can_be_copied(bootflash: Path, remote: str) -> None:
    with pytest.raises(SshCommandError, match="plain file name"):
        LocalSession(10.0).download(remote)
    with pytest.raises(SshCommandError, match="plain file name"):
        LocalSession(10.0).upload(io.BytesIO(b"x"), 1, remote, lambda _: None)


# ---- when it is used -----------------------------------------------------------------------


def test_another_switchs_address_still_goes_over_ssh(
    fib_trie: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened: list[tuple] = []
    monkeypatch.setattr(
        switch_local, "open_paramiko_shell", lambda *args: opened.append(("shell", args)) or "ssh"
    )
    monkeypatch.setattr(
        switch_local,
        "open_paramiko_session",
        lambda *args: opened.append(("session", args)) or "ssh",
    )
    assert open_local_shell("192.0.2.7", 22, "admin", "pw", 5.0) == "ssh"
    assert open_local_session("192.0.2.7", 22, "admin", "pw", 5.0) == "ssh"
    assert opened == [
        ("shell", ("192.0.2.7", 22, "admin", "pw", 5.0)),
        ("session", ("192.0.2.7", 22, "admin", "pw", 5.0)),
    ]


def test_an_nxray_on_the_switch_uses_the_local_openers(
    settings: Settings, make_client: Callable[[Settings], TestClient]
) -> None:
    on_switch = make_client(with_settings(settings, on_switch=True))
    assert on_switch.app.state.ssh_opener is open_local_shell
    assert on_switch.app.state.ssh_session_opener is open_local_session


def test_any_other_nxray_keeps_ssh(client: TestClient) -> None:
    assert client.app.state.ssh_opener is None
    assert client.app.state.ssh_session_opener is None
