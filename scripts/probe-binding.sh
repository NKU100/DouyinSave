#!/usr/bin/env bash
set -euo pipefail

package=io.github.nku100.douyinsave
apk="${1:?Pass the verified candidate APK}"
adb install -r app/build/outputs/apk/debug/app-debug.apk
adb install -r app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
adb shell -T "run-as $package sh -c 'mkdir -p files && rm -f files/candidate.apk &&
  cat > files/candidate.apk && chmod 400 files/candidate.apk'" < "$apk"
output="$(adb shell am instrument -w -r "$package.test/$package.CompatibilityProbe")"
printf '%s\n' "$output"
printf '%s\n' "$output" | tr -d '\r' | grep -qx 'INSTRUMENTATION_RESULT: stream=DOUYINSAVE_BINDING_MATCHED'
printf '%s\n' "$output" | tr -d '\r' | grep -qx 'INSTRUMENTATION_CODE: -1'
