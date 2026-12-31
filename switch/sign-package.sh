#!/bin/sh
# Sign the files the release build produced, so the install tool can tell they were made by it.
#
#   NXRAY_SIGNING_KEY=<private key file> sh switch/sign-package.sh <output folder>
#
# Writes nxray-switch.tgz.sig and nxray-switch.sh.sig beside the files (an ECDSA P-256 signature
# over the file's SHA-256, which the switch's OpenSSL 1.0.2 can check), then checks both against the
# public key built into the tool, so a key that does not belong to it stops the release here.
# NXRAY_TOOL names another copy of the tool to read the public key from (the tests use it).
set -eu
cd "$(dirname "$0")/.."
out=${1:?output folder}
key=${NXRAY_SIGNING_KEY:?NXRAY_SIGNING_KEY must name the private key file}
tool=${NXRAY_TOOL:-switch/nxray-switch.sh}
[ -f "$key" ] || {
    echo "no private key at $key" >&2; exit 1
}

pub=$(mktemp)
trap 'rm -f "$pub"' EXIT
sed -n '/^-----BEGIN PUBLIC KEY-----$/,/^-----END PUBLIC KEY-----$/p' "$tool" >"$pub"
grep -q 'END PUBLIC KEY' "$pub" || {
    echo "no public key found in $tool" >&2; exit 1
}

for name in nxray-switch.tgz nxray-switch.sh; do
    openssl dgst -sha256 -sign "$key" -out "$out/$name.sig" "$out/$name"
    openssl dgst -sha256 -verify "$pub" -signature "$out/$name.sig" "$out/$name" >/dev/null \
        || {
            rm -f "$out/$name.sig"
            echo "the signature of $name does not match the public key in $tool" >&2; exit 1
        }
done
echo "signed nxray-switch.tgz and nxray-switch.sh"
