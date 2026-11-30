#!/usr/bin/env bash
set -euo pipefail

package=io.github.nku100.douyinsave
module="${1:?Pass the module APK}"
probe="${2:?Pass the instrumented probe APK}"
shift 2
if (( $# == 0 )); then
  echo 'Pass one or more verified Douyin regression APKs.' >&2
  exit 2
fi

adb install -r "$module"
adb install -r "$probe"
for apk; do
  echo "Checking production binding against $(basename "$apk")"
  adb shell -T "run-as $package sh -c 'mkdir -p files && rm -f files/candidate.apk &&
    cat > files/candidate.apk && chmod 400 files/candidate.apk'" < "$apk"
  output="$(adb shell am instrument -w -r "$package.test/$package.CompatibilityProbe")"
  printf '%s\n' "$output"
  printf '%s\n' "$output" | tr -d '\r' | grep -qx 'INSTRUMENTATION_RESULT: stream=DOUYINSAVE_BINDING_MATCHED'
  printf '%s\n' "$output" | tr -d '\r' | grep -qx 'INSTRUMENTATION_CODE: -1'
done
