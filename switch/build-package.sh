#!/bin/sh
# Build the NXray package for a Nexus switch (nxray-switch.tgz) with Docker or Podman.
#
#   sh switch/build-package.sh [output folder]      (default: switch/out)
#
# Needs only Docker or Podman and internet access; nothing is installed on this computer.
# NXRAY_VERSION (for example 0.4.0-beta.7) names a beta; otherwise the version in
# app/__init__.py is used. CONTAINER_ENGINE=podman builds with Podman.
# Leaves nxray-switch.tgz, nxray-switch.tgz.sha256 and nxray-switch.sh in the output folder.
# NXRAY_SIGNING_KEY (a private key file, set by the release workflows) also leaves their .sig
# signatures (switch/sign-package.sh). A package without them installs only with --allow-unsigned.
set -eu
cd "$(dirname "$0")/.."
out=${1:-switch/out}
engine=${CONTAINER_ENGINE:-docker}
version=${NXRAY_VERSION:-$(sed -n 's/^__version__ = "\(.*\)"/\1/p' app/__init__.py)}
echo "$version" | grep -Eq '^[0-9]+\.[0-9]+\.[0-9]+(-beta\.[0-9]+)?$' || {
    echo "not a version: $version" >&2; exit 1
}

rm -rf "$out/tree"
mkdir -p "$out/tree"
"$engine" build -f switch/Dockerfile.package --output "type=local,dest=$out/tree" .
echo "$version" >"$out/tree/VERSION"
# A beta's own name, as the container image does (Dockerfile NXRAY_VERSION).
sed -i "s/^__version__ = .*/__version__ = \"$version\"/" "$out/tree/app/__init__.py"
find "$out/tree" -name __pycache__ -type d -prune -exec rm -rf {} +

# The names are listed so the archive holds "python/...", not "./python/...": the tool reads
# VERSION and tool/nxray-switch.sh by those names.
tar -czf "$out/nxray-switch.tgz" -C "$out/tree" python lib app nginx tool VERSION
cp switch/nxray-switch.sh "$out/nxray-switch.sh"
(cd "$out" && sha256sum nxray-switch.tgz >nxray-switch.tgz.sha256)
if [ -n "${NXRAY_SIGNING_KEY:-}" ]; then sh switch/sign-package.sh "$out"; else echo "not signed: no NXRAY_SIGNING_KEY"; fi
rm -rf "$out/tree"
ls -l "$out"
