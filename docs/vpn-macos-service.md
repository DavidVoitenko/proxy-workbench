# Prepare a personal TUN profile for macOS

This checkout supports profile generation, an offline check with the
installed core, and preparation of files and control commands for an
administrator. The Mac
service requires a separately signed helper. No signed helper ships with
this checkout. A successful export is not proof of a running VPN.

## Select the target system

Open **Sources → Show VPN setup for this session**, then **VPN setup**.
Select one recently checked personal proxy. Choose **macOS** in the
profile's target selector before confirming trust. Linux remains the
default for existing exports. Changing platforms clears your approval.

- **Personal split TUN profile** captures only the listed routes and
  the chosen DNS address. The client does not select a system resolver.
  See [the split profile](vpn-devices.md#save-a-personal-split-tun-profile).
- **Personal TUN for the default route** requires one personal HTTPS
  proxy and a separate public DNS over HTTPS endpoint with a certificate
  covering its IP. Use the same input requirements as the
  [Linux default route](vpn-linux-tun.md#save-the-default-route-profile).
  DNS uses `/dns-query` through the selected exit.

Both Mac profiles leave the device name unset. The [pinned core](https://github.com/MetaCubeX/mihomo/blob/v1.19.35/listener/sing_tun/server.go)
chooses an available `utun` name at startup. The default route requests
[native DNS configuration](https://wiki.metacubex.one/en/config/inbound/tun/).
Split routing disables this change. Local resolvers, application-specific
DNS and routing outside TUN need independent verification.

The check uses the installed executable with `-t` and sends the generated
document on standard input. No tunnel starts. Confirm the scope, then
approve credentials separately if present. Protect the downloaded file.
The exported profile can contain plaintext credentials and is independent
of future changes in Desktop.

## Prepare the administrator handoff

For the default route only, on a Mac with the pinned core installed in
the selected Workbench data folder, work as a regular user inside an
owner-only directory. The downloaded file is JSON in a YAML-compatible
format. Use the exact bytes from the Mac export.

```sh
umask 077
chmod 600 macos-personal-default-tun.yaml
set -- vpn-policy macos-service --profile ./macos-personal-default-tun.yaml \
  --data "${DATA:?}" --output ./mac-service --confirm-owner
proxy-workbench "$@"
```

Check the version and hashes before proceeding. The preview creates
nothing. Use the returned `confirmation` to write the two files.

```sh
proxy-workbench "$@" --confirm "${CONFIRMATION:?}"
```

The new private directory contains `org.proxyworkbench.personal-tun.plist`
and `default.sha256`. It does not contain another copy of the account,
the profile, the helper or the executable. A change to the profile, output
path or active core invalidates the plan. The command does not register a
daemon or request elevation.

## Administrator checks

Review the original profile, checksum and property list together.
The job uses the [fixed installation layout](vpn-helper.md#macos-launchd-service).
The administrator supplies a trusted, Developer ID Application signed
helper and verifies the intended publisher independently. The runtime
checks the certificate class without pinning a specific Team ID.
The reviewed profile must be installed as `default.json` with its exact
digest. The administrator owns all files, including the system property
list in `/Library/LaunchDaemons`. Do not load a property list from a
user-writable directory.

The job has no automatic startup, restart or firewall rule. Direct
traffic may resume after it stops. Before trusting the connection, verify
[the service and route status](vpn-macos-status.md) and check the real
DNS and traffic path with your own observer. Stop the service before any
file change. No automatic update or live revocation of this copy is provided.

## Control an installed job

Use this only after an administrator has independently verified the publisher,
installed a signed build of `vpn-helper` with `macos-control`, and loaded
the reviewed system plist from its fixed path. The ordinary account needs
read access to the helper executable, **never** to the system profile or
its digest. Keep your original private export and obtain the expected
10-character Team ID independently from the publisher.

As the ordinary user, prepare one command at a time. Set `ACTION` to
`status`, `start` for a stopped job or `stop` for a running job.

```sh
ACTION=status
proxy-workbench vpn-policy macos-status installed "$ACTION" \
  --profile ./macos-personal-default-tun.yaml --team-id "${TEAM_ID:?}"
```

1. Check the returned action and observed service state. This preview
   validates the export format, checks the helper's Developer ID signature
   and Team ID, and reads the loaded job twice. It cannot read the installed
   profile. No command has been sent to launchd to change state.
2. Review `administrator_command` privately with the administrator. It
   contains the fixed helper path, `macos-control`, action, Team ID,
   helper and profile SHA-256 values, run count, PID and a digest of the
   process start time. A stopped job uses two final dashes. Compare the
   profile digest to the **contents** of the approved `default.sha256`
   and verify the installed executable separately. Treat this output as
   sensitive. Do not pipe it into a shell or share it in diagnostics.
3. If approved, the administrator runs only that reviewed command in an
   already authorized root session. Keep Python and Desktop unprivileged.
   The helper checks its own live signature, executable, fixed plist,
   pinned core, installed profile and digest. For a running job it also
   checks the root process and compares its open standard input and mapped
   executable to the installed profile and core by device and inode.
4. `status` only reports observations. `start` requests a launch without
   forcing a restart. `stop` requests SIGTERM through the fixed system job.
   Acceptance does not establish completion. Check again with a fresh
   `status` preview and the [ordinary route and DNS check](vpn-macos-status.md).
   Direct traffic may resume after stopping.

If the job or process changes, wait for the transition to finish and prepare
a fresh command. After a timeout, check status before attempting another
action. For a signature, file, profile or open descriptor mismatch, ask the
administrator to inspect the installed set. Do not relax file permissions.
Missing or unfamiliar diagnostic fields also prevent control. The checks
are sequential. Keep other administrators from replacing files or reloading
the job during a review. The handoff does not install a daemon, prompt for
credentials, apply another profile or add a kill switch.

## Verification scope

On macOS ARM64, Chrome exported a test account after explicit consent.
Mihomo 1.19.35 accepted the profile with its syntax check. The CLI
generated both files and Apple's `plutil -lint` accepted the property list.
The ordinary CLI and Rust control path were tested together with temporary
files and simulated tool responses, including rejected signatures and changed
processes. The signed system job, network changes, ownership of a live utun, DNS
behavior and cleanup on a physical Mac have not been verified.
