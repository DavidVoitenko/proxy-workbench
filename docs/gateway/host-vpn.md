# Control a saved system VPN by UUID

Desktop and the `host-vpn` CLI support Windows RAS, macOS SystemConfiguration and Linux NetworkManager. Use an ordinary login and only a profile you control. Each system can apply the profile's existing DNS and routing policy to the whole computer. Workbench never asks for a password, edits a VPN profile or tests external traffic. Each change needs the complete UUID and explicit confirmation in Desktop or `--confirm` in the CLI.

## Windows Desktop

Set `PROXY_WORKBENCH_HOST_VPN=1` in the Desktop process environment before launch. Use your regular Windows account without elevation. Open the authenticated Desktop on 127.0.0.1 with gateway LAN access off.

1. Open **Gateway → Windows VPN · RAS** and click **Load VPN profiles**. Desktop reads personal profiles only on request. Match the full UUID with the **Guid** shown by `Get-VpnConnection | Select-Object Name, Guid` in PowerShell. Desktop keeps names, phone-book paths and connection handles out of the page.
2. Select your inactive profile and choose **Review connection**. Verify the UUID and the warning about DNS and routes. Choose **Cancel** or press Escape to dismiss the review. Choose **Connect VPN** to proceed. Check the entry in the Windows connection dialog and respond to sign-in prompts only there.
3. Choose **Refresh VPN status** to check the session. **Started by this Desktop** marks the connection this instance can stop. Other instances and the CLI have separate controls. Leave Desktop running while you need control. Closing the browser tab leaves the session alone.
4. To stop it, refresh, select that session, choose **Review disconnection**, verify the UUID and press **Disconnect VPN**. Quitting Desktop releases control without sending a disconnect. The VPN may stay connected. Use **Settings → Network & internet → VPN** if Desktop has quit, Windows did not confirm the result or a dialog completed late.

Each review is single-use and expires after 60 seconds. A new review or refresh in another tab, sleep or wake invalidates it. Desktop checks the profile revision, login, gateway and connection identity again. While the Windows dialog is open, finish or cancel it before issuing another command. If the operation times out, check Windows before retrying. Desktop cannot dismiss the Windows dialog or undo a late connection. It never reconnects automatically.

Desktop and the CLI use the same per-login activation lock and RAS checks described below. Desktop keeps the original session in memory without exposing CLI stop events. RAS does not report every tunnel or pending connection. Status does not test traffic.

## Windows CLI

Use two ordinary PowerShell windows in the same Windows sign-in session. Choose your own saved, personal Windows VPN. Shared profiles, custom dialers, standalone WireGuard configurations and VPNs managed only by third-party apps are outside this command's scope. Workbench installs no client or service.

In the first window, compare the UUID from Workbench with the **Guid** from Microsoft's [Get-VpnConnection](https://learn.microsoft.com/en-us/powershell/module/vpnclient/get-vpnconnection) command. The PowerShell command shows private profile names locally. Replace `PROFILE_UUID` with the complete matching UUID without braces.

```powershell
proxy-workbench host-vpn list
Get-VpnConnection | Select-Object Name, Guid
proxy-workbench host-vpn status --uuid PROFILE_UUID
proxy-workbench host-vpn connect --uuid PROFILE_UUID --confirm
```

Check the selected entry in the [Windows connection dialog](https://learn.microsoft.com/en-us/windows/win32/api/rasdlg/nf-rasdlg-rasdialdlgw). Respond to any authentication prompt there. Cancel if the entry is unexpected. Avoid editing or switching VPNs during this operation. Windows applies the saved DNS and routing policy to the computer.

Wait for `activated` and **keep the first window open**. In the second window, check for **yes** under **WORKBENCH SESSION** and stop the session when ready.

```powershell
proxy-workbench host-vpn status --uuid PROFILE_UUID
proxy-workbench host-vpn disconnect --uuid PROFILE_UUID --confirm
```

Workbench reads only personal phone-book entries. It expects `REN_User` (0)
in the entry flags. The active connection has a different set of flags.
Workbench requires both owner-known and owner-match and rejects shared
connections. See the [Windows SDK RAS definitions](https://github.com/microsoft/win32metadata/blob/main/generation/WinSDK/RecompiledIdlHeaders/um/Ras.h).
If Windows cannot confirm ownership, use **Settings → Network & internet → VPN**
to review or stop the connection.

The first process requires an empty RAS VPN baseline, a successful dialog, a [RAS connection event](https://learn.microsoft.com/en-us/windows/win32/api/ras/nf-ras-rasconnectionnotificationw) and one new matching session. It checks the personal phone book, entry name and UUID, login, handle and [connection correlation ID](https://learn.microsoft.com/en-us/previous-versions/windows/desktop/legacy/aa376725%28v%3Dvs.85%29). A local Windows event lets the second command request a stop. Only the original process can send that stop, after rechecking the session. Workbench keeps no ownership file. Closing the first window loses this control and can leave the VPN connected.

Windows dials by phone book and name. The dialog returns success without a connection handle, and RAS has no atomic comparison of the correlation ID with a stop. A concurrent change can affect what Windows connects. Workbench refuses to claim or stop an ambiguous session. If the dialog was cancelled, the connection changed, or ownership or status is uncertain, check **Settings → Network & internet → VPN** and manage the connection there. The active count covers visible RAS VPN connections only. Pending dials and other tunnels may be invisible. `other_tunnels` is null.

`--timeout` sets the wait for the connection event after the modal dialog returns or the second terminal's wait for stop confirmation. It leaves the dialog and foreground session open. An unconfirmed stop may finish later. With `--json`, activation is flushed immediately and a later error can produce a second line.

## Native IKEv2 app on macOS

For a server you control, [Proxy Workbench VPN.app](../vpn/personal-vpn-macos.md)
uses Apple NetworkExtension and its own user-approved configuration.
Use `host-vpn personal --app PATH --team-id TEAM` to check the installed
app, then add `--open` to open it. Only the native window can request
connection and disconnection. The saved-profile commands below remain
separate.

## macOS Desktop

Set `PROXY_WORKBENCH_HOST_VPN=1` in the environment of the Desktop process before starting it. Use the authenticated local Desktop on 127.0.0.1 with gateway LAN access off. No terminal needs to remain open.

1. Open **Gateway → macOS VPN · System Settings**. Press **Load VPN profiles** and match the full service UUID to a saved VPN you control. Opening the panel does not query SystemConfiguration.
2. Select the inactive service and choose **Review connection**. Read the UUID, state and warning about DNS and routing. Press **Connect VPN** to approve this one change. Cancel or Escape dismisses the review.
3. Keep Desktop running. **Refresh VPN status** requests a new snapshot. **Held by this Desktop** identifies the session this instance can release. Another Desktop instance, the CLI or System Settings may control other sessions.
4. To disconnect, refresh the list, select your Desktop session, choose **Review disconnection** and press **Disconnect VPN**. If macOS cannot confirm disconnection, check System Settings. Workbench never forces another client off the service.

The review expires in 60 seconds. A new review, a refreshed list, sleep or wake invalidates it. Desktop checks the service UUID, the system preferences signature and the gateway again before applying the change. The CLI and Desktop share a per-login activation lock. Desktop uses an in-process connection holder and does not expose a control socket.

After waking, refresh the snapshot. The holder processes pending system events and checks the original connection and its start time. Desktop also reads the current system service independently. A changed or unverifiable session loses its management controls. Workbench does not reconnect automatically. Closing the browser tab leaves Desktop running. Quitting Desktop releases its non-lingering connection reference, which can end that session. It does not issue a stop by UUID.

The service coverage, start-time requirements and limitations of SystemConfiguration described below also apply to Desktop. If the necessary service metadata is missing, manage that VPN directly in System Settings or its original app.

## macOS CLI

Use two terminals in the same login. Run these commands in the first one, replacing `PROFILE_UUID` with the full identifier of your saved service.

```sh
proxy-workbench host-vpn list
proxy-workbench host-vpn status --uuid PROFILE_UUID
proxy-workbench host-vpn connect --uuid PROFILE_UUID --confirm
```

Wait for `activated` and **leave the command open**. This process holds the original non-lingering SystemConfiguration connection. It does not install a background service. In the second terminal, check the current status and end the session when you are ready.

```sh
proxy-workbench host-vpn status --uuid PROFILE_UUID
proxy-workbench host-vpn disconnect --uuid PROFILE_UUID --confirm
```

The macOS list covers enabled VPN, IPSec and L2TP over PPP services in the current network set that SystemConfiguration exposes by UUID. VPNs managed only by another app or a Network Extension may be missing or return `unknown`. Workbench cannot count unrelated tunnels on this platform, so `other_tunnels` is null. A visible service may still require interaction in System Settings. Workbench passes no authentication options to the system.

The holder requires an initially inactive service, a transition through connecting and one consistent integral `ConnectTime` in the activation window. It monitors the connection's events and polls the current state. The second terminal reads the service state independently and contacts the holder through a private Unix socket under `/private/tmp/proxy-workbench-vpn-<uid>`. Both peers check the login UID. Only the original holder can request a stop. A UUID or a leftover socket alone grants no control.

If the service lacks a usable start time, skips the observed transition, changes its start time or reconnects, Workbench refuses an explicit stop. Releasing a non-lingering connection on exit can itself end that client's session. A non-forced stop may leave the VPN connected if another client still needs it. SystemConfiguration offers no atomic comparison of a session identifier with the stop call. Avoid switching the VPN in another app while using these commands. On any ambiguous outcome, interruption or loss of the holder, check System Settings. Workbench never retries with a forced disconnect.

The macOS `--timeout` option bounds the wait for activation or disconnection, not the lifetime of the holder. With `--json`, the foreground command flushes the activation report as one line. A subsequent loss of ownership or failure can produce a further error line and a nonzero exit.

## Linux NetworkManager

For an owner-provided WireGuard configuration, [register an in-memory profile](../vpn/wireguard-profile.md#temporary-networkmanager-profile-in-linux)
before selecting its UUID. The registration and activation confirmations are separate.

Use `host-vpn` from your normal Linux login. Choose a saved VPN or WireGuard profile you control in NetworkManager. The profile must already have a working plugin, suitable base network and any credentials it needs. Workbench requires the system versions of `nmcli` and `busctl` with JSON support, the NetworkManager system service and permission to use the profile. It refuses root and elevated IDs.

### Use the Linux Desktop panel

On Linux, set `PROXY_WORKBENCH_HOST_VPN=1` in the environment of the Desktop process before starting it. The panel is off by default. It uses the authenticated local Desktop on 127.0.0.1. The gateway may be off or listening on loopback. Turn off gateway LAN access before using the panel.

1. Open **Gateway → Linux VPN · NetworkManager** and press **Load VPN profiles**. Opening the page and regular Desktop updates do not query NetworkManager.
2. Select the full UUID matching your own saved profile in system settings. The display is a snapshot. Use **Refresh VPN status** to update it.
3. Choose **Review connection**. Read the UUID, type, state and routing warning. **Cancel** or Escape leaves the connection unchanged. Press **Connect VPN** only if you intend to change the computer's connection.
4. To stop it, refresh the list, select the session marked **Started by Workbench**, choose **Review disconnection** and then **Disconnect VPN**. Closing Desktop leaves the VPN under NetworkManager control.

Desktop and the CLI share the login's activation record. Either can stop a matching Workbench activation. Desktop uses a single-use, 60-second confirmation for the selected operation. Refreshing the list or preparing another review replaces the pending confirmation, including across tabs. Before connecting, Desktop compares the NetworkManager instance, UUID, settings object and its `VersionId`. If this property is unavailable, the panel refuses to connect. Before disconnecting it compares the recorded active object and its live state. Avoid editing the profile in another program during a change.

If a request times out, refresh the snapshot and check NetworkManager before trying again. Enabling gateway LAN access blocks subsequent panel operations. It does not undo a change already submitted. The panel does not receive profile settings, credentials or raw tool errors.

### Choose a profile and connect from the Linux CLI

```sh
proxy-workbench host-vpn list
proxy-workbench host-vpn status
```

Match the full UUID in your system network settings. The list includes profiles visible to your account, which may include shared profiles. It omits names, endpoints and secrets. Replace `PROFILE_UUID` in the following commands with your chosen UUID.

```sh
proxy-workbench host-vpn connect --uuid PROFILE_UUID --confirm
proxy-workbench host-vpn status --uuid PROFILE_UUID
proxy-workbench host-vpn disconnect --uuid PROFILE_UUID --confirm
proxy-workbench host-vpn status
```

Each change requires its own confirmation. NetworkManager applies the existing profile, including its DNS and routing policy. This may interrupt other connections. Workbench does not edit profiles, set up automatic startup, alter routes directly or accept passwords. The CLI disables interactive privilege authorization. NetworkManager may independently use an existing desktop secrets agent.

`connect` refuses unsaved, generated, volatile and externally controlled profiles. It also refuses an existing activation of the chosen UUID and conflicts with a VPN, WireGuard, TUN or IP tunnel reported by NetworkManager, including transitions. It does not detect every tunnel created outside NetworkManager. Avoid parallel changes in other connection managers.

### Interpret the Linux result

- `status` reads current NetworkManager activation objects. `activated` means the manager reports an active connection. It does not establish a recent WireGuard handshake, Internet reachability, DNS coverage or routing of particular applications. Workbench sends no external test traffic.
- `--timeout` on either change sets a wait of 1–120 seconds after the request returns. The default is 30 seconds. Individual system tool calls have separate deadlines. A pending result can finish later. Run `status` before retrying.
- `disconnect` addresses only the specific activation returned to Workbench. A successful stop confirms that activation ended. The system or another program can still start a new one. If the original activation has already ended, `session_ended` leaves any replacement untouched.
- If the system reports missing credentials or denied access, use your normal NetworkManager settings. If the command is interrupted or reports an unknown outcome, inspect NetworkManager directly before making another change.

Add `--json` to any command for a machine-readable report. The exit code is 0 for a completed command, 1 for an operation error and 2 for invalid CLI syntax. A successful status query can report an inactive profile. The `profiles` entries include `uuid`, `type`, `state` and `managed_by_workbench`. The counters `active_profiles` and `other_tunnels` cover all observed activations even with a UUID filter. Errors include a stable `code` and a short `message`. Keep UUIDs private when sharing diagnostics.

### How Workbench remembers a Linux session

Workbench stores one activation record in the private login directory `$XDG_RUNTIME_DIR/proxy-workbench-host-vpn/activation.json` (default base `/run/user/<uid>`). Read-only commands create no files. The record binds the current UID, system bus instance, NetworkManager service owner, profile UUID, type and settings object to the active object returned by NetworkManager. A directory lock serializes changes within this login. The login account and its private runtime storage are trusted.

A missing, invalid or stale record never grants control of another activation, even for the same UUID. Restarting NetworkManager, losing the runtime directory or signing out can break the association. In these cases use the system network controls to stop a remaining connection. If saving the record fails after activation, Workbench attempts to cancel that specific activation and reports whether it confirmed the stop.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
