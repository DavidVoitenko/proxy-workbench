#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
set -euo pipefail
cd "$(dirname "$0")/../../.."
export DEVELOPER_DIR="${DEVELOPER_DIR:-/Applications/Xcode.app/Contents/Developer}"
SHOTS_DIR="${SHOTS_DIR:-$PWD/.loop/shots}"
RUNNER_TEMP="$(mktemp -d "${RUNNER_TEMP:-${TMPDIR:-/tmp}}/pw-ios.XXXXXX")"
mkdir -p "$SHOTS_DIR"
xcrun swiftc native/ios-vpn/scripts/check_shots.swift -o "$RUNNER_TEMP/check-shots"
RUNTIME="$(xcrun simctl list runtimes -j | python3 -I -c 'import json,sys; print(max((r for r in json.load(sys.stdin)["runtimes"] if r.get("isAvailable") and r["name"].startswith("iOS ")), key=lambda r: tuple(map(int,r["version"].split("."))))["identifier"])')"
UDID=""
test_result=0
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
  local file="$SHOTS_DIR/$device-$screen-$lang-$theme-$size.png"
  local bundle=org.proxyworkbench.vpn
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
  type="$(xcrun simctl list devicetypes -j | python3 -I -c 'import json,sys; print(next(d["name"] for d in reversed(json.load(sys.stdin)["devicetypes"]) if d["name"] in ("iPhone 18 Pro", "iPhone 17 Pro", "iPhone 16 Pro")))')"
  if [[ "$device" == se ]]; then type="iPhone SE (3rd generation)"; fi
  if [[ "$device" == ipad ]]; then type="iPad Pro 11-inch (M4)"; fi
  UDID="$(xcrun simctl create "pw-ios-$device" "$type" "$RUNTIME")"
  echo "Created own pw-ios-$device ($type) $UDID"
  xcrun simctl boot "$UDID"
  xcrun simctl bootstatus "$UDID" -b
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
  capture home-on ru dark xx-large
  capture more en light xx-large
  cleanup
done
"$RUNNER_TEMP/check-shots" "$SHOTS_DIR"/*.png
exit "$test_result"
