#!/bin/sh
# OpenSSL 3 for one Android ABI, static, which LadybugDB needs and Android does
# not offer apps. Built by the openssl-src crate, the source and configuration
# Rust's own openssl crate builds with, through android/openssl, whose
# Cargo.lock fixes every crate the build runs. Installs into the directory given.
#
#   sh scripts/android-openssl.sh <directory> <arm64-v8a | x86_64>
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
. "$root/pins.env"
out="${1:?the directory to install OpenSSL into}"
abi="${2:?an Android ABI: arm64-v8a or x86_64}"
if [ -f "$out/lib/libssl.a" ] && [ -f "$out/lib/libcrypto.a" ]; then
  echo "OpenSSL for Android $abi: $out"
  exit 0
fi
project="$root/android/openssl"
grep -q "^openssl-src = \"=$OPENSSL_SRC_VERSION\"" "$project/Cargo.toml" || {
  echo "android/openssl/Cargo.toml does not pin openssl-src =$OPENSSL_SRC_VERSION (pins.env)" >&2
  exit 1
}
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
toolchain=$(sed -n 's/^channel = "\(.*\)"/\1/p' "$root/harness/rust-toolchain.toml")
(cd "$project" && RUSTUP_TOOLCHAIN="$toolchain" CARGO_TARGET_DIR="$work/target" \
  cargo ndk -t "$abi" -P "$ANDROID_API" build --release --locked)
built=$(find "$work/target" -path "*openssl-build/install" -type d | head -1)
mkdir -p "$out"
cp -R "$built/." "$out/"
# The license travels with the archive the library goes into.
license=$(find "$work/target" "${CARGO_HOME:-$HOME/.cargo}/registry/src" -path "*openssl-src-$OPENSSL_SRC_VERSION/openssl/LICENSE.txt" 2>/dev/null | head -1)
[ -n "$license" ] && cp "$license" "$out/LICENSE.txt"
echo "OpenSSL for Android $abi: $out"
