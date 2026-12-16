# Control an existing Linux VPN with NetworkManager

Use `host-vpn` from your normal Linux login. Choose a saved VPN or WireGuard profile you control in NetworkManager. The profile must already have a working plugin, suitable base network and any credentials it needs. Workbench requires the system versions of `nmcli` and `busctl` with JSON support, the NetworkManager system service and permission to use the profile. It refuses root and elevated IDs.

## Use the Desktop panel

On Linux, set `PROXY_WORKBENCH_HOST_VPN=1` in the environment of the Desktop process before starting it. The panel is off by default. It uses the authenticated local Desktop on 127.0.0.1. The gateway may be off or listening on loopback. Turn off gateway LAN access before using the panel.

1. Open **Gateway → Linux VPN · NetworkManager** and press **Load VPN profiles**. Opening the page and regular Desktop updates do not query NetworkManager.
2. Select the full UUID matching your own saved profile in system settings. The display is a snapshot. Use **Refresh VPN status** to update it.
3. Choose **Review connection**. Read the UUID, type, state and routing warning. **Cancel** or Escape leaves the connection unchanged. Press **Connect VPN** only if you intend to change the computer's connection.
4. To stop it, refresh the list, select the session marked **Started by Workbench**, choose **Review disconnection** and then **Disconnect VPN**. Closing Desktop leaves the VPN under NetworkManager control.

Desktop and the CLI share the login's activation record. Either can stop a matching Workbench activation. Desktop uses a single-use, 60-second confirmation for the selected operation. Refreshing the list or preparing another review replaces the pending confirmation, including across tabs. Before connecting, Desktop compares the NetworkManager instance, UUID, settings object and its `VersionId`. If this property is unavailable, the panel refuses to connect. Before disconnecting it compares the recorded active object and its live state. Avoid editing the profile in another program during a change.

If a request times out, refresh the snapshot and check NetworkManager before trying again. Enabling gateway LAN access blocks subsequent panel operations. It does not undo a change already submitted. The panel does not receive profile settings, credentials or raw tool errors.

## Choose a profile and connect from the CLI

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

## Interpret the result

- `status` reads current NetworkManager activation objects. `activated` means the manager reports an active connection. It does not establish a recent WireGuard handshake, Internet reachability, DNS coverage or routing of particular applications. Workbench sends no external test traffic.
- `--timeout` on either change sets a wait of 1–120 seconds after the request returns. The default is 30 seconds. Individual system tool calls have separate deadlines. A pending result can finish later. Run `status` before retrying.
- `disconnect` addresses only the specific activation returned to Workbench. A successful stop confirms that activation ended. The system or another program can still start a new one. If the original activation has already ended, `session_ended` leaves any replacement untouched.
- If the system reports missing credentials or denied access, use your normal NetworkManager settings. If the command is interrupted or reports an unknown outcome, inspect NetworkManager directly before making another change.

Add `--json` to any command for a machine-readable report. The exit code is 0 for a completed command, 1 for an operation error and 2 for invalid CLI syntax. A successful status query can report an inactive profile. The `profiles` entries include `uuid`, `type`, `state` and `managed_by_workbench`. The counters `active_profiles` and `other_tunnels` cover all observed activations even with a UUID filter. Errors include a stable `code` and a short `message`. Keep UUIDs private when sharing diagnostics.

## How Workbench remembers a session

Workbench stores one activation record in the private login directory `$XDG_RUNTIME_DIR/proxy-workbench-host-vpn/activation.json` (default base `/run/user/<uid>`). Read-only commands create no files. The record binds the current UID, system bus instance, NetworkManager service owner, profile UUID, type and settings object to the active object returned by NetworkManager. A directory lock serializes changes within this login. The login account and its private runtime storage are trusted.

A missing, invalid or stale record never grants control of another activation, even for the same UUID. Restarting NetworkManager, losing the runtime directory or signing out can break the association. In these cases use the system network controls to stop a remaining connection. If saving the record fails after activation, Workbench attempts to cancel that specific activation and reports whether it confirmed the stop.
