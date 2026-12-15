"""Build the command lists of the Commands page: ``app/show_commands.txt.gz`` (the show
commands, #168), ``app/action_commands.txt.gz`` (the actions, #169) and
``app/troubleshooting_commands.txt.gz`` with ``app/troubleshooting_config_commands.txt.gz``
(the debugging and troubleshooting commands, #170).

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
* The same list also keeps the forms of the five exec commands issue #171 names for other
  Nexus hardware (``scripts/other_hardware_commands_heads.txt``: ``switchto vdc``,
  ``switchback``, ``vdc-all``, ``virtual-service move name``, ``virtual-service reset force``).
  ``attach module`` and ``attach console module`` of that issue are not built: they open a shell on
  a module, as ``bfshell`` does (``LEFT_OUT_FORMS``).
* And the forms of the exec commands issue #175 names options for that the first list had no
  form of (``scripts/option_commands_heads.txt``: ``copy``, ``install all``, ``ping``,
  ``traceroute``, ``rollback running-config checkpoint``, ``clear mac address-table`` and the
  like). ``slot <n> quoted <command line>`` of that issue is not built: its last value is a
  command line for the module to run, as ``bfshell cmd`` has.
* The troubleshooting list does the same with ``scripts/troubleshooting_commands_heads.txt``
  (the 1 119 commands issue #170 names). The issue's commands come from two modes of the
  switch's list: a head the exec list has a form for is read from there; a head only the
  configuration mode's list has a form for (``bloggerd log-dump all``, ``l2rib event-history
  mac size medium``) is read from there and written to its own file, so the page knows which
  forms came from which list. The exec forms the switch lists only while a feature is on
  (``test imp ...`` with ``feature imp``) are in ``scripts/feature_exec_commands.txt`` and are
  added to the exec file.

* The forms of the show, clear and other exec commands of the features that are off on the
  switch (#176), and the debugging commands of those features (#170's second comment), are
  listed only while their feature is on. ``--feature-listing`` reads them from a text file of
  the forms the switch printed with each feature on, keeps the ones the heads in
  ``scripts/feature_commands_heads.txt`` (#176's 450 commands) and
  ``scripts/feature_debug_heads.txt`` open and writes them to
  ``scripts/feature_exec_forms.txt.gz``; the build then adds the show forms to the show list,
  the others to the actions, and the debugging ones to the troubleshooting list.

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
DEFAULT_EXTRA_HEADS = Path(__file__).resolve().parent / "other_hardware_commands_heads.txt"
DEFAULT_OPTION_HEADS = Path(__file__).resolve().parent / "option_commands_heads.txt"
DEFAULT_TROUBLE_OUT = _ROOT / "app" / "troubleshooting_commands.txt.gz"
DEFAULT_TROUBLE_CONFIG_OUT = _ROOT / "app" / "troubleshooting_config_commands.txt.gz"
DEFAULT_TROUBLE_HEADS = Path(__file__).resolve().parent / "troubleshooting_commands_heads.txt"
# Exec forms the switch lists only while a feature is on (``feature imp``), read separately.
DEFAULT_FEATURE_FORMS = Path(__file__).resolve().parent / "feature_exec_commands.txt"
# The exec forms of the features that are off (#176): what the switch printed, what the heads
# open, and the heads.
DEFAULT_FEATURE_EXEC = Path(__file__).resolve().parent / "feature_exec_forms.txt.gz"
DEFAULT_FEATURE_HEADS = Path(__file__).resolve().parent / "feature_commands_heads.txt"
DEFAULT_FEATURE_DEBUG_HEADS = Path(__file__).resolve().parent / "feature_debug_heads.txt"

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
# Forms left out whole, and why. A form that only opens a shell waits for typing this page
# cannot give it, and an open call to the switch's NX-API for that long can tie it up.
_OPENS_A_SHELL = "it opens a shell that waits for typing, which the page cannot give it"
_SHELL_COMMAND = "its last value is a command line for the shell to run"
LEFT_OUT_FORMS: dict[str, str] = {
    "python": _OPENS_A_SHELL,
    "bfshell": _OPENS_A_SHELL,
    "innoshell": _OPENS_A_SHELL,
    "bcm-shell module <int>": _OPENS_A_SHELL,
    "bfshell module <int>": _OPENS_A_SHELL,
    "innoshell module <int>": _OPENS_A_SHELL,
    "dchal module <int>": _OPENS_A_SHELL,
    "tahoe-python module <int>": _OPENS_A_SHELL,
}
_NO_CHECK = "it takes a kind of value (a float, a range, a crossbar) the page has no check for"
LEFT_OUT.update(
    {
        ("bcm-shell", "module"): ("<str>", _SHELL_COMMAND),
        ("bfshell", "cmd"): ("<str>", _SHELL_COMMAND),
        ("bfshell", "module"): ("<str>", _SHELL_COMMAND),
        ("innoshell", "cmd"): ("<str>", _SHELL_COMMAND),
        ("innoshell", "module"): ("<str>", _SHELL_COMMAND),
        ("dchal", "module"): ("<str>", _SHELL_COMMAND),
        ("tahoe-python", "module"): ("<str>", _SHELL_COMMAND),
        ("test", "hardware", "access-list", "lou", "expansion"): ("<range>", _NO_CHECK),
        ("test", "hardware", "internal", "forwarding", "l3"): ("<float>", _NO_CHECK),
        ("test", "led"): ("<xbar>", _NO_CHECK),
    }
)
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
    if form.lower() in LEFT_OUT_FORMS:
        return True
    return any(
        words[: len(opening)] == list(opening) and token in words
        for opening, (token, _reason) in LEFT_OUT.items()
    )


def troubleshooting_lines(
    modes: dict[str, list[str]], heads: list[str]
) -> tuple[list[str], list[str], list[str]]:
    """The forms of the debugging and troubleshooting commands the heads open: those the
    exec list holds, those only the configuration list holds (for the heads the exec list
    has no form for), and the heads neither list has a form for."""
    in_exec, missing = action_lines(modes["exec"], heads)
    in_configuration, unopened = action_lines(modes["configure"], missing)
    return in_exec, in_configuration, unopened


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


def _read_heads(path: Path) -> list[str]:
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def read_feature_listing(listing: Path, heads: list[str]) -> list[str]:
    """The forms of ``listing`` (one command the switch printed per line, with the features
    on) that ``heads`` open, tidied and sorted."""
    printed = [line.rstrip("\n") for line in listing.read_text(encoding="utf-8").splitlines()]
    forms, _unopened = action_lines([line for line in printed if line.strip()], heads)
    return forms


def feature_lines(
    forms: list[str], heads: list[str], debug_heads: list[str]
) -> tuple[list[str], list[str], list[str], list[str]]:
    """What the exec forms of the switched-off features add: show forms, other forms (the
    actions), debugging forms, and the heads of both lists no form opens."""
    opened, missing = action_lines(forms, heads)
    debug, missing_debug = action_lines(forms, debug_heads)
    shown = [form for form in opened if form.lower().startswith("show ")]
    acts = [form for form in opened if not form.lower().startswith("show ")]
    return shown, acts, debug, missing + missing_debug


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("source", type=Path, help="JSON file of {mode: [command, ...]}")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--actions-out", type=Path, default=DEFAULT_ACTIONS_OUT)
    parser.add_argument("--heads", type=Path, default=DEFAULT_HEADS)
    parser.add_argument("--extra-heads", type=Path, default=DEFAULT_EXTRA_HEADS)
    parser.add_argument("--option-heads", type=Path, default=DEFAULT_OPTION_HEADS)
    parser.add_argument("--trouble-out", type=Path, default=DEFAULT_TROUBLE_OUT)
    parser.add_argument("--trouble-config-out", type=Path, default=DEFAULT_TROUBLE_CONFIG_OUT)
    parser.add_argument("--trouble-heads", type=Path, default=DEFAULT_TROUBLE_HEADS)
    parser.add_argument("--feature-forms", type=Path, default=DEFAULT_FEATURE_FORMS)
    parser.add_argument("--feature-exec", type=Path, default=DEFAULT_FEATURE_EXEC)
    parser.add_argument("--feature-heads", type=Path, default=DEFAULT_FEATURE_HEADS)
    parser.add_argument("--feature-debug-heads", type=Path, default=DEFAULT_FEATURE_DEBUG_HEADS)
    parser.add_argument(
        "--feature-listing",
        type=Path,
        help="text file of the exec commands the switch printed with its features on: "
        "writes --feature-exec from it first",
    )
    args = parser.parse_args(argv)
    modes = json.loads(args.source.read_text(encoding="utf-8"))
    feature_heads = _read_heads(args.feature_heads)
    feature_debug_heads = _read_heads(args.feature_debug_heads)
    if args.feature_listing is not None:
        forms = read_feature_listing(args.feature_listing, feature_heads + feature_debug_heads)
        write_catalog(forms, args.feature_exec)
        print(f"{len(forms)} forms of switched-off features written to {args.feature_exec}")
    with gzip.open(args.feature_exec, "rt", encoding="utf-8") as handle:
        feature_forms_listed = [line.rstrip("\n") for line in handle if line.strip()]
    feature_show, feature_actions, feature_debug, feature_missing = feature_lines(
        feature_forms_listed, feature_heads, feature_debug_heads
    )
    for head in feature_missing:
        print(f"no form (feature off, or only a help text names it): {head}")
    lines = sorted({*show_lines(modes["exec"]), *feature_show})
    write_catalog(lines, args.out)
    print(f"{len(lines)} show commands written to {args.out}")
    heads = [line.strip() for line in args.heads.read_text(encoding="utf-8").splitlines()]
    heads += [line.strip() for line in args.extra_heads.read_text(encoding="utf-8").splitlines()]
    heads += [line.strip() for line in args.option_heads.read_text(encoding="utf-8").splitlines()]
    actions, unopened = action_lines(modes["exec"], [head for head in heads if head])
    actions = sorted({*actions, *feature_actions})
    write_catalog(actions, args.actions_out)
    print(f"{len(actions)} action forms written to {args.actions_out}")
    for head in unopened:
        print(f"no form for: {head}")
    trouble_heads = [line.strip() for line in args.trouble_heads.read_text().splitlines()]
    in_exec, in_configuration, unopened = troubleshooting_lines(
        modes, [head for head in trouble_heads if head]
    )
    feature_forms = [
        tidy(line) for line in args.feature_forms.read_text().splitlines() if line.strip()
    ]
    in_exec = sorted({*in_exec, *feature_forms, *feature_debug})
    write_catalog(in_exec, args.trouble_out)
    write_catalog(in_configuration, args.trouble_config_out)
    print(f"{len(in_exec)} troubleshooting forms written to {args.trouble_out}")
    print(f"{len(in_configuration)} of the configuration list written to {args.trouble_config_out}")
    for head in unopened:
        print(f"no form for: {head}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
