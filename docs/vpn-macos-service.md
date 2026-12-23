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

## Choose the IPv6 policy

By default, the Mac default-route profile captures and rejects IPv6.
To allow TCP to public IPv6 destinations through the same HTTPS proxy,
select **Allow IPv6 TCP through this HTTPS proxy** before export.
This requires the most recent successful check of this access to show
both an IPv6 destination and an IPv6 exit in the same observation.
The proxy itself still has an IPv4 address. The profile keeps DNS over
HTTPS through that proxy and blocks other UDP, including QUIC.

Both versions use the filename `macos-personal-default-tun.yaml`. Keep
each in its own private directory. Use `--confirm-ipv6` for every
command below that takes `--profile` **only** for the IPv6 TCP export.
The command checks the exact file bytes against the chosen policy.
A mismatch in either direction fails with `invalid_default_tun`. Check
your original export and repeat the review if needed. The file and the
syntax check cannot establish current IPv6 reachability.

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
```

For the IPv6 TCP export only, run `set -- "$@" --confirm-ipv6` in the
same shell. Then preview the selected profile.

```sh
proxy-workbench "$@"
```

Check the version and hashes before proceeding. For IPv6 TCP, also check
`ipv6_tcp` is `via_approved_https` and `direct_ipv6` is false. These fields
describe the profile rules. The preview creates nothing. Keep the same
arguments and use the returned `confirmation` to write the two files.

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
helper and verifies the intended publisher independently. In a standalone
installation the service checks the certificate class and the administrator
commands also check the supplied Team ID. For installations that depend
on a particular Desktop build, [pair the two signed programs](#pair-the-helper-with-signed-desktop)
before the first start.
The reviewed profile must be installed as `default.json` with its exact
digest. The administrator owns all files, including the system property
list in `/Library/LaunchDaemons`. Do not load a property list from a
user-writable directory.

The job has no automatic startup, restart or firewall rule. Direct
traffic may resume after it stops. Before trusting the connection, verify
[the service and route status](vpn-macos-status.md) and check the real
DNS and traffic path with your own observer. Stop the service before any
file change. No automatic update or live revocation of this copy is provided.

## Pair the helper with signed Desktop

**Source checkout after 3.2.0.** This optional step applies to one
administrator-installed `/Applications/Proxy Workbench.app` and the
separately installed system helper on the same Mac. It does not install
or sign either program. Both need Developer ID Application signatures
from the same independently verified team. Use the Desktop version built
for this helper. The unsigned installer test and an ad hoc local build
cannot establish this pairing.

1. Have the administrator install the fixed files above and load the system
   job **without starting it**. Keep the Desktop bundle, its Contents and
   MacOS directories and its launcher owned by root, free of extended ACLs
   and group or other write access. Keep the launcher readable by the
   ordinary account. Confirm no root Mihomo process remains and the
   dedicated PF anchor and its receipt are clear.
2. As the ordinary account, use your original private export and the
   publisher's independently obtained ten-character Team ID.

   ```sh
   proxy-workbench vpn-policy macos-status installed approve-install \
     --profile ./macos-personal-default-tun.yaml --team-id "${TEAM_ID:?}"
   ```

3. Check `desktop_version`, `desktop_signature_verified`, the stopped job
   and the exact helper, profile and Desktop **launcher** hashes in
   `administrator_command` against your independent build and profile
   records. The preview makes no changes. The administrator reviews and
   runs that single command as described [below](#control-an-installed-job).
   Require `approved signed Desktop installation, observed stopped`.
4. Repeat with `status`. Require `desktop_approval_present` in the preview
   and `verified signed Desktop installation, observed stopped` from the
   administrator command. Only the latter confirms the protected record.
   If the first reply was lost, check status before trying again.

The helper creates a private `desktop.approved` file once. It binds the
publisher, app version and launcher, helper, core, system plist and
profile. The service and control commands check that record on subsequent
starts. A damaged record, changed signed app or missing Desktop stops
startup and PF activation. Normal `stop` still checks the job, core and
profile without depending on Desktop. PF recovery needs neither the app
nor the profile.

A separate standalone installation has no pairing file. If you expect
a paired installation and see `standalone` or a missing approval, stop
and have the administrator investigate. Protect the record with the
other installation files. Do not remove it to resolve a mismatch.
Before updating or retiring a pair, stop the job, confirm core exit,
complete any [PF recovery](#local-recovery) and unload the job under
local administration. Review and approve a fresh installation together.
There is no in-place overwrite or automatic pairing on upgrade.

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

For the IPv6 TCP export, append `--confirm-ipv6` to `approve-install`,
`status`, `start`, `stop` and `pf-arm` previews. The generated administrator
command binds the choice through the exact profile digest. Keep that
command unchanged. The separate `pf-status` and `pf-release` operations
take no profile or IPv6 flag.

1. Check the returned action and observed service state. This preview
   validates the export format, checks the helper's Developer ID signature
   and Team ID, and reads the loaded job twice. It cannot read the installed
   profile. No command has been sent to launchd to change state.
2. Review `administrator_command` privately with the administrator. It
   contains the fixed helper path, `macos-control`, action, Team ID,
   helper and profile SHA-256 values, run count, PID and a digest of the
   process start time. A stopped job uses dashes for PID and start time.
   Paired commands include the launcher hash. The administrator must
   use `approve-install`, `start` and `pf-arm` previews within two minutes
   of their `--reviewed-at` time. Regenerate expired or older commands.
   Compare the profile digest to the **contents** of the approved `default.sha256`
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
5. On a signed Mac Desktop, use **Sources → VPN setup → Installed macOS
   tunnel** and select **Check after administrator start** or **Check
   after administrator stop**. Confirm [the local observations](vpn-macos-status.md#follow-an-administrator-command-in-desktop)
   and keep the panel open. It waits up to 30 seconds for two matching
   readings. Desktop never receives or runs the administrator command.
   If a check fails or times out, inspect status before any further action.

Start requires a readable, empty dedicated PF anchor with no outstanding
`pf.expected` receipt, even if PF was reloaded. This check does not enable PF.
The helper also checks for an existing root Mihomo process. An unknown
result blocks a start. Inspect the installation and PF status locally.
There is no automatic restart or automatic release.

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
In `/etc/pf.conf` the line goes before the first `anchor` line and after the
scrub, nat, rdr and dummynet lines. PF refuses a filter rule above them. In
the output of `pfctl -s rules` only scrub lines may stand before the hook.
If this setup is absent, stop here. Workbench never provisions the hook,
changes root rules, enables PF or flushes existing states. Keep an authorized
local terminal open and check recovery first. With either profile, the
filter still blocks new outbound IPv6 off the selected tunnel on covered
interfaces. The proxy connection uses IPv4.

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
   the reviewed command including its final flag within two minutes.
   The caller supplies no endpoint, interface, anchor or rules. The helper checks the
   installed HTTPS exit, the running job's utun socket, both sampled routes
   and the rules read back from PF. Repeat the administrator status check.
   An error after loading may leave the block in force.

3. To stop the tunnel, use the normal `stop` procedure. The filter remains
   until separately released. Do not replace the job or reconnect another
   VPN while the filter is armed. Interface names can be reused.

### Local recovery

1. At the physical console, keep sensitive programs closed. Use the
   reviewed administrator `pf-status` command. After a lost connection
   or a crash the block can remain in place. If direct traffic is still
   unacceptable, leave the filter loaded.
2. Use normal `stop` if the service is running. Confirm the job is stopped
   or unloaded and the root Mihomo process is gone. Check any other
   root Mihomo jobs with the administrator first. An active or changing
   job, ambiguous output or a remaining core prevents release.
3. When direct traffic is acceptable for all users, run the reviewed
   administrator `pf-release` command with `--accept-direct`. To clear the
   rules or a leftover receipt, type `RELEASE`, a space and the six digits
   displayed in that terminal within 60 seconds. There is no confirmation
   through a pipe. Repeat `pf-status` and require `PF anchor empty` and
   exit code zero. Verify normal routes and DNS separately.

These two PF actions work without the profile, Internet access or a loaded
job. A terminal prompt cannot prove physical presence. Use a local session.
After a lost reply, inspect status and repeat release if necessary, including
when the anchor is already empty but a receipt remains. A new activation
requires a fresh start and separate PF approval.
If PF is disabled, the first hook changes or the receipt and rules differ,
the helper refuses to clear an occupied anchor. Have the administrator
compare its listing with the protected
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
Mihomo 1.19.35 accepted both default-route variants in offline syntax
checks. For each, the CLI generated both files and Apple's `plutil -lint`
accepted the property list.
The ordinary CLI, Rust control and service paths were tested together with
private fixtures and simulated OS responses. [These tests](../tests/vpn/macos/test_macguard155.py)
cover approval, mismatched signatures, changed installations, stale starts,
remaining core processes, refused releases and recovery after a lost reply.
The real signed pair, terminal interaction, system job, PF, network changes,
ownership of a live utun, DNS behavior and cleanup on a physical Mac
have not been verified.
