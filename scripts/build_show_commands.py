"""Build the two command lists of the Commands page: ``app/show_commands.txt.gz`` (the show
commands, #168) and ``app/action_commands.txt.gz`` (the actions, #169).

The switch lists every command it accepts (``show cli list`` in exec mode, once per
form, with the value of each argument written as ``<int:1-4094>``, ``<str>``, ``<if>``
and so on). This script tidies the lines and writes each list gzip-compressed, one form
per line, sorted. ``app/show_commands.py`` reads the files and builds the Commands page's
step-by-step command builder from them.

* The show list keeps the lines that start with ``show``.
* The action list keeps every form that starts with one of the openings in
  ``scripts/action_commands_heads.txt`` (the 380 commands issue #169 names, one per line,
  matched in any case) and every form such an opening starts with (``reload`` for ``reload
  cancel``), except the forms ``LEFT_OUT`` names, each with its reason.

The list is read from the switch, so it is a copy of what NX-OS 9.3(16) printed, not
something the build can fetch; the input is a JSON file of ``{mode: [command, ...]}`` as
saved from that listing (the ``exec`` entry is used). Only lines the switch prints from
the first column are commands: the indented ones are pieces of help text. Run it by hand
to refresh the copies:

    python scripts/build_show_commands.py modes_cli.json

Tidying, so the page never has to guess:

* ``(no abbrev)`` (a note that the word may not be shortened) is dropped; the page always
  sends whole words.
* ``xxx``, ``yyy`` and ``zzz``, the placeholders the switch's help text uses for a name the
  user picks, become ``<str>``.

Standard library only. Each output is written to a temporary file first and moved into
place when whole, so a failed run keeps the old file.
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import re
import sys
import tempfile
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = _ROOT / "app" / "show_commands.txt.gz"
DEFAULT_ACTIONS_OUT = _ROOT / "app" / "action_commands.txt.gz"
DEFAULT_HEADS = Path(__file__).resolve().parent / "action_commands_heads.txt"

# Forms of an action the Commands page does not offer, and why: the opening the form starts
# with (matched in any case), the value of the list the form must hold to be dropped (the
# same opening without it stays), and the reason. These are decisions about what NXray
# sends, not limits of the switch: NXray never sends free text as a command (AGENTS.md).
_COMMAND_LINE = "its last word is a whole command line"
LEFT_OUT: dict[tuple[str, ...], tuple[str, str]] = {
    ("guestshell",): ("<str>", "its one value is a command for the guest shell to run"),
    ("guestshell", "run"): ("<remainder>", f"{_COMMAND_LINE} for the guest shell to run"),
    ("run", "guestshell"): ("<remainder>", f"{_COMMAND_LINE} for the guest shell to run"),
    ("send", "session"): ("<remainder>", f"{_COMMAND_LINE} to send to another session"),
    ("watch",): ("<remainder>", f"{_COMMAND_LINE} to run again and again"),
    ("terminal", "alias"): ("<remainder>", f"{_COMMAND_LINE} the alias stands for"),
    ("terminal", "password"): ("<userdef>", "it takes a password, which would sit in the address"),
}
_PLACEHOLDER_WORDS = frozenset({"xxx", "yyy", "zzz"})
_NO_ABBREV = re.compile(r"\s*\(no abbrev\)")


def tidy(line: str) -> str:
    """One command line, as the page reads it."""
    words = _NO_ABBREV.sub("", line).split()
    return " ".join("<str>" if word in _PLACEHOLDER_WORDS else word for word in words)


def show_lines(commands: list[str]) -> list[str]:
    """Every distinct show command of a mode's list, tidied and sorted."""
    return sorted({tidy(line) for line in commands if line.startswith("show ")})


def _opening_of(line: str) -> list[str]:
    return [word.lower() for word in line.split()]


def action_lines(commands: list[str], heads: list[str]) -> tuple[list[str], list[str]]:
    """Every form of the actions the heads open, tidied and sorted, and the heads that open
    no form at all (a head only named inside help text, or left out below).

    ``commands`` is the mode's whole list; a line that does not start in the first column
    is a piece of help text and is no command. A form ``LEFT_OUT`` names is dropped.
    """
    forms = sorted({tidy(line) for line in commands if line and line == line.lstrip()})
    opened = [(form, _opening_of(form)) for form in forms]
    kept: set[str] = set()
    unopened = []
    for head in heads:
        wanted = _opening_of(head)
        # A form that starts with the head, and a form the head itself starts with
        # (``reload`` for ``reload cancel``): the command a person reaches on the way.
        found = [
            form
            for form, words in opened
            if words[: len(wanted)] == wanted or wanted[: len(words)] == words
        ]
        found = [form for form in found if not _left_out(form)]
        kept.update(found)
        if not found:
            unopened.append(head)
    return sorted(kept), unopened


def _left_out(form: str) -> bool:
    words = _opening_of(form)
    return any(
        words[: len(opening)] == list(opening) and token in words
        for opening, (token, _reason) in LEFT_OUT.items()
    )


def write_catalog(lines: list[str], out: Path) -> None:
    """Write ``lines`` gzipped to ``out``, replacing it only once the file is whole."""
    handle, temporary = tempfile.mkstemp(dir=out.parent, suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as raw:
            # mtime=0: the same lines always give the same bytes, so a refresh that
            # changes nothing shows as no change in git.
            with gzip.GzipFile(fileobj=raw, mode="wb", mtime=0, compresslevel=9) as packed:
                packed.write(("\n".join(lines) + "\n").encode("utf-8"))
        # mkstemp makes a file only its owner may read; the list is as public as the code.
        os.chmod(temporary, 0o644)
        os.replace(temporary, out)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("source", type=Path, help="JSON file of {mode: [command, ...]}")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--actions-out", type=Path, default=DEFAULT_ACTIONS_OUT)
    parser.add_argument("--heads", type=Path, default=DEFAULT_HEADS)
    args = parser.parse_args(argv)
    modes = json.loads(args.source.read_text(encoding="utf-8"))
    lines = show_lines(modes["exec"])
    write_catalog(lines, args.out)
    print(f"{len(lines)} show commands written to {args.out}")
    heads = [line.strip() for line in args.heads.read_text(encoding="utf-8").splitlines()]
    actions, unopened = action_lines(modes["exec"], [head for head in heads if head])
    write_catalog(actions, args.actions_out)
    print(f"{len(actions)} action forms written to {args.actions_out}")
    for head in unopened:
        print(f"no form for: {head}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
