"""Download a standalone Python and install NXray's libraries into it for the switch.

The switch's C library is glibc 2.22, so only wheels built for that or older are accepted, and
only wheels (nothing is compiled). The libraries are the ones in pyproject.toml's
``dependencies``, so the package and the container image never differ.

Run by switch/Dockerfile.package:  python build-python.py <pyproject.toml> <out folder>
"""

from __future__ import annotations

import os
import subprocess
import sys
import tarfile
import tomllib
import urllib.request

PYTHON_VERSION = "3.15.2"
PYTHON_BUILD = "20261201"
PYTHON_URL = (
    "https://github.com/astral-sh/python-build-standalone/releases/download/"
    f"{PYTHON_BUILD}/cpython-{PYTHON_VERSION}%2B{PYTHON_BUILD}-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz"
)
PLATFORMS = (
    "manylinux_2_22_x86_64",
    "manylinux_2_17_x86_64",
    "manylinux2014_x86_64",
    "manylinux_2_5_x86_64",
    "manylinux1_x86_64",
    "linux_x86_64",
)


def main(pyproject: str, out: str) -> int:
    with open(pyproject, "rb") as handle:
        libraries = tomllib.load(handle)["project"]["dependencies"]
    os.makedirs(out, exist_ok=True)
    archive = os.path.join(out, "python.tar.gz")
    urllib.request.urlretrieve(PYTHON_URL, archive)
    with tarfile.open(archive) as tar:
        tar.extractall(out, filter="data")
    os.remove(archive)

    platforms: list[str] = []
    for tag in PLATFORMS:
        platforms += ["--platform", tag]
    major, minor = PYTHON_VERSION.split(".")[:2]
    result = subprocess.run(
        [
            os.path.join(out, "python", "bin", "python3"),
            "-m", "pip", "install", "--no-cache-dir",
            "--target", os.path.join(out, "lib"),
            "--only-binary=:all:",
            "--python-version", f"{major}.{minor}",
            "--implementation", "cp",
            "--abi", f"cp{major}{minor}",
            *platforms,
            *libraries,
        ],
        check=False,
    )  # fmt: skip
    return result.returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
