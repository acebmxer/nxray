"""Build app/show_commands.txt.gz, the show commands the Commands page can run.

The switch lists every command it accepts (``show cli list`` in exec mode, once per
form, with the value of each argument written as ``<int:1-4094>``, ``<str>``, ``<if>``
and so on). This script keeps the lines that start with ``show``, tidies them and writes
them gzip-compressed, one per line, sorted. ``app/show_commands.py`` reads the file and
builds the Commands page's step-by-step command builder from it.

The list is read from the switch, so it is a copy of what NX-OS 9.3(16) printed, not
something the build can fetch; the input is a JSON file of ``{mode: [command, ...]}`` as
saved from that listing (the ``exec`` entry is used). Run it by hand to refresh the copy:

    python scripts/build_show_commands.py modes_cli.json

Tidying, so the page never has to guess:

* ``(no abbrev)`` (a note that the word may not be shortened) is dropped; the page always
  sends whole words.
* ``xxx``, ``yyy`` and ``zzz``, the placeholders the switch's help text uses for a name the
  user picks, become ``<str>``.

Standard library only. The output is written to a temporary file first and moved into place
when whole, so a failed run keeps the old file.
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

DEFAULT_OUT = Path(__file__).resolve().parent.parent / "app" / "show_commands.txt.gz"
_PLACEHOLDER_WORDS = frozenset({"xxx", "yyy", "zzz"})
_NO_ABBREV = re.compile(r"\s*\(no abbrev\)")


def tidy(line: str) -> str:
    """One command line, as the page reads it."""
    words = _NO_ABBREV.sub("", line).split()
    return " ".join("<str>" if word in _PLACEHOLDER_WORDS else word for word in words)


def show_lines(commands: list[str]) -> list[str]:
    """Every distinct show command of a mode's list, tidied and sorted."""
    return sorted({tidy(line) for line in commands if line.startswith("show ")})


def write_catalog(lines: list[str], out: Path) -> None:
    """Write ``lines`` gzipped to ``out``, replacing it only once the file is whole."""
    handle, temporary = tempfile.mkstemp(dir=out.parent, suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as raw:
            # mtime=0: the same lines always give the same bytes, so a refresh that
            # changes nothing shows as no change in git.
            with gzip.GzipFile(fileobj=raw, mode="wb", mtime=0, compresslevel=9) as packed:
                packed.write(("\n".join(lines) + "\n").encode("utf-8"))
        os.replace(temporary, out)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("source", type=Path, help="JSON file of {mode: [command, ...]}")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)
    modes = json.loads(args.source.read_text(encoding="utf-8"))
    lines = show_lines(modes["exec"])
    write_catalog(lines, args.out)
    print(f"{len(lines)} show commands written to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
