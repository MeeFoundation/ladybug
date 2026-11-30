#!/bin/sh
# mee-pdn's graph-query-engine tests, at the commit pins.env names, built for
# an Android ABI against an unpacked release archive and run over adb on the
# device adb talks to (ANDROID_SERIAL picks one): a phone for arm64-v8a, the
# emulator scripts/android-emulator.sh starts for x86_64. Needs the NDK
# (ANDROID_NDK_HOME) and cargo-ndk.
#
#   sh scripts/check-mee-pdn-android.sh <unpacked archive directory> <arm64-v8a | x86_64>
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
. "$root/pins.env"
archive=$(cd "${1:?an unpacked archive directory}" && pwd)
abi="${2:?an Android ABI: arm64-v8a or x86_64}"
: "${ANDROID_NDK_HOME:?set it to NDK $ANDROID_NDK_VERSION}"
[ -f "$archive/liblbug.a" ] || { echo "no liblbug.a in $archive" >&2; exit 1; }
case "$abi" in
  arm64-v8a) triple=aarch64-linux-android ;;
  x86_64)    triple=x86_64-linux-android ;;
  *) echo "no Android target for $abi" >&2; exit 1 ;;
esac
device_dir=/data/local/tmp/lbug-check

work=$(mktemp -d)
trap 'adb shell rm -rf "$device_dir" > /dev/null 2>&1 || true; rm -rf "$work"' EXIT
git -C "$work" init -q mee-pdn
cd "$work/mee-pdn"
git fetch -q --depth 1 https://github.com/MeeFoundation/mee-pdn "$MEE_PDN_COMMIT"
git checkout -q FETCH_HEAD

# OPENSSL_DIR too: without it the lbug crate puts the build machine's
# library directories on the link, ahead of the NDK's.
LBUG_LIBRARY_DIR="$archive" LBUG_INCLUDE_DIR="$archive" OPENSSL_DIR="$archive" \
  CARGO_TARGET_DIR="$work/target" \
  cargo ndk -t "$abi" -P "$ANDROID_API" test -p graph-query-engine --release --locked --no-run
# The target directory is this run's own, so every executable in it without
# an extension is one of the crate's test binaries.
tests=$(find "$work/target/$triple/release/deps" -maxdepth 1 -type f -perm -u+x ! -name '*.*' | sort)
[ -n "$tests" ] || { echo "the build left no test executable" >&2; exit 1; }

libcxx="$(ls -d "$ANDROID_NDK_HOME"/toolchains/llvm/prebuilt/*/sysroot/usr/lib | head -1)/$triple/libc++_shared.so"
adb shell "rm -rf $device_dir && mkdir -p $device_dir/tmp"
adb push "$libcxx" "$device_dir/" > /dev/null
failed=0
for test in $tests; do
  name=$(basename "$test")
  adb push "$test" "$device_dir/" > /dev/null
  # adb's own exit status is not the test's on every Android version, so the
  # device prints it.
  status=$(adb shell "cd $device_dir && TMPDIR=$device_dir/tmp LD_LIBRARY_PATH=$device_dir ./$name --test-threads=2 > out.txt 2>&1; echo \$?" | tr -d '\r')
  adb shell "cat $device_dir/out.txt" | tr -d '\r' | grep -E '^test result|^test .* FAILED|panicked' | sed "s/^/${name%-*}: /"
  [ "$status" = 0 ] || { echo "${name%-*}: exit status $status" >&2; failed=1; }
done
exit "$failed"
