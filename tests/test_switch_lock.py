"""The switch package's library list (``switch/requirements.txt``) against ``pyproject.toml``.

The package installs only what that file names, each at one version with its checksums, so a
library added to or dropped from ``pyproject.toml`` has to be renewed there too (the command is
in ``switch/build-python.py``).
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCK = ROOT / "switch" / "requirements.txt"


def normal(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def wanted() -> set[str]:
    with open(ROOT / "pyproject.toml", "rb") as handle:
        dependencies = tomllib.load(handle)["project"]["dependencies"]
    return {normal(re.match(r"[A-Za-z0-9_.-]+", line).group(0)) for line in dependencies}


def pinned() -> dict[str, list[str]]:
    """Each pinned library and the checksums listed under it."""
    found: dict[str, list[str]] = {}
    current = ""
    for line in LOCK.read_text().splitlines():
        pin = re.match(r"([A-Za-z0-9_.-]+)==\S+", line)
        if pin:
            current = normal(pin.group(1))
            found[current] = []
        elif current and (digest := re.search(r"--hash=sha256:([0-9a-f]{64})", line)):
            found[current].append(digest.group(1))
    return found


def test_every_library_in_pyproject_is_pinned():
    missing = wanted() - set(pinned())
    assert not missing, f"not in switch/requirements.txt, renew it: {sorted(missing)}"


def test_every_pin_has_checksums():
    bare = [name for name, digests in pinned().items() if not digests]
    assert not bare, f"pinned without a checksum: {bare}"


def test_the_requirement_lines_are_exact_versions():
    loose = [
        line
        for line in LOCK.read_text().splitlines()
        if re.match(r"[A-Za-z0-9_.-]+\s*(>=|<=|~=|>|<|!=)", line)
    ]
    assert not loose, f"not an exact version: {loose}"
