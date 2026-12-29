#!/usr/bin/env bash

set -euo pipefail

echo "Connected Android devices:"
adb devices -l

BOOT_COMPLETED=$(adb -e shell getprop sys.boot_completed | tr -d '\r')
API_LEVEL=$(adb -e shell getprop ro.build.version.sdk | tr -d '\r')
ARCHITECTURE=$(adb -e shell getprop ro.product.cpu.abi | tr -d '\r')

echo "Boot completed: $BOOT_COMPLETED"
echo "Android API level: $API_LEVEL"
echo "Architecture: $ARCHITECTURE"

test "$BOOT_COMPLETED" = "1"
test "$API_LEVEL" = "35"
test "$ARCHITECTURE" = "x86_64"

mkdir -p artifacts

adb -e exec-out screencap -p > artifacts/android-emulator.png

test -s artifacts/android-emulator.png

echo "PASS: Android emulator smoke test"