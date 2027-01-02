# System proxy through a local gateway

The **Gateway** tab offers an experimental system proxy on **unmanaged
macOS, Windows and Linux GNOME desktops** during normal startup. The switch
starts **off**. To disable new sessions, start the desktop process with
`PROXY_WORKBENCH_SYSTEM_PROXY=0`. Pending recovery stays available.
Opening the tab and reviewing the proposed port do not read or change native
proxy settings. Switching requires explicit confirmation.

Applications that honor the system HTTP and HTTPS preferences can use the
local gateway. Applications with their own settings can still connect
directly. This feature creates no TUN interface, provides no system-wide
DNS protection and installs no certificate, driver or privileged service.
If your organization manages the computer or its proxy settings, leave
the switch off.

One feature at a time can use the setting. While **Open internet** holds it, this
tab says so and offers no recovery: nothing has crashed. The same goes for a
connection started by `proxy-workbench unblock up` in a terminal. Disconnect there first.

## Start and stop

1. Start a personal gateway on `127.0.0.1` without a listener password.
   Choose a recently checked personal proxy with available traffic. Keep
   the vault unlocked. A password on the upstream personal proxy is separate
   from authentication on the local listener.
2. On **Gateway**, choose **Use for the whole computer** and review the port
   in the confirmation dialog. The personal
   listener is the only choice on GNOME. Start with the GNOME proxy
   turned off and leave its settings unchanged during the session.
   On macOS and Windows, to use the public pool, explicitly check its
   separate consent box before pressing the button. A public proxy operator may see unencrypted
   traffic. The same loopback and listener password requirements apply.
   There is no automatic fallback between pools.
3. Confirm within **30 seconds**. If the review expires, prepare a new one.
   Workbench checks the original listener instance and its availability,
   saves the recovery record, waits for a separate recovery process,
   applies the change, then verifies the gateway
   and reads back the settings before reporting activation. A replacement
   listener on the same port cannot take over the session.
4. Stop from **Gateway** or choose **Turn off system proxy** in the
   [tray](../program/platform-tray.md). The tray can only stop this feature. Use the
   main interface to enable it or approve recovery. Stopping the system
   proxy leaves ordinary proxy checks running.

A local listener without a password can be used by other software on the
computer. Only enable it on a trusted device. A network change, sleep,
application exit or loss of gateway readiness ends the session and triggers
a guarded restore. This includes an empty pool or a listener that stops
responding. If the tray shows **Proxy!**, open the app to review the state.

On Windows, **Automatically detect settings** may stay on. The session turns it
off and gives it back. Turn off a setup script (PAC) yourself before you start:
the app refuses with the code `pac_in_use` and changes nothing.

macOS changes the settings for an administrator without a question. It asks for
an administrator's name and password if the account is an ordinary one or if the
Mac requires a password for system settings. The window can appear at the start
and again at the end. After **Cancel** at the start nothing has changed. After
**Cancel** at the end the previous settings are not back yet, and the app offers
recovery.

## If the session was interrupted

The confirmation for a session also authorizes an attempt to restore
that session after a crash. A separate process runs as the same user,
without elevation. It waits on a private pipe, so reuse of the desktop
process ID cannot keep an old session alive. The switch stays off if the
process cannot start or confirm the matching journal. If the recovery
process exits during use, the desktop ends the session. A normal stop
disarms the recovery process even if the desktop encounters a conflict.
If the process fails to exit after disarm, the desktop terminates it.

On a forced desktop exit the pipe closes. The recovery process takes
the session lock, checks the original journal again and attempts the
same guarded restore used on a normal stop. It never starts a gateway
or sets a new route. Closing only the browser tab leaves the desktop
running. A power loss, terminating the entire process tree or a change
to the active network can prevent immediate restoration.

**If a journal remains, the next launch offers recovery on any tab.**
This retry requires explicit confirmation, even with new sessions disabled.
It works without a running gateway. Keep the original account and network
service available. The private directory is
`~/.proxy-workbench/system-proxy`. Do not delete the journal or post its
contents. It can contain the previous manual proxy host and port.

### When somebody else changed the proxy

Another program or you may change the proxy while a session is active. The
session ends, and Workbench never writes over the new settings. Its own record
would refuse every later start, so it can give up the session instead:

- The current system settings stay exactly as they are.
- The journal is renamed to `system-proxy-released-<time>.json` in the same
  private directory. The last five are kept. They hold the settings from before
  the session, in case you need them.
- A new session can start. It returns to the settings found at that moment.

What this needs depends on what is left of the session in the settings.

| Left in the settings | Example | What it takes |
| --- | --- | --- |
| `none` | Another program saved its own proxy | Nothing. **Open internet** closes the record by itself. |
| `saved` | You turned the proxy off and the address stayed, or automatic detection in Windows is still off | Your request, such as the recovery button in **Open internet** |
| `active` | Only one of the two protocols was changed | Turn the proxy off in the system settings and ask again, or confirm that the address may stay |
| `unknown` | Another network service or account, unreadable settings, a damaged journal | Return to the original network or account, or confirm that everything may stay |

Settings that can still be restored are never given up. If the address of a
closed gateway stays in use, sites do not open until the proxy is turned off in
the system settings.

### Review recovery on macOS and Windows

1. In the banner, choose **Check recovery**. Opening the app only checks
   for a journal. This button reads the current settings under the session
   lock. It leaves both the settings and the recovery record intact.
2. Check what Workbench found. If the network service changed on macOS,
   reconnect to the original service. On Windows, use the original account
   and its default LAN connection. If another Workbench session still owns
   the lock, stop it there first. Check again after resolving the conflict.
3. If the plan matches your intent, choose **Restore previous settings**
   or **Finish recovery** and confirm within **30 seconds**. Workbench
   rechecks the journal, scope, stored values and active route. A different
   plan cancels the operation. Check again to review the new situation.

| What the check finds | What confirmation allows |
| --- | --- |
| The session gateway is saved and active | Restore the original HTTP and HTTPS fields and apply them. |
| The gateway is saved, but the original route is active | Restore the original stored fields and verify the route. |
| The original fields are saved, but the gateway is active | Ask the OS to apply the saved fields without rewriting them. |
| The original settings are saved and active | Finish recovery by closing the journal with no proxy change. |
| The session gateway is active and automatic detection in Windows is on again | Restore the original fields. Detection stays on. |
| A newer route, different scope, busy session or unverified state | No recovery is offered. Resolve the conflict or [give up the session](#when-somebody-else-changed-the-proxy). |

On macOS, if the original fields were saved during shutdown but applying
them failed, Workbench leaves them saved. The next check can offer to
apply them without saving the stopped gateway again.

If Workbench reports a different proxy, check both the saved settings and
the route currently in use. A conflict in either view stops recovery, even
if the other view still shows the session gateway. Once you have resolved the
conflict, choose **Check recovery** again and review the new plan. You can do
this even if new sessions are disabled.

### How the recovery checks work

- Workbench holds a session lock through restoration. Before switching it
  writes, flushes and checks `system-proxy-recovery.json`. The journal
  contains the original manual fields, whether Windows detected settings
  automatically, platform, local port, scope digest,
  checksum and, for watched sessions, a digest of a one-use session value.
  Earlier journals are still accepted for confirmed recovery.
  The checksum detects corruption but cannot authenticate
  edits by someone with write access.
- If the original settings are already present, Workbench verifies them
  and retires the journal. If the session route remains in the same scope,
  it attempts to restore the previous fields, including absent keys.
  A lost acknowledgement triggers a read-back instead of a blind retry.
- If the recovery process itself ends while the session goes on, another
  one takes its place within seconds. The proxy settings stay as they are:
  giving them back would send the browser past the gateway.
- A command that changes the settings can outlive a killed desktop, for
  example `gdbus` on GNOME. When the settings look untouched after a crash,
  the watcher keeps the journal for up to 12 seconds and restores them as
  soon as such a command has changed them.
- After a crash the watcher can wait briefly for macOS preferences or a
  Windows registry transaction to become available. Once the native read
  begins, a conflicting observation ends that attempt. Neither the watcher
  nor the desktop retries the restore after seeing a different route.
- On Windows, WinINet can briefly report a different manual proxy address
  or enable flag from the registry. Workbench allows up to three extra
  checks per read, reopening the registry transaction each time. It stops
  the check if the account, proxy fields or safeguards change. During
  recovery, delayed agreement is accepted only if the earlier active route
  also belonged to the session or the original settings. No write is
  retried while waiting for the two views to agree.
- A crash can occur between saving the proxy and making it active. On macOS
  and Windows, recovery can finish that step only when one view matches
  the original route and the other matches this session's local gateway.
  The stored fields must match one complete set, including missing keys.
  If only the gateway was saved, Workbench restores the original fields.
  If the original fields were already saved but the gateway remains active,
  Workbench asks the OS to apply or refresh them without writing them again.
  It checks the service or account, safeguards and both views again before
  proceeding. It retires the journal only after a normal read confirms the
  original settings. Any other persistent mismatch needs review.
- If an application changes the active route while Workbench prepares the
  restore, the last check before commit can cancel it. The system can
  still change the active route independently after that check. A failed
  verification keeps recovery pending.
- A different service, a conflicting user edit, unsupported settings or an
  unverified restore blocks automatic replacement. The journal remains
  available for review and prevents a new session. Check the current
  connection and resolve the conflict before retrying recovery, or give up
  the session. Never force an old snapshot onto a different connection. If another desktop
  instance is still using the session, stop the proxy in that instance first.

## Platform limits

| Platform | Scope and verification |
| --- | --- |
| [macOS](system-proxy-macos.md) | One unambiguous primary network service. Only the six HTTP and HTTPS enable, host and port keys are edited, with Apple's `networksetup` or after the system password window. |
| [Windows](system-proxy-windows.md) | The current user's default LAN connection. A registry transaction covers `ProxyEnable` and `ProxyServer`. WinINet itself turns automatic detection off and on. Notifications and read-back follow. There is no nontransactional fallback. |
| [Linux GNOME](system-proxy-gnome.md) | Personal gateway only, and the connection of the page **Internet**. Uses PyGObject, Gio.Settings and the current user's default dconf profile. Requires the proxy to be off. Publishes mode and both host/port pairs together. GNOME cannot lock out concurrent edits between the last check and commit. |

Exclusions and unrelated settings stay outside the write set. PAC, automatic
discovery on macOS and GNOME, policy restrictions, credential markers,
ambiguous state and unsupported values can prevent switching. The adapters
cannot detect every configuration manager. The scripts in
`packaging/native_checks` check native permissions, notifications and recovery
after a forced exit on disposable macOS and Windows machines. GNOME still needs
verification on an isolated system.

## Local owner interface

The authenticated desktop owner sends a JSON object to
`POST /api/system-proxy`. Use only the fields listed for each action.
This interface does not accept a replacement settings dictionary.

| Action | JSON body |
| --- | --- |
| Read session state | `{"action":"status"}` |
| Review the personal listener | `{"action":"prepare","allow_public":false}` |
| Confirm the reviewed route | `{"action":"start","allow_public":false,"review":"<review>","confirm":true}` |
| Stop the session | `{"action":"stop"}` |
| Check pending recovery on macOS or Windows | `{"action":"inspect"}` |
| Approve the checked plan | `{"action":"recover","confirm":true,"review":"<review>"}` |
| Approve pending recovery on GNOME or with older clients | `{"action":"recover","confirm":true}` |
| Check what giving up the session would leave | `{"action":"inspect_release"}` |
| Give up the session and keep the current settings | `{"action":"release","confirm":true,"review":"<review>"}` |

Use the returned `port` for review and pass the returned `review` value
back unchanged before expiry. For a separately approved public pool on macOS or Windows,
use `allow_public: true` in both prepare and start. Keep the review value
private. Only the app can select the listener and determine its port.
When status reports `personal_only: true`, pass `allow_public: false`
for both actions. A public selection is refused even with confirmation.

For recovery, `inspect` returns a `plan` of `restore`, `revert_saved`,
`refresh` or `retire` in the order shown in the
[recovery table](#review-recovery-on-macos-and-windows). The response
includes the session's loopback `port` and a private, single-use `review`
value. A blocked check returns `plan: "blocked"` and a reason `code` without
an approval. Neither response includes the previous proxy, account or
service identifier. Older clients can still request a guarded recovery
without a preview. Only the reviewed form binds confirmation to the exact
plan the user saw.

`inspect_release` returns `plan: "release"`, the reason `code` why recovery is
refused, the `port`, a `review` value and `remains`: `none`, `saved`, `active`
or `unknown`, as in [this table](#when-somebody-else-changed-the-proxy). Show it
before asking for confirmation. While recovery is still possible, the check
returns `plan: "blocked"` with the code `recovery_available`. A release always
needs the review, writes no system settings and is refused if anything changed
after the check.

Start, stop and recovery run asynchronously. Read `status` until the
transition finishes. Only `active` confirms activation. After stopping,
check for `off`, `recovery` or `error`. A new review replaces an older
one. After an expired or rejected review, prepare again.

## CLI preview and local tests

The CLI still only previews the proposed fields. It performs no native
settings access or gateway check.

```sh
python -m proxy_workbench.system_proxy --dry-run --platform macos --port 8899
python -m proxy_workbench.system_proxy --dry-run --platform windows --port 8899
python -m proxy_workbench.system_proxy --dry-run --platform gnome --port 8899
```

To test crash recovery without opening a listener or accessing native
settings, run the isolated process test. It starts a disposable parent and
a watcher connected by real pipes. Both use temporary files for simulated
macOS and Windows settings. The test checks startup refusal, normal disarm,
exact restoration after abrupt parent exit and refusal to overwrite a
changed journal, connection or route. Native OS recovery still needs
separate verification on each platform.

```sh
python -m unittest tests.network.test_system_proxy_watch150 tests.network.test_system_proxy_linux177
python -m unittest tests.network.test_sysrestore199 tests.network.test_recovery246
python -m unittest tests.network.test_systemrestore321
```

The following tests use temporary directories, fake native operations
and local gateway fixtures. They cover interrupted writes, concurrent
edits, listener replacement and recovery after a simulated crash.

```sh
python -m unittest tests.network.test_system_proxy tests.network.test_system_proxy_recovery136 tests.network.test_system_proxy_gateway136
python -m unittest tests.network.test_system_proxy_macos136 tests.desktop.test_system_proxy_tray136
python -m unittest tests.network.test_system_proxy_windows136 tests.network.test_system_proxy_windows195
python -m unittest tests.network.test_system_proxy_windows_detect tests.network.test_system_proxy_release tests.network.test_system_proxy_unblock
```

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
