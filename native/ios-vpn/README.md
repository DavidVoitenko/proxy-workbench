# Workbench VPN for iPhone and iPad

SwiftUI application with a `NetworkExtension` Packet Tunnel Extension (`org.proxyworkbench.vpn` and `org.proxyworkbench.vpn.tunnel`).

## Licensing

- App, shared code, and extension: `GPL-3.0-only WITH App-Store-exception` ([LICENSE](LICENSE), [APP_STORE_EXCEPTION.md](APP_STORE_EXCEPTION.md)).
- Tunnel cores (pinned in [deps.json](deps.json), see [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)):
  - `XTLS/libXray` + `XTLS/Xray-core` (`MPL-2.0`)
  - `heiher/hev-socks5-tunnel` (`MIT`)

Both core licenses permit App Store distribution alongside our GPLv3 Section 7 additional permission.

## Architecture

| Folder | Purpose |
| --- | --- |
| `Shared/` | Pure-Swift domain logic shared by the app and extension: `Core` protocol + `StubCore`, `SignedListVerifier` (Ed25519 + 50-line block hashes matching Android `engine/signed.go`), `FreshCatalog`, `ShareLinkParser`, `XrayConfigBuilder`, `VPNProfileConfigurator`, `FailoverEngine`, `ConnectionManager`, `EncryptedStore`, `L10n`. |
| `App/` | SwiftUI interface matching the Android visual style (dark and light themes, iPhone floating tab bar, iPad `NavigationSplitView`, VoiceOver, QR camera + photo picker). |
| `TunnelExtension/` | `PacketTunnelProvider` enforcing `GOMEMLIMIT=30MiB`, `GOGC=20`, and tuned `hev-socks5-tunnel` buffers for the 50 MB iOS Network Extension limit. `RealTunnelCore` wraps `LibXrayInvoke` (`apiVersion: 3`) and `hev_socks5_tunnel_main_from_str`. |
| `Resources/` | `Assets.xcassets` plus 24 `.lproj/Localizable.strings` generated from `native/android-vpn/res/values*` by `scripts/sync_l10n.py`. |
| `Tests/` | XCTests covering signature checks, `fresh.json`, link parsing, exit/certificate verification, failover, kill switch, On Demand rollback, and Simulator screenshot rendering. |
| `WorkbenchVPN.xcodeproj/` | Hand-written Xcode 16+ project (`objectVersion = 77`) using `PBXFileSystemSynchronizedRootGroup`. No `xcodegen` required. |

## Build and Test Locally

1. **Refresh localizations** from Android XML:
   ```bash
   python3 native/ios-vpn/scripts/sync_l10n.py
   plutil -lint native/ios-vpn/Resources/*.lproj/Localizable.strings
   ```
2. **Run pure-Swift host unit tests** (works without an iOS Simulator runtime):
   ```bash
   native/ios-vpn/scripts/run_host_tests.sh
   ```
3. **Build for iOS Simulator / iOS device without signing** (uses `StubCore`):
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
4. **Build real native cores** (`LibXray.xcframework` + `HevSocks5Tunnel.xcframework`):
   ```bash
   native/ios-vpn/scripts/build_cores.sh
   ```
   Pass `-xcconfig native/ios-vpn/Config/CoreFrameworks.local.xcconfig` to `xcodebuild` to link the real cores into `WorkbenchVPNTunnel`.

## GitHub Actions CI

`.github/workflows/ios-app.yml` runs on `macos-15` to:
1. Run `tests/project/test_ios_app.py` and `plutil -lint` on all 24 localizations.
2. Create a disposable `pw-ios` simulator, run all XCTests, capture screenshots, and delete `pw-ios`.
3. Download and SHA-256-verify pinned `libXray` and `hev-socks5-tunnel`, build both XCFrameworks, and archive an unsigned `.xcarchive` and `.ipa` (`CODE_SIGNING_ALLOWED=NO`).

## Owner Release Checklist (Required Before App Store / TestFlight)

This repository does **not** include Apple credentials, certificates, or provisioning profiles. To sign and publish the app:

1. **Apple Developer Organization Account:** Enroll a paid Apple Developer Program organization account (D-U-N-S number required; VPN apps with `Network Extensions` are reviewed carefully and typically require an organization identity).
2. **Register App IDs** in Certificates, Identifiers & Profiles:
   - `org.proxyworkbench.vpn` (main app)
   - `org.proxyworkbench.vpn.tunnel` (Packet Tunnel Extension)
3. **Enable Capabilities / Entitlements** on both App IDs:
   - **Network Extensions** → `Packet Tunnel` (`com.apple.developer.networking.networkextension`: `packet-tunnel-provider`)
   - **App Groups** → `group.org.proxyworkbench.vpn` (`com.apple.security.application-groups`)
   - **Personal VPN** (optional companion if using system VPN settings)
   - **Keychain Sharing** (if sharing encrypted store items directly between app and extension)
4. **Certificates & Provisioning Profiles:** Create an Apple Distribution certificate and matching App Store provisioning profiles for both `org.proxyworkbench.vpn` and `org.proxyworkbench.vpn.tunnel`, then replace `CODE_SIGN_STYLE = Manual` settings in Xcode or CI secrets.
5. **App Store Connect & Export Compliance:**
   - Complete the privacy nutrition label and VPN disclosure text.
   - Review `ITSAppUsesNonExemptEncryption` in `App/Info.plist` for your distribution regions and legal counsel before submitting.
   - Verify the GPLv3 App Store additional permission (`APP_STORE_EXCEPTION.md`) matches every contributor's copyright notice.
6. **Device Testing:** Test memory footprint of `WorkbenchVPNTunnel` in Xcode Instruments on a physical iPhone (must stay below Apple's 50 MB jetsam limit) and test On Demand + `includeAllNetworks` / `enforceRoutes` on cellular and Wi-Fi transitions.
