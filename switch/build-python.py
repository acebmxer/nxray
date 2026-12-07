"""Download a standalone Python and install NXray's libraries into it for the switch.

The switch's C library is glibc 2.22, so only wheels built for that or older are accepted, and
only wheels (nothing is compiled). The libraries are the exact versions in
switch/requirements.txt, each with the checksum of its file, so two builds of one commit carry
the same libraries and a download that differs is refused.

Run by switch/Dockerfile.package:  python build-python.py <requirements.txt> <out folder>

To renew the list (newest versions the switch's C library accepts, for the libraries in
pyproject.toml's ``dependencies``, the ones the container image installs), from the
repository's top folder, in a container so nothing runs on the computer itself:

    docker run --rm -v "$PWD":/src:ro -v /tmp/lock:/out python:3.15-slim \\
        python /src/switch/build-python.py --lock /src/pyproject.toml /out/requirements.txt

and copy the result over switch/requirements.txt. A weekly check in GitHub Actions
(.github/workflows/python-build-check.yml) opens an issue when the list is behind;
tests/test_switch_lock.py fails if it and pyproject.toml drift apart.
"""

from __future__ import annotations

import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import urllib.request

PYTHON_VERSION = "3.15.2"
PYTHON_BUILD = "20261201"
PYTHON_URL = (
    "https://github.com/astral-sh/python-build-standalone/releases/download/"
    f"{PYTHON_BUILD}/cpython-{PYTHON_VERSION}%2B{PYTHON_BUILD}-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz"
)
# SHA-256 of that archive, from the release's own SHA256SUMS file. Change it together with the
# two values above; a download that does not match is refused, so a swapped or damaged archive
# never reaches the package.
PYTHON_SHA256 = "45b4e4173efa8ffffa57af181517e4d62fed031c26e6dcff7962b356a0e34e21"
PLATFORMS = (
    "manylinux_2_22_x86_64",
    "manylinux_2_17_x86_64",
    "manylinux2014_x86_64",
    "manylinux_2_5_x86_64",
    "manylinux1_x86_64",
    "linux_x86_64",
)


def sha256_of(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def fetch_python(out: str) -> int:
    """Download the standalone Python into ``out/python``, refusing any file but the pinned one."""
    os.makedirs(out, exist_ok=True)
    archive = os.path.join(out, "python.tar.gz")
    urllib.request.urlretrieve(PYTHON_URL, archive)
    found = sha256_of(archive)
    if found != PYTHON_SHA256:
        print(f"The Python archive does not match its pinned checksum: {found}", file=sys.stderr)
        os.remove(archive)
        return 1
    with tarfile.open(archive) as tar:
        tar.extractall(out, filter="data")
    os.remove(archive)
    return 0


def pip_command(out: str) -> list[str]:
    """pip run for the switch: wheels only, for its Python and the C libraries it can load."""
    platforms: list[str] = []
    for tag in PLATFORMS:
        platforms += ["--platform", tag]
    major, minor = PYTHON_VERSION.split(".")[:2]
    return [
        os.path.join(out, "python", "bin", "python3"),
        "-m", "pip", "install", "--no-cache-dir",
        "--only-binary=:all:",
        "--python-version", f"{major}.{minor}",
        "--implementation", "cp",
        "--abi", f"cp{major}{minor}",
        *platforms,
    ]  # fmt: skip


def main(requirements: str, out: str) -> int:
    failed = fetch_python(out)
    if failed:
        return failed
    result = subprocess.run(
        [
            *pip_command(out),
            "--target", os.path.join(out, "lib"),
            # Every library is named in the file with its checksum, so nothing else is looked up.
            "--require-hashes", "--no-deps",
            "--requirement", requirements,
        ],
        check=False,
    )  # fmt: skip
    if result.returncode == 0:
        remove_pip(os.path.join(out, "python"))
    return result.returncode


def lock(pyproject: str, requirements: str) -> int:
    """Write the exact versions pip picks for the switch, with the checksum of each file."""
    with open(pyproject, "rb") as handle:
        libraries = tomllib.load(handle)["project"]["dependencies"]
    with tempfile.TemporaryDirectory() as work:
        failed = fetch_python(work)
        if failed:
            return failed
        report = os.path.join(work, "report.json")
        result = subprocess.run(
            [
                *pip_command(work),
                "--target", os.path.join(work, "lib"),
                "--dry-run", "--quiet", "--report", report,
                *libraries,
            ],
            check=False,
        )  # fmt: skip
        if result.returncode:
            return result.returncode
        with open(report, encoding="utf-8") as handle:
            chosen = json.load(handle)["install"]
    pins = {}
    for item in chosen:
        name = re.sub(r"[-_.]+", "-", item["metadata"]["name"]).lower()
        digest = item["download_info"]["archive_info"]["hashes"]["sha256"]
        pins[name] = (item["metadata"]["version"], digest)
    with open(requirements, "w", encoding="utf-8") as handle:
        handle.write(
            "# The libraries in the package for the switch: exact versions, each with the\n"
            "# checksum of the file built for the switch's C library. Made by\n"
            "# switch/build-python.py --lock from pyproject.toml's dependencies; do not edit.\n"
        )
        for name in sorted(pins):
            version, digest = pins[name]
            handle.write(f"{name}=={version} \\\n    --hash=sha256:{digest}\n")
    return 0


def remove_pip(python_home: str) -> None:
    """Take pip out once the libraries are in, as the container image does.

    Nothing installs packages on the switch, and pip's bundle of other projects' code (it lists
    an old setuptools) would show up in every vulnerability scan of the package.
    """
    for pattern in (
        "lib/python3*/site-packages/pip",
        "lib/python3*/site-packages/pip-*.dist-info",
        "bin/pip*",
    ):
        for path in glob.glob(os.path.join(python_home, pattern)):
            if os.path.isdir(path):
                shutil.rmtree(path)
            else:
                os.remove(path)


if __name__ == "__main__":
    if sys.argv[1] == "--lock":
        sys.exit(lock(sys.argv[2], sys.argv[3]))
    sys.exit(main(sys.argv[1], sys.argv[2]))
