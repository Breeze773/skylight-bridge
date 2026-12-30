#!/usr/bin/env bash

set -euo pipefail

mkdir -p artifacts

# Validate the emulator using our existing smoke test.
bash tests/e2e/android/emulator_smoke_test.sh

# Validate Appium prerequisites.
appium driver doctor uiautomator2

# Start the Appium server.
appium --address 127.0.0.1 --port 4723 \
    > artifacts/appium-server.log 2>&1 &

APPIUM_PID=$!

cleanup() {
    status=$?

    if [ "$status" -ne 0 ]; then
        adb -e exec-out screencap -p \
            > artifacts/appium-failure.png || true

        adb -e logcat -d -t 1000 \
            > artifacts/android-logcat.log || true
    fi

    echo "Stopping Appium server"

    kill "$APPIUM_PID" 2>/dev/null || true
    wait "$APPIUM_PID" 2>/dev/null || true

    exit "$status"
}

trap cleanup EXIT

echo "Waiting for Appium server readiness"

READY=false

for attempt in $(seq 1 30); do

    if curl -fsS --max-time 2 \
        http://127.0.0.1:4723/status 2>/dev/null |
        python -c 'import json, sys; sys.exit(0 if json.load(sys.stdin)["value"]["ready"] else 1)' \
        2>/dev/null; then

        READY=true
        break
    fi

    sleep 1

done

if [ "$READY" != "true" ]; then
    echo "FAIL: Appium server did not become ready"
    tail -n 100 artifacts/appium-server.log
    exit 1
fi

export ANDROID_E2E_TESTS=1
export ANDROID_E2E_UDID="$(adb -e get-serialno | tr -d '\r')"

echo "Target emulator: $ANDROID_E2E_UDID"

python -m unittest \
    tests.e2e.android.test_appium_smoke -v

echo "PASS: Appium UI smoke test"