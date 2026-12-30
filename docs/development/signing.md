# Release checks and platform signing

## Verify a download

For [3.2.0](#release-320) and [3.1.0](#release-310), use the offline checksum lists below. For releases with an attested `SHA256SUMS`, first [verify the build origin](#verify-the-build-origin) using an independently trusted installation. Do this before extracting archives or running an installer.

Download the files and checksums for the same version and architecture. Run the checksum commands in that directory. The source archive, wheel, Windows executables, portable ZIP and Windows manifest each have a sibling `.sha256` file. macOS has one checksum list per architecture. These instructions describe the release workflow in this checkout. Older releases may have fewer checksum files.

On macOS, download the ZIP, DMG, manifest and checksum list. For Intel, replace `arm64` with `x86_64`.

```sh
shasum -a 256 -c SHA256SUMS-macos-arm64
python3 /path/to/proxy-workbench/packaging/verify_release.py ./proxy-workbench-*-macos-arm64.manifest.json
```

The Python command uses the macOS signing tools and checks the application extracted from the ZIP. A successful result can describe an unsigned build. To require a Developer ID signature and validated Apple tickets, add `--require-notarized`. Check the reported publisher against the expected Developer ID independently. The ZIP itself has no publisher signature.

On Windows, run PowerShell in a folder containing only the matching release files and checksums.

```powershell
Get-ChildItem *.sha256 | ForEach-Object {
    $expected = ((Get-Content -Raw $_.FullName) -split '\s+')[0]
    $file = $_.FullName -replace '\.sha256$', ''
    if ((Get-FileHash -Algorithm SHA256 -LiteralPath $file -ErrorAction Stop).Hash -ne $expected) {
        throw "SHA-256 mismatch for $file"
    }
}
python C:\path\to\proxy-workbench\packaging\verify_release.py (Get-Item .\*-windows-x64.manifest.json).FullName
```

For a signed Windows release, [require the expected publisher](#sign-a-windows-release) as well. The plain command can accept an unsigned build.

For the source and wheel on Linux, run `sha256sum -c *.tar.gz.sha256 *.whl.sha256` with both downloads present. A checksum detects differences from the listed bytes. Someone who can replace both an artifact and its checksum can also make them agree. The [offline download check](../program/download-warnings.md) explains how to respond to a warning.

To see that a file really comes from the public code, [build it yourself and compare](repeat-build.md).

## Check downloads offline in Desktop

Use Desktop from an independently trusted copy of this checkout. The published 3.2.0 and 3.1.0 applications do not include this control. Keep the downloaded files unopened.

1. Open **How it works → Version notifications → Check downloads offline**. You can leave both daily checks off.
2. Select **3.2.0** or **3.1.0**. For one or several files, leave **Entire release** off. To check for missing files, turn it on. The list shows all 12 attachments for 3.2.0 or all 20 for 3.1.0.
3. Choose the files together, including the original checksum files if checking the entire release. Omit GitHub’s two automatic source archives. Desktop checks the selection immediately. It cannot see unselected files in the folder.
4. Read the result for each name. Expand **SHA-256** to compare the file with the recorded value. An exact name, including case, and the matching bytes are both required. Renamed files fail even when their bytes match. Unknown, duplicate, unreadable or altered files also fail the selection. On failure, stop and check the version and source. Do not bypass an operating system warning.

The browser reads one file at a time, up to 512 MiB each and 64 per selection. It uses the [3.2.0 list](../checksums-v3.2.0.txt) or [3.1.0 list](../checksums-v3.1.0.txt) bundled with Desktop. Even a selected `SHA256SUMS` is checked as a download. No filenames, file data or computed hashes are sent to the server. Nothing is run, extracted or installed. Close the dialog to discard the results. Select the files again after any changes.

A match only confirms the original names and recorded SHA-256 values. This check does not verify a publisher signature, attest the build origin or scan for malware.

In an offline Desktop session on Apple Silicon, Chrome compared the saved
attachments with the bundled lists. All 12 names and hashes from 3.2.0
and all 20 from 3.1.0 matched. No files ran or left the device. This
covers the local file comparison only.

## Release 3.3.0

All 22 attachments in 3.3.0 were downloaded on 20 December 2026. Each file matched the GitHub SHA-256 digest and its build attestation for commit `fc6f583ae0b70fc430fe0e5dcf667a049ccf3380` from the [release workflow](https://github.com/DavidVoitenko/proxy-workbench/actions/runs/50562376316). The publication job skipped the combined index, so the complete-release command that requires an attested `SHA256SUMS` cannot be used for this version.

Use the [separate checksum list](../checksums-v3.3.0.txt) from a trusted checkout to compare the original files offline. Keep only the 22 attachments in the download directory. Leave out GitHub’s automatically generated archives.

```sh
python3 packaging/check_download.py --all ./downloads docs/checksums-v3.3.0.txt --json
```

The list is a record of the verified bytes. It has no separate build attestation. For an individual download, verify the original build with GitHub CLI using the file’s exact name in place of `FILE`.

```sh
gh attestation verify FILE --repo DavidVoitenko/proxy-workbench --signer-workflow DavidVoitenko/proxy-workbench/.github/workflows/release.yml --source-digest fc6f583ae0b70fc430fe0e5dcf667a049ccf3380
```

## Release 3.2.0

The 3.2.0 release has no GitHub build attestation for the complete release. The attached `SHA256SUMS` covers 11 files. The [separate checksum list](../checksums-v3.2.0.txt) also covers `SHA256SUMS` itself. All 12 file sizes and SHA-256 digests matched the GitHub release metadata saved on 18 December 2026.

Use an independently trusted checkout containing the separate list. Put all 12 attachments with their original names in an otherwise empty `./downloads` directory. Include both project source archives. Exclude GitHub’s two automatic “Source code” archives and keep the separate list in `docs`. Run from the checkout root before opening any file.

```sh
python3 packaging/check_download.py --all ./downloads docs/checksums-v3.2.0.txt --json
```

Expect exit 0, `code: all_match` and `matched_files: 12`. Missing, extra, renamed or altered files fail the check. To check just one download, omit `--all` and replace `./downloads` with its file path. A match confirms the recorded bytes only. The offline check cannot establish build origin, verify the publisher or scan for malware.

## Release 3.1.0

The 3.1.0 release predates the attestation step. On 16 December 2026 the 20 attached files were compared with the SHA-256 digests in GitHub release metadata. Their digests are recorded in [checksums-v3.1.0.txt](../checksums-v3.1.0.txt), including the Windows manifest and Python wheel which lack adjacent checksum files. This is a digest snapshot from that date. It does not establish how the binaries were built.

Use a separately trusted checkout. Run one of these commands from its root. The first takes one download with its original name. For the second, put all 20 attachments in an otherwise empty directory, keeping the checksum list outside. Omit the two archives that GitHub generates automatically.

```sh
python3 packaging/check_download.py ./downloads/proxy_workbench-3.1.0-py3-none-any.whl docs/checksums-v3.1.0.txt
python3 packaging/check_download.py --all ./downloads docs/checksums-v3.1.0.txt --json
```

The check is offline. Missing or extra files, ambiguous names, mismatches and file changes during verification fail the folder check. The result always reports `publisher_verified: false`. Use the separate origin check below for releases with an attested list.

## Detect a replaced release attachment

**After 3.2.0, from source.** The `inventory` command checks the recorded
GitHub attachment identities for `v3.2.0` (12 files) and `v3.1.0` (20).
Use a separate, trusted copy of Workbench. A replacement can have the
same name and bytes as the original and a different GitHub asset ID.
Hashing a local file alone cannot detect that change.

To compare the current public inventory **and** the downloaded files,
put all attachments in a dedicated directory using their original names.
Omit GitHub's two generated source archives.

```sh
proxy-workbench verify-release inventory v3.2.0 --github --all ./downloads --json
```

`--github` sends one request to the project's public
[release by tag](https://docs.github.com/en/rest/releases/releases#get-a-release-by-tag-name)
over HTTPS. GitHub sees your IP address and the requested tag. Workbench
sends no token, filenames, local hashes or file contents. The client
does not follow redirects or fetch any links from the response. A
rate limit or an unavailable API leaves this comparison unconfirmed.

For an offline check, save the original release JSON from the same API
on a trusted computer. Keep it **outside** the downloads directory.
Use the endpoint of that release.
The limit is 512 KiB. For example, with the older release use

```sh
proxy-workbench verify-release inventory v3.1.0 --metadata ./release-310.json --all ./files-310 --json
```

A saved document describes what you captured at that time. The command
compares the recorded release ID, tag, target commit field and published
status. For each [release attachment](https://docs.github.com/en/rest/releases/assets)
it checks the ID, original name, two GitHub URLs, upload state, size,
SHA-256 and uploader ID and type. Download counts and release notes may
change independently. The 3.2.0 record identifies a user upload and the
3.1.0 record identifies a bot. Neither identifies a build workflow.

- Exit 0 with `code: snapshot_match` means the selected checks passed.
  Require `downloads: match` to confirm that the local files were checked.
  Omitting `--all` limits the check to metadata and returns
  `downloads: not_checked`.
- Exit 1 indicates a difference or an incomplete check. Review
  `differences` by original filename. `asset_id_changed` indicates a
  different or absent asset ID even when the file's SHA-256 stayed the
  same. `missing` indicates a missing original name. Unexpected filenames
  are counted without displaying them. Stop if anything differs.
- Exit 2 indicates a command syntax error.

Both `origin_verified` and `publisher_verified` stay false. A matching
snapshot does not verify the current tag ref, the build environment,
a code signature or an attestation. For a release with attestations,
use [build origin verification](#verify-the-build-origin).

## Verify the build origin

This checkout's release workflow uses [GitHub artifact attestations](https://docs.github.com/en/actions/how-tos/secure-your-work/use-artifact-attestations/use-artifact-attestations) for each attached file, including checksum files. It separately attests the digest of the tested multi-platform container index. No proof is implied for previous releases, including 3.2.0 and 3.1.0, or for local builds.

Use an authenticated [GitHub CLI](https://cli.github.com/manual/gh_attestation_verify) on PATH and a trusted copy of Proxy Workbench. Keep the download unopened. Copy the release tag in place of `vVERSION`. Supply the original filename or its path in place of `FILE`, with the release's `SHA256SUMS` alongside. For `--all`, `DIR` must contain exactly the attested build assets, including every platform, manifest and checksum file. Keep the optional, separately signed update catalog `updates.json` outside this directory. Exclude GitHub's automatically generated source links. Include the project's own `proxy-workbench-vVERSION.tar.gz`.

```sh
proxy-workbench verify-release vVERSION FILE
proxy-workbench verify-release vVERSION --all DIR
```

From a trusted checkout replace `proxy-workbench` with `python -m proxy_workbench`. Add `--commit COMMIT` to require an independently reviewed 40-character commit. Otherwise the command trusts the current tag mapping on GitHub. It resolves the exact tag, including annotated tags, to a commit so that it also works for releases started manually on a branch.

The command checks the official repository, tag, complete asset inventory, GitHub-reported SHA-256 digests and uploader. It reconstructs the common list from those digests, checks the local list and selected files, then requires a valid attestation for each checked file from `DavidVoitenko/proxy-workbench/.github/workflows/release.yml` at that commit. It sends metadata queries, including digests, via `gh`. It never uploads or runs downloads. A personal account re-upload fails the uploader check even for identical bytes. An identical upload under the same bot identity cannot be distinguished by this check.

Exit 0 confirms the selected files and list, 1 means verification failed or could not finish, and 2 means invalid syntax. Use `--json` for `ok`, `code`, `verified_files` and the resolved `commit` when available. Stop on failure. If offline, [compare SHA-256 locally](../program/download-warnings.md#offline-sha-256-check) without making an origin claim.

### Repeat the check offline

For a release built from a tag, install a trusted copy of Proxy Workbench and GitHub CLI (`gh`) on both machines. Use a version of `gh` that supports `attestation download`, `trusted-root`, `--source-ref` and `--custom-trusted-root`. Use the same complete directory as for `--all`, including `SHA256SUMS` and excluding `updates.json`. Replace `vVERSION` with the exact tag and `COMMIT` with the independently reviewed 40-character hexadecimal commit ID.

**Online**, authenticate `gh` and save to a new file outside the downloads. The command refuses to overwrite an existing proof.

```sh
proxy-workbench verify-release save vVERSION ./downloads --commit COMMIT --proof ./proof.json
```

This checks GitHub's tag mapping, inventory, asset digests and bot uploader before and after collecting the attestations. It reconstructs `SHA256SUMS` from the local bytes. It asks `gh` to verify each saved bundle against its file, including the list itself, with the project repository, release workflow, exact commit and `refs/tags/vVERSION`. A manual run on a branch fails this stricter policy even at the same commit.

Retain the printed proof SHA-256, tag and commit independently of the files, for example in a protected release record. The proof contains the trust roots. **Never obtain its expected hash from the same untrusted copy.** Transfer the unchanged, complete proof to the offline machine and keep it outside the downloads folder. Replace `HASH` with the independently retained 64-character SHA-256. Offline checks need no GitHub login.

**One download.** Once a trusted operator has run `save`, the recipient can keep the original `SHA256SUMS` and complete proof together in a separate folder. Download just the chosen release file with its original name. From a trusted location, check it without running or extracting it.

```sh
proxy-workbench verify-release check vVERSION --file ./downloads/proxy-workbench-cli.exe \
  --checksums ./evidence/SHA256SUMS --proof ./evidence/proof.json \
  --proof-sha256 HASH --commit COMMIT --json
```

An explicit `--checksums` path must end in `SHA256SUMS`. The command uses only that list, even if another copy is beside the download. If the original list is already beside the download, omit `--checksums`. For example, replace `VERSION` in the setup filename with the version number without the leading `v`.

```sh
proxy-workbench verify-release check vVERSION --file ./downloads/proxy-workbench-VERSION-windows-x64-setup.exe --commit COMMIT --proof ./proof.json --proof-sha256 HASH
```

**Several downloads.** Repeat `--file` for each distinct asset from the same release. Keep all selected files in one folder. Supply `--checksums` once or place `SHA256SUMS` in that folder. For example, to check both Windows packages and a Mac disk image with its separate manifest, run

```sh
proxy-workbench verify-release check vVERSION \
  --file ./downloads/proxy-workbench-VERSION-windows-x64-setup.exe \
  --file ./downloads/proxy-workbench-VERSION-windows-x64-portable.zip \
  --file ./downloads/proxy-workbench-VERSION-macos-arm64.dmg \
  --file ./downloads/proxy-workbench-VERSION-macos-arm64.manifest.json \
  --commit COMMIT --proof ./proof.json --proof-sha256 HASH
```

Select manifests and platform checksum files explicitly if you want them checked. The common `SHA256SUMS` is included automatically. Neither it nor `updates.json` is accepted as a `--file` argument. The verifier reconstructs the full list from the pinned proof and checks all selected hashes and the local list before invoking `gh`. It verifies each selected file and the common list once against their saved attestations. Any failure invalidates the entire selection. Unselected downloads can be absent and are ignored. The bot uploader check dates from `save`.

**All downloads in a partial folder.** Put the original, complete `SHA256SUMS` and at least one release asset in a dedicated folder. For example, you can check a Windows installer, a Mac disk image and a wheel together without typing their names.

```sh
proxy-workbench verify-release check vVERSION ./downloads --subset --commit COMMIT --proof ./proof.json --proof-sha256 HASH --json
```

Use `--subset` alone with the directory. It cannot be combined with `--platform`, `--file` or `--checksums`. The verifier checks every entry. It rejects unexpected names, including renamed copies, and requires the exact original list even for a single download. Keep the proof outside the folder. The check cannot tell if an intended download is absent. Use the platform or complete release checks below when a missing download must fail.

With `scope: "subset"`, the report shows `file_checks` by filename after validating the proof. Each row separates `sha256` and `origin`. Omit `--json` to read the rows in the terminal. If one package has the wrong hash, its origin stays `not_checked`. Other matching packages still get their own attestation checks. An unsafe entry, unexpected name, missing or invalid common list, or failed list attestation blocks all package attestations. Any failure rejects the batch. The rows help identify which files to replace. Rerun the entire check before using any of them. On success, `complete_release` is true only if the folder included every required release file.

**Complete platform sets.** To catch missing packages, put the files for one or more platforms in a dedicated local directory. Include one copy of the full release's original `SHA256SUMS`. Keep the proof outside the directory. Run the command from a trusted location with a trusted `gh` on PATH. For example, to check both Windows and Linux downloads together, run

```sh
proxy-workbench verify-release check vVERSION ./downloads --platform windows-x64 --platform linux --commit COMMIT --proof ./proof.json --proof-sha256 HASH --json
```

Use one `--platform` per set. Each row lists the files required in addition to the common `SHA256SUMS`.

| Platform | Required downloads |
| --- | --- |
| `windows-x64` | GUI and CLI executables, setup executable, portable ZIP, Windows manifest and the five matching `.sha256` files |
| `macos-arm64` | Apple silicon ZIP, DMG, manifest and `SHA256SUMS-macos-arm64` |
| `macos-x86_64` | Intel ZIP, DMG, manifest and `SHA256SUMS-macos-x86_64` |
| `linux` | Project source archive (`proxy-workbench-vVERSION.tar.gz`), Python wheel and both matching `.sha256` files |

The Linux set uses the cross-platform Python downloads. Any host can check any set. The command checks every required file against one pinned, complete proof and uses `gh` to verify each required attestation offline. It does not unpack, run or upload downloads. To check just a few individual files instead, use `--file` without `--platform`.

**Complete release.** Transfer the entire original downloads directory and omit `--subset`, `--platform` and `--file`.

```sh
proxy-workbench verify-release check vVERSION ./downloads --commit COMMIT --proof ./proof.json --proof-sha256 HASH
```

The directory check rehashes the complete inventory and reruns `gh attestation verify` for every file using only the pinned proof's bundles and trust roots.

For all directory checks, keep the original names and exclude every extra entry, including hidden files, subdirectories and `updates.json`. Use regular, nonempty files with no hard links. Avoid symbolic links and junctions in the download and proof paths. With a valid proof, the initial directory comparison reports missing names (`missing_files`), unexpected entries (`extra_files`), SHA-256 differences (`mismatched_files`) and required files that cannot be read safely (`unsafe_files`) together. Resolve every difference and repeat the check before opening anything. Treat the listed extra names as untrusted text.

Exit 0 means the requested checks passed, 1 means verification failed or could not finish, and 2 means invalid syntax. Stop on failure. An offline check cannot detect a subsequent re-upload, tag move, repository rename or change of trust roots. To check current publication and refresh the pin, repeat `save` online with a new filename. Neither step verifies the platform publisher or file safety. Releases 3.2.0 and 3.1.0 lack the attestations required for this check.

Add `--json` for a structured report. On success it includes `proof_sha256`, `commit`, `verified_files` and `offline`. The `scope` is `file` for a single `--file`, `files` for multiple selections, `subset` for automatic folder selection, `platforms` for one or more platform sets and `release` for a complete directory. A platform check also lists the selected names in `platforms`. On success `verified_files` lists the checked names in sorted order, including `SHA256SUMS` once. A failed check returns an empty list and no proof hash. Only `check` reports `offline: true`. From a trusted checkout, `python3 packaging/verify_release_offline.py` accepts the same `save` and `check` arguments and proof files.

The offline report separates three checks. Rely on the result only with exit 0 and `ok: true`.

| JSON field | What `passed` means |
| --- | --- |
| `checks.release` | The pinned proof matches the requested tag, commit, complete inventory and reconstructed checksum list. |
| `checks.sha256` | The selected files and local list match the digests in that proof. |
| `checks.origin` | Offline `gh` verified the selected files and list against the saved attestations for the project repository, release workflow, tag and commit. |

`failed` means the step could not be confirmed. Steps that could not start show `not_checked`. In subset mode, a package hash failure can still allow the origin check to run for other files. If inputs change during verification, the result can be `invalidated`. A matching hash alone cannot establish origin.

On success `digests` maps only the verified filenames to SHA-256 values. For a [reviewed package catalog](package-managers.md#update-local-checkouts-from-a-validated-artifact), compare `digests.SHA256SUMS` and `proof_sha256` with the report's `release.index_sha256` and `release.proof_sha256` for the same tag and commit. Catalog transfer still requires the entire release directory. Its own catalog checksum list cannot replace the release list.

### Test the offline verifier with a public control

This optional integration test uses the [github/gh-ost v1.1.11 checksum list](https://github.com/github/gh-ost/releases/tag/v1.1.11) and [GitHub attestation 41140234](https://github.com/github/gh-ost/attestations/41140234). It tests the same signed-bundle check that `save` and `check` use. **A passing test establishes no provenance for Proxy Workbench.** The release commands always require the Proxy Workbench repository and workflow.

On a trusted online machine, prepare a new directory and record its trust-root SHA-256 separately. Use the complete [GitHub CLI trust-root output](https://cli.github.com/manual/gh_attestation_trusted-root).

```sh
mkdir control
curl -q -fsSL https://github.com/github/gh-ost/releases/download/v1.1.11/SHA256SUMS -o control/SHA256SUMS
curl -q -fsSL https://github.com/github/gh-ost/attestations/41140234/download -o control/tagged.json
gh attestation trusted-root > control/trusted_root.jsonl
shasum -a 256 control/trusted_root.jsonl
```

Transfer the directory and compare the root hash with the retained value. With the network disconnected and `gh` on PATH, run from a trusted checkout. No GitHub login is needed for this test.

```sh
PWB_TEST_GH_ATTESTATION_DIR="$PWD/control" python3 -m unittest -v tests.delivery.test_integrity216
```

Both tests must pass without skips. The test pins the downloaded file and bundle by SHA-256 and checks `github/gh-ost/.github/workflows/release.yml` at tag `v1.1.11` and commit `2ed192cd39d8a5173b6ef7c4beaa746a2d3bf1aa`. Changes to the file, owner, workflow, tag or commit must fail. The release CLI must also reject the foreign proof even with a matching local inventory and proof hash.

### How the common list is produced

After all file jobs finish, `packaging/release_checksums.py` downloads the expected attachments, verifies their digests and attestations against the workflow commit and writes `SHA256SUMS` in sorted filename order with UTF-8 bytes and LF endings. The list excludes itself. Its own attestation and GitHub digest cover it. The final job downloads the published list again and checks it against the release. A missing list can mean an unfinished or failed run. When changing the uploaded inventory, update `asset_names` in `proxy_workbench/delivery/release_provenance.py` in the same change.

The router package `luci-app-proxy-workbench_VERSION-rN_all.ipk` comes from the workflow **OpenWrt LuCI package** and a person attaches it. Neither the common list nor an attestation covers it, only the `.sha256` file beside it. The checks of a release pass over it when a person has attached it, and never confirm it. Leave both files out of the folder for `--all`. Copies up to 4.6.0 do not know this package and refuse every check of a release that has it.

### Direct attestation check

For a direct check of one attestation without the release inventory or uploader check, set `COMMIT` to the full commit hash you independently reviewed and `FILE` to the downloaded file path. On macOS or Linux run

```sh
gh attestation verify "${FILE:?select a downloaded file}" \
  --repo DavidVoitenko/proxy-workbench \
  --signer-workflow DavidVoitenko/proxy-workbench/.github/workflows/release.yml \
  --source-digest "${COMMIT:?set the expected commit}"
```

In PowerShell, after setting `$File` and `$Commit`, use

```powershell
gh attestation verify $File --repo DavidVoitenko/proxy-workbench --signer-workflow DavidVoitenko/proxy-workbench/.github/workflows/release.yml --source-digest $Commit
if ($LASTEXITCODE -ne 0) { throw 'Build origin verification failed' }
```

For the container, replace the file with the full `oci://ghcr.io/davidvoitenko/proxy-workbench@sha256:…` reference. Verify the digest you intend to run. A missing attestation leaves the origin unverified. An attestation covers the bytes and their build workflow. It cannot establish who uploaded an identical file later. Check the platform signature and publisher separately.

## Configure a release runner

The macOS builder checks the Swift helper in `Contents/MacOS`. If PyInstaller also creates a dangling link to an empty helper resource directory, the builder removes that link, signs the bundle again and runs `codesign --verify --deep --strict` before making the ZIP. A link to an existing resource is preserved.

With no macOS signing configuration the workflow requests an unsigned build. A local ad-hoc signature may be present. The manifest records `signed: false`.

A signed release works on a fresh GitHub-hosted runner. The workflow makes a temporary keychain, imports the certificate and gives notarytool an App Store Connect API key. Both are deleted after the build. A saved notarytool profile is no longer needed.

* Configure repository secrets `MACOS_CERTIFICATE` (base64 of the Developer ID Application PKCS#12) and `MACOS_CERTIFICATE_PASSWORD`. The import helper rejects double quotes, backslashes and line breaks in passwords. `MACOS_KEYCHAIN_PASSWORD` is optional. Without it the build keychain gets a random password.
* Create a **team** key in App Store Connect. Store the downloaded `.p8` file, or its base64 text, in the secret `MACOS_NOTARY_KEY`, the key ID in `MACOS_NOTARY_KEY_ID` and the issuer UUID in `MACOS_NOTARY_ISSUER`. The key is checked against Apple before the build starts.
* A runner that already keeps a notarytool profile can use the public repository variable `NOTARYTOOL_PROFILE` with its name instead. Setting both the key and the profile stops the build.
* The optional public variable `MACOS_SIGNING_IDENTITY` must match the full certificate common name exactly. Without it the build requires exactly one valid Developer ID Application identity.
* Each submission waits for Apple for up to two hours. The first submissions of a new team can take longer. If one is still in progress, the job says so and can be run again later.
* Legacy `APPLE_ID`, `APPLE_PASSWORD` and `APPLE_TEAM_ID` secrets alone cannot enable signing. Partial configuration, a refused API key or profile, an expired or ambiguous certificate, failed verification or a rejected submission stops the macOS job before its artifacts are attached. Other release jobs run separately.

On a prepared Mac, set the same public variables in the environment. With the signing identity already installed, run `python3 packaging/build_macos.py --sign --notarize`. The build signs nested code before the outer bundle, submits an intermediate ZIP, validates the stapled application ticket and then creates the distribution ZIP. It separately signs, submits and staples the DMG. Check the final files with the verification command above. These checks do not certify a clean-machine launch or guarantee the absence of operating system warnings.

## Sign a Windows release

**Source checkout.** Signing is off by default. Prepare a trusted x64 Windows machine with Inno Setup 6, the Windows SDK, Windows PowerShell, the project dependencies and the pinned desktop tools from `.github/workflows/release.yml`. Use an existing code-signing certificate in the build account’s personal certificate store. Keep the private key non-exportable. Never supply a PFX, private key or password to the build. Only run reviewed code and dependencies under this account.

Set `PROXY_WORKBENCH_SIGN_THUMBPRINT` to the independently verified certificate thumbprint, exactly 40 hexadecimal digits without spaces. This public selector identifies the certificate. SignTool uses SHA-256 for file signatures and RFC 3161 timestamps. Use a fresh output directory for each build. From the repository root in PowerShell, run

```powershell
python packaging/build_windows.py --dist dist --installer --sign
if ($LASTEXITCODE) { throw 'Windows build failed' }
python packaging/verify_release.py (Get-Item .\dist\*-windows-x64.manifest.json).FullName --require-windows-publisher $env:PROXY_WORKBENCH_SIGN_THUMBPRINT
if ($LASTEXITCODE) { throw 'Windows publisher verification failed' }
```

For downloads, run just the second command from a trusted checkout, pointing it at the matching manifest alongside the four files. Obtain the expected thumbprint independently of the download. The strict check requires the GUI, CLI and per-user setup with valid embedded Authenticode signatures, the expected signer and timestamps. It compares both ZIP executables with the verified loose files. The ZIP itself has no publisher signature. This check neither starts setup nor inspects its installed contents. A changed certificate requires a fresh, independent check of the new thumbprint.

The builder checks the GUI and CLI before packaging, signs setup after Inno Setup finishes, then rechecks all three publishers and file hashes before writing the manifest. A missing tool, missing requested installer, failed timestamp or unconfirmed signature stops the signed build. Discard output from failed runs. The manifest’s `signing` record contains the public thumbprint, timestamp state and per-file results. Checking this record alone establishes consistency with the manifest, not independent trust in its publisher.

For a **local test only**, replace `--sign` with `--sign-local` and use the plain manifest check. This sets the channel to `local` and omits the external timestamp request. Windows certificate validation can still consult the network according to host policy. The strict public release check rejects these builds. Both modes use a real signing key. Neither mode is enabled by setting a thumbprint alone.

### Optional release runner

With the Windows signing option installed in `release.yml`, leave both repository variables unset for the ordinary unsigned build. Before opting in, restrict a dedicated, ephemeral self-hosted Windows runner labelled `pwb-windows-signing` to the reviewed release workflow and protected release tags. Enforce that restriction outside the workflow. A label alone cannot protect a signing key. Never expose this runner to pull requests or untrusted jobs.

The opt-in uses public repository variables `PWB_WINDOWS_SIGNING=enabled` and `PROXY_WORKBENCH_SIGN_THUMBPRINT`. Only a release tag pushed by the repository owner qualifies, including the owner check on reruns. Manual dispatch, incomplete settings and failed verification block Windows attachment when signing is configured. Other release jobs run separately. No workflow provisions a certificate.

### SignPath Foundation for Windows

This optional route needs [Foundation approval](https://signpath.org/apply). No enrollment, published signing policy or signed release is implied by the workflow. Review the [eligibility and certificate terms](https://signpath.org/terms) before applying. Document the network testing features and bundled components for the Foundation to assess. A public build and a [privacy policy](../privacy.md) alone do not guarantee eligibility. Confirm the open-source licenses, MFA, named authors, reviewers and approvers, and review of external changes. Publish the required **Code signing policy** link on the home and download pages with actual roles, the required provider attribution and privacy disclosures once accepted.

1. Link the repository and project using the [GitHub trusted build integration](https://docs.signpath.io/trusted-build-systems/github). Restrict the release policy to this repository, its reviewed release workflow, protected release tags and GitHub-hosted runners. Require manual approval and timestamped Authenticode. Verify the publisher thumbprint independently with the provider.
2. Configure two [artifact configurations](https://docs.signpath.io/artifact-configuration/examples) named `windows-apps` and `windows-setup`. Both accept the default GitHub artifact ZIP. Use the first definition below for the programs. For the second, replace the two `pe-file` elements with the single setup element below. Both use the product version from the checked tag without its leading `v`.
3. Create a GitHub environment named `windows-signpath`, restrict deployments to protected release tags and require trusted review. Store a submitter-only token as the **environment secret** `SIGNPATH_API_TOKEN`. The two request jobs use the [pinned SignPath action](https://github.com/SignPath/github-action-submit-signing-request/blob/f6d04783b4569d051e0c80105fe66e82819d0092/action.yml) with read permissions. They do not check out the project. Build and publication jobs do not receive the token.
4. Set repository variables `SIGNPATH_ORGANIZATION_ID`, `SIGNPATH_PROJECT_SLUG`, `SIGNPATH_SIGNING_POLICY_SLUG`, `PROXY_WORKBENCH_SIGN_THUMBPRINT` and `PWB_WINDOWS_SIGNING=signpath`. Use a reviewed release tag pushed by the owner. Manual dispatch and reruns by another actor cannot sign. Keep the three SignPath variables unset for the certificate-store route. For unsigned builds also clear the mode and thumbprint.
5. Check the commit, tag, artifact and policy in SignPath for each request. Approve the GUI and CLI first, then the installer built from those verified programs. Each request waits up to one hour. Rejection, timeout, invalid settings or failed checks stop the Windows release. No unsigned fallback is published.

```xml
<artifact-configuration xmlns="http://signpath.io/artifact-configuration/v1">
  <parameters><parameter name="version" required="true" /></parameters>
  <zip-file>
    <pe-file path="proxy-workbench-gui.exe" product-name="Proxy Workbench" product-version="${version}">
      <authenticode-sign />
    </pe-file>
    <pe-file path="proxy-workbench-cli.exe" product-name="Proxy Workbench" product-version="${version}">
      <authenticode-sign />
    </pe-file>
  </zip-file>
</artifact-configuration>
```

```xml
<pe-file path="proxy-workbench-${version}-windows-x64-setup.exe"
         product-name="Proxy Workbench" product-version="${version}">
  <authenticode-sign />
</pe-file>
```

The workflow sends only the two project executables and then setup to SignPath through GitHub Actions artifacts. It retains intermediate workflow artifacts for one day. The builder reads each raw response ZIP by its expected member names, checks every EXE against the original from the same run and permits only the [PE signing changes](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format#the-attribute-certificate-table-image-only) to the checksum, certificate directory, zero alignment and appended certificate. It rechecks the signatures, timestamp and pinned publisher. The final portable ZIP, manifest, checksums, optional common report review and attestations use the verified files. Use the strict download check above for the published result. Signing does not guarantee that SmartScreen will suppress warnings.

## Sign and verify the Android APK

Signed release packaging (`org.proxyworkbench.vpn`, API 26+) applies to stable `v3.3.3+` tags: `workbench-vpn-VERSION-android-arm64.apk`, and since `v4.0.0` also `-android-armv7.apk` and `-android-x86_64.apk` with the same certificate and `versionCode`. The commands below are the same for each. See [Workbench VPN for Android](../../native/android-vpn/README.md).

### Verify a signed APK against `certificate.sha256`

Pinned SHA-256 in [`certificate.sha256`](../../native/android-vpn/release/certificate.sha256): `3ed7510d0b2e2af22d72f6940f709210cb58ca39e4b594cba25ffcf553f8445d`. Check `.apk.sha256` and [build origin](#direct-attestation-check), then verify v3 (API 29+) and v2 (API 24–27) with `apksigner` (replace `VERSION`; use `shasum -a 256 -c` on macOS):

```sh
sha256sum -c workbench-vpn-VERSION-android-arm64.apk.sha256
apksigner verify --verbose --print-certs --min-sdk-version 29 workbench-vpn-VERSION-android-arm64.apk
apksigner verify --verbose --print-certs --min-sdk-version 24 --max-sdk-version 27 workbench-vpn-VERSION-android-arm64.apk
```

Both checks must pass and `Signer #1 certificate SHA-256 digest:` must match the pin. Schemes v1/v4 are disabled, so `jarsigner` and `keytool -printcert -jarfile` fail. Stop on any failure.

### Build and sign from source

The repo has no keystore. Signing with an arbitrary keystore fails: `SignApk.java` requires the owner's PKCS#12 keystore (alias `workbench`, same store/key password) matching `certificate.sha256`. Build on macOS or Linux x86-64 with Go `1.27.5`, JDK 21, Python 3, `curl` and a private `OUT_DIR` (caches pinned `apksig.jar`). Stable `vMAJOR.MINOR.PATCH` tags set `versionCode` (`v3.3.3` → `3003003`).

Set `ABIS="arm64-v8a armeabi-v7a x86_64"` for all three packages. The last two need the Android NDK in `NDK` or `ANDROID_NDK_HOME`. Without `ABIS` only the one for arm64 is built.

```sh
export OUT_DIR="$(mktemp -d)" # two-step (matches CI; --dest must be new)
native/android-vpn/build.sh --prepare-release v3.3.3
PWB_ANDROID_KEYSTORE_FILE=/path/to/workbench.p12 PWB_ANDROID_PASSWORD_FILE=/path/to/password.txt \
  python3 -I -B native/android-vpn/release/release.py sign v3.3.3 "$(cat "$OUT_DIR/release-build-path")" --dest /path/to/new-dist
OUT_DIR="$(mktemp -d)" PWB_ANDROID_KEYSTORE_FILE=/path/to/workbench.p12 PWB_ANDROID_PASSWORD_FILE=/path/to/password.txt \
  native/android-vpn/build.sh --release v3.3.3 # single-step ($OUT_DIR/build.*/dist)
```

`release.py sign` refuses to overwrite outputs, enforces the manifest (no `testOnly`/`debuggable`) and exact payload (`AndroidManifest.xml`, `classes.dex`, `libowned.so` of exactly one processor, `resources.arsc`, `assets/LICENSE`, the three lists in `assets/` and the pictures of `res/`), checks identical entry digests before/after signing, and signs with v2/v3 only. Never commit or log the keystore or password. CI (`.github/workflows/release.yml`) accepts only a real `refs/tags/v*` push by the repository owner (no manual `workflow_dispatch`). `android-build` builds without credentials and signs with secrets `PWB_ANDROID_KEYSTORE_BASE64` and `PWB_ANDROID_STORE_PASSWORD`. `android-start` installs the signed x86_64 package on an emulator, connects it to a test server and opens a page through the VPN. Only then does `android-apk` take the same files, optionally run `PWB_VT_REVIEW`, attest and publish them.

### Check the release key validity period

Certificate dates are not in the repo; `SignApk.java` calls `cert.checkValidity()` at signing time (single cert, no v3 key-rotation lineage; replacing it requires updating `certificate.sha256`). Inspect dates and fingerprint locally (enter password at the prompt; `keytool` prints uppercase hex with colons):

```sh
keytool -list -v -keystore /path/to/workbench.p12 -storetype PKCS12 -alias workbench
```
