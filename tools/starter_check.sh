#!/bin/sh
# Copies starter/ to a new folder and builds it there, as a user would, but against the last commit of this
# repository and not against a published version. So it works before a release.
#
#     sh tools/starter_check.sh [WALLET]
#
# With a wallet it also runs the program, which uses the network. BLOOD names the blood to use.
set -eu
blood=${BLOOD:-blood}
here=$(cd "$(dirname "$0")/.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
tag=$(sed -n 's/.*tag: "\(v[0-9.]*\)", path: "core".*/\1/p' "$here/starter/package.blood")
git clone -q "$here" "$work/blood-solana"
git -C "$work/blood-solana" tag -f "$tag" >/dev/null
cp -R "$here/starter" "$work/app"
cd "$work/app"
sed "s#https://github.com/emberet/blood-solana.git#file://$work/blood-solana#" package.blood > changed && mv changed package.blood
export BLOOD_PKG_ALLOW_LOCAL=1
$blood pkg lock
$blood check
$blood test
if [ $# -gt 0 ]; then $blood run -- "$1"; fi
