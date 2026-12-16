# Package manager manifests

## Get a review bundle for a published release

Open **Actions → Package manager manifests** and select the successful run for
the desired stable tag. Download `package-managers-vX.Y.Z-attempt-N` from
**Artifacts** within 30 days. It contains the files listed below,
`package-managers.json` and a **bundle** checksum list named `SHA256SUMS`.
The workflow has read access to repository contents and attestations. It
creates only a run artifact. It never edits the release, pushes branches,
opens pull requests or publishes to a package catalog.

The workflow listens for a published release and for successful completion of
**Source release**. The second trigger handles releases created with the
workflow token and waits for the final attachments. Automatic runs skip
non-stable version strings such as `3.2.0b6`. If publication occurred before
the final index was available, use the completed source run or select
**Run workflow** on the default branch and enter the existing tag, for example
`v3.2.0`. Manual retries require an already published stable release with the
complete attested asset set. They never create a tag or rebuild installers.

Both jobs use the same generator revision from the default branch. The version,
description, license and installer definitions come from the release commit.
The first job resolves the tag and checks the triggering commit on automatic
runs. Both jobs check the published asset inventory and the common release
index with [the release verification tools](signing.md). For each input,
including the index, they check the GitHub digest, uploader and the build
attestation for `release.yml` at that commit. They stop if the index changes
between jobs. The macOS runner verifies both architectures, including the apps
in the ZIPs. If a build is explicitly unnotarized, the report records
`skipped.homebrew`. An unsupported signature or ticket claim fails the run.
Windows checks the portable binaries and setup with the Windows SDK available.
An unsigned build stays marked unsigned.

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

```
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
match between every selected destination and its retained file. Missing files,
links and edits, including line ending changes, stop the transfer preparation.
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
- Windows: the manifest must record a windowed GUI and a console CLI. The portable zip must hold exactly `proxy-workbench-gui.exe`, `proxy-workbench-cli.exe` and `portable-README.txt` at its root. Both executables inside the zip must have the same SHA-256 as the verified standalone files and must be x64 (AMD64) PE images with the right subsystem;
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
winget identifier (`--package-id`, letters, digits and `-` around a single dot)
and the description taken from `pyproject.toml`. Quotes, backslashes, `#`,
braces and line breaks cannot get through. The Ruby writer also refuses those
characters itself.

## A Mac build that is not signed and notarized is never a cask

A release built with `build_macos.py --no-sign`, or signed but not notarized,
gets no cask. Not as a draft and not with a warning. The `homebrew` target
fails, so with the default target list (all three) the whole run fails. For
such a release, ask for `--target winget --target scoop` only.

## Limits (to check before any submission)

- The format details are written from memory of the public schemas and are not checked against the winget, Scoop or Homebrew validators here (that would need network access and those tools): winget manifest version 1.6.0, `InstallerType: inno`, `Scope: user`, and Homebrew `on_arm`/`on_intel` blocks with `depends_on arch:` for a single architecture. Run `winget validate`, `scoop` checks and `brew audit --new --cask` before submitting.
- `ProxyWorkbench.ProxyWorkbench` is a placeholder winget identifier, not a registered one. Choose the real one with `--package-id`.
- The URLs assume that the files will be attached to a GitHub release tagged `v<version>` under the same names. Only the Actions workflow verifies publication and provenance.
- A signed Windows release can only be verified where `signtool` runs (Windows). On another system its signature claim cannot be confirmed, so the run is refused instead of being trusted.
- Not generated: Scoop `checkver`/`autoupdate`, winget `Commands`/`InstallModes`/`ReleaseNotesUrl`, and a Homebrew `zap` stanza. They need decisions or paths that this repository does not state.
- A minimum macOS version is not declared, because no build file states one.
- Linux packages (deb, rpm, AUR, Flatpak) are not covered.

## Tests

`python -m unittest tests.test_package_manager_release147 tests.test_package_managers tests.test_package_managers_catalog`
runs the two-stage workflow fixture, the local generator tests and offline
catalog creation, reproducibility, upgrade and conflict checks.
The fixture simulates GitHub and native signature tools, exercises tag and
commit checks, verifies the output checksums and covers a changed release
between runners. It does not publish or use real signing credentials.

`tests/test_package_managers.py` builds synthetic releases in temporary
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
