#!/bin/sh
# Starts an x86_64 Android emulator at the API level the archives claim
# (ANDROID_API in pins.env), without a window, and waits until it has booted.
# Needs KVM and the Android SDK (ANDROID_HOME) with its command-line tools;
# installs the emulator and the system image through sdkmanager. The emulator
# keeps running; `adb emu kill` stops it.
#
#   sh scripts/android-emulator.sh
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
. "$root/pins.env"
: "${ANDROID_HOME:?set it to the Android SDK}"
image="system-images;android-$ANDROID_API;default;x86_64"
tools="$ANDROID_HOME/cmdline-tools/latest/bin"

yes | "$tools/sdkmanager" --licenses > /dev/null 2>&1 || true
"$tools/sdkmanager" --install emulator platform-tools "$image" > /dev/null
echo no | "$tools/avdmanager" create avd --force --name lbug-check --package "$image" > /dev/null

"$ANDROID_HOME/emulator/emulator" -avd lbug-check -no-window -no-audio -no-boot-anim \
  -no-snapshot -gpu swiftshader_indirect -memory 4096 -accel on \
  > "${RUNNER_TEMP:-/tmp}/emulator.log" 2>&1 &

adb wait-for-device
waited=0
until [ "$(adb shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')" = 1 ]; do
  [ "$waited" -lt 600 ] || { echo "the emulator did not boot in 600 s" >&2; tail -20 "${RUNNER_TEMP:-/tmp}/emulator.log" >&2; exit 1; }
  sleep 5
  waited=$((waited + 5))
done
echo "emulator booted: Android $(adb shell getprop ro.build.version.release | tr -d '\r'), API $(adb shell getprop ro.build.version.sdk | tr -d '\r'), $(adb shell getprop ro.product.cpu.abi | tr -d '\r')"
