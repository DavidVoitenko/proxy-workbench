---
layout: manual
lang: en
title: Start using Proxy Workbench
description: Install the app, check your first list, use the local gateway and API, export results and resolve common problems.
---

# Start using Proxy Workbench

[Version 4.7.0](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v4.7.0) · [Release notes](https://github.com/DavidVoitenko/proxy-workbench/blob/main/CHANGELOG.md) · [Roadmap](../development/next.md#en)

Expand the details at the end of each section for advanced options.

[Feature map · RU](https://proxyworkbench.com/roadmap.html) · [Personal VPN](../vpn/vpn-personal.md) · [VPN feature status · RU](https://proxyworkbench.com/roadmap.html?list=tunnel)

<a id="install"></a>

## Install Proxy Workbench

The easiest way to pick the right file is on the [download page for your device](https://proxyworkbench.com/download.html).

Prefer the terminal? [Install with one command](../start/connect.md#one-command) on Windows, macOS or Linux. You can preview the steps or choose a version.

> **These installers are unsigned.** Compare the SHA-256 with a trusted value for the same file. If it differs or is unavailable, do not open the file. [Download warnings](download-warnings.md#if-your-system-warns-about-a-download). A checksum does not verify the publisher.

- **Android 8+ (phones, tablets, Android TV)** · [APK (ARM64, most phones)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/workbench-vpn-4.7.0-android-arm64.apk) · [ARMv7](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/workbench-vpn-4.7.0-android-armv7.apk) · [x86-64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/workbench-vpn-4.7.0-android-x86_64.apk) · [Step-by-step guide](../start/phone-android.md)
- **Mac with an M-series chip (Apple Silicon)** · [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy-workbench-4.7.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy-workbench-4.7.0-macos-arm64.zip)
- **Mac · Intel** · [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy-workbench-4.7.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy-workbench-4.7.0-macos-x86_64.zip)
- **Windows x64** · [Installer](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy-workbench-4.7.0-windows-x64-setup.exe) · [Portable ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy-workbench-4.7.0-windows-x64-portable.zip)
- **Linux** · [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy-workbench-4.7.0-linux-x86_64.AppImage) · [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy-workbench-4.7.0-linux-arm64.AppImage). Allow the file to run in its properties or with `chmod u+x FILE`, then open it. Since 4.8.0 the [download page](https://proxyworkbench.com/download.html) also has a **.deb** file for Ubuntu, Debian, Mint, Kali and Zorin OS and an **.rpm** file for Fedora and openSUSE. [Double-click it to install](../start/free-vpn-linux.md#package).
- [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy_workbench-4.7.0-py3-none-any.whl) · [Full source archive](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy-workbench-v4.7.0.tar.gz) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/SHA256SUMS)

Back up your workspace before installing. From 4.8.0 on, Windows laptops with an ARM processor have [their own files](../start/free-vpn-windows.md), and Setup speaks the language of your Windows. On Windows 11 ARM64 the tray icon may be missing at login. Press **Alt+Tab** to select the Proxy Workbench window or launch the app again.

**Install the wheel.** After verifying SHA-256, activate a Python 3.11+ virtual environment. Run these commands in the download folder.

```sh
python -m pip install ./proxy_workbench-4.7.0-py3-none-any.whl
proxy-workbench
```

On a computer with Python 3.11+, Git and pipx you can also install the tagged source and start the desktop app.

```sh
pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@v4.7.0
proxy-workbench
```

If the executable is missing after installation, run `pipx ensurepath`, then open a new terminal. In an existing source checkout use `Start.bat`, `Start.command` or `./run.sh`.

**A new computer, or no longer needed?** One sealed file takes your servers, subscriptions and settings along. Another page puts the computer back as it was, with a tick after each checked step. [Move to another computer or remove the app](uninstall.md).

**Close the page after connecting.** If the connection is lost, the computer shows a message and says whether sites can see your address. [Settings of the Internet connection](../vpn/internet-connection.md). The same page tells how to [let some programs go online without the VPN](../vpn/internet-connection.md#let-some-programs-go-online-without-the-vpn), [block ads and trackers](../vpn/internet-connection.md#block-ads-and-trackers) and [leave out some countries](../vpn/internet-connection.md#leave-out-some-countries).

**Updates install themselves.** The installed app asks GitHub for a new version once a day, downloads and checks it, and installs it when you quit. **Update now** under **How it works → Updates** does it at once, and your connection comes back. On a Mac you drag the new app to **Applications** yourself. On Mac and Linux you can [keep the connection during an update](auto-update.md#without-a-break). With pip or pipx you see the command. [How updates work and how to turn them off](auto-update.md). Without GitHub the new version can also come [out of a file from a USB stick](auto-update.md#out-of-a-file). Downloaded the new version yourself? Open it, and it takes the place of the old one. [Update by hand or go back to an earlier version](old-versions.md). **Updates** also has **Backup download places**. Starting from the next update after 4.8.0, it finds signed updates in `raw.githubusercontent.com`, `cdn.jsdelivr.net` and your own HTTPS address when GitHub does not answer, using the project's dedicated update key ([details](../start/without-internet.md#backup-places-on-desktop-and-android)). **Diagnostics** shows where the latest list and update came from.

<details markdown="1">
<summary>Updates, backups and recovery</summary>

**With a signed catalog.** Review [Desktop, core and data downloads](../development/asset-catalog.md#prepare-updates-in-desktop) together in **Signed data releases**. The review does not start a download. [Compare regional mirror lists](../proxies/region-presets.md#compare-and-replace-mirrors-in-desktop) before approving a new order. After a restart, review the files that passed verification and approve retrieval of the missing ones. After an interrupted installer download, [repeat the original request](../development/update-preflight.md#continue-after-an-interrupted-mirror-download) to check the signed catalog and reuse the complete file.

The [publisher-pinned build](update-mirrors.md#build-with-separate-asset-and-desktop-keys) is for distributors with independently verified public keys.

[Verify all local backups](storage.md#verify-every-local-database-backup) with `backup verify --all --data ./work --json`. To [verify a partial downloads folder](../development/signing.md#repeat-the-check-offline), pass `--subset` with a trusted proof and the original `SHA256SUMS`.

If the app cannot open the database, [preview recovery](storage.md#recover-the-last-good-database-backup) from a read-only workspace and check the free space on the destination volume. [Resume a Desktop download](update-mirrors.md#resume-an-interrupted-fetch) with the same reviewed plan. To [recover from before a mistake](storage.md#recover-the-last-good-database-backup), include `--before YYYY-MM-DDTHH:MM:SSZ` in both commands. To [fetch Desktop alongside signed assets](../development/asset-catalog.md#prepare-desktop-mihomo-and-data-in-one-run), use `--parallel` when creating and confirming the plan.

Use [`asset-catalog prepare`](../development/asset-catalog.md#prepare-desktop-mihomo-and-data-in-one-run) to cache signed data, Mihomo and the Desktop installer with one reviewed download. If the newest database copy is damaged, [preview the last good backup](storage.md#recover-the-last-good-database-backup) before restoring to a new folder.

When you have [release evidence](../development/signing.md#repeat-the-check-offline) in a separate folder, use `verify-release check --checksums PATH` to select its `SHA256SUMS`. For an interrupted [Mihomo download](../development/asset-catalog.md#install-the-mihomo-core-from-signed-mirrors), keep the private progress files together when resuming.

If a [recovery point is missing](../development/update-preflight.md#retry-after-losing-the-encrypted-backup), check the new path and digest before approving another backup of the current workspace. For [signed data sets](../development/asset-catalog.md#include-the-signed-domain-filter), Workbench verifies local files against the new catalog before downloading missing or changed components.

If an update stops before the receipt is saved, [keep the encrypted backup and the installation folder](../development/update-preflight.md#check-the-running-app-after-an-update). Repeat the review with the original passphrase. For package catalogs, [verify the saved release proof](../development/package-managers.md#update-local-checkouts-from-a-validated-artifact).

Under **Sources**, [review the signed data set](../development/asset-catalog.md#apply-a-signed-data-set-in-desktop) before downloading, applying or rolling it back. Save the first approved `set_sha256` outside the data folder. For large databases, [keep the content fingerprints](../development/update-preflight.md#check-the-running-app-after-an-update) with the update receipt.

For an approved set of sources, check profiles, GeoIP and a domain filter, use [`asset-catalog update-set --with-filter`](../development/asset-catalog.md#include-the-signed-domain-filter). Review all four components before approving the set.

Before updating a [signed Windows portable kit](portable.md#recover-a-signed-windows-kit-after-a-failed-upgrade), use `backup` to save the package and profile separately. Use `restore` with the recorded digest and backup ID to recover into a new directory.

To check several [files from one release](../development/signing.md#repeat-the-check-offline), repeat `--file PATH` in the offline command. Keep the files and `SHA256SUMS` in one folder. After restart, [check your workspace separately](../development/update-preflight.md#check-the-running-app-after-an-update). Counts cannot rule out replaced records. To verify one platform directory, use `--platform` once for each expected platform.

To [restore the previous signed set](../development/asset-catalog.md#restore-the-previous-complete-set), stop other readers, run `asset-catalog restore-set` with `--preview` and confirm the fresh digest. Keep both releases available. Workbench refuses to load a half-restored country database.

For [repeatable release checks](../development/signing.md#repeat-the-check-offline), use `proxy-workbench verify-release save` on a trusted online machine. Keep the proof digest and commit independently. Use `proxy-workbench verify-release check` with both pins and the complete download to repeat verification offline. Both actions require `gh`.

To verify one file from a complete proof, use `verify-release check vVERSION --file FILE` with the same proof, digest and commit. Keep `SHA256SUMS` beside that file. The output covers only these two files.

Before installing Windows TUN, [check the local kit and host](../development/vpn-windows-service.md#offline-preflight) with `Test-WindowsTunnel.ps1` in ordinary 64-bit PowerShell. Stop on a blocked or incomplete result. This step does not install or start the service.

[Workbench VPN for Android](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.6.0/workbench-vpn-4.6.0-android-arm64.apk) runs on devices with Android 8 or later ([version 4.6.1 needs Android 10](../phone/old-android.md)): phones, tablets, Android TV and Chromebooks. The link is the file for nearly every phone. [Television boxes, older phones and Chromebooks need another one](../phone/personal-vpn-android.md#which-file-to-take). [Import an encrypted pool](../phone/personal-vpn-android.md) from Desktop and connect to your own Trojan/TLS servers. To connect through a certain country, open **Countries** and [tap any country of the list](../phone/personal-vpn-android.md#choose-a-country): the app checks its servers and connects only when sites really see that country. While connected, [**Speed and cleanliness**](../phone/personal-vpn-android.md#check-speed-address-and-leaks) shows the speed, how sites see the address and whether anything goes past the VPN. **More → Free proxies** [finds working HTTP and SOCKS5 proxies](../phone/personal-vpn-android.md#find-free-proxies). To pass the app on, open **More → Share the app**: it shows a code and sends a link to GitHub, and [**GitHub does not open?**](../phone/personal-vpn-android.md#share-the-app) hands over the app itself. [**About the project**](../phone/personal-vpn-android.md#the-project-on-github) shows how to take part and opens the website, the Telegram bot and channel, YouTube, TikTok, Instagram and GitHub; **Share the app** and **Share the VPN** lead iPhone owners to the bot and to a page for an iPhone, and a new version points to the channel. To move your setup to a new phone, use **More → Move to another phone** (see [Move to another phone](../start/phone-android.md#move-to-another-phone)).

To [download for another computer](update-mirrors.md#fetch-for-another-computer), use `--fetch-target` with a separate cache. This does not start installation. [Check what Hiddify Core imports](../phone/device-bundle.md#check-a-hiddify-core-import) before distributing a profile.

For [signed data and core files](../development/asset-catalog.md#mirror-behavior), you can approve a private HTTPS mirror with a public DNS address. Verify its URL and publisher key separately.

For [signed data and core downloads via jsDelivr](../development/asset-catalog.md#use-a-pinned-github-tree-through-jsdelivr), approve a repository and full commit with `--mirror jsdelivr:OWNER/REPO@COMMIT`. The publisher key and catalog digest are still required.

[Signed Desktop downloads](update-mirrors.md#use-a-pinned-github-tree-through-jsdelivr) also support `jsdelivr:OWNER/REPO@COMMIT`. Use the full commit ID. Review the pinned catalog and version before fetching.

For a [Linux AppImage on FAT32](portable.md#fat32-usb-drives-on-linux), use a trusted volume that permits execution and keeps both directories and files private. Use `--quit` and wait for shutdown before ejecting the drive.

On Linux, [check the tray at sign-in](platform-tray.md#x11-sign-in-check). The menu now refreshes as soon as the local interface becomes available.

[Deploy or recover the LXC service](../gateway/proxmox.md#развернуть-одной-командой-с-автозапуском). To see the latest saved queue status, [enable the administrative sidebar panel](../automation/home-assistant.md#snapshot-from-lxc) in Home Assistant Supervisor.

For Windows release builds, the [SignPath route](../development/signing.md#signpath-foundation-for-windows) requires an approved project and separate signing approvals. It does not sign existing downloads.

In Desktop, [review approved mirrors and install Mihomo](../development/asset-catalog.md#install-mihomo-in-desktop) under **Signed data releases**. Review the signed version and hashes before confirming the separate installation. The core stays stopped.

On a supported installed Mac or Windows x64 build, choose [Update to VERSION](../development/update-preflight.md#update-from-a-live-signed-release-notice) on a live signed release notice. Review the download and signature checks. Keep the tab visible to continue to the encrypted backup. Save the passphrase separately. The unsigned 3.1.0, 3.2.0 and 3.3.3 builds cannot complete this procedure.

To [resume a Mihomo download](../development/asset-catalog.md#install-the-mihomo-core-from-signed-mirrors) use `asset-catalog update-core --preview --resume` with a signed catalog and approved mirrors. Confirm installation offline after checking the version and hashes.

Before updating a portable Linux copy, [back up the AppImage and profile](portable.md#recover-a-linux-appimage-after-a-failed-upgrade) and keep the backup ID separately. For [interrupted Proxmox recovery](../gateway/proxmox.md#если-обновление-прервалось), retry with the same candidate hash and recovery ID.

To [recover a lost signed bundle choice](../development/asset-catalog.md#recover-lost-bundle-history), use the original set hash with a new preview. For [gallery updates](../proxies/profile-gallery.md#local-sync), `--keep-local-as` saves your edited profile under a separate name.

On Windows x64, keep both signed ZIPs when you [upgrade a portable copy](portable.md#upgrade-a-signed-windows-kit-and-keep-the-previous-copy). For an installed copy, [confirm the restart](../development/update-preflight.md#what-permits-the-restart) only after setup and verification succeed. The unsigned 3.1.0, 3.2.0 and 3.3.3 downloads cannot use either path.

To [update sources, checks and GeoIP](../development/asset-catalog.md#update-sources-checks-and-geoip-together) from approved mirrors, preview the set and review both selections before applying it. Repeat the preview if interrupted.

On Linux, [upgrade a portable AppImage](portable.md#upgrade-a-linux-appimage-and-keep-the-previous-copy) in a separate private folder. Stop the old copy first and verify both image hashes. Keep the original program and profile for rollback.

Check a [pipx installation in Chrome](../development/python-package.md#test-the-installed-interface-in-chrome) using a local index. On macOS, if a backup restore was interrupted, [review and resume the same restore](../development/update-preflight.md#retry-a-macos-desktop-restore-after-a-forced-exit).

You can [review and resume downloads from approved mirrors](update-mirrors.md#download-in-desktop) in Desktop. Review the publisher key, release and digest first. Installation is separate.

You can [transfer portable settings](portable.md#transfer-settings-between-windows-and-linux) between a Windows kit and a Linux AppImage. The JSON is unencrypted. Use a fresh destination and check the digest.

After an interrupted Windows setup, [verify the saved copy](../development/update-preflight.md#recover-the-previous-windows-app-after-an-interrupted-installation) of the previous app before launching it. When [system proxy recovery](../gateway/system-proxy.md#if-the-session-was-interrupted) finds other changes, keep the journal and review those settings first.

In [version notifications](../development/update-preflight.md#check-the-platform-signature-before-saving-a-download), confirm a download and the operating system signature check together. Opening the installer still needs approval.

To update [signed sources and checks together](../development/asset-catalog.md#update-both-bundles-together), preview the pair and confirm its digest offline.

On Windows, choose [quiet startup and the tray](windows-login.md) together in Help. Desktop uses the selected profile at sign-in. Check [x64 and Arm64 support](portable.md#windows-architecture-and-core-selection) before installing. If the power goes out while you are connected, [your previous proxy comes back at the next sign-in](../start/fix-internet.md#after-a-power-cut). After an interrupted update, [resume the verified restore](../development/update-preflight.md#retry-a-windows-desktop-restore-after-a-forced-exit).

In the signed Mac app, [check a staged release once](update-mirrors.md#check-github-once-on-macos) without enabling daily GitHub checks. Backup and opening the DMG still require confirmation.

[Encrypted workspace transfers](workspace-transfer.md#scope) created on schema 20 can restore collections into a new workspace on schema 21. Keep the original until you compare the restored collections.

[Keep the backup created before schema 21](storage.md#workbench-database-backups). New country data can be [installed or restored in Desktop](../development/asset-catalog.md#install-or-restore-geoip-in-desktop) using the previously trusted key.

[Review the mirror cache in Desktop](update-mirrors.md#check-the-cache-in-desktop) before staging an update. The CLI can [install and restore a signed country database](../development/asset-catalog.md#install-or-update-the-offline-country-database).

After a verified mirror download, [stage the package for Desktop](update-mirrors.md#stage-the-release-for-desktop) with the app closed. Repeat the same command after an interruption. Verify the local package before installation.

After returning to the verified previous version, [recover into a separate private folder](../development/update-preflight.md#restore-a-separate-copy-in-desktop). The active data folder stays in place.

After a confirmed update, [check the installed version and publisher](../development/update-preflight.md#check-the-running-app-after-an-update) at the next launch. If they differ, examine the saved recovery point before taking further action.

On a signed Mac build, [back up and open the DMG](../development/update-preflight.md#open-a-dmg-from-macos-desktop) only after verifying the GitHub catalog in this session. Keep the backup password and confirm opening the disk image after Desktop stops. Installation remains manual.

The [Wayland tray](platform-tray.md#wayland-graphical-acceptance) requires AppIndicator and a panel with StatusNotifier support. If the panel does not confirm registration within 15 seconds, the tray is reported as unavailable. The icon recovers automatically when the panel restarts.

For a computer without internet access, [prepare a local Python index](../development/python-package.md#install-by-name-without-internet-access). Use wheels for that computer’s OS, architecture and Python version to install by name.

In **How it works → Version notifications**, you can [check a local signed catalog](../development/update-preflight.md#signed-catalog-notifications) once a day. After checking a local catalog, choose **Download and verify**. Confirm the version, size and filename. Origin checks require a configured GitHub CLI (`gh`). Workbench saves the installer in `updates/`. Installation is a separate step. In a signed Mac build, choose [Verify macOS signature](../development/update-preflight.md#verify-a-macos-disk-image) for a DMG. macOS may contact Apple.

Alternatively, [check GitHub Releases daily](../development/update-preflight.md#daily-github-checks) for a signed catalog. The two sources are mutually exclusive. Provide the trusted public key first. After an attempt, including a failed one, the next check waits 24 hours. An installer requires your separate approval.

In an installed, signed Windows build, check [Authenticode](../development/update-preflight.md#verify-a-windows-installer), then [prepare the update](../development/update-preflight.md#open-setup-from-windows-desktop). Close other writers and keep your recovery passphrase. Desktop stops, checks the encrypted backup and asks separately before opening setup. Portable builds are excluded. [Downloading from a mirror](update-mirrors.md#fetch-and-check-a-release) by CLI only saves files.

For an offline Windows x64 computer, a maintainer can [prepare a ZIP with embedded Python](../development/windows-embedded.md). For an antivirus warning, stop and [check the download](download-warnings.md). Keep your security software enabled.

To [check the restored personal vault](workspace-transfer.md#check-the-restored-personal-vault), add `--check-vault` to `python -m proxy_workbench.workspace_transfer verify`. Keep Desktop closed. Enter the archive and vault passphrases separately in the terminal. Check for `vault_verified: true` before relying on the copy.

To [verify a restored transfer](workspace-transfer.md#verify-a-restored-workspace) before opening it, run `python -m proxy_workbench.workspace_transfer verify` with the bundle, target and expected digest. Keep the original until the transferred records and sealed vault match.

To [copy a workspace](storage.md#copy-a-workspace-in-desktop), choose an empty destination in **How it works → Move the data folder**. Check the staged TXT count, then review the backup path and SHA-256 after copying. Desktop stays on the original folder. Keep personal vaults separately. VPN links, own servers and saved proxies are not in this copy: for a move, [copy the whole folder yourself](storage.md#move-to-another-computer).

For releases 3.2.0 and 3.1.0, [check the identity of each attachment](../development/signing.md#detect-a-replaced-release-attachment) with `verify-release inventory`. Choose saved GitHub metadata or one public request. Add `--all DIR` to check the downloaded bytes too. This does not verify a build attestation.

For [one signed update on several computers](update-mirrors.md#fetch-for-several-computers-in-one-pass), repeat `--fetch-target` in `update-preflight --fetch-version`. Choose two or three distinct platforms and a separate cache. If interrupted, repeat the same command. Each recipient stages just the local installer.

To [require proof of a mirrored build before staging](update-mirrors.md#require-offline-build-origin-before-staging), add `--proof FILE --proof-sha256 HASH --commit COMMIT` to `update-preflight --stage-version VERSION`. Use independently reviewed values. Check the platform signature separately.

For a large workspace, leave the [update receipt and inventory](../development/update-preflight.md#check-the-running-app-after-an-update) together until Desktop finishes its background check. Previously issued receipts still work.

If an update stops, [compare private data](../development/update-preflight.md#check-what-happened-to-private-data) with the verified backup before restoring. In `user_data` check for changed or missing original records. An `unknown` result leaves the counts unconfirmed.

When [several processes open a profile](storage.md#workbench-database-backups) at once, one creates or upgrades the database. Other launches wait up to 60 seconds. If the wait times out, let the first process finish and try again. Keep the backup after an interruption.

After an interrupted update, use [`update-preflight --compare-recovery`](../development/update-preflight.md#check-saved-schedules) to compare saved schedules. Read `schedules.status` for changed settings and `runtime_changed` for changes in execution times and counters.

In **How it works → Local database backups**, choose [Verify and compare](storage.md#compare-backups-after-an-accidental-deletion). Select the copy with the expected private lists, entries, profiles and schedules. Preview the restore to a new folder. Your original database stays active.

If you lost the completion message, [verify the existing restore](storage.md#verify-an-existing-restore) in Desktop or use `backup verify-restore`. Check the source and rebuilt checksums separately. A database rebuilt by SQLite can hold the same records in different bytes.

If an accidental deletion reached the latest backup, [compare saved counts](storage.md#compare-backups-after-an-accidental-deletion) with `backup verify --all --counts`. For a new recovery folder, select the backup by file SHA-256. Confirm the restore with the separate plan digest from the preview.

Before updating a closed profile, [preview database changes](doctor.md#plan-an-upgrade-of-a-stopped-database) with `doctor --migration-plan --data ./work`. Add `--rehearse-in ./private` to try the upgrade on a temporary unencrypted copy. Use an existing private directory outside the profile.

In **How it works → Version notifications**, [check downloads offline](../development/signing.md#check-downloads-offline-in-desktop). Select release 3.2.0 or 3.1.0, then choose your files. For all attachments, select **Entire release**. Matching SHA-256 values do not verify the publisher or the build origin.

After updating this checkout, [regenerate shell completions](../automation/completion.md) for the new `doctor`, `watch-jobs`, `vpn-compat` and `vpn-policy` options. Generate a fresh [offline gallery](../proxies/profile-gallery.md#создать-отдельный-репозиторий-сообщества) to include the SQLite startup module.

After updating the source, [check the launcher](guide.md#start-from-source-after-an-update) with `./Start.command --version` on Mac, `./run.sh --version` on Linux or `Start.bat --version` on Windows. The launcher checks imports and versions locally before deciding whether pip is needed. A normal first start may [upgrade the database](storage.md#workbench-database-backups). Keep a backup.

To [stop Desktop](guide.md#stop-a-running-desktop-on-macos-and-linux) on macOS or Linux, use `./run.sh --quit` with the same data folder. A normal `SIGTERM` also requests cleanup during an active session. Wait for the process to exit before reopening that profile.

To [verify a private build](../development/asset-catalog.md#verify-the-publishers-in-a-desktop-build), run `asset-catalog publishers` with `--expect-assets` and `--expect-desktop`. Use the two fingerprints obtained independently from the publisher. A missing pin fails the check.

If a restore finished without a reply, check the closed [Windows folder](portable.md#check-a-restored-windows-folder-before-first-launch) or [Linux AppImage and profile](portable.md#check-a-restored-appimage-before-first-launch) against your saved backup ID and release data before the first launch.

For a signed Windows x64 portable kit, use [a separate trusted CLI](../development/windows-kit-recovery.md). Run `proxy-workbench-cli.exe portable-kit --help` first. The kit commands need the original ZIP, trusted publisher details and Windows signing tools. They run before opening a profile.

Use a [trusted AppImage for backup and recovery](portable.md#manage-a-linux-appimage-without-a-python-installation) with `appimage backup`, `upgrade`, `restore` and `verify-restored`. Keep a separate trusted executable, the original SHA-256 and the backup ID. The packaged commands need no system Python.

On Linux, [prepare a private portable build](portable.md#build-a-private-linux-copy-with-two-publisher-keys) with the same two public keys. Verify the fingerprints with the launcher you will use.

You can now [choose up to five mirrors](../development/asset-catalog.md#use-a-direct-github-tree) for a signed download. Use `github:OWNER/REPO@COMMIT` for direct delivery or `jsdelivr:OWNER/REPO@COMMIT` for the CDN. Review the full commit ID and the order before confirming.

For a signed download through an [existing personal VPN](../development/asset-catalog.md#require-an-existing-personal-tunnel-for-the-last-mirror), set the only mirror to `tun+https://HOST/PATH`. To allow ordinary requests first, list those mirrors before the tunnel. If the route cannot be confirmed, check your VPN before retrying.

When a [signed data download](../development/asset-catalog.md#resume-an-interrupted-pair-download) stops, keep the same approved mirror, release and cache to resume an interrupted object. Changing mirrors restarts that file.

After cancelling a [download from several mirrors](../development/asset-catalog.md#prepare-updates-in-desktop), keep the caches. Review the mirror order again and confirm that the publisher and release match. Workbench verifies saved bytes before resuming the installer and Mihomo downloads. Installation needs separate approval.

If the [first launch after an update](../development/update-preflight.md#first-launch-after-an-interrupted-installation) stops, keep the installation folder and [compare the data with your encrypted backup](../development/update-preflight.md#compare-data-after-an-interrupted-update). A [partially installed Windows portable kit](portable.md#after-an-interrupted-windows-install) stays closed until recovery. The [12-file checklist](../development/signing.md#release-320) also covers the checksum file for 3.2.0.

</details>

<a id="open"></a>

## Open blocked sites

1. Choose **Internet** on the left and press **Connect**.
2. The first time, answer about free servers: **Got it, connect** or **Only without other people’s servers**.
3. Wait for **You are connected** or **On, without a server** and open the site. Press **Disconnect** when you finish.

[The same with every step explained](../start/connect.md) · [Not sure where to begin?](../start/choose.md)

Does a bank or a shop refuse VPN? Press **Pause** and choose 5, 15 or 60 minutes: sites see your address, and then the VPN [comes back by itself](../start/connect.md#pause). The [icon next to the clock](../start/connect.md#clock-icon) shows the VPN without an open page: it has the pause, the country and the previous server. On Windows and Linux the app offers it after you connect.

You have closed the program, and the tab is still there? It says so and [comes back by itself](everyday-help.md#closed) when you open Proxy Workbench again. You do not remember what you have switched? Open **All ways and settings → What you have changed** ([guide](everyday-help.md#changed)) and go back to the usual settings.

In Internet, choose **Simple view** for one large button, safety messages and the link **All ways and settings**. **Full view** brings the other controls back.

From version 4.8.0 the app also remembers, for each network apart and only on your device, which hosting companies pass there, and asks their servers earlier. [How it works](../vpn/server-lists.md#hosting)

The app tries the ways in this order: your own servers, public servers if you allowed them, a way without a server, Cloudflare WARP if you accepted its terms, checked free proxies, the saved reserve and Tor. It connects only through one that opens your sites. When a way stops working, it moves to the next one.

> Free servers belong to strangers. The owner sees which sites you open. Do not type passwords or open your bank through them. With a free proxy or without a server, your internet provider still sees which sites you open.

See the [public report](https://proxyworkbench.com/report.html) for the number of working servers and proxies dropped for site forgery. [How the checks work](../vpn/server-lists.md#report). You can also test your browser on [Is VPN on?](https://proxyworkbench.com/vpn-check.html) (including Check deeper for DNS leaks and WebRTC in EN and RU without installing the app) and see voluntary operator reports on [What works by operator](https://proxyworkbench.com/networks.html). The same page shows what the app opens behind six filters of our laboratory.

| You want | Where |
| --- | --- |
| Another country | **Country**. At the start it is **The fastest one** |
| How the server country was found | The server list shows the source and check time. The country in a name can differ from [what sites see](../start/check-connection.md). |
| Add a server from a picture | **Add a server → Read a server QR code**. In a supported browser, select, paste or drop an image, or allow camera access. [Adding a link](../start/i-have-a-key.md) |
| Test streaming | Open **Speed and cleanliness** and choose Check video. Open Details to see the speed and longest pause [through your current server](../vpn/network-modes.md). |
| Test a VPN you already use | Open **Speed and cleanliness**, choose Check any VPN and confirm the requests. [Understanding addresses, DNS and certificates](../vpn/trust-and-checks.md) |
| Every program, not only the browser | **All ways and settings → Entire computer**, also before you connect. The first page says what goes through the VPN now. [Guide](../start/whole-computer.md) |
| The VPN for every program without a password each time | After the first use: **All ways and settings → Do not ask any more → Allow**. Back: **No more questions → Ask me every time again**. [Guide](../start/whole-computer.md#connect-without-a-question-each-time) |
| Only the browser, nothing installed | The browser extension with one button: single site or tab, quick site groups, SwitchyOmega rule import and a check of what sites can see. [Guide](../start/extension.md) |
| Fix internet after another VPN | The **Fix internet after a VPN** card (or `diagnose vpn-error CODE` for Windows errors): inspection, reversible fixes, WSL 2 and Docker. [Guide](../start/fix-internet.md) |
| Only some sites, or all except the bank | **All ways and settings → Choose which sites go through the connection** |
| Only some programs through the VPN (Windows and Linux) | **All ways and settings → Choose which sites go through the connection → Programs → Only these programs through the VPN**. Needs **Whole computer, every program (VPN)** (`unblock up --device --only-app PATH`). [Guide](../start/whole-computer.md#only-some-programs) |
| Sites in the browser wait when the VPN breaks | **All ways and settings → Choose which sites go through the connection**, then **Stay offline if the connection drops** and **Save**. Programs that ignore the VPN need **Entire computer** too |
| Sites that must open | **All ways and settings → Set which sites must open**. Up to eight. The app begins with the servers that have opened them lately |
| Your address always hidden | **All ways and settings → Choose which sites go through the connection**, then **Always hide my address** and **Save** |
| The connection back after a restart | **All ways and settings → Choose which sites go through the connection**, then **Connect when the computer starts**. With **Entire computer** on, press **Connect** yourself or allow **Do not ask any more** |
| The VPN by itself in a café or a hotel | **All ways and settings → Choose which sites go through the connection → Unfamiliar networks**. Mark your own networks there. [Guide](../vpn/internet-connection.md#turn-the-vpn-on-in-unfamiliar-networks) |
| Your own proxy | **I have my own proxy**: paste the line from the seller and press **Check and connect**. [Guide](../start/own-proxy.md) |
| WireGuard `.conf` or OpenVPN `.ovpn` file | **I have a .conf or .ovpn file**: choose or drop the file, review the country and server address without keys, type the name and the password if the VPN asks for them, and press **Connect**. Guides: [WireGuard](../start/wireguard-linux-window.md), [OpenVPN](../start/i-have-a-key.md#openvpn) |
| Server links by a click | Off at first. **All ways and settings → Open server links in this app**: a click on `vless://`, `ss://` or `tt://` then opens the program, which shows the server and asks. [Guide](../start/i-have-a-key.md#links) |
| ChatGPT and other AI services | **All ways and settings → For AI services: ChatGPT, Claude, Gemini**. [Guide](../start/ai-services.md) |
| The reason why a site does not open | **All ways and settings → Find out why a site does not open**. [Guide](../start/site-does-not-open.md) |
| Check the computer and the network with one press (v4.8.0) | **Internet → All ways and settings → Is everything all right?**, **Not yet** or **How it works**. The sign-in to hotel Wi-Fi, the check of a break and the programs past the VPN are there as well. [Guide](../start/it-does-not-work.md#health) |
| A site refuses the server or is slow | **Internet → All ways and settings → What opens and what is wrong with a site**. It shows which sites open now and who is to blame: the site, the server or your internet. From there you can find another server for the site or pin one to it. [More](../vpn/site-fit.md) |
| Telegram | **All ways and settings → Free ways: without a server, Telegram → Telegram**. After each start of the app, turn it on again. [Guide](../start/telegram.md) |

<a id="phone-settings"></a>

### On a phone

- **Android** has its own app, Workbench VPN, with the same button. You can also [install it from a computer by USB cable](../start/phone-android.md#by-cable) under **All ways and settings → Connect a phone, a TV, a console or a router → Android phone → Install on the phone by cable**. It shares the VPN with [a TV, a console, a computer or another phone](../start/tv-console-router.md): another phone scans a QR code, the others take an address and a port. With your yes it lets [Android Auto, messages, Wi-Fi calls and payments](../phone/phone-extras.md#android-auto-messages-and-wi-fi-calls) go past the VPN, because they often break in one. It turns the VPN on by itself in a strange Wi-Fi, hides behind another sign and moves to a new phone. During network or server changes the previous tunnel stays up until the new one is ready, and after sleep an overdue check runs right away and retries gently on a slow network while traffic stays blocked. [Networks and messages](../phone/phone-networks.md) · [Guide](../start/phone-android.md)
- On Android you can [share a site that does not open](../start/phone-android.md#share-a-site) with the app from any browser, [leave countries out](../start/phone-android.md#leave-countries-out), go back to the previous server for two minutes after a change, and see [what happened](../start/phone-android.md#what-happened) and [the traffic of every day](../start/phone-android.md#traffic).
- On Android, when a connection fails, the large button performs the action that actually fixes the cause (such as **Settings**, **Choose another network** or **Delete and start again**), and choosing **AI** under **What for** first asks which services you need. Open **More → Phone → Phone settings**. Choose Simple view, remember a server per network or save mobile data so automatic app and server list updates wait for Wi-Fi. [Android permissions](../start/android-permissions.md)
- Under On the road, review the listed map and music apps before allowing them to bypass the VPN and see your address. Stronger protection takes priority.
- To use Tasker, approve the VPN on Android, allow control in Phone settings and copy the code into Tasker before leaving the screen. Tasker cannot disconnect the VPN while stronger protection is active.
- When [sharing from a phone](../start/share-from-phone.md), the app tries to restore sharing after an interruption. Approve guests again if the hotspot address changes.
- We have no app of our own in the App Store. Open [setup](https://proxyworkbench.com/iphone.html) in Safari, install the free sing-box app and choose a country or keep **All countries**. Tap **Add to sing-box**, then in the app **Import** and **Create**. The first time, tap **Install Network Extension**, then **Allow**, and enter your iPhone passcode. Select the profile and tap ▶︎. The same place has the button that disconnects. Other people run the servers and may see which sites you visit. We are not responsible for their servers.
- On the desktop app, **Phone and other devices → iPhone and Apple TV** shows **sing-box**, **Built-in VPN** and **Home Wi-Fi** first, and folds the older computer-based cards under **Other ways using this computer**. The regular global profile chooses from up to 48 servers. For separate site groups, choose the [profile with controls](../start/iphone-auto-switch.md) before importing. Sites you send directly see your IP. Switch back to the regular profile to undo this. The [Home Screen icon](../start/iphone-home-screen.md) opens setup or runs your shortcut. If sites stop loading, update the list on the page and refresh the profile in the app. Check the VPN and try another country.
- Without the App Store, use Safari to install the [unsigned VPN Gate profile](../start/iphone-built-in-vpn.md). Choose and refresh servers manually. Remove the profile in Settings to remove its connections. For [your own IKEv2 server](../start/iphone-own-server.md), preview the installation first. You can transfer a profile from a computer by QR code and revoke access for one device.
- In a [bot chat](../start/iphone-telegram.md) that supports the public list, send `/start`. Choose a country and open the link or show a QR code to another phone. You can also write a question in your own words (or search on the [guides page](https://proxyworkbench.com/guides.html)) to get matching guides or the help steps; a private photo or voice message gets a reply that the bot only reads text for now. Private bots require a one-time invitation. Send `/stop` to stop receiving keys. Only the owner can revoke a key already received. For Telegram alone, [open a proxy](../start/free-telegram-proxy.md), confirm it in Telegram and try the next address if needed. Turn it off in Telegram’s proxy settings.
- **Consoles and TVs via Docker (wired Linux):** [VPN for the whole home: console, TV, iPhone](../start/home-gateway.md) runs one container (`compose.gateway.yml`, `PW_VPN_MODE=gateway`) on an always-on Linux computer connected to the router by cable. Devices set only IP, Gateway and DNS (turn off IPv6 on the router or device if your router hands it out). The page on the container address shows a “VPN is working” card with a TV checkmark and three steps and tells each device whether it goes through the VPN. [Rules for single devices](../start/home-gateway.md#different-rules-for-different-devices): the TV goes on when the VPN drops, kids mode, fewer ads. For your own server, you can prepare [offline router files](../start/home-router.md) or build a [local Home Assistant app](../start/home-assistant-vpn.md). [Docker reference](../automation/docker.md#home-gateway).

### With other people

Under **All ways and settings → With other people**, there are two ways to help others get online:

- **Share internet with someone close.** Gives access through your computer for a limited time. [Guide](../start/help-relatives.md). The button is also inside **Share the app** and **Family and friends**.
- **Help people you do not know.** Runs `snowflake-proxy` to help the Tor network with daily traffic and hour limits. It stays off until you turn it on. If the program is missing, the section shows **Open the Snowflake site**. [Guide](../start/help-others-connect.md).

[Pass the app on](../start/without-internet.md) without internet: **All ways and settings → Share the app → GitHub does not open? → Give it without internet**. Somebody has given you a file? Drop it on the page **Internet**: the app says whether a `.pwpack` file is from the developers, how fresh its servers are and for which systems it is. It opens [a travel kit](../start/before-a-trip.md#open-the-kit-on-another-device) and a `.pwopen` file there as well.

[Travel kit before a trip](../start/before-a-trip.md): **Tools → Travel kit** (or `proxy-workbench unblock tripkit`). Choose a country, format (folder or ZIP), optional installers and iPhone profiles: the app shows the size before downloading, checks signatures and checksums, and includes a memo in your language.

Give each person in a [small team](../start/small-team.md) a separate invitation. See the guides for [teachers and librarians](../start/teachers-and-libraries.md) and [journalists](../start/for-journalists.md).

<a id="site-rules"></a>

### More ways and settings

Open **All ways and settings** for these.

- In [site rules](../start/whole-computer.md), open **Ready-made site rules**. Review which sites will see your address and confirm any direct access. Rules include subdomains. Your own rules take priority and stay in place when you clear all sets.
- In a site rule, choose a country or clear the field to restore the usual route. If no suitable server is available, the app will not open the site directly or through another country. [Open a site from a country](../vpn/site-country.md)
- You can choose up to four countries for up to 20 sites. If you also pin a server for that site, both rules must select the same exit or the site will not open. Tor and stronger protection still take priority.
- Under **Which sites go through the connection → More settings**, select a [network mode](../vpn/network-modes.md) and reconnect. Weak connection reduces background checks, Strict network looks for servers on ports 443 and 80, and Two paths compares two servers for required sites.
- All three modes start off. If the app suggests a change, you can decline and it will remember your choice.
- From version 4.7.0 the app can compare the direct way and the VPN when you first open a site and remember the better one for 6 hours. It starts off, and what you send goes out once. [The better way for each new site](../vpn/network-modes.md#the-better-way-for-each-new-site)
- **Encrypted DNS.** Under **Protect site addresses (encrypted DNS)**. Asks for the addresses of sites over a protected channel. It works for the whole computer and needs administrator rights. **Put the previous settings back** undoes it.
- **Change IP address.** Under **Get another IP address**. Takes another server, calls the link of your mobile proxy, reconnects your own modem or phone, or asks the provider of your cloud server for a new address. The provider may charge you for that.

### For experienced people

You do not need any of this to begin. Most of it is under **All ways and settings → For experienced people**.

- **Your own server.** The field of **I have my own proxy** takes links such as `vless://…` too. [Connect it](../start/i-have-a-key.md) · [Set up a new one](../start/own-server.md)
- **Internet from somebody close.** Paste an invitation under **Internet from somebody close**. To share your own internet, use **With other people → Share internet with someone close** ([guide](../start/help-relatives.md)).
- **Exit through your home while travelling.** Your phone or laptop goes online through your home computer. The app checks whether your home can be reached from outside, opens a port after you agree and gives each device a QR code. If no port can be opened, your home and your device find each other [through a meeting point](../start/home-exit.md#meeting), and a new address of the home needs no new code. [How to do it](../start/home-exit.md)
- **Only a few sites open here.** Under **Find out why a site does not open**. The reserve and your own entry server. The reserve is tried in every network with limits. The check knows the approved sites of three countries, the entry server works so far in one country only. [Guide](../start/allowed-sites-only.md)
- **Tor.** The app downloads Tor itself: press **Download Tor**. If you have a Tor of your own, it is used first. Where Tor is blocked, open **Tor is blocked here too** and get bridges.
- **Cloudflare WARP.** Free after you accept the terms of Cloudflare. Networks that block VPNs often block it too.
- **Psiphon.** Under **Free ways: without a server, Telegram**. A free network that helps people get past blocks. The app does not include it: you need the console client of Psiphon and its settings file.
- **Tunnels for strictly closed networks.** Two slow ways: a tunnel through name lookups (DNS), which needs a server, a domain and the program `dnstt`, and a server for calls (TURN).
- **Help people you do not know** (the group **With other people**). Your computer becomes a small bridge to Tor (off until you turn it on; requires `snowflake-proxy`; encrypted traffic you cannot read).
- **Tell what works with my operator.** The app writes a short text without addresses, names or links. Read it, then decide whether to post it. Nothing is sent by itself. Accepted public reports appear on [What works by operator](https://proxyworkbench.com/networks.html).

In a terminal, all of this is under `proxy-workbench unblock --help`, for example `proxy-workbench unblock up --auto`. Guides: [terminal control](../start/terminal-control.md), [all of Linux](../start/linux-whole-system.md), and [WireGuard on Linux with a window](../start/wireguard-linux-window.md).

If something fails, open **How it works → Three questions, one step**: choose the device, the words that you see and the network. The answer is one step, with a button that opens the right place. **Every message of the app** finds a message by its words, also without internet. The same questions are on the page [It does not work](../start/it-does-not-work.md), and the messages of the computer and of the Android app are in [Every message of the app](../start/messages.md). The Android app has the same questions, also on a TV and without internet: **More → Help → Help in three questions** ([how it works on a TV](../start/android-tv.md#help)). To see whether free servers answered the latest GitHub robot checks, open [Is it working now?](https://proxyworkbench.com/status.html) or send `/status` to the Telegram bot.

### Check your connection

On the [browser check page](https://proxyworkbench.com/vpn-check.html), compare the country and address before and after connecting if you are willing to show the test services your regular address. **Run deeper check** tests DNS and WebRTC separately. The [desktop check](../start/check-connection.md) also explains the source of the country. Results describe that moment only. The [network map](https://proxyworkbench.com/networks.html) shows aggregate data.

Under **Internet**, [choose encrypted DNS for the VPN](../vpn/protected-dns.md). A check without the VPN reveals your IP to the service. Restore defaults and reconnect to undo. System DNS has a separate switch. If the network interferes, [test connection methods](../vpn/network-modes.md). Direct tests may reveal your address. Use a method once or forget it.

[Game mode](../vpn/game-mode.md) holds the current server. Check UDP, NAT, delay and loss. Direct comparison and the Minecraft exception each require consent. In the same block you can give a friend an invitation to Minecraft Java or Bedrock as a WireGuard link and QR code. Close the other ports in the firewall. Turn the mode off for normal server selection. The command `proxy-workbench unblock calls all` checks calls without placing one. [Video and a server for one site](../vpn/site-fit.md) are in the window **What opens and what is wrong with a site**. The line [**What for**](../vpn/test-call.md) under the country picks a server for video, calls, games or AI. A trial call under **Speed and cleanliness** tells in ten seconds whether a voice gets through. During a slow download the app offers a faster server.

### Your servers and access

For backup ways in, choose [three entrances on one server](../start/own-server.md) and review the plan before installing. When replacing keys, try the new entrances before choosing `finish` or `rollback`. Updates are optional. [Check the key’s encryption](../vpn/encryption.md) before connecting. [The key lock](all-tools.md) uses system storage to encrypt saved data only if you opt in.

When you give a key to an application on a phone, the window says which version of it has opened a page with such a key in our own check. [What was checked](../phone/device-bundle.md#applications)

A [third exit](../vpn/double-protection.md) after two servers affects only apps using its separate local TCP port. Remove the port from the app’s settings to undo. For one [subscription](../vpn/vpn-subscription.md#subscription-device), you can allow, replace or forget a random device ID.

Under [Family and friends](../start/family.md), review a link before adding it, set guest expiry or ask for help without sharing keys. If the address of the shared server changes, one message is enough for everyone. Guest limits can be opened on a phone. Exchanges between a computer and a phone go directly over local Wi-Fi and only with permission. A [Linux team](../start/small-team.md) supports up to ten people and three devices each. Revoke linked permissions together. Work-account sign-in is configured separately for the API.

### At home and away

For a [smart home](../vpn/nearby-devices.md), check whether your TV, camera and printer respond. Discovery runs locally outside the VPN. Allow access for this connection or close it. The [home gateway](../start/home-gateway.md) covers selected devices, a DNS-only setup for TVs and an optional night counter. On Mac and Windows the card **Any TV or console through this computer** shows four numbers, and [the device goes through the VPN of the computer](../start/tv-through-computer.md), games and voice included. To undo, press **Put everything back** and restore automatic network settings on the device.

Install on [Android TV, Google TV or Fire TV](../start/android-tv.md) from a computer after confirming on the TV. Then disable debugging. There you can [paste your own server on a phone](../start/android-tv.md#allow-installation-and-connect-with-the-remote) instead of typing it with the remote. No computer? A phone with Workbench VPN [fetches the right file for a TV box and hands it over](../start/android-tv.md#from-a-phone) in your Wi-Fi. Sharing with a [console](../start/xbox.md) on Windows 11 24H2 or newer requires whole-computer VPN and drop protection. Stop sharing with the restore button. [OpenWrt](../start/openwrt-vpn.md) has a separate LuCI package.

**Internet → All ways and settings → Home computer from another city** opens one port of your computer to one person by an invitation: [the screen, files](../start/home-pc-remote.md) or [a game of Minecraft](../start/minecraft-with-friend.md). The other computer needs Proxy Workbench too and opens the message under **I have an invitation**. The app opens the port on the router, closes it at the hour you choose and shows who is connected. Everything else stays closed. Your home has to be reachable from outside, and the guest sees its address. In the terminal it is `unblock door`. The `peers` command and **Another way: WireGuard files** on the same page prepare WireGuard profiles for those who use it already, also for a [home exit](../start/home-exit.md). Apply them on both sides yourself and allow only the chosen ports in the firewall: WireGuard itself does not limit them. Turn the tunnel off after a revocation and when the time has run out.

[Mac installation](../start/mac.md) includes an archive check, the steps for each macOS version and [the questions that a Mac may ask](../start/mac.md#what-the-mac-may-ask). A click on the app in the Dock brings a closed page back. For offline transfers, [open the .pwpack file in the window](../start/without-internet.md#one-file-for-four-systems): it is checked before anything is taken from it. A fallback source and server tests need permission. After sleep, [check the connection](../vpn/internet-connection.md). You can turn off [app updates](auto-update.md).

<a id="check"></a>

## First check

From 4.0.0 on, the desktop app opens in a simple view. At the first start it asks what you want: **Open blocked sites** or **Find proxies**, and notes that both stay in the menu and the start page can be changed at the bottom of the window. Empty states and error messages show one clear button for what to do next.

- **Open blocked sites** is one button that looks for a way through your network. If there is none, leave the app open and join another network: it searches again by itself. When a network wants a sign-in or a payment first, the app says so. Where everything quick is closed, it can also use [Tor and Cloudflare WARP](../vpn/tor-and-warp.md), each after your yes. [Who sees your address meanwhile](../privacy.md#open-internet). The country is chosen below the button. It shows every country of the free lists, and a server is checked in the very one you choose. [How to choose a country](../vpn/vpn-countries.md).
- **Check** has a field for the site, a country (both optional), a count selector (**20**, **50**, **100**), and one button, **Find**. While it works, the button becomes **Stop** and the card counts the working proxies.
- **Proxies** lists what was found. The **Save the file** button opens **Filters and export**, where the export status appears directly inside the dialog. The button at the end of a row copies the address. Click the row for the country, speed, whether it hides your address, the sites it works for and the time of the last check.
- **Speed and cleanliness** is a button on the page **Internet**, and **Check speed and cleanliness** stands above the list of proxies. The app measures the speed, looks the address up in black lists and checks whether you can be seen. [How to read the answer](../vpn/speed-and-cleanliness.md). A good result can be shown to others as a picture: [what it tells](../vpn/speed-and-cleanliness.md#share-the-result).
- **Gateway** has one switch and one address for your apps. **Sources** switches lists on and off by group.
- **Tools** shows everything the app can do, by what you want: check, connect, find, automate. Type a word or press a tile, and it [leads to the right place and back](all-tools.md).
- In full view, **Internet** shows the connection button, country selector, **Speed and cleanliness**, **I have my own proxy** and **I have a .conf or .ovpn file**. AI services, the phone and other devices, **Entire computer** and a site that does not open are behind the link **All ways and settings**.
- Everything else is one step away under **More settings**, on a proxy under **More details**, and in **Find a tool**. **Advanced mode** at the top shows all controls at once. On a phone it is **Settings → Interface** behind the gear.

![The page Proxies: each address with how fast it answers, its kind and its country](../assets/screenshots/open/proxies.webp)

**Scan → Service catalog** has ready checks for **WhatsApp** and **LinkedIn**. An opened page does not prove that calls work. If the network answers even for addresses that do not exist, the program leaves the quick check out this time and says what may help. [Service checks and such a network](../proxies/check-services.md#a-network-that-answers-for-every-address).

In **Proxies → [One page from many countries](../proxies/page-from-countries.md)**, above the list, paste a public link and press **Compare**. Choose **Watch this page** to get updates about prices and availability while the app runs.

The tools stand in groups with a name. In **Proxies** these are **Find in the list**, **Filters**, **Save or use the list** and **Reports and comparisons**. In **Gateway**: **Connect an app**, **Change of address and ports**, **What goes through the gateway** and **For administrators and developers**. In **Sources**: **Lists of addresses**, **Your proxies and providers**, **Catalogue of public lists** and **Databases and further tools**.

If the gateway is on but there are no working proxies now, its page says so and offers **Find working proxies**. The switch **All public lists** in Sources is saved at once.

From here on the manual uses the names of the advanced mode: **Scan** for **Check**, **Results** for **Proxies** and **Rotating Gateway** for **Gateway**. An app that has worked before opens in that mode by itself.

1. Use a list you control. In **Sources** add an address without a password. For accounts with credentials use [**My proxies**](../proxies/personal.md) on the same page.
2. In **Scan** choose an HTTPS page you have permission to check. Pick the expected status. If the page can return an error with HTTP 200, also require a short piece of text that appears only on a successful response.
3. Start the check. Open **Results → Fresh** and expand one response. Confirm that the service responded as expected. A successful connection alone is insufficient.
4. Copy a match or export it. Free proxies often die within minutes: search again right before you need them. If the list is short, review failures and the country filter before adding more work.

For proxies in the public collection (including a list pasted under **Sources**) that pass an HTTPS target, the program also checks the TLS certificates of two randomly chosen sites from Wikipedia, Mozilla, GitHub and Steam (handshake only, no page is opened) and drops those that show a false certificate. In the CLI, a separate saved collection is not checked by default unless `--check-certificates` is passed. In **Scan** in the web interface, **Check certificates of other sites** applies to the chosen collection (on by default; turn it off for paid lists) and drops forging proxies there too. In **My proxies** the check runs only when you tick **Also see whether the proxy forges websites**. There and in the `test` command a forging proxy stays in the list with a warning, because a company filter may be in place. Turn the check off in **Scan** settings or with `--no-check-certificates`.

For a local, credential-free list in the CLI, replace the filename and URL with your own. The command creates a separate data folder.

```sh
proxy-workbench run --no-sources --input ./my-proxies.txt --url https://example.org/health --data ./my-run
```

In version 4.0.0 and newer, `--service` replaces `--url` with a ready check of an AI service: `run --service chatgpt --service claude`, or `--service ai` for all nine. A page “not available in your country” does not pass. To connect through such an exit, read [AI services](../start/ai-services.md).

You can check your own proxy list with one command for alive addresses, country, speed and site forgery using [proxy-checker](../proxies/proxy-checker.md). For careful fetching, [polite collection](../proxies/polite-collection.md) honors `robots.txt` and `Retry-After`, and [source discovery](../proxies/source-discovery.md) evaluates new open lists as disabled proposals.

<details markdown="1">
<summary>Search, private lists and diagnostics</summary>

For saved CLI searches, add [`--pause-on-interruption`](../proxies/quick-find.md#пауза-при-сбое-связи-в-cli) when creating a `quick-find --plan` for up to 500 personal entries. Continue with `quick-find --data DIR --resume FILE --json`. You cannot change the approved queue, skip a rate limit or enable protection during recovery.

In **Explain HTTPS queue**, open [Same paths after a pause](../vpn/target-health.md#compare-the-same-path-after-a-pause) and expand a service to compare earlier failures and later observations for each original entry. A missing interval limits the comparison.

After an interrupted private check, [compare each service and queue entry](../vpn/target-health.md#compare-the-same-path-after-a-pause) with `service-evidence --digest --job-id ID`. The offline report separates confirmed recoveries, repeated failures and missing follow-up measurements.

For a [saved search](../vpn/target-health.md#explain-a-saved-https-queue), select the original queue or a specific continuation under **Jobs and their progress**. The report separates new attempts from results reused for the goal. The CLI accepts the same job ID with `service-evidence --digest --job-id ID`.

To [explain an HTTPS queue](../vpn/target-health.md#explain-a-saved-https-queue) in Desktop, open **Pools & Schedules → Jobs and their progress** and choose **Explain HTTPS queue** on the job. The summary uses stored evidence only. Select the job again to update the report.

When you refresh the [source catalog](guide.md#review-a-service-before-checking-it), reopening **Sources** in the same tab checks the status without requesting another download. Keep Desktop open until the result appears.

In [Service catalog](guide.md#review-a-service-before-checking-it), open **Service** to check the exact request and pass conditions without sending it. Select several entries to compare requests per pass, the largest byte limit and combined weight.

Use `service-evidence --digest --job-id ID` to [tell a recurring failure from a different one](../vpn/target-health.md#did-the-same-failure-return). Read `services[].history.recurrence` to see which paths failed again after a successful check of the whole service.

For [a timeout on just one service](../vpn/target-health.md#compare-private-checks-of-the-same-paths), read each service’s pass count separately. A row counts toward `queue.confirmed` only after all services passed.

In **Explain HTTPS queue**, open [Failures after recovery](../vpn/target-health.md#did-the-same-failure-return) for a private job. Compare the affected services and queue positions. Refresh to read saved results again without starting another check.

To [compare private HTTPS checks](../vpn/target-health.md#compare-private-checks-of-the-same-paths), open **Explain HTTPS queue**. Look for repeated failures on the same path or service and later recovery. The comparison uses saved results only. A gap in coverage can prevent a conclusion.

For a private HTTPS timeout, compare `path_stage` with `direct_stage` in **Explain HTTPS queue** or `service-evidence`. [The direct check](../vpn/target-health.md#compare-one-private-service-directly) can distinguish DNS, TCP, TLS, sending a request and waiting for headers. The stage can be unknown in an earlier record. Two matching stages alone cannot establish the cause.

For a [certificate failure](../vpn/target-health.md#compare-one-private-service-directly), compare `path_result` with `direct_result`. The same failure category on both paths cannot identify a certificate or establish a cause. Keep certificate verification enabled.

For an eligible private job, open **Explain HTTPS queue** and [compare one service directly](../vpn/target-health.md#compare-one-private-service-directly). Enter the exact test URL and approve the direct IP disclosure in the same tab. If the reply is lost, use **Refresh** to read the saved status.

Use [`service-evidence --private-control`](../vpn/target-health.md#compare-one-private-service-directly) to review a repeated private service failure. The optional direct GET requires the exact URL, explicit owner consent and the comparison digest. It exposes your direct IP to the service. Reopen the result offline in the CLI digest.

To [explain an earlier HTTPS check](../vpn/target-health.md#explain-a-saved-https-queue), run `service-evidence --data DIR --digest --job-id ID`. The private report gives separate counts for members, attempts and unfinished work. It sends no requests.

To [inspect a saved plan without sending any requests](../proxies/quick-find.md#inspect-plan), run `quick-find --data DIR --inspect-plan FILE`. Check the remaining budget and `next_action` before using `--resume`. The report omits addresses and secrets.

For [signed search limits in Desktop](../proxies/quick-find.md#подписанные-ограничения-в-desktop), save the approved public key as `region-publisher.pub` in your data folder. In **Find in my collection**, preview the limits and approve the revision before starting or resuming.

In **Recent private collection searches**, [find shared addresses](../proxies/quick-find.md#общие-адреса-нескольких-поисков) across 2–8 saved searches of one collection. Copy or save TXT or JSON after reviewing the count. The panel checks the selection again and asks you to review any change.

Use the [intersection of saved results](../automation/api.md#read-addresses-shared-by-private-jobs) to find which addresses passed several checks in one private collection. Request `matches=true&intersection_want=2` with two to eight job IDs. A shortfall returns counts and an empty list. No new checks run.

For [repeat reads of shared addresses](../development/api-results-performance.md#polling-for-addresses-shared-by-private-jobs), send the previous `ETag` as `If-None-Match` with the same `intersection_want` request. The API can reuse a queue check while the database stays unchanged. [After a write](../development/api-results-performance.md#first-intersection-after-a-write) it checks every input again, usually in one pass. No client changes are needed.

For the same request in a terminal, use [`watch-jobs --snapshot-matches --intersection-want 2`](../automation/watch-jobs.md#find-addresses-that-passed-every-selected-service) with one `--job` per service. The Python client provides `read_match_intersection`.

Use [`signed-find`](../proxies/signed-find.md) on the same computer as the API to preview, approve, resume or recover the receipt of a signed personal search. Keep the local state file. Use `watch-jobs` to see the current job status after a lost reply.

After an interruption in [an API search with signed limits](../automation/api.md#resume-an-interrupted-signed-search), use the original key to review `/v1/jobs/{id}/resume-plan`. Check pending positions, the reserved costs and the remaining budget. Approve with `resume-region` and keep the new idempotency key for retries.

For [one API search with signed limits](../automation/api.md#apply-signed-limits-to-one-private-search), include the preset country and revision in `region` when you call `/v1/checks/plan`. Review the warning and limits. Use the same key and `plan_id` to confirm both the plan and the preset at `/v1/checks/run`.

For [a short queue across multiple private collections](../proxies/quick-find.md#короткая-очередь-в-базе-с-несколькими-коллекциями), keep your usual `--max-items` or `budget.max_items`. The reader automatically limits work on unrelated addresses and continues with the selected collection when necessary.

For [repeated offline commands](../proxies/quick-find.md#повторные-вызовы-из-терминала), `quick-find --cached-only` now starts without loading source assessment or scheduling. The reader reopens the local database and checks current eligibility on each invocation.

Use `quick-find --protocol` and `--country` as usual. On a large private collection, [queue preparation can skip unrelated schemes and seek rare countries](../proxies/quick-find.md#быстрее-выбрать-протокол-и-редкую-страну). `--max-items` still applies after filtering and access checks.

To [limit a protected private search](../proxies/region-presets.md#limit-a-protected-private-search), confirm the same signed regional preset and revision at creation and on every `quick-find --resume`. An expired or changed revision stops further requests. A preset can only tighten your limits.

To [preserve an interrupted private search](../vpn/target-health.md#continue-a-private-search), enable the pause option in **Results → Retry after a service interruption** before starting. Use an HTTPS profile and up to 500 entries. Once eligible, resume the same job. It retains the original queue, goal and remaining allowance.

In **Results → Retry after a service interruption**, [follow one HTTPS service across continuations](../vpn/target-health.md#follow-one-service-across-continuations). A successful later attempt on one service cannot confirm recovery on other services or untested paths.

In [saved searches in Desktop](../proxies/quick-find.md#стабильность-по-сохранённой-истории), select **Use saved checks only, fastest first → Stable only**. Check any shortfall before copying results. Inspect local country and provider databases with [`geo status --json --data DIR`](guide.md#network-filters-and-saved-checks).

In **Sources → Test my providers → Plan a comparison**, choose [2–4 saved HTTPS profiles](../proxies/provider-trial-ui.md#test-the-same-accesses-on-two-to-four-services) in order, then 2–5 providers. Confirm each stage for the same sample. The entire series is limited to 200 requests and 50 MiB of response bodies. You can export anonymized JSON even if you stop early.

After any completed stage, [compare costs across services](../proxies/provider-trial-ui.md#save-the-series-and-compare-costs) in **Last comparison**. Enter each provider’s USD/GB rate. The saved HTML includes those rates and estimates based on measured response bodies. The anonymous JSON keeps its previous format.

In **Sources → Account readiness and quota alerts**, choose [Plan one gateway session](../proxies/provider-budget.md#plan-one-gateway-session). Enter both directions together in GB to see which local cap would run out first. The accounts share one provider balance. Refresh after traffic.

In **Sources → My proxies**, [estimate a shared quota across stores](../proxies/provider-budget.md#estimate-one-quota-across-stores). Select the connections billed together, set the UTC period and enter either the remaining allowance or other usage. This one-time estimate leaves active limits unchanged.

If both saved Webshare connections share one plan, [compare the copy with System](../proxies/provider-replacement.md#check-a-webshare-copy-against-system) using `--system-quota DIR --confirm-same-account`. Close Workbench first. Supply the quota policy with external usage only. The report cannot verify live billing.

If you lose the reply after [importing an encrypted list](../proxies/personal.md#open-an-encrypted-file), reopen the same file and check the saved rows. The whole batch is saved before the list is returned. An existing address and login pair keeps its password.

After you have matched a replacement, [compare saved checks for each service](../proxies/provider-replacement.md#read-checks-after-matching) in Request history, `--archive` or `--follow-up`. The receipt describes the moment of matching. Use the latest recorded result to see whether a service has since stopped working.

To [resume checking Webshare requests](../proxies/provider-replacement.md#resume-an-interrupted-desktop-check), reopen the history for that period and choose **Select unfinished jobs**. Review the rows and confirm the status check. Selecting jobs makes no requests.

For an interrupted [Webshare Dedicated download](../proxies/webshare-dedicated.md#resume-an-interrupted-dedicated-list), unlock the original file and choose **Resume from page …**. Workbench checks the plan and all earlier pages before showing the changes. For an [offline replacement review](../proxies/provider-replacement.md#review-an-encrypted-copy), use `provider-replacement --file-copy` on a locked backup. The review sends no order.

To connect a separate [Webshare Dedicated plan](../proxies/webshare-dedicated.md#connect-a-plan), use **Sources → Providers**. Review all changes before applying them. To [compare saved usage readings](../proxies/provider-invoice.md#compare-saved-counter-csvs-from-the-cli), repeat `--snapshot` in chronological order with `provider-invoice readings`.

After unlocking the original file, open **My proxies → Schedules → Saved schedules**. [Restore the selection or resume one timer](../proxies/personal-schedule.md#restore-a-file-schedule). Reapprove a trusted network if required. To [continue an interrupted Oxylabs list](../proxies/oxylabs.md#resume-an-interrupted-oxylabs-list), refresh the same account with the file unlocked.

In **Sources → My proxies**, [save a selection](../proxies/personal.md#reuse-a-selection) of up to 1,000 entries from one store. Restore it, choose a profile, and preview which rows are new or due for another check. Confirm the eligible rows only after reviewing the omissions. An expired preview requires another review.

For ordinary private HTTPS checks, you can [pause an interrupted queue](../vpn/target-health.md#pause-a-private-check-when-connectivity-changes) under **Results → Retry after a service interruption**. Confirm continuation to keep the same job and remaining budget. A partially checked row can request some services again. [Webshare proposals](../proxies/provider-replacement.md#schedule-offline-reviews-in-desktop) run locally on a schedule. Each replacement still needs your approval.

[Scheduled providers](../proxies/provider-adapters.md#when-several-schedules-are-due) can read their lists concurrently. Under **Sources**, [compare two traffic readings per login](../proxies/provider-invoice.md#compare-two-provider-counters) with the local gateway log. [Connect one Oxylabs Enterprise list](../proxies/oxylabs.md) using its UUID and separate API and proxy logins. You can also [import your own Telegram HTML page](../gateway/telegram-profile.md#import-your-own-page-in-desktop).

In **Providers**, [connect IPRoyal Residential](../proxies/iproyal.md#connect-iproyal-residential-by-api) by API token. The Datacenter adapter still uses your local export. For a saved job, go to **Results → Local check failures** and [compare DNS and HTTPS](../vpn/target-health.md#compare-a-job-with-saved-dns-replies) using your two local files. The same comparison is available with `service-evidence --batch`. To check the next run times before saving a plan, use [`schedule preview`](../automation/schedule-cli.md).

If a check stops, [compare incomplete transfers with DNS](../vpn/target-health.md#compare-saved-transfers-with-dns). [IPRoyal Residential](../proxies/iproyal.md#if-a-residential-download-stops) may retry one interrupted page during the same read. For an SSH group, [review selected connection timeouts](../gateway/ssh-port.md#retry-selected-connection-timeouts-in-desktop) before retrying. When the service recovers, [review outstanding checks](../vpn/target-health.md#find-checks-still-missing-after-recovery) before deciding whether to repeat them. To [keep unfinished checks across a restart](../proxies/personal.md#continue-after-restarting-desktop), choose **Save unfinished checks before quitting** for one persistent store.

[Proxy-Cheap and Proxy-Seller](../proxies/provider-adapters.md#resume-an-interrupted-proxy-cheap-or-proxy-seller-list) can resume an interrupted list when the account is saved in the unlocked encrypted file and the response supports byte ranges. In **Results**, [inspect two saved exchanges](../proxies/owner-fetch.md#inspect-saved-exchanges-in-desktop) without repeating a request.

In **My proxies**, [test an authorized HTTP proxy through a personal HTTPS proxy](../proxies/personal.md#check-through-a-personal-https-proxy) for one service. The setting applies only to that route. In Desktop you can also [compare a signed regional file](../proxies/region-presets.md#import-a-signed-regional-update-in-desktop) or [check selected Webshare jobs](../proxies/provider-replacement.md#check-selected-webshare-jobs-in-desktop).

For your own test page, [record one approved GET](../proxies/owner-fetch.md#record-and-review-one-exchange) and review it offline. The file includes the approved response. After a certificate or content mismatch, [check the quarantine deadline](../vpn/vpn-policy.md#read-the-quarantine-deadline) before collecting new observations. In **Compare the whole job**, [review incomplete checks by service](../vpn/target-health.md#decide-which-checks-need-attention). You can also [compare signed regional settings](../proxies/region-presets.md#preview-a-regional-update) with `region-presets update --preview` before installation.

The [service report](../vpn/target-health.md#read-a-service-pause-with-unfinished-checks) shows which service stopped a check and how many items are still pending. In **Results**, you can [compare a recent approved GET](../proxies/owner-fetch.md#recheck-one-get-through-the-second-group) via a second group. [Review several Webshare replacements](../proxies/provider-replacement.md#check-several-recorded-webshare-jobs) together after refreshing the account.

[Import two Scrapoxy lists together](../automation/migration-from-scrapoxy.md#mix-personal-and-free-lists-in-one-group). Choose the encrypted file to assign verified personal and authorized free accounts to separate clients on one protected local port. For a [paired IPv6 check](../proxies/personal-history.md#check-a-site-and-a-separate-ipv6-echo), select only the site or echo measurements you need to repeat.

Under **Results**, [compare HTTPS services](../vpn/target-health.md#confirm-a-service-recovery) across saved jobs. After all measured paths recover, you can approve one direct check of your service. It exposes your direct IP. If a provider sync stops, [resume a Decodo list](../proxies/provider-adapters.md#resume-an-interrupted-decodo-user-list) with the same encrypted file and settings when the server supports ranges.

Use [the service report](../vpn/target-health.md#did-the-service-recover-or-did-one-proxy-path-fail) to distinguish one failed proxy from a shared HTTP error. After `paths_recovered`, [confirm recovery](../vpn/target-health.md#confirm-a-service-recovery) only if you agree to reveal your direct IP to your service. In a saved [IPv6 site and echo check](../proxies/personal-history.md#recheck-selected-site-or-echo-results), preview failed measurements and repeat just the selected checks.

In **Gateway → Personal nodes**, [review up to four of your own HTTPS subscriptions](../proxies/personal-nodes.md#check-private-https-subscriptions-in-desktop). Keep each file, hostname and digest together. For a local evaluation of saved measurements, use [Check exit trust](../vpn/vpn-policy.md#check-the-same-files-in-desktop).

For up to four of your [private HTTPS subscriptions](../proxies/personal-nodes.md#combine-private-https-subscriptions-in-the-cli), use `--add-subscription FILE HOST SHA256` for each additional file. Verify every publisher and digest before each confirmation. For personal MTProto servers you can [recheck responders](../gateway/telegram-profile.md#check-responders-a-second-time-before-exporting) before creating the QR page.

In **Results → Local check failures**, open **Check recovery** and [choose the failed service](../vpn/target-health.md#check-one-selected-service). Review its exact URL before agreeing to a direct request. This reveals your IP. In **My SSH servers**, add an optional [monthly estimate](../gateway/ssh-port.md#from-desktop) to the preview. Workbench makes no purchase.

Use [`node-port --conf FILE --add-conf FILE`](../proxies/personal-nodes.md#combine-several-private-files-in-the-cli) to check approved personal nodes from several local files. Matching connections are checked once. In **Results**, compare [certificate, TLS and HTTP failures](../vpn/target-health.md#locate-an-https-failure-in-a-saved-job) in a completed job with a saved direct check. In [Desktop](../proxies/personal-nodes.md#combine-several-private-files-in-desktop), enter one additional path per line. The [HTTPS comparison](../vpn/target-health.md#compare-https-paths-for-each-service) separates services and shows the queue position when one proxy path failed.

After an interruption, repeat [the same search](../automation/run-stream-recovery.md#поведение-после-возобновления). If current checks still satisfy `--want`, Workbench skips outstanding downloads. Expired results can reopen collection within the original limits. For paired IPv6 checks with a checkpoint, [`--workers 2`](../proxies/personal-history.md#resume-a-site-and-echo-check) lets two rows proceed together.

To [compare two consecutive IPv6 checks](../proxies/personal-history.md#confirm-the-same-lines-in-two-checkpoints) offline, use `ipv6-pair export --checkpoint SECOND --previous FIRST`. Supply the original inputs and review which rows passed in both checks. The two starts must be the latest in the same data folder.

To [resume a site and echo pair](../proxies/personal-history.md#resume-a-site-and-echo-check), start `ipv6-pair site` with `--checkpoint morning`. Within an hour use `--resume morning` with the same settings and renewed confirmation. Completed measurements stay in place. Use [`ipv6-pair export --checkpoint morning`](../proxies/personal-history.md#export-completed-site-and-echo-matches) with the same inputs to export completed matches offline.

To [check your own MTProto servers](../gateway/telegram-profile.md#check-your-own-mtproto-servers), preview `telegram-profile --mtproto FILE`, then add `--select TOKEN --check-mtproto --confirm --confirm-network`. This reveals your IP and checks the first reply only. For [private setup links](../gateway/telegram-profile.md#import-your-own-mtproto-links), use `--mtproto-links FILE` instead of the JSON option.

In **My proxies**, [check a site and an IPv6 exit](../proxies/personal-history.md#check-a-site-and-a-separate-ipv6-echo) for up to 20 selected rows. Confirm both destinations. A successful echo does not prove that the site responded. For [certificate errors](../proxies/error-messages.md), verify the name, clock and trust chain before retrying.

For [saved results](../automation/api.md#read-saved-private-matches), use `quick-find --cached-only` with `--sort latency --max-latency-ms 150`. The matching API options are `sort=latency` and `max_latency_ms=150`. The limit excludes unknown timings. No new checks run. [Concurrent searches](../automation/api.md#concurrent-latency-searches) with the same key and options can share a scan in either order when `max_items` is at least 400. Every request still counts toward your quota. The API rechecks access before returning addresses.

In [Desktop collection search](../proxies/quick-find.md#только-готовые-проверки), choose **Use saved checks only, fastest first** to see fresh matches without a background worker. Before copying or saving, Workbench reads the selection again. A change requires a second review. Set **Remaining validity, more than (seconds)** to 120 to keep addresses with over two minutes left. The panel removes rows locally as they expire. Request the list again to find replacements.

For [a saved country search](../proxies/quick-find.md#получить-только-готовые-результаты), the API and CLI can use an optional country index without changing the saved results. A [separate IPv6 echo](../proxies/personal-history.md#check-a-site-and-a-separate-ipv6-echo) distinguishes the connection family from a site’s HTTP result.

For a page you own, [compare the direct response length](../vpn/target-health.md#measure-a-direct-response-body-once) with the interrupted route. This sends one direct GET outside the proxy after permission and stores only counters and read state.

In [Desktop](../vpn/target-health.md#check-your-own-endpoint-once-in-desktop), open **Results → Local check failures → Check recovery → Preview a direct body check**. Review the byte cap and direct IP disclosure before choosing **Measure directly once**.

In [saved service checks](../vpn/target-health.md#compare-a-service-with-its-controls-and-follow-recovery), `path_interruption` follows the same endpoint across reordered queues. Recovery requires each path to finish beyond the largest interrupted byte count. A direct HTTP 200 alone only confirms headers.

If a transfer repeatedly ends at the same size, [compare it with client limits and control requests](../vpn/target-health.md#interpret-failed-transfers). A repeated size cannot establish who closed the connection.

In **Sources → Check profile gallery**, select a [community entry from approved main](../proxies/gallery-bundle.md#community-desktop). Review the file hash and settings before importing. If the branch changes, refresh the list. An approved update keeps the existing profile ID and history.

[Compare measured exits with an offline PX10 file](../vpn/connection-review.md#add-a-local-ip2proxy-snapshot) in **Gateway → Check setup**. The file needs an independent SHA-256. A match never pauses a connection on its own.

In [IP review](../vpn/connection-review.md#what-the-offline-check-covers), expired or overridden signals cannot establish the current risk. Neither signal proves someone is using your device.

For your own domain, [review an IPv6 destination](../proxies/personal-history.md#check-one-ipv6-destination-by-domain) before checking a list. The system resolver sees the hostname. [Compare the service with its controls](../vpn/target-health.md#compare-a-service-with-its-controls-and-follow-recovery) to see which paths recovered.

Open a private [Clash JSON list](../proxies/personal-nodes.md#import-a-clash-or-mihomo-json-list) in **Gateway → Personal nodes**. Supply only the `proxies` array with one to eight approved records. Unsupported settings reject the entire list.

For a [pinned HTTPS subscription](../proxies/personal-nodes.md#check-and-resume-a-pinned-subscription-in-memory), use `node-port --resumable`. Review the download and checks separately. After an interruption use the latest receipt within the original five minutes.

For one of your HTTPS services, [choose 2–8 personal nodes in order](../proxies/personal-nodes.md#choose-an-available-node-before-opening-one-port). The first available node must pass HTTPS before the local port opens. In the CLI, [open a port from an in-memory subscription](../proxies/personal-nodes.md#open-a-local-port-from-a-subscription-without-saving-the-list) with two separate download approvals. With a fresh check receipt, [`--from-check RECEIPT --serve N`](../proxies/personal-nodes.md#open-one-passed-row-from-a-fresh-cli-check) rechecks only the chosen row on every approved service. You can also [import a Clash YAML list](../proxies/personal-nodes.md#import-a-clash-or-mihomo-yaml-list) containing only the approved proxies.

In the full form, **Find and check** now [checks addresses while lists are loading](../automation/run-stream-recovery.md#обычный-поиск-из-desktop). To resume collection after a stop, use **Find and check** again with the same settings. **Continue** only checks the database. With your own list selected and sources off, **Find and check** checks that list. Addresses that failed are in **Results → Failed** with the reason.

Add `--checkpoint morning` to the preview and confirmation for [a saved SSH batch](../gateway/ssh-port.md#resume-an-interrupted-cli-batch). Use `--resume morning` and a new confirmation to retry only outstanding checks. Earlier successes retain their original timestamps. Use [`--exact`](../gateway/ssh-port.md#keep-completed-failures-when-resuming-from-the-cli) from the start to keep failures too. Set `--workers` to 1 or 2.

In [My SSH servers](../gateway/ssh-port.md#save-and-resume-in-desktop), choose **Save progress** and name the batch. After restarting Desktop, choose **Resume saved checks** with the same name and profile order. Approve only the outstanding checks.

In **My proxies → My SSH servers**, [select 2–8 saved services](../gateway/ssh-port.md#from-desktop) and confirm one HTTPS check per service. For your own TLS nodes in the CLI, start with `node-port --resumable` and use the [latest receipt](../proxies/personal-nodes.md#continue-a-cli-check) after an interruption.

After an interrupted [Decodo refresh](../proxies/provider-adapters.md#recovering-a-decodo-refresh), keep the same session unlocked for the next sync. To reuse an imported list later, [save the Scrapoxy group](../automation/migration-from-scrapoxy.md#reopen-a-group-after-restarting-desktop) in your encrypted file.

In Desktop, [compare both proxy IP families](../vpn/target-health.md#compare-ipv4-and-ipv6-proxy-paths) across jobs. For [several saved SSH profiles](../gateway/ssh-port.md#check-several-saved-ssh-profiles), preview `ssh-port check-saved` and confirm the exact services before any request.

After a lost Webshare reply, [verify the last replacement from Desktop](../proxies/provider-replacement.md#recover-a-lost-reply-in-desktop) with the completed job ID and a fresh list from the same account. This only reads provider data.

If a Webshare replacement reply is lost, [look up the job](../proxies/provider-replacement.md#recover-a-lost-queue-reply) after refreshing the same account. For an interrupted home address check, [retry only the reads](../proxies/provider-allowlist.md#retry-verification-on-an-unstable-connection).

With [Webshare maintenance in the terminal](../proxies/provider-allowlist.md#resume-matching-checks-in-the-terminal), add `--resume-polls` from the first run alongside `--stable-polls N`. Review the retained count and confirm again after a restart. In [Desktop](../proxies/provider-allowlist.md#resume-matching-checks-in-desktop), select **Keep matching checks after a pause or restart** before the first run. After reopening, review and approve the count and the exact plan again. No move starts automatically.

If a service requests a pause, [continue unfinished checks](../development/personal-check-performance.md) later. Pending DNS and TCP waits stop. The system resolver itself may still be busy. To [select by exit history](../proxies/personal-history.md#select-rows-by-exit-history-for-another-check), choose a profile and time range in **My proxies** and review the selection before starting.

Compare [IPv4 and IPv6 proxy paths](../vpn/target-health.md#compare-ipv4-and-ipv6-proxy-paths) in saved jobs. For an offline VPN review, [include earlier checks](../vpn/vpn-policy.md#include-earlier-measurements-in-a-review) on the same network.

When the first IP family has no route to [your personal proxy](../proxies/personal.md#when-one-ip-family-is-unreachable), Workbench can try the other family once. Both addresses must pass your rules. Authentication errors and timeouts stop the attempt.

When one service returns **HTTP 502, 503 or 504**, the [saved job comparison](../vpn/target-health.md#identify-a-gateway-error-when-the-direct-check-covered-another-service) identifies that service. If the direct check covered another service, the cause remains unknown. Review the affected service before removing an address.

For an approved Webshare home plan, [require 3–10 matching observations](../proxies/provider-allowlist.md#wait-for-a-stable-home-connection) before moving authorization. An unknown IP stops the run. Review the permissions and costs before confirming.

In Desktop, [preview and import selected signed profiles](../development/asset-catalog.md#import-selected-profiles-in-desktop) together. If a replacement is needed, [save the Webshare queue](../proxies/provider-replacement.md#work-through-a-webshare-queue-in-desktop). Review the cost independently and confirm each permanent replacement separately. After a lost reply check its status before proceeding.

Compare earlier jobs in **Results** to [distinguish DNS failure from connection loss](../vpn/target-health.md#distinguish-dns-failures-from-connection-loss). Two independent direct checks are required within one minute. Repeat expired measurements before acting.

During a Scrapoxy import, [pause a missing account or restore its previous expiry](../automation/migration-from-scrapoxy.md#pause-a-missing-account-and-restore-its-expiry). For Webshare, [queue replacements](../proxies/provider-replacement.md#work-through-a-webshare-queue) and review each one before submission. [Wait for a stable home address](../proxies/provider-allowlist.md#wait-for-a-stable-home-connection) on an unreliable connection.

In the CLI, [install selected signed profiles together](../development/asset-catalog.md#install-selected-profiles-offline). For failed checks, [compare DNS and connection results](../vpn/target-health.md#distinguish-dns-failures-from-connection-loss) and check the age of the last observation.

The [temporary dual-stack service](../proxies/personal-history.md#run-the-temporary-family-echo-on-your-server) reports the IP family it observes from the TCP connection. A [Browser Use check](../automation/mcp-status.md#browser-use) tests one owned page through your approved personal port.

In **Results**, [include your latest personal node checks](../proxies/personal-nodes.md#see-live-results-and-continue-a-stopped-check). If a check stopped, review the unfinished rows in Gateway. For a long job, [see which rows had a matching direct check](../proxies/control-intervals.md). To repeat an import check, [review all matching Scrapoxy accounts](../automation/migration-from-scrapoxy.md#repeat-a-check-for-all-matching-accounts).

During a long job, [record one direct control](../vpn/target-health.md#capture-a-control-during-a-long-check) for a service you own. It exposes your direct IP. Read the separate interval result for the part of the queue that the control covers.

Under **Compare the whole job**, select [Compare connectivity across saved jobs](../vpn/target-health.md#check-whether-connectivity-returned) to see whether connectivity returned. When your own HTTPS service reports the caller’s IP, [compare the exit and target families](../proxies/personal-history.md#compare-exit-and-target-families-in-one-run) in **My proxies** and filter the results by both.

Under **Results → Local check failures**, choose [Compare the whole job](../vpn/target-health.md#read-the-overall-diagnosis). If one path failed, open its recovery history directly. During a [Scrapoxy update](../automation/migration-from-scrapoxy.md#compare-and-reimport-a-fresh-list), review new records and selected password changes together.

[Check IPv4 and IPv6 together](../proxies/personal-history.md#check-both-families-in-desktop) for the same HTTPS name. For a VPN comparison, choose an [independent WebRTC file](../vpn/vpn-leaks.md#use-an-updating-webrtc-file). Missing measurements leave the report incomplete.

[Follow a private IPRoyal file](../proxies/iproyal.md#connect-a-local-export) or [compare two Decodo readings](../proxies/provider-invoice.md#compare-two-saved-decodo-readings). Use [ipv6-pair](../proxies/personal-history.md#run-both-checks-now-from-the-cli) to check one HTTPS site on the two addresses you control.

[Connect Decodo Residential](../proxies/provider-adapters.md#decodo-residential) in Sources or [replace selected passwords from a Scrapoxy list](../automation/migration-from-scrapoxy.md#compare-and-reimport-a-fresh-list). A [local resource warning](../proxies/personal-history.md#when-a-manual-check-stops-on-this-device) leaves the remaining checks pending. After an interruption, repeat the same [streaming CLI command](../automation/run-stream-recovery.md#очередь-cli-и-повторный-запуск-pipeline).

When you [reimport a Scrapoxy list](../automation/migration-from-scrapoxy.md#compare-and-reimport-a-fresh-list), compare passwords and approve one replacement at a time. It resets the saved check. The separate [Webshare submission](../proxies/provider-replacement.md#submit-one-included-webshare-replacement) changes the provider account permanently and consumes a replacement. Only use it after checking the allowance yourself.

[Scheduled checks](../proxies/personal-schedule.md#continuing-a-scheduled-check) save their queue before sending requests. An uncertain TCP timeout or a [service response inside TLS](../proxies/personal-history.md) no longer counts as proxy authentication failure. After a lost Webshare reply, [verify the saved move on the next poll](../proxies/provider-allowlist.md#verify-a-lost-reply-on-the-next-poll).

[Use a signed pair of inputs](../development/asset-catalog.md#select-signed-sources-and-checks) with `run --source-bundle @signed --check-bundle @signed`. After a pause, [resume the same run](../automation/run-stream-recovery.md#поведение-после-возобновления) to keep addresses already read. [Compare failures across addresses](../vpn/target-health.md#compare-recovery-with-other-addresses) with `service-evidence --recovery --peers` and your saved item number.

[Use a fixed IPv6 destination](../proxies/personal-history.md#use-a-fixed-ipv6-address-for-your-https-domain) while retaining the original HTTPS name. Desktop can [resume an interrupted Webshare schedule](../proxies/provider-adapters.md#resume-an-interrupted-webshare-list) and [import owned Scrapoxy Proxy List records](../automation/migration-from-scrapoxy.md#import-a-scrapoxy-proxy-list).

If a bounded job finishes short of its goal, [continue from the next address](../proxies/quick-find.md#продолжить-со-следующего-адреса-в-desktop). The queues share the original limits. To diagnose incomplete transfers, [compare where downloads stopped](../vpn/target-health.md#compare-interrupted-downloads).

When a saved search returns too few matches, [continue the bounded plan](../proxies/quick-find.md#продолжить-после-недобора) with `--advance JOB_ID`. A [manual check](../proxies/provider-limits.md#remember-a-limit) shares worker slots across providers. In Desktop you can [compare a whole job](../vpn/target-health.md#compare-the-whole-saved-job), [match a completed replacement](../proxies/provider-replacement.md#match-a-completed-replacement-in-desktop) and [verify an interrupted home move](../proxies/provider-allowlist.md#verify-an-interrupted-home-move).

For [one signed request](../proxies/owner-fetch.md#identify-the-proxy-for-one-delivery), `PROXY_WORKBENCH_FETCH_UPSTREAM=1` allows an authorized session lookup to return the exact proxy address for up to 120 seconds. Keep the session private. On POSIX, add `--include-upstream` to `owner-har --session-file FILE` with the usual port and header file to display the exact proxy in your terminal. No new request goes to the site.

After syncing, [match a replacement](../proxies/provider-replacement.md#match-a-completed-replacement-in-the-cli) to the earlier request. The record is local. For a transfer complaint, [include diagnostics](../proxies/owner-fetch.md#check-the-reported-route) to separate reports about different listener sessions.

[Resume Webshare](../proxies/provider-adapters.md#resume-an-interrupted-webshare-list) at the saved page or [verify a home IP move](../proxies/provider-allowlist.md#verify-an-interrupted-home-move) after a lost response. After [Scrapoxy import](../automation/migration-from-scrapoxy.md#check-the-newly-added-accounts), review the new accounts before starting a check. Use [service-evidence --batch](../vpn/target-health.md#compare-the-whole-saved-job) to examine coincident failures without repeating requests.

In My proxies, select the rows and [compare IPv4 and IPv6](../proxies/personal-history.md#compare-ipv4-and-ipv6) for two matching HTTPS profiles. For a removed entry, use [Request history](../proxies/provider-replacement.md#follow-up-in-desktop) and select the original provider and billing period. A missing entry cannot prove that a replacement was supplied.

In Webshare settings, [create a home IP plan in Desktop](../proxies/provider-allowlist.md#create-a-home-plan-in-desktop). Verify the existing authorization, the 2–8 addresses you own, the lifetime and the move budget. Saving a plan does not start it.

From a recent failure, [preview one direct check](../vpn/target-health.md#check-your-own-endpoint-once-in-desktop). Read the exact destination and confirm ownership. This action reveals your direct IP and uses DNS and a separate TCP connectivity check. The comparison must finish within 60 seconds of the original measurement.

For [a separate direct control](../vpn/target-health.md#pair-a-saved-direct-control), run `diagnose control` with the same profile and target settings soon after a finished job. This sends requests outside the proxy. The saved comparison can help distinguish a service failure from a problem on the selected path. Missing or conflicting evidence stays unknown.

In [Webshare settings](../proxies/provider-allowlist.md#run-a-home-plan-in-desktop), review your existing private home plan and the account in the system store. Confirm both the IP list and maintenance period before starting. Pausing ends the current run. Revocation also prevents that plan from being reused.

In **Results → Local check failures**, select a finished job and choose [Check recovery](../vpn/target-health.md#local-job-failures) for one row. The timeline includes later checks of the same network path. A gap between observations cannot establish the length or cause of an outage.

To [resume a scheduled check](../proxies/personal-schedule.md#continuing-a-scheduled-check) from an encrypted file, unlock it and confirm the same accounts, profile and interval. If you required a trusted network, approve that restriction again. The saved service deadline still applies.

To [import a signed profile in Desktop](../development/asset-catalog.md#import-one-profile-in-desktop), verify the package, preview the profile and confirm the import within two minutes. Choose the imported profile yourself before starting a check.

In **My proxies**, [filter by IPv6](../proxies/personal-history.md#ipv6-for-a-selected-target) at the exit and at the target separately. You can require two recent successes. In [Review replacements](../proxies/provider-replacement.md#estimate-one-replacement-in-desktop), choose the account and approve an estimate for one eligible entry. Use [follow-up](../proxies/provider-replacement.md#follow-up-in-desktop) to compare previously recorded decisions. An estimate never submits a replacement.

Select a profile to [filter for IPv6 target evidence](../proxies/personal-history.md#ipv6-for-a-selected-target). This requires a successful HTTPS check with a literal IPv6 address. The exit IP family is shown separately.

In **Sources and custom lists**, open [Signed data releases](../development/asset-catalog.md#review-a-local-release-in-desktop). Provide the trusted public key, version and manifest SHA-256. Reviewing the package does not import it.

To [install one signed check profile](../development/asset-catalog.md#install-one-verified-profile-offline), review the catalog and the destination database in the CLI. Confirm the returned installation digest. The new profile stays inactive until you choose it.


[Quick find](../proxies/quick-find.md) can reuse fresh results from a private collection. A saved plan lets you continue the original queue after an interruption.

For a service you own, [compare saved text and JavaScript](../proxies/integrity.md#check-both-saved-files-in-one-run) with `proxy-workbench integrity-pair`. Only two matches qualify a row for `--matched-only`. If a Webshare update stops midway, [resume the update](../proxies/provider-adapters.md) before relying on a new account count.

For regular checks, [save the pair in a personal profile](../proxies/integrity.md#check-a-saved-pair-with-a-personal-profile). Confirm the hostname you control. The profile may send up to two additional GET requests per address. An unavailable reference leaves the comparison unverified.

In [Results](../proxies/integrity.md#filter-saved-checks), **Only honest proxies** shows fresh matches against the reference. To see rejected rows, filter for changed or incomplete comparisons and open the local check failures. The site itself may have updated the file.

If a check stops, [resume the saved sample](../development/source-proposal.md#continue-or-reuse-a-saved-sample) for your source. On reimport, [compare your Scrapoxy records](../automation/migration-from-scrapoxy.md#compare-and-reimport-a-fresh-list) and add just the new ones. To [resume a Webshare watch](../proxies/provider-allowlist.md#resume-after-a-restart), use the same `--watch-state` file.

In **My proxies → Checks and profiles**, [set a default pair of references](../proxies/integrity.md#default-pair-for-new-personal-checks). Both URLs appear for new checks of the same service. Clear the checkbox for one check or reset the default on the profile. Existing schedules stay unchanged.

If a check should run only on one network, [restrict its personal schedule for one hour](../gateway/trusted-networks.md#limit-an-existing-personal-schedule-to-one-network). Losing trust stops that schedule’s check. Other schedules and manual checks remain available. For [one device port](../gateway/trusted-networks.md#pause-a-personal-gateway-when-the-network-changes), you can separately allow pausing when the network changes and resuming when it returns. A pause requested on the phone stays in force. On Linux, changing the Ethernet interface or gateway IP pauses the check even if the gateway MAC stays the same.

For a large encrypted list, [resume a saved manual check](../proxies/personal.md#continue-an-interrupted-manual-check) as before. Workbench now parses repeated profile details once per history and saves its events together. Completed entries still need a successful encrypted save.

After a restart, unlock the file if the plan or profile uses it. Next to an [unfinished personal check](../proxies/personal.md#continue-after-restarting-desktop), choose **Load profile** for a matching saved profile. Review the form and confirm continuation separately. If no match is available, enter the original settings manually.

If several personal proxies stop responding in sequence, check your connection and [resume unfinished checks](../proxies/personal.md#continue-an-interrupted-manual-check). For persistent failures, [preview replacement candidates](../proxies/provider-replacement.md#run-the-preview) without contacting the provider.

If the HTTPS service returns the same 502 or 504 error through three distinct proxy hosts within one minute, the manual check pauses and keeps the remaining queue. Check the service and [resume manually](../proxies/personal.md#continue-an-interrupted-manual-check). The pattern alone cannot identify the cause.

After an interruption, [resume Webshare](../proxies/provider-adapters.md#resume-an-interrupted-webshare-list) when the provider allows another request. In **My proxies**, [review replacement candidates](../proxies/provider-replacement.md#review-in-desktop) and [follow up on a manual request](../proxies/provider-replacement.md#follow-up-on-submitted-requests). No request goes to the provider from this review. A [Scrapoxy comparison](../automation/migration-from-scrapoxy.md#compare-and-reimport-a-fresh-list) can select a saved account for a manual password change.

For a single Webshare authorization, [list your approved home addresses](../proxies/provider-allowlist.md#maintain-approved-home-addresses) in a private snapshot. Preview the policy before enabling it. An unknown address stays unapproved. Local revocation cannot undo a request already sent.

For one owned, static Webshare entry with confirmed TCP refusals, you can [request a replacement estimate](../proxies/provider-replacement.md#check-one-address-with-webshare). The command sends a dry run only. If you lose the response, check the provider account before any further action.

You can select several [trusted networks](../gateway/trusted-networks.md#pause-a-personal-gateway-when-the-network-changes) for a device port. Allow automatic return only on the networks you choose. Manual stops stay in force.

When [resuming a check](../automation/run-stream-recovery.md#очередь-cli-и-повторный-запуск-pipeline), keep the same inputs to skip completed sources. To [move one Webshare IP authorization](../proxies/provider-allowlist.md#schedule-one-approved-move), review the snapshot and approve the exact address.

Review [interruptions and recovery](../vpn/target-health.md#follow-one-address-through-earlier-jobs) with `service-evidence --data ./data --item 1 --recovery`. Select the row you want. Results for one path alone cannot confirm a service outage.

Use [`ipv6-pair compare`](../proxies/personal-history.md#compare-two-site-and-echo-checkpoints) with the latest two named runs and their original inputs. The offline report shows changes in the echo’s observed exit family separately from HTTPS page failures and recovery.

In **My proxies → Paired check history**, [compare the last two site and echo runs](../proxies/personal-history.md#compare-the-last-two-site-and-echo-runs-in-desktop). The report separates changes in HTTPS access from changes to the confirmed exit family. An interrupted run can leave a row without a comparison.

If a site and IPv6 echo check stops, use [Restore site and echo rows](../proxies/personal-history.md#resume-an-unfinished-site-and-echo-check) in **My proxies** within one hour. Reconfirm the missing requests. A request that may have reached the service requires a separate decision.

Select your rows in **My proxies** and open [IPv6 site and exit history](../proxies/personal-history.md#compare-saved-site-and-exit-checks). Choose a site, an optional echo profile and a window of 24 hours or seven days. A missing measurement is different from a failed check. Two profiles measured within an hour can match without sharing a route.

In [provider schedules](../proxies/provider-adapters.md#retry-failed-accounts), retry failed reads while the session is open. If a Webshare reply is missing, [review the queue](../proxies/provider-replacement.md#recover-a-lost-reply-in-desktop) before requesting another replacement. After a network change, [check the existing move](../proxies/provider-allowlist.md#verify-after-a-home-network-switch) before editing access. To retrieve a completed [named node report](../proxies/personal-nodes.md#resume-a-named-cli-check), use `node-port --resume NAME` with the original options. A subscription still needs approval to check that its contents match.

</details>

### Proxies and data

Compare [proxy lists](https://proxyworkbench.com/proxies-lists.html) or get [addresses by country](https://proxyworkbench.com/proxies-country.html). In the country table on the **Internet** tab you can jump straight to a country's proxies: **Proxies** opens with that country selected, and if the list is empty the app offers to start a search. On the [proxies by country](https://proxyworkbench.com/proxies-country.html) page, the button on a country card copies its ready addresses in one click. Save an HTML report for [your own proxies](../proxies/own-proxies.md) without addresses. [Check a site from different countries](../proxies/page-from-countries.md), compare response times, repeat the check or look up an IP in DNSBL. Direct comparison is optional.

On Linux, preview, start and stop [your WhatsApp or Signal proxy](../gateway/whatsapp-proxy.md). For data collection, first [look for an API, RSS feed or sitemap](../automation/polite-data.md). Try an [OpenStreetMap export](../automation/osm-places.md), [five gateway examples](../automation/data-collection-tools.md) or the [n8n workflow](../automation/n8n-proxy-workflow.md) (three steps, with `pageUrl` and `gatewayPort` in one **Settings** node). Check settings and addresses in your version of n8n before running it.

<a id="gateway"></a>

## Connect an application

Open **Gateway**, start the local listener and copy its displayed address. Enter it in your application's proxy settings. Typical values are `http://127.0.0.1:8899` and `socks5h://127.0.0.1:8899`. Use the actual port shown in the app. The copied address already contains the login `workbench` and a password. If your application has separate fields, copy the login and the password next to the address on this page: without them the gateway answers HTTP 407. The password stays the same after a restart, so you enter it once. It is kept in the data folder in `gateway-password.json`, which only your account can read. If somebody else knows it, choose **New password** next to it or run `proxy-workbench --new-gateway-password`. The old one stops working at once. To set your own, start the app with `--gateway-token` or set `PROXY_WORKBENCH_GATEWAY_TOKEN`. LAN access has another password while it is on. Keep LAN access off unless you explicitly intend to share access.

Test your own page from that application. If a browser cannot connect, check that the gateway has at least one current match and is still running. Restore the browser's previous proxy setting when you stop the listener. Route sensitive traffic only through trusted endpoints.

Under **Rotating Gateway → Change the exit automatically** the gateway can [move to another proxy](../gateway/exit-rotation.md) when a site refuses or the connection breaks. While you have working proxies of your own and have not saved another choice, it uses only them, each new connection through the next one. Without own proxies the change is off by default. With HTTPS it cannot see the page, so press **Change now** when a site shows a refusal. In the CLI add `--auto-change` to `gateway`.

With [many proxies of your own](../proxies/own-proxies.md) the app can change the address of the connection every few minutes, give each browser profile a fixed address that never falls back to another one, and check your proxies by the clock with a message on the screen. The first two are under **Internet → All ways and settings**, the check is also under **Pools and schedules**. All three work while the app is running.

If you rent a Linux server with its own IPv6 prefix, [prepare a personal proxy with many addresses](../gateway/ipv6-prefix.md) under **Sources → Own proxy with many IPv6 addresses** or with `ipv6-prefix`. Workbench only saves the files. To test an application that you own, [connect Burp Suite, ZAP or mitmproxy](../proxies/appsec-tools.md) with `appsec-tools`.

<details markdown="1">
<summary>Profiles, networks and device setup</summary>

To [review a USB modem session offline](../phone/usb-modems.md#save-and-read-one-group-journal-offline), pipe one group’s JSON lines into `trusted-networks modems --read-journal`. On POSIX, `--save-journal FILE` also saves a private copy. Missing final usage stays unknown.

On [Windows](../phone/personal-vpn-android.md#check-with-a-temporary-usb-forward-in-desktop), issue a one-time approval from an ordinary account using Python 3.13 or later. Include `--adb-winapi-sha256` and `--adb-winusbapi-sha256` for the two platform-tools libraries alongside the `adb.exe` digest.

On macOS or Linux, [verify your own HTTPS service over a temporary Android USB forward](../phone/personal-vpn-android.md#check-with-a-temporary-usb-forward-in-desktop). Approve one device and a pinned local adb in the CLI. Enter the five-minute code in Desktop and confirm the check before it starts.

In **Android pool**, [**Encrypt the Android pool (pool.pwb)**](../proxies/personal-nodes.md#send-approved-rows-to-workbench-vpn-for-android) is enabled by default. Enter the phrase twice at final confirmation; plaintext `pool.txt` is available after explicitly turning it off. For [existing Linux client bundles](../phone/device-bundle.md#recheck-several-bundles-through-one-running-server), `--confirm-running-protocols` checks SOCKS5 alongside the required HTTP CONNECT exchange in an isolated setup.

On Android, use [Check the pool before connecting](../phone/personal-vpn-android.md#check-the-pool-before-connecting) to compare up to two servers at once. After the last result, select any passing row and tap **Select No. …**. This changes the current selection. Start VPN separately.

To [transfer an encrypted pool to Android from the CLI](../phone/personal-vpn-android.md#export-an-encrypted-pool), include `--encrypt-android-pool` in the preview and confirmation. Send `pool.pwb` and its passphrase separately. For a live subscription, a [temporary ten-minute timer](../vpn/vpn-personal.md#recheck-only-during-this-links-lifetime) can recheck your original exits before their checks expire.

To [show the installed tunnel panel](../development/vpn-linux-tun.md#show-the-installed-tunnel-panel) for this local Desktop session, open **Sources → VPN setup** and confirm in the browser and the system dialog. The panel appears for all local tabs until you quit. Opening it does not start the service.

To [send IPv6 TCP through a verified personal HTTPS proxy](../development/vpn-linux-tun.md#allow-ipv6-tcp-with-a-measured-personal-exit), first check your IPv6 echo with exit lookup enabled. In the default-route profile select **Allow IPv6 TCP through this HTTPS proxy**. Use `--confirm-ipv6` for that export during administrator handoff. IPv6 stays blocked by default.

For a signed Mac installation, [follow the tunnel after an administrator command](../development/vpn-macos-status.md#follow-an-administrator-command-in-desktop) under **VPN setup → Installed macOS tunnel**. Keep the panel open for up to 30 seconds. Desktop reads local status only.

After a confirmed [Windows tunnel command](../development/vpn-windows-service.md#follow-a-confirmed-service-command), leave the panel open for up to 30 seconds. Desktop compares the service and both IP route families twice. The result cannot establish that DNS or application traffic was protected.

In **VPN setup → Device access**, choose **Check activation → [Compare saved profile](../vpn/vpn-subscription.md#compare-a-saved-profile-with-the-last-full-file)**. Select the original download, up to 1 MiB. A match confirms it has the same bytes as the last complete profile sent for the current settings. Check import and connection on the device separately.

In VPN setup, [Check activation](../vpn/vpn-share-tls.md#check-the-connection-after-activation) keeps a draft device name and minutes for that link. Choose **Save name** or **Change lifetime** separately before closing the panel.

In **VPN setup**, open [Track check deadlines](../vpn/vpn-personal.md#track-check-deadlines) for an active device. Review a matching schedule in **My proxies**. A scheduled attempt can still finish after a check expires. If an SSH host session ended unexpectedly, use [`--check-closure`](../gateway/ssh-port.md#verify-one-host-session-after-a-disconnect) with its receipt to verify the result separately. You can keep the deadline monitor open while changing a schedule. After removing an active timer, wait for the in-flight check to finish and the list to refresh.

In **Gateway → Personal nodes**, review a [private SIP008 list](../proxies/personal-nodes.md#import-a-shadowsocks-sip008-list) from a file or a pinned HTTPS subscription you own. Use up to eight entries. The optional usage counters leave your local limits unchanged.

In Gateway, Results or the CLI, [read the last check stage](../proxies/personal-nodes.md#read-the-check-stage) before retiring a personal node. A certificate failure, a closed connection and a service response have separate labels. Resuming keeps the saved details. Older checkpoints may show only the result.

To [import a private Xray or V2Ray list](../proxies/personal-nodes.md#import-an-xray-or-v2ray-json-list), keep only the JSON `outbounds` array in its top-level object. Review the TCP and TLS settings for every VLESS, VMess or Trojan row before confirming. Shadowsocks entries can share this list. Put one server directly in `settings` or in a one-element `settings.servers` array and omit `streamSettings`.

To use a [checked personal subscription in a split tunnel](../proxies/personal-nodes.md#export-a-checked-subscription-or-mixed-list-from-the-cli), choose **Split TUN** on a passed row in Desktop. Review each route, then approve the recheck and credential export. In the CLI use `--from-check` with `--tun`. Only the separate client can start this profile.

To [recheck a saved personal profile](../vpn/vpn-policy.md#recheck-an-existing-personal-profile), attach the existing `personal-destination.yaml` in **Check exit trust** and use fresh measurements. If you opted to remember a file or system account’s fingerprint at export, reopen the same vault after a restart and run a fresh check. Use **Forget profile fingerprints** to clear the records. Disable an old import in its client.

Before using a [reviewed application rule](../vpn/vpn-policy.md#apply-a-reviewed-profile-in-an-isolated-https-application), verify its digest and the approved destination. The isolated Linux test covers a single process, HTTPS name and port. Access changes require another review.

In **Signed regional presets → Choose subscriptions**, review [allowed exit protocols](../proxies/region-presets.md#limit-exit-protocols) for each device. One incompatible exit pauses delivery of the whole profile. Reissue and approve an interrupted local link again.

For [signed subscription rules](../vpn/vpn-subscription.md#check-downloads-with-signed-rules), choose **Check downloads with signed rules**. Compare requests and complete profile writes for this exact revision. A finished server write cannot confirm that a client applied the profile.

For subscriptions that follow a signed policy, check [allowed TCP destination ports](../proxies/region-presets.md#limit-tcp-destination-ports) in the signed file preview in Desktop or with `region-presets update --preview`. An empty list blocks every TCP destination. A later update can only narrow the approved ports.

After installing a signed regional file, [compare approved subscriptions](../vpn/vpn-subscription.md#compare-and-apply-an-installed-revision). Review earlier restrictions and DNS for each selected device. If a link is paused, resolve the reason before applying to the group. Closing the review keeps existing permissions for automatic updates.

You can [fetch signed regional presets](../proxies/region-presets.md#automatic-remote-updates) from a public HTTPS folder you control or `github:OWNER/REPO@COMMIT`. Set up to three sources with `--mirror`. Review before enabling downloads. Restart the watcher to approve a different commit.

Before installing a [signed regional update](../proxies/region-presets.md#import-a-signed-regional-update-in-desktop), check which subscriptions would pause or need a fresh DNS measurement. On Windows, [`app-routes run-windows`](../gateway/app-routes-windows.md#one-https-request-from-a-child-python) can test one approved HTTPS request from a child Python process. Native Windows verification is pending.

If the core requires v3 support on an older x86-64 CPU, [switch to the baseline archive](../development/vpn-distribution.md#older-intel-or-amd-computers) with `vpn --cpu compatible --archive FILE`. Use `--cpu standard` for an explicit switch back. Updates keep the current choice.

A [private offline kit](../proxies/offline-kit.md#carry-a-compatible-build-for-an-older-intel-or-amd-computer) can carry both x86-64 builds. Select `offline-kit install --cpu compatible` if the destination needs the baseline file. Verify the sender separately with `delivery-signature verify`.

To [identify the CPU build](../vpn/vpn-subscription.md#compare-core-versions-for-all-active-subscriptions-offline), use `vpn-compat --client-file` with an approved local file. The same version can have different CPU requirements. Check for the full `amd64-compatible` suffix.

On [Windows x64](../development/vpn-windows-service.md#choose-the-windows-core), keep `--arch amd64-compatible` consistent across service approval, preparation and verification. Use `-Arch amd64-compatible` in PowerShell. A switch requires a new approval.

For an [older Linux x86-64 system](../development/vpn-linux-tun.md#older-x86-64-linux-hosts), use `vpn-policy linux-guard --arch amd64-compatible` with the reviewed profile and other required options. Use the same `--arch` in `vpn-policy linux-status` to verify the installed binary.

The [macOS and Linux helper](../development/vpn-helper.md#check-the-installed-core) verifies both the executable size and digest for the host. Pass the file selected at installation. After changing a system core, approve the new pairing in Desktop again where required.

In [Signed Mihomo core](../development/asset-catalog.md#keep-the-selected-mihomo-cpu-build), verify the release before choosing `standard` or `compatible` on x86-64. The first installation defaults to `standard`. Updates keep the current build. Approve the release download, the archive download and installation separately. Switching builds clears version rollback.

In **VPN setup**, choose [Check component files](../development/vpn-distribution.md#check-for-avx2-before-installing) to see whether your Intel or AMD system reports AVX2. The same hint is available with `vpn --inventory --cpu-info`. It never changes the installed build.

On an M-series Mac, choose the ARM64 core even under Rosetta. The [helper checks the same platform](../development/vpn-helper.md#check-the-installed-core). If `vpn --inventory` reports a previous Intel selection, [move to the native core](../development/vpn-distribution.md#move-a-previous-intel-selection-to-apple-silicon) with `vpn --data DIR --move-from-intel ARCHIVE`. Check the status before starting Desktop.

For an active sing-box subscription on macOS 26+ or Linux (ARM64 or x86-64), [install the approved core privately](../vpn/vpn-subscription.md#check-the-installed-sing-box-core-from-desktop). Select **Review installed sing-box**, check the release and consent to testing the entire profile offline before pinning. If a device has just finished downloading the profile, Desktop allows up to 100 ms for the delivery journal to release its locks at each step. If it stays busy, refresh the device list and review again.

For [active subscriptions](../vpn/vpn-subscription.md#compare-core-versions-for-all-active-subscriptions-offline), choose the executable or its official release archive for each device, or use `vpn-compat --client-file GRANT_ID FILE`. Workbench checks known files by SHA-256 without extracting or running them. A match does not establish installation. An unknown file needs independent review.

To [bound memory for offline checks](../phone/device-bundle.md#limit-memory-for-offline-checks), set `device-bundle --client-cache-mib 64` or choose `0` to stream every verification. The setting controls cached executable bytes in the current command.

Keep the original programs in place while [checking a device bundle offline](../phone/device-bundle.md#require-every-client-to-pass-in-offline-ci). During one command Workbench can reuse a verified executable after comparing both files byte for byte. It checks the client version again.

For [device bundle checks](../phone/device-bundle.md#compare-selected-bundles-in-desktop), choose the unpacked executable first. **Release identified by SHA-256** fills the program, version and digest for a known release. Verify the platform and enter the approved minimum. For an unknown file use independently confirmed values. The client file stays in the browser.

In **Advanced mode → Mobile & Clients**, choose [Check device bundles before or after copying](../phone/device-bundle.md#compare-selected-bundles-in-desktop). Supply independent hashes and the current server requirements. The report checks file integrity and version limits. Test the actual import on the client separately.

When you [transfer a profile between Clash and sing-box](../phone/device-bundle.md#keep-tcp-destination-limits), review `allowed_tcp_port_count`. Zero blocks all destinations. A local copy keeps the restrictions without subscribing to future updates.

Before distributing [several client profiles](../phone/device-bundle.md#test-each-protocol-across-several-bundles), use `--confirm-loopback-check` with the local server snapshot. If one protocol fails, Workbench stops the batch reissue. For [signed regional updates](../vpn/vpn-subscription.md#follow-signed-regional-updates), select and approve each set of links. Local DNS changes require a new measurement using the approved CA.

For one local file in **My nodes**, choose **Check all nodes** and [prepare the next node early](../proxies/personal-nodes.md#prepare-the-next-node-early). The CLI flag is `--prepare-next` at preview and confirmation. A second local core can start while the first is running. This needs extra memory. Service requests remain sequential.

To [import a group CSV](../gateway/group-csv.md#import-into-a-browser-or-jmeter) in the browser extension, keep the header and both `host` and `port`. Disconnect and remove site assignments first. Use JSON if you need to preserve the original group IDs.

In **Gateway**, [check the selected application port](../proxies/personal-nodes.md#choose-a-passed-node-and-verify-the-application-port) against the first approved HTTPS service before use. [Check exit trust](../vpn/vpn-policy.md#test-a-destination-and-save-a-restricted-profile) can restrict a Clash profile to one application and site. For your own server, [save the WhatsApp setup link and QR](../gateway/whatsapp-proxy.md#review-and-start) when the service is ready. Under **Sources**, [Telegram from files](../gateway/telegram-profile.md#telegram-from-files) uses fresh personal records and saved measurements.

On Linux, choose [automatic return on unfamiliar Wi-Fi](../gateway/trusted-networks.md#return-on-unfamiliar-wi-fi-on-linux) only for the port and networks you intend. Save your home network first. [Monitor a USB modem](../phone/usb-modems.md) with `--watch-profile` on both preflight and startup. When following a [device invitation](../phone/device-invite.md#если-профиль-давно-не-обновлялся), check when the client last retrieved its profile. A QR scan alone cannot establish that the app imported it.

For [Hiddify on Android](../phone/hiddify-android.md), issue Base64 links. Choose **Hiddify · Android** on the invitation page, check the subscription and tap **Open in Hiddify**. Verify the server before confirming. Use **Update profile** in the app to get later changes. For [FlClash](../phone/flclash-android.md), choose Clash. Both apps retain the last saved file after revocation. Check [activation and delivery](../phone/device-invite.md#как-читать-проверку-подключения) separately. On a Mac, [test app routing](../gateway/app-routes.md#проверка-на-своём-mac) with `app-routes check-mac --data ./data`.

[Review the saved system proxy plan](../gateway/system-proxy.md#review-recovery-on-macos-and-windows) before confirming recovery. When you sign out of Windows, restart it or turn the computer off, the app puts the previous proxy back by itself. If Windows reports service error 1067, [restart the installed tunnel](../development/vpn-windows-service.md#restart-after-an-unexpected-service-exit) with your existing network guard. Read the migration warning before upgrading an older service.

[Resume a named check in Desktop](../proxies/personal-nodes.md#resume-a-named-check-in-desktop) with the original inputs and new approvals. For a device subscription, open **VPN setup → Refresh → [Review original exits](../vpn/vpn-personal.md#review-a-subscriptions-original-exits)**. Check the preselected entries in **My proxies**. [For sing-box on Android](../vpn/vpn-subscription.md#refresh-a-remote-profile-in-sing-box-for-android), set the interval in the app. Revoking the link leaves previous downloads on the device. On Linux you can [pause one reviewed modem port](../gateway/trusted-networks.md#resume-a-reviewed-port-after-a-brief-interruption) during a short outage.

[Continue a node check](../proxies/personal-nodes.md#resume-at-the-next-service) at the next unconfirmed service. You can [check up to eight services with files and subscriptions together](../proxies/personal-nodes.md#mix-files-and-subscriptions-in-desktop). The port still needs a fresh check. To use [one profile from a finished SSH group](../gateway/ssh-port.md#open-one-port-from-a-finished-group), review it again and approve the connection. In the separate Android app, [choose the apps covered for this session](../phone/personal-vpn-android.md#choose-apps-for-one-session). Other apps use normal networking. After recovery, [queued DNS requests](../phone/personal-vpn-android.md) can reach the approved server even if the original request timed out. If Android reports the VPN itself as the default, Workbench now checks the [underlying network](../phone/personal-vpn-android.md#on-the-phone) before connecting. In the CLI, [save progress with `--checkpoint morning`](../proxies/personal-nodes.md#resume-a-named-cli-check) and continue with `--resume morning` within the original five minutes.

Import [a sing-box outbound list](../proxies/personal-nodes.md#import-a-sing-box-json-list) in Personal nodes. On [Android](../phone/personal-vpn-android.md#switch-servers-without-disconnecting), select a server and confirm the switch. If its check fails, traffic stays blocked until manual recovery or disconnection.

On Android, [move a server to the front or remove it](../phone/personal-vpn-android.md#edit-the-saved-pool) while disconnected. On Mac, [save named IKEv2 connections](../vpn/personal-vpn-macos.md#switching-connections), then apply the chosen one to macOS before connecting.

Before connecting on Android you can select [cellular data only](../phone/personal-vpn-android.md#pause-on-wi-fi). Traffic from covered apps stops on **all** Wi-Fi networks. For an invited device, [compare two checks of the same ports](../vpn/vpn-share-tls.md#check-up-to-three-ports-on-the-same-server) to see which results changed. [Check the Android pool](../phone/personal-vpn-android.md#check-the-pool-before-connecting) before connecting. The app can select the first server that returned a valid DNS reply. Starting the VPN requires a separate tap.

In **Gateway → Personal nodes**, [review files and subscriptions together](../proxies/personal-nodes.md#mix-files-and-subscriptions-in-desktop). In **Sources → VPN setup**, [compare client versions](../vpn/vpn-subscription.md#in-desktop) directly with `server.json`. On Linux you can [start several reviewed USB ports](../gateway/trusted-networks.md#start-reviewed-ports-together) together.

[Start a private service from a saved SSH profile](../gateway/ssh-port.md#use-one-saved-ssh-profile-for-hosting) or [check local files alongside a private subscription](../proxies/personal-nodes.md#mix-files-and-subscriptions-in-the-cli). For a single check over USB, [create a temporary Android forward](../phone/personal-vpn-android.md#check-with-a-temporary-usb-forward) for your authorized device.

If connectivity drops, [Android VPN](../phone/personal-vpn-android.md#on-the-phone) holds its routes while checking the network again. The [Mac app](../vpn/personal-vpn-macos.md#retry-once-after-sleep-or-network-loss) can retry once with your consent. Ordinary routing may resume on Mac while the VPN is down. On Linux, [check multiple USB modems](../gateway/trusted-networks.md#check-several-usb-slots-before-starting-ports) before opening a port for each device.

On an unstable connection, set [SSH connection attempts](../gateway/ssh-port.md#retry-a-failed-tcp-connection) before approving the saved profiles. Only the initial TCP connection can be retried. In a [DNS delivery receipt](../vpn/vpn-subscription.md#follow-up-on-partial-delivery), review outstanding devices before asking their owners to refresh.

To run two temporary inputs for one service on your own Linux server, [review `ssh-port host`](../gateway/ssh-port.md#start-a-temporary-private-server). Check the server key and ports before approving the transfer. The HTTPS subscription and QR link grant access. Keep the command running while using them.

To test your HTTPS service over your own phone’s mobile network, open [**Mobile proxy over USB**](../phone/personal-vpn-android.md#mobile-proxy-over-usb) in the Android test client. Review the name, IPv4 address and mobile data costs. Use [`trusted-networks android-usb`](../phone/personal-vpn-android.md#verify-a-forward-from-the-computer) to verify the existing forward and send one HTTPS HEAD. Stop the session on the phone and remove the ADB forward after use.

On Linux, open [one authenticated local HTTPS port per active USB modem](../gateway/trusted-networks.md#run-a-private-https-port-per-usb-modem). Check the slot and pin your own service name and IPv4. Each port has a time limit and a shared byte limit. Data charges may apply.

After a password update from the imported list, [restore client assignments](../automation/migration-from-scrapoxy.md#restore-assignments-after-password-changes) and recheck the saved clients before reopening the port. For local subscriptions, use [the DNS delivery check](../vpn/vpn-subscription.md#check-delivery-of-the-approved-dns-revision) to see which profiles the server sent in full for the approved revision.

In VPN setup, [check several device profiles together](../vpn/vpn-subscription.md#watch-several-device-refreshes-together). Select 2–32 activated links and refresh the subscriptions on the devices. The owner sees which files were sent in full. Confirm import on the device. To check saved bundles before distribution, repeat [`--recheck-bundle DIRECTORY SHA256`](../phone/device-bundle.md#recheck-several-saved-bundles-offline) with the approved digest for each directory.

To reopen a [saved Scrapoxy port](../automation/migration-from-scrapoxy.md#resume-saved-clients-after-a-restart), choose a saved HTTPS profile with exit country lookup. Select **Recheck saved clients**. Confirm the port and new passwords separately after all assigned accounts pass with the expected countries.

For a signed GET to your own page, [approve two disjoint groups](../proxies/owner-fetch.md#allow-a-second-listener-before-connect). With `failover_group` and a retry allowance, the second port can take over only if the first TCP connection failed before CONNECT. A service refusal ends the request. For a separate saved session, [look up the observed IP](../proxies/owner-fetch.md#read-the-service-ip-alongside-the-proxy) or [report a refusal](../proxies/owner-fetch.md#pause-a-reported-proxy-for-your-own-service) without another GET. To let Playwright or Scrapy [report a known test response](../automation/clients.md#report-a-signed-service-refusal), request route headers and keep the receipt private.

In [Personal nodes](../proxies/personal-nodes.md#open-a-subscription-port-in-desktop), select **Open a port from an HTTPS subscription**. Approve the initial download, review the rows and approve the second download and port. For a family subscription, [check the last complete file write](../vpn/vpn-subscription.md#check-which-file-was-sent) separately from the device’s import.

To [resume saved client assignments](../automation/migration-from-scrapoxy.md#resume-saved-clients-after-a-restart), confirm the port, logins and countries again. Give each client its new password. To investigate a Linux tunnel restart, see [`vpn-policy linux-status`](../development/vpn-linux-status.md#read-the-recovery-timeline).


In **VPN setup** on a Mac with a verified core, [check the application rules](../gateway/app-routes.md#проверка-на-своём-mac) before relying on `PROCESS-NAME`. Confirm the local test with `curl` and `nc`. Unidentified applications stay blocked.

With [`app-routes run-mac-plan`](../gateway/app-routes.md#несколько-https-запросов-на-mac), select your approved HTTPS requests by name. Each uses a separate verified child process. The first refusal stops the sequence.

On Mac, use [app-routes run-mac](../gateway/app-routes.md#запуск-из-командной-строки-на-mac) to test a reviewed profile with system curl or nc. On Linux, regenerate and reinstall the service kit to detect [address changes on an existing connection](../development/vpn-linux-tun.md#address-changes-without-a-new-activation).

In **Personal nodes**, [check several HTTPS services](../proxies/personal-nodes.md#check-several-services-on-the-same-node) by entering up to eight names separated by commas without spaces. The port opens after all of them pass. For split TUN, enter the corresponding IPv4 addresses in the same order.

On a shared migration port, select [Recheck this exit](../automation/migration-from-scrapoxy.md#разные-клиенты-на-одном-защищённом-порту) to verify the original country before accepting new connections. On Linux, [compare a USB modem with the active metered port](../gateway/trusted-networks.md#check-an-active-usb-modem-on-linux) without reconnecting.

For [private QUIC nodes](../proxies/personal-nodes.md#use-a-private-quic-server), allow UDP to the node. Applications still use TCP 443. For Linux Wi-Fi with DHCP, [regenerate and install the service kit](../development/vpn-linux-tun.md#dhcp-sleep-and-portal-sign-in-in-one-session) to detect a changed source address behind the same gateway.

During [provider allowlist maintenance](../proxies/provider-allowlist.md#retry-verification-on-an-unstable-connection), `--retry-reads` can repeat an interrupted verification read. A changed plan ends the attempt without another write.

In Linux, [use an organization’s Kerberos proxy](../gateway/corporate-pac.md#pac-gateway) with a pinned PAC file. Check the proxy and direct exceptions before enabling all matching HTTPS names. A failed login blocks the request.

With [NetworkManager and mobile data](../gateway/trusted-networks.md#return-on-mobile-data-and-pause-at-home-on-linux), restrict a metered port to the current mobile connection. Confirm automatic return separately. When [Linux TUN recovery](../development/vpn-linux-tun.md#recover-after-a-network-change) is enabled, the supervisor also detects a completed sleep on kernels that expose the suspend counter. For [roaming within one Wi-Fi network](../development/vpn-linux-tun.md#wi-fi-roaming-with-an-active-linux-tunnel), regenerate and reinstall the service kit with `--pause-on-portal`.

On Mac, [use a reviewed profile for child processes](../gateway/app-routes.md#файл-desktop-на-mac). This path checks the process and socket before launch. The native Mihomo process rule failed on the tested Mac.

After refreshing a [Hiddify subscription](../vpn/vpn-subscription.md#check-an-import-in-hiddify), verify the actual list in the client. A successful command can still show the previous cached profile. Read the [Linux guard recovery limits](../development/vpn-linux-tun.md#five-consecutive-core-crashes-on-a-protected-gateway) before enabling the system tunnel.

For a private IKEv2 service on Mac, [inspect the separate Personal VPN app](../vpn/personal-vpn-macos.md#use-a-signed-app) with `host-vpn personal --app PATH --team-id TEAM`. It requires a provisioned build. Choose **Disconnect** before quitting if you want to stop the tunnel.

After reopening your encrypted Scrapoxy group, [assign clients to different accounts](../automation/migration-from-scrapoxy.md#assign-clients-to-different-accounts-on-one-protected-port). Keep one local port and give each client its own temporary credentials. A failure does not switch the account.

You can [test a running Mihomo server in isolated Linux](../phone/device-bundle.md#send-a-test-through-the-running-server) and [deliver measured regional DNS to local Mihomo](../vpn/vpn-subscription.md#deliver-a-measured-regional-dns-revision-to-local-mihomo). Remeasure and approve a changed DNS selection before refreshing the subscription.

In [Windows Kerberos settings](../gateway/corporate-pac.md#windows-kerberos-в-desktop), choose mutual authentication before reviewing the corporate proxy. A new [SOCKS5 UDP session](../proxies/personal.md#socks5-udp-for-one-service) still needs a fresh check even if the previous reply is visible.

If the network drops during a confirmed profile transfer, the [invitation page](../vpn/vpn-subscription.md#automatic-recovery-on-the-invitation-page) can retry that delivery once within 30 seconds. Keep the original tab open.

For Windows Kerberos, [require mutual authentication](../gateway/corporate-pac.md#взаимная-проверка-службы-и-многошаговый-обмен) with `--require-kerberos-mutual` in the CLI. On Linux you can [check the running Mihomo version](../phone/device-bundle.md#verify-the-running-mihomo-version-on-linux) with the owner’s PID and private configuration.

On a Linux host without home sharing, [pause the tunnel when a sign-in page is detected](../development/vpn-linux-tun.md#pause-on-a-captive-portal). This relies on NetworkManager and does not sign you in.

If activation stalls, [stop waiting and retry in the same tab](../phone/device-invite.md#если-связь-прервалась-во-время-активации). An integrated client can [recover a lost subscription response](../vpn/vpn-subscription.md#retry-a-lost-https-refresh) once within 30 seconds.

In [SSH profiles](../gateway/ssh-port.md#desktop-gateway), select the optional HTTPS check before confirming a connection. After a network change on [Linux with NetworkManager](../gateway/trusted-networks.md#returning-after-sleep-or-a-lost-route), the watcher normally waits for two matching readings before returning to a trusted Wi-Fi exit. A second return attempt within ten seconds needs three matching readings at least a second apart.

Test a local application rule on [Mac](../gateway/app-routes.md#автоматический-выбор-на-mac) or [Windows](../gateway/app-routes-windows.md). These diagnostics do not enable system routing.

After reviewing a Scrapoxy import, [open a private group on a fixed port](../automation/migration-from-scrapoxy.md#use-a-private-group-on-a-fixed-port-with-a-password). The port keeps one checked account until stopped. Copy the new password each time you start it.

To test local profiles on Linux, [compare two clients with one server](../phone/device-bundle.md#test-a-local-server-and-client-together) on loopback. On Windows, [check the installed service after sleep](../development/vpn-windows-service.md#sleep-wake-and-network-changes) before you resume work.

Open **Gateway → Proxy network check**. [Check my IP](../vpn/connection-review.md#check-my-ip-or-a-measured-exit) contacts ipify and proxycheck.io directly after confirmation. **Show measured exits** works offline. Checking a selected exit sends its IP to proxycheck.io. When both proxy and possible compromise are reported, Workbench pauses new connections through that exit in the common gateway and group ports for one hour across processes using the same data folder. Other processes pick up the pause on refresh. The salted IP hash and timestamps survive restarts. A report cannot identify an infected device.

Stop your personal port before [changing the corporate proxy or restoring a PAC backup](../gateway/corporate-pac.md#смена-и-возврат-в-desktop). For [client checks on a Mac](../phone/device-bundle.md#test-a-local-server-and-client-together), the local HTTPS test verifies the certificate presented by the proxy.

A Linux administrator can [restore active home sharing](../development/vpn-linux-tun.md#restore-active-home-sharing) after a short outage on the same connection. Sharing that you stopped manually stays off. On Windows, [use the reviewed regional DNS pair](../vpn/dns-lab.md#regional-dns-pairs-on-windows) only with both clients stopped.

After activating an invitation, [check the entire subscription](../vpn/vpn-share-tls.md#open-a-subscription-on-the-recipient-device) before copying or opening it. The limit is 1 MiB. A changed profile requires a new invitation. Client import remains a separate step. For an offline device bundle, [test each client and protocol](../phone/device-bundle.md#test-a-local-server-and-client-together) before saving.

If the [phone report](../vpn/vpn-share-tls.md#check-up-to-three-ports-on-the-same-server) loses its reply, tap **Send report again** in the same tab within 12 seconds of starting the check. The original server deadline still applies. For each unconfirmed port, Desktop shows whether the server received a valid request before the report.

After an interrupted activation, [try once in the same tab](../phone/device-invite.md#claim-retry) within 30 seconds from the first press. Keep the same IP address. In Desktop, [measure a signed DNS revision](../vpn/dns-lab.md#apply-a-signed-revision-in-desktop) before updating the two stopped clients.

On Windows, [compare the installed routes with your export](../development/vpn-windows-status.md#compare-your-windows-export). On a Mac with a signed system helper, [prepare and release the optional PF filter](../development/vpn-macos-service.md#optional-pf-filter) at a local console. It can block new connections after the tunnel stops. Existing connections may continue.

The experimental [Installed Windows tunnel](../development/vpn-windows-service.md#start-and-stop-from-desktop) requires an administrator-installed service and explicit confirmation. It affects all users. Its firewall rules can leave the entire computer offline after a crash or restart. Prepare the [private kit](../vpn/windows-tunnel-kit.md) and save the [local recovery instructions](../development/vpn-windows-service.md#local-recovery) before activation.

An administrator can enable [Linux tunnel recovery after a network change](../development/vpn-linux-tun.md#recover-after-a-network-change). The running service may reconnect through a different network. In Windows, [review the exact Kerberos service](../gateway/corporate-pac.md#windows-kerberos-в-desktop) before opening a corporate PAC port.

Open [Personal nodes](../proxies/personal-nodes.md#check-nodes-in-desktop) to test your own VLESS, VMess, Trojan, Shadowsocks AEAD, Hysteria 2 or TUIC v5 entries. Only a successful check can open the selected port. You can also [save an SSH profile in My proxies](../gateway/ssh-port.md#my-ssh-servers-in-my-proxies).

On a dedicated Linux gateway, [stop sharing while keeping the tunnel](../development/vpn-linux-tun.md#control-home-sharing-in-desktop). Restarting the tunnel can resume sharing. For a trusted metered port, [automatic return](../vpn/vpn-wake.md#events-and-limits) after Wi-Fi sign-in still requires a fresh check and prior authorization.

For a compatible Android client, check the Clash invitation before [downloading the private YAML file](../vpn/vpn-subscription.md#schedule-exit-updates-in-mihomo). A new invitation can use the same tab and needs its own activation. Revocation stops downloads. Remove the profile and cached exits on the device too. On Mac you can [test a client and server together](../phone/device-bundle.md#test-a-local-server-and-client-together) with temporary local credentials.

[Replace a personal port with a password-protected VPN port](../vpn/vpn-devices.md#open-a-password-protected-personal-port) after reviewing the connections that will close. A [Linux home gateway](../development/vpn-linux-tun.md#use-a-dedicated-home-gateway) requires an isolated wired segment, a local administrator console and a dedicated machine. Its guard can disconnect every user.

[Windows can resume the same personal port](../vpn/vpn-wake.md#events-and-limits) on an approved network after wake. A reported sign-in portal requires manual confirmation. On Linux, [startup protection](../development/vpn-linux-tun.md#enable-the-guard-at-boot) can interrupt all network access. Enable it only with access to a local console.

For a [personal PAC port](../gateway/corporate-pac.md#personal-pac-direct), approve each direct destination separately. Direct connections expose your local DNS lookup and outgoing IP. Use [OpenClash with fresh personal checks](../gateway/router-profile.md#follow-personal-checks-with-openclash) to update an approved profile.

To [prepare a Windows tunnel](../development/vpn-windows-status.md#export-a-personal-profile), choose Windows in VPN setup. Save a default route or a list of selected addresses. Start the compatible client separately and [check the routes](../development/vpn-windows-status.md#check-selected-ipv4-routes). For one authorized TCP service, the Windows CLI also supports [WireGuard](../gateway/wireguard-port.md#open-one-port-on-windows) and [OpenSSH](../gateway/ssh-port.md#windows-command-line).

In VPN setup, [open a password-protected port](../vpn/vpn-devices.md#open-a-password-protected-personal-port) for one checked personal access. For a Mac, [choose macOS when exporting](../development/vpn-macos-service.md#select-the-target-system). Installing the service requires a signed helper. In Linux, [verify a recent guard snapshot](../development/vpn-linux-status.md#verify-a-recent-firewall-snapshot) with `vpn-policy linux-status --verify-firewall`.

To route a Linux device through your HTTPS proxy, [prepare the profile and service pair](../development/vpn-linux-tun.md) from a local console. In VPN setup, use **Installed Linux tunnel** with administrator authorization. [Check both routes](../development/vpn-linux-status.md) before relying on them. Stopping the tunnel keeps the traffic block until you explicitly remove it. On a trusted network, you can separately [pause personal gateway recovery](../gateway/trusted-networks.md#temporarily-pause-the-port-and-automatic-return).

In **Sources**, choose [Show VPN setup for this session](../vpn/vpn-devices.md#save-a-personal-split-tun-profile). A confirmed reload opens the tools without starting a VPN. Select one checked account to save a split TUN profile. DNS goes directly to your TLS resolver. Other destinations stay outside the tunnel. After a [network change](../vpn/vpn-wake.md#events-and-limits), wait for a fresh route check before resuming the personal gateway.

[Test a UDP client on loopback](../development/network-lab.md#test-a-local-udp-client). A routine health poll keeps the current receive active. Changing the group or ending the session stops further replies.

In Gateway, [review a corporate PAC and start a personal port](../gateway/corporate-pac.md#запуск-из-desktop). For isolated Linux testing, see the [split TUN with DNS over TLS](../development/vm-lab.md#personal-split-tun-with-dns-over-tls).

[Pause your gateway at home](../gateway/trusted-networks.md#pause-at-home-and-resume-away), [manage a personal Windows VPN](../gateway/host-vpn.md#windows-desktop) or [limit one port to a corporate PAC](../gateway/corporate-pac.md#personal-pac-port). For an application without SOCKS support, [add a local UDP input](../vpn/vpn-devices.md#send-udp-from-an-application-without-socks-support) to a measured profile.

[Manage a saved personal VPN on Windows](../gateway/host-vpn.md#windows-cli) from the CLI, [compare rules for three trust classes](../vpn/vpn-policy.md#compare-the-three-trust-classes) and [review what happens after sleep](../vpn/vpn-wake.md#events-and-limits). The [regional DNS command](../vpn/dns-lab.md#save-a-regional-choice-for-desktop-and-mihomo) can prepare both clients after a fresh check.

A [measured UDP export](../vpn/vpn-devices.md#limit-a-udp-profile-to-one-application-port) can allow one port on your own echo server. A [Windows ownership check](../gateway/vpn-port-windows.md) only verifies local core authentication. A [local helper session](../development/vpn-helper.md#use-a-reviewed-local-profile) can verify the exact profile bytes before use.

In Gateway, [review one SSH port](../gateway/ssh-port.md#desktop-gateway), [import local PAC destinations](../gateway/corporate-pac.md#импорт-и-откат-в-desktop) into a stopped group or [compare browser observations](../vpn/vpn-leaks.md#browser-evidence). [Choose one encrypted DNS server](../vpn/dns-lab.md#prepare-desktop-and-mihomo-together) for the personal gateway and local Mihomo. Start each client separately after review.

In [Gateway → DNS Lab](../vpn/dns-lab.md#start-the-personal-gateway-in-desktop), select an eligible personal account and review the saved resolver fingerprint. Confirm the choice for this session. For an isolated Linux guest, you can separately [authorize one automatic restart](../development/vpn-lab-desktop.md#allow-one-automatic-restart). The host keeps its original routes.

To [use your own SSH server](../gateway/ssh-port.md#review-and-connect), review the host fingerprint and one approved TCP destination with `ssh-port`. Confirm ownership and set a separate password for the local SOCKS5 port. A listening port does not prove delivery to the service.

The Linux AppImage clears inherited Workbench settings. For [one UDP session](portable.md#pass-an-echo-key-to-one-appimage-session), use `--udp-echo-stdin` and supply the echo endpoint and key through a private pipe. Starting the app alone never launches the UDP check.

To [export your DNS selection for sing-box](../vpn/dns-lab.md#export-a-saved-selection-to-sing-box), provide your saved binding and client version. Confirm the preview digest before writing the new file and check it in the target client.

To [renew your UDP session](../proxies/personal.md#socks5-udp-for-one-service), confirm another measurement before expiry. The client, port, upstream IP and byte counters stay the same. A failed or late measurement grants no extra time.

For an HTTPS client without PAC, [start one temporary CONNECT port](../gateway/route-policy.md#use-one-connect-port-without-pac) in the group editor. Review each destination and approve the running ports. A direct route needs its own fixed IPv4 and port. Use this only on a trusted single-user computer. Other local processes can reach the same port.

In [Device subscription updates](../vpn/vpn-subscription.md#diagnose-a-failed-update-on-android-or-iphone), use the last request number to check whether the device tried again. Correct a declared version only after checking it on the device. You can revoke one link separately. On Linux, [a Wi-Fi sign-in page](../vpn/vpn-wake.md#events-and-limits) keeps delivery paused until connectivity returns and you approve it again.

In the [group editor](../gateway/route-policy.md#export-from-desktop), review the client routes, check the selected group and confirm each direct destination. Import the PAC file into a compatible client. The PAC depends on the client and the current group port. Do not rely on it as a firewall.

In [My proxies → SOCKS5 UDP for one service](../proxies/personal.md#socks5-udp-for-one-service), select the approved account in your encrypted file. Confirm the application address and lifetime before the live measurement. The port carries only UDP. Stop it before changing the account.

For [UDP to one service you own](../automation/proxybroker.md#relay-udp-to-one-application-on-your-own-server), use a separate personal SOCKS5 port and a verified echo service on that same IPv4 address. The client must supply its real UDP source port. This does not enable UDP for other applications automatically.

Use [`proxybroker find --judge URL`](../automation/proxybroker.md#select-a-saved-judge) with a private collection to require a saved echo from the exact service in the chosen profile revision. The filter makes no new request.

Use [`proxybroker find --dnsbl`](../automation/proxybroker.md#filter-by-saved-dnsbl-answers) to require existing clear answers from the chosen profile. It sends no new DNS requests.

On Linux, **Connect** points the browser at the VPN on every usual desktop. On XFCE and LXQt only Firefox follows, and the first page offers [two ways on for other browsers](../start/free-vpn-linux.md#connect-and-restore-settings). After a power cut the settings come back [at the next login](../start/free-vpn-linux.md#power-cut).

To use the **Gateway** page with [the settings of a Linux desktop](../gateway/system-proxy-gnome.md#linux-desktop), start a personal gateway with the system proxy off. Review the change before confirming. Programs may ignore these settings. Avoid editing proxy preferences while the session is active.

In the [private WireGuard panel](../gateway/wireguard-port.md#schedule-profiles-in-desktop), select a daily schedule, enter two to eight files and their UTC start times, then approve each pair. The displayed profile number changes on the same port. Reconnect long-lived clients if needed.

[Check a connection](../vpn/connection-review.md) through your own HTTPS observer before changing settings. [System proxy](../gateway/system-proxy.md) starts off and affects applications that honor the operating system preferences. To use APT or Docker CLI in new terminals, [review a shell profile](../gateway/dev-clients.md#activate-apt-and-docker-in-new-shells). For an activated device, [edit its subscription](../vpn/vpn-subscription.md#refresh-an-activated-device) and refresh it in the client.

To use your VPN or gateway in git, npm, pip, Docker, VS Code or an AI tool, run `proxy-workbench tools on`; `tools off` gives back what was there. [Proxy for developer tools](../automation/developer-tools.md). Also available: `tools docker` ([Docker](../automation/docker.md)), `tools scope` and `tools winhttp` ([PowerShell, WinHTTP and Excel](../automation/shells-winhttp-excel.md)), `tools check-proxy` ([HTTP 407 NTLM/Negotiate check](../automation/windows-proxy-407.md)), `tools emulator` ([Android emulator](../automation/android-emulator.md)) and `tools run --watch` ([see which hosts a program contacts](../automation/watch-ai-traffic.md)). Ready examples cover [Playwright, Selenium and Scrapy](../automation/browsers-and-scrapers.md) and the [keyless free proxy list](../automation/free-proxy-list-api.md).

In the rotating gateway you can enable safe-method retry (including `407`), view the saved paid-traffic counter ([gateway rotation](../gateway/gateway-rotation.md)) and keep images, video and fonts off the paid tier ([media budget](../gateway/media-budget.md)). Minimal [client examples in Java, C#, PHP and Puppeteer](../gateway/gateway-clients.md) are also included, and they work with a password-protected port too.

An owner can [let one phone choose a country](../phone/phone-control.md#choose-a-country) from approved exits for that device. The client must refresh its subscription after the change. To check a file before importing it, [verify it with your installed client](../phone/device-bundle.md#check-with-installed-clients).

In the [browser extension](../automation/browser-extension.md#optional-manual-ip-measurement), request an IP check only after selecting the group. Disconnecting clears the result. For [LAN access](../gateway/gateway-lan.md), use a separate password and check the selected network again after sleep or an address change.

To [run one trusted CI command](../proxies/allowlist-from-usage.md#run-one-trusted-ci-command), choose a stopped group and specify the allowed hostnames, byte limit and timeout. `allowlist-from-usage run` limits traffic through the temporary port. By default the rules exclude direct connections. For trusted HTTPS jobs on Linux, combine [process isolation](../proxies/allowlist-from-usage.md#require-private-networking-on-linux) and [destination checks](../proxies/allowlist-from-usage.md#require-a-public-dns-answer-for-each-tunnel) with `--strict-linux --public-dns`. This mode rejects plain HTTP forwarding.

To use a private WireGuard profile for one application on Linux or macOS, start a [dedicated port](../gateway/wireguard-port.md#use-several-profiles-or-existing-group-ports) from the standalone CLI or Python package. Approve exact destinations and connect to 127.0.0.1 with the temporary password. To [switch profiles on one port](../gateway/wireguard-port.md#switch-profiles-on-one-port), pair each file with one UTC start time. Reconnect long-lived clients after a change. System routes remain unchanged.

For one service, open [Gateway → Private WireGuard port](../gateway/wireguard-port.md#open-one-port-in-desktop) in Desktop. Review the file, address and lifetime before opening the port. The password appears only in this tab. Reloading hides it. Close the port explicitly when finished.

For a single PAC-aware client, [preview each destination](../gateway/route-policy.md#export-client-routes-to-a-local-pac) and confirm every direct route, including [your local devices](../gateway/route-policy.md#create-and-move-a-local-device-list). A block depends on client settings and an unused 127.0.0.1:9. Disconnect the PAC before stopping a group.

To [assign a different personal exit to each trusted network](../gateway/trusted-networks.md#choose-a-private-exit-for-each-trusted-network), remember the approved exits and confirm automatic return for the chosen networks. A change drops existing connections and retains the port number. On an unknown network, the port remains paused.

For a [regional DNS Lab selection](../vpn/dns-lab.md#run-a-regional-dns-selection), confirm the revision and the fingerprint of a previously checked local profile. The command leaves the operating system DNS settings unchanged.

In [DNS Lab](../vpn/dns-lab.md#save-one-selection-for-the-gateway-and-mihomo), one comparison selects a DoT or DoH server for both Mihomo and a [personal port](../automation/proxybroker.md#resolve-the-personal-proxy-over-dot-or-doh). Approve the selection separately in each client.

For a [separate personal port](../automation/proxybroker.md#start-a-personal-port-from-the-cli), quit Desktop and use `proxybroker serve --data DATA --list-accounts` to review endpoints and revisions locally. Supply the selected account, revision and `--confirm-owner` to start. Other processes on this computer can use the port.

**Linux.** When using [your own Tailscale exit](../gateway/tailnet-exit.md#linux-desktop), refresh the status after restarting the service. Manage a selection paused or resumed outside Workbench in Tailscale itself.

You can [let a phone stop and restart one device port](../phone/phone-control.md#stop-and-start-one-limited-personal-port) for up to five minutes. Clients must reconnect after a stop. Usage counters and deadlines still apply.

Use `ssh-port host --mihomo` to [prepare a manual Mihomo profile](../gateway/ssh-port.md#import-a-temporary-profile-in-mihomo) for one approved HTTPS service. Import `mihomo.json` as a complete profile and choose one of the two entries. Use `--check-subscription installed REQUIREMENTS` to verify it with the installed client before connecting to the server.

For `ssh-port host --sing-box` on macOS and Linux, [verify the exact subscription locally](../gateway/ssh-port.md#verify-the-subscription-before-sending-it-to-the-server) with `--check-subscription SING_BOX REQUIREMENTS`. Review the version, minimum and file digests. The additional `--confirm-client-check` approval runs the local check before SSH. If both paths must pass before you share the file, also select [`--check-nodes --require-all-nodes`](../gateway/ssh-port.md#review-start-and-stop) before review.

For a saved SSH host, add `--journal morning` to both launch commands. On Windows use Python 3.13 or newer for launch and an owner-only data folder on a fixed local drive. After an interruption, [recover the receipts](../gateway/ssh-port.md#recover-host-receipts-from-a-local-journal) with `--check-journal morning`. Confirm a read-only check for the unresolved sessions.

To [verify closure of several temporary sessions](../gateway/ssh-port.md#verify-several-host-sessions-after-a-disconnect), use `ssh-port host --saved NAME --check-closures FILE` for one saved host. After a lost reply, add `--retry-unconfirmed` with the last retry value and review the remaining sessions again.

For a temporary server you control, add `--sing-box` to both the preview and confirmation of `ssh-port host`. [Read the QR in sing-box for Android](../gateway/ssh-port.md#import-a-temporary-profile-in-sing-box-for-android), turn off automatic updates and confirm the import. The profile only covers the approved service. After shutdown, delete the local copy on the phone.

For several Linux USB modems on one plan, set [`group_max_bytes`](../gateway/trusted-networks.md#share-one-data-allowance-across-reviewed-ports) in the private JSON for `--start-ports`. When the shared allowance runs out, all ports stop. A pause keeps the amount already used.

On Linux, open **Trusted networks → USB modems on Linux** to [observe up to four active connections](../phone/usb-modems.md#observe-in-desktop). The review checks local bindings without sending data to the service. A different SIM, route or activation needs a new review.

After manually forwarding the phone port, choose [Check Android over USB](../phone/personal-vpn-android.md#verify-a-manual-forward-in-desktop) under **Sources → VPN setup**. Match the service with the phone screen and confirm one check. Desktop leaves the forward in place. Remove it when finished.

In [Mobile proxy over USB](../phone/personal-vpn-android.md#mobile-proxy-over-usb), lower **Limit, KiB** or **Time, s** to keep one allowance across interruptions. A new approval changes the session password. The original deadline and unused bytes carry over. The counter covers forwarded TLS data in both directions.

After [mobile data returns on Android](../phone/personal-vpn-android.md#after-a-mobile-interruption), remove the old USB forward. Confirm a fresh session on the phone and use the new port and password. On macOS an administrator can [pair a signed helper with a signed Desktop](../development/vpn-macos-service.md#pair-the-helper-with-signed-desktop) before installation.

To add several [DIRECT domain pairs](../gateway/country-routes.ru.md), enter your own domains separated by commas in **Your domain without www**. Review every proposed address. Sites reached directly can see your IP. Before exporting, check [changed trust decisions](../vpn/vpn-policy.md#understand-a-change-on-replay). If another app changes the [system proxy](../gateway/system-proxy.md), resolve the conflict and review the recovery plan again.

On [Android](../phone/personal-vpn-android.md#mobile-proxy-over-usb), wait up to ten seconds for mobile network confirmation. Losing that network ends the USB session. If a [profile download](../phone/device-invite.md) is interrupted, return to the original tab and use **Retry the same file** once within 30 seconds of starting the download, before activation expires.

</details>

<a id="api"></a>

## Read the local API

In **API Keys**, issue a read key for the collection you need. Supply it via the environment. The API port is separate from the gateway port. The example uses the default on a POSIX shell and keeps the key out of the URL and command arguments.

```sh
printf 'Authorization: Bearer %s\n' "${PROXY_WORKBENCH_KEY:?}" |
  curl -qfsS --noproxy '*' -H @- http://127.0.0.1:8765/v1/results
```

For HTTP 403, check the key's permissions and collection. For a lost response to a job submission, repeat the same request with its original idempotency key. [API guide and examples](../automation/api.md)

<details markdown="1">
<summary>API jobs, filters and automation</summary>

Compare up to eight sets of filters in [one read](../automation/api.md#compare-saved-matches-from-one-collection) using `POST /v1/collections/{id}/matches/batch`. Save the same JSON request and use `quick-find --data DIR --collection ID --cached-batch filters.json` for a local file. Both commands return groups in input order without contacting the addresses. After an interrupted local import, [repeat the original CLI command](../automation/resume-collection.md) to check the saved prefix and resume at the next line. [Windows staging](windows-run-inputs.md) requires a fixed drive with access control lists. In Desktop, use [Add filter](../proxies/quick-find.md#сравнение-фильтров) to compare up to eight selections from one snapshot and choose one for export.

[Stage a large private list](../automation/api.md#check-a-large-local-list) in chunks on the local POSIX API. Review the counts and submit the approved IDs to `/v1/checks/run`. The private files stay in the data directory. In Python, [resume a group watch](../automation/watch-jobs.md#resume-a-typed-union-watch-in-python) with `resume_matches`.

Use [`GET /v1/results?stable_only=true`](../automation/api.md#list-stable-proxies) with both result permissions to list entries with a stable history. For ProxyBroker scripts, [look up the most recent selection by address](../automation/proxybroker.md#look-up-a-queued-result-by-address). The same filter applies to `/v1/results/top` and `/v1/results/random` before the requested count is selected.

[Filter saved HTTP judge measurements](../automation/proxybroker.md#filter-by-saved-http-level) in ProxyBroker. The level describes a previous check of your own echo endpoint. The script parser accepts `--lvl` for private collections only. A Fresh JSON file has no judge records. Use [`read_match_union`](../automation/watch-jobs.md#read-a-typed-union-in-python) to read combined matches from Python. If a [streaming check is interrupted](../automation/run-stream-recovery.md) while closing a fully saved feed, resume skips that feed. Use [`watch_match_union`](../automation/watch-jobs.md#watch-a-typed-union-in-python) for updates until the quota is met or the jobs finish. [Import saved ProxyBroker text](../automation/proxybroker.md#reuse-a-saved-text-report) to select addresses independently of old verdicts.

To [review a country's asset mirrors](../proxies/region-presets.md#choose-asset-mirrors-by-country), use `region-presets asset-mirrors`. The signed recommendation needs a separate confirmation. Review the new download plan afterwards.

[ProxyBroker JSON reports](../automation/proxybroker.md#reuse-a-saved-json-report) can filter local results in `find` and `grab`. Only the addresses and ports are reused. Current measurements come from Workbench.

For [one list across several jobs](../automation/watch-jobs.md#wait-for-distinct-addresses-across-jobs), use `watch-jobs --snapshot-matches --until-unique N`. The client normally requests just N distinct addresses. Add [`--min-per-job M`](../automation/watch-jobs.md#require-a-minimum-contribution-from-each-job) to require at least M from each job. With `--sort latency` the client prefers lower delays while satisfying the quotas.

For two jobs, include `matches=true&until_unique=5&min_per_job=2` in the [API progress request](../automation/api.md#read-one-set-of-distinct-private-addresses). Use the results only when `union.ready` is true. For [latency ranking](../automation/api.md#require-time-left-before-selecting-a-job-result) add `sort=latency`. A [resumed search](../automation/run-stream-recovery.md#поведение-после-возобновления) keeps queued positions, including unfinished ones, and only fills the remaining slots.

Run [`watch-jobs --inspect-matches FILE`](../automation/watch-jobs.md#inspect-a-saved-wait-offline) to see how much time and how many requests remain after an interruption. Only a resume with the original key verifies the checkpoint.

For a joint wait across restarts, save [`--match-checkpoint FILE`](../automation/watch-jobs.md#resume-a-group-wait) with `--snapshot-matches --until-matches N`. Resume in the same workspace with `--resume-matches FILE` and the original order, key and limits.

For several jobs that must be ready together, use [`watch-jobs --snapshot-matches --until-matches 5`](../automation/watch-jobs.md#wait-for-every-selected-job) with each job ID. Output contains five current private addresses per job from a single snapshot. Check the exit code before using the list.

To compare private jobs at one moment, use [`GET /v1/jobs/progress?ids=A,B&matches=true`](../automation/api.md#read-private-matches-for-several-jobs-together). In the terminal, run [`watch-jobs --job A --job B --snapshot-matches --match-limit 20`](../automation/watch-jobs.md#take-one-private-snapshot) with your own IDs. This prints private addresses and exits. Use `--batch-matches` to keep watching.

For fresh results from a running search, add [`min_valid_seconds=60`](../automation/api.md#require-time-left-before-selecting-a-job-result) to `matches=true`. The server skips addresses with a minute or less left before selecting the first results. The [watch client](../automation/watch-jobs.md#select-by-remaining-lifetime) accepts `--min-valid-seconds 60` with `--matches`, including continuous output. For 2–50 private jobs, repeat `--job ID` with [`--batch-matches`](../automation/watch-jobs.md#follow-several-private-searches). Replace each job’s list separately. The output contains private addresses.

Use [`wait-profile`](../vpn/vpn-subscription.md#watch-one-refresh-after-a-core-or-profile-change) with a subscription revision and the earlier counter. Check `full` for a new complete write. A 304 or a completed write cannot prove that a phone imported the file.

To [continue a wait for fresh matches](../automation/watch-jobs.md#continue-an-interrupted-wait-for-matches), use `--match-checkpoint FILE` with `--until-matches`. After an interruption, replace it with `--resume-matches FILE`. Keep the key, filters and limits. The client reads a new snapshot within the original deadline.

For a private search in progress, use [`watch-jobs --matches --sort latency --max-latency-ms 150`](../automation/watch-jobs.md#select-by-measured-latency). The same controls work in [the API](../automation/api.md#poll-the-results-of-a-private-job). They change the returned list, leaving the job running with its original goal.

On your own signed requests, add `--diagnostics` when recording. Use [`owner-har --review-failures first.har second.har`](../proxies/owner-fetch.md#review-http-failures-offline) offline to distinguish proxy refusal from service responses and see the latest retry deadline.


Use [ProxyBroker --verify-ssl](../automation/proxybroker.md#require-verified-service-certificates) to require verified HTTPS measurements of the target. Recheck older entries without that evidence. For an unconfirmed Webshare request use [the saved history in Desktop](../proxies/provider-replacement.md#recover-a-standalone-request-in-desktop) to avoid submitting it twice.

After losing a Webshare submission reply, [verify the existing job](../proxies/provider-replacement.md#recover-a-lost-queue-reply) against a fresh list. Do not send a second replacement request. [HAR measurements](../proxies/owner-fetch.md#record-one-private-har) report response header, transfer and payload sizes separately.

[Open a result by ID](../automation/api.md#open-a-result-card-while-a-list-is-loading) with `read.results.detail`. In [ProxyBroker](../automation/proxybroker.md#match-any-verified-protocol-in-an-existing-script) use `--verified-types` with `find` or `grab` to select by measured capabilities.

To compare two approved ports, [open a signed test response in Chrome DevTools](../proxies/owner-fetch.md#inspect-a-signed-text-response-in-chrome-devtools). Recording requires a matching digest and separate consent.

For a [ProxyBroker server script](../automation/proxybroker.md#require-response-codes-and-stop-on-errors), set matching thresholds on the private port before running the script. Only plain HTTP status codes are visible. A rejected request is never replayed.

For [self-hosted Firecrawl and Crawl4AI](../automation/change-monitor.md#run-the-self-hosted-http-servers-with-compose), review the pinned server images and add `--compose-server` to an approved Desktop page check. Workbench retrieves the page through one personal port. The local API receives the verified HTML. For changedetection.io, [prepare the dedicated proxy file](../automation/change-monitor.md#native-changedetectionio).

To reuse an older Python consumer, [preserve ProxyBroker 0.3.2 output](../automation/proxybroker.md#keep-proxybroker-032-output) with `--legacy-output`. The adapter reads approved private results.

For a private job, [watch-jobs --matches --wait-s 12](../automation/watch-jobs.md#see-partial-results-of-one-private-search) can wait on an unchanged result. Use [owner-har](../proxies/owner-fetch.md#keep-and-repeat-several-verified-checks-in-one-har) for a private log of explicitly approved requests to your own test page. To [wait only for the first two usable results](../automation/watch-jobs.md#stop-after-the-first-n-current-matches), add `--until-matches 2 --min-valid-seconds 120` to a single-job `watch-jobs --matches` command. Use the private output only on exit 0. Exit 4 means the job ended below your target. The job and measurement cursor are unchanged.

To see addresses before a private search finishes, use [watch-jobs --job ID --matches](../automation/watch-jobs.md#see-partial-results-of-one-private-search) in a private terminal. The cursor file records positions only. Keep the printed addresses out of shared logs.

When [polling a private job](../automation/api.md#poll-the-results-of-a-private-job) with `matches=true`, send the last `ETag` unchanged in `If-None-Match`. A `304` keeps the previous sample and its original time. Check expiry before using each result.

For an approved test page, [check the diagnostic User-Agent](../proxies/owner-fetch.md#check-the-headers-on-your-test-service). To [match observed protocols](../automation/proxybroker.md#match-any-verified-protocol-in-an-existing-script) in a local script use `proxybroker run --verified-types`.

A [storage failure during a signed request](../proxies/owner-fetch.md#recover-from-a-storage-error) can leave a pending pause even after restart. Observe `Retry-After`. If the time is unknown, check with the service owner before continuing.

To reuse an existing ProxyBroker script, [keep shared arguments before find or grab](../automation/proxybroker.md#keep-a-shared-command-prefix). Use only local input files and allowed results.

A local page monitor can [keep one port across two trusted networks](../automation/change-monitor.md#keep-one-port-across-two-trusted-networks). Change networks between commands and use the new access ID with the existing state directory.

Run [a limited series of approved page checks](../automation/change-monitor.md#run-a-bounded-series) on Linux to save text revisions in changedetection.io. For a test service, [compare approved JSON fields in two HAR files](../proxies/owner-fetch.md#compare-verified-json-fields) offline. Use the same signed page, group and preset for both recordings.

A [streaming run](../automation/api.md#start-a-run) keeps a single queue limit across sources. Use [one metered browser port across trusted networks](../automation/mcp-status.md#keep-one-browser-port-across-trusted-networks) with the current access ID. The [Windows instructions](../automation/mcp-windows.md) cover Playwright MCP and Browser Use. Native Windows operation remains unverified.

For an approved personal port, [set the TCP backlog and HTTP connection mode](../automation/proxybroker.md#choose-the-tcp-queue-and-http-request-mode) before starting `proxybroker serve`.

[Reconnect a saved SSH profile](../gateway/ssh-port.md#reconnect-after-a-dropped-ssh-connection) after the old connection closes. When a personal TLS batch stops, Desktop can resume unfinished rows with fresh consent. A refusal from the service stops the batch. Use [saved receipts](../proxies/owner-fetch.md#review-a-session-offline) to find failures in an authorized session offline.

Read [older ProxyBroker queue fields](../automation/proxybroker.md#read-a-legacy-queue-report) or [connect an existing script to a personal port](../automation/proxybroker.md#serve-an-existing-personal-port) from the owning Desktop process.

[Stream checked records to multiple consumers](../automation/proxybroker.md#stream-a-collection-to-several-consumers) or [look up your latest delivery](../proxies/owner-fetch.md#look-up-the-latest-delivery-in-a-private-session) using a protected session file.

[Compare saved DNS answers](../vpn/target-health.md#compare-saved-dns-answers) with your own reference or [test an installed Playwright MCP](../automation/mcp-status.md#run-the-export-through-installed-playwright-mcp) on one approved page. For a fixed subscription, the owner API can [verify a client upgrade](../vpn/vpn-subscription.md#verify-a-core-upgrade-on-the-same-https-link).

[Review saved trust evidence](../vpn/vpn-policy.md#screen-a-batch-of-saved-measurements) before approving a route. The report grants no access. For your own test site, [record an agreed diagnostic response in HAR](../proxies/owner-fetch.md#record-a-verified-test-response).

[Test a Playwright MCP export in Chrome](../automation/mcp-status.md#test-the-playwright-mcp-export-in-local-chrome) before sharing it with a local client. Use [local lists with ProxyBroker](../automation/proxybroker.md#select-from-several-local-provider-lists) or [review proposed replacements](../proxies/provider-replacement.md#prepare-a-batch-of-proposals) without changing an account.

You can [compare one owned page through two groups](../proxies/owner-fetch.md#compare-two-approved-groups) or [prepare paused watches](../automation/change-monitor.md#prepare-paused-watches) for up to five pages. Review each route, limit and monitoring interval before enabling scheduled requests.

[Allow a private search over MCP](../automation/mcp-status.md#let-an-agent-check-its-own-collection) only for the chosen collection, profile, countries and traffic limits. For [Crawlee](../automation/crawlee.md#verify-live-desktop-accounting-on-loopback), assign levels to your own ports and check each device allowance.

Install the [Python and JavaScript Crawlee adapters](../automation/crawlee.md#install-the-local-packages). To [choose among free, owned and paid routes](../automation/crawlee.md#use-a-native-crawlee-configuration), approve each listener and set a byte ceiling for paid access. To watch a page you control, use [Docker Compose](../automation/change-monitor.md#run-the-converters-with-docker-compose).

[Continue a private search](../automation/api.md#continue-a-private-search-after-a-short-queue) with its remaining budget. For diagnostics, [repeat one authorized GET](../proxies/owner-fetch.md#repeat-one-recorded-get), [compare several pages on one host](../automation/change-monitor.md#check-several-pages-on-one-host) or [inspect a local ProxyBroker selection](../automation/proxybroker.md#inspect-a-local-selection).

To let trusted CI runners [fill a missing image through one private gateway](../development/oci-cache.md#allow-private-runners-to-fill-the-cache), pin the digest and client certificates and explicitly approve the shared budget. Offline serving remains the default.

For repeat [private searches](../proxies/quick-find.md#поиск-через-локальный-api), use the same request and key. To check a page you control, [select an approved Desktop listener](../automation/change-monitor.md#select-the-approved-port-through-desktop) or [choose a Crawlee tier before the session](../automation/crawlee.md#choose-an-approved-tier-before-a-session).

[Read progress](../automation/api.md#read-progress-and-decide-what-to-do-next) with `?progress=true`. MCP can [save an exact count](../automation/mcp-status.md#export-an-exact-count-without-showing-addresses-to-the-client) from an approved private job. For a service in LXC, [check which version actually started](../gateway/proxmox.md#как-проверить-результат-обновления).

[Install the four nodes for self-hosted n8n](../automation/n8n.md#install-the-community-nodes) with npm or a local archive. The [n8n Private Find node](../automation/n8n.md#find-approved-endpoints-by-country) handles API timestamps between two clock ticks. Expired results still fail validation.

[View the country recorded at check time](../automation/api.md#recorded-exit-geography). [Read several private queues together](../automation/api.md#continue-a-private-search-after-a-short-queue) and [authorize each HTTPS origin in an MCP run](../automation/mcp-status.md#require-the-owners-local-robotstxt-rules).

[Preview the next private queue](../automation/api.md#continue-a-private-search-after-a-short-queue) using `advance_from`. For a signed GET, a [temporary receipt tag](../proxies/owner-fetch.md#match-an-exit-to-a-receipt) can compare the addresses reported by your service.

[Read several job counters in one request](../automation/api.md#poll-several-jobs-in-one-snapshot). In ProxyBroker, [require evidence of every requested protocol](../automation/proxybroker.md#require-verified-protocols) with `--strict` on a private collection.

[Serve an approved listener in a legacy script](../automation/proxybroker.md#serve-an-existing-personal-port) or [reuse one Crawlee session](../automation/crawlee.md#reuse-one-desktop-session). Check a [private OCI manifest](../development/oci-cache.md#check-one-approved-manifest-from-the-runner) before a build. The [Home Assistant panel](../automation/home-assistant.md#setup-check) separates setup issues from API failures.

[Filter saved ProxyBroker results](../automation/proxybroker.md#filter-by-an-existing-address-list) by your own list, [compare two approved GETs](../proxies/owner-fetch.md#record-and-compare-with-the-local-client) or [compare a page with the last successful check](../automation/change-monitor.md#compare-with-the-last-successful-check). MCP checks [local robots rules](../automation/mcp-status.md#require-the-owners-local-robotstxt-rules) when resuming. On Mac, [curl_get](../gateway/app-routes.md#запуск-системного-curl-на-mac) binds a single request to a verified client.

In [ProxyBroker](../automation/proxybroker.md#read-a-private-collection-directly), use `--max-latency-ms` and `--sort latency` for fresh measured results. For a single page you own, [Crawlee can use the approved local port](../automation/crawlee.md#read-the-approved-port-from-desktop). A [Firecrawl converter](../automation/change-monitor.md#firecrawl) can compare page content offline after the approved request.

Use [proxybroker scopes](../automation/proxybroker.md#read-a-private-collection-directly) to choose an existing collection and profile. Supply their revisions to read fresh results without exporting a JSON file. Repeat the selection after a revision changes.

A local script can [report an incomplete response](../proxies/owner-fetch.md#report-an-incomplete-response) to the signed GET API. Enable feedback at startup, request a receipt and return it within two minutes. This pauses the service for at least five minutes and sends no extra GET.

For one signed GET to your service, [choose a named preset](../proxies/owner-fetch.md#named-request-presets) before comparing HAR files. Use the same page and request settings. For [an existing ProxyBroker script](../automation/proxybroker.md#run-an-existing-script), choose a trusted local script and a fresh export of your own results. The script runs with your normal Python permissions.

A service pause on [your signed GET](../proxies/owner-fetch.md#read-the-response) survives a Desktop restart. Respect the local Retry-After header across pages of that service. When viewing [filtered results](../automation/api.md#page-through-a-filtered-result-list), keep the same filters to reuse the current index.

[Private search](../proxies/quick-find.md) uses existing per-address indexes to avoid reading the entire access history on each refresh. If a provider limits requests, check the next retry time before refreshing. A missing live device counter is shown as unavailable.

To read fresh results without starting another check, use [the saved matches endpoint](../automation/api.md#read-saved-private-matches) or add `--cached-only` to `quick-find`. For example, `--min-valid-seconds 120` keeps results with more than two minutes of validity left. A short list does not trigger a retry.

When polling the same selection, send its previous `ETag` in `If-None-Match`. Keep the original data on a 304. For your own service, you can [allow another connection attempt to the local gateway](../proxies/owner-fetch.md#optional-connection-retries) before sending a request.

To [page through filtered results](../automation/api.md#page-through-a-filtered-result-list), keep the filters unchanged between pages. For a service you control, you can [record one redacted HAR](../proxies/owner-fetch.md#record-one-private-har) with separate approval at startup and in the request.

A [search of saved measurements](../proxies/quick-find.md#получить-только-готовые-результаты) can return the requested number without another live check. If a job pauses with its request budget exhausted, [resume the same job](../automation/run-stream-recovery.md#поведение-после-возобновления) to settle the queue without raising the limit.

To [share an MCP budget](../automation/mcp-status.md#share-one-agent-budget-across-restarts) across processes for a single agent, create the file once with `--init-budget` and use the same path for `--budget-file` in each process. Restarting does not renew the byte allowance.

To check the remaining allowance without starting the server, run `proxy-workbench mcp-status --budget-status FILE` with an absolute path.

For a fixed MCP job, add `--run-robots` to `--allow-run` and [save local rules](../automation/mcp-status.md#require-the-owners-local-robotstxt-rules) for your service. Workbench reads them again on resume. This setting does not control an external browser.

To [cancel the approved MCP run](../automation/mcp-status.md#cancel-the-approved-run), start the server with `--allow-run` and `--allow-cancel`. The client calls `cancel_run()` without a job ID. The same key needs permission to read and control that job.

To [monitor one page you control with Crawl4AI](../automation/change-monitor.md#crawl4ai), confirm the host and ownership marker. The private gateway retrieves the page. A local container processes the verified response without network access.

A key restricted to specific pools now sees the same jobs on the [dashboard](../automation/api.md#list-jobs-for-a-status-dashboard), on individual job pages and in result streams. The same scope applies to control requests. For an offline selection, use a [saved JSON report or page](../automation/proxybroker.md#reuse-a-saved-json-report) to narrow the current results.

To [inspect a staged upload offline](../development/stage-inputs.md#check-progress-offline), repeat the confirmed `stage-inputs` command with `--status`. For estimates across several runs use [`watch-jobs --eta`](../automation/watch-jobs.md#follow-run-forecasts). If a private check pauses, [review availability by service](../automation/api.md#inspect-a-private-interruption) before resuming.

With `matches=true` on a single job or a batch, add `stable_only=true` to [keep stable results](../automation/watch-jobs.md#select-stable-addresses-from-saved-checks). In `watch-jobs` use `--stable-only`. A saved history can expire before a measurement does. Refresh at `history_until`, even when no rows matched.

For an existing trusted server script, include [`--script` and its arguments](../automation/proxybroker.md#launch-a-server-script-from-the-cli) in both the offline review and the confirmed `serve` command. Review imported code separately. The script runs with your permissions and access to the open vault.

In a trusted script launched by `proxybroker run`, [reuse the original argument groups](../automation/proxybroker.md#reuse-argument-groups-in-your-own-parser) for your own `argparse` commands. They can select previously saved records and write a new report. Parsing `serve` settings starts no listener.

Use [`proxybroker preflight --check-files`](../automation/proxybroker.md#check-and-pin-local-filters) to match one authorized account against your local lists. Supply the returned digest with `serve --confirm-preflight`. A detected file change stops this port.

For a [personal listener requiring POST](../automation/proxybroker.md#require-a-personal-post-check), start with a verified GET in **My proxies**. Only on a safe test URL you own, review `proxybroker post-check` and explicitly approve one empty POST. It can change server state. `serve --post` reads the saved result and never repeats the POST.

Use [`proxybroker --verify-ssl serve`](../automation/proxybroker.md#require-a-verified-https-check-before-serving) after checking your service in **My proxies**. The latest GET on the selected file account must have returned 200 with a verified certificate and hostname. The check is local and never replays the request.

Use [a scoped `ProxyPool`](../automation/proxybroker.md#use-the-first-result-before-the-queue-is-complete) in a trusted local script to read the first matching result while other batches are pending. Keep the producer and consumers inside the block and wait for them before treating the selection as complete.

To [check a ProxyBroker command](../automation/proxybroker.md#check-a-serve-command-before-migration) without starting a listener, run `proxybroker preflight -- proxybroker serve --types HTTP --port 8181`. Resolve any incompatible options before using the actual listener.

For [one previously measured HTTPS POST](../automation/proxybroker.md#read-a-verified-https-post), use `proxybroker --verify-ssl find --post` with your own private profile. The method and certificate must match the original observation. The adapter sends no requests.

Use [`proxybroker find --post`](../automation/proxybroker.md#filter-by-a-saved-post) only for private collections with a saved, approved HTTP POST from a Python profile. This reads evidence locally. The adapter sends no POST and accepts no body or credentials.

For a large private collection, submit [overlapping country and protocol filters](../proxies/quick-find.md#пересекающиеся-фильтры-по-протоколам-и-странам) together. In a saved batch, an all-protocol group can share its read with HTTP or SOCKS5 groups. Each group keeps its own selection limit.

For several filters on the same personal collection, use [`quick-find --cached-batch`](../proxies/quick-find.md#сравнить-несколько-фильтров-из-файла). Matching groups can share an ordered list within one snapshot. Each keeps its own `max_items`, `want`, thresholds and `stable_only` setting.

Use the same [stability filter](../proxies/quick-find.md#выбрать-только-стабильные-адреса) for long histories. The CLI and local API can stop reading older verdicts once a failure decides the result. They still check tied timestamps, visibility and history limits.

To [filter private matches by stability](../proxies/quick-find.md#выбрать-только-стабильные-адреса), add `--stable-only` to `quick-find --cached-only` or `--cached-batch`. In the API, use `stable_only=true` or enable the option per group. An incomplete history can leave the list short.

With [several prepared TXT files](../automation/run-stream-recovery.md#несколько-подготовленных-txt), resume the original upload or job. Before skipping a finished file, the service checks access and every byte again. It verifies large completed files in 256 KiB blocks, including older checkpoints. Files still needed for parsing use a full verified copy.

If several [staged TXT lists overlap](../automation/run-stream-recovery.md#если-списки-пересекаются), resume the original job. The worker keeps distinct saved addresses across committed batches. After an interrupted database transaction check the remaining byte budget before continuing.

For prepared TXT inputs, [allow for a repeated read](../development/stage-inputs.md#allow-for-a-rolled-back-batch) with `--retry-parts 1` before creating a job. After an interruption check `stage-inputs --collection ID --run-budget JOB`. This shows the actual balance and any shortage. It cannot change the approved limit.

Use [`digest=true&recurrence=true`](../automation/api.md#trace-recurring-private-https-failures) for a private job or up to 20 job IDs. With `watch-jobs`, add `--recurrence` to `--snapshot-digest` or `--digest` to follow the same failures across checks.

After a shared refusal on a service you operate, [review a retry in the local API](../proxies/outage-retry.md#retry-from-the-local-api). Use `outage-retry-plan` to inspect the exact entries and remaining limits. Confirm once with `outage-retry` and preserve the idempotency key for a lost reply.

If a write failure pauses a check with `E_DATA_WRITE`, review [saved results and remaining limits](../proxies/outage-retry.md#confirm-once-and-follow-the-result) before resuming. Requests already sent still count.

In **My proxies**, if a manual check stops during a DNS lookup, [continue the unfinished entries](../development/personal-check-performance.md#continue-while-an-earlier-dns-lookup-is-still-running) once any service delay has elapsed. A late DNS answer cannot change saved results or start a connection.

For a repeated failure, open the private job in **Explain HTTPS queue** or run `service-evidence --digest --job-id JOB_ID --data ./data`. The [saved direct results](../vpn/target-health.md#compare-saved-direct-results-for-the-same-failure) show how the same service responded at the time. This review sends no requests.

For [a private check with an exact request limit](../proxies/outage-retry.md#confirm-once-and-follow-the-result), read `passed` and `progress.unfinished` alongside the job state. A completed queue can consume the last request and still have zero working entries.

In [`stage-inputs`](../automation/api.md#stage-files-from-the-terminal), repeat `--input FILE` in order. Check the offline preview, then use `--confirm SHA256 --resume FILE` to prepare the list on the loopback API. After a lost reply, repeat the same command with the same checkpoint. Submit the returned IDs separately when ready.

To [compare progress](../automation/run-stream-recovery.md#проверка-прогресса-в-desktop), open **Pools and schedules → Jobs and their progress**, check **Compare** on 2–8 runs on the same page, then click **Compare forecasts**. Click again to refresh. **Progress** on one run shows the saved TXT position and any byte shortfall.

Use [`eta.staged.eta_read_s`](../automation/api.md#estimate-remaining-work) for the time left to read the TXT parts. Check `budget_shortfall_bytes` before resuming. Checks and input processing can run at the same time.

When you refresh a [partly changed API ranking](../development/api-results-performance.md#when-only-some-measurements-change), keep publishing the full set. Unchanged sections can load faster. If a companion file fails verification, restore the original file and retry the read.

To [read the same HTTPS diagnoses from the terminal](../automation/watch-jobs.md#read-saved-private-https-digests), run `watch-jobs --job ID --snapshot-digest`. Repeat `--job` for up to 20 IDs. Use `--digest` to follow changes and stop with Ctrl+C.

For one service in an interrupted private job, [read the original positions](../automation/api.md#read-interrupted-paths-for-one-service) with `GET /v1/jobs/{id}?digest=true&path_service=2`. To [receive the whole list](../automation/watch-jobs.md#read-interrupted-paths-for-one-service), use `watch-jobs --job ID --snapshot-paths 2`. Service numbers start at 1.

After a ranking refresh, keep your [usual API query](../development/api-results-performance.md#different-measurements-on-each-row). Individual timestamps and latency readings use the same response fields and freshness rules.

When a [whole ranking changes](../development/api-results-performance.md#when-every-address-changes), the API can reuse identical measurement fields within the new file. Keep publishing complete rankings and using the existing request parameters.

For [repeated HTTPS reports](../development/api-results-performance.md#polling-private-https-digests), keep the same set of job IDs and the same key. The API can reuse individual measurements while rechecking access and deadlines on each request. For small queues the reader also avoids a second read of each changed measurement. Comparing all queues still has a cost.

To [explain up to 20 private HTTPS queues](../automation/api.md#explain-saved-private-https-checks) in one request, use `GET /v1/jobs/progress?ids=ID1,ID2&digest=true`. The key must allow job and detailed result reads. A row with status 404 has no visible diagnosis.

For several paused jobs, use [`watch-jobs --snapshot-recovery`](../automation/watch-jobs.md#inspect-recovery-for-several-jobs) with a `--job` for each ID. To follow changes, use `--recovery`. A shared delay can keep work on hold after the displayed deadline. Neither command starts a check.

In [job progress](../automation/api.md#poll-several-jobs-in-one-snapshot) or [`watch-jobs`](../automation/watch-jobs.md), use `staged.bytes_remaining` for the amount of TXT left to read. `candidates_remaining` counts input rows after deduplication within each file. Older lists can omit it. Read the queue separately to see how many checks finished.

When [checking staged TXT files](../automation/api.md#check-a-large-local-list) with `check_as_collected`, resuming the job verifies the file again and skips the saved prefix without charging its bytes twice. Keep filters unchanged when [paging through stable results](../development/api-results-performance.md). In Python, [acknowledge a result](../automation/watch-jobs.md#acknowledge-processed-updates-in-python) by returning `True` from the asynchronous handler after saving the result. If the process stops between saving and recording the acknowledgment, the same result can arrive again.

</details>

<a id="export"></a>

## Export results

In **Results**, apply filters first and review the count. Choose TXT for one address per line, CSV for a table or JSON for another program. Exported files are snapshots. Check freshness again before using an old file. Keep credentials, private lists and diagnostic reports out of public issues.

To export existing measurements again without a new check, use the same directory as before.

```sh
proxy-workbench export --data ./my-run --top 20 --sort quality
```

The button **To an antidetect browser** [prepares proxies for AdsPower, Dolphin{anty}, Octo Browser and others](../gateway/antidetect.md): as a file or through the browser's API. In the CLI use `antidetect`.

The proxies you have found can be saved as a file for 3proxy, Squid, nginx, Glider, Xray, ProxyChains, Surge, Quantumult X, Playwright, Prometheus, ZeroOmega, curl, Telegram or Markdown. Choose the program in **For another program** next to the buttons **TXT**, **CSV** and **JSON**, and the window shows which proxies are in the file and why the others are not. The command `proxy-workbench get --format squid` gives the same file. [A file for your program](../proxies/export-formats.md), and also [a table on a schedule and a command after the export](../proxies/scheduled-export.md).

<details markdown="1">
<summary>Other formats and sharing settings</summary>

[Use a CSV header from your client](../gateway/group-csv.md#use-a-clients-csv-header) to set the local port column order. You can [prepare an Android pool](../proxies/personal-nodes.md#export-a-checked-mix-of-files-and-subscriptions-in-desktop) with up to eight HTTPS services. Each chosen node must pass them all again. For saved exchanges, [replay one entry from a series](../proxies/owner-fetch.md#replay-one-entry-from-a-series) offline. Use [`region-presets prepare`](../proxies/region-presets.md#prepare-a-country-for-checks-assets-and-dns-lab) to review regional checks and DNS before replacing the mirror list.

In **Paired check history**, [filter the latest two IPv6 runs](../proxies/personal-history.md#download-rows-confirmed-in-the-last-two-runs) for each login. The comparison needs matching measurements in this session. You can also [replay a verified HAR exchange offline](../proxies/owner-fetch.md#replay-one-exchange-offline) into a new file. For a single site, [export matches confirmed twice over both IP families](../proxies/personal-history.md#download-proxies-that-reached-the-same-site-twice-over-both-families). [Download a verified response in Desktop](../proxies/owner-fetch.md#replay-and-download-in-desktop) to a private folder. For a group of recipients, [check a separate client version for each](../phone/device-bundle.md#check-different-upgrades-of-the-same-client). From the encrypted file, [export the last two dual-family runs in CLI or Python](../proxies/personal-history.md#export-two-dual-family-runs-from-the-cli-or-python). To [verify a saved trust decision](../vpn/vpn-policy.md#save-and-verify-a-batch-decision), keep the original inputs and an independent reference digest.

Add [your checked MTProto entries to a SOCKS5 page](../gateway/telegram-profile.md#add-mtproto-to-the-desktop-page). Protect the downloaded HTML like a password file. When [reissuing device bundles](../phone/device-bundle.md#reissue-different-selections-after-an-update), approve new omissions separately for each recipient.

[Download an Android pool from combined files and subscriptions](../proxies/personal-nodes.md#export-a-checked-mix-of-files-and-subscriptions-in-desktop) in Desktop. **Encrypt the Android pool (pool.pwb)** is enabled by default; plaintext `pool.txt` is available after explicitly turning it off. Keep the file private. For a [different selection per client](../phone/device-bundle.md#keep-a-different-selection-for-each-client), use `device-bundle --require-client-matrix --per-client-subsets` and approve omissions separately.

Use [signed installation instructions](../phone/device-invite.md#signed-install-guides) on the invitation page. In 3.2.0 they are checked again before printing or saving a PDF. From a phone, [repeat the IPv4 check on one link](../vpn/vpn-share-tls.md#repeat-on-one-link-and-save-a-local-report) up to three times. For URI lists, [approve each unsupported `socks5h` row](../phone/device-bundle.md#approve-individual-uri-omissions) before leaving it out. The remaining rows must pass all selected client checks. You can [export checked Trojan rows from files and subscriptions](../proxies/personal-nodes.md#export-a-checked-mix-of-files-and-subscriptions-from-the-cli) to one Android pool. The CLI requires `--encrypt-android-pool` for `pool.pwb`; otherwise it saves plaintext `pool.txt`. Keep the file private. It contains credentials and carries no destination rules.

In **Sources → My proxies**, select checked personal SOCKS5 entries and choose [Telegram QR](../gateway/telegram-profile.md#desktop). The saved HTML exposes logins and passwords. Keep it private. For [signed regional updates](../proxies/region-presets.md#update-several-countries-together), repeat `--country` for each country you need.

[Download client requirements](../vpn/vpn-subscription.md#compare-core-versions-for-all-active-subscriptions-offline) and use `vpn-compat` to check the declared versions offline. For Telegram, [combine checked SOCKS5 and MTProto links](../gateway/telegram-profile.md#combine-checked-socks5-and-mtproto) in a private page. Its QR codes contain credentials.

[Reissue several client bundles](../phone/device-bundle.md#reissue-several-bundles-together) under a new folder with one approval. In **Results**, [compare verified JSON fields](../proxies/owner-fetch.md#compare-verified-json-fields-in-desktop) in two local HAR files without repeating the requests.

[Verify saved bundles](../phone/device-bundle.md#verify-the-files-before-handoff) offline with `--verify-files` and the original manifest digests before sending them. You can also [reuse a ProxyBroker text report](../automation/proxybroker.md#reuse-a-saved-text-report) as a filter on current local results.

Use **Results → Owner HAR journals** to [review one saved series or compare two](../proxies/owner-fetch.md#review-saved-journals-in-desktop). After assigning local DNS, [reopen the delivery receipt](../vpn/vpn-subscription.md#reopen-a-dns-delivery-receipt) in the same listener session to check which files were sent.

In [paired IPv6 checks](../proxies/personal-history.md#check-a-site-and-a-separate-ipv6-echo), select rows under the site, exit or combined filter. Confirm any plaintext credential export separately. Use the [verified JSON journal](../proxies/owner-fetch.md#keep-verified-json-in-desktop) only for test responses whose exact digest you know.

Keep the same files and order to [export selected personal nodes](../proxies/personal-nodes.md#export-selected-rows-from-several-files). The export can contain credentials. For your own signed requests, an optional [Desktop HAR journal](../proxies/owner-fetch.md#keep-a-diagnostic-journal-in-desktop) collects up to 100 explicitly approved observations. Export it before closing the app.

For a saved [IPv6 check](../proxies/personal-history.md#export-completed-site-and-echo-matches), choose `--require exit` or `--require site` to filter on one observation. The default requires both. Use [`owner-har`](../proxies/owner-fetch.md#compare-stability-and-speed-offline) to compare the success rates and median times of two saved series without sending requests.

Before a saved SSH batch, use [`ssh-port estimate --quote FILE`](../gateway/ssh-port.md#estimate-monthly-vps-costs) with your own rates. The [signed domain list](../development/asset-catalog.md#select-a-signed-domain-blocklist) can also be selected for offline policy or DNS export.

Match [private SOCKS5 setup links](../gateway/telegram-profile.md#import-your-own-socks5-links) with `telegram-profile --socks-links FILE` and the original saved checks. For a [bundle for several clients](../phone/device-bundle.md#require-every-client-to-pass-in-offline-ci), `--require-client-matrix` stops delivery if a required check is missing or fails.


For an [Android pool](../phone/personal-vpn-android.md#export-from-workbench), choose previously checked Trojan rows, review their order, confirm the required consents and approve a fresh check. In Desktop, **Encrypt the Android pool (pool.pwb)** is enabled by default; plaintext `pool.txt` is available after explicitly turning it off. In the CLI, pass `--encrypt-android-pool` for `pool.pwb`; otherwise it saves `pool.txt`. The export omits desktop destination limits. Transfer the file privately and delete copies after import.

For devices on this computer you can [approve one measured DNS revision for several subscriptions](../vpn/vpn-subscription.md#approve-one-dns-revision-for-several-local-subscriptions). To export a private snapshot on a local schedule, see [Gitea Actions](../automation/export-events.md#schedule-a-private-snapshot-with-local-gitea-actions).

On Linux, use [Open in Clash](../vpn/vpn-share-tls.md#open-a-subscription-on-the-recipient-device) after checking the subscription. Refresh it in the client. Revoking the address does not delete the saved profile. A [regional DNS update in sing-box](../vpn/vpn-subscription.md#deliver-a-measured-regional-dns-revision-to-local-sing-box) requires a fresh measurement and approval.

After [restoring a ZeroOmega backup](../gateway/omega-profile.md#restore-your-previous-route), select your previous profile again. Restoring settings can leave the browser on the system proxy.

For a verified personal node, [export a password-protected local port](../proxies/personal-nodes.md#export-a-local-port-for-mihomo-or-sing-box) for Mihomo or sing-box. Keep the output directory private. Check the client with the single approved service.

In **Rotating Gateway → Group ports**, [export local HTTP ports as CSV](../gateway/group-csv.md). Match the column order and delimiter to your client. The file contains no passwords.

Before [refreshing a regional sing-box profile](../vpn/dns-lab.md#update-a-regional-sing-box-profile), save the previous revision and digests. Review the new preview before replacing the local file.

To [schedule private GitHub snapshots](../automation/export-events.md#schedule-a-private-github-snapshot), use `export-events github-workflow` with a list of your own approved addresses. Generating the workflow is offline. Only install it on a trusted runner for a private repository. Its commits retain addresses even after expiry.

For a one-time transfer, [create a private Git bundle](../automation/export-events.md#transfer-one-private-snapshot-offline) with the selected local group ports. Keep the unencrypted file private and check its expiry.

For a successful private node check in **Results**, [download a split TUN profile](../proxies/personal-nodes.md#download-from-desktop). To share your own SOCKS5 settings with your phone, [export a Telegram page from the encrypted file](../gateway/telegram-profile.md#export-from-the-encrypted-file). Keep both files private. The page and its QR codes contain plaintext credentials.

[Export personal IPv6 matches](../proxies/personal-history.md#export-ipv6-matches-for-your-program) from the stopped encrypted vault after checking both the exit and the target. An export with credentials contains plaintext secrets. For local port snapshots, [resume the same Git history](../automation/export-events.md#continue-the-same-history) after checking the previous commit.

For a running personal gateway, choose **Gateway → Developer tools → ZeroOmega** to [download the backup](../gateway/omega-profile.md#download-from-desktop). Save your original extension settings first. Restoring the file replaces them. To keep scheduled snapshots of local ports, [create a separate private Git repository](../automation/export-events.md#private-git-repository-of-running-group-ports).

For an activated Clash link, [review installed Mihomo](../vpn/vpn-subscription.md#check-the-installed-mihomo-core-from-desktop) before pinning its profile. A change to the selected exits pauses delivery until the next check. This cannot verify the phone’s version.

Add a port to a [copy of your ZeroOmega settings](../gateway/omega-profile.md#add-a-gateway-to-your-existing-settings). The separate [single-address TUN export](../proxies/personal-nodes.md#export-a-split-tunnel) contains node credentials. Keep that folder private.

Use a separate local Git repository to [share aggregate reports](../automation/export-events.md#publish-reports-to-a-local-git-reader). To [install or update a community profile](../proxies/profile-gallery.md#local-sync), obtain the approved commit from the moderator.

To [serve an approved profile to one router](../gateway/router-profile.md#serve-one-router-over-https), use a private HTTPS address and name the router's IP. Keep the URL file private. The host needs current checks. Windows requires [owner-only TLS files](../vpn/vpn-share-tls.md#windows-setup).

[Reissue a private bundle](../phone/device-bundle.md#reissue-a-checked-bundle) for compatible installed clients in a new directory. The old bundle stays intact.

On Windows with Python 3.13 or later, keep [periodic snapshots of running group ports](../automation/export-events.md#periodic-private-snapshots-of-running-ports) on a private local drive. Approve a new session after a port restarts.

[Save several authorized measurements in one HAR](../proxies/owner-fetch.md#save-several-checks-in-one-har) with `owner-har --timeline`. To append a new measurement, pass the previous file with `--before` and select a fresh output file.

[Save one queue](../automation/proxybroker.md#save-a-queue-to-a-new-file) with `proxybroker find -f txt -o addresses.txt` and your input options. To replace a regional DNS pair, [stop both clients and approve the new revision](../vpn/dns-lab.md#refresh-a-saved-regional-pair).

[Refresh a router file](../gateway/router-profile.md#follow-my-proxies-without-re-exporting-checks) from personal measurement history. [Check profiles for several clients](../phone/device-bundle.md#check-several-saved-profiles-with-a-server-snapshot) against one saved server snapshot.

[Save one Podkop outbound](../gateway/router-profile.md#save-a-podkop-outbound-directly-from-vpn-setup) in VPN setup. For an encrypted DNS profile, [check the export in your installed sing-box](../vpn/dns-lab.md#check-the-dns-profile-with-an-installed-sing-box).

[Confirm exact DIRECT names for local subscriptions](../vpn/vpn-subscription.md#allow-exact-direct-exceptions-on-a-local-subscription) separately. [Check device delivery](../phone/device-invite.md#как-читать-проверку-подключения) after activation or [export one Podkop outbound](../gateway/router-profile.md#prepare-a-podkop-outbound-from-the-cli) for a router.

In VPN setup, [choose two private HTTPS proxies in order](../vpn/vpn-devices.md#use-two-personal-https-proxies-in-order). The saved Mihomo profile permits just one checked hostname on TCP port 443. Keep the downloaded file private.

[Recheck a saved bundle](../phone/device-bundle.md#recheck-a-saved-bundle) after a client upgrade. On macOS or Linux, [save dated snapshots](../automation/export-events.md#periodic-private-snapshots-of-running-ports) of selected running group ports.

In VPN setup, [save the Passwall2 links and measurements](../gateway/router-profile.md#save-passwall2-links-directly-from-vpn-setup) from the same selection.

For an OpenWrt router, [preview Passwall2 links](../gateway/router-profile.md#prepare-passwall2-links-from-the-cli) and approve saving the new file. Keeping it up to date from local files requires a separate approval.

[Export a workspace from a stopped Compose volume](../automation/workspace-plan.md#export-from-the-compose-volume). Stop the API normally and keep the volume. A forced stop can leave pending SQLite changes. For a complete set of 3.1.0 downloads, use the [offline checksum list](../development/signing.md#release-310).

To [serve images to CI runners](../development/oci-cache.md#serve-private-ci-runners-over-mutual-tls), use mutual TLS and provide the IP and certificate fingerprint for each client.

Use `export-events --collect` to [keep local summaries](../automation/export-events.md#collect-summaries-on-disk) across interruptions without duplicating recent events. Summaries omit addresses. To [resume a saved queue](../automation/proxybroker.md#resume-a-saved-queue), pass its cursor with the same input file.

Use `export-events --send --allow-remote` to [send four export counts over HTTPS](../automation/export-events.md#enable-webhook-delivery-explicitly). Set the trusted receiver’s URL in `PROXY_WORKBENCH_EXPORT_WEBHOOK`. The sender ignores proxy settings. With `--send` alone, only local HTTP on `127.0.0.1` is allowed.

To save summaries for one collection in a [dedicated local folder](../automation/export-events.md#archive-reports-for-one-collection), run `export-events --archive DIR --collection ID --once`.

In VPN setup, choose HomeProxy and [save checks.json with the links](../gateway/router-profile.md#choose-the-best-measured-nodes) before ranking nodes in the CLI. Keep the two files together without editing them. To [refresh from disk](../gateway/router-profile.md#refresh-homeproxy-from-local-files), review the exact input and approve the new destination separately.

For an [activated device subscription](../vpn/vpn-subscription.md#require-a-compatible-core-on-an-activated-device), the owner can set the minimum and installed version of the core. An incompatible or missing version blocks refresh, including a conditional request. For local applications, [export only your selected group ports](../automation/export-events.md#private-archive-of-local-group-ports) to a private folder.

In **Sources → Refresh Telegram HTML**, [review the changes to your private page](../gateway/telegram-profile.md#refresh-your-page-in-desktop). Select **Download Telegram HTML** to save a separate copy. Keep the downloaded file private as it can contain credentials.

[Refresh an existing Telegram page](../gateway/telegram-profile.md#refresh-a-saved-page) with `telegram-profile --refresh-page OLD.html` and your current sources. Review changes, then confirm the selection and a new filename. Old links remain valid until you revoke them on the server.

Use [telegram-profile --batch](../gateway/telegram-profile.md#choose-a-saved-address) for a local list of up to 32 of your checked SOCKS5 addresses without passwords. Keep the page private. Its freshness label cannot revoke copied links.

To [export your own MTProto settings](../gateway/telegram-profile.md#export-your-own-mtproto-addresses), start with `telegram-profile --mtproto FILE`. Confirm the selected rows before saving. The HTML and QR codes contain unencrypted secrets. No Telegram connection is tested.

If the private GitHub snapshot loses the final reply, [check the recovery result](../automation/export-events.md#recover-a-lost-github-branch-reply). `reconciled: true` means that Workbench verified the intended commit and all five files by reading the destination again.

In **Results → Inspect saved exchanges**, [save a manifest](../proxies/owner-fetch.md#desktop-manifests) and keep its SHA-256 separately. To reopen the series, supply the digest and select the manifest together with all 2–32 HAR files in any order. Review the series before confirming offline replay.

In **Results**, [replay a complete test series](../proxies/owner-fetch.md#replay-a-whole-series-offline) with **Replay entire series offline**. Choose 2–32 of your own HAR files in order, verify the digests and confirm. Compare adjacent results and save a verified text or JSON response. No request goes to the service.

To [save the order and composition of a HAR series](../proxies/owner-fetch.md#save-and-replay-a-private-manifest), add `--save-manifest scenario.json` to your reviewed file list. Keep the SHA-256 separately. Keep the HAR names unchanged. On Windows, use a private folder on a fixed local drive, with owner-only permissions and inheritance disabled on the folder and every file. Other CLI recording operations require POSIX.

To [replay a private HAR series offline](../proxies/owner-fetch.md#replay-a-whole-series-offline), give `owner-har` each `--replay-series` in order and add `--replay-all --confirm-replay`. All 2–32 files must pass verification before replay. A diagnostic entry represents a recorded failure without its body.

Under **Results**, open **Regional redirect review (HAR)** and select [**Compare two Workbench HARs**](../proxies/redirect-report.md#compare-two-workbench-hars-in-desktop). Compare two matching recordings, then [inspect timing and failures](../proxies/redirect-report.md#finding-slowdowns-and-failures). For a [ZeroOmega backup](../gateway/omega-profile.md#download-from-desktop), keep the original file and check the new profile and port before restoring the copy.

</details>

<a id="faq"></a>

## Frequently asked questions

### How safe are free servers and proxies?

Strangers run them. The owner sees which sites you open, and can read and change pages without HTTPS. Sites and videos are fine, but open your bank, work, documents and anything with a password without a stranger's server. [How safe is it?](../start/is-it-safe.md) compares a free server, a free and a paid proxy, your own server and the way without a server. It also says what to do if you have already typed a password. The same page is in the app: **Internet → All ways and settings → How safe is it?** To see every host name the program itself has contacted since start, open **Internet → All ways and settings → What the program contacted** ([details](what-it-asks.md)).

### How do I filter by country offline?

Choose a local DB-IP Country Lite CSV or its gzip file in the country database settings, or pass `--geoip-db` in the CLI. This format contains a first address, last address and country code. An unknown address cannot satisfy a country filter. The address you connect to and the IP seen by your service may be in different countries.

### Can I run this on a NAS without a desktop?

Yes. For a VPN address that the devices of your home can use, take [compose.vpn.yml](../automation/docker.md#a-vpn-for-your-home): a password, your key and the address of the NAS. For checked proxies take [compose.yml](../automation/docker.md#checked-proxies-for-programs). Set different private credentials for the API and gateway and retain the data volume. For an existing export you can start only `api` and `gateway`. On an empty volume there are no results to serve yet.

For a Linux server that you reach over SSH, see [a server without a screen](../vpn/linux-server.md): the kill switch keeps your SSH session, and `proxy-workbench unblock service` prints a systemd unit.

### How do I connect a TV, a console, several iPhones or a router?

Open **Internet → All ways and settings → Connect a phone, a TV, a console or a router** and choose the device. A console takes the address and the port from the page, and you let it in with one press. Each iPhone gets a code of its own. For a router the app saves a ready file with your own server. A router with OpenWrt 24.10 or 25.12 can have [a page of its own with one button](../start/openwrt-vpn.md): it takes [the link of your own server](../start/openwrt-vpn.md#own-server) and lets you [choose which devices go directly](../start/openwrt-vpn.md#devices). [Step by step, and what does not work](../phone/other-devices.md)

### Where can I buy a server for a VPN of my own?

You need the smallest server with Ubuntu or Debian and an IPv4 address of its own, about 2 to 7 dollars or euros a month. Open **Internet → All ways and settings → A safe VPN of your own**: there is the key for the order, the field for the address and the button **Set up**. [Sellers, prices, ways to pay and how it differs from free servers](../start/buy-own-vpn.md)

### May I use the program at work, copy it or change it?

Yes, free of charge. The program is under the AGPL-3.0-only license, the Android app under the GPL-3.0. **How it works → Licenses** shows whose parts are inside your copy. [What each license allows](licences.md)

### How do I hide the sites from the owner of a server?

On the **Internet** page choose **All ways and settings → Protection: usual, sealed or double**.

- **Sealed**: your traffic goes through a UDP-capable server (free or your own) and then through Cloudflare WARP. The server owner sees only encrypted traffic to Cloudflare, not the sites you open. Cloudflare sees the sites and the server address, not your address. Accept the Cloudflare terms first on the WARP page; the checkbox is never ticked automatically. When you hide your address or pick Sealed without a key, the device key is registered through the server. If an older key was registered directly from this computer, the app warns you and offers to delete it and register a fresh key through a server. If the sealed path breaks, traffic stops instead of falling back to one server. Limits: Cloudflare is one company and sees the sites you open, some sites refuse WARP addresses or ask more checks, your provider still sees that you use a VPN, and it is slower than one server.
- **Double**: the first server knows you but not the sites, and the second one the sites but not you. [Double protection and its limits](../vpn/double-protection.md).

Under **What is protected now** and on the connection details page, the app shows whether the way to the server is encrypted and its identity is checked, or encrypted without a checked identity. Automatic choice prefers checked servers even when an unchecked one is up to 300 ms faster. Turn on **Only with a checked identity** in protection settings to skip unchecked servers (fewer servers may be available).

The Android app has the same choices under **More → Protection**.

### How do I suggest a source?

A new installation reads 93 of the 118 lists that the app can read. The other 25 are off because their files have not changed for a long time; [you can switch any of them on](../proxies/proxy-sources.md#why-some-lists-are-off). 18 of those that are on had no working proxy of their own in a check, or take up to a minute to read. They are read last and do not delay the first results. If a list stops being updated, the **Source catalog** shows for how many days it has not changed, and such lists [can be switched off with one button](../proxies/proxy-sources.md#lists-that-stopped). [How the search orders addresses](guide.md#-faq).

Open **Sources → Suggest a source**. Check the catalog first. Review the counts and submit only a link you have permission to share. If the source already exists, you can enable it for the next collection. [Source formats and submission](../development/source-proposal.md)

Leave the repository field empty for the project’s GitHub page, or [choose a GitHub or Gitea repository](../development/source-proposal.md#send-a-proposal-to-a-different-repository). Opening the draft shares it with the selected host. Submit it yourself after review.

### How can I help the project?

Open **About the project** at the lower end of the side bar, or in Settings of a narrow window. Star the project, tell a friend, say what works for you, suggest an idea, improve a translation or send a list. Everything you post on GitHub is public. Nothing in the app depends on it. [What each button does](about-page.md)

When something fails, on the connection check and in the help menu, **It did not work? Write to us** shows an empty field for your own words and a short text without addresses, sites, keys or names. When a project mailbox is configured, **Write an e-mail** comes first: it copies the text and opens a `mailto:` draft in your mail app. You can also copy it and open Telegram (no GitHub account needed), copy it and open GitHub discussions, or only copy it for later. Nothing is sent by the app itself.

### Which changes are available in my version?

In the app, open **What is new** from the update line after an update or via **About the project → What is new**. It lists up to twelve main changes with a **Show** button that opens each place without turning anything on, plus links to the full list on GitHub and **Tell a friend**.

Compare your version with the [published releases](https://github.com/DavidVoitenko/proxy-workbench/releases) and [release history](https://github.com/DavidVoitenko/proxy-workbench/blob/main/CHANGELOG.md). The [roadmap discussion](https://github.com/DavidVoitenko/proxy-workbench/issues/17) is open to suggestions.

During a [staged desktop update](auto-update.md), most people get the release after 48 hours. In Updates, choose Check now to get it earlier unless the release is on hold. Once the app learns a release has been withdrawn, it hides it in the cached signed catalog too and blocks previously approved installs (`update-preflight` and `pipx-update` check the same data folder).

<details markdown="1">
<summary>Additional settings</summary>

To repeat a [local DoT or DoH check](../vpn/dns-lab.md#reuse-a-dot-or-doh-selection-in-dns-lab), run `dns-lab run-profile` with the saved selection, original profile and same CA certificate. This leaves the computer’s DNS settings unchanged.

Before an update, stop all database writers. You can [verify an encrypted recovery point](../development/update-preflight.md#create-an-encrypted-recovery-point) and restore it to a new folder. For diagnostics, [compare TCP and UDP](../development/network-lab.md#compare-tcp-and-udp-with-one-group-profile), [compare HAR files](../proxies/redirect-report.md#before-and-after-a-network-change) or [review PAC rules](../gateway/corporate-pac.md). If a restore stopped unexpectedly, first stop the old process. [Repeat the restore](../development/update-preflight.md#check-the-saved-point-and-rehearse-a-restore) with `--resume-restore` for the same archive and destination.

On a Mac without a ready Apple model, you can [select a running local Ollama model](../development/local-explanation.md#in-the-desktop-app). To compare repeated failures, [review incident history](../vpn/target-health.md#review-incidents-and-recovery). Before updating, [rehearse opening the database](../development/update-preflight.md#rehearse-database-opening) on a temporary copy.

After Wi-Fi sign-in, the [recovery panel](../vpn/vpn-wake.md#recovering-an-interrupted-setup-after-wake) refreshes automatically. Creating a replacement link still requires confirmation. To [compare snapshots](../vpn/vpn-leaks.md#combine-observer-and-webrtc-files-offline), add optional WebRTC files to the before and after observations in VPN setup. To [measure twice with one approval](../vpn/vpn-leaks.md#measure-twice-with-one-approval), use your own service and keep this tab visible. Confirm the VPN connection separately. Observed addresses can be shown for 60 seconds and are excluded from the download.

[Desktop notices route loss](../vpn/vpn-wake.md#events-and-limits) even with the browser closed. Review delivery again when the network returns.

On Linux with NetworkManager, set `PROXY_WORKBENCH_HOST_VPN=1` before launch to enable [temporary WireGuard profiles](../vpn/wireguard-profile.md#временный-wireguard-в-desktop-linux) in **Gateway**. Confirming a connection can change system routes and DNS.

Open **Sources → VPN setup** and create an HTTPS invitation. To [include your screenshots](../phone/device-invite.md#invitation-pictures), attach them before sharing the link. The first person to activate the invitation receives the images.

Before saving a file, [check versions against the installed core](../phone/device-bundle.md#create-a-snapshot-from-the-installed-server-core). Review [direct connections for your own sites](../gateway/country-routes.ru.md#как-подключаться-к-своим-сайтам-напрямую) and confirm exposure of your IP. [Separate UDP exports](../vpn/vpn-devices.md#separate-measured-exports) use the measured address.

In VPN setup you can [check up to three ports from a phone](../vpn/vpn-share-tls.md#check-up-to-three-ports-on-the-same-server) with one link. This requires a private HTTPS address, configured ports and recipient approval. For WhatsApp, [start the dedicated service on your Linux host](../gateway/whatsapp-proxy.md#review-and-start).

[Check client requirements](../phone/device-bundle.md#apply-the-servers-client-requirements) before export. For [encrypted DNS in Mihomo](../vpn/dns-lab.md#export-dot-or-doh-to-mihomo), confirm the client trusts the certificate issuer. To [refresh OpenClash](../gateway/router-profile.md#refresh-openclash-from-a-local-subscription), use a local subscription file.

</details>

<a id="help"></a>

## Troubleshooting

From version 4.8.0 the essential guides are built into the program and work without internet: open **How it works → Guides without internet** (switch to **Advanced mode** at the top if **How it works** is hidden) or go to `/guide/`. Search covers titles and headings, links between packed guides stay inside, and pictures remain on the website. [Read the guides without internet](../start/without-internet.md#read-the-guides-without-internet)

From version 4.8.0 the computer has **Is everything all right?**: in **Internet → All ways and settings**, on the screen **Not yet** and in **How it works**. One press looks at the computer and the network and names what to begin with, with one button for it. Three pages stand behind it. **Sign in to hotel or cafe Wi-Fi** opens the sign-in page of the network in a separate window and nothing else. **Check what happens when the connection breaks** breaks the connection for ten seconds and says whether anything went past the VPN and which setting closes that. **Programs past the VPN** names the programs that have a connection past it right now. Nothing begins without a press. [Hotel Wi-Fi](../start/hotel-wifi.md) · [Is everything all right](../start/it-does-not-work.md#health)

Before connecting, the app can flag another VPN or proxy. [Review your settings](../vpn/network-modes.md) before turning anything off.

Keep passwords off pages with a [certificate warning](../start/certificate-error.md). When a site fails, you can [compare public OONI results](../vpn/certificate-errors.md). OONI receives the domain only when you open the link.

[`proxy-workbench where`](../vpn/trust-and-checks.md) lists built-in destinations and their purpose offline. If antivirus software interferes, choose Inspect in Fix internet after a VPN and check the file with protection still on. For keyboard navigation, skip link to main content, screen reader labels, reduced motion and forced colors, see [Look and reading](look-and-reading.md).

<details markdown="1">
<summary>Diagnosis and recovery</summary>

Use [saved group measurements](../gateway/group-metrics.md#working-address-stability) to identify losses and recoveries. For a [traffic forecast](../proxies/provider-invoice.md#forecast-a-shared-balance-from-csv-readings) enter the shared balance at the last reading and the reset time. Missing intervals can prevent a forecast.

Select **Save with local receipt (JSON)** to [verify the order of HTTPS reports later](../vpn/vpn-share-tls.md#compare-saved-https-checks). Use the same owner and data folder after restart. The receipt confirms issuance order, without identifying the phone.

In **Sources → VPN setup**, [compare saved HTTPS checks](../vpn/vpn-share-tls.md#compare-saved-https-checks). Supply up to twelve JSON files from oldest to newest. The comparison uses your order and cannot identify the device.

If the Windows service stops after exhausting its retries, [check the service code](../development/vpn-windows-service.md#restart-after-an-unexpected-service-exit) and correct the cause before confirming a restart. Keep the network guard enabled. Check both IPv4 and IPv6 routes afterward. A [system proxy rollback](platform-tray.md#system-proxy-indicator-on-all-three-platforms) can restore gateway controls in the tray after the original settings are back.

In **Gateway → Proxy network check**, review the [group of marked exits](../vpn/connection-review.md#pause-marked-exits-on-one-page) on the current page. One confirmation pauses them for one hour. Workbench combines repeated IPs. After a write error, refresh the list before trying again.

Review the publisher and date of your [local IP2Proxy file](../vpn/connection-review.md#pause-a-measured-exit-offline) before pausing an exit for an hour. Two labels in the same historical file come from one publisher. They cannot establish that a device is compromised. The offline pause requires confirmation and leaves existing connections open.

If Webshare stopped responding, [retry verification in Desktop](../proxies/provider-allowlist.md#retry-verification-on-an-unstable-connection). The additional reads do not repeat the change. On the phone, [restore an interrupted report](../vpn/vpn-share-tls.md#repeat-a-check-after-an-interruption) in the original tab before the deadline.

Under **VPN setup → Device access**, [review and assign the measured DNS revision](../vpn/vpn-subscription.md#use-the-desktop-panel) for local subscriptions. Refresh each client, then check delivery before you close the panel. A full write does not establish that the client imported its file.

After a pause, [Proxy-Cheap and Proxy-Seller](../proxies/provider-adapters.md#retrying-proxy-cheap-and-proxy-seller-after-a-pause) recheck the account and saved entries before a retry from an encrypted file. After an update, [check the saved profiles and collection members](../development/update-preflight.md#check-the-running-app-after-an-update) before removing your backup.

After an interruption, unlock the same encrypted file to [resume Decodo](../proxies/provider-adapters.md#recovering-a-decodo-refresh). For [Proxy-Seller](../proxies/provider-adapters.md#proxy-seller), review replaced logins and passwords before applying changes. A replacement can leave the total number of accounts unchanged. The [review](../proxies/provider-adapters.md#review-a-provider-list-before-applying-it) separates password changes, new addresses or logins, country labels and conflicts. To see which checks remain in an SSH batch, use [`--status NAME`](../gateway/ssh-port.md#inspect-saved-progress-offline) with the original profiles.

On Linux, run [`vpn-policy linux-status --wait-recovered 90`](../development/vpn-linux-status.md#wait-for-recovery-after-a-wi-fi-interruption) before reconnecting. The administrator must capture the firewall rules again after recovery. An earlier recovery cannot satisfy this wait.

To apply a [transferred DNS reference](../vpn/dns-lab.md#apply-a-transferred-release), verify its publisher and digest. After an interrupted [LXC rollback](../gateway/proxmox.md#если-обновление-прервалось), check the saved version before acting.

After an interrupted Webshare change, [check the saved addition](../proxies/provider-allowlist.md#recover-an-interrupted-home-addition) before sending anything else. The Desktop [proposal order](../proxies/provider-replacement.md#rank-webshare-proposals-in-desktop) reserves no replacements. For interrupted downloads, [resume with the same signed manifest](update-mirrors.md#resume-an-interrupted-fetch).

For managed installations, see [Kerberos for an approved Windows proxy](../gateway/corporate-pac.md#windows-kerberos), [the macOS administrator command](../development/vpn-macos-service.md#control-an-installed-job), [local Home Assistant packages](../automation/home-assistant.md#local-app-package) and [offline release evidence](../development/signing.md#repeat-the-check-offline).

After an interrupted [signed bundle download](../development/asset-catalog.md#resume-an-interrupted-pair-download), retry with the same approval. For a [Proxmox deployment](../gateway/proxmox.md#если-обновление-прервалось), inspect the pending version before choosing recovery or rollback.

For a connection problem, check the [approved network and exit](../gateway/trusted-networks.md#choose-a-private-exit-for-each-trusted-network). Before switching on [DIRECT in a PAC file](../gateway/corporate-pac.md#запуск-из-desktop), confirm each name. The destination can see your direct address.

Maintainers can [prepare a private Windows warning report](download-warnings.md#private-windows-alert-review-packet) and [check the WinGet installation result](../development/package-managers.md#check-the-catalog-trees-from-actions). Neither action submits files to a vendor.

If several services fail together, [compare recent direct controls and recovery](../vpn/target-health.md#check-for-a-shared-internet-connection-failure) before removing a proxy.

When Windows changes Wi-Fi networks, [review the current connection](../vpn/vpn-wake.md#events-and-limits) before resuming the personal gateway. If the taskbar was restarted, use [tray recovery](platform-tray.md#windows-explorer-restarts).

For a managed corporate proxy, [compare and update an existing PAC](../gateway/corporate-pac.md#personal-pac-update) with the personal port stopped. For the Mac service, [read local status](../development/vpn-macos-status.md) as an ordinary user.

For measurements before and after a connection, [run your HTTPS observer](../vpn/vpn-leaks.md#prepare-the-measurement-service). For an offline core check, use the [local Rust helper](../development/vpn-helper.md#check-the-installed-core).

After a full Webshare sync, [review one suggested replacement](../proxies/provider-replacement.md#find-a-single-webshare-change) and check it before acceptance. For SSH, [check HTTPS on the confirmed service](../gateway/ssh-port.md#checking-https-with-my-proxies) through the running port.

Open [Recent errors](../proxies/error-messages.md) to copy one translated report. In **Results**, [Explain check](../proxies/check-explanation.md) uses saved evidence without repeating a request. Close the details with Esc to open another result. To verify a local desktop update before installation, use [update-preflight](../development/update-preflight.md) with a trusted publisher key.

Under **Results → Local check failures**, select the latest job and choose [Diagnose a period](../vpn/target-health.md#diagnose-a-period-in-desktop). Select the first job and service, then compare the saved data. A different set of addresses or missing independent controls can leave the cause unknown. A [conflicting IP report](../vpn/connection-review.md#check-my-ip-or-a-measured-exit) keeps an existing pause in place until its original deadline.

</details>

### Keys, results or settings are missing after a power failure

A file was damaged, so the application put it aside and started a new one. Every key that could still be read is back in the list. The old files stay in the data folder: `gui-settings.damaged-…json`, `proxies.damaged-…sqlite3` and `unblock/nodes.damaged-….json`. They can contain keys and passwords, so do not send them to anyone. Delete them when nothing is missing.

### The first download was interrupted

The Windows installer and ZIP, the Mac app and the AppImage bring the network component along, so their first connection downloads nothing. A copy from pip, Docker or a source folder downloads it first, about 25 MB, and so does an app whose component is missing. If you cancel it, lose the internet or close the application, press the button again: the download goes on from the same place. When everything has arrived, the application compares the checksum. If it is wrong, the download begins once more by itself.

### An antivirus removed the network component

The component is the open-source program Mihomo. The app starts it to connect you. Some antivirus programs distrust every program of this kind and take it away. The application notices that and offers to install the component again. If it disappears once more, [restore it and check where it comes from](download-warnings.md#the-antivirus-removes-only-the-network-component). Do not turn the antivirus off.

### There is not enough space for the component

It needs about 100 MB in your data folder, even when it came with the app. If the disk is full, the application says so and changes nothing. Free some space and press the button again.

### A proxy I bought does not connect

Paste the lines of the seller as they are, then run `proxy-workbench unblock proxies check`. It asks each proxy itself and names the reason: no answer, a wrong login, your address is not on the seller's list, the term or the traffic is over, or the proxy opens only pages without HTTPS. A failed connection names the same reason. The list shows the country that sites really see and says when the seller promised another one.

Mistyped the login? Paste the corrected line. It takes the place of the one that never worked, with its name and your choice. A proxy that has worked before always stays.

With the automatic choice your own servers and proxies always go first. Servers of strangers help only after you agree to them, and only while none of your own answers. If your own server disappears during a connection or does not answer after a restart, the app asks before a stranger’s one replaces it: [protection from strangers’ servers](../vpn/strangers-servers.md). If you choose a stranger's server without that agreement, the application asks. A constant server is measured before the application says “Connected”, and no other server takes its place.

### Progress stalls when I measure speed

Leave the speed URL blank for the first pass. Measure only a small selection against a file you own. You can cap both the bytes and total download time, for example `--speedtest-bytes 5000000 --speedtest-timeout 12`. The timer covers the entire download, including slow, continuous transfers. [Speed limits](../proxies/speed-test.md)

### What is the line with the GitHub address in my files?

Pages for a phone, reports and files with comments can end with one line that says what made them. It tells nothing about you. To turn it off everywhere, open the **Internet** page, then **All ways and settings** → **Connect a phone, a TV, a console or a router**, press the arrow at the top left and clear **Show the address of the project on pages and in files for others**, or set `PROXY_WORKBENCH_SIGN=off`. Plain lists of proxies never have it. [Where it appears](../development/project-sign.md)

### How do I change the terminal language?

Set `PROXY_WORKBENCH_LANG=en` or `PROXY_WORKBENCH_LANG=ru` before launch. In PowerShell use `$env:PROXY_WORKBENCH_LANG = 'en'`. In a POSIX shell use `export PROXY_WORKBENCH_LANG=en`. The desktop language is selected separately, and the menu of the application in the menu bar or the tray follows it.

### No fresh results appear

Review the original target, expected response, last check time and selected profile. If the target returns 429 or 503, respect the suggested delay. If only one login fails, check the account and expiration date in its private store. [Error messages](../proxies/error-messages.md) · [Detailed guide](guide.md)

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
