---
layout: guide
lang: en
title: "iPhone and iPad app (developer guide)"
description: "Source code, pinned tunnel cores, local builds, simulator tests and release checklist for the iOS and iPadOS app."
entrance: open
order: 43
---

# iPhone and iPad app (developer guide)

[Русский](ios-app.ru.md) · [Connect an iPhone: three ways](../start/phone-iphone.md)

The source code for the Proxy Workbench app for iPhone and iPad lives in `native/ios-vpn/`. It is a standalone SwiftUI app with a `NetworkExtension` Packet Tunnel Extension. It is not published in the App Store yet: publication needs a paid Apple Developer organization account.

## What the app includes

- One large button, country choice, connection state, session timer, speed chart, and dark/light themes matching the Android app.
- Support for iPhone and iPad (`NavigationSplitView` on wide screens), VoiceOver labels, and 24 languages generated from the Android XML strings.
- Signed open server lists (`fresh.json`, `fresh.txt`, and `servers/XX.txt`): mirror downloads are checked with Ed25519 signatures and 50-line SHA-256 block hashes, using the same keys and rules as Android and desktop.
- Own server links (`vless://`, `vmess://`, `trojan://`, `ss://`, `socks5://`, `http://`, `host:port:user:pass`), `https://` subscriptions, file import, and QR code scanning.
- Exit and site certificate checks before showing "Connected", automatic switching when a server fails or shows a forged certificate, **Always via VPN (On Demand)**, and **Protect on disconnect** (`includeAllNetworks` and `enforceRoutes`).

## Cores and licenses

- Our app and extension code use `GPL-3.0-only` with the Apple App Store additional permission (`native/ios-vpn/APP_STORE_EXCEPTION.md`).
- The tunnel combines `XTLS/libXray` (`Xray-core`, `MPL-2.0`) and `heiher/hev-socks5-tunnel` (`MIT`), pinned by version, commit, and SHA-256 in `native/ios-vpn/deps.json`.
- Memory settings (`GOMEMLIMIT=30MiB`, `GOGC=20`, compact `hev-socks5-tunnel` buffers) keep the extension within Apple's 50 MB memory limit.

## Build and test locally

The Xcode project (`native/ios-vpn/WorkbenchVPN.xcodeproj`) is maintained by hand using Xcode 16 synchronized folders, with no `xcodegen` needed.

1. Sync the 24 `.lproj` string files from Android resources:

   ```bash
   python3 native/ios-vpn/scripts/sync_l10n.py
   plutil -lint native/ios-vpn/Resources/*.lproj/Localizable.strings
   ```

2. Run the pure-Swift unit tests on macOS (works even without a Simulator runtime):

   ```bash
   native/ios-vpn/scripts/run_host_tests.sh
   ```

3. Build for iOS Simulator without signing (uses `StubCore`):

   ```bash
   DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer xcodebuild \
     -project native/ios-vpn/WorkbenchVPN.xcodeproj \
     -scheme WorkbenchVPN \
     -sdk iphonesimulator \
     -destination 'generic/platform=iOS Simulator' \
     -derivedDataPath "$TMPDIR/pw-ios-dd" \
     CODE_SIGNING_ALLOWED=NO \
     build-for-testing
   ```

4. Build the pinned native cores (`LibXray.xcframework` and `HevSocks5Tunnel.xcframework`):

   ```bash
   native/ios-vpn/scripts/build_cores.sh
   ```

## Automated builds in GitHub

The workflow `.github/workflows/ios-app.yml` runs on `macos-15`:

- checks `tests/project/test_ios_app.py` and all 24 localization files;
- creates a temporary `pw-ios` simulator, runs all XCTests, captures screenshots, and removes the simulator;
- builds the pinned native cores, archives an unsigned `.xcarchive` and `.ipa`, and uploads them as workflow artifacts.

## What is needed for the App Store

To sign and publish the app, the project owner needs:

1. A paid Apple Developer Program organization account.
2. App IDs `org.proxyworkbench.vpn` and `org.proxyworkbench.vpn.tunnel` with **Network Extensions (Packet Tunnel)** and **App Groups (`group.org.proxyworkbench.vpn`)** enabled.
3. Distribution certificates and App Store provisioning profiles for both targets.
4. Privacy disclosure and export compliance review before submission.

See `native/ios-vpn/README.md` for the full checklist.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
