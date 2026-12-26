#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
# Compiles Shared/*.swift + pure logic XCTests as a macOS command-line test runner
# for fast local verification when no iOS Simulator runtime is installed.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WORK="${TMPDIR:-/tmp}/pw-ios-host-tests-$$"
mkdir -p "$WORK"
trap 'rm -rf "$WORK"' EXIT

DEV_DIR="${DEVELOPER_DIR:-/Applications/Xcode.app/Contents/Developer}"
export DEVELOPER_DIR="$DEV_DIR"

# Compile Shared module into WORK/WorkbenchVPN.swiftmodule + lib
swiftc -parse-as-library \
  -emit-module -emit-library \
  -module-name WorkbenchVPN \
  -enable-testing \
  -swift-version 5 \
  -o "$WORK/libWorkbenchVPN.dylib" \
  -emit-module-path "$WORK/WorkbenchVPN.swiftmodule" \
  "$ROOT"/Shared/*.swift

# Build XCTest bundle using Xcode's macOS XCTest Swift overlay.
XCTEST_FW="$DEV_DIR/Platforms/MacOSX.platform/Developer/Library/Frameworks"
XCTEST_LIB="$DEV_DIR/Platforms/MacOSX.platform/Developer/usr/lib"
XCTEST_BIN="$DEV_DIR/Platforms/MacOSX.platform/Developer/usr/bin"

mkdir -p "$WORK/WorkbenchVPNTests.xctest/Contents/MacOS"
mkdir -p "$WORK/WorkbenchVPNTests.xctest/Contents/Resources"
cp -R "$ROOT/Tests/Fixtures" "$WORK/WorkbenchVPNTests.xctest/Contents/Resources/Fixtures"

swiftc -Xlinker -bundle \
  -module-name WorkbenchVPNTests \
  -I "$WORK" \
  -I "$XCTEST_LIB" \
  -L "$WORK" -lWorkbenchVPN \
  -F "$XCTEST_FW" \
  -L "$XCTEST_LIB" \
  -Xlinker -rpath -Xlinker "$WORK" \
  -Xlinker -rpath -Xlinker "$XCTEST_FW" \
  -Xlinker -rpath -Xlinker "$XCTEST_LIB" \
  -swift-version 5 \
  -o "$WORK/WorkbenchVPNTests.xctest/Contents/MacOS/WorkbenchVPNTests" \
  "$ROOT/Tests/BrowserPolicyTests.swift" \
  "$ROOT/Tests/SignedListVerifierTests.swift" \
  "$ROOT/Tests/FreshCatalogTests.swift" \
  "$ROOT/Tests/ShareLinkParserTests.swift" \
  "$ROOT/Tests/FailoverAndVerificationTests.swift"

cat > "$WORK/WorkbenchVPNTests.xctest/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleExecutable</key><string>WorkbenchVPNTests</string>
  <key>CFBundleIdentifier</key><string>org.proxyworkbench.vpn.hosttests</string>
  <key>CFBundleName</key><string>WorkbenchVPNTests</string>
  <key>CFBundlePackageType</key><string>BNDL</string>
</dict>
</plist>
PLIST

xcrun xctest "$WORK/WorkbenchVPNTests.xctest"
