# Package manager manifests

## Get a review bundle for a published release

Open **Actions → Package manager manifests** and select the successful run for
the desired stable tag. Download the proof, review and validated catalogs from
the same successful attempt within 30 days. If you rerun only a failed job,
it may reuse earlier inputs. Rerun all jobs for matching attempt numbers.

- `package-proof-vX.Y.Z-attempt-N` contains `release-attestations.json` with the
  complete set of release digests, GitHub attestation bundles and trust root.
  This artifact alone does not establish that validation succeeded.
- `package-managers-vX.Y.Z-attempt-N` contains the review files listed below,
  `package-managers.json` and a **bundle** checksum list named `SHA256SUMS`.
- `package-validated-vX.Y.Z-attempt-N` contains the [catalog trees](#check-the-catalog-trees-from-actions),
  their separate offline reports and checksums, a root `native-validation.json`
  and a root `SHA256SUMS`. Check the status of each target before handoff.
- `package-catalogs-vX.Y.Z-attempt-N` is the intermediate upload from
  **prepare**. It can exist even if a native validator rejected a catalog.
- `package-portable-vX.Y.Z-attempt-N` carries the verified Windows ZIP
  in `portable/` and Inno setup in `setup/` to the validation runner for
  one day. If it expires, rerun all jobs.

The workflow has read access to repository contents and attestations. It
creates only run artifacts. It never edits the release, pushes branches,
opens pull requests or publishes to a package catalog.

The workflow listens for a published release and for successful completion of
**Source release**. The second trigger handles releases created with the
workflow token and waits for the final attachments. Automatic runs skip
non-stable version strings such as `3.2.0b6`. If publication occurred before
the final index was available, use the completed source run or select
**Run workflow** on the default branch and enter the existing tag, for example
`v3.2.0`. Manual retries require an already published stable release with the
complete attested asset set. They never create a tag or rebuild installers.
The source workflow must have built from the actual tag. A branch run that
created the tag later cannot provide the required source ref.

All jobs use the same generator revision from the default branch. The version,
description, license and installer definitions come from the release commit.
The first job resolves the tag and checks the triggering commit on automatic
runs. Both preparation jobs check the published asset inventory and the
common release index with [the release verification tools](signing.md).
The macOS job downloads every indexed file plus `SHA256SUMS`, even the source
archive, wheel and platform checksums. It saves and replays the GitHub SLSA
attestations with the project repository, `release.yml`, tag ref and commit
pinned. The save step checks GitHub digests and the `github-actions[bot]`
uploader again after retrieving the bundles. A manual reupload blocks the
run even when the bytes match. The Windows job independently checks the
current inventory, index and its own build inputs. A missing proof pin or
changed index blocks assembly. The optional signed update catalog
(`updates.json`) follows the index and is outside the attested set.

The macOS runner verifies both architectures, including the apps
in the ZIPs. If a build is explicitly unnotarized, the report records
`skipped.homebrew`. An unsupported signature or ticket claim fails the run.
Windows checks the portable binaries and setup with the Windows SDK available.
An unsigned build stays marked unsigned.

## Install, start and remove a published release

The jobs **Install, start and remove** of the same workflow show that the release really works through each package
manager. They need nothing from the other jobs and run after every release. To try them for another version, choose
**Run workflow** and name the tag.

The descriptions come from the generator of this project and the checksums of the release. They stay on the machine of
GitHub. Nothing goes to a catalogue, so nobody else can install from them.

| Manager | What the job does |
| --- | --- |
| WinGet | `winget validate`, install from the local description, open the program, remove it |
| Scoop | the pinned Scoop release in a folder of its own: schema, install, shortcut, command, removal. The same ZIP is opened as a program |
| Homebrew on Apple and Intel | a cask in a tap of that machine: install, open the program, remove it |

Each file is first confirmed as a product of the release workflow with [verify-release](signing.md#verify-the-build-origin).
The program has to answer on its own page, to end when it is asked to, and to leave nothing behind.

WinGet takes a description from a folder only after an administrator has allowed it with
`winget settings --enable LocalManifestFiles`. The job does that on its own machine.

The installers have no publisher signature, so the systems ask a person first. Windows shows a question before it starts
the downloaded setup, and WinGet waits for the answer. The job then starts it as after a yes and reports
`asked_by_windows: true`. On macOS an app without notarization opens only after the person has agreed, so the job takes
the mark of a downloaded file off and reports `asked_by_macos: true`. Such a build still [never becomes a cask for others](#a-mac-build-that-is-not-signed-and-notarized-is-never-a-cask).

```sh
python packaging/package_managers_trial.py --tag v4.7.0 winget scoop
python packaging/package_managers_trial.py --tag v4.7.0 homebrew
```

Version 4.7.0 was installed, opened and removed this way on 2 January 2027 through WinGet 1.11, the pinned Scoop and
Homebrew on a Mac with an Apple chip and one with Intel.

Both commands refuse to run anywhere but on a machine of GitHub.

## Check the catalog trees from Actions

Extract the review into `review` and the **package-validated** artifact
into `catalogs`. Use fresh directories. The **prepare** job on Windows
prepares both kits before upload. It checks the original review against
the report digest computed in memory, rechecks the WinGet installer and release index, and uses the
same reviewed Scoop and Homebrew files. It never reads a destination
repository or checks whether these paths are already occupied.

| Under `catalogs/` | Files to review for manual transfer |
| --- | --- |
| `winget/manifests/p/ProxyWorkbench/ProxyWorkbench/X.Y.Z/` | Three WinGet YAML files for Windows x64 |
| `tap-and-bucket/scoop-bucket/bucket/` | `proxy-workbench.json` for the portable Windows ZIP |
| `tap-and-bucket/homebrew-tap/Casks/` | `proxy-workbench.rb` only if both macOS builds passed signature and notarization checks |

The two validation jobs download the same artifact by ID. They check the
exact file list and SHA-256 values against both report digests passed directly
from **prepare**. The final job requires the digest of the complete tree
confirmed on Windows and rechecks every file after the native checks.

| Target | What `passed` means in `native-validation.json` | When `not_checked` applies |
| --- | --- | --- |
| WinGet (`winget`) | Windows 2025 ran `winget validate --manifest` on all three original files together. | Required. Missing WinGet blocks the final artifact. |
| WinGet installation (`winget_install`) | The runner installed the cached setup with WinGet, verified the per-user registration and both binaries, ran the CLI, then confirmed removal by Inno. | Only when WinGet reports `LocalManifestFiles` disabled. A successful workflow alone does not establish that the package installed. |
| Scoop | Windows 2025 validated the schema, installed the portable ZIP from cache, checked the GUI shortcut and ran `proxy-workbench --version` via the Scoop shim. Uninstall removed the app, shim and shortcut. | Required. Any failed or missing check blocks the final artifact. |
| Homebrew | On macOS, `brew ruby` loaded a reconstructed `Casks/proxy-workbench.rb` with Homebrew's file loader for both ARM and Intel. It matched the token, version, app paths, URLs and disk image hashes. | A macOS build lacked signing or notarization. There is no cask to transfer. |

Windows rechecks the setup header and SHA-256 against the pinned WinGet
report. It reads `winget settings export` to determine whether the runner
allows [local manifests](https://learn.microsoft.com/en-us/windows/package-manager/winget/install#local-install).
This [setting defaults to off and respects group policy](https://github.com/microsoft/winget-cli/blob/master/src/AppInstallerCommonCore/AdminSettings.cpp).
When disabled, the job warns and records `not_checked` for installation.
It never changes policy or runs setup directly. Missing or invalid settings,
a failed attempt or a missing Windows receipt blocks the final artifact.

When permitted, Windows regenerates all three YAML files and matches their
digests to the catalog. In a temporary copy it changes only `InstallerUrl`
to HTTPS on `127.0.0.1:1`. There is no release download fallback. It seeds
[WinGet's installer cache](https://github.com/microsoft/winget-cli/blob/master/src/AppInstallerCLICore/Workflows/DownloadFlow.cpp)
under a private temporary directory and runs `winget install --manifest`
with user scope, silent mode, a temporary install path and no dependencies.
If the cache layout changes, the test may fail. The runner compares the
HKCU product code, version and install path, checks the installed CLI and
GUI hashes against the separately attested binaries, and requires the exact
CLI `--version` output. It runs the installed Inno uninstaller and checks
that the app directory and registration disappear.
[WinGet uninstall](https://github.com/microsoft/winget-cli/blob/master/src/AppInstallerCLICore/Commands/UninstallCommand.cpp)
opens configured sources even with `--manifest`, so this test does not use it.

Compare `checks.winget_install.catalog_sha256` with the SHA-256 of
`winget/package-managers.json` and the installer and payload hashes with
`targets.winget` in that file. The local installer manifest hash describes
the temporary copy. Neither the copy nor the setup enters the final catalog.
The final job checks the receipt digest from Windows for both outcomes.

The Windows job downloads [Scoop 0.6.0](https://github.com/ScoopInstaller/Scoop/releases/tag/v0.6.0)
from the pinned commit and verifies the archive SHA-256 before extraction.
The local bucket uses a manifest regenerated from the trusted template.
Its digest must match the exact catalog bytes. The validator checks the ZIP
against the pinned kit report, seeds Scoop’s cache and disables update and
download fallback. PowerShell redirects the shortcut, profile and Scoop
directories to temporary storage and uses a process-only PATH. The CLI must
print the exact release version. The GUI is not launched.

In `checks.scoop`, compare `artifact` and `sha256` with `targets.scoop` in
the tap and bucket report. Check `cli_version`, `manifest_sha256` and the
Scoop tool pins (`scoop_commit` and `scoop_archive_sha256`). The final job
requires the matching Windows receipt digest. This check covers a fresh
installation on a hosted runner. Run the destination bucket’s own checks
before transfer.

Homebrew receives only text regenerated by the trusted template after matching
its SHA-256 against the staged cask. The validator never evaluates a downloaded
Ruby file. In a private temporary directory, the validator writes the trusted
text to `Casks/proxy-workbench.rb`. Homebrew checks that the filename matches
the cask token. Each architecture must resolve exactly one app at the image
root, installed as `Proxy Workbench.app` in the configured app directory.
An extra artifact, a nested source or a renamed target fails the check.
An incompatible loader, a missing required tool, a timeout, a validation
error or a digest mismatch blocks the final upload. The workflow does not
install a tap or cask.

1. Find **Native validation report SHA-256** in the **validated** job log.
   Compare it with the SHA-256 of `catalogs/native-validation.json`.
   Inspect `checks`, `release`, `review_sha256` and the paths and hashes in
   `files`. Follow the [checksum instructions](#review-and-hand-off) separately
   in `review`, `catalogs`, `catalogs/winget` and `catalogs/tap-and-bucket`.
   Find **Verify Windows binaries and prepare the review bundle** in the
   **prepare** job log.
   Compare the SHA-256 of `review/package-managers.json` with
   `Review report SHA-256` and that of `catalogs/tap-and-bucket/package-managers.json`
   with `Tap and bucket report SHA-256`. Both kit reports must carry the
   review digest in `review_sha256` and the same release tag, commit and
   index hash. Compare `release.proof_sha256` across all four reports with
   **Release proof SHA-256** in the macOS job log. Check that the paths
   and hashes in each report's `files` match the extracted files and the
   checksum list. Stop if evidence is
   missing or differs.
2. Run the [WinGet offline check](#stage-and-check-a-winget-catalog-offline)
   with `--check catalogs/winget` and `--package-id ProxyWorkbench.ProxyWorkbench`.
   This is a placeholder. For another identifier, generate and check a new
   tree with the chosen ID. Run native validation before handoff.
3. If the tap and bucket report lists `skipped.homebrew`, only Scoop is
   available in that kit. Compare the selected files with the destination
   before transfer. For a later update the retained `catalogs/tap-and-bucket`
   directory works as [the local tool's previous kit](#stage-a-local-homebrew-tap-or-scoop-bucket-offline)
   if you transferred those files unchanged.

## Update local checkouts from a validated artifact

After the [Actions review](#check-the-catalog-trees-from-actions), use
`packaging/package_managers_catalog.py transfer` for one or more local
checkouts. This command works offline. It never runs installers or package
managers, calls Git, submits changes or publishes a package.

Start with separate, private, existing directories on local filesystems
that support hard links. Keep other writers out during the transfer. From
the **validated** job log, copy **Native validation report SHA-256** into
`native_hash`. Set `commit` to the independently reviewed full release commit.
Use the actual stable version and the same generator revision as the workflow.

Install [GitHub CLI for offline verification](signing.md#repeat-the-check-offline).
Extract `release-attestations.json` from the proof artifact. In a separate
`release-files` directory place all indexed release attachments under their
original names plus the release's own `SHA256SUMS`. Exclude `updates.json`,
GitHub's automatic source archives and any extra files. Keep the proof
outside that directory. Even a single checkout requires this full set.
For a first transfer to three empty directories, preview the plan in a POSIX shell.

```sh
python packaging/package_managers_catalog.py transfer \
  --validated catalogs --native-sha256 "$native_hash" \
  --dist release-files --proof release-attestations.json \
  --version 3.2.0 --commit "$commit" \
  --tap ../homebrew-tap --bucket ../scoop-bucket --winget ../winget-pkgs
```

Check the release identity, `verified_files`, native results and each absolute path in the
JSON plan. Each change includes SHA-256 values before and after transfer.
A null `before` means the file must be absent. Repeat the command with
`--apply` to rerun all checks and write the selected files. Inspect the
diffs before submission. Keep the validated artifact for the next update.

The log digest pins the native report and its `release.proof_sha256` value.
Each command checks the saved proof and every file offline with `gh`, then
matches the release index and the installer, CLI, GUI, ZIP and available
disk image hashes to the catalogs. Offline verification cannot detect a
later reupload. Rerun the workflow before submission to check current
publication and uploader data. Older validated artifacts without a proof
pin retain their previous checks and omit `verified_files`. Rerun all jobs
to obtain a proof-bound artifact.

For upgrades, add `--previous older-catalogs/tap-and-bucket` to both
commands. This must be the trusted kit used for the last tap or bucket
transfer. The new version must be higher. Each selected file in that
kit must still match its checkout byte for byte. A newly selected target
absent from the kit requires an empty destination path. WinGet keeps the
old manifests and adds a new version directory only when all existing
entries for this identifier are older stable version directories.

For WinGet upgrades, also pass `--previous-review older-review` and
`--previous-report-sha256 "$older_review_hash"` to preview, apply,
`--check-applied` and any recovery command. Use the extracted **review**
artifact and the **Review report SHA-256** from the previous release's
**prepare** log. These options enable [checks against the last WinGet
release](#check-a-winget-upgrade-in-a-local-checkout). They are independent
of `--previous`, which covers only the tap and bucket. Omitting both keeps
the earlier directory and version checks, without verifying the prior YAML
or installer identity.

The command verifies the log digest, both kit reports, their common review
and release identity, every file and checksum list, and native receipts
against the local templates. It requires the current report format with
a WinGet installation result. Omit `--winget` if that result is
`not_checked` or `--tap` if there is no validated cask. A requested target
without passing checks stops the entire batch. The WinGet ID remains the
workflow placeholder. Use the [separate WinGet procedure](#stage-and-check-a-winget-catalog-offline)
for a different ID.

To verify the handoff later, repeat your preview command with
`--check-applied`. This read-only check requires every selected file to
match the validated release, the new WinGet folder to contain exactly the
three expected files, and no unfinished transfer. A successful check prints
`"verified": true`. Supply the full original selection to check the whole batch.

### Recover an interrupted checkout update

Keep the validated artifact, proof, release files, previous kit if used and original
command. Stop all writers, including any earlier transfer process. On a write
or verification error the tool attempts to restore the original files and
remove its additions in reverse order. If the process stopped unexpectedly,
or you see `Incomplete rollback`, inspect recovery before starting a new run.

Repeat the original command with `--recover` in place of `--apply`. For
example, for an upgrade across all three checkouts, run

```sh
python packaging/package_managers_catalog.py transfer \
  --validated catalogs --native-sha256 "$native_hash" \
  --dist release-files --proof release-attestations.json \
  --version 3.2.0 --commit "$commit" --previous older-catalogs/tap-and-bucket \
  --tap ../homebrew-tap --bucket ../scoop-bucket --winget ../winget-pkgs \
  --recover
```

Omit `--previous` for a first transfer. Review each `observed` SHA-256
against `before` and `after`. A null value means the path is absent. Repeat
with **both** `--recover --apply` to carry out the reported action.

| `recovery` | Result on success | Next step |
| --- | --- | --- |
| `rollback` | Rechecks and restores the pre-transfer state, even if all files arrived before the final verification finished. | Preview again and restart with `--apply`. |
| `cleanup` | Rechecks the completed batch and removes remaining staging files. Keeps the new versions. | Run `--check-applied` and inspect the diffs. |

If recovery itself stops, repeat the recovery preview. If there is no record,
try `--check-applied` to confirm a completed transfer or the original preview
to confirm a clean baseline. Stop if neither passes. Preserve any later edits
and recovery files separately before resolving conflicts. A changed backup,
unexpected file in staging, different target selection or failed native
evidence check blocks recovery. Never submit a partial tree.

The first selected root in tap, bucket, WinGet order holds
`.proxy-workbench-pending.json` until all hashes match. An atomic rename to
`.proxy-workbench-committed.json` records that decision before cleanup.
Each root reserves `.proxy-workbench-transfer/` for staging and any `old`
backup. Keep the checkouts in place. Do not edit these records or backups.
A process stopped while writing a temporary file can leave a
`.proxy-workbench-write-*` file in the checkout root. Inspect and set it
aside before submission. Recovery uses the trusted inputs and a local record
in private checkouts. It cannot guarantee atomic visibility across disks or
survival of filesystem damage or power loss.

## Prepare a private catalog from a partial release

**Available in source after 3.2.0.** Use `package_managers_catalog.py local`
when you have a stable build for only some platforms. Run it from a trusted
source checkout. It generates manifests for private review and can write
them into the selected local checkouts. It makes no release downloads,
installs nothing and never submits a package.

Put the original release `SHA256SUMS` in the build directory. Obtain its
SHA-256 independently from a trusted release record and set `index_sha` to
the 64 lowercase hex digits. A hash computed only from the copy in that
directory cannot establish its origin. Keep the index intact, including
lines for files you did not copy. Only the selected builds need to be
present. Use separate, existing local directories without links for the
builds and each checkout. The checkouts must support hard links.

| Option | Required [build inputs](#local-generator-inputs) | Files written under the selected checkout |
| --- | --- | --- |
| `--bucket` | Windows x64 manifest, CLI and GUI executables, portable ZIP and setup if listed | `bucket/proxy-workbench.json` |
| `--winget` | Same Windows files, with the per-user setup required | Three YAML files under `manifests/p/ProxyWorkbench/ProxyWorkbench/X.Y.Z/` |
| `--tap` | macOS manifest, ZIP and DMG for each local architecture, with Developer ID signatures and notarization | `Casks/proxy-workbench.rb` |

The command checks each selected manifest and every artifact it lists
against the pinned index, then runs the local generator checks. A failure
blocks the entire selection. For example, the 3.2.0 arm64 build lacks the
required distribution signature and notarization. To review its Windows
packages alone, preview a first import in a POSIX shell.

```sh
set -- local --dist dist/3.2.0 --version 3.2.0 --index-sha256 "$index_sha" \
  --bucket ../scoop-bucket --winget ../winget-pkgs
python packaging/package_managers_catalog.py "$@"
```

Inspect `release.verified_files`, the target hashes, signature flags and
every path in `changes`. A first import requires empty destination paths.
After review, use the same arguments to write and then verify the files.

```sh
python packaging/package_managers_catalog.py "$@" --apply
python packaging/package_managers_catalog.py "$@" --check-applied
```

The read-only check returns `"verified": true` for matching files.
`native_validation` remains `not_checked` and `submitted` remains false.
The WinGet identifier is a placeholder. The URLs still point to the
project's release tag. The local check establishes neither publication
nor installation. Use [the Actions workflow](#check-the-catalog-trees-from-actions)
for attestation and native validation evidence.

For an upgrade, retain both releases, their independent pins and the same
generator revision. For example, set `next_sha` to the new index hash and
keep `index_sha` for the previous release.

```sh
set -- local --dist dist/3.2.1 --version 3.2.1 --index-sha256 "$next_sha" \
  --previous-dist dist/3.2.0 --previous-version 3.2.0 --previous-index-sha256 "$index_sha" \
  --bucket ../scoop-bucket --winget ../winget-pkgs
python packaging/package_managers_catalog.py "$@"
```

Review, apply and verify as above. Each selected checkout must match the
previous release byte for byte. Import newly added targets separately.
WinGet keeps older versions and checks the latest existing folder. The
new version must be higher and use a different installer. The check rejects
loss of a signature, a changed Windows certificate thumbprint or Mac signing
authority, and removal of an architecture from a cask.

If interrupted, stop all writers. Keep the exact original arguments,
release directories and checkouts in place. Preview recovery, inspect
`observed` against `before` and `after`, then apply the reported action.

```sh
python packaging/package_managers_catalog.py "$@" --recover
python packaging/package_managers_catalog.py "$@" --recover --apply
```

`rollback` restores the previous state. Preview again before retrying.
`cleanup` keeps the committed files. Run `--check-applied` afterward.
The [same recovery records and conflict rules](#recover-an-interrupted-checkout-update)
apply. Recovery rechecks both pins on upgrades. Restore any missing original
inputs before retrying.

Run `python -m unittest tests.native.test_distribution154` for the offline tests.
The optional installation test runs only on a disposable GitHub-hosted
Windows runner with `PWB_TEST_WINDOWS_CATALOG=1`, `PWB_RELEASE` pointing
to the 3.2.0 build directory, `PWB_INDEX_SHA256` set to its trusted index
hash and `PWB_SCOOP_ARCHIVE` pointing to the pinned Scoop ZIP. The test
checks the tool archive hash without a download fallback. A disabled
WinGet local manifest policy prevents a passing install result.

## Review and hand off

1. Extract the artifact in a fresh directory. From that directory run
   `shasum -a 256 -c SHA256SUMS` on macOS or `sha256sum -c SHA256SUMS` on Linux.
   On Windows, run the following in PowerShell.

   ```powershell
   $entries = Get-Content -LiteralPath SHA256SUMS -ErrorAction Stop
   if (-not $entries) { throw "Missing bundle checksums" }
   foreach ($line in $entries) {
     $digest, $file = $line -split '  ', 2
     $actual = Get-FileHash -LiteralPath $file -Algorithm SHA256 -ErrorAction Stop
     if ($actual.Hash -ne $digest) { throw "Checksum mismatch for $file" }
   }
   ```

2. Check `release.tag`, `release.commit`, `release.index_sha256`, the target
   hashes and the Windows signing flags in `package-managers.json`. The bundle
   list checks transfer integrity. To verify the source independently, download
   the **release** `SHA256SUMS` into a separate directory and run
   `python -m proxy_workbench.release_provenance vX.Y.Z path/to/SHA256SUMS --commit COMMIT`
   with the expected commit and authenticated GitHub CLI. Compare that index
   with the recorded hash and the URLs and digests in the manifests.
3. Review the identifier and run the target validators listed below. Hand off
   all three YAML files together for winget, the JSON for the Scoop bucket and
   the Ruby draft only if present for Homebrew. Keep the report and checksum
   list with the review record. Any edits require fresh validation and hashes.

## Generate locally

`packaging/package_managers.py` turns a release that was already built and
verified on this machine into manifests for three package managers. It writes
text for a person to review. It downloads nothing, uploads nothing and opens no
pull request anywhere.

```sh
python packaging/package_managers.py --dist dist --out build/package-managers
python packaging/package_managers.py --dist dist --out out --target winget --target scoop
```

| Target | Artifact | Output |
| --- | --- | --- |
| `winget` | `proxy-workbench-<v>-windows-x64-setup.exe` (Inno Setup, per user) | `winget/<PackageIdentifier>/<v>/` with the version, installer and `en-US` locale files, manifest schema 1.6.0 |
| `scoop` | `proxy-workbench-<v>-windows-x64-portable.zip` | `scoop/proxy-workbench.json`: `proxy-workbench` on PATH runs `proxy-workbench-cli.exe`, and a Start menu shortcut opens `proxy-workbench-gui.exe` |
| `homebrew` | `proxy-workbench-<v>-macos-<arch>.dmg` for `arm64` and/or `x86_64` | `homebrew/proxy-workbench.rb`, a **draft** cask |

Next to the files, `package-managers.json` records the version, the artifact
and SHA-256 behind each target, whether the Windows binaries carried a
verified signature, the SHA-256 of every generated file and `submitted: false`.

## Stage and check a WinGet catalog offline

Start with a successful **Package manager manifests** run for the stable
version you intend to review. Extract its artifact into a clean folder such
as `review`. In the **prepare** job, find **Verify Windows binaries and
prepare the review bundle** and copy the 64 lowercase hex characters after
`Review report SHA-256` from the job log. Use the full 40-character release
commit, distinct from the revision of the generator tools. An older run
without that log entry needs a fresh review run against the same release.

Keep the log digest separate from the download. It pins the report that
records the workflow's attestation checks. A checksum supplied by the
download itself cannot establish that origin. The local command makes no
GitHub requests and does not repeat the native signing checks. It preserves
the report's Authenticode flag, including `signed: false` for an unsigned
installer from an attested build.

Place the **release** `SHA256SUMS` and
`proxy-workbench-3.2.0-windows-x64-setup.exe` together in `dist/3.2.0`.
Use the actual version, commit, log digest and candidate package identifier.
For example, in PowerShell with the commit and digest in `$commit` and
`$reportHash`, run

```powershell
$release = @(
  '--review', 'review', '--report-sha256', $reportHash,
  '--dist', 'dist/3.2.0', '--version', '3.2.0', '--commit', $commit,
  '--arch', 'x64', '--package-id', 'Example.ProxyWorkbench'
)
python packaging/package_managers_winget.py @release --out build/winget-3.2.0
python packaging/package_managers_winget.py @release --check build/winget-3.2.0
```

Only `x64` has a reviewed Windows build. The command checks the repository,
workflow, tag, commit, review files, release index and local installer bytes.
It regenerates the version, installer and default locale from the release
metadata using the chosen identifier. The output must be new and outside
both inputs. The command checks the staged files before moving them into
place. The read-only `--check` mode repeats the comparison with the trusted
inputs and rejects edits, links, missing files and extra files, even if the
kit's checksums were rewritten.

Keep `package-managers.json` and `SHA256SUMS` at the kit root for review.
The report's `manifest_dir` identifies the only folder to transfer into a
[WinGet catalog](https://learn.microsoft.com/en-us/windows/package-manager/package/manifest).
Run [native validation](https://learn.microsoft.com/en-us/windows/package-manager/winget/validate)
on that folder on Windows before handoff.

```powershell
winget validate --manifest build/winget-3.2.0/manifests/e/Example/ProxyWorkbench/3.2.0
```

The offline check covers the exact YAML generated here. It cannot determine
identifier availability or validate arbitrary YAML against Microsoft's
schemas. The command never installs, commits, submits or publishes.

### Check a WinGet upgrade in a local checkout

Use the `$release` arguments above and an existing checkout in a separate
directory. For the first version, add just `--checkout ../winget-pkgs`.
For an upgrade, extract the **package-managers** review artifact for the
latest version already in that checkout into `older-review`. Set
`$olderReviewHash` to **Review report SHA-256** from that version's
**prepare** job log. Keep the report and log digest for each release before
the artifacts expire. Use a fresh output directory.

```powershell
$catalog = @(
  '--checkout', '../winget-pkgs',
  '--previous-review', 'older-review',
  '--previous-report-sha256', $olderReviewHash
)
python packaging/package_managers_winget.py @release @catalog --out build/next-winget
python packaging/package_managers_winget.py @release @catalog --check build/next-winget
```

Inspect `winget_upgrade` in the command output. The tool regenerates the
previous release's three YAML files for the chosen identifier and compares
them byte for byte with the latest version in the checkout. This checks
the x64 architecture, per-user Inno setup, product code, installer URL and
hash, locale and version. Older folders may remain. A different product
code, reused installer hash, downgrade from signed to unsigned, case
conflict or occupied new version blocks staging. Signing flags come from
the pinned reviews. This check cannot establish certificate continuity
or prove a successful upgrade on Windows.

Run native validation on Windows as above. Copy only the folder named in
`manifest_dir` under the same relative path in the checkout, keeping the
old version. Check both versions after copying with

```powershell
python packaging/package_managers_winget.py @release @catalog --check build/next-winget --check-applied
```

A successful comparison prints `"checkout_verified": true`. The command
leaves the checkout untouched. Local comparison results appear only in
the command output, so the same kit can be reviewed elsewhere.

## Stage a local Homebrew tap or Scoop bucket offline

Run `packaging/package_managers_catalog.py` from the project root with the
[local builds](#local-generator-inputs) for one stable version. It runs the
same verification as the local generator. An extracted Actions review bundle
alone cannot establish the native signature and notarization checks here.
The command makes no GitHub requests and never commits, installs or publishes.

Pass an existing tap root with `--tap`, a bucket root with `--bucket`, or both.
These can be local copies or empty directories for a first release. For example,
to prepare a first transfer to two existing empty roots on a machine that can
verify both builds, run

```sh
python packaging/package_managers_catalog.py --dist dist/3.2.0 --version 3.2.0 \
  --tap ../homebrew-tap --bucket ../scoop-bucket --out build/kit-3.2.0
```

If the Windows executables are signed, prepare the bucket separately on Windows
with `--bucket` and the tap on macOS with `--tap`. A failed signature or ticket
check blocks the entire requested kit. For an unsigned or unnotarized Mac build
you can request Scoop alone.

The output directory must be new and outside all inputs. It contains only the
selected files and two review records. Verify `SHA256SUMS` as in
[Review and hand off](#review-and-hand-off) and inspect `package-managers.json`.
After review and native validation, transfer just the following files manually.

| Kit file | Destination relative to the selected root |
| --- | --- |
| `homebrew-tap/Casks/proxy-workbench.rb` | `Casks/proxy-workbench.rb` in the tap |
| `scoop-bucket/bucket/proxy-workbench.json` | `bucket/proxy-workbench.json` in the bucket |

Keep the entire reviewed kit in a trusted location. For the next release,
supply it with `--previous` and choose a fresh output directory.

```sh
python packaging/package_managers_catalog.py --dist dist/3.2.1 --version 3.2.1 \
  --tap ../homebrew-tap --bucket ../scoop-bucket --previous build/kit-3.2.0 \
  --out build/kit-3.2.1
```

Without `--previous`, an existing destination file stops the run. Updates
require a higher version, an intact previous checksum list and a byte-for-byte
match between every selected destination and its retained file. A tap update
must keep every architecture from the previous cask. For example, if the
previous release offered both Intel and Apple silicon, a missing Intel
manifest stops the whole kit before writing. Supply the verified build for
each missing architecture or stage Scoop separately. A single-architecture
tap can add the other architecture. The check reads the generated disk image
URLs without running Ruby.
Missing files, links and edits, including line ending changes, stop the
transfer preparation.
Review any differences before retrying. The checksums detect changes but do
not authenticate the retained kit. Recheck the destination hashes against
`replaces` immediately before manual transfer if the checkout could have changed.
The tool reads only the selected paths in each checkout. It writes no files
there and does not copy unrelated packages into the kit.

## Local generator inputs

Only a local folder that holds the build manifests written by
`build_windows.py` (`proxy-workbench-<v>-windows-x64.manifest.json`) and
`build_macos.py` (`proxy-workbench-<v>-macos-<arch>.manifest.json`), with the
artifacts beside them. Before any digest is copied into a package manifest:

- the folder, every manifest and every artifact must be real files rather than links;
- each manifest must be for the requested version (default: `branding.PRODUCT_VERSION`), and the version must be plain `X.Y.Z`;
- `verify_release.verify_manifest` hashes every artifact again and checks its size, SHA-256 and signature claim. A claim that this machine cannot confirm counts as a failure;
- artifact names must be exactly the names the build scripts produce, with nothing extra;
- Windows: the manifest must record a windowed GUI and a console CLI. The portable zip must hold exactly `proxy-workbench-gui.exe`, `proxy-workbench-cli.exe` and `portable-README.txt` at its root, and since 4.0.0 the three `mihomo-` files of the [network component](vpn-distribution.md#inside-the-desktop-downloads). Both executables inside the zip must have the same SHA-256 as the verified standalone files and must be x64 (AMD64) PE images with the right subsystem;
- Windows installer: `packaging/windows-installer.iss` is read for the facts the winget manifest depends on: the AppId (from which `ProductCode` `<AppId>_is1` is derived), the executable names, `OutputBaseFilename`, `PrivilegesRequired=lowest`, `ArchitecturesAllowed=x64compatible` and the publisher. If any of them changes, the generator stops until it is updated;
- macOS: verification runs with `require_notarized`. The disk image needs a verified Developer ID signature and a notarization claim that `xcrun stapler validate` backs. The app inside the zip must also be signed by the same publisher and stapled. The manifest's `arch` must match its file name, and both architectures must share one publisher;
- right before writing, every artifact a manifest refers to is hashed once more. A file swapped after verification stops the run.

If any requested target cannot be produced, the command exits with status 1,
prints the reason and writes nothing. The output folder must be new or empty,
so an earlier result is never overwritten.

## No values injected from outside

Download URLs are not accepted as input. They are always
`<branding.PROJECT_URL>/releases/download/v<version>/<file>`, which is the
pattern the README links already use. Every value placed in YAML, JSON or Ruby
must fully match a strict pattern: version, SHA-256, file names, URLs, the
[WinGet identifier](https://github.com/microsoft/winget-cli/blob/master/schemas/JSON/manifests/v1.6.0/manifest.version.1.6.0.json)
(`--package-id`, two parts of 1–32 ASCII letters, digits or hyphens, each
starting with a letter or digit, separated by one dot) and the description
taken from `pyproject.toml`. Quotes, backslashes, `#`,
braces and line breaks cannot get through. The Ruby writer also refuses those
characters itself.

## A Mac build that is not signed and notarized is never a cask

A release built with `build_macos.py --no-sign`, or signed but not notarized,
gets no cask. Not as a draft and not with a warning. The `homebrew` target
fails, so with the default target list (all three) the whole run fails. For
such a release, ask for `--target winget --target scoop` only.

## Limits (to check before any submission)

- The project generates WinGet 1.6.0 with `InstallerType: inno` and `Scope: user`. The Homebrew cask uses `on_arm`/`on_intel` blocks and `depends_on arch:` for a single architecture. The local generators do not run native validators. Actions validates the original YAML and uses a separate local copy for installation. Repeat `winget validate` after choosing a real identifier. Run destination-specific Scoop checks and `brew audit --new --cask` before submitting.
- `ProxyWorkbench.ProxyWorkbench` is a placeholder winget identifier, not a registered one. Choose the real one with `--package-id`.
- The URLs assume that the files will be attached to a GitHub release tagged `v<version>` under the same names. Actions checks publication and provenance. Offline transfer replays the saved attestations for proof-bound catalogs.
- Generating the original review bundle for a signed Windows build requires `signtool` on Windows. The offline WinGet step uses the result recorded by that runner.
- Not generated: Scoop `checkver`/`autoupdate`, winget `Commands`/`InstallModes`/`ReleaseNotesUrl`, and a Homebrew `zap` stanza. They need decisions or paths that this repository does not state.
- A minimum macOS version is not declared, because no build file states one.
- Linux packages (deb, rpm, AUR, Flatpak) are not covered.

## Tests

On macOS with Homebrew available on PATH, run the file loader checks with
`PWB_TEST_BREW=1 python -m unittest -v tests.native.test_brew216`. This uses the
actual `brew ruby` command with generated test metadata and deliberately
invalid casks. It does not register a tap, download a disk image or install
an app. A pass establishes how Homebrew interprets the manifest.

### Exercise an offline Homebrew upgrade on macOS

Use two **trusted local builds** for the host architecture with the original
`build_macos.py` filenames. Obtain each disk image SHA-256 from its own
trusted build record. On a Mac with Homebrew 7 and its portable Ruby already
installed, run the following as a regular user. For example, with the two
digests in `old_sha` and `new_sha` on Apple silicon, run

```sh
PWB_TEST_BREW_UPGRADE=1 \
PWB_BREW_OLD=old/proxy-workbench-3.2.0-macos-arm64.dmg PWB_BREW_OLD_SHA256="$old_sha" \
PWB_BREW_NEW=new/proxy-workbench-3.2.1-macos-arm64.dmg PWB_BREW_NEW_SHA256="$new_sha" \
python -m unittest -v tests.project.test_offline245.BrewUpgradeTests
```

The test copies Homebrew into a temporary prefix under `/private/tmp` with
private app, cache, tap and home directories. It refuses a system-wide
`/etc/homebrew/brew.env` that could override offline settings. It checks both
cached disk images against the supplied digests before installation. Public
API lookups, automatic updates, Git network transports and package download
fallback are disabled.

The test runs `brew install` and `brew upgrade` using the generated test
cask. It checks the app path, installed and bundle versions, image hash,
code integrity and quarantine. Gatekeeper must accept the updated app before
its executable runs with `--version`. The output must match the new version.
A rejection fails the test even when Homebrew completed both steps. The
test calls `brew uninstall` after a successful install, including on a later
failure, and verifies removal of the app and its Caskroom directory.

Local beta builds can exercise the install step. An ad-hoc signature can
pass the integrity check and still fail Gatekeeper. Leave quarantine intact
and use a Developer ID signed, notarized build for a full check. This test
exports no cask and supplies no release or public tap approval.

### Offline catalog tests

`python -m unittest tests.project.test_offline245.TapUpgradeTests tests.delivery.test_package_manager_release147 tests.project.test_package_managers tests.project.test_package_managers_catalog tests.native.test_winget169 tests.native.test_distribution171 tests.native.test_catalog178 tests.native.test_scoop188 tests.native.test_winget197 tests.native.test_packaging205 tests.project.test_release228 tests.delivery.test_release232`
runs the workflow fixture, the local generator tests and offline
catalog creation, reproducibility, upgrade, conflict and rollback checks.
The recovery tests stop real CLI subprocesses during apply, rollback and
cleanup, then rerun against the same temporary checkouts.
The fixture simulates GitHub, native signature tools and package validators.
The full proof test covers a manual reupload during collection, a failed
attestation replay, a missing pin, altered evidence and a changed wheel
during a Scoop transfer.
It exercises tag and commit checks, verifies the output checksums and covers
a changed release between runners, tampered catalogs, missing tools and
incorrect architecture results. The Scoop fixture simulates the pinned tool
archive and PowerShell, including wrong versions, failed removal and timeouts.
The WinGet fixture simulates policy, install, CLI and removal, including
a changed setup, an altered catalog, mismatched binaries, a disabled local
manifest setting and a missing receipt. These tests run without installing
software, publishing or using real signing credentials.

`tests/project/test_package_managers.py` builds synthetic releases in temporary
folders, uses minimal PE headers and the real `release_manifest.build_manifest`,
and injects signature tool runners. Network access is blocked by
`offline_network()`. The tests cover: digests in the outputs, a same-size
byte change in the installer, a changed portable zip, a different CLI inside
the zip, a 32-bit CLI, an extra artifact, a version mismatch, a symlinked
artifact, a signature claim that cannot be verified, a file swapped after
verification, injection attempts through the identifier, the version and the
Ruby strings, an unsigned or unnotarized Mac build, a notarization claim
without a valid ticket, a replaced disk image, an architecture mismatch, and a
command that writes nothing on failure and never overwrites an earlier result.
