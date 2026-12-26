#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
set -euo pipefail
cd "$(dirname "$0")/../../.."
export DEVELOPER_DIR="${DEVELOPER_DIR:-/Applications/Xcode.app/Contents/Developer}"
SHOTS_DIR="${SHOTS_DIR:-$PWD/.loop/shots}"
RUNNER_TEMP="$(mktemp -d "${RUNNER_TEMP:-${TMPDIR:-/tmp}}/pw-ios.XXXXXX")"
mkdir -p "$SHOTS_DIR"
xcrun swiftc native/ios-vpn/scripts/check_shots.swift -o "$RUNNER_TEMP/check-shots"
SDK_VERSION="$(xcrun --sdk iphonesimulator --show-sdk-version)"
RUNTIME="$(xcrun simctl list runtimes -j | python3 -I -c '
import json,sys
sdk=sys.argv[1]
available=[r for r in json.load(sys.stdin)["runtimes"] if r.get("isAvailable") and r["name"].startswith("iOS ")]
print(max(available, key=lambda r: (r["version"] == sdk, tuple(map(int,r["version"].split(".")))))["identifier"])
' "$SDK_VERSION")"
echo "Simulator SDK $SDK_VERSION, runtime $RUNTIME"
# iOS 18.4 moved the Swift overlay into WebKit. New simulators lack the old dylib.
# Only set the deployment target for these simulator builds, never for the IPA.
sim_target=""
case "$RUNTIME" in
  *iOS-17-*|*iOS-18-[0-3]) ;;
  *) sim_target=IPHONEOS_DEPLOYMENT_TARGET=18.4 ;;
esac
UDID=""
test_result=0
bounded() {
  python3 -I -c 'import subprocess,sys; subprocess.run(sys.argv[1:], timeout=420, check=True)' "$@"
}
cleanup() {
  if [[ -n "$UDID" ]]; then
    if [[ "${GITHUB_ACTIONS:-}" == true && ("$test_result" != 0 || "$1" != 0) ]]; then
      python3 -I -c 'import subprocess,sys; subprocess.run(sys.argv[1:], timeout=35, check=True)' \
        xcrun simctl spawn "$UDID" log show --last 5m --style compact \
        --predicate 'process == "WorkbenchBrowser" OR eventMessage CONTAINS "org.proxyworkbench.browser"' \
        | grep -Ei 'fatal|crash|termination|error|exited|exception|denied|abort|dyld|signal' | tail -24 || true
      python3 -I - <<'PY' || true
import json
from pathlib import Path
reports = (Path.home() / "Library/Logs/DiagnosticReports").glob("WorkbenchBrowser*.ips")
for path in sorted(reports)[-2:]:
    if path.stat().st_size > 8_000_000:
        continue
    with path.open() as stream:
        stream.readline()
        crash = json.load(stream)
    for key in ("exception", "termination", "asi", "lastExceptionBacktrace"):
        print(key, str(crash.get(key))[:1200])
    for thread in crash.get("threads", []):
        if thread.get("triggered"):
            print([frame.get("symbol", frame.get("imageOffset")) for frame in thread.get("frames", [])[:18]])
PY
    fi
    xcrun simctl shutdown "$UDID" || true
    xcrun simctl delete "$UDID"
    UDID=""
  fi
}
trap 'cleanup $?' EXIT
capture() {
  local screen="$1" lang="$2" theme="$3" size="${4:-large}"
  local target="${5:-vpn}"
  local file="$SHOTS_DIR/$device-$target-$screen-$lang-$theme-$size.png"
  local bundle="org.proxyworkbench.$target"
  local light=""
  if [[ "$theme" == light ]]; then light=--light; fi
  if [[ "$size" != large ]]; then
    xcrun simctl ui "$UDID" content_size "$size" || xcrun simctl ui "$UDID" content_size extra-extra-large
  fi
  local nonce marker
  nonce="$(uuidgen)"
  marker="$(xcrun simctl get_app_container "$UDID" "$bundle" data)/Documents/screen-ready"
  xcrun simctl launch --terminate-running-process --stderr="$RUNNER_TEMP/launch.log" "$UDID" "$bundle" --screen "$screen" --capture "$nonce" ${light:+"$light"} -AppleLanguages "($lang)" -AppleLocale "$lang" || {
    tail -40 "$RUNNER_TEMP/launch.log" || true
    return 1
  }
  # A screenshot of SpringBoard can pass the colour check if the app hasn't opened.
  for attempt in {1..100}; do
    if [[ -f "$marker" ]] && grep -Fqx "$nonce" "$marker"; then break; fi
    sleep 0.25
  done
  if ! grep -Fqx "$nonce" "$marker"; then
    echo "$bundle failed to show $screen"
    tail -40 "$RUNNER_TEMP/launch.log" || true
    return 1
  fi
  for attempt in {1..10}; do
    sleep 2
    xcrun simctl io "$UDID" screenshot "$file"
    if "$RUNNER_TEMP/check-shots" "$file"; then
      xcrun simctl terminate "$UDID" "$bundle"
      return
    fi
    echo "Waiting for $screen ($attempt)"
  done
  return 1
}
for device in iphone ipad se; do
  case "$RUNTIME" in
    *iOS-27-*) type="iPhone 18 Pro" ;;
    *iOS-26-*) type="iPhone 17 Pro" ;;
    *iOS-17-*) type="iPhone 15 Pro" ;;
    *) type="iPhone 16 Pro" ;;
  esac
  if [[ "$device" == se ]]; then type="iPhone SE (3rd generation)"; fi
  if [[ "$device" == ipad ]]; then type="iPad Pro 11-inch (M4)"; fi
  UDID="$(xcrun simctl create "pw-ios-$device" "$type" "$RUNTIME")"
  echo "Created own pw-ios-$device ($type) $UDID"
  # Bound boot even if the simulator service hangs.
  bounded xcrun simctl boot "$UDID"
  bounded xcrun simctl bootstatus "$UDID" -b
  if [[ "$device" == iphone ]]; then
    xcodebuild build -jobs 2 \
      -project native/ios-vpn/WorkbenchVPN.xcodeproj \
      -scheme WorkbenchBrowser -configuration Debug \
      -destination "id=$UDID" -derivedDataPath "$RUNNER_TEMP/dd-browser" CODE_SIGNING_ALLOWED=NO ENABLE_DEBUG_DYLIB=NO \
      ${sim_target:+"$sim_target"}
    if [[ -n "$sim_target" ]]; then
      xcrun otool -L "$RUNNER_TEMP/dd-browser/Build/Products/Debug-iphonesimulator/WorkbenchBrowser.app/WorkbenchBrowser" > "$RUNNER_TEMP/linked.txt"
      if grep -F 'libswiftWebKit.dylib' "$RUNNER_TEMP/linked.txt"; then exit 1; fi
    fi
  fi
  xcrun simctl install "$UDID" "$RUNNER_TEMP/dd-browser/Build/Products/Debug-iphonesimulator/WorkbenchBrowser.app"
  if [[ "$device" == iphone ]]; then
    python3 native/ios-vpn/scripts/browser_probe.py "$UDID" "$SHOTS_DIR" || test_result=$?
  fi
  capture home-off ru dark large browser
  capture home-on en light large browser
  capture browser fa dark large browser
  capture browser ru light large browser
  capture countries ru dark large browser
  capture more ru dark large browser
  if [[ "$device" == iphone ]]; then
    xcodebuild test -jobs 2 \
      -project native/ios-vpn/WorkbenchVPN.xcodeproj \
      -scheme WorkbenchVPN -configuration Debug \
      -destination "id=$UDID" -parallel-testing-enabled NO \
      -derivedDataPath "$RUNNER_TEMP/dd-sim" CODE_SIGNING_ALLOWED=NO \
      ${sim_target:+"$sim_target"} || test_result=$?
  fi
  xcrun simctl install "$UDID" "$RUNNER_TEMP/dd-sim/Build/Products/Debug-iphonesimulator/WorkbenchVPN.app"
  for screen in home-off home-on countries own more; do
    capture "$screen" ru dark
    capture "$screen" en light
  done
  capture home-on fa dark
  capture countries fa light
  if [[ "$device" == iphone ]]; then
    for screen in connecting failed offline switched; do
      capture "$screen" ru dark
    done
  fi
  capture home-on fa light xx-large browser
  capture home-on ru dark xx-large
  capture more en light xx-large
  cleanup 0
done
"$RUNNER_TEMP/check-shots" "$SHOTS_DIR"/*.png
exit "$test_result"
