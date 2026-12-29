# Install or restore a pinned mihomo core

This installer belongs to the [personal exit tools](vpn-foundation.md). Workbench ships a [release manifest](../../proxy_workbench/vpn-cores.json) for [mihomo v1.19.35](https://github.com/MetaCubeX/mihomo/releases/tag/v1.19.35). The external program keeps its [upstream license](https://github.com/MetaCubeX/mihomo/blob/v1.19.35/LICENSE). Installing or restoring it never runs the binary, starts a service, opens a tunnel, or changes network settings.

## Inside the desktop downloads

Since 4.0.0 these downloads bring the core for their own system and processor along, so the first connection needs no network: in a network where GitHub is closed the app could otherwise never start.

| Download | Where the files lie |
| --- | --- |
| Windows installer, portable ZIP and portable kit | beside `proxy-workbench-gui.exe` |
| macOS DMG and ZIP | `Contents/Resources/proxy_workbench/core` inside the app |
| Linux AppImage | `usr/bin` inside the image |

There are always three files: the unmodified release archive, such as `mihomo-windows-amd64-v1.19.36.zip`, `mihomo-LICENSE.txt` with the GNU GPL v3 and `mihomo-SOURCE.txt` with the address and commit of the exact source. The archive is never unpacked or repacked by the build. It is compared with the packaged manifest when it is packed and again by the app at the first connection, which then puts the program into your data folder as described below. That takes about 70 MB. A full disk gives `disk_full`.

- A core that is already installed in your data folder stays in use. An update of the app brings the archive of its own version, and `--download` takes it from there.
- If the archive is missing or damaged, for example because an antivirus removed it, the app downloads it as before. [What to do about the antivirus](../program/download-warnings.md#the-antivirus-removes-only-the-network-component).
- An x64 app on Windows for Arm, and an Intel app on a Mac with Apple silicon, run the core of the real processor. They download that one. So does an old Intel or AMD computer that needs the [`compatible` build](#older-intel-or-amd-computers).
- pip, pipx, the container image and a source folder have no core inside and download it. In a source folder `python packaging/pack_core.py` puts it into `proxy_workbench/core`.

The bare `proxy-workbench-gui.exe` and `proxy-workbench-cli.exe` of a release have nothing inside either. Take the ZIP instead.

Mihomo is a program of other authors under the GPL-3.0. Proxy Workbench starts it as a separate process and stays under the AGPL-3.0-only license. [All notices](../../THIRD_PARTY_NOTICES.md).

## Choose a source

Run as your own user. Pass the same local Workbench data directory to every command. This example uses a macOS arm64 archive. For a different computer, select the archive matching the operating system and CPU in the packaged manifest.

```sh
python -m proxy_workbench.vpn_distribution --data ./data --status
python -m proxy_workbench.vpn_distribution --data ./data --archive ./mihomo-darwin-arm64-v1.19.35.gz
```

If you want Workbench to fetch the package instead, explicitly request the download.

```sh
python -m proxy_workbench.vpn_distribution --data ./data --download
```

Only `--download` contacts the network, and in a desktop download that has the core inside not even that. By default the installer uses HTTPS to the pinned release asset under `github.com/MetaCubeX/mihomo/releases/download/` and allows one HTTPS redirect to a GitHub release asset host. No command accepts a custom URL, version override or caller-supplied digest.

### Older Intel or AMD computers

**After 3.2.0, from source.** If the core reports that it needs a
processor with v3 microarchitecture support, use the `compatible`
build for your x86-64 system. On an M-series Mac, including under
Rosetta, install the regular ARM64 build. ARM64 and x86-64 are
different architectures. A baseline x86-64 executable cannot be
selected on ARM64.

Use a file from the [official Mihomo v1.19.35 release](https://github.com/MetaCubeX/mihomo/releases/tag/v1.19.35).
Choose exactly one matching archive. These are optional direct dependencies
managed by the Workbench installer. They are distributed separately.

| System | Compatible archive | Archive SHA-256 |
| --- | --- | --- |
| Intel Mac | `mihomo-darwin-amd64-compatible-v1.19.35.gz` | `59d6ff6d2e9d38ea5716e430edb400c3492eafb4e9e3eda6b3d933dd5f6f6147` |
| Linux x86-64 | `mihomo-linux-amd64-compatible-v1.19.35.gz` | `798912cbd19709af3851cfa774870c60750f6475d78dbf3379b56c68cd81ed6f` |
| Windows x64 | `mihomo-windows-amd64-compatible-v1.19.35.zip` | `ef7dd4dfd66a3c0f89325b6a69a946ca0962f5419c2e35df70d64647cde5dc6a` |

Stop active clients first. For example, on Linux x86-64 run the
following commands with your own private data folder.

```sh
proxy-workbench vpn --data ./data --cpu compatible --archive ./mihomo-linux-amd64-compatible-v1.19.35.gz
proxy-workbench vpn --data ./data --inventory
```

You can also use `--download --cpu compatible` to fetch the exact
archive online. A fresh installation defaults to `standard`. Check
for `"cpu": "compatible"` in the status or inventory. Omit `--cpu`
to keep the selected build on a subsequent update. For repair, pass
the matching archive to `--repair`. The installer will reject the
other build even with the same version number.

To switch back, install the matching standard archive with
`--cpu standard`. A build switch verifies the old file, leaves it on
disk and clears the previous version selection. Rollback is only for
an older pinned release of the **same build**. A separate system
helper or service keeps its installed binary until the administrator
reviews and approves the change. Do not copy one executable over the
other or edit `active.json`.

The [pinned manifest](../../proxy_workbench/vpn-cores.json) records archive
and executable digests and sizes. The three standard x86-64 executables
carry `GOAMD64=v3`. All three compatible files carry `GOAMD64=v1`.
[Go’s processor requirements](https://go.dev/wiki/MinimumRequirements)
include AVX2 at v3. This selection addresses CPU support only. System
requirements and version-specific security fixes are separate.

A Debian x86-64 guest emulating a Nehalem CPU with no AVX or AVX2 and
no external network adapter rejected the standard executable at startup.
The compatible build passed `-v` and Workbench's configuration check.
An update without `--cpu` preserved that selection. On an Apple silicon
Mac the compatible Intel executable passed version and syntax checks
under Rosetta with the network disabled. The installer itself required
ARM64 on this computer. Windows package checks and cross-compilation
do not establish that the service starts on a physical Windows machine.

### Check for AVX2 before installing

**After 3.2.0, from source.** In **VPN setup**, choose **Check component
files**. The report tells you which x86-64 build is selected if its file
passed verification. Before the first installation it can also suggest
the [compatible build](#older-intel-or-amd-computers). In a terminal run
the following with your own data folder.

```sh
proxy-workbench vpn --data ./data --inventory --cpu-info
```

Read `cpu_info.avx2` separately from `ok`. The usual exit status and
`active.verified` describe the installed files. For example, before the
first installation the result can include `code: not_installed`, exit 1
and `cpu_info.suggestion: compatible` together. No directory is created.

| AVX2 signal | Interpretation |
| --- | --- |
| `reported` | The operating system reports AVX2. This does not establish support for all v3 instructions. |
| `not_reported` | The operating system did not report AVX2. If the standard build fails, consider the compatible archive. |
| `unknown` | The feature could not be checked consistently. No x86-64 build change is suggested. |
| `not_required` | Use the native ARM64 core, including on Apple silicon under Rosetta. |

The hint reads only one operating system feature. It neither executes a
core nor selects or downloads one. The result contains no raw processor
flags or model. The Linux reader looks for `avx2` in the
[kernel's CPU flags](https://docs.kernel.org/arch/x86/cpuinfo.html).
A virtual machine can expose a different instruction set from its host.
An absent flag alone cannot establish the capabilities of the physical
CPU. On Intel Macs Workbench reads
[`hw.optional.avx2_0`](https://github.com/apple-oss-distributions/xnu/blob/main/bsd/kern/kern_mib.c).
On Windows 10 version 2004 and newer the check uses
[`IsProcessorFeaturePresent`](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-isprocessorfeaturepresent)
with `PF_AVX2_INSTRUCTIONS_AVAILABLE`.

### Optional public mirrors

Prepare your own public GCS or S3 bucket first. Workbench supplies no bucket.
Place an exact copy of the pinned compressed archive at
`mihomo/<version>/<archive>`, for example
`mihomo/v1.19.35/mihomo-linux-amd64-v1.19.35.gz`. Preserve the compressed
bytes and serve them directly without HTTP content encoding or redirects.

Use `--mirror` once for each approved download source, in order. Replace the
example bucket names before running either command.

```sh
proxy-workbench vpn --data ./data --download --mirror github --mirror gcs:your-public-bucket
proxy-workbench vpn --data ./data --download --mirror s3:your-first-bucket --mirror gcs:your-second-bucket
```

The list replaces the default. The second example never contacts GitHub.
Specify one to three distinct entries. Bucket names must contain 3 to 63
lowercase ASCII letters, digits or hyphens, with a letter or digit at both
ends. The only bucket endpoints are `storage.googleapis.com/BUCKET/` and
`s3.amazonaws.com/BUCKET/` over HTTPS. Choose a bucket that serves the
object directly on that endpoint. The installer sends no cloud credentials
or cookies and never transfers a signed GitHub query to a bucket.

An unavailable source or a failed HTTP request advances to the next approved
source. A refused redirect, wrong size or checksum mismatch stops installation.
All attempts and the GitHub redirect share a 120-second download budget.
Each source receives an equal share of the remaining time, reserving time
for later entries. Responses after the deadline are discarded. A blocking
system DNS lookup can delay return. Archive and binary verification always
use the packaged manifest, independently of the selected source.

The package covers arm64 and amd64 builds for macOS, Linux and Windows. Windows installation requires Python 3.13 or later for private directory creation. Use a private local data folder on Windows. The installer checks for reparse points but does not audit an existing folder's Windows ACL. Core execution support is a separate platform decision.

## Move a previous Intel selection to Apple silicon

**After 3.2.0, from source.** The VPN core runs as a separate process.
When macOS [reports Rosetta translation](https://developer.apple.com/documentation/apple-silicon/about-the-rosetta-translation-environment/),
Workbench selects `darwin-arm64` just as it does in the native Mac app.
A physical Intel Mac continues to select `darwin-amd64`.
The choice applies to Mihomo, the offline sing-box check and the platform
shown by `vpn --inventory`. No client is installed by the architecture check.

On a Mac with an M-series chip, check the existing selection before moving it.
Close Desktop and stop any user processes that use this data directory.
Substitute your actual data folder and the approved local ARM64 archive.

```sh
proxy-workbench vpn --data ./data --inventory
proxy-workbench vpn --data ./data --move-from-intel ./mihomo-darwin-arm64-v1.19.35.gz
proxy-workbench vpn --data ./data --status
```

Use the middle command only for a previous verified `darwin-amd64`
selection when the inventory reports `platform_mismatch`. The command
checks the existing Intel executable, the complete ARM64 archive and the
new executable against the packaged pins. It keeps the old file, writes
the new selection atomically and clears the incompatible rollback choice.
A valid ARM64 file left by an interrupted move can be reused. An unexpected
file, a changed active selection or a retired Intel release stops the move.

If the final reply is lost, check `--status` first. An active `darwin-arm64`
release needs no further move. For a first installation use `--archive`.
The command never downloads or starts a process, changes a route, or
replaces an administrator-installed helper. Existing copies of sing-box
must be [checked separately](../vpn/vpn-subscription.md#check-the-installed-sing-box-core-from-desktop).

## Verification and rollback

1. The installer checks the exact archive length and SHA-256 before decompression. It reads a GZIP stream or the one expected regular ZIP member. No archive path is used as a destination.
2. It bounds the decompressed bytes, checks their length and SHA-256, then publishes a versioned file in `vpn-core` under the selected data directory. On POSIX the directory is owner-only and the executable has mode 0500. A shared writable data folder, links or unexpected permissions cause refusal.
3. After verifying the installed file it replaces the active version record atomically. If the record update fails, the previously selected version remains selected. An unselected versioned file can remain after an interruption. Repeating the installation is safe.
4. `--status` checks the selected binary again and reports the verified version and platform. `not_installed` means no selected binary was found. `binary_mismatch` means the file failed verification. `untrusted_version` means the selection is outside the release policy or invalid. No local paths, digests, signed download URLs or process output appear in the report.

For an update, install the release pinned by the new Workbench package. A rollback is available only if a previous installation exists, its bytes still match, and the packaged manifest still authorizes that older version for the same platform. The initial manifest pins a single version, so a first installation has no rollback.

```sh
python -m proxy_workbench.vpn_distribution --data ./data --status
python -m proxy_workbench.vpn_distribution --data ./data --rollback
```

When `rollback_available` is true, the rollback command verifies the older file again and selects it. It consumes that rollback choice. Another explicit installation selects the current packaged release. Running processes are unaffected.

## Diagnose the installation offline

Run `proxy-workbench vpn --data ./data --inventory` or call `inventory(data)` to check the selected and rollback files separately. The check reads the packaged manifest, validates the selection for this computer and verifies each authorized file's size, permissions and SHA-256. It creates no folders, locks or files. It ignores unselected files left after an interruption.

The report includes `platform`, the current packaged `pinned_version`, and two entries named `active` and `previous`. Each entry has a `version`, `verified`, `code` and `recommendation`. A version identifies the expected release, even when its file is damaged. Only `verified: true` confirms the file. Untrusted versions are omitted as `null`. The report contains no local paths, account names or hashes.

| Result | Next step |
| --- | --- |
| Active `ok` | `keep` the verified version. After rollback, `update_optional` indicates a newer packaged pin. |
| Active `not_installed` | Use `--archive` to install the current release (`install_archive`). |
| Active `binary_missing` or `binary_mismatch` | When `repair_available` is true, use `--repair` with that entry's version and platform (`repair_archive`). The check does not search for an archive. |
| Previous `ok` | When `rollback_available` is true, `--rollback` can select this verified file without an archive. |
| Previous `no_previous` or `retired_version` | No rollback was recorded or this package no longer permits it. |
| Previous `binary_missing` or `binary_mismatch` | Check private storage. `--repair` applies only to the selected release. |
| `platform_mismatch`, `untrusted_version` or `invalid_manifest` | Check the computer, selection or Workbench package before proceeding. |
| `disk_full` | Free about 100 MB on the disk of the data folder and repeat. |
| `unsafe_path`, `unsafe_permissions` or `storage_error` | Check the private folder and files. Links and unsafe permissions block recovery recommendations. |
| `changed_file` | Retry after any installation or file changes finish. |

Top-level `ok` requires a verified active file and safe storage. A missing, damaged or retired fallback alone leaves the active release usable. A damaged active release can return exit code 1 with both repair and rollback available. The flags describe this check only. Each recovery command verifies its own inputs again.

## Repair the selected version offline

If `--status` reports `binary_mismatch` or the selected executable has disappeared, supply the original local archive for that version and platform. For example, on a Mac with Apple silicon and v1.19.35 selected, run

```sh
proxy-workbench vpn --data ./data --repair ./mihomo-darwin-arm64-v1.19.35.gz
proxy-workbench vpn --data ./data --status
```

After a rollback, use the older release's archive. The selected release must still appear in the packaged manifest. A wrong archive returns `archive_mismatch`. The command checks the archive even on a retry and leaves an already verified executable in place. It refuses links and unsafe permissions.

Repair checks the extracted bytes and the staged file against the selected pin before replacing the executable atomically. It keeps the selection and rollback record intact. If interrupted, repeat the same command. If the selection record is missing, repair returns `not_installed`. Use `--archive` to install the current release in that case. An invalid selection or a retired release returns `untrusted_version`.

## Integration

Use `status(data)` for a public JSON-compatible summary. To select mirrors explicitly, pass `install(data, download=True, mirrors=('github', 'gcs:your-public-bucket'))`. `install(data, archive=path)`, `install(data, download=True)`, `repair(data, archive=path)` and `rollback(data)` return that summary after completion. For a private, trusted caller, `resolve(data)` returns a verified absolute path and `resolve_pinned(data)` returns the path, the packaged executable SHA-256 and the version tag. Recheck the staged copy against that digest before execution. An installation record only selects a version. The package supplies the trusted hash and version together. No version probe is run during installation.

Failures from the installer or resolver use `vpn_exits.VpnError.code`. CLI exit codes are 0 for successful verification, 1 for an unavailable or rejected operation, and 2 for invalid arguments. A future release can retain exactly one prior set of pins under an optional top-level `previous` object with the same `version` and `targets` structure. Retire that object when rollback to the older release should no longer be allowed.
