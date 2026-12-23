# Offline desktop update preview

**Releases do not automatically include a signed update pointer or catalog.** Maintainers can prepare either from local stable release files or [prepare a catalog for review in CI](#prepare-a-catalog-for-review-in-ci). The existing release manifests, GitHub attestations and SHA-256 files serve different purposes. A downloaded installer and a checksum alone cannot pass this preview. For ordinary release checks see [Verify a download](signing.md) and [Download warnings](../program/download-warnings.md).

The command is for testing the update contract with an independently authenticated publisher key. The [explicit mirror command](../program/update-mirrors.md) downloads a verified release to a new cache directory. After reviewing the download, [check the mirror cache in Desktop](../program/update-mirrors.md#check-the-cache-in-desktop) or [stage it from the CLI](../program/update-mirrors.md#stage-the-release-for-desktop) with `--stage-version` and the same catalog digest. This offline step runs the preview and copies the files into the stopped data directory for separate approval. Local previews never download packages. No CLI mode launches, mounts, installs or replaces a package. The default preview is read-only. You can explicitly [create, check and restore a recovery point](#recovery-plan) or [rehearse opening its database](#rehearse-database-opening). The command never changes the original settings, migrates the original SQLite file or requests administrator privileges.

Use a private local directory with no concurrent writers. The download checker, signer and preview require nonempty regular files and reject symbolic links as file inputs. They compare the opened file with the selected path before and after reading. The signer and preview read the digest and container header through the same file descriptor. These checks do not lock the directory or authenticate the source of a download.

## Signed catalog notifications

For an [operator build with a Desktop public key](../program/update-mirrors.md#build-with-separate-asset-and-desktop-keys),
the embedded key is always required to match the signer. You can omit the
local `update-publisher.pub` file and the `--publisher-key` argument in that
build. If you provide either, it must match. The same rule applies to
recovery checks. Keep your earlier trusted build when changing keys.

Open **How it works → Updates → Signed catalog and file check**. This is an additional way for a publisher key of your own. The app [updates itself](../program/auto-update.md) without it. The signed catalog and [ordinary GitHub notifications](../program/version-notice.md) have separate settings. Both are off by default. Downloading an installer and checking platform signatures each require confirmation. On supported Desktop builds, [opening a DMG](#open-a-dmg-from-macos-desktop) or [opening Windows setup](#open-setup-from-windows-desktop) requires a separate action and final confirmation.

1. Get the publisher's Ed25519 **public** key through an independently authenticated channel. In your private Workbench data folder, save its 64 hexadecimal digits as plain ASCII in `update-publisher.pub`. A final newline is optional. Keep this file under your control, outside the package directory. Never use a private key or a key supplied with the download.
2. Choose one source for the signed catalog.
   - **Local**. For a [mirror download](../program/update-mirrors.md#check-the-cache-in-desktop) in the private home cache, turn off daily GitHub catalog checks in the installed app and choose **Check mirror cache**. Compare the signed release and both digests. **Quit and copy for verification** checks the database and copies the files after shutdown. After a successful copy reopen Desktop and choose **Check catalog**, then **Verify local package**. For a manually obtained catalog, create `updates/` in the data folder and place the signed `updates.json` there as a regular file. Choose **Check catalog** once or select **Check the local catalog daily**. These checks stay offline. Existing daily settings keep using the local file.
   - **GitHub Releases**. Select **Check GitHub Releases daily for a signed catalog**. Desktop requests the latest stable release metadata and the matching `updates.json` from the official project. GitHub sees the requests and your IP address. This check uses no account, sends no keys or local files and downloads no installer. It leaves `updates/updates.json` alone. Once a recent catalog is available, **Check catalog** verifies the cached copy offline.
3. Desktop verifies the catalog and all entries, selects this computer's target and compares the stable version to the installed one. A newer release appears in the header and the desktop menu. Click the notice to see the filename, size, SHA-256 and publisher key ID. These values describe the signed release. The package has yet to be verified.
4. Choose how to get the matching installer.
   - **Download and verify** asks you to confirm the version, exact byte count, filename and SHA-256. After confirmation Desktop uses GitHub CLI (`gh`, installed and signed in) to check the published stable release. It downloads the installer for this computer and `SHA256SUMS` from the project's GitHub Releases over HTTPS. Only one redirect to a GitHub release asset host is allowed per file. GitHub receives the requests and your CLI uses its configured GitHub account. The download runs in the background. Desktop verifies the release contents, uploader, digests and GitHub Actions attestations for both files against the tag's commit. It saves only the verified installer in `updates/` without opening it. The data folder must support hard links. Desktop never replaces an existing file.
   - In an installed Desktop app, choose [**Download and verify + Verify Windows signature** or **Download and verify + Verify macOS signature**](#check-the-platform-signature-before-saving-a-download) to require both checks before saving the installer.
   - **Verify local package** works offline. Use this option after [staging a mirror download](../program/update-mirrors.md#stage-the-release-for-desktop), after putting the original installer in `updates/` yourself or to recheck an existing file. This action does not check GitHub provenance.

   For each action Desktop reopens the key and catalog and requires the same signed release. It checks the declared schema against this build's schema, then checks the package size, SHA-256 and container header. If the check fails, leave the file closed. Correct the problem and choose **Check catalog** again.
5. If you have not already checked the platform signature, choose [**Verify macOS signature**](#verify-a-macos-disk-image) for a DMG or [**Verify Windows signature**](#verify-a-windows-installer) for a Windows setup EXE. Stop if any check fails.
6. On supported builds, [prepare to open a DMG](#open-a-dmg-from-macos-desktop) or [prepare Windows setup](#open-setup-from-windows-desktop) in Desktop. For separate manual installation, place the original signed catalog in `updates/updates.json` if needed, stop all database writers including Desktop and [run the CLI preview](#select-this-computers-package-from-a-catalog) with `--catalog DATA/updates/updates.json --release-dir DATA/updates --data DATA`, replacing `DATA` with the actual directory and supplying the trusted public key. [Create a recovery point](#create-an-encrypted-recovery-point) and [verify it](#check-the-saved-point-and-rehearse-a-restore). Verification alone leaves the database untouched and creates no backup. The preview only describes the bytes checked at the displayed time.

A catalog notification never downloads an installer. If a download fails, correct the problem and choose **Download and verify** again. For `gh_missing`, install GitHub CLI or use the offline action. For `unpublished_release`, `uploader`, `attestation` or `mismatch`, stop and verify the release with the publisher. Closing Desktop stops a pending download from being published. An abrupt exit may leave a temporary `.download-*.part` directory. Never run files from that directory.

### Continue after an interrupted mirror download

Start with [**Check mirror cache**](../program/update-mirrors.md#check-the-cache-in-desktop).
If the expected release is already there, compare the digests and choose
**Quit and copy for verification**. You can also repeat the
[offline staging command](../program/update-mirrors.md#stage-the-release-for-desktop)
with the original catalog digest.

If the process stopped before the version folder appeared, repeat
[the same mirror fetch](../program/update-mirrors.md#resume-an-interrupted-fetch).
Allow space for a second copy, including after a disk-full error. Workbench
authenticates the catalog again. If the matching private `.part` file is
complete, it checks the signed size, SHA-256 and installer format locally
without requesting the installer again. An abrupt exit can also leave a
private `.pwb-kit-*` directory. Workbench ignores recognized temporary
files there. Never open them or move them into the release folder.

Each staging attempt rechecks the signed release and the schema of the
stopped database. It applies the [recovery file checks](#create-an-encrypted-recovery-point)
to `gui-settings.json`, `gui-views.json` and `denylist.txt` if present. For
`invalid_settings`, preserve the originals and repair the damaged file
or restore a known good copy. For `credentials_detected`, move plaintext
secrets to the vault. Repeat the offline check and staging step. After
`update_staged`, reopen Desktop and choose **Check catalog**, then
**Verify local package**. Platform verification and installation still
require separate confirmation.

### Update from a live signed release notice

On an installed Mac or Windows x64 Desktop build, enable the signed
catalog check above. After a successful live GitHub check open
**How it works → Version notifications**. Review the release description
as plain text. It comes from GitHub metadata and is separate from the
signed catalog. A cached notice from a previous launch cannot offer this
shortcut. The unsigned 3.1.0 downloads cannot complete this update.

1. Save your work and keep your own backup of any excluded files.
   Choose **Update to VERSION…**. Verify the filename, size, SHA-256
   and publisher key ID. Confirm the download, origin and platform
   signature checks together or cancel before any installer request.
2. Keep the tab visible. If the exact package passes within ten minutes,
   Desktop opens the recovery dialog for this version. Check the Apple
   Team ID or Windows certificate fingerprint. Save a new recovery passphrase
   separately and enter it twice. Closing the dialog leaves the current app
   running. A hidden tab, lost reply or changed selection cancels automatic
   continuation. Use the separate actions above to review the current state.
3. Choose **Stop work, close and back up**. Desktop checks the stopped
   workspace and rehearses reopening the encrypted recovery point.
   Follow the [Mac replacement](#replace-the-installed-mac-app) or
   [Windows setup](#open-setup-from-windows-desktop) prompts. Installation
   and restart still require confirmation. Check the running version
   before discarding earlier copies.

[The end-to-end fixture](../../tests/desktop/updates/test_updateflow212.py) used a real
browser, a locally signed catalog, simulated GitHub and platform tools,
and a disposable SQLite collection. It compared all database tables and
preferences with the encrypted backup. Mac bundle exchange used the
filesystem on macOS. No signed public installer was run.

### Check the platform signature before saving a download

From the signed release notice, select **Download and verify + Verify Windows signature** for a setup EXE or **Download and verify + Verify macOS signature** for a DMG. This option requires an installed Desktop app with a supported signing identity. Review the version, size, filename, SHA-256 and publisher key ID. The first prompt covers the GitHub download and the second covers the platform check, which may contact certificate services or Apple. Cancelling either prompt stops the whole request before the download starts.

Desktop checks the GitHub Actions origin and then checks the signature against the running app while the file is still in a temporary directory. If the signature fails, Desktop leaves any existing installer untouched and discards the temporary download. If both checks pass, Desktop saves the package in `updates/` without replacing existing files. The download does not extend the catalog's validity. For an existing installer use **Verify local package** and the separate platform check.

Review the reported certificate or Developer ID team before continuing to step 6. The app stays open. Preparing a backup and opening the installer still require separate approval. On macOS, opening a downloaded DMG from Desktop still requires a matching live GitHub catalog check during the current session.

### Daily GitHub checks

Desktop looks up `/releases/latest` on the GitHub API and constructs the project's `/releases/download/vVERSION/updates.json` path itself. It accepts one redirect to a GitHub release asset host. The server must report a published stable release with the expected build files, SHA-256 index and a single additional `updates.json` uploaded by `github-actions[bot]`. The catalog is limited to 64 KiB. Its SHA-256, signed version and all package hashes must match the release metadata. Desktop rejects versions below the installed build or below the highest signed version previously accepted from GitHub. It checks the publisher signatures with the local key before showing an update.

The data folder's `desktop-updates.json` contains the source preference, attempt time and, on success, the signed catalog. Desktop records a GitHub attempt **before** contacting GitHub. The next check is due 24 hours later, even after a network error, restart or switch of sources. If it cannot record the attempt, it sends no request. On restart Desktop rechecks signatures on recent cached data. It never restores package verification or installation intent. Clear the active checkbox to stop checks and discard the cached catalog and pending results. Desktop retains the last GitHub attempt time and highest accepted version. The key, local catalog and packages stay in place.

If `github_unavailable` appears, check connectivity. For `catalog_unpublished`, the release has no catalog. The preparation workflow produces a review artifact only. The owner can [attach a reviewed catalog separately](#attach-a-reviewed-catalog-to-a-stable-release). You can switch to a separately verified local catalog. For `catalog_rollback`, `catalog_mismatch`, signature or uploader errors, stop and check the release and key with the publisher.

### Verify a macOS disk image

Use the official **Proxy Workbench.app** signed with Developer ID. The tool `xcrun stapler` from Apple must be available. Review the exact version, size, filename and SHA-256 before confirming **Verify macOS signature**. macOS may contact Apple. Cancelling leaves the file in place without starting the Apple checks.

Desktop reads the key, catalog and DMG again. It uses `codesign` to validate the running application against the Apple Developer ID Application certificate requirements, its team ID, bundle identifier, name and version. The DMG must satisfy the same certificate and team requirements. Its signed identifier must equal the official filename including the release version, CPU architecture and `.dmg` extension. Desktop validates the stapled notarization ticket and requires Gatekeeper to accept the disk image as **Notarized Developer ID**. The result applies only to the DMG at the time checked. It does not inspect the application inside the unmounted image.

| Result | Meaning |
| --- | --- |
| `macos_signed_app_required` | Desktop could not verify the running Mac app. A Python checkout or ad hoc build cannot identify the publisher. |
| `macos_signature_failed` | The DMG failed signature, publisher or signed identifier verification. Leave it closed. |
| `macos_ticket_failed`, `macos_policy_failed`, `macos_tool_unavailable` | Check that Apple's tools are available. If validation still fails, leave the image closed and contact the publisher. |
| `macos_installer_required` | The disk image passed verification. Follow step 6 for manual installation. |
| `macos_image_ready` | The verified DMG matches a published catalog checked during this Desktop session. You can prepare a backup before opening the image. |

### Open a DMG from macOS Desktop

**Back up and open DMG** is available in the signed, non-portable Mac app with an existing database. Use a release checked against GitHub **in this session** within the last 24 hours. Choose daily checks or [check the verified mirror package once](../program/update-mirrors.md#check-github-once-on-macos). Desktop matches the signed version to the published tag and compares the catalog and package hashes against the release. A local catalog or a cache restored on restart still allows signature checks. For the opening option, verify the package and its signature and complete an eligible GitHub check in this session. Both modes share one attempt per 24 hours. A standalone browser server and the CLI cannot request opening.

1. Save your work, stop other writers and keep the previous app and independent public key. Back up vaults and other excluded data separately. Allow room for the [encrypted recovery point](#create-an-encrypted-recovery-point) beside the private local data folder, a [temporary plaintext rehearsal](#rehearse-database-opening) and another copy of the DMG on the system drive.
2. Select **Back up and open DMG**. Enter a new recovery passphrase of 12–1,024 characters twice and save it separately. **Cancel** leaves Desktop running. **Stop work, close and back up** sends the passphrase to this local session, stops jobs and listeners and closes Desktop. Neither the passphrase nor the request to open the image is saved.
3. Wait for the macOS prompt. Desktop checks the running app, publisher key, signed catalog, version, DMG and Apple signatures again. macOS may contact Apple. Desktop checks the stopped database and settings, saves a new `pre-update-VERSION-RANDOM.pwr` beside the data folder, decrypts and compares its contents and rehearses opening a disposable copy using the current build. The new app is still untested.
4. Check the version, DMG filename, SHA-256 and Developer ID team. Record the recovery path and SHA-256 separately. **Cancel** is the default and keeps the backup with Desktop closed. **Open DMG** repeats the checks, verifies a private temporary copy and asks Apple's DiskImageMounter to open only that copy. The copy carries a quarantine flag. Desktop protects the copy and its directory against changes while handing it off. A forced exit can leave a protected `.pwb-dmg-*` folder in `/private/tmp`.
5. Leave the image mounted until Desktop finishes. For a supported installation, follow [Replace the installed Mac app](#replace-the-installed-mac-app). For an open-only handoff, check the app and any [macOS warnings](../program/download-warnings.md) yourself. Keep Gatekeeper enabled.

Busy writers, pending journals, expired checks, changed files, a failed rehearsal or a failed protection check block opening. If the handoff is unconfirmed, check whether the image is already mounted before retrying. Renamed images and local `.pkg` files are ineligible.

### Replace the installed Mac app

Use a signed, user-owned **Proxy Workbench.app** directly in `~/Applications` or `/Applications`. Your account must already have write access. Desktop never requests administrator privileges. Other launch locations support opening the image only. Keep the data folder separate from the app. Allow room for one more complete app beside the installed one and close other copies of Desktop.

1. After **Open DMG**, Desktop finds the single read-only volume mounted from the exact protected image. It checks the current bundle and the app at the root of that volume. The incoming app must match the signed release version, bundle identifier, executable name and Developer ID team. Gatekeeper must accept it as **Notarized Developer ID**. Apple checks may contact Apple.
2. At **Replace app**, compare both versions, the team and the installation path. Record the second path for recovery. **Cancel** leaves the installed app unchanged and the image open. Approval copies the new app into a fresh private folder beside the installed app, repeats signature checks and atomically exchanges the two bundles. After successful verification the previous app is at the recorded second path. The encrypted data backup stays beside the data folder.
3. **Start** asks macOS to launch the verified installed app with the same data folder. **Cancel** here keeps the new app installed and closed. Eject the image after the handoff and [check the running app](#check-the-running-app-after-an-update). A launch request alone cannot confirm successful startup.

If an operation stops before the exchange, the installed app stays in place. A partial or rejected copy can remain in the private folder. After an interruption check **both** versions before using either app. Never run a partial copy. Keep the previous signed app and the encrypted point for the [recovery plan](#recovery-plan). If the new app may have started, [compare the stopped data](#compare-data-after-an-interrupted-update) before reopening Desktop.

| Result | Next step |
| --- | --- |
| `macos_app_path`, `macos_mount_unverified` | Check ownership, paths and the exact read-only image. Desktop will not follow a link to another app or select a volume by name. |
| `macos_app_signature_failed`, `macos_app_policy_failed` | Stop and verify the signed release and publisher. Keep Gatekeeper enabled. |
| `macos_copy_failed`, `macos_exchange_failed` | Check free space and write access. The file system must support atomic directory exchange. |
| `macos_update_reverted` | The post-exchange check failed and Desktop swapped the previous app back. Leave the rejected copy closed. |
| `macos_rollback_unconfirmed`, `macos_restart_unconfirmed` | Check both app paths and the running version before retrying. Preserve both copies and the recovery point. |

Tests exercised local directory exchange and rollback on temporary bundles. Apple signature checks, system dialogs, mounting, copying and launching used simulated tools.

### Verify a Windows installer

**The current Windows release workflow produces unsigned builds.** They cannot pass this step. It requires an independently trusted, signed `proxy-workbench-gui.exe`, a setup signed with the same certificate, Windows PowerShell and the x64 [SignTool from the Windows SDK](https://learn.microsoft.com/en-us/windows/win32/seccrypto/signtool). A Python checkout cannot establish the Windows publisher.

Review the version, size, filename and SHA-256, then confirm **Verify Windows signature**. Windows may contact certificate services. Cancelling leaves the installer closed and skips the system checks.

Desktop verifies the publisher key, signed catalog and setup bytes again. It runs `signtool verify /pa` on the running app's executable and the setup. PowerShell checks the SHA-256 of the open GUI executable against the bytes Desktop read before the probes. Desktop checks the same file again afterward. It requires [Get-AuthenticodeSignature](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.security/get-authenticodesignature?view=powershell-5.1) to report valid embedded signatures on both files and compares the SHA-256 fingerprints of their signing certificates. The setup's product name must be `Proxy Workbench` and its [textual product version](https://jrsoftware.org/ishelp/topic_setup_versioninfoproducttextversion.htm) must equal the signed release version.

| Result | Next step |
| --- | --- |
| `windows_signed_app_required` | Check the running desktop app and its signature independently. |
| `windows_tool_unavailable` | Check availability of the SDK and system PowerShell. |
| `windows_signature_failed`, `windows_product_mismatch`, `changed_during_check` | Leave the installer closed. Verify the release with the publisher. A renewed signing certificate also requires independent verification. |
| `windows_signature_verified` | The displayed certificate fingerprint and version apply to this setup at the time checked. Continue with **Prepare Windows update** if available, or follow step 6 before manual installation. |

### Open setup from Windows Desktop

This option requires a signed, non-portable Windows Desktop build, the verified setup above and an existing database. Ordinary unsigned releases remain ineligible. A source checkout, a standalone browser server and the CLI cannot request this handoff. The Windows tools and shell have been simulated in tests. No real installer was run.

1. Keep the current program, matching CLI and independently trusted publisher key. Stop external writers and save your work. Use private folders on a fixed local drive with room for an [encrypted recovery point](#create-an-encrypted-recovery-point) and a separate copy of the running GUI beside the data folder, plus a [temporary plaintext rehearsal](#rehearse-database-opening). Back up vaults and other excluded data separately.
2. Select **Prepare Windows update**. Enter the same new recovery passphrase twice (12–1,024 characters) and keep it separately. **Cancel** leaves Desktop running. **Stop work, close and back up** sends the passphrase to the local Desktop session, stops jobs and listeners and closes Desktop. The app does not save the passphrase or a pending installation request.
3. Wait for the Windows dialog. Desktop authenticates the same catalog, running app, version, certificate and setup again. It checks the stopped database and settings, creates a new `pre-update-VERSION-RANDOM.pwr` beside the data folder, decrypts it, compares the contents and rehearses opening a disposable copy with the current build. This cannot predict how the new build will open your data.
4. Check the version, filename, setup SHA-256 and signing certificate. Separately record the **previous GUI** path and SHA-256, signing certificate fingerprint and **recovery point** path and SHA-256. **Cancel** is the default and keeps only the data backup with Desktop closed. **OK** repeats the signature and digest checks and saves the previous GUI in a new private folder. Desktop verifies the copy against the signed running executable and holds both files open against changes through the request to open setup. If copying or verification fails, setup stays closed. Windows may contact certificate services again. Keep SmartScreen and UAC enabled and follow [Download warnings](../program/download-warnings.md) if prompted.
5. Follow the visible installer prompts. If the approval dialog mentioned a second prompt to start Desktop, keep the same installation folder, finish setup and wait for that prompt. Run Desktop as an ordinary user. With older installers, start the verified installation yourself.
6. In the restart prompt check the installed path, version, GUI SHA-256 and signing certificate. **Cancel** is the default and leaves Desktop closed. **OK** starts that GUI once with the same data folder. [Check the result](#check-the-running-app-after-an-update) before discarding anything. If necessary, follow the [recovery plan](#recovery-plan).

#### What permits the restart

The Windows x64 Inno installer now embeds the SHA-256 of the packaged GUI in its signed file description. The build signs the GUI before compiling a signed installer. Desktop checks the installer’s product version against the signed catalog and uses its embedded hash to identify that exact build. Setup files without this field retain the manual procedure.

For this handoff only, setup omits its own **Start** checkbox. The saved, verified previous GUI runs a background check without opening the Desktop interface. It receives a one-use message from the old process through an anonymous pipe, confirms the old executable and waits on the particular setup process opened by Windows. The message carries no passphrase. A successful setup exit is required. The checker verifies the publisher key, signed release entry, receipt, recovery point digest and installer again. It requires the installed GUI at the original path to match the embedded hash. SignTool and PowerShell check both GUIs and setup against the approved certificate. Files stay protected against replacement through the final prompt and launch. The running app then checks its own version and signature independently.

If setup was cancelled, failed or installed elsewhere, the checker cannot verify the result, or the process is elevated, there is no automatic retry or rollback. Keep your backups. For `windows_setup_cancelled_or_failed` or `windows_restart_unconfirmed`, check whether setup finished before attempting anything else. The restart tests use a local Desktop session, simulated Windows APIs and inert files. They do not compile Inno Setup or exercise SmartScreen, UAC, actual signing or a real Windows upgrade.

A busy writer, pending journal, changed file, failed rehearsal or expired selection blocks handoff. Desktop holds the checked files against writes and replacement during the final checks and shell request. If you see an error, keep the old program and data, treat leftover files as unverified, close other writers and start verification again. If Windows declined or could not confirm the launch, check whether setup is already open before retrying.

### Recover the previous Windows app after an interrupted installation

If setup has stopped and the installed GUI is missing or damaged, find `pre-update-VERSION-CODE\proxy-workbench-gui.exe` beside `pre-update-VERSION-CODE.pwr`. The unencrypted, single-file GUI is independent of the installed file. Desktop uses this copy only for the background check described above. It never opens the old interface automatically or writes the copy back over the installation.

1. Before opening the copy, match its path with your saved record and check that its private folder contains only this executable, including hidden files. In PowerShell, check its hash and embedded signature. Enter the full path without enclosing quotes.

   ```powershell
   $gui = Read-Host 'Full path to the saved proxy-workbench-gui.exe'
   Get-FileHash -LiteralPath $gui -Algorithm SHA256
   $signature = Get-AuthenticodeSignature -LiteralPath $gui
   $signature | Select-Object Status, SignatureType
   $sha = [Security.Cryptography.SHA256]::Create()
   [BitConverter]::ToString($sha.ComputeHash($signature.SignerCertificate.RawData)).Replace('-', '')
   $sha.Dispose()
   ```

2. Require the previous GUI SHA-256, `Valid`, `Authenticode` and the saved signing certificate SHA-256. Stop on any error or mismatch. Keep incomplete folders separate. Never run temporary files or bypass Windows warnings.
3. If the newer app may already have migrated the database, **leave the saved GUI closed**. [Compare the stopped data](#compare-data-after-an-interrupted-update) or use the [matching previous CLI](#check-the-saved-point-and-rehearse-a-restore) to restore into a fresh folder. Otherwise open the verified copy yourself with the same original data folder. Check for **Previous version**, then [restore a separate copy](#restore-a-separate-copy-in-desktop) if necessary.

Desktop checks the running GUI's signature and SHA-256 against the handoff receipt before offering recovery. It also compares that SHA-256 with the value inside the encrypted recovery point during restore. Earlier points and receipts without this value remain readable and have no matching saved GUI from this step. Keep the independent records until you have verified the new app and data. Tests simulated a lost setup response and a damaged installed file using inert executables, a local Desktop session and simulated Windows signature tools.

### First launch after an interrupted installation

Wait for setup to finish. Keep both versions, the original data folder and
your independent record of the backup path, SHA-256 and passphrase. Leave
the installer closed. After final approval, Desktop writes a private
`.desktop-install/first-launch` file before it hands the package to the
operating system. A failed launch or lost reply can leave this file in place.
Cancelling the final approval creates no such file.

On the next launch with the same data folder, Desktop and the standalone
GUI check the signed release, receipt, encrypted backup and original file
bytes **before starting workspace jobs or opening SQLite**. Desktop also
skips the import of old data folders for this launch. The backup must still
be the original private file beside the data folder. The check looks up
that one file without searching the parent folder. It compares its SHA-256
without decrypting it. Only a separate comparison or restore with your
passphrase authenticates the contents.

* **Target version** proceeds after the usual system check of the running
  app and publisher. System tools may contact certificate services. Review
  the [database result](#check-the-running-app-after-an-update) in Desktop.
* **Previous version** can continue only after the same system checks and
  explicit confirmation that you want to open the unchanged workspace.
  Choose **Cancel** if setup may still be running. A background launch
  or `--no-browser` exits instead of accepting for you. Neither option
  runs setup again.
* **Missing or changed data, pending journals, another version or an
  unverified app** stops startup. Preserve all copies and journals. If
  the backup matches the receipt, the message identifies its filename
  and SHA-256. Compare them with your own record. Use the previous trusted
  CLI to [compare the stopped data](#compare-data-after-an-interrupted-update)
  or [restore into a fresh private folder](#check-the-saved-point-and-rehearse-a-restore).
  Preserve any changes made after the backup separately.

To inspect the same evidence offline, stop all writers and run the previous
or target CLI on the same platform and architecture. Use a public key you
authenticated independently.

```sh
proxy-workbench update-preflight --inspect-handoff --data /local/offline-data \
  --publisher-key "${PUBLIC_KEY_HEX:?trusted public key required}"
```

`previous_version` or `target_version` (exit 0) identifies the **CLI** and
confirms a match with the recorded files. The command never checks the
installed GUI, opens SQLite, launches setup or requests a passphrase.
Use `recovery_file` beside the data folder only after checking the name and
`recovery_sha256` against your saved details. On exit 1, check `code` and
`next_action`. A `workspace_changed` result includes physical database
rewrites, even if a separate logical comparison finds the same rows.
`recovery_missing` or `recovery_changed` means you need the independently
recorded point. Never substitute a different file under the old name.

After the GUI starts and publishes its address, it renames the marker to
`started-…` in the same private directory. Later edits no longer trigger
this first-launch check. `no_pending_handoff` means there is no active
marker. It does not prove installation succeeded. Older receipts have no
marker and retain the [existing check](#check-the-running-app-after-an-update).
The local record contains a random filename suffix, file identity and
checksums. Keep it private. It grants no installation or restore permission.

The [first-launch tests](../../tests/desktop/test_desktopupdate322.py) use disposable
workspaces and simulated Windows and macOS tools. They cover a lost setup
reply, a failed GUI start, a confirmed return to the previous version and a
successful transition. They do not install a public release.

### Compare data after an interrupted update

If setup or restart gave no clear result, **do not run setup again**. Wait for
the installer to finish and stop Desktop and all database writers. Keep both
app copies, the original data and your encrypted point. With the trusted
**previous version** of the CLI on the same platform and architecture, use
the point and SHA-256 you recorded at approval and the independent publisher
key. Replace the sample paths with your own.

```sh
proxy-workbench update-preflight --compare-recovery /private-backups/before.pwr \
  --data /local/offline-data \
  --publisher-key "${PUBLIC_KEY_HEX:?trusted public key required}" \
  --confirm-sha256 "${RECOVERY_SHA256:?saved digest required}"
```

Enter the recovery passphrase at the hidden prompt. This offline check
authenticates the point and signed package description, then compares the
stopped database with the backup by schema, table values, row IDs and
sequence counters. It checks the presence and exact bytes of
`gui-settings.json`, `gui-views.json` and `denylist.txt`. It leaves both
copies in place. No setup file, app launch, restore or migration is needed.

* **`workspace_matches_recovery`** (exit 0) means the covered data matches.
  Verify the installed version and publisher independently before
  [checking the running app](#check-the-running-app-after-an-update).
  This comparison cannot tell which program ran, whether installation
  finished or whether excluded files such as vaults changed.
* **`workspace_changed`** (exit 1) lists the affected files in `changed_files`.
  Compare the stopped database's `workspace_schema` with the backup's
  `data_schema`. Different schema numbers always count as a database change.
  Keep later changes separate. To return to the previous version,
  [restore to a fresh folder](#check-the-saved-point-and-rehearse-a-restore).
  Never open a newer database with the old app.
* **Other errors** leave the comparison unconfirmed. Keep the apps closed,
  preserve any journal files and [check the recovery errors](#resume-an-interrupted-restore).
  You can repeat the comparison after resolving the error.

#### Check what happened to private data

Read `user_data.status` separately from the result above. The three groups
`private_collections`, `private_entries` and `profiles` give counts only.
Each group reports how many originals are `unchanged`, `changed` or
`missing`, plus how many records were `added`. No record IDs, names,
addresses, configurations or individual fingerprints appear in the report.

| Status | Meaning |
| --- | --- |
| `unchanged` | All three groups match. Other data, settings or the schema can still differ. |
| `additions_only` | Every original remains unchanged and at least one group has additions. Preserve those additions before restoring. |
| `originals_changed` | At least one original is missing or changed. Review edits, renames, archiving and deletions before deciding what to recover. |
| `unknown` | The comparison could not be verified. Counts are omitted. Keep both copies. |

The check uses the [same fields as Desktop](#check-the-running-app-after-an-update),
including archived private lists. It matches profiles and collections by ID
and entries by collection and endpoint ID. Renaming a collection changes its
metadata once. Moving an entry between private lists counts as one missing
and one added entry, even when the total stays the same.

For different schemas this CLI can check those fields across supported
forward migrations from schema 15 through 21. It stops at the database
header for an unsupported transition. This extra check never changes
`changed_files`, the exit code or the recommended recovery action. Keep the
original data separate even if every private record matches.

#### Check saved schedules

In the same report, read `schedules.status` separately from `user_data.status`.
It uses the four statuses above for schedules saved in the main database.
The counts `unchanged`, `changed`, `missing` and `added` refer to settings.
Replacing a schedule with a new ID counts as one missing and one added,
even if the total stays the same. The report omits names, IDs and values.

The CLI checks the saved interval or slots, time zone, windows, limits,
notifications, action, scope, name, revision, enabled state and pause settings.
For a linked pool it also checks the collection and the profile ID and revision.
Read `user_data.profiles` for changes to the profiles themselves.

`runtime_changed` counts schedules present on both sides whose run times,
activation or update time, skipped runs or counters differ. A schedule can
also have changed settings. For example, if only the next run moved, expect
`schedules.status` to be `unchanged`, `runtime_changed` to be 1 and the full
result to be `workspace_changed`. This check never runs a task. It excludes
run history, separate files, vault schedules and in-memory timers.

For supported upgrades the CLI accounts for the defaults added by schemas
17 and 19. If a comparison lacks evidence, for example on a schema before
7, an unsupported transition or a missing linked pool, expect `unknown`
without counts. A failed command can omit the section entirely. Keep both
copies and review enabled and paused schedules before restarting. The full
comparison still determines the exit code and recovery action.

### Check the running app after an update

After final approval and the last package checks, Desktop saves a private receipt in `.desktop-install/last.json` in the data folder before handing off to Windows or macOS. If saving fails, the handoff stops. Cancelling the native confirmation keeps the backup and leaves any earlier receipt unchanged. Approval does not prove that the system completed the installation.

If Desktop is still closed, launch the verified installed, non-portable app with the same data folder. Open **How it works → Version notifications → Signed desktop catalog**, even if daily checks are off. Desktop verifies the selected release pointer again with `update-publisher.pub`. It checks the running app's signature, compares the Developer ID team or Authenticode certificate with the one recorded at approval, and checks the exact version. Windows uses the version embedded in the signed one-file GUI and needs the SDK and PowerShell. macOS checks the live process and its signed bundle metadata. System tools may contact certificate services. On Windows this startup check and the recovery steps below work even if you moved the setup file or it became damaged. Leave that file closed. A new installation attempt requires all the package checks again.

Once the version and publisher match, look for a separate database result. Desktop reads the main database in the background, checks the current schema, SQLite integrity and foreign keys, and compares the profile revisions and private collections against the verified recovery point. It accepts additive migrations, additional profiles, new collections and more entries as long as the originals are still present and unchanged. This check never creates, migrates or restores the database. It runs once per startup. Reopen Desktop to check again.

| Result | Next step |
| --- | --- |
| Database passed integrity checks | Saved profiles, private collections and their original entries match the backup, including archived rows. Review other data and settings before discarding the backup. |
| A profile, collection or original entry is missing or changed | Keep the backup. Check the data folder and any edits, renames, archiving or deletions since approval. If the change is unexpected, stop writing to this folder and follow the recovery steps. |
| Database missing | Keep the backup and verify that you opened the original data folder before adding anything. |
| Could not verify the database | Keep the backup. Close other writers and reopen Desktop. A damaged database, incomplete migration or damaged comparison record can prevent verification. If the warning persists, use the recovery plan. |
| Older receipt cannot confirm the contents | The version and publisher checks still apply. Earlier snapshots can warn of missing IDs or falling counts. Check profiles, private collections and individual entries manually. |
| Previous version | Check whether setup finished or whether you launched the old copy. Desktop never reopens the installer automatically. |
| Version or publisher mismatch | Stop and independently verify the app and release. Keep both versions and the backup separate. |
| Signature or receipt could not be verified | Check the original public key, app and system verification tools. Keep the separately recorded recovery details. |

**How to recover data** shows the manual procedure and, for a validated receipt, the previous version and recorded SHA-256. If the previous version is running and its publisher matches, you can [restore a separate copy in Desktop](#restore-a-separate-copy-in-desktop). The app check itself never restores data.

Desktop compares every saved profile field, including the configuration under each revision. For private collections it checks the ID, name, creation and archive dates and each original member's endpoint ID, canonical address, origin and date added. Replacing a member triggers a warning even if the list grows. Changing row order, adding entries, advancing the collection revision counter or refreshing country information does not trigger a warning. Public lists, measurements, other database tables and separate settings files are outside this content check.

Before handoff, Desktop computes SHA-256 fingerprints from the decrypted, verified backup. The randomized recovery point digest scopes them to that backup. Small inventories fit inside the private receipt. Short fingerprint prefixes help skip additions, and a SHA-256 digest of the complete original fingerprints verifies each list. These receipts reveal list sizes.

When the estimated inventory and header could exceed the 16 MiB receipt limit, Desktop writes a separate private `.desktop-install/contents-SHA256` file. Its suffix is the SHA-256 of the encrypted recovery point. Allow 32 bytes per profile, private collection and private collection entry. The file size reveals their combined count. Desktop reads the file back before publishing the receipt, which records the file size, SHA-256 and a checksum binding them to the backup and schema. The usual 256 MiB database limit still applies. Neither file contains plaintext names, addresses, profile settings or member IDs. The panel receives only the database result of this comparison.

If Desktop stops while saving a large inventory, keep the encrypted point, the saved Windows GUI and the private `.desktop-install` folder together. Restart Desktop, repeat the package and platform checks and enter the same passphrase. Check the displayed path and SHA-256 against your original record before approving again. Nothing launches automatically. A changed workspace, previous receipt, release or folder can require a fresh backup. If the original encrypted file is gone, [check the missing backup warning](#retry-after-losing-the-encrypted-backup).

For this retry, Desktop saves a private `.retry-…` file after approval. It records the random backup suffix, the encrypted point digest and a checksum. Desktop authenticates the point again, compares all decrypted bytes with the stopped workspace and repeats the rehearsal. A complete fingerprint file is reused only if its length and SHA-256 match the full sequence recomputed from that backup. Incomplete writes can leave private `.contents-…` files. Desktop starts a new temporary file and never appends to a fragment. It publishes the complete inventory without replacing an existing file and repeats the directory sync on POSIX. If verification or synchronization fails, the handoff stops. Keep unexpected files intact and check the backup and available space. A changed or unrecognized receipt blocks replacement.

Keep the file with the receipt on both Windows and macOS. At startup Desktop checks the file and looks for every original fingerprint in order, allowing additions between matches. Missing, linked, inaccessible or damaged evidence prevents a successful comparison. Preserve the encrypted backup and follow the recovery plan if verification fails. The previous app can still restore a separate copy from the authenticated backup. An interrupted or superseded update can leave an older fingerprint file. Only the one named by the current receipt's recovery digest is used.

For large workspaces, Desktop speeds up the startup check by keeping fingerprints in binary form and comparing one record at a time. Existing receipts and inventory files work without conversion. Keep both files in place while the check runs.

The last receipt remains until the next approved handoff and is checked afresh at startup. It contains the signed package description, previous version, platform signer ID, encrypted recovery point digest and, on Windows, the previous GUI's SHA-256. Only the package description carries the publisher's Ed25519 signature. Protect the local folder and keep the independent recovery record. No passphrase, local path, consent token or launch command is stored. The receipt cannot authorize another installation or restore.

### Retry after losing the encrypted backup

If an approved update stopped while saving the large inventory and you moved the `.pwr` file, return it to its original location if possible. Never replace an existing file. If the point is lost, you can still back up the **current stopped workspace** before installing. This cannot recover data already missing from that workspace.

1. Leave the old inventory, Windows app copy and private retry files in place. Allow room for a new backup and inventory, and on Windows another copy of the previous app.
2. Repeat the [Windows](#open-setup-from-windows-desktop) or [macOS](#open-a-dmg-from-macos-desktop) checks and backup request. When the old file is absent, Desktop creates a new encrypted point under a different name, checks its contents and rehearses opening it.
3. At **Previous recovery point missing**, check the missing filename. Cancel if the loss is unexpected. Cancellation keeps the new encrypted point and leaves the previous receipt unchanged. To proceed, save the **new path, SHA-256 and passphrase** separately before approving. If saving the new inventory is interrupted, repeat the checks and compare the displayed digest with the new record.

Access errors, links, damaged files and wrong passphrases for existing points still block installation. If the old point reappears during approval, Desktop stops. Keep both copies and check their digests before trying again.

### Restore a separate copy in Desktop

After a failed installation, use this option when the trusted **previous version** of Windows or macOS Desktop still runs with the original data folder and reports **Previous version**. Do not open a database already migrated by a newer build with an older app. If Desktop cannot open safely, the publisher check failed or the button is missing, stop all writers and use the [previous trusted CLI](#check-the-saved-point-and-rehearse-a-restore) with the independently recorded digest and key. Never enter your passphrase in an unverified app.

1. Keep the original encrypted `pre-update-VERSION-CODE.pwr` beside the data folder. Allow space for the unencrypted database and settings on a private local drive. Leave the key, receipt and backup unchanged.
2. Open **How it works → Version notifications → Signed desktop catalog → How to recover data → Restore to a new folder**. Use the 16 hexadecimal characters at the end of the filename before `.pwr`, the SHA-256 you saved at approval and the recovery passphrase. **Cancel** clears the password field and sends nothing.
3. Choose **Decrypt and restore a copy** and keep Desktop open. The authenticated local session accepts no paths. It checks the original receipt and public key again, matches the encrypted bytes to both digests, then verifies the signed release, previous version, database and settings. The restore runs offline and saves no passphrase. It never starts another program, changes the active data folder or replaces an existing destination.
4. On success, note the displayed `recovered-VERSION-RANDOM` folder beside the data folder. Its private files are **unencrypted**. Review the data and schedules before using them separately with the previous trusted version. Vaults remain separate. If the operation is interrupted or cannot be verified, keep any output, including a possible hidden `.pwb-recovery-*` staging directory, private and separate. Preserve the original point and check the recorded details before retrying.

#### Retry a macOS Desktop restore after a forced exit

Wait for the previous process to exit. If a newer app might have migrated the database, leave the old app closed and use the [previous trusted CLI](#check-the-saved-point-and-rehearse-a-restore).

Otherwise, open the same trusted previous app with the original data folder. Desktop checks the live app's Developer ID team and version again. The DMG can stay closed. If you see **Previous version**, [retry the interrupted copy](#retry-the-interrupted-copy).

#### Retry a Windows Desktop restore after a forced exit

Wait for the previous process to exit. If setup damaged the installed GUI, first [check the saved executable](#recover-the-previous-windows-app-after-an-interrupted-installation). Use the same trusted previous version with the original data folder only if a newer app has not migrated it. Check for **Previous version** and [retry the interrupted copy](#retry-the-interrupted-copy). Desktop compares the running GUI file with the SHA-256 checked at startup.

#### Retry the interrupted copy

On either platform, leave the encrypted point and any partial or completed output in place. Repeat [steps 2 and 3](#restore-a-separate-copy-in-desktop) with the original code, saved SHA-256 and passphrase. Startup alone never resumes a restore.

Desktop requires the signed package description inside the encrypted point to match the receipt exactly. After authentication it records a random folder suffix and checksum in `.desktop-install/restore-SHA256` for that point. Keep this local record private and unchanged. It contains no password or approval.

* If the process stopped before writing any files, Desktop can start the copy. With a matching `.pwb-recovery-*` directory it checks the saved files and any partial last file against the decrypted point before continuing.
* If the final folder is already present, Desktop only checks it. An exact match reports the same folder without rewriting it. Desktop stops if the contents differ or both folders exist.
* If the check fails, keep all copies separate. For a different destination, an interrupted restore from an older build without this record, or a damaged record, use the [previous trusted CLI with a fresh destination](#check-the-saved-point-and-rehearse-a-restore).

Tests stopped a local recovery process during database writing and after the final rename. They used simulated platform signatures and installer handoffs. No installer ran and no image was mounted.

Before first opening an existing local database with a different version
of the application, you can separately [review the schema changes and try
the upgrade on a copy](../program/doctor.md#plan-an-upgrade-of-a-stopped-database).
This command requires a stopped workspace. Complete any pending installer
handoff first.

## Preview a local candidate

Use `proxy-workbench update-preflight` or the equivalent module command below.

Use an existing, stopped installation's data directory or a complete offline copy. Set `PUBLIC_KEY_HEX` to an independently trusted 32-byte Ed25519 **public** key encoded as 64 hexadecimal digits. Never take the trust key from the candidate or its manifest. Never supply a private key.

```sh
python -m proxy_workbench.update_preflight \
  --manifest /local/update.json \
  --artifact /local/proxy-workbench-VERSION-macos-arm64.dmg \
  --data /local/offline-data \
  --publisher-key "${PUBLIC_KEY_HEX:?trusted public key required}"
```

Substitute the real filename and version. The command prints JSON. Exit 0 and `preview_only` mean the local checks passed. Exit 1 means the candidate was refused. Invalid command syntax returns 2. There is no apply option.

### Select this computer's package from a catalog

Put the package for this computer in a local directory with its original filename. You need the signed catalog and only that package. Supply the same independently trusted public key and offline data directory as above.

```sh
python -m proxy_workbench.update_preflight \
  --catalog /local/updates.json --release-dir /local/packages \
  --data /local/offline-data \
  --publisher-key "${PUBLIC_KEY_HEX:?trusted public key required}"
```

The preview verifies the catalog and **every** pointer, then computes the expected filename for this operating system and CPU. The JSON `artifact` field identifies the selected file. Only that file's bytes are checked. The same version, package and database checks apply in both modes. A signature authenticates one release and cannot tell you whether another release is available.

| Result | Next step |
| --- | --- |
| `invalid_catalog`, `duplicate_manifest_key`, `invalid_manifest` | Obtain the original complete JSON file. Keep the catalog and single-pointer options separate. |
| `unsupported_desktop_target`, `target_not_in_catalog` | No matching package is available through this preview. Check the release and the CPU architecture. |
| `local_release_directory_required`, `file_unavailable` | Check the local directory and the original filename. A catalog contains no package bytes. |
| `signed_update_manifest_required`, `trusted_public_key_required`, `publisher_key_mismatch`, `invalid_publisher_signature` | Stop. Confirm the publisher identity and the independent source of the public key. |
| `wrong_artifact_pointer`, `artifact_mismatch`, `unexpected_container`, `changed_during_check` | Leave the file unopened. Verify version, platform, filename and origin. |
| `close_database_first`, `database_changed`, `database_not_verified` | Stop writers and check a consistent local copy. Preserve all journals. |
| `unsupported_database`, `unsafe_schema_transition` | Keep the current program and data together. Never lower the SQLite schema number manually. |
| `pending_update` | Preserve both versions and the backup. Resolve the earlier update before considering another. |

The supported targets are the Windows x64 setup EXE and macOS ARM64 or x86_64 DMG. The tool checks the local target name, package size, SHA-256 and basic PE or UDIF headers. `publisher_verified` applies to the Ed25519 signature on the manifest. `package_verified` means the file matched that signed description and the container header checks. Neither field verifies the full installer internals, Authenticode, Apple notarization or malware safety. Docker and Python installations use their own package managers.

## Signed pointer contract

The UTF-8 JSON object may be at most 64 KiB. Duplicate or extra keys are rejected. The following fields are required.

* `product` equals `proxy-workbench`, `channel` equals `stable`, and `version` is a newer three-part numeric version without a leading v.
* `url` must exactly equal the project GitHub Releases download URL for tag `vVERSION` and the selected filename. It is compared locally. It is never followed.
* `sha256` is the package's 64-digit hexadecimal SHA-256. `size` is its positive integer byte length.
* `min_data_schema` and `max_data_schema` are inclusive input bounds. `target_data_schema` is the version written after launch. All three are positive integers. The preview refuses downgrades and target schemas beyond the current program's support.
* `key_id` is the lowercase hexadecimal SHA-256 of the raw trusted public key. `signature` is the canonical padded Base64 encoding of the 64-byte Ed25519 signature.

The signed message starts with the ASCII bytes `proxy-workbench-update-v1` and a single zero byte. Append the UTF-8 encoding of the JSON object without the `signature` field, serialized with Python `json.dumps(fields, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)`.

## Prepare a signed pointer (maintainers)

`packaging/sign_update.py` writes the pointer described above for one local release file. It works offline: it reads the file to measure its size, SHA-256 and container header. It never downloads, uploads, opens, mounts or installs anything. The source tree contains no publisher key. The optional catalog workflow uses this same generator.

Start with a dry run. It checks the artifact and prints the fields it would sign. It writes nothing and asks for no key.

```sh
python packaging/sign_update.py \
  --artifact dist/proxy-workbench-VERSION-macos-arm64.dmg \
  --min-data-schema 18 --max-data-schema 21 --target-data-schema 21 \
  --public-key "${PUBLIC_KEY_HEX:?published public key required}"
```

* The filename must be an official target: `proxy-workbench-VERSION-macos-arm64.dmg`, `-macos-x86_64.dmg` or `-windows-x64-setup.exe`. `VERSION` is three numeric parts without a leading v or leading zeros. The `url` is derived from it, so a renamed file cannot point to another release.
* `1 <= min_data_schema <= target_data_schema <= max_data_schema` is required. The preview additionally refuses a target above the installed program's schema and a version that is not newer than the installed one. Those checks depend on the user's installation and are not repeated here.
* The DMG must end with a UDIF `koly` trailer. The EXE must have matching PE machine and optional header types. A Windows x64 setup can use an x86 PE32 or x64 PE32+ bootstrap.

Add `--sign --output NEW_FILE` to sign. The private key is the raw 32-byte Ed25519 seed as 64 hexadecimal digits. By default the command asks for it at a hidden prompt and stops if the terminal cannot hide the input. With `--key-stdin` it reads only the first line of standard input. There is no option that takes the key as an argument, and unrecognized arguments are rejected without echoing their values. The key is never printed or written.

```sh
python packaging/sign_update.py ... --sign --output dist/update.json
```

Before writing, the command refuses to continue if the key does not belong to `--public-key`. It then serializes the manifest, reads it back with the same duplicate-key, field and Ed25519 checks the preview uses, and confirms the artifact did not change after hashing. The command checks the local output path before asking for the key. It reads back the temporary file before publishing it atomically, without replacing an existing file. It checks the destination again after publication. If another writer changes or replaces that file, the command reports failure and leaves the destination alone. Treat any output from a failed run as unverified. The command prints JSON. Exit 0 means `dry_run` or `signed`, exit 1 means refused, and exit 2 means invalid syntax.

| Code | Meaning |
| --- | --- |
| `unsupported_artifact_name`, `local_file_required`, `unexpected_container`, `file_unavailable` | Use the original, complete release file with its official name. |
| `invalid_schema_contract` | Correct the schema bounds. |
| `trusted_public_key_required`, `invalid_private_key`, `private_key_required`, `private_key_mismatch` | Check the key pair. Never publish the private key. |
| `changed_during_check`, `output_exists`, `output_write_failed` | Stop concurrent writers, check the files and choose a new local output path. |

Before publishing, run the preview above on a copy of real user data with the independently published public key. Signing proves only that the key holder described these bytes. It does not replace Authenticode, Apple notarization or a malware scan.

## Prepare a desktop catalog (maintainers)

Put the final verified release files for **one stable version** together in `dist/`. The signer checks the top level only. It includes every supported DMG and Windows setup EXE present and ignores other assets such as ZIPs, checksums and release manifests. Check the target list against the intended release. A subset of the three targets is allowed. Preview labels such as `3.2.0b6` are ineligible.

Use the actual schema bounds for the release. The numbers here illustrate a release that accepts schemas 18 through 21 and writes schema 21. Omit `--sign --output updates.json` for a dry run.

```sh
python packaging/sign_update.py \
  --release-dir dist \
  --min-data-schema 18 --max-data-schema 21 --target-data-schema 21 \
  --public-key "${PUBLIC_KEY_HEX:?published public key required}" \
  --sign --output updates.json
```

The command checks all eligible packages before requesting the private key once. The same hidden prompt, optional `--key-stdin`, output checks and exit codes apply as for one pointer. `no_desktop_artifacts` means no candidate was found. For `mixed_release_versions`, separate releases into different directories. For `unsupported_artifact_name`, check the original stable names. Stop on any failure. A successful run writes one new catalog atomically. It neither publishes the catalog nor changes the installers.

### Prepare a catalog for review in CI

The optional **Prepare desktop update catalog** workflow runs manually in the official repository. It requires a published stable release with the complete attested `SHA256SUMS` index. The stable tag must resolve to the exact default-branch commit selected at dispatch. Its version must match `PRODUCT_VERSION` in that checkout. If the branch has advanced, use the local procedure above with independently verified files.

1. Restrict a GitHub environment named `desktop-update-catalog` to the trusted default branch and require review before signing. Keep the 64-hex-digit seed in the environment secret `UPDATE_SIGNING_SEED` and the independently authenticated public key in the environment variable `UPDATE_PUBLIC_KEY`. Never enter either as a workflow input. Clients still need the trusted public key from a separate channel.
2. Enable the repository Actions variable `PREPARE_UPDATE_CATALOG` by setting it to `true`. As the repository owner, open **Actions → Prepare desktop update catalog → Run workflow** on the default branch. Enter the stable tag including `v` and the oldest schema tested with that release. The maximum and target are both the checked-out program's `db.SCHEMA_VERSION`.
3. Review the commit, tag and schema before approval. The Ubuntu runner uses GitHub CLI and system Python 3 with Ed25519 support from `cryptography`. The first step checks the release inventory, GitHub digests, uploader and index, then verifies attestations for the index, both DMGs and the Windows setup EXE against `release.yml` and that commit. It never runs the downloaded files.
4. Only the offline signing step receives the seed. It rechecks the three inputs, signs through the generator's standard input mode, reopens the saved catalog and verifies every signature and entry against the expected files and schemas. A failure prevents artifact upload.
5. Download `updates.json` from the successful run's `desktop-update-catalog-…` artifact within seven days. Treat the signed file as accessible to anyone with artifact access. Run the local preview on each target before distribution. Preparation does not test a user's data, check native platform signatures, attach anything to a release or install an update.

### Build the public keys into official programs

An official program trusts a signed catalog without a key file only if the release built the public keys into it. The release reads four **repository** variables. Set all of them or none. An incomplete set stops the release before anything is published.

| Variable | Value |
| --- | --- |
| `UPDATE_PUBLIC_KEY` | The Desktop public key, 64 hex digits, equal to the variable of both environments on this page |
| `UPDATE_PUBLIC_KEY_SHA256` | SHA-256 of its 32 raw bytes |
| `ASSET_PUBLIC_KEY` | A separate public key for the [asset catalog](asset-catalog.md) |
| `ASSET_PUBLIC_KEY_SHA256` | SHA-256 of its 32 raw bytes |

A signing seed looks exactly like a public key, and GitHub prints variables in public logs. The fingerprints stop the release if a seed was pasted by mistake, but by then the log may already show it. Replace that seed. The official Docker image has no built-in update keys.

### Attach a reviewed catalog to a stable release

**Disabled by default.** The separate **Attach desktop update catalog** workflow can add one public `updates.json` to an existing stable GitHub release. It cannot replace a file or change the attested `SHA256SUMS`. Never attach the catalog through the release editor. Desktop requires the `github-actions[bot]` uploader.

1. Before enabling attachment, create the separate GitHub environment `desktop-update-attachment`. Restrict it to the trusted default branch, require approval and disable bypass. Set its `UPDATE_PUBLIC_KEY` variable to the independently verified Ed25519 public key. Keep all signing secrets out of this environment. Use the same key as in the [preparation environment](#prepare-a-catalog-for-review-in-ci) and in the [repository variables of the release](#build-the-public-keys-into-official-programs). The workflow checks approval history before accessing the artifact.
2. Review the [preparation](#prepare-a-catalog-for-review-in-ci) that succeeded on its first attempt. Record the numeric run ID from the URL ending in `/actions/runs/<id>`. Download the artifact before expiry and verify the three targets locally. Compute SHA-256 over the **exact extracted file** with `shasum -a 256 updates.json` or `sha256sum updates.json`. The ZIP digest and the run number shown after `#` are different values.
3. Ensure the stable tag, preparation run and default branch still refer to the same commit, with the same stable product version. Stop if the release is immutable, already contains a catalog, or another writer might modify it. Set the repository Actions variable `ATTACH_UPDATE_CATALOG` to `true` only for this operation. As the repository owner, choose **Actions → Attach desktop update catalog → Run workflow** on the default branch. Confirm the tag including `v`, the preparation run ID and the 64 lowercase hex digits of the file hash. Check those values and the commit before approving the environment.
4. The job checks the official preparation workflow, owner, run and sole artifact, its ZIP digest and single member, the confirmed file hash, the catalog and three Ed25519 signatures, schema and package metadata. It downloads the two DMGs, Windows setup EXE and index to verify GitHub attestations against `release.yml` and the commit. It rechecks the run, tag and release before one upload to that release ID. Success requires matching GitHub asset ID, uploader, size and digest in the response and a fresh release listing. Check the reported hash and turn off `ATTACH_UPDATE_CATALOG` again.

A refusal before upload leaves the release untouched. Re-runs of either workflow are ineligible for attachment. If the job stops during upload, reports **Upload unconfirmed** or ends without a verified result, **do not retry**. Inspect the release, tag, asset state, uploader and digest independently. GitHub may have accepted the file or left an incomplete asset. The workflow never retries, deletes or repairs it. GitHub does not lock the tag and release together during the upload.

### Catalog format and older clients

The catalog is a UTF-8 JSON object of at most 64 KiB with exactly five fields. Duplicate keys at any depth are refused.

* `format` is `proxy-workbench-update-catalog-v1` and `version` is the stable numeric release version.
* `entries` maps each exact installer filename to a complete signed v1 pointer as specified above. The pointers must agree on version, publisher and schema bounds including the target. For a client that accepts only `--manifest`, save the corresponding **value** as its own JSON file and use the single-candidate command. That client verifies only its own pointer and package.
* `key_id` and `signature` use the pointer encodings. Sign the catalog with the same key and JSON serialization, using the ASCII prefix `proxy-workbench-update-catalog-v1` and one zero byte. Omit only the top-level `signature`. All filenames and nested signatures remain in the signed message.

## Recovery plan

Before a separate installation, stop all writers. Keep the old program and a verified pre-update database and settings backup until the new version has launched and opened the data successfully. If it fails, set the newer data aside and restore the old program with its matching verified backup. Keep later changes separate for recovery. A preview is time-specific and grants no authorization to install later.

### Create an encrypted recovery point

Run the previous program's CLI before updating. Quit the desktop, GUI, scheduler and other writers. Use a private local directory outside the data folder with enough space for one new file. Keep the previous program, its independently trusted publisher public key and access to any separate vaults.

Add `--create-recovery` to either preview command. The normal signature, package, platform, version and schema checks must pass. The following command uses a catalog.

```sh
proxy-workbench update-preflight \
  --catalog /local/updates.json --release-dir /local/packages \
  --data /local/offline-data --publisher-key "${PUBLIC_KEY_HEX:?trusted public key required}" \
  --create-recovery /private-backups/before.pwr
```

Enter a unique recovery passphrase of 12 to 1,024 characters twice at the hidden prompt. For automation, `--passphrase-stdin` reads one line from a non-interactive pipe in all recovery modes. Never put the passphrase in command arguments. Keep it separately. A lost passphrase cannot be recovered.

On `recovery_created`, save the printed `recovery_sha256` separately. Check the `files` list. The tool rebuilds the required `proxies.sqlite3` in memory and checks tables, rows, row IDs, sequence counters and integrity against the original. It includes `gui-settings.json`, `gui-views.json` and `denylist.txt` if present. Recognized plaintext credentials stop the operation. Other files, keychains, personal vaults, private indexes, logs and programs are excluded. Back up those separately as needed. A reference to a credential still requires the original vault.

The point uses scrypt and AES-GCM. It contains the signed pointer for the selected package and the previous program version. The signature authenticates the publisher's release description only. The passphrase protects the local data. The command checks the saved file against the encrypted bytes. Limits are 256 MiB for SQLite, 8 MiB each for settings and views, and 2 MiB for the denylist. Allow memory for several copies. Use a filesystem that supports hard links for atomic file creation.

### Check the saved point and rehearse a restore

Use the **same previous version** of the program on the same desktop platform and architecture. The original package, manifest and data directory are unnecessary. Only open a point you created yourself. Verification decrypts in memory, checks the embedded signed pointer using the independent key and checks the database and settings again. Expect `recovery_verified` and compare `recovery_sha256` with the value saved at creation. Here `package_verified` stays false because no installer is read.

```sh
proxy-workbench update-preflight --verify-recovery /private-backups/before.pwr \
  --publisher-key "${PUBLIC_KEY_HEX:?trusted public key required}"
```

Set `RECOVERY_SHA256` to the digest saved at creation. Choose a **new directory name** in an existing private local folder, separate from both data versions. A normal restore refuses any existing directory, even an empty one. The command writes the authorized files privately, reads them back and publishes the completed directory in one rename. The restored data has the same sensitivity as the original.

```sh
proxy-workbench update-preflight --restore-recovery /private-backups/before.pwr \
  --publisher-key "${PUBLIC_KEY_HEX:?trusted public key required}" \
  --confirm-sha256 "${RECOVERY_SHA256:?saved digest required}" \
  --restore-to /private-backups/recovered-data
```

On `recovery_restored`, inspect the files and use the previous program with the recovered data directory. Review saved schedules and settings before starting it. No program is installed or launched, and the active data path stays unchanged. After any failed command, treat any output as unverified.

### Resume an interrupted restore

If the CLI stopped before reporting success, make sure the earlier process has exited and all writers remain stopped. Keep the same private parent directory, exact destination name and point. Repeat the restore command with **`--resume-restore`**.

```sh
proxy-workbench update-preflight --restore-recovery /private-backups/before.pwr \
  --publisher-key "${PUBLIC_KEY_HEX:?trusted public key required}" \
  --confirm-sha256 "${RECOVERY_SHA256:?saved digest required}" \
  --restore-to /private-backups/recovered-data --resume-restore
```

The CLI authenticates the point again. It looks for the private `.pwb-recovery-*` directory associated with this digest and destination in the same parent folder. This directory contains plaintext. Do not edit, rename or open it in Workbench. A successful command returns `recovery_restored` with one of these `restore_status` values.

* `restored` means a normal restore completed.
* `resumed` means the CLI checked the staged files in archive order, completed any exact prefix of the last file, wrote missing files and published the directory without replacing an existing destination.
* `target_verified` means only the destination was present. The CLI checked that every filename and byte already matched the point. It wrote nothing and cannot establish how that directory was created. This covers a crash just after the final rename.

On a conflict, preserve the point, the staging directory and both data versions. Use a fresh destination with the ordinary restore command if needed. Older builds used random staging names and their interrupted restores cannot be resumed.

| Result | Next step |
| --- | --- |
| `restore_interrupted` | A staging path already exists. Confirm the previous process has stopped before trying `--resume-restore`. |
| `restore_not_found` | Check the destination name and point. With no matching staged or published data, start a normal restore to a fresh destination. |
| `restore_conflict` | The files, directory, links or permissions are inconsistent with a private restore. Keep the contents separate and investigate. |
| `instance_running`, `close_database_first`, `pending_wal_changes`, `pending_changes`, `source_changed` | Stop every writer. Preserve journals and retry with a consistent stopped copy. |
| `database_required`, `database_not_verified`, `invalid_settings`, `credentials_detected` | Check the original database and settings. Move plaintext secrets to the vault before creating a point. |
| `output_exists`, `target_exists`, `reserved_output`, `unsafe_path`, `hardlink_refused` | Choose fresh local paths outside the source, without links. |
| `previous_version_required`, `pin_mismatch`, `wrong_passphrase_or_damaged`, `recovery_changed`, `invalid_recovery` | Stop. Confirm the previous program, passphrase and separately recorded digest. Preserve both copies. |

### Rehearse database opening

To check the updated program before it touches live data, use the independently obtained CLI of the **exact target version** named in the signed pointer on the same platform and architecture. Use a point you created yourself, its separately saved digest and the same trusted public key. No installer, live data path or restored directory is needed.

```sh
proxy-workbench update-preflight --rehearse-recovery /private-backups/before.pwr \
  --publisher-key "${PUBLIC_KEY_HEX:?trusted public key required}" \
  --confirm-sha256 "${RECOVERY_SHA256:?saved digest required}"
```

The command verifies the point, restores it into a private directory on the local temporary volume and runs this program's normal database opener, including its pre-migration backup when needed. It closes the writer, reopens the copy read-only and checks the schema, primary keys, integrity and foreign keys. It compares all original user table values and saved settings with the archive. During migration the migration journal may change and new columns may appear. No saved tasks run and no vaults are opened.

Allow at least three database sizes plus the settings and 1 MiB free on the temporary volume. The temporary files contain plaintext and are removed on normal exit, including handled failures. Use protected local temporary storage. A crash or forced termination may leave a private `.pwb-rehearsal-*` directory behind.

Look for `recovery_rehearsed`, `ready: true` and **`tested_build: "target"`**. The report shows the incoming and target schema numbers, `database_status` (`current` or `migrated`), and the number of tables, rows and settings files checked. You can also run the command with the previous program if it writes the same target schema. In that case `tested_build: "previous"` confirms only that program's opener. Run the target CLI separately to test the update. The rehearsal leaves no restored directory and does not check the installer, GUI, vault references or network access. Keep the point and previous program for recovery.

| Result | Next step |
| --- | --- |
| `incompatible_rehearsal_version`, `incompatible_rehearsal_schema` | Check the CLI version and the signed target schema. Use the exact matching build. |
| `unsupported_rehearsal_schema` | The rehearsal supports additive migrations and ordinary Workbench tables. It refuses older rebuilds that merge rows and active or unsupported schema objects, including triggers, views, virtual tables and expression indexes. Preserve the point unchanged. |
| `insufficient_rehearsal_space` | Free space on the local temporary volume and repeat the check. |
| `rehearsal_open_failed`, `incomplete_rehearsal_schema`, `rehearsal_data_changed`, `database_not_verified` | Keep the original data and previous version together. Investigate the failed open, schema or preservation check before switching programs. |

### Legacy file transfer

The legacy isolated-file transfer helper cannot replace the running interpreter, executable files or installer packages. It preserves a previous copy and pending receipt, blocks replacement of an unresolved copy, and checks the saved file, backup contents and compatible schema before rollback. It is not called by this command.
