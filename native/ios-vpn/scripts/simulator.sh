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
UDID=""
test_result=0
bounded() {
  python3 -I -c 'import subprocess,sys; subprocess.run(sys.argv[1:], timeout=180, check=True)' "$@"
}
cleanup() {
  if [[ -n "$UDID" ]]; then
    xcrun simctl shutdown "$UDID" || true
    xcrun simctl delete "$UDID"
    UDID=""
  fi
}
trap cleanup EXIT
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
  xcrun simctl launch --terminate-running-process "$UDID" "$bundle" --screen "$screen" ${light:+"$light"} -AppleLanguages "($lang)" -AppleLocale "$lang"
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
      -destination "id=$UDID" -derivedDataPath "$RUNNER_TEMP/dd-browser" CODE_SIGNING_ALLOWED=NO
  fi
  xcrun simctl install "$UDID" "$RUNNER_TEMP/dd-browser/Build/Products/Debug-iphonesimulator/WorkbenchBrowser.app"
  if [[ "$device" == iphone ]]; then
    python3 native/ios-vpn/scripts/browser_probe.py "$UDID" "$SHOTS_DIR" || test_result=$?
  fi
  capture home-off ru dark large browser
  capture home-on en light large browser
  capture browser fa dark large browser
  capture browser ru light large browser
  capture more ru dark large browser
  if [[ "$device" == iphone ]]; then
    xcodebuild test -jobs 2 \
      -project native/ios-vpn/WorkbenchVPN.xcodeproj \
      -scheme WorkbenchVPN -configuration Debug \
      -destination "id=$UDID" -parallel-testing-enabled NO \
      -derivedDataPath "$RUNNER_TEMP/dd-sim" CODE_SIGNING_ALLOWED=NO || test_result=$?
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
  cleanup
done
"$RUNNER_TEMP/check-shots" "$SHOTS_DIR"/*.png
exit "$test_result"
