# Workbench VPN for Android

Standalone GPL-3.0-only source project, package `org.proxyworkbench.vpn`.
The Russian-language app is for arm64-v8a devices running Android 10 or later.
The VPN uses your own Trojan/TLS servers and needs no desktop process,
account, subscription service or local proxy port. A separate, optional
[USB mode](#mobile-proxy-over-usb) serves one approved HTTPS destination. No signed release is included.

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

The script runs the input validator, pool edit, app selection and network
recovery tests on the JVM. Simulated app lookups and builder calls cover
stale consent, mixed modes, UID collisions and partial list failures.
A simulated clock, network and worker exercise loss and return, changes
during cooldown, repeated callbacks, stale results, mobile-only pauses,
manual switches, cancellation and explicit stop. A loopback test checks that Mihomo hands off an
unconnected socket and refuses to dial when approval fails.
The Go test exercises descriptor
passing, Mihomo configuration and an encrypted Trojan/DNS exchange on
loopback. Incorrect server names and passwords must fail before recovery.
The JVM USB test produces a real ClientHello using SSLEngine and checks
authenticated CONNECT, refusal before dialing, bidirectional bytes, stop,
traffic limits and expiration against a local TCP fixture. It checks the
numeric destination before substituting the fixture. No external server,
test certificate or Android device is required for that test.
Simulated network callbacks cover blocked or missing startup confirmation,
late events after stop, suspension, default network replacement and loss
during a transfer. The test checks that both sockets close and the old
listener refuses reconnection even when the network returns.
The build verifies the APK archive, manifest, native architecture and alignment.
These checks don't establish that Android has routed device traffic.

For the [CLI transfer](../../docs/personal-vpn-android.md#export-an-encrypted-pool)
test, run `python3 -m unittest tests.test_androidpool160` from the repository
root as a regular macOS or Linux user with Workbench dependencies and
`JAVA_HOME` set to JDK 21. The test passes a real CLI file to the JVM reader
using simulated node checks. It also checks changes to the header, payload
and tag, truncated and oversized files, an incorrect passphrase and duplicate
rows inside an authenticated file.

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

### Reproducible Android acceptance (B28)

From this directory, use the exact path and SHA-256 printed by your own
`./build.sh --test-only` run. Leave the APK in its build directory so the
check can reuse the pinned tool cache under OUT_DIR. No downloads are needed.

```sh
python3 tests/device/accept.py "$APK" "$SHA256"
python3 tests/device/test_accept.py
```

The first command verifies the digest, package, test flag, app contents and
v2/v3 signatures. It builds a separate instrumentation APK. Android requires
matching signers, so a new disposable key signs the runner and a temporary
copy of the app. Each file inside the copy must match its original SHA-256.
The original APK stays intact. The second command tests host safeguards
with a simulated ADB. Neither command contacts Android.

For the device stage, use current Android platform-tools and an authorized,
unlocked, single-user, offline arm64 Android 10+ test phone or AVD. Use USB
for a phone. Leave VPN consent unset and the screen awake. Set SERIAL to
that device's ADB serial. Keep the test device idle throughout the run.

```sh
python3 tests/device/accept.py "$APK" "$SHA256" --serial "$SERIAL"
```

This repeats the host check and targets only the named device. It refuses
existing installs of `org.proxyworkbench.vpn.test` or
`org.proxyworkbench.vpn.acceptance`. It installs both with `-t` and runs
the following checks inside the test app's process.

1. Supply a temporary pending Downloads document with two dummy entries
   and a random password as the result of **Открыть файл**. Confirm the
   review dialog and check both server rows. The system picker UI is skipped.
2. Verify the non-exportable Android Keystore AES key, decrypt the no-backup
   file with GCM, compare the contents and recreate the activity.
3. Try replacing the pool with a duplicate entry. Require Android's rejection
   message and verify the encrypted file is unchanged.
4. Cancel an exclusion and compare the encrypted bytes. Promote the second
   row, verify that backup consent cleared, then remove the promoted row.
   Decrypt each saved pool to check the order, retained credentials and DNS.
5. Enable app selection. Reject empty, self and malformed entries. Clear
   the option and verify the saved pool is unchanged.
6. Import a protected document with a fresh passphrase. Check the original
   encrypted bytes after a wrong phrase, after cancelling the review and
   just before approval. Confirm and verify the replacement through Keystore.
7. Open the real Android VPN consent screen and choose the system **Cancel**
   button. Check its package, negative button ID and localized label before
   the click. If any of these cannot be verified, stop the test. Require
   consent to remain pending and the VPN service to be stopped. Never grant
   consent during this test.
8. Confirm **Удалить пул** and verify that both the file and key are gone.

The runner deletes its documents and the host uninstalls only packages it
successfully installed. After a disconnect or interruption, check for these
two test packages and pending `acceptance-*.txt` or `acceptance-*.pwb` fixtures
before retrying.
The command fails if the OS hides the rejection toast or consent window
from UI automation. Only a successful device run confirms this stage.
The separate network checks require controlled endpoints. For an isolated
Android 13 guest, use the [network acceptance procedure](tests/guest/README.md).
It checks both IP families, DNS, app selection, failure, a new physical
network and recovery. The scripts belong in a disposable guest only.

## Import and connect

1. Use [`node-port --android-pool … --encrypt-android-pool`](../../docs/personal-vpn-android.md#export-an-encrypted-pool)
   and transfer `pool.pwb` privately. Keep its transfer phrase separate.
   The app also accepts the original ASCII TXT with readable credentials.
   Both carry one to eight lines, LF or CRLF, 4,096 bytes total before encryption.
   Each server must have a different IPv4 and port pair. Use this syntax,
   substituting your actual values.

   ```text
   trojan://PASSWORD@IPV4:PORT?sni=DNS_NAME
   ```

   Use a public IPv4, port 1–65535 and a password of 12–128 ASCII letters,
   digits, underscores or hyphens. Use a lowercase DNS name matching the
   TLS certificate. Optional fields are `&security=tls` and `&type=tcp`.
   No labels, percent escapes, other settings or arbitrary profiles.
2. Tap **Открыть файл** or **Заменить пул**. For a protected file, enter
   the transfer phrase and tap **Расшифровать**. Cancel if you expected
   encryption but see **Открытый TXT**. Check every server. Enter the public IPv4 of a DNS
   resolver you're authorized to use, reachable from your servers over both
   UDP and TCP port 53. Tap **Подтверждаю**. This replaces the whole pool.
   Remove the source file and other plaintext copies once import succeeds.
3. While disconnected, select a row and use **Сделать первым** or
   **Исключить сервер** to [edit the encrypted list](../../docs/personal-vpn-android.md#edit-the-saved-pool).
   Confirm the new order with **Сохранить**. Saving clears session choices
   and selects the first row without starting any traffic.
   Choose a server or use [**Проверить пул без VPN**](../../docs/personal-vpn-android.md#check-the-pool-before-connecting).
   Set the mobile-only option first if required. **Проверить все** runs
   one foreground DNS pass, with at most two checks in parallel. Compare
   elapsed times, tap a passing row and confirm with **Выбрать №…**.
   Closing the report keeps the previous selection.
   To allow backup servers for this session, check
   **Если проверка DNS не пройдёт…** before connecting. All listed servers
   are eligible, starting with the selected entry. To change this permission
   disconnect first. For a [pause on all Wi-Fi](#mobile-only-session),
   also select **Только на мобильной сети…**. Optionally
   [choose specific apps](../../docs/personal-vpn-android.md#choose-apps-for-one-session).
   Tap **Подключить** and confirm any app selection and Android VPN prompt.
   Allow notifications to see status and the stop action. The service routes
   covered IPv4 and IPv6 traffic via this server. It excludes its own
   UID to let the core reach the server. Devices or policies may have
   additional system exemptions. Use only a server you trust with this traffic.
4. To [switch without disconnecting](../../docs/personal-vpn-android.md#switch-servers-without-disconnecting)
   choose another row, tap **Переключить сервер** and confirm **Перейти на №…**.
   To retry the same row tap **Переподключить и проверить** and **Повторить №…**.
   Both actions require an eligible network and make a single attempt.
   **Отключить** stops the VPN. **Заменить пул** and **Удалить пул** work
   while disconnected. Deletion also removes the Android Keystore key.

The optional check uses the same core and TCP DNS exchange. Its one-use
local socket carries a check-only marker without a TUN descriptor. The
child waits for Android to bind its socket to the current default network
before dialing, returns one result and exits without applying a profile.
No VPN service starts. Leaving the panel, changing network or reaching
five minutes cancels the pass. Verify cancellation, a mixed pass and a
mobile-only refusal on Wi-Fi during device acceptance.

The binary transfer format starts with ASCII `PWBPOOL`, version byte
`0x01`, 16 random salt bytes and a random 12-byte nonce. The entire
36-byte header is additional authenticated data. PBKDF2-HMAC-SHA256 with
600,000 iterations on the exact UTF-8 phrase derives the 32-byte key.
AES-256-GCM encrypts the TXT and appends a 16-byte tag. The reader limits
input to 4,148 bytes, authenticates the protected content before parsing,
and discards a pending review when the activity pauses. No plaintext
transfer file is created by the protected export or import.

The app encrypts the stored pool with AES-256-GCM in the app's no-backup
directory. It passes the selected entry, resolver, network mode and TUN descriptor to its
same-UID child over a one-use Unix socket. No SOCKS, HTTP, DNS or control
port listens on the phone in VPN mode. The core has one match-all encrypted route.
DNS uses the configured resolver through the tunnel. After it exits the
server, DNS on port 53 is unencrypted. Other apps may use their own DNS.

The service handles a confirmed manual change on its main looper. The
review must still match the pool revision and current attempt. It cancels
the previous worker and timer while retaining the same TUN. The single
worker queue waits for child exit before handing the TUN to the next
process. Until DNS succeeds, covered traffic remains blocked. A failed
manual check, **Отменить переход** or loss of the network during that
check leaves the service waiting for manual action, even after network
recovery. Success restores normal recovery with the original permissions.

Before reading the TUN and every 15 minutes afterwards, the core checks for
a matching root NS answer through the selected server over TCP. UDP, IPv6
and individual apps need separate checks. If the DNS check fails, the core
exits. Android's service retains the TUN descriptor. By default it retries
the same endpoint after 15 minutes. With backup permission, a failed DNS
check advances to the next listed server, wrapping to the first as needed.
A full unsuccessful pass normally triggers a 15-minute wait. Success resets the
attempt count. A local process failure waits and retries the same endpoint.
A refused page or application response is never a trigger. The service
displays the current server number in its foreground notification.

While the service is running, it watches the default network for its
excluded UID. Loss, suspension, blocking or replacement stops the child
and cancels any pending retry. The service keeps the same TUN, including
both default routes. It waits for an unblocked, unsuspended non-VPN
network with the Internet capability. When the network returns, even
with the same identity, the service gives it two seconds to settle and
starts a fresh pass with the interrupted server or the next scheduled
retry. Network-triggered passes start at most once per minute. This can
shorten the 15-minute wait. Android revalidation is another recovery
signal. By default Android validation is optional. The VPN always checks DNS.
Stopping the VPN cancels all retries and unregisters the network callback.

Stopping the service, losing permission or killing the app can restore ordinary networking.
Always-on VPN and a device-wide kill switch are unsupported.

### App selection

The default builder uses `addDisallowedApplication` only for this app.
**Только выбранные приложения на этот сеанс** instead uses
`addAllowedApplication` once per reviewed package. The manifest declares
a MAIN/LAUNCHER visibility query for Android 11+. Workbench looks up typed
names individually and requests no additional permissions. It rejects its
own UID, shared UIDs, unavailable packages and duplicate names.

Only a random ticket crosses the service start boundary. The in-memory
request binds the pool revision, server, network and backup settings to
the reviewed packages, UIDs and installation and update times. Split
approval expires five minutes after preview and permits one setup attempt.
The service checks the selection around interface establishment and again
during recovery. A partial failure discards the builder. Selected package
removal or a detected identity change stops the worker and retries while
the original TUN stays open until disconnect. Unselected apps continue
to use the ordinary network. Package changes and Android routing updates
are asynchronous, so disconnect before replacing a selected app.

### Mobile-only session

**Только на мобильной сети…** is off by default. Select it before connecting
to pause on every Wi-Fi network, Ethernet and other non-cellular defaults.
It grants no exception for home Wi-Fi. The app neither reads SSIDs nor
changes the default network. During a pause the parent keeps both TUN routes.
Covered apps lose connectivity, including DNS. There is no direct fallback.

The session waits for a validated cellular default with no other reported
transport, including at initial startup. The same two-second delay and
one-minute rate limit apply. A successful DNS check allows traffic. Mobile
charges can apply. Manual retries and server changes keep this restriction.
Backup permission is independent. **Отключить** ends the session, cancels
automatic return and resets the choice.

For this mode the core sends each unconnected transport socket over the
existing control channel. The service checks the session's network against
the current default before and after Android's `Network.bindSocket`.
The core waits for acknowledgment before connecting. A failed bind closes
the channel. This also covers new dials while a change callback is queued.

### Selecting the network below the tunnel

On Android 13 a default network callback can report the newly established
VPN even though its own app is excluded. Binding the next socket to that
interface would be incorrect. Workbench listens separately for internet
networks with `NET_CAPABILITY_NOT_VPN`. It tracks capabilities and blocked
status for each network and waits for both before starting a check.
Default network events prompt a lookup of the excluded UID's active
network on the main queue after the callback. A secondary connection
does not become eligible just because it is available. Losing the selected
link or receiving a block pauses the session. The service checks the UID's
network again around each socket bind.

## Mobile proxy over USB

Follow the [phone and ADB steps](../../docs/personal-vpn-android.md#mobile-proxy-over-usb)
for **Мобильный прокси по USB**. This is a separate, manually confirmed
mode in MainActivity. Keep the panel visible, VPN disconnected and your
own validated cellular connection as the default. No pool is required.
`ACCESS_NETWORK_STATE` allows the app to inspect the active network and
monitor changes. The listener waits up to ten seconds for Android to report
both eligible capabilities and unblocked access on the selected network.
It rechecks the default network during panel updates as well as before
and after socket binding and connection. A failed check ends the session.
It binds each outgoing socket to that one Android Network.
There is no fallback to Wi-Fi, network reconfiguration or background proxy.
The one allowed destination is a reviewed domain and public IPv4 on port
443. A random 32-byte session password protects the IPv4 loopback listener.
Before review, choose 1–8192 KiB and 1–300 seconds. Each blank field
uses its maximum. The panel reports both directions and the shared
remaining TLS byte allowance. Writes reserve bytes before forwarding.

After loss, the panel releases the listener, sockets and callback. A
[fresh review](../../docs/personal-vpn-android.md#after-a-mobile-interruption)
keeps the same destination. Lowering either limit also keeps the counters
and the original deadline through all interruptions and reviews. With both
limits at their maximum you have up to five minutes to authorize another
full session. Every new session requires manual confirmation, a fresh
password and new Android network checks. No prior approval, callback or
open connection transfers.

Use the [paired command-line check](../../docs/personal-vpn-android.md#verify-a-forward-from-the-computer)
to verify the forwarded session and make one request without sending
the password to a listener. The phone and computer exchange fresh
challenges bound to the target. Standard HTTP clients still use Basic
authentication over the local forward.

To check on your own device, cancel the review first. Verify that Wi-Fi as
the default, an active VPN, an incorrect password and a different SNI cannot
reach the service. Check the source in your server logs on an authorized
request. Test **Остановить**, leaving the activity, losing mobile data and
changing the default network during transfer. Verify the old port closes
and no connection retries over Wi-Fi. Remove each ADB forward separately.
The JVM test covers invalid limits, expiry while waiting for approval,
stale credentials, delayed callbacks and an exact two-way limit shared
across a reconnection. A separate Android 13 test used a virtual USB
controller and a simulated cellular link in a Linux guest. It exercised
the app, ADB, the CLI and an isolated TLS service, including loss, refusal
of the old password and reconnection after a fresh review. Check physical
USB, carrier behavior, Wi-Fi transitions and VPN exclusion on a phone.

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
directly. During the 15-minute wait, restore one server and cycle the
default network. Check that the client retries early. Repeat with a
Wi-Fi to cellular change while connected and with a temporary suspension
of the same network. Verify no direct app traffic during either transition.
Stop while offline and verify the VPN stays off when the network returns.
Repeat with **Только на мобильной сети…** selected. Start on Wi-Fi and
check that both app traffic and server probes stay blocked, including after
a manual retry. Switch to validated mobile data and check the DNS probe,
server address and app traffic. Return to Wi-Fi during transfer and during
a retry wait. Check the Wi-Fi capture for direct app traffic and server
connections. Disconnect while paused and verify cellular return leaves
the VPN off and the box unchecked.
Cancel a server change at review and check that the old connection survives.
Confirm the change during a transfer. Check the old sockets close, the VPN
interface remains and the source changes only after a successful DNS check.
With backup allowed, try an unreachable server. Verify no direct app traffic
or extra probes after 15 minutes or network recovery. Repeat with cancellation
during the check and with network loss. Confirm a manual retry to resume.
Test app selection with two controlled apps. Cancel the preview first.
Approve just one app. Compare IPv4, IPv6 and DNS at your own endpoints
for both apps during use, Wi-Fi pause, network return and server changes.
The unselected app should retain ordinary connectivity. Remove a selected
test app during review and then during an active test session. Verify
startup refusal or a halted tunnel respectively. Check that network return
cannot resume an invalid selection. Disconnect and verify the list clears.
Verify stopping from the notification, revocation from Android Settings,
reopening the encrypted pool, and deleting it. Keep credentials out of
screenshots and logs. These device checks remain outstanding.
