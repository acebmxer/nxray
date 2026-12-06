"""The switch NXray runs on: its command line and its files, with no SSH in between.

An NXray installed on the Nexus switch itself (``NXRAY_ON_SWITCH``, see
docs/install-on-switch.md) runs as the switch's own ``admin`` user. The switch refuses a
password SSH sign-in from itself (seen on cisco-25gb, NX-OS 9.3(16): ``Permission denied
(publickey,password)`` to 127.0.0.1 and to its own address, with a login that works from any
other machine), so every step that signs in over SSH (``app/switch_ssh.py``) fails there.

This module gives the same two things ``switch_ssh`` gives, by talking to the switch's own
tools instead:

* ``LocalShell``: the NX-OS command line, through a ``vsh`` process that stays open, so
  ``configure terminal`` still holds for the lines typed after it. It runs with the rights
  of the user NXray runs as (the switch's ``admin``, network-admin), so no password is
  needed; the one typed on the page is not used.
* ``LocalSession``: one long command (``vsh -c``) and the copies to and from bootflash,
  which are plain file reads and writes here.

Both are used only when the address NXray was given for the switch is the switch it runs on
(``is_this_switch``); NXray on the switch that manages another switch still signs in to that
one over SSH.
"""

from __future__ import annotations

import contextlib
import fcntl
import os
import re
import select
import socket
import struct
import subprocess
import termios
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import BinaryIO

import httpx

from app.nxapi import (
    NxapiAuthError,
    NxapiClient,
    NxapiError,
    NxapiUnreachable,
    SwitchTarget,
)
from app.port_changes import account_roles
from app.switch_ssh import (
    TERMINAL_WIDTH,
    ChannelShell,
    Session,
    Shell,
    SshAuthError,
    SshCommandError,
    SshUnreachable,
    open_paramiko_session,
    open_paramiko_shell,
)

# NX-OS's command-line program. NXray's own PATH on the switch is just /usr/bin:/bin, so
# the full path; its wrapper script sets up what the program needs.
VSH = "/isan/bin/vsh"

# The switch's flash, as the file the system sees (``bootflash:name`` is /bootflash/name).
BOOTFLASH = Path("/bootflash")

# The kernel's list of this machine's addresses.
FIB_TRIE = Path("/proc/net/fib_trie")

# How much of a file is read or written at a time.
_CHUNK = 256 * 1024

_PLAIN_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]*")


def _local_addresses() -> set[str]:
    """The IPv4 addresses this machine answers to, from the kernel's routing table
    (``/32 host LOCAL`` lines)."""
    try:
        lines = FIB_TRIE.read_text(encoding="ascii", errors="replace").splitlines()
    except OSError:
        return set()
    found: set[str] = set()
    address = ""
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("|--"):
            address = stripped[3:].strip()
        elif stripped.startswith("/32 host LOCAL") and address:
            found.add(address)
    return found


def is_this_switch(host: str) -> bool:
    """Whether ``host`` (an address or a name) is this machine: a loopback address or one
    of the addresses this machine has."""
    try:
        resolved = {
            str(info[4][0]) for info in socket.getaddrinfo(host, None, family=socket.AF_INET)
        }
    except OSError:
        return False
    mine = _local_addresses()
    return any(address.startswith("127.") or address in mine for address in resolved)


def check_admin_login(
    host: str,
    port: int,
    username: str,
    password: str,
    *,
    timeout: float,
    transport: httpx.BaseTransport | None = None,
) -> None:
    """Raise unless ``username`` and ``password`` are a network-admin login on the switch.

    The command line this module opens belongs to the user NXray runs as, so it never looks
    at the login a page asked for. A page that asks the person for the switch's admin login
    (the restart) must therefore check it here first, over the switch's NX-API at ``host``
    and ``port``, or anyone signed in to NXray as an admin could use the command line with
    any text typed in. Over SSH the switch makes this check itself. Do not add a second way
    to open the command line for a typed login that skips it.

    SshAuthError when the switch refuses the login or it is not a network-admin account;
    SshUnreachable when the switch's NX-API does not answer.
    """
    target = SwitchTarget(
        host=host, port=port, username=username, password=password, timeout=timeout
    )
    try:
        with NxapiClient(target, transport=transport) as client:
            (accounts,) = client.show("show user-account")
    except NxapiAuthError as exc:
        raise SshAuthError("the switch refused the admin username or password") from exc
    except NxapiUnreachable as exc:
        raise SshUnreachable(f"the switch's NX-API did not answer: {exc}") from exc
    except NxapiError as exc:
        # The login was accepted but the account may not read the account list: not an admin.
        raise SshAuthError("that account may not read the switch's accounts") from exc
    if "network-admin" not in account_roles(accounts, username):
        raise SshAuthError(f"{username} does not have the network-admin role")


def _environment() -> dict[str, str]:
    """What the switch's command-line program gets: no NXray settings, only a path, a home
    folder and a terminal type."""
    return {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": os.environ.get("HOME", "/"),
        "TERM": "vt100",
    }


def _start(command: list[str], stdin: int) -> subprocess.Popen[bytes]:
    """Start the switch's command-line program with its output (errors too) in one pipe."""
    try:
        return subprocess.Popen(
            command,
            stdin=stdin,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            bufsize=0,
            env=_environment(),
        )
    except OSError as exc:
        raise SshUnreachable(f"could not start the switch's command line ({VSH}): {exc}") from exc


class _TerminalChannel:
    """A pseudo-terminal with ``vsh`` on its far end, shaped like a paramiko channel so
    ``ChannelShell`` reads and types to it as it does over SSH.

    The switch asks its questions (``crypto ca authenticate``) on a terminal, so a plain pipe
    to ``vsh`` does not do: the question never shows. The process gets no controlling
    terminal, which is not needed and keeps this safe to start from a threaded program.
    """

    def __init__(self) -> None:
        master, slave = os.openpty()
        try:
            fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 200, TERMINAL_WIDTH, 0, 0))
            self._process = subprocess.Popen(
                [VSH],
                stdin=slave,
                stdout=slave,
                stderr=slave,
                close_fds=True,
                start_new_session=True,
                env=_environment(),
            )
        except OSError as exc:
            os.close(master)
            raise SshUnreachable(
                f"could not start the switch's command line ({VSH}): {exc}"
            ) from exc
        finally:
            os.close(slave)
        self._master = master
        self._timeout: float | None = None

    def settimeout(self, timeout: float) -> None:
        self._timeout = timeout

    def recv(self, size: int) -> bytes:
        """What the switch printed (up to ``size`` bytes); TimeoutError when nothing came in
        time; empty when the command line has ended."""
        ready, _, _ = select.select([self._master], [], [], self._timeout)
        if not ready:
            raise TimeoutError
        try:
            return os.read(self._master, size)
        except OSError:
            # Linux reports the far end closing as an I/O error.
            return b""

    def sendall(self, data: bytes) -> None:
        try:
            while data:
                data = data[os.write(self._master, data) :]
        except OSError as exc:
            raise SshUnreachable("the switch closed the command line") from exc

    def close(self) -> None:
        with contextlib.suppress(OSError):
            os.close(self._master)
        process = self._process
        if process.poll() is None:
            # Closing the terminal hangs vsh up; give it a moment, then end it.
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


class LocalShell(ChannelShell):
    """The NX-OS command line of the switch NXray runs on, as ``switch_ssh``'s shell over SSH
    gives it: the same prompts, the same questions, no SSH."""

    _way = ""
    _session = "command line"

    def __init__(self, timeout: float) -> None:
        channel = _TerminalChannel()
        try:
            super().__init__(channel, timeout)
        except BaseException:
            channel.close()
            raise


def _local_file(remote: str) -> Path:
    """The file for ``bootflash:name``; SshCommandError for anything but a plain name there."""
    prefix = "bootflash:"
    name = remote[len(prefix) :] if remote.startswith(prefix) else ""
    if not _PLAIN_NAME.fullmatch(name) or ".." in name:
        raise SshCommandError(f"{remote!r}: only a plain file name on bootflash can be copied")
    return BOOTFLASH / name


class LocalSession:
    """``Session`` for the switch NXray runs on: ``vsh -c`` for a command, file reads and
    writes for the copies."""

    def __init__(self, timeout: float) -> None:
        self._timeout = timeout

    def stream(self, command: str, timeout: float) -> Iterator[bytes]:
        process = _start([VSH, "-c", command], stdin=subprocess.DEVNULL)
        assert process.stdout is not None
        descriptor = process.stdout.fileno()
        printed = False
        try:
            while True:
                ready, _, _ = select.select([descriptor], [], [], timeout)
                if not ready:
                    raise SshUnreachable(f"the switch stopped answering within {timeout:g} seconds")
                chunk = os.read(descriptor, _CHUNK)
                if not chunk:
                    break
                printed = True
                yield chunk
            status = process.wait()
            if status and not printed:
                raise SshCommandError(f"{command!r}: error status {status}")
        finally:
            process.stdout.close()
            if process.poll() is None:
                process.kill()
            process.wait()

    def download(self, remote: str) -> tuple[int, Iterator[bytes]]:
        path = _local_file(remote)
        try:
            source = path.open("rb")
            size = os.fstat(source.fileno()).st_size
        except OSError as exc:
            raise SshCommandError(f"copying {remote}: {exc.strerror or exc}") from exc

        def body() -> Iterator[bytes]:
            with source:
                while chunk := source.read(_CHUNK):
                    yield chunk

        return size, body()

    def upload(
        self, source: BinaryIO, size: int, remote: str, progress: Callable[[int], None]
    ) -> None:
        path = _local_file(remote)
        try:
            # "x": never write over a file that is already there (SCP would).
            target = path.open("xb")
        except OSError as exc:
            raise SshCommandError(f"copying to {remote}: {exc.strerror or exc}") from exc
        try:
            with target:
                sent = 0
                while sent < size:
                    chunk = source.read(min(_CHUNK, size - sent))
                    if not chunk:
                        raise SshCommandError(f"copying to {remote}: the file ended early")
                    target.write(chunk)
                    sent += len(chunk)
                    progress(sent)
                target.flush()
                os.fsync(target.fileno())
        except BaseException as exc:
            # Take away the half-written copy.
            with contextlib.suppress(OSError):
                path.unlink()
            if isinstance(exc, OSError):
                raise SshCommandError(f"copying to {remote}: {exc.strerror or exc}") from exc
            raise

    def close(self) -> None:
        return None


def open_local_shell(host: str, port: int, username: str, password: str, timeout: float) -> Shell:
    """The command line of the switch NXray runs on when ``host`` is this switch, else an SSH
    sign-in to ``host`` as ``switch_ssh.open_paramiko_shell`` does. The shell opener of an
    NXray that runs on the switch."""
    if is_this_switch(host):
        return LocalShell(timeout)
    return open_paramiko_shell(host, port, username, password, timeout)


def open_local_session(
    host: str, port: int, username: str, password: str, timeout: float
) -> Session:
    """Like ``open_local_shell``, for the commands and file copies of the switch file pages
    (``switch_ssh.Session``)."""
    if is_this_switch(host):
        return LocalSession(timeout)
    return open_paramiko_session(host, port, username, password, timeout)
