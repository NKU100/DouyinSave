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

run_module_probe() {
  local expected="$1" output
  shift
  output="$(adb shell am instrument -w -r "$@" "$package.test/$package.CompatibilityProbe")"
  output="${output//$'\r'/}"
  printf '%s\n' "$output"
  if grep -Fqx 'INSTRUMENTATION_RESULT: stream=DOUYINSAVE_MEDIA_FAILED' <<< "$output"; then return 21; fi
  if grep -Fqx 'INSTRUMENTATION_RESULT: stream=DOUYINSAVE_BINDING_FAILED' <<< "$output"; then return 22; fi
  grep -Fqx "INSTRUMENTATION_RESULT: stream=$expected" <<< "$output"
  grep -Fqx 'INSTRUMENTATION_CODE: -1' <<< "$output"
}

adb install -r "$module"
adb install -r "$probe"
if [[ "${DOUYINSAVE_CHECK_MEDIA:-}" == true ]]; then
  run_module_probe DOUYINSAVE_MEDIA_PASSED -e media true
  if [[ -n "${GITHUB_STEP_SUMMARY:-}" ]]; then
    printf '相册保存回归通过，已验证截断视频和纯音频换源、全部地址无效时清理记录。\n\n' >> "$GITHUB_STEP_SUMMARY"
  fi
fi
for apk; do
  echo "Checking production binding against $(basename "$apk")"
  adb shell -T "run-as $package sh -c 'mkdir -p files && rm -f files/candidate.apk &&
    cat > files/candidate.apk && chmod 400 files/candidate.apk'" < "$apk"
  run_module_probe DOUYINSAVE_BINDING_MATCHED
done

if [[ -n "${GITHUB_STEP_SUMMARY:-}" ]]; then
  python3 - "$@" >> "$GITHUB_STEP_SUMMARY" <<'PY'
import os
import sys
from scripts.regression import coverage_summary

code = os.environ.get("DOUYINSAVE_CANDIDATE_CODE")
paths = [f"douyin-{code}.apk" if code and path.endswith("/douyin.apk") else path for path in sys.argv[1:]]
print(coverage_summary(paths))
PY
fi
