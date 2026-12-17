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
credentials or apply another profile. PF requires separate approval.

## Optional PF filter

**A local administrator must be present. Arming can cut off remote access,
local network traffic, DNS and even network renewal.** The filter stays
loaded when the helper returns or Mihomo stops. Releasing it can immediately
restore direct traffic.

Use only a separately installed, signed helper supporting these actions.
The Mac must already have PF enabled with this dedicated, empty anchor
called by the first root filter rule.

```text
anchor "org.proxyworkbench.personal-tun" out on ! lo0 all
```

The administrator must verify that filtering covers the relevant interfaces,
that no other policy skips it and that nobody else manages the anchor.
If this setup is absent, stop here. Workbench never provisions the hook,
changes root rules, enables PF or flushes existing states. Keep an authorized
local terminal open and check recovery first.

1. As an ordinary user prepare the two commands below. Each prints a
   preview. Keep the two reviewed `administrator_command` values offline.
   Verify the helper path, Team ID and executable digest independently.
   In the administrator terminal run the reviewed **status** command only.
   Require `PF anchor empty`. Never execute a preview through shell expansion.

   ```sh
   proxy-workbench vpn-policy macos-status installed pf-status --team-id "${TEAM_ID:?}"
   proxy-workbench vpn-policy macos-status installed pf-release --team-id "${TEAM_ID:?}" --accept-direct
   ```

2. With the reviewed system job already running, prepare the activation
   command as an ordinary user.

   ```sh
   proxy-workbench vpn-policy macos-status installed pf-arm --team-id "${TEAM_ID:?}" \
     --profile ./macos-personal-default-tun.yaml --accept-disconnect
   ```

   Review it using the same administrator checks as for `stop`. The
   administrator explicitly accepts the disconnection risk by running
   the reviewed command including its final flag. No endpoint, interface,
   anchor or rule text is supplied by the caller. The helper checks the
   installed HTTPS exit, the running job's utun socket, both sampled routes
   and the rules read back from PF. Repeat the administrator status check.
   An error after loading may leave the block in force.

3. To stop the tunnel, use the normal `stop` procedure. The filter remains
   until separately released. Do not replace the job or reconnect another
   VPN while the filter is armed. Interface names can be reused.

### Local recovery

At the physical console, use the reviewed administrator `pf-status` command.
When direct traffic is acceptable, run the reviewed `pf-release` command
with `--accept-direct`, then repeat `pf-status` and require `PF anchor empty`.
These two actions work without the profile, Internet access or a loaded
job. After a lost reply, inspect status and repeat release if necessary.
If the receipt or rules differ, the helper refuses to clear an occupied
anchor. Have the administrator compare its listing with the protected
`pf.expected` file and reconcile only that dedicated anchor using the
site's local PF recovery procedure. Never flush global rules or states.

This is an opt-in filter for new outbound traffic. Existing PF states may
continue, including sessions started before activation. It does not guard
startup, follow interface changes or restore itself across PF reloads or
reboots. A matching anchor does not establish traffic protection. See the
[rule scope and ownership limits](vpn-helper.md#macos-pf-control). Live PF
syntax, controller ownership, crash behavior and recovery on hardware
remain unverified. Test these separately on an isolated Mac before relying
on this workflow.

## Verification scope

On macOS ARM64, Chrome exported a test account after explicit consent.
Mihomo 1.19.35 accepted the profile with its syntax check. The CLI
generated both files and Apple's `plutil -lint` accepted the property list.
The ordinary CLI and Rust control path were tested together with temporary
files and simulated tool responses, including rejected signatures and changed
processes. The signed system job, network changes, ownership of a live utun, DNS
behavior and cleanup on a physical Mac have not been verified.
