#!/bin/sh
# mee-pdn's graph-query-engine tests, at the commit pins.env names, linked
# against an unpacked release archive instead of the release mee-pdn's
# configuration names: what a release has to pass before it is drafted.
# Runs where the archive's code runs, the build machine.
#
#   sh scripts/check-mee-pdn.sh <unpacked archive directory>
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
. "$root/pins.env"
archive=$(cd "${1:?an unpacked archive directory}" && pwd)
[ -f "$archive/liblbug.a" ] || { echo "no liblbug.a in $archive" >&2; exit 1; }

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
git -C "$work" init -q mee-pdn
cd "$work/mee-pdn"
git fetch -q --depth 1 https://github.com/MeeFoundation/mee-pdn "$MEE_PDN_COMMIT"
git checkout -q FETCH_HEAD

export LBUG_LIBRARY_DIR="$archive" LBUG_INCLUDE_DIR="$archive"
if [ "$(uname -s)" = Darwin ]; then
  OPENSSL_DIR="$(brew --prefix openssl@3)"
  # Linked for the macOS the archive is built for, or the linker warns once
  # for every object in it.
  export OPENSSL_DIR MACOSX_DEPLOYMENT_TARGET
fi
cargo test -p graph-query-engine --release --locked
