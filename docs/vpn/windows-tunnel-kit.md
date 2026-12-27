# Prepare a private Windows tunnel kit offline

Use this source-checkout tool to hand a reviewed personal tunnel to a local
administrator. It is separate from the desktop installer. Both commands run
without elevation. They never download, launch or register a program, install
drivers, change existing permissions or touch network settings.

**Plan for loss of network access.** The current service uses a persistent
Windows Filtering Platform guard. After activation its rules can survive a
crash or reboot and leave the machine offline. Have a local administrator
at the physical console with the [recovery instructions](../development/vpn-windows-service.md)
available offline. Do not rely on a remote session. Only proceed on a test
machine where this interruption is acceptable.

## Gather the approved inputs

Use Python 3.13 or later and run from the root of a trusted source checkout.
Use private local storage, with no links, shared folders or mapped drives.
The profile and kit may contain readable passwords. Keep them out of source
control, cloud sync, support reports and public release artifacts.

1. Follow [profile approval and service build](../development/vpn-windows-service.md).
   Obtain the original Windows default-route export and **separately** the
   reviewed `profile.sha256`. Compare all lines through an independent
   trusted channel. Preserve the 64 lowercase hex characters and LF on
   the first line. Baseline x64 also requires the second line that
   approves the exact core size and SHA-256.
2. Obtain the current guard-capable `service.exe` for the target computer
   and the administrator-approved SHA-256 of those exact final bytes from
   an independent build record. Never derive the expected hash from the
   received EXE. The tool cannot identify the service version or establish
   publisher identity from a PE header.
3. Bring the matching unmodified [pinned Mihomo ZIP](../../proxy_workbench/vpn-cores.json).
   Keep its exact release filename. Use the same [Windows core choice](../development/vpn-windows-service.md#choose-the-windows-core)
   throughout. Set `$arch` to `amd64` for standard x64, `amd64-compatible`
   for baseline x64 or `arm64` for Windows ARM64. The machine doing the
   preparation may have a different architecture.

## Create and verify

The PowerShell example uses absolute paths below an existing private
folder. Set `$serviceHash` to the independently approved SHA-256. For
baseline x64 or ARM64 change `$arch` and provide the matching inputs.
Both x64 choices use the native x64 service. Use an ordinary console.

```powershell
$work = Join-Path $HOME 'TunnelReview'
$arch = 'amd64'
$tool = 'packaging/prepare_windows_tunnel.py'
$kit = Join-Path $work 'kit'
$trusted = @('--arch', $arch, '--service-sha256', $serviceHash,
    '--approval', (Join-Path $work 'approval/profile.sha256'))
$inputs = @('--service', (Join-Path $work 'service.exe'),
    '--archive', (Join-Path $work "mihomo-windows-$arch-v1.19.35.zip"),
    '--profile', (Join-Path $work 'windows-personal-default-tun.yaml'),
    '--output', $kit)
python $tool prepare @trusted @inputs --confirm-owner --confirm-network-loss
```

**After 3.2.0, from source.** If the approved profile carries TCP over
IPv6, append `--confirm-ipv6` to **both** `prepare` and `verify` and use
`-ConfirmIPv6` in the PowerShell preflight. Leave these options out for
the default IPv4-only profile. The native service must support the
selected format. Do not edit the profile or its digest to force a match.

`--confirm-owner` authorizes copying the reviewed profile and credentials.
`--confirm-network-loss` records acceptance of the persistent guard for this
specific profile. Without that flag the command refuses with
`network_loss_confirmation_required`. No operation here activates the guard.

Check for exit code 0 and JSON `ok` equal to `true`. Record
`checksums_sha256` separately. The destination must be new. No existing
kit is updated. Transfer the complete folder securely, preserving exact
bytes. On receipt repeat the following check from the same trusted source
revision, with the receiving paths and independently supplied approvals.

```powershell
python $tool verify @trusted --kit $kit
```

Compare both `core_bytes` and `core_sha256` to the reviewed preview and
compare the two `checksums_sha256` values before installation. On any failure
(exit code 2), stop and review the inputs. Do not edit the kit in place.
Verification checks the exact file set, both PE32+ console images and their
architecture, executable hashes, canonical Windows profile, approvals and
notices. It regenerates the checksum listing without trusting its contents.
Preparation also checks the ZIP size, hash and single expected member
against the current project pin.

## Administrator handoff

For the [manual administrator procedure](../development/vpn-windows-service.md#administrator-installation),
copy only these five ordinary files into the protected service directory.

| File | Expected content |
| --- | --- |
| `service.exe` | Exact approved service build |
| `mihomo.exe` | Unchanged pinned executable from the ZIP |
| `profile.json` | Original export, byte for byte |
| `profile.sha256` | Exact external approval |
| `guard.approval` | ASCII `pwb-wfp-v1`, one space, then all bytes of `profile.sha256` including LF |

Keep `SHA256SUMS`, `LICENSE` (Workbench AGPL-3.0-only), `LICENSE-x-sys`, `LICENSE-wf`,
`LICENSE-netipx` (Go dependencies) and `NOTICE.txt` with the private review records. The notice links to the
Mihomo GPL v3 license and matching source tag. This personal kit is unsuitable
for public redistribution. Review source, license and driver requirements
separately before distributing software.

Recheck installed hashes, permissions and signatures independently. Never
launch files from the kit. For emergency recovery, the local administrator
can use the installed service's `--release-guard --allow-direct` command
under the conditions in the service guide. This permits direct traffic.
The packaging checks do not test Windows installation, signatures, ACLs,
filter enforcement, routing, DNS, crash recovery or the recovery command.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
