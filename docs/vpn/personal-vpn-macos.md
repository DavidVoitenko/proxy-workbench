# Personal VPN on macOS

This source-checkout option builds **Proxy Workbench VPN.app**, a separate
native Swift client for an IKEv2 service you control. It uses
[Apple Personal VPN](https://developer.apple.com/documentation/networkextension/personal-vpn)
in NetworkExtension under your normal login. The system owns the tunnel.
The client installs no root daemon. It requires a server that accepts
EAP username and password authentication and presents a trusted certificate
matching its DNS name. HTTP, SOCKS and Mihomo profiles cannot be used as
IKEv2 credentials. For an existing system profile see [host VPN](../gateway/host-vpn.md).

## Use a signed app

The public 3.1.0 downloads do not contain this app. A real connection
requires a provisioned build with Apple's [Personal VPN capability](https://developer.apple.com/documentation/bundleresources/entitlements/com.apple.developer.networking.vpn.api).
Keep another means of accessing the computer. Changing system routes can
interrupt local services or a remote session. Avoid running two VPN clients
at the same time.

1. Install the trusted app in `/Applications` or `~/Applications`. Get the
   ten-character Apple team identifier independently from the publisher.
2. Inspect the matching build from a private terminal.

   ```sh
   APP="$HOME/Applications/Proxy Workbench VPN.app"
   proxy-workbench host-vpn personal --app "$APP" --team-id "${TEAM:?}" --json
   ```

   Require `ok` and `publisher_verified`. Without a team ID, inspection
   checks the local bundle and reports `publisher_verified: false`.
   A valid signature alone cannot establish that the issuer is your vendor.
3. Repeat with `--open` or open the trusted app in Finder. The command
   checks the exact bundle identifier, signing team, entitlement and
   Gatekeeper decision before requesting launch. Opening the window does
   not start a VPN connection.
4. Choose **New connection**. Enter a name, the full DNS name of the
   server and your EAP username. The remote identifier is the same DNS
   name. Choose **Save to list**, then **Apply to macOS**. Check the
   server and username before approving the system permission request.
   macOS stores one configuration for this app. VPN On Demand stays off.
   See [switching connections](#switching-connections) for an existing VPN.
5. Select **Connect**, check the displayed server and enter the EAP
   password in the secure field. Leave the [optional retry](#retry-once-after-sleep-or-network-loss)
   unchecked for a single manual attempt. The app passes the password to
   NetworkExtension. It never writes the password to a file, command line,
   log or Workbench database. Only the system status **Connected** indicates
   an established session. A pending request does not prove connectivity.
6. Use **Refresh** to reload the list and display the installed VPN.
   Choose **Disconnect** to stop the VPN. Ordinary routing can resume.
   Quitting the window leaves
   the system connection alone. Use System Settings → VPN if the app is
   unavailable or the system configuration changed outside the app.

The client requests routing through the VPN with `includeAllNetworks`
enabled and does not request a local network exception. Actual routes,
DNS handling and operating system exceptions need to be tested on the
target computer.

If you see **Confirmation expired**, choose **Refresh** and review the
installed server, username and connection state before confirming again.
The app drops a pending command if it observes a configuration or status
notification, sleep or wake during the dialog or the final preferences
check. This includes a change followed by a return to the same details.
For **Connect**, enter the password again.

## Switching connections

Wait for **Disconnected**. If the app is waiting to retry, choose
**Cancel retry** first. With an older installation, select **Installed
VPN**, give the existing account a name and choose **Save to list** before
applying another account. You can still connect to the installed VPN
without adding it to the list.

Select a saved name to inspect its server and username. The **System VPN**
section shows what macOS currently has installed. **Apply to macOS**
asks you to confirm the replacement and clears any previous retry permission.
After the switch, use **Connect** and enter a fresh password. Selecting
or applying a connection never starts it.

- **Forget** removes the selected local entry and leaves the system VPN
  in place. To change an entry, forget it and add the corrected details.
- **Remove from macOS** removes the installed configuration and leaves
  the local list in place. To remove both copies, use both commands.
- Use up to 64 distinct server and username pairs. Give each a unique
  name regardless of case, using 1–48 letters, digits, single interior
  spaces or the punctuation marks <code>.-_()</code>. Include a letter or digit.

The app saves names, servers and usernames in a local, unencrypted file
at `~/Library/Application Support/org.proxyworkbench.app.PersonalVPN/profiles-v1.plist`.
Keep passwords out of all three fields. The app checks the file before
writing or switching. If the list is unreadable, restore a known good
copy or move the file aside while the app is closed. Opening the app
again with an empty list preserves the installed system VPN.

## Retry once after sleep or network loss

To allow one automatic restart, check **Retry once after sleep or network
loss** in the password dialog before confirming **Connect**. Keep the app
open. It holds the password in memory for this retry, which can occur on
a different network. The setting starts unchecked for each manual connection.
An existing tunnel found when the app opens cannot trigger a retry.

After the app sees **Connected**, macOS gets the first chance to maintain
or restore the tunnel. If the tunnel disconnects and macOS reports prolonged
sleep, loss of network access or an unrecoverable network change, the app
shows **Waiting to retry once**. It waits until the Mac is awake and a
network path has been available for two seconds. It checks the reason and
the saved, enabled account again before requesting a start. No profile is
created or replaced. The attempt uses up the permission even if it fails.
Check for **Connected** again. Ordinary routing may resume during the gap.

Choose **Cancel retry** to release the stored password and keep any current
tunnel running. Choosing **Disconnect** cancels the retry immediately, even
if you then dismiss the confirmation. Quitting, a profile change, an observed
**Disconnecting** state, an unknown cause, or an authentication or certificate
error also cancels it. Use **Connect** again for a fresh attempt.
If macOS starts reconnecting while the app is waiting to retry, the app
also drops its permission, even if the new connection immediately fails.

## Build and inspect offline

Use a regular login on macOS with Swift, the macOS SDK and project
dependencies. Choose an existing output directory owned by you and a new
destination. The script refuses to overwrite an app. This first command
builds a universal binary for macOS 13 or later with local ad hoc signing
and **no VPN permission**.

```sh
out="$(mktemp -d)"
python3 packaging/build_personal_vpn.py --output "$out"
python3 -m proxy_workbench host-vpn personal --app "$out/Proxy Workbench VPN.app" --json
```

The build checks both architectures, verifies the bundle seal and calls
`--preflight` without opening a session or loading system preferences.
The ad hoc build must report `capability: false`.

Both tests below simulate VPN operations without accessing the system VPN
manager. The first type-checks the Swift window code and runs the simulated
sessions without packaging or signing the app. The second also builds and
inspects the ad hoc app.

```sh
PWB_TEST_SWIFT_PERSONAL=1 python3 -m unittest tests.native.test_macpersonal321
PWB_TEST_SWIFT_PERSONAL=1 python3 -m unittest tests.vpn.macos.test_personalvpn214
```

## Prepare a Developer ID build

Use the explicit App ID `org.proxyworkbench.app.PersonalVPN`. Enable
Personal VPN in the developer account and obtain a matching Developer ID
provisioning profile. The [provisioning profile](https://developer.apple.com/documentation/technotes/tn3125-inside-code-signing-provisioning-profiles)
must authorize this App ID, team and certificate. Keep the signing private
key in the signing account's keychain. Use a separate new output directory.

```sh
python3 packaging/build_personal_vpn.py --output "${OUTPUT:?}" \
  --identity "${CERTIFICATE_SHA1:?}" --team-id "${TEAM:?}" --profile "${PROFILE:?}"
```

The identity is the uppercase 40-digit certificate fingerprint used to
select the signing identity. The build checks the profile, embeds it,
signs with hardened runtime and timestamp, verifies the result and runs
the capability preflight. Timestamping can contact Apple. Adding
`--notary-profile NAME` explicitly submits the app to Apple using the
named notarytool profile and staples an accepted ticket. Keep any
unverified, rejected or incomplete build private.

## Verification scope

The local build ran the ARM64 preflight and checked both ARM64 and x86_64
slices with lipo. [Offline Swift tests](../../native/personal-vpn/OfflineTests.swift)
created real IKEv2 protocol objects and exercised an in-memory implementation
of the preferences and connection operations. A temporary local list covered
saving and forgetting entries, duplicate and malformed data, preservation
of an older account and switching with an outstanding retry. Simulated sleep, wake, path
changes and disconnect errors covered the one-retry limit, cancellation
during a preference read and refusal after profile changes. The tests
also simulated expired confirmations for all six commands, including
removal of a profile whose visible details stayed the same. The live path
monitor and system notifications still need a provisioned Mac test.
[CLI tests](../../tests/vpn/macos/test_personalvpn214.py)
covered publisher and path checks, a changed executable, missing capability
and a tampered bundle. Developer ID, entitlement issuance, notarization,
native authorization dialogs, an actual IKEv2 connection and Intel execution
remain unverified.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
