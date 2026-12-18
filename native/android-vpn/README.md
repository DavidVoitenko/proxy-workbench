# Workbench VPN for Android

Standalone GPL-3.0-only source project, package `org.proxyworkbench.vpn`.
The Russian-language app is for arm64-v8a devices running Android 10 or later.
It uses your own Trojan/TLS servers. It needs no desktop process, account,
subscription service or local proxy port. No signed release is included.

## Build and test

Use macOS or Linux x86-64 with Go 1.27.5, JDK 21, Python 3 and curl.
Put the tools on PATH and run this in the directory containing this README.

```sh
OUT_DIR="$(mktemp -d)" ./build.sh
```

The build downloads open-source tooling and Go modules. It prints the SHA-256
and absolute path of `workbench-vpn-arm64-unsigned.apk`. Keep OUT_DIR private.
Reusing the same directory caches the build tools. The default build creates
an unsigned file. Nothing is installed or uploaded. There is no publisher
key or debug keystore in this project.

* [Mihomo 1.19.35](https://github.com/MetaCubeX/mihomo/tree/v1.19.35)
  runs in the packaged arm64 process. The Android `cmfa` tag lets the app manage
  the TUN without reading Android's package database. The `with_gvisor` tag
  enables the userspace packet stack. Tailscale, ZeroTier and EasyTier are
  excluded. The build follows upstream's protobuf replacement and pins LZ4
  to v4.1.35 in place of its retracted v4.1.27.
* [miekg/dns v1.1.63](https://github.com/miekg/dns/tree/v1.1.63) implements
  the TCP DNS check. See `engine/go.mod` and `engine/go.sum` for direct and
  transitive dependencies and checksums. The build verifies the modules.
* The build script pins the [public API 35 stubs](https://android.googlesource.com/platform/prebuilts/sdk/+/3af7c93524be6f51e092b87b17f009f13ee98b43/35/public/)
  from AOSP, AAPT2 8.11.1-12782657 and D8 from R8 8.11.32 from Google Maven.
  Their URLs and SHA-256 values are in `build.sh`. No Android Studio, SDK
  manager, Gradle daemon or NDK is needed.

The script runs the input validator on the JVM and exercises descriptor
passing, Mihomo configuration and an encrypted Trojan/DNS exchange on
loopback. Incorrect server names and passwords must fail before recovery.
It verifies the APK archive, manifest, native architecture and alignment.
These checks don't establish that Android has routed device traffic.

### Build a disposable test APK

```sh
OUT_DIR="$(mktemp -d)" ./build.sh --test-only
```

This creates `workbench-vpn-arm64-test.apk` with the separate package ID
`org.proxyworkbench.vpn.test` and the Android
[`testOnly` flag](https://developer.android.com/guide/topics/manifest/application-element#testOnly).
Use JDK 21 with `keytool` on PATH. The test build pins Google's `apksig`
8.11.1, generates a disposable signing key in a temporary directory, and
[verifies the APK](https://developer.android.com/tools/apksigner) against
the test certificate using both v2 and v3. Checking v2 independently uses
a verifier range below API 28. The app still requires API 29 or later.
A new build has a different identity and cannot update a previous test
installation in place. Keep an independent copy of your own server settings
before uninstalling any test build. No release key is used.

On an authorized arm64 test device with Android 10 or later, use the
[Android Debug Bridge](https://developer.android.com/tools/adb#-t-option)
with the generated path. Never import real credentials for a test.

```sh
adb install -t /path/to/workbench-vpn-arm64-test.apk
```

## Import and connect

1. Put a plain ASCII text file on the device using a private transfer. It
   contains credentials. One to eight lines, LF or CRLF, 4,096 bytes total.
   Each server must have a different IPv4 and port pair. Use this syntax,
   substituting your actual values.

   ```text
   trojan://PASSWORD@IPV4:PORT?sni=DNS_NAME
   ```

   Use a public IPv4, port 1–65535 and a password of 12–128 ASCII letters,
   digits, underscores or hyphens. Use a lowercase DNS name matching the
   TLS certificate. Optional fields are `&security=tls` and `&type=tcp`.
   No labels, percent escapes, other settings or arbitrary profiles.
2. Tap **Открыть файл**. Check every server. Enter the public IPv4 of a DNS
   resolver you're authorized to use, reachable from your servers over both
   UDP and TCP port 53. Tap **Подтверждаю**. This replaces the whole pool.
   Remove the source file and other plaintext copies once import succeeds.
3. Choose a server. To allow backup servers for this session, check
   **Если проверка DNS не пройдёт…** before connecting. All listed servers
   are eligible, starting with the selected entry. To change this permission
   disconnect first. Tap **Подключить** and accept the Android VPN prompt.
   Allow notifications to see status and the stop action. The service routes
   IPv4 and IPv6 traffic of other apps via this server. It excludes its own
   UID to let the core reach the server. Devices or policies may have
   additional system exemptions. Use only a server you trust with this traffic.
4. **Переподключить и проверить** retries the selected server immediately.
   To change servers choose another row and tap **Переключить сервер**.
   **Отключить** stops the VPN. **Заменить пул** and **Удалить пул** work
   while disconnected. Deletion also removes the Android Keystore key.

The app encrypts the stored pool with AES-256-GCM in the app's no-backup
directory. It passes only the selected entry and TUN descriptor to its
same-UID child over a one-use Unix socket. No SOCKS, HTTP, DNS or control
port listens on the phone. The core has one match-all encrypted route.
DNS uses the configured resolver through the tunnel. After it exits the
server, DNS on port 53 is unencrypted. Other apps may use their own DNS.

Before reading the TUN and every 15 minutes afterwards, the core checks for
a matching root NS answer through the selected server over TCP. UDP, IPv6
and individual apps need separate checks. If the DNS check fails, the core
exits. Android's service retains the TUN descriptor. By default it retries
the same endpoint after 15 minutes. With backup permission, a failed DNS
check advances to the next listed server, wrapping to the first as needed.
A full unsuccessful pass triggers a 15-minute wait. Success resets the
attempt count. A local process failure waits and retries the same endpoint.
A refused page or application response is never a trigger. The service
displays the current server number in its foreground notification.
Stopping the service, losing permission or killing the app can restore ordinary networking.
Always-on VPN and a device-wide kill switch are unsupported.

## Device acceptance before distribution

On an authorized phone with the disposable test build, import two
controlled servers. Decline consent first and verify no VPN starts. Accept
on the next attempt. With the computer disconnected, check both IP families
and DNS against your own test services. Confirm the observed source is the
selected server, and check that no direct DNS goes to the access network.
Interrupt that server, observe the failed check, restore it and observe a
successful retry. Repeat with backup permission and verify the next server
is selected automatically. Disconnect both test endpoints and verify that
the client waits after one pass and does not send application traffic
directly. Manually change servers and compare the source again.
Verify stopping from the notification, revocation from Android Settings,
reopening the encrypted pool, and deleting it. Keep credentials out of
screenshots and logs. These device checks remain outstanding.
