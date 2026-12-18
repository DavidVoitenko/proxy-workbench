---
layout: manual
lang: en
title: Start using Proxy Workbench
description: Install the app, check your first list, use the local gateway and API, export results and resolve common problems.
---

# Start using Proxy Workbench

[Install](#install) · [First check](#check) · [Gateway](#gateway) · [API](#api) · [Export](#export) · [FAQ](#faq) · [Troubleshooting](#help)

The installers below are for **3.1.0**. Features marked **source checkout** require newer code. The [release history](https://github.com/DavidVoitenko/proxy-workbench/blob/main/CHANGELOG.md) distinguishes published downloads from work in progress.

<a id="install"></a>

## Install Proxy Workbench

**Source checkout.** If the app cannot open the database, [preview recovery](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/storage.md#recover-the-last-good-database-backup) from a read-only workspace and check the free space on the destination volume. [Resume a Desktop download](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/update-mirrors.md#resume-an-interrupted-fetch) with the same reviewed plan.

**Source checkout.** Use [`asset-catalog prepare`](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/asset-catalog.md#prepare-desktop-mihomo-and-data-in-one-run) to cache signed data, Mihomo and the Desktop installer with one reviewed download. If the newest database copy is damaged, [preview the last good backup](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/storage.md#recover-the-last-good-database-backup) before restoring to a new folder.

**Source checkout.** When you have [release evidence](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/signing.md#repeat-the-check-offline) in a separate folder, use `verify-release check --checksums PATH` to select its `SHA256SUMS`. For an interrupted [Mihomo download](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/asset-catalog.md#install-the-mihomo-core-from-signed-mirrors), keep the private progress files together when resuming.

**Source checkout.** If a [recovery point is missing](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/update-preflight.md#retry-after-losing-the-encrypted-backup), check the new path and digest before approving another backup of the current workspace. For [signed data sets](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/asset-catalog.md#include-the-signed-domain-filter), Workbench verifies local files against the new catalog before downloading missing or changed components.

**Source checkout.** If an update stops before the receipt is saved, [keep the encrypted backup and the installation folder](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/update-preflight.md#check-the-running-app-after-an-update). Repeat the review with the original passphrase. For package catalogs, [verify the saved release proof](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/package-managers.md#update-local-checkouts-from-a-validated-artifact).

**Source checkout.** Under **Sources**, [review the signed data set](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/asset-catalog.md#apply-a-signed-data-set-in-desktop) before downloading, applying or rolling it back. Save the first approved `set_sha256` outside the data folder. For large databases, [keep the content fingerprints](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/update-preflight.md#check-the-running-app-after-an-update) with the update receipt.

**Source checkout.** For an approved set of sources, check profiles, GeoIP and a domain filter, use [`asset-catalog update-set --with-filter`](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/asset-catalog.md#include-the-signed-domain-filter). Review all four components before approving the set.

**Source checkout.** Before updating a [signed Windows portable kit](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/portable.md#recover-a-signed-windows-kit-after-a-failed-upgrade), use `backup` to save the package and profile separately. Use `restore` with the recorded digest and backup ID to recover into a new directory. Native Windows verification is pending.

**Source checkout.** To check several [files from one release](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/signing.md#repeat-the-check-offline), repeat `--file PATH` in the offline command. Keep the files and `SHA256SUMS` in one folder. After restart, [check your workspace separately](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/update-preflight.md#check-the-running-app-after-an-update). Counts cannot rule out replaced records. To verify one platform directory, use `--platform` once for each expected platform.

**Source checkout.** To [restore the previous signed set](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/asset-catalog.md#restore-the-previous-complete-set), stop other readers, run `asset-catalog restore-set` with `--preview` and confirm the fresh digest. Keep both releases available. Workbench refuses to load a half-restored country database.

Choose your platform on the [3.1.0 release page](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.1.0). On Windows choose the x64 installer or extract the entire portable ZIP. On Mac choose the DMG for Apple Silicon or Intel according to **About This Mac**.

> These installers are unsigned. Compare the SHA-256 with a trusted value for the same file. If it differs or is unavailable, do not open the file. [Download warnings](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/download-warnings.md#if-your-system-warns-about-a-download)

On Linux, or on another computer with Python 3.11+, Git and pipx, install the tagged source and start the desktop app.

```sh
pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@v3.1.0
proxy-workbench
```

This is the pinned install path for [issue 3](https://github.com/DavidVoitenko/proxy-workbench/issues/3). If the executable is missing after installation, run `pipx ensurepath`, then open a new terminal. In an existing source checkout use `Start.bat`, `Start.command` or `./run.sh`.

**Source checkout.** For [repeatable release checks](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/signing.md#repeat-the-check-offline), use `proxy-workbench verify-release save` on a trusted online machine. Keep the proof digest and commit independently. Use `proxy-workbench verify-release check` with both pins and the complete download to repeat verification offline. Both actions require `gh`.

**Source checkout.** To verify one file from a complete proof, use `verify-release check vVERSION --file FILE` with the same proof, digest and commit. Keep `SHA256SUMS` beside that file. The output covers only these two files.

**Source checkout.** Before installing Windows TUN, [check the local kit and host](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-windows-service.md#offline-preflight) with `Test-WindowsTunnel.ps1` in ordinary 64-bit PowerShell. Stop on a blocked or incomplete result. This step does not install or start the service.

**Source checkout.** The separate [Android client](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-vpn-android.md) uses your own Trojan/TLS servers. Test builds are for arm64 devices running Android 10 or later. No release signed by a publisher is included. VPN operation on a phone still requires verification.

**Source checkout.** To [download for another computer](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/update-mirrors.md#fetch-for-another-computer), use `--fetch-target` with a separate cache. This does not start installation. [Check what Hiddify Core imports](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/device-bundle.md#check-a-hiddify-core-import) before distributing a profile.

**Source checkout.** For [signed data and core files](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/asset-catalog.md#mirror-behavior), you can approve a private HTTPS mirror with a public DNS address. Verify its URL and publisher key separately.

**Source checkout.** For [signed data and core downloads via jsDelivr](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/asset-catalog.md#use-a-pinned-github-tree-through-jsdelivr), approve a repository and full commit with `--mirror jsdelivr:OWNER/REPO@COMMIT`. The publisher key and catalog digest are still required.

**Source checkout.** [Signed Desktop downloads](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/update-mirrors.md#use-a-pinned-github-tree-through-jsdelivr) also support `jsdelivr:OWNER/REPO@COMMIT`. Use the full commit ID. Review the pinned catalog and version before fetching.

**Source checkout.** For a [Linux AppImage on FAT32](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/portable.md#fat32-usb-drives-on-linux), use a trusted volume that permits execution and keeps both directories and files private. Use `--quit` and wait for shutdown before ejecting the drive.

**Source checkout.** On Linux, [check the tray at sign-in](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/platform-tray.md#x11-sign-in-check). The menu now refreshes as soon as the local interface becomes available.

**Source checkout.** [Deploy or recover the LXC service](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/proxmox.md#развернуть-одной-командой-с-автозапуском). To see the latest saved queue status, [enable the administrative sidebar panel](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/home-assistant.md#снимок-из-lxc) in Home Assistant Supervisor.

**Source checkout.** For Windows release builds, the [SignPath route](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/signing.md#signpath-foundation-for-windows) requires an approved project and separate signing approvals. It does not sign existing downloads.

**Source checkout.** In Desktop, [review approved mirrors and install Mihomo](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/asset-catalog.md#install-mihomo-in-desktop) under **Signed data releases**. Review the signed version and hashes before confirming the separate installation. The core stays stopped.

**Source checkout.** On a supported installed Mac or Windows x64 build, choose [Update to VERSION](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/update-preflight.md#update-from-a-live-signed-release-notice) on a live signed release notice. Review the download and signature checks. Keep the tab visible to continue to the encrypted backup. Save the passphrase separately. The unsigned 3.1.0 builds cannot complete this procedure.

**Source checkout.** To [resume a Mihomo download](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/asset-catalog.md#install-the-mihomo-core-from-signed-mirrors) use `asset-catalog update-core --preview --resume` with a signed catalog and approved mirrors. Confirm installation offline after checking the version and hashes.

**Source checkout.** Before updating a portable Linux copy, [back up the AppImage and profile](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/portable.md#recover-a-linux-appimage-after-a-failed-upgrade) and keep the backup ID separately. For [interrupted Proxmox recovery](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/proxmox.md#если-обновление-прервалось), retry with the same candidate hash and recovery ID.

**Source checkout.** To [recover a lost signed bundle choice](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/asset-catalog.md#recover-lost-bundle-history), use the original set hash with a new preview. For [gallery updates](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/profile-gallery.md#local-sync), `--keep-local-as` saves your edited profile under a separate name.

**Source checkout.** On Windows x64, keep both signed ZIPs when you [upgrade a portable copy](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/portable.md#upgrade-a-signed-windows-kit-and-keep-the-previous-copy). For an installed copy, [confirm the restart](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/update-preflight.md#what-permits-the-restart) only after setup and verification succeed. The unsigned 3.1.0 downloads cannot use either path.

**Source checkout.** To [update sources, checks and GeoIP](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/asset-catalog.md#update-sources-checks-and-geoip-together) from approved mirrors, preview the set and review both selections before applying it. Repeat the preview if interrupted.

**Source checkout.** On Linux, [upgrade a portable AppImage](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/portable.md#upgrade-a-linux-appimage-and-keep-the-previous-copy) in a separate private folder. Stop the old copy first and verify both image hashes. Keep the original program and profile for rollback.

**Source checkout.** Check a [pipx installation in Chrome](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/python-package.md#test-the-installed-interface-in-chrome) using a local index. On macOS, if a backup restore was interrupted, [review and resume the same restore](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/update-preflight.md#retry-a-macos-desktop-restore-after-a-forced-exit).

**Source checkout.** You can [review and resume downloads from approved mirrors](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/update-mirrors.md#download-in-desktop) in Desktop. Review the publisher key, release and digest first. Installation is separate.

**Source checkout.** You can [transfer portable settings](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/portable.md#transfer-settings-between-windows-and-linux) between a Windows kit and a Linux AppImage. The JSON is unencrypted. Use a fresh destination and check the digest.

**Source checkout.** After an interrupted Windows setup, [verify the saved copy](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/update-preflight.md#recover-the-previous-windows-app-after-an-interrupted-installation) of the previous app before launching it. When [system proxy recovery](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/system-proxy.md#if-the-session-was-interrupted) finds other changes, keep the journal and review those settings first.

**Source checkout.** In [version notifications](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/update-preflight.md#check-the-platform-signature-before-saving-a-download), confirm a download and the operating system signature check together. Opening the installer still needs approval.

**Source checkout.** To update [signed sources and checks together](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/asset-catalog.md#update-both-bundles-together), preview the pair and confirm its digest offline.

**Source checkout.** On Windows, choose [quiet startup and the tray](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/windows-login.md) together in Help. Desktop uses the selected profile at sign-in. Check [x64 and Arm64 support](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/portable.md#windows-architecture-and-core-selection) before installing. After an interrupted update, [resume the verified restore](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/update-preflight.md#retry-a-windows-desktop-restore-after-a-forced-exit).

**Source checkout.** In the signed Mac app, [check a staged release once](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/update-mirrors.md#check-github-once-on-macos) without enabling daily GitHub checks. Backup and opening the DMG still require confirmation.

**Source checkout.** [Encrypted workspace transfers](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/workspace-transfer.md#scope) created on schema 20 can restore collections into a new workspace on schema 21. Keep the original until you compare the restored collections.

**Source checkout.** [Keep the backup created before schema 21](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/storage.md#workbench-database-backups). New country data can be [installed or restored in Desktop](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/asset-catalog.md#install-or-restore-geoip-in-desktop) using the previously trusted key.

**Source checkout.** [Review the mirror cache in Desktop](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/update-mirrors.md#check-the-cache-in-desktop) before staging an update. The CLI can [install and restore a signed country database](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/asset-catalog.md#install-or-update-the-offline-country-database).

**Source checkout.** After a verified mirror download, [stage the package for Desktop](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/update-mirrors.md#stage-the-release-for-desktop) with the app closed. Repeat the same command after an interruption. Verify the local package before installation.

**Source checkout.** After returning to the verified previous version, [recover into a separate private folder](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/update-preflight.md#restore-a-separate-copy-in-desktop). The active data folder stays in place.

**Source checkout.** After a confirmed update, [check the installed version and publisher](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/update-preflight.md#check-the-running-app-after-an-update) at the next launch. If they differ, examine the saved recovery point before taking further action.

**Source checkout.** On a signed Mac build, [back up and open the DMG](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/update-preflight.md#open-a-dmg-from-macos-desktop) only after verifying the GitHub catalog in this session. Keep the backup password and confirm opening the disk image after Desktop stops. Installation remains manual.

**Source checkout.** The [Wayland tray](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/platform-tray.md#wayland-graphical-acceptance) requires AppIndicator and a panel with StatusNotifier support. If the panel does not confirm registration within 15 seconds, the tray is reported as unavailable. The icon recovers automatically when the panel restarts.

**Source checkout.** For a computer without internet access, [prepare a local Python index](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/python-package.md#install-by-name-without-internet-access). Use wheels for that computer’s OS, architecture and Python version to install by name.

**Source checkout.** In **How it works → Version notifications**, you can [check a local signed catalog](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/update-preflight.md#signed-catalog-notifications) once a day. After checking a local catalog, choose **Download and verify**. Confirm the version, size and filename. Origin checks require a configured GitHub CLI (`gh`). Workbench saves the installer in `updates/`. Installation is a separate step. In a signed Mac build, choose [Verify macOS signature](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/update-preflight.md#verify-a-macos-disk-image) for a DMG. macOS may contact Apple.

**Source checkout.** Alternatively, [check GitHub Releases daily](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/update-preflight.md#daily-github-checks) for a signed catalog. The two sources are mutually exclusive. Provide the trusted public key first. After an attempt, including a failed one, the next check waits 24 hours. An installer requires your separate approval.

**Source checkout.** In an installed, signed Windows build, check [Authenticode](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/update-preflight.md#verify-a-windows-installer), then [prepare the update](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/update-preflight.md#open-setup-from-windows-desktop). Close other writers and keep your recovery passphrase. Desktop stops, checks the encrypted backup and asks separately before opening setup. Portable builds are excluded. [Downloading from a mirror](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/update-mirrors.md#fetch-and-check-a-release) by CLI only saves files.

**Source checkout.** For an offline Windows x64 computer, a maintainer can [prepare a ZIP with embedded Python](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/windows-embedded.md). For an antivirus warning, stop and [check the download](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/download-warnings.md). Keep your security software enabled.

<a id="check"></a>

## First check

**Source checkout.** For your own test page, [record one approved GET](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/owner-fetch.md#record-and-review-one-exchange) and review it offline. The file includes the approved response. After a certificate or content mismatch, [check the quarantine deadline](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-policy.md#read-the-quarantine-deadline) before collecting new observations.

**Source checkout.** The [service report](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/target-health.md#read-a-service-pause-with-unfinished-checks) shows which service stopped a check and how many items are still pending. In **Results**, you can [compare a recent approved GET](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/owner-fetch.md#recheck-one-get-through-the-second-group) via a second group. [Review several Webshare replacements](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-replacement.md#check-several-recorded-webshare-jobs) together after refreshing the account.

**Source checkout.** [Import two Scrapoxy lists together](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/migration-from-scrapoxy.md#mix-personal-and-free-lists-in-one-group). Choose the encrypted file to assign verified personal and authorized free accounts to separate clients on one protected local port. For a [paired IPv6 check](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-history.md#check-a-site-and-a-separate-ipv6-echo), select only the site or echo measurements you need to repeat.

**Source checkout.** Under **Results**, [compare HTTPS services](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/target-health.md#confirm-a-service-recovery) across saved jobs. After all measured paths recover, you can approve one direct check of your service. It exposes your direct IP. If a provider sync stops, [resume a Decodo list](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-adapters.md#resume-an-interrupted-decodo-user-list) with the same encrypted file and settings when the server supports ranges.

**Source checkout.** Use [the service report](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/target-health.md#did-the-service-recover-or-did-one-proxy-path-fail) to distinguish one failed proxy from a shared HTTP error. After `paths_recovered`, [confirm recovery](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/target-health.md#confirm-a-service-recovery) only if you agree to reveal your direct IP to your service. In a saved [IPv6 site and echo check](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-history.md#recheck-selected-site-or-echo-results), preview failed measurements and repeat just the selected checks.

**Source checkout.** In **Gateway → Personal nodes**, [review up to four of your own HTTPS subscriptions](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-nodes.md#check-private-https-subscriptions-in-desktop). Keep each file, hostname and digest together. For a local evaluation of saved measurements, use [Check exit trust](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-policy.md#check-the-same-files-in-desktop).

**Source checkout.** For up to four of your [private HTTPS subscriptions](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-nodes.md#combine-private-https-subscriptions-in-the-cli), use `--add-subscription FILE HOST SHA256` for each additional file. Verify every publisher and digest before each confirmation. For personal MTProto servers you can [recheck responders](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/telegram-profile.md#check-responders-a-second-time-before-exporting) before creating the QR page.

**Source checkout.** In **Results → Local check failures**, open **Check recovery** and [choose the failed service](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/target-health.md#check-one-selected-service). Review its exact URL before agreeing to a direct request. This reveals your IP. In **My SSH servers**, add an optional [monthly estimate](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/ssh-port.md#from-desktop) to the preview. Workbench makes no purchase.

**Source checkout.** Use [`node-port --conf FILE --add-conf FILE`](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-nodes.md#combine-several-private-files-in-the-cli) to check approved personal nodes from several local files. Matching connections are checked once. In **Results**, compare [certificate, TLS and HTTP failures](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/target-health.md#locate-an-https-failure-in-a-saved-job) in a completed job with a saved direct check. In [Desktop](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-nodes.md#combine-several-private-files-in-desktop), enter one additional path per line. The [HTTPS comparison](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/target-health.md#compare-https-paths-for-each-service) separates services and shows the queue position when one proxy path failed.

**Source checkout.** After an interruption, repeat [the same search](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/run-stream-recovery.md#поведение-после-возобновления). If current checks still satisfy `--want`, Workbench skips outstanding downloads. Expired results can reopen collection within the original limits. For paired IPv6 checks with a checkpoint, [`--workers 2`](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-history.md#resume-a-site-and-echo-check) lets two rows proceed together.

**Source checkout.** To [resume a site and echo pair](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-history.md#resume-a-site-and-echo-check), start `ipv6-pair site` with `--checkpoint morning`. Within an hour use `--resume morning` with the same settings and renewed confirmation. Completed measurements stay in place. Use [`ipv6-pair export --checkpoint morning`](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-history.md#export-completed-site-and-echo-matches) with the same inputs to export completed matches offline.

**Source checkout.** To [check your own MTProto servers](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/telegram-profile.md#check-your-own-mtproto-servers), preview `telegram-profile --mtproto FILE`, then add `--select TOKEN --check-mtproto --confirm --confirm-network`. This reveals your IP and checks the first reply only. For [private setup links](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/telegram-profile.md#import-your-own-mtproto-links), use `--mtproto-links FILE` instead of the JSON option.

**Source checkout.** In **My proxies**, [check a site and an IPv6 exit](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-history.md#check-a-site-and-a-separate-ipv6-echo) for up to 20 selected rows. Confirm both destinations. A successful echo does not prove that the site responded. For [certificate errors](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/error-messages.md), verify the name, clock and trust chain before retrying.

**Source checkout.** For [saved results](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/api.md#read-saved-private-matches), use `quick-find --cached-only` with `--sort latency --max-latency-ms 150`. The matching API options are `sort=latency` and `max_latency_ms=150`. The limit excludes unknown timings. No new checks run. [Concurrent latency searches](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/api.md#concurrent-latency-searches) with the same key and options can share a ranking in progress. Every request still counts toward your quota. The API rechecks access before returning addresses.

**Source checkout.** In [Desktop collection search](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/quick-find.md#только-готовые-проверки), choose **Use saved checks only, fastest first** to see fresh matches without a background worker. Before copying or saving, Workbench reads the selection again. A change requires a second review. Set **Remaining validity, more than (seconds)** to 120 to keep addresses with over two minutes left. The panel removes rows locally as they expire. Request the list again to find replacements.

**Source checkout.** For [a saved country search](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/quick-find.md#получить-только-готовые-результаты), the API and CLI can use an optional country index without changing the saved results. A [separate IPv6 echo](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-history.md#check-a-site-and-a-separate-ipv6-echo) distinguishes the connection family from a site’s HTTP result.

**Source checkout.** For a page you own, [compare the direct response length](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/target-health.md#measure-a-direct-response-body-once) with the interrupted route. This sends one direct GET outside the proxy after permission and stores only counters and read state.

**Source checkout.** In [Desktop](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/target-health.md#check-your-own-endpoint-once-in-desktop), open **Results → Local check failures → Check recovery → Preview a direct body check**. Review the byte cap and direct IP disclosure before choosing **Measure directly once**.

**Source checkout.** In [saved service checks](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/target-health.md#compare-a-service-with-its-controls-and-follow-recovery), `path_interruption` follows the same endpoint across reordered queues. Recovery requires each path to finish beyond the largest interrupted byte count. A direct HTTP 200 alone only confirms headers.

**Source checkout.** If a transfer repeatedly ends at the same size, [compare it with client limits and control requests](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/target-health.md#interpret-failed-transfers). A repeated size cannot establish who closed the connection.

**Source checkout.** In **Sources → Check profile gallery**, select a [community entry from approved main](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/gallery-bundle.md#community-desktop). Review the file hash and settings before importing. If the branch changes, refresh the list. An approved update keeps the existing profile ID and history.

**Source checkout.** [Compare measured exits with an offline PX10 file](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/connection-review.md#add-a-local-ip2proxy-snapshot) in **Gateway → Check setup**. The file needs an independent SHA-256. A match never pauses a connection on its own.

**Source checkout.** In [IP review](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/connection-review.md#what-the-offline-check-covers), expired or overridden signals cannot establish the current risk. Neither signal proves someone is using your device.

**Source checkout.** For your own domain, [review an IPv6 destination](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-history.md#check-one-ipv6-destination-by-domain) before checking a list. The system resolver sees the hostname. [Compare the service with its controls](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/target-health.md#compare-a-service-with-its-controls-and-follow-recovery) to see which paths recovered.

**Source checkout.** Open a private [Clash JSON list](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-nodes.md#import-a-clash-or-mihomo-json-list) in **Gateway → Personal nodes**. Supply only the `proxies` array with one to eight approved records. Unsupported settings reject the entire list.

**Source checkout.** For a [pinned HTTPS subscription](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-nodes.md#check-and-resume-a-pinned-subscription-in-memory), use `node-port --resumable`. Review the download and checks separately. After an interruption use the latest receipt within the original five minutes.

**Source checkout.** For one of your HTTPS services, [choose 2–8 personal nodes in order](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-nodes.md#choose-an-available-node-before-opening-one-port). The first available node must pass HTTPS before the local port opens. In the CLI, [open a port from an in-memory subscription](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-nodes.md#open-a-local-port-from-a-subscription-without-saving-the-list) with two separate download approvals. With a fresh check receipt, [`--from-check RECEIPT --serve N`](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-nodes.md#open-one-passed-row-from-a-fresh-cli-check) rechecks only the chosen row on every approved service. You can also [import a Clash YAML list](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-nodes.md#import-a-clash-or-mihomo-yaml-list) containing only the approved proxies.

**Source checkout.** In the full form, **Find and check** now [checks addresses while lists are loading](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/run-stream-recovery.md#обычный-поиск-из-desktop). To resume collection after a stop, use **Find and check** again with the same settings. **Continue** only checks the database.

**Source checkout.** Add `--checkpoint morning` to the preview and confirmation for [a saved SSH batch](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/ssh-port.md#resume-an-interrupted-cli-batch). Use `--resume morning` and a new confirmation to retry only outstanding checks. Earlier successes retain their original timestamps. Use [`--exact`](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/ssh-port.md#keep-completed-failures-when-resuming-from-the-cli) from the start to keep failures too. Set `--workers` to 1 or 2.

**Source checkout.** In [My SSH servers](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/ssh-port.md#save-and-resume-in-desktop), choose **Save progress** and name the batch. After restarting Desktop, choose **Resume saved checks** with the same name and profile order. Approve only the outstanding checks.

**Source checkout.** In **My proxies → My SSH servers**, [select 2–8 saved services](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/ssh-port.md#from-desktop) and confirm one HTTPS check per service. For your own TLS nodes in the CLI, start with `node-port --resumable` and use the [latest receipt](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-nodes.md#continue-a-cli-check) after an interruption.

**Source checkout.** After an interrupted [Decodo refresh](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-adapters.md#recovering-a-decodo-refresh), keep the same session unlocked for the next sync. To reuse an imported list later, [save the Scrapoxy group](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/migration-from-scrapoxy.md#reopen-a-group-after-restarting-desktop) in your encrypted file.

**Source checkout.** In Desktop, [compare both proxy IP families](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/target-health.md#compare-ipv4-and-ipv6-proxy-paths) across jobs. For [several saved SSH profiles](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/ssh-port.md#check-several-saved-ssh-profiles), preview `ssh-port check-saved` and confirm the exact services before any request.

**Source checkout.** After a lost Webshare reply, [verify the last replacement from Desktop](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-replacement.md#recover-a-lost-reply-in-desktop) with the completed job ID and a fresh list from the same account. This only reads provider data.

**Source checkout.** If a Webshare replacement reply is lost, [look up the job](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-replacement.md#recover-a-lost-queue-reply) after refreshing the same account. For an interrupted home address check, [retry only the reads](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-allowlist.md#retry-verification-on-an-unstable-connection).

**Source checkout.** With [Webshare maintenance in the terminal](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-allowlist.md#resume-matching-checks-in-the-terminal), add `--resume-polls` from the first run alongside `--stable-polls N`. Review the retained count and confirm again after a restart. In [Desktop](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-allowlist.md#resume-matching-checks-in-desktop), select **Keep matching checks after a pause or restart** before the first run. After reopening, review and approve the count and the exact plan again. No move starts automatically.

**Source checkout.** If a service requests a pause, [continue unfinished checks](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-check-performance.md) later. Pending DNS and TCP waits stop. The system resolver itself may still be busy. To [select by exit history](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-history.md#select-rows-by-exit-history-for-another-check), choose a profile and time range in **My proxies** and review the selection before starting.

**Source checkout.** Compare [IPv4 and IPv6 proxy paths](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/target-health.md#compare-ipv4-and-ipv6-proxy-paths) in saved jobs. For an offline VPN review, [include earlier checks](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-policy.md#include-earlier-measurements-in-a-review) on the same network.

**Source checkout.** When the first IP family has no route to [your personal proxy](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal.md#when-one-ip-family-is-unreachable), Workbench can try the other family once. Both addresses must pass your rules. Authentication errors and timeouts stop the attempt.

**Source checkout.** When one service returns **HTTP 502, 503 or 504**, the [saved job comparison](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/target-health.md#identify-a-gateway-error-when-the-direct-check-covered-another-service) identifies that service. If the direct check covered another service, the cause remains unknown. Review the affected service before removing an address.

**Source checkout.** For an approved Webshare home plan, [require 3–10 matching observations](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-allowlist.md#wait-for-a-stable-home-connection) before moving authorization. An unknown IP stops the run. Review the permissions and costs before confirming.

**Source checkout.** In Desktop, [preview and import selected signed profiles](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/asset-catalog.md#import-selected-profiles-in-desktop) together. If a replacement is needed, [save the Webshare queue](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-replacement.md#work-through-a-webshare-queue-in-desktop). Review the cost independently and confirm each permanent replacement separately. After a lost reply check its status before proceeding.

**Source checkout.** Compare earlier jobs in **Results** to [distinguish DNS failure from connection loss](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/target-health.md#distinguish-dns-failures-from-connection-loss). Two independent direct checks are required within one minute. Repeat expired measurements before acting.

**Source checkout.** During a Scrapoxy import, [pause a missing account or restore its previous expiry](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/migration-from-scrapoxy.md#pause-a-missing-account-and-restore-its-expiry). For Webshare, [queue replacements](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-replacement.md#work-through-a-webshare-queue) and review each one before submission. [Wait for a stable home address](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-allowlist.md#wait-for-a-stable-home-connection) on an unreliable connection.

**Source checkout.** In the CLI, [install selected signed profiles together](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/asset-catalog.md#install-selected-profiles-offline). For failed checks, [compare DNS and connection results](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/target-health.md#distinguish-dns-failures-from-connection-loss) and check the age of the last observation.

**Source checkout.** The [temporary dual-stack service](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-history.md#run-the-temporary-family-echo-on-your-server) reports the IP family it observes from the TCP connection. A [Browser Use check](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/mcp-status.md#browser-use) tests one owned page through your approved personal port.

**Source checkout.** In **Results**, [include your latest personal node checks](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-nodes.md#see-live-results-and-continue-a-stopped-check). If a check stopped, review the unfinished rows in Gateway. For a long job, [see which rows had a matching direct check](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/control-intervals.md). To repeat an import check, [review all matching Scrapoxy accounts](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/migration-from-scrapoxy.md#repeat-a-check-for-all-matching-accounts).

**Source checkout.** During a long job, [record one direct control](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/target-health.md#capture-a-control-during-a-long-check) for a service you own. It exposes your direct IP. Read the separate interval result for the part of the queue that the control covers.

**Source checkout.** Under **Compare the whole job**, select [Compare connectivity across saved jobs](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/target-health.md#check-whether-connectivity-returned) to see whether connectivity returned. When your own HTTPS service reports the caller’s IP, [compare the exit and target families](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-history.md#compare-exit-and-target-families-in-one-run) in **My proxies** and filter the results by both.

**Source checkout.** Under **Results → Local check failures**, choose [Compare the whole job](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/target-health.md#read-the-overall-diagnosis). If one path failed, open its recovery history directly. During a [Scrapoxy update](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/migration-from-scrapoxy.md#compare-and-reimport-a-fresh-list), review new records and selected password changes together.

**Source checkout.** [Check IPv4 and IPv6 together](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-history.md#check-both-families-in-desktop) for the same HTTPS name. For a VPN comparison, choose an [independent WebRTC file](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-leaks.md#use-an-updating-webrtc-file). Missing measurements leave the report incomplete.

**Source checkout.** [Follow a private IPRoyal file](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/iproyal.md#connect-a-local-export) or [compare two Decodo readings](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-invoice.md#compare-two-saved-decodo-readings). Use [ipv6-pair](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-history.md#run-both-checks-now-from-the-cli) to check one HTTPS site on the two addresses you control.

**Source checkout.** [Connect Decodo Residential](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-adapters.md#decodo-residential) in Sources or [replace selected passwords from a Scrapoxy list](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/migration-from-scrapoxy.md#compare-and-reimport-a-fresh-list). A [local resource warning](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-history.md#when-a-manual-check-stops-on-this-device) leaves the remaining checks pending. After an interruption, repeat the same [streaming CLI command](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/run-stream-recovery.md#очередь-cli-и-повторный-запуск-pipeline).

**Source checkout.** When you [reimport a Scrapoxy list](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/migration-from-scrapoxy.md#compare-and-reimport-a-fresh-list), compare passwords and approve one replacement at a time. It resets the saved check. The separate [Webshare submission](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-replacement.md#submit-one-included-webshare-replacement) changes the provider account permanently and consumes a replacement. Only use it after checking the allowance yourself.

**Source checkout.** [Scheduled checks](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-schedule.md#continuing-a-scheduled-check) save their queue before sending requests. An uncertain TCP timeout or a [service response inside TLS](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-history.md) no longer counts as proxy authentication failure. After a lost Webshare reply, [verify the saved move on the next poll](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-allowlist.md#verify-a-lost-reply-on-the-next-poll).

**Source checkout.** [Use a signed pair of inputs](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/asset-catalog.md#select-signed-sources-and-checks) with `run --source-bundle @signed --check-bundle @signed`. After a pause, [resume the same run](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/run-stream-recovery.md#поведение-после-возобновления) to keep addresses already read. [Compare failures across addresses](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/target-health.md#compare-recovery-with-other-addresses) with `service-evidence --recovery --peers` and your saved item number.

**Source checkout.** [Use a fixed IPv6 destination](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-history.md#use-a-fixed-ipv6-address-for-your-https-domain) while retaining the original HTTPS name. Desktop can [resume an interrupted Webshare schedule](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-adapters.md#resume-an-interrupted-webshare-list) and [import owned Scrapoxy Proxy List records](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/migration-from-scrapoxy.md#import-a-scrapoxy-proxy-list).

**Source checkout.** If a bounded job finishes short of its goal, [continue from the next address](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/quick-find.md#продолжить-со-следующего-адреса-в-desktop). The queues share the original limits. To diagnose incomplete transfers, [compare where downloads stopped](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/target-health.md#compare-interrupted-downloads).

**Source checkout.** When a saved search returns too few matches, [continue the bounded plan](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/quick-find.md#продолжить-после-недобора) with `--advance JOB_ID`. A [manual check](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-limits.md#remember-a-limit) shares worker slots across providers. In Desktop you can [compare a whole job](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/target-health.md#compare-the-whole-saved-job), [match a completed replacement](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-replacement.md#match-a-completed-replacement-in-desktop) and [verify an interrupted home move](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-allowlist.md#verify-an-interrupted-home-move).

**Source checkout.** For [one signed request](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/owner-fetch.md#identify-the-proxy-for-one-delivery), `PROXY_WORKBENCH_FETCH_UPSTREAM=1` allows an authorized session lookup to return the exact proxy address for up to 120 seconds. Keep the session private. On POSIX, add `--include-upstream` to `owner-har --session-file FILE` with the usual port and header file to display the exact proxy in your terminal. No new request goes to the site.

**Source checkout.** After syncing, [match a replacement](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-replacement.md#match-a-completed-replacement-in-the-cli) to the earlier request. The record is local. For a transfer complaint, [include diagnostics](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/owner-fetch.md#check-the-reported-route) to separate reports about different listener sessions.

**Source checkout.** [Resume Webshare](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-adapters.md#resume-an-interrupted-webshare-list) at the saved page or [verify a home IP move](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-allowlist.md#verify-an-interrupted-home-move) after a lost response. After [Scrapoxy import](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/migration-from-scrapoxy.md#check-the-newly-added-accounts), review the new accounts before starting a check. Use [service-evidence --batch](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/target-health.md#compare-the-whole-saved-job) to examine coincident failures without repeating requests.

**Source checkout.** In My proxies, select the rows and [compare IPv4 and IPv6](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-history.md#compare-ipv4-and-ipv6) for two matching HTTPS profiles. For a removed entry, use [Request history](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-replacement.md#follow-up-in-desktop) and select the original provider and billing period. A missing entry cannot prove that a replacement was supplied.

**Source checkout.** In Webshare settings, [create a home IP plan in Desktop](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-allowlist.md#create-a-home-plan-in-desktop). Verify the existing authorization, the 2–8 addresses you own, the lifetime and the move budget. Saving a plan does not start it.

**Source checkout.** From a recent failure, [preview one direct check](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/target-health.md#check-your-own-endpoint-once-in-desktop). Read the exact destination and confirm ownership. This action reveals your direct IP and uses DNS and a separate TCP connectivity check. The comparison must finish within 60 seconds of the original measurement.

**Source checkout.** For [a separate direct control](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/target-health.md#pair-a-saved-direct-control), run `diagnose control` with the same profile and target settings soon after a finished job. This sends requests outside the proxy. The saved comparison can help distinguish a service failure from a problem on the selected path. Missing or conflicting evidence stays unknown.

**Source checkout.** In [Webshare settings](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-allowlist.md#run-a-home-plan-in-desktop), review your existing private home plan and the account in the system store. Confirm both the IP list and maintenance period before starting. Pausing ends the current run. Revocation also prevents that plan from being reused.

**Source checkout.** In **Results → Local check failures**, select a finished job and choose [Check recovery](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/target-health.md#local-job-failures) for one row. The timeline includes later checks of the same network path. A gap between observations cannot establish the length or cause of an outage.

**Source checkout.** To [resume a scheduled check](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-schedule.md#continuing-a-scheduled-check) from an encrypted file, unlock it and confirm the same accounts, profile and interval. If you required a trusted network, approve that restriction again. The saved service deadline still applies.

**Source checkout.** To [import a signed profile in Desktop](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/asset-catalog.md#import-one-profile-in-desktop), verify the package, preview the profile and confirm the import within two minutes. Choose the imported profile yourself before starting a check.

**Source checkout.** In **My proxies**, [filter by IPv6](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-history.md#ipv6-for-a-selected-target) at the exit and at the target separately. You can require two recent successes. In [Review replacements](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-replacement.md#estimate-one-replacement-in-desktop), choose the account and approve an estimate for one eligible entry. Use [follow-up](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-replacement.md#follow-up-in-desktop) to compare previously recorded decisions. An estimate never submits a replacement.

**Source checkout.** Select a profile to [filter for IPv6 target evidence](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-history.md#ipv6-for-a-selected-target). This requires a successful HTTPS check with a literal IPv6 address. The exit IP family is shown separately.

**Source checkout.** In **Sources and custom lists**, open [Signed data releases](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/asset-catalog.md#review-a-local-release-in-desktop). Provide the trusted public key, version and manifest SHA-256. Reviewing the package does not import it.

**Source checkout.** To [install one signed check profile](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/asset-catalog.md#install-one-verified-profile-offline), review the catalog and the destination database in the CLI. Confirm the returned installation digest. The new profile stays inactive until you choose it.

1. Use a list you control. In **Sources** add an address without a password. For accounts with credentials use **My proxies** in a [source checkout](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal.md).
2. In **Scan** choose an HTTPS page you have permission to check. Pick the expected status. If the page can return an error with HTTP 200, also require a short piece of text that appears only on a successful response.
3. Start the check. Open **Results → Fresh** and expand one response. Confirm that the service responded as expected. A successful connection alone is insufficient.
4. Copy a match or export it. If the list is short, review failures and the country filter before adding more work.

![A results table with statuses and latency](assets/screenshots/results-dark.png)

For a local, credential-free list in the CLI, replace the filename and URL with your own. The command creates a separate data folder.

```sh
proxy-workbench run --no-sources --input ./my-proxies.txt --url https://example.org/health --data ./my-run
```

**Source checkout.** [Quick find](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/quick-find.md) can reuse fresh results from a private collection. A saved plan lets you continue the original queue after an interruption.

For a service you own, [compare saved text and JavaScript](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/integrity.md#check-both-saved-files-in-one-run) with `proxy-workbench integrity-pair`. Only two matches qualify a row for `--matched-only`. If a Webshare update stops midway, [resume the update](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-adapters.md) before relying on a new account count.

For regular checks, [save the pair in a personal profile](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/integrity.md#check-a-saved-pair-with-a-personal-profile). Confirm the hostname you control. The profile may send up to two additional GET requests per address. An unavailable reference leaves the comparison unverified.

**Source checkout.** In [Results](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/integrity.md#filter-saved-checks), **Only honest proxies** shows fresh matches against the reference. To see rejected rows, filter for changed or incomplete comparisons and open the local check failures. The site itself may have updated the file.

**Source checkout.** If a check stops, [resume the saved sample](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/source-proposal.md#continue-or-reuse-a-saved-sample) for your source. On reimport, [compare your Scrapoxy records](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/migration-from-scrapoxy.md#compare-and-reimport-a-fresh-list) and add just the new ones. To [resume a Webshare watch](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-allowlist.md#resume-after-a-restart), use the same `--watch-state` file.

**Source checkout.** In **My proxies → Checks and profiles**, [set a default pair of references](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/integrity.md#default-pair-for-new-personal-checks). Both URLs appear for new checks of the same service. Clear the checkbox for one check or reset the default on the profile. Existing schedules stay unchanged.

**Source checkout.** If a check should run only on one network, [restrict its personal schedule for one hour](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/trusted-networks.md#limit-an-existing-personal-schedule-to-one-network). Losing trust stops that schedule’s check. Other schedules and manual checks remain available. For [one device port](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/trusted-networks.md#pause-a-personal-gateway-when-the-network-changes), you can separately allow pausing when the network changes and resuming when it returns. A pause requested on the phone stays in force. On Linux, changing the Ethernet interface or gateway IP pauses the check even if the gateway MAC stays the same.

**Source checkout.** If several personal proxies stop responding in sequence, check your connection and [resume unfinished checks](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal.md#continue-an-interrupted-manual-check). For persistent failures, [preview replacement candidates](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-replacement.md#run-the-preview) without contacting the provider.

**Source checkout.** If the HTTPS service returns the same 502 or 504 error through three distinct proxy hosts within one minute, the manual check pauses and keeps the remaining queue. Check the service and [resume manually](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal.md#continue-an-interrupted-manual-check). The pattern alone cannot identify the cause.

**Source checkout.** After an interruption, [resume Webshare](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-adapters.md#resume-an-interrupted-webshare-list) when the provider allows another request. In **My proxies**, [review replacement candidates](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-replacement.md#review-in-desktop) and [follow up on a manual request](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-replacement.md#follow-up-on-submitted-requests). No request goes to the provider from this review. A [Scrapoxy comparison](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/migration-from-scrapoxy.md#compare-and-reimport-a-fresh-list) can select a saved account for a manual password change.

**Source checkout.** For a single Webshare authorization, [list your approved home addresses](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-allowlist.md#maintain-approved-home-addresses) in a private snapshot. Preview the policy before enabling it. An unknown address stays unapproved. Local revocation cannot undo a request already sent.

**Source checkout.** For one owned, static Webshare entry with confirmed TCP refusals, you can [request a replacement estimate](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-replacement.md#check-one-address-with-webshare). The command sends a dry run only. If you lose the response, check the provider account before any further action.

**Source checkout.** You can select several [trusted networks](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/trusted-networks.md#pause-a-personal-gateway-when-the-network-changes) for a device port. Allow automatic return only on the networks you choose. Manual stops stay in force.

**Source checkout.** When [resuming a check](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/run-stream-recovery.md#очередь-cli-и-повторный-запуск-pipeline), keep the same inputs to skip completed sources. To [move one Webshare IP authorization](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-allowlist.md#schedule-one-approved-move), review the snapshot and approve the exact address.

**Source checkout.** Review [interruptions and recovery](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/target-health.md#follow-one-address-through-earlier-jobs) with `service-evidence --data ./data --item 1 --recovery`. Select the row you want. Results for one path alone cannot confirm a service outage.

<a id="gateway"></a>

## Connect an application

**Source checkout.** Before connecting on Android you can select [cellular data only](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-vpn-android.md#pause-on-wi-fi). Traffic from covered apps stops on **all** Wi-Fi networks. For an invited device, [compare two checks of the same ports](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-share-tls.md#check-up-to-three-ports-on-the-same-server) to see which results changed.

**Source checkout.** In **Gateway → Personal nodes**, [review files and subscriptions together](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-nodes.md#mix-files-and-subscriptions-in-desktop). In **Sources → VPN setup**, [compare client versions](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-subscription.md#in-desktop) directly with `server.json`. On Linux you can [start several reviewed USB ports](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/trusted-networks.md#start-reviewed-ports-together) together.

**Source checkout.** [Start a private service from a saved SSH profile](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/ssh-port.md#use-one-saved-ssh-profile-for-hosting) or [check local files alongside a private subscription](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-nodes.md#mix-files-and-subscriptions-in-the-cli). For a single check over USB, [create a temporary Android forward](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-vpn-android.md#check-with-a-temporary-usb-forward) for your authorized device.

**Source checkout.** If connectivity drops, [Android VPN](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-vpn-android.md#on-the-phone) holds its routes while checking the network again. The [Mac app](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-vpn-macos.md#retry-once-after-sleep-or-network-loss) can retry once with your consent. Ordinary routing may resume on Mac while the VPN is down. On Linux, [check multiple USB modems](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/trusted-networks.md#check-several-usb-slots-before-starting-ports) before opening a port for each device.

**Source checkout.** On an unstable connection, set [SSH connection attempts](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/ssh-port.md#retry-a-failed-tcp-connection) before approving the saved profiles. Only the initial TCP connection can be retried. In a [DNS delivery receipt](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-subscription.md#follow-up-on-partial-delivery), review outstanding devices before asking their owners to refresh.

**Source checkout.** To run two temporary inputs for one service on your own Linux server, [review `ssh-port host`](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/ssh-port.md#start-a-temporary-private-server). Check the server key and ports before approving the transfer. The HTTPS subscription and QR link grant access. Keep the command running while using them.

**Source checkout.** To test your HTTPS service over your own phone’s mobile network, open [**Мобильный прокси по USB**](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-vpn-android.md#mobile-proxy-over-usb) in the Android test client. Review the name, IPv4 address and mobile data costs. Use [`trusted-networks android-usb`](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-vpn-android.md#verify-a-forward-from-the-computer) to verify the existing forward and send one HTTPS HEAD. Stop the session on the phone and remove the ADB forward after use.

**Source checkout.** On Linux, open [one authenticated local HTTPS port per active USB modem](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/trusted-networks.md#run-a-private-https-port-per-usb-modem). Check the slot and pin your own service name and IPv4. Each port has a time limit and a shared byte limit. Data charges may apply.

**Source checkout.** After a password update from the imported list, [restore client assignments](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/migration-from-scrapoxy.md#restore-assignments-after-password-changes) and recheck the saved clients before reopening the port. For local subscriptions, use [the DNS delivery check](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-subscription.md#check-delivery-of-the-approved-dns-revision) to see which profiles the server sent in full for the approved revision.

**Source checkout.** In VPN setup, [check several device profiles together](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-subscription.md#watch-several-device-refreshes-together). Select 2–32 activated links and refresh the subscriptions on the devices. The owner sees which files were sent in full. Confirm import on the device. To check saved bundles before distribution, repeat [`--recheck-bundle DIRECTORY SHA256`](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/device-bundle.md#recheck-several-saved-bundles-offline) with the approved digest for each directory.

**Source checkout.** To reopen a [saved Scrapoxy port](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/migration-from-scrapoxy.md#resume-saved-clients-after-a-restart), choose a saved HTTPS profile with exit country lookup. Select **Recheck saved clients**. Confirm the port and new passwords separately after all assigned accounts pass with the expected countries.

**Source checkout.** For a signed GET to your own page, [approve two disjoint groups](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/owner-fetch.md#allow-a-second-listener-before-connect). With `failover_group` and a retry allowance, the second port can take over only if the first TCP connection failed before CONNECT. A service refusal ends the request. For a separate saved session, [look up the observed IP](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/owner-fetch.md#read-the-service-ip-alongside-the-proxy) or [report a refusal](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/owner-fetch.md#pause-a-reported-proxy-for-your-own-service) without another GET. To let Playwright or Scrapy [report a known test response](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/clients.md#report-a-signed-service-refusal), request route headers and keep the receipt private.

**Source checkout.** In [Personal nodes](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-nodes.md#open-a-subscription-port-in-desktop), select **Open a port from an HTTPS subscription**. Approve the initial download, review the rows and approve the second download and port. For a family subscription, [check the last complete file write](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-subscription.md#check-which-file-was-sent) separately from the device’s import.

**Source checkout.** To [resume saved client assignments](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/migration-from-scrapoxy.md#resume-saved-clients-after-a-restart), confirm the port, logins and countries again. Give each client its new password. To investigate a Linux tunnel restart, see [`vpn-policy linux-status`](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-linux-status.md#read-the-recovery-timeline).

Open **Gateway**, start the local listener and copy its displayed address. Enter it in your application's proxy settings. Typical values are `http://127.0.0.1:8899` and `socks5h://127.0.0.1:8899`. Use the actual port shown in the app. Keep LAN access off unless you explicitly intend to share access.

Test your own page from that application. If a browser cannot connect, check that the gateway has at least one current match and is still running. Restore the browser's previous proxy setting when you stop the listener. Route sensitive traffic only through trusted endpoints.

**Source checkout.** On Mac, use [app-routes run-mac](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/app-routes.md#запуск-из-командной-строки-на-mac) to test a reviewed profile with system curl or nc. On Linux, regenerate and reinstall the service kit to detect [address changes on an existing connection](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-linux-tun.md#address-changes-without-a-new-activation).

**Source checkout.** In **Personal nodes**, [check several HTTPS services](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-nodes.md#check-several-services-on-the-same-node) by entering up to eight names separated by commas without spaces. The port opens after all of them pass. For split TUN, enter the corresponding IPv4 addresses in the same order.

**Source checkout.** On a shared migration port, select [Recheck this exit](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/migration-from-scrapoxy.md#разные-клиенты-на-одном-защищённом-порту) to verify the original country before accepting new connections. On Linux, [compare a USB modem with the active metered port](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/trusted-networks.md#check-an-active-usb-modem-on-linux) without reconnecting.

**Source checkout.** For [private QUIC nodes](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-nodes.md#use-a-private-quic-server), allow UDP to the node. Applications still use TCP 443. For Linux Wi-Fi with DHCP, [regenerate and install the service kit](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-linux-tun.md#dhcp-sleep-and-portal-sign-in-in-one-session) to detect a changed source address behind the same gateway.

**Source checkout.** During [provider allowlist maintenance](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-allowlist.md#retry-verification-on-an-unstable-connection), `--retry-reads` can repeat an interrupted verification read. A changed plan ends the attempt without another write.

**Source checkout.** In Linux, [use an organization’s Kerberos proxy](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/corporate-pac.md#pac-gateway) with a pinned PAC file. Check the proxy and direct exceptions before enabling all matching HTTPS names. A failed login blocks the request.

**Source checkout.** With [NetworkManager and mobile data](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/trusted-networks.md#return-on-mobile-data-and-pause-at-home-on-linux), restrict a metered port to the current mobile connection. Confirm automatic return separately. When [Linux TUN recovery](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-linux-tun.md#recover-after-a-network-change) is enabled, the supervisor also detects a completed sleep on kernels that expose the suspend counter. For [roaming within one Wi-Fi network](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-linux-tun.md#wi-fi-roaming-with-an-active-linux-tunnel), regenerate and reinstall the service kit with `--pause-on-portal`.

**Source checkout.** On Mac, [use a reviewed profile for child processes](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/app-routes.md#файл-desktop-на-mac). This path checks the process and socket before launch. The native Mihomo process rule failed on the tested Mac.

**Source checkout.** After refreshing a [Hiddify subscription](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-subscription.md#check-an-import-in-hiddify), verify the actual list in the client. A successful command can still show the previous cached profile. Read the [Linux guard recovery limits](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-linux-tun.md#five-consecutive-core-crashes-on-a-protected-gateway) before enabling the system tunnel.

**Source checkout.** For a private IKEv2 service on Mac, [inspect the separate Personal VPN app](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-vpn-macos.md#use-a-signed-app) with `host-vpn personal --app PATH --team-id TEAM`. It requires a provisioned build. Choose **Disconnect** before quitting if you want to stop the tunnel.

**Source checkout.** After reopening your encrypted Scrapoxy group, [assign clients to different accounts](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/migration-from-scrapoxy.md#assign-clients-to-different-accounts-on-one-protected-port). Keep one local port and give each client its own temporary credentials. A failure does not switch the account.

**Source checkout.** You can [test a running Mihomo server in isolated Linux](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/device-bundle.md#send-a-test-through-the-running-server) and [deliver measured regional DNS to local Mihomo](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-subscription.md#deliver-a-measured-regional-dns-revision-to-local-mihomo). Remeasure and approve a changed DNS selection before refreshing the subscription.

**Source checkout.** In [Windows Kerberos settings](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/corporate-pac.md#windows-kerberos-в-desktop), choose mutual authentication before reviewing the corporate proxy. A new [SOCKS5 UDP session](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal.md#socks5-udp-for-one-service) still needs a fresh check even if the previous reply is visible.

**Source checkout.** If the network drops during a confirmed profile transfer, the [invitation page](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-subscription.md#automatic-recovery-on-the-invitation-page) can retry that delivery once within 30 seconds. Keep the original tab open.

**Source checkout.** For Windows Kerberos, [require mutual authentication](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/corporate-pac.md#взаимная-проверка-службы-и-многошаговый-обмен) with `--require-kerberos-mutual` in the CLI. On Linux you can [check the running Mihomo version](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/device-bundle.md#verify-the-running-mihomo-version-on-linux) with the owner’s PID and private configuration.

**Source checkout.** On a Linux host without home sharing, [pause the tunnel when a sign-in page is detected](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-linux-tun.md#pause-on-a-captive-portal). This relies on NetworkManager and does not sign you in.

**Source checkout.** If activation stalls, [stop waiting and retry in the same tab](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/device-invite.md#если-связь-прервалась-во-время-активации). An integrated client can [recover a lost subscription response](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-subscription.md#retry-a-lost-https-refresh) once within 30 seconds.

**Source checkout.** In [SSH profiles](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/ssh-port.md#desktop-gateway), select the optional HTTPS check before confirming a connection. After a network change on [Linux with NetworkManager](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/trusted-networks.md#returning-after-sleep-or-a-lost-route), the watcher normally waits for two matching readings before returning to a trusted Wi-Fi exit. A second return attempt within ten seconds needs three matching readings at least a second apart.

**Source checkout.** Test a local application rule on [Mac](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/app-routes.md#автоматический-выбор-на-mac) or [Windows](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/app-routes-windows.md). These diagnostics do not enable system routing.

**Source checkout.** After reviewing a Scrapoxy import, [open a private group on a fixed port](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/migration-from-scrapoxy.md#use-a-private-group-on-a-fixed-port-with-a-password). The port keeps one checked account until stopped. Copy the new password each time you start it.

**Source checkout.** To test local profiles on Linux, [compare two clients with one server](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/device-bundle.md#test-a-local-server-and-client-together) on loopback. On Windows, [check the installed service after sleep](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-windows-service.md#sleep-wake-and-network-changes) before you resume work.

**Source checkout.** Open **Gateway → Proxy network check**. [Check my IP](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/connection-review.md#check-my-ip-or-a-measured-exit) contacts ipify and proxycheck.io directly after confirmation. **Show measured exits** works offline. Checking a selected exit sends its IP to proxycheck.io. When both proxy and possible compromise are reported, Workbench pauses new connections through that exit in the common gateway and group ports for one hour across processes using the same data folder. Other processes pick up the pause on refresh. The salted IP hash and timestamps survive restarts. A report cannot identify an infected device.

**Source checkout.** Stop your personal port before [changing the corporate proxy or restoring a PAC backup](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/corporate-pac.md#смена-и-возврат-в-desktop). For [client checks on a Mac](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/device-bundle.md#test-a-local-server-and-client-together), the local HTTPS test verifies the certificate presented by the proxy.

**Source checkout.** A Linux administrator can [restore active home sharing](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-linux-tun.md#restore-active-home-sharing) after a short outage on the same connection. Sharing that you stopped manually stays off. On Windows, [use the reviewed regional DNS pair](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/dns-lab.md#regional-dns-pairs-on-windows) only with both clients stopped.

**Source checkout.** After activating an invitation, [check the entire subscription](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-share-tls.md#open-a-subscription-on-the-recipient-device) before copying or opening it. The limit is 1 MiB. A changed profile requires a new invitation. Client import remains a separate step. For an offline device bundle, [test each client and protocol](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/device-bundle.md#test-a-local-server-and-client-together) before saving.

**Source checkout.** If the [phone report](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-share-tls.md#check-up-to-three-ports-on-the-same-server) loses its reply, tap **Send report again** in the same tab within 12 seconds of starting the check. The original server deadline still applies. For each unconfirmed port, Desktop shows whether the server received a valid request before the report.

**Source checkout.** After an interrupted activation, [try once in the same tab](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/device-invite.md#claim-retry) within 30 seconds from the first press. Keep the same IP address. In Desktop, [measure a signed DNS revision](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/dns-lab.md#apply-a-signed-revision-in-desktop) before updating the two stopped clients.

**Source checkout.** On Windows, [compare the installed routes with your export](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-windows-status.md#compare-your-windows-export). On a Mac with a signed system helper, [prepare and release the optional PF filter](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-macos-service.md#optional-pf-filter) at a local console. It can block new connections after the tunnel stops. Existing connections may continue.

**Source checkout.** The experimental [Installed Windows tunnel](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-windows-service.md#start-and-stop-from-desktop) requires an administrator-installed service and explicit confirmation. It affects all users. Its firewall rules can leave the entire computer offline after a crash or restart. Prepare the [private kit](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/windows-tunnel-kit.md) and save the [local recovery instructions](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-windows-service.md#local-recovery) before activation. Windows enforcement is unverified.

**Source checkout.** An administrator can enable [Linux tunnel recovery after a network change](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-linux-tun.md#recover-after-a-network-change). The running service may reconnect through a different network. In Windows, [review the exact Kerberos service](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/corporate-pac.md#windows-kerberos-в-desktop) before opening a corporate PAC port.

**Source checkout.** Open [Personal nodes](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-nodes.md#check-nodes-in-desktop) to test your own VLESS, VMess, Trojan, Shadowsocks AEAD, Hysteria 2 or TUIC v5 entries. Only a successful check can open the selected port. You can also [save an SSH profile in My proxies](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/ssh-port.md#my-ssh-servers-in-my-proxies).

**Source checkout.** On a dedicated Linux gateway, [stop sharing while keeping the tunnel](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-linux-tun.md#control-home-sharing-in-desktop). Restarting the tunnel can resume sharing. For a trusted metered port, [automatic return](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-wake.md#events-and-limits) after Wi-Fi sign-in still requires a fresh check and prior authorization.

**Source checkout.** For a compatible Android client, check the Clash invitation before [downloading the private YAML file](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-subscription.md#schedule-exit-updates-in-mihomo). A new invitation can use the same tab and needs its own activation. Revocation stops downloads. Remove the profile and cached exits on the device too. On Mac you can [test a client and server together](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/device-bundle.md#test-a-local-server-and-client-together) with temporary local credentials.

**Source checkout.** [Replace a personal port with a password-protected VPN port](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-devices.md#open-a-password-protected-personal-port) after reviewing the connections that will close. A [Linux home gateway](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-linux-tun.md#use-a-dedicated-home-gateway) requires an isolated wired segment, a local administrator console and a dedicated machine. Its guard can disconnect every user.

**Source checkout.** [Windows can resume the same personal port](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-wake.md#events-and-limits) on an approved network after wake. A reported sign-in portal requires manual confirmation. On Linux, [startup protection](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-linux-tun.md#enable-the-guard-at-boot) can interrupt all network access. Enable it only with access to a local console.

**Source checkout.** For a [personal PAC port](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/corporate-pac.md#personal-pac-direct), approve each direct destination separately. Direct connections expose your local DNS lookup and outgoing IP. Use [OpenClash with fresh personal checks](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/router-profile.md#follow-personal-checks-with-openclash) to update an approved profile.

**Source checkout.** To [prepare a Windows tunnel](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-windows-status.md#export-a-personal-profile), choose Windows in VPN setup. Save a default route or a list of selected addresses. Start the compatible client separately and [check the routes](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-windows-status.md#check-selected-ipv4-routes). For one authorized TCP service, the Windows CLI also supports [WireGuard](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/wireguard-port.md#open-one-port-on-windows) and [OpenSSH](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/ssh-port.md#windows-command-line).

**Source checkout.** In VPN setup, [open a password-protected port](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-devices.md#open-a-password-protected-personal-port) for one checked personal access. For a Mac, [choose macOS when exporting](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-macos-service.md#select-the-target-system). Installing the service requires a signed helper. In Linux, [verify a recent guard snapshot](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-linux-status.md#verify-a-recent-firewall-snapshot) with `vpn-policy linux-status --verify-firewall`.

**Source checkout.** To route a Linux device through your HTTPS proxy, [prepare the profile and service pair](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-linux-tun.md) from a local console. In VPN setup, use **Installed Linux tunnel** with administrator authorization. [Check both routes](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-linux-status.md) before relying on them. Stopping the tunnel keeps the traffic block until you explicitly remove it. On a trusted network, you can separately [pause personal gateway recovery](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/trusted-networks.md#temporarily-pause-the-port-and-automatic-return).

**Source checkout.** In **Sources**, choose [Show VPN setup for this session](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-devices.md#save-a-personal-split-tun-profile). A confirmed reload opens the tools without starting a VPN. Select one checked account to save a split TUN profile. DNS goes directly to your TLS resolver. Other destinations stay outside the tunnel. After a [network change](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-wake.md#events-and-limits), wait for a fresh route check before resuming the personal gateway.

**Source checkout.** [Test a UDP client on loopback](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/network-lab.md#test-a-local-udp-client). A routine health poll keeps the current receive active. Changing the group or ending the session stops further replies.

**Source checkout.** In Gateway, [review a corporate PAC and start a personal port](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/corporate-pac.md#запуск-из-desktop). For isolated Linux testing, see the [split TUN with DNS over TLS](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vm-lab.md#personal-split-tun-with-dns-over-tls).

**Source checkout.** [Pause your gateway at home](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/trusted-networks.md#pause-at-home-and-resume-away), [manage a personal Windows VPN](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/host-vpn.md#windows-desktop) or [limit one port to a corporate PAC](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/corporate-pac.md#personal-pac-port). For an application without SOCKS support, [add a local UDP input](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-devices.md#send-udp-from-an-application-without-socks-support) to a measured profile.

**Source checkout.** [Manage a saved personal VPN on Windows](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/host-vpn.md#windows-cli) from the CLI, [compare rules for three trust classes](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-policy.md#compare-the-three-trust-classes) and [review what happens after sleep](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-wake.md#events-and-limits). The [regional DNS command](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/dns-lab.md#save-a-regional-choice-for-desktop-and-mihomo) can prepare both clients after a fresh check.

**Source checkout.** A [measured UDP export](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-devices.md#limit-a-udp-profile-to-one-application-port) can allow one port on your own echo server. A [Windows ownership check](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-port-windows.md) only verifies local core authentication. A [local helper session](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-helper.md#use-a-reviewed-local-profile) can verify the exact profile bytes before use.

**Source checkout.** In Gateway, [review one SSH port](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/ssh-port.md#desktop-gateway), [import local PAC destinations](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/corporate-pac.md#импорт-и-откат-в-desktop) into a stopped group or [compare browser observations](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-leaks.md#browser-evidence). [Choose one encrypted DNS server](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/dns-lab.md#prepare-desktop-and-mihomo-together) for the personal gateway and local Mihomo. Start each client separately after review.

**Source checkout.** In [Gateway → DNS Lab](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/dns-lab.md#start-the-personal-gateway-in-desktop), select an eligible personal account and review the saved resolver fingerprint. Confirm the choice for this session. For an isolated Linux guest, you can separately [authorize one automatic restart](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-lab-desktop.md#allow-one-automatic-restart). The host keeps its original routes.

**Source checkout.** To [use your own SSH server](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/ssh-port.md#review-and-connect), review the host fingerprint and one approved TCP destination with `ssh-port`. Confirm ownership and set a separate password for the local SOCKS5 port. A listening port does not prove delivery to the service.

**Source checkout.** The Linux AppImage clears inherited Workbench settings. For [one UDP session](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/portable.md#pass-an-echo-key-to-one-appimage-session), use `--udp-echo-stdin` and supply the echo endpoint and key through a private pipe. Starting the app alone never launches the UDP check.

**Source checkout.** To [export your DNS selection for sing-box](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/dns-lab.md#export-a-saved-selection-to-sing-box), provide your saved binding and client version. Confirm the preview digest before writing the new file and check it in the target client.

**Source checkout.** To [renew your UDP session](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal.md#socks5-udp-for-one-service), confirm another measurement before expiry. The client, port, upstream IP and byte counters stay the same. A failed or late measurement grants no extra time.

**Source checkout.** For an HTTPS client without PAC, [start one temporary CONNECT port](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/route-policy.md#use-one-connect-port-without-pac) in the group editor. Review each destination and approve the running ports. A direct route needs its own fixed IPv4 and port. Use this only on a trusted single-user computer. Other local processes can reach the same port.

**Source checkout.** In [Device subscription updates](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-subscription.md#diagnose-a-failed-update-on-android-or-iphone), use the last request number to check whether the device tried again. Correct a declared version only after checking it on the device. You can revoke one link separately. On Linux, [a Wi-Fi sign-in page](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-wake.md#events-and-limits) keeps delivery paused until connectivity returns and you approve it again.

**Source checkout.** In the [group editor](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/route-policy.md#export-from-desktop), review the client routes, check the selected group and confirm each direct destination. Import the PAC file into a compatible client. The PAC depends on the client and the current group port. Do not rely on it as a firewall.

**Source checkout.** In [My proxies → SOCKS5 UDP for one service](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal.md#socks5-udp-for-one-service), select the approved account in your encrypted file. Confirm the application address and lifetime before the live measurement. The port carries only UDP. Stop it before changing the account.

**Source checkout.** For [UDP to one service you own](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/proxybroker.md#relay-udp-to-one-application-on-your-own-server), use a separate personal SOCKS5 port and a verified echo service on that same IPv4 address. The client must supply its real UDP source port. This does not enable UDP for other applications automatically.

**Source checkout.** Use [`proxybroker find --judge URL`](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/proxybroker.md#select-a-saved-judge) with a private collection to require a saved echo from the exact service in the chosen profile revision. The filter makes no new request.

**Source checkout.** Use [`proxybroker find --dnsbl`](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/proxybroker.md#filter-by-saved-dnsbl-answers) to require existing clear answers from the chosen profile. It sends no new DNS requests.

**Source checkout.** On [Linux with GNOME](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/system-proxy-gnome.md#linux-desktop), start a personal gateway with the system proxy off. Review the change before confirming. Programs may ignore these settings. Avoid editing proxy preferences while the session is active.

**Source checkout.** In the [private WireGuard panel](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/wireguard-port.md#schedule-profiles-in-desktop), select a daily schedule, enter two to eight files and their UTC start times, then approve each pair. The displayed profile number changes on the same port. Reconnect long-lived clients if needed.

**Source checkout.** [Check a connection](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/connection-review.md) through your own HTTPS observer before changing settings. [System proxy](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/system-proxy.md) starts off and affects applications that honor the operating system preferences. To use APT or Docker CLI in new terminals, [review a shell profile](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/dev-clients.md#activate-apt-and-docker-in-new-shells). For an activated device, [edit its subscription](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-subscription.md#refresh-an-activated-device) and refresh it in the client.

An owner can [let one phone choose a country](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/phone-control.md#choose-a-country) from approved exits for that device. The client must refresh its subscription after the change. To check a file before importing it, [verify it with your installed client](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/device-bundle.md#check-with-installed-clients).

In the [browser extension](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/browser-extension.md#optional-manual-ip-measurement), request an IP check only after selecting the group. Disconnecting clears the result. For [LAN access](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/gateway-lan.md), use a separate password and check the selected network again after sleep or an address change.

**Source checkout.** To [run one trusted CI command](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/allowlist-from-usage.md#run-one-trusted-ci-command), choose a stopped group and specify the allowed hostnames, byte limit and timeout. `allowlist-from-usage run` limits traffic through the temporary port. By default the rules exclude direct connections. For trusted HTTPS jobs on Linux, combine [process isolation](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/allowlist-from-usage.md#require-private-networking-on-linux) and [destination checks](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/allowlist-from-usage.md#require-a-public-dns-answer-for-each-tunnel) with `--strict-linux --public-dns`. This mode rejects plain HTTP forwarding.

**Source checkout.** To use a private WireGuard profile for one application on Linux or macOS, start a [dedicated port](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/wireguard-port.md#use-several-profiles-or-existing-group-ports) from the standalone CLI or Python package. Approve exact destinations and connect to 127.0.0.1 with the temporary password. To [switch profiles on one port](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/wireguard-port.md#switch-profiles-on-one-port), pair each file with one UTC start time. Reconnect long-lived clients after a change. System routes remain unchanged.

**Source checkout.** For one service, open [Gateway → Private WireGuard port](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/wireguard-port.md#open-one-port-in-desktop) in Desktop. Review the file, address and lifetime before opening the port. The password appears only in this tab. Reloading hides it. Close the port explicitly when finished.

**Source checkout.** For a single PAC-aware client, [preview each destination](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/route-policy.md#export-client-routes-to-a-local-pac) and confirm every direct route, including [your local devices](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/route-policy.md#create-and-move-a-local-device-list). A block depends on client settings and an unused 127.0.0.1:9. Disconnect the PAC before stopping a group.

**Source checkout.** To [assign a different personal exit to each trusted network](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/trusted-networks.md#choose-a-private-exit-for-each-trusted-network), remember the approved exits and confirm automatic return for the chosen networks. A change drops existing connections and retains the port number. On an unknown network, the port remains paused.

**Source checkout.** For a [regional DNS Lab selection](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/dns-lab.md#run-a-regional-dns-selection), confirm the revision and the fingerprint of a previously checked local profile. The command leaves the operating system DNS settings unchanged.

**Source checkout.** In [DNS Lab](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/dns-lab.md#save-one-selection-for-the-gateway-and-mihomo), one comparison selects a DoT or DoH server for both Mihomo and a [personal port](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/proxybroker.md#resolve-the-personal-proxy-over-dot-or-doh). Approve the selection separately in each client.

**Source checkout.** For a [separate personal port](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/proxybroker.md#start-a-personal-port-from-the-cli), quit Desktop and use `proxybroker serve --data DATA --list-accounts` to review endpoints and revisions locally. Supply the selected account, revision and `--confirm-owner` to start. Other processes on this computer can use the port.

**Source checkout on Linux.** When using [your own Tailscale exit](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/tailnet-exit.md#linux-desktop), refresh the status after restarting the service. Manage a selection paused or resumed outside Workbench in Tailscale itself.

**Source checkout.** You can [let a phone stop and restart one device port](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/phone-control.md#stop-and-start-one-limited-personal-port) for up to five minutes. Clients must reconnect after a stop. Usage counters and deadlines still apply.

<a id="api"></a>

## Read the local API

**Source checkout.** With [`watch-jobs --snapshot-matches --until-unique N`](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/watch-jobs.md#wait-for-distinct-addresses-across-jobs) the client normally asks the server for just N distinct matches. Use `--min-per-job M` to require a contribution from every job.

**Source checkout.** For [one set of distinct private addresses](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/api.md#read-one-set-of-distinct-private-addresses), add `matches=true&until_unique=5&min_per_job=2` to the progress request for two jobs. Use the addresses only if `union.ready` is true.

**Source checkout.** When waiting for different addresses across jobs, add [`--min-per-job M`](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/watch-jobs.md#require-a-minimum-contribution-from-each-job) to require at least M unique contributions from each job.

**Source checkout.** [Wait for distinct addresses](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/watch-jobs.md#wait-for-distinct-addresses-across-jobs) with `watch-jobs --snapshot-matches --until-unique N`. Add `--sort latency` to keep the fastest measured copy of each address. A [resumed streaming search](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/run-stream-recovery.md#поведение-после-возобновления) fills its remaining queue without rebuilding previously admitted items.

**Source checkout.** Run [`watch-jobs --inspect-matches FILE`](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/watch-jobs.md#inspect-a-saved-wait-offline) to see how much time and how many requests remain after an interruption. Only a resume with the original key verifies the checkpoint.

**Source checkout.** For a joint wait across restarts, save [`--match-checkpoint FILE`](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/watch-jobs.md#resume-a-group-wait) with `--snapshot-matches --until-matches N`. Resume in the same workspace with `--resume-matches FILE` and the original order, key and limits.

**Source checkout.** For several jobs that must be ready together, use [`watch-jobs --snapshot-matches --until-matches 5`](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/watch-jobs.md#wait-for-every-selected-job) with each job ID. Output contains five current private addresses per job from a single snapshot. Check the exit code before using the list.

**Source checkout.** To compare private jobs at one moment, use [`GET /v1/jobs/progress?ids=A,B&matches=true`](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/api.md#read-private-matches-for-several-jobs-together). In the terminal, run [`watch-jobs --job A --job B --snapshot-matches --match-limit 20`](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/watch-jobs.md#take-one-private-snapshot) with your own IDs. This prints private addresses and exits. Use `--batch-matches` to keep watching.

**Source checkout.** For fresh results from a running search, add [`min_valid_seconds=60`](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/api.md#require-time-left-before-selecting-a-job-result) to `matches=true`. The server skips addresses with a minute or less left before selecting the first results. The [watch client](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/watch-jobs.md#select-by-remaining-lifetime) accepts `--min-valid-seconds 60` with `--matches`, including continuous output. For 2–50 private jobs, repeat `--job ID` with [`--batch-matches`](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/watch-jobs.md#follow-several-private-searches). Replace each job’s list separately. The output contains private addresses.

**Source checkout.** Use [`wait-profile`](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-subscription.md#watch-one-refresh-after-a-core-or-profile-change) with a subscription revision and the earlier counter. Check `full` for a new complete write. A 304 or a completed write cannot prove that a phone imported the file.

**Source checkout.** To [continue a wait for fresh matches](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/watch-jobs.md#continue-an-interrupted-wait-for-matches), use `--match-checkpoint FILE` with `--until-matches`. After an interruption, replace it with `--resume-matches FILE`. Keep the key, filters and limits. The client reads a new snapshot within the original deadline.

**Source checkout.** For a private search in progress, use [`watch-jobs --matches --sort latency --max-latency-ms 150`](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/watch-jobs.md#select-by-measured-latency). The same controls work in [the API](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/api.md#poll-the-results-of-a-private-job). They change the returned list, leaving the job running with its original goal.

**Source checkout.** On your own signed requests, add `--diagnostics` when recording. Use [`owner-har --review-failures first.har second.har`](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/owner-fetch.md#review-http-failures-offline) offline to distinguish proxy refusal from service responses and see the latest retry deadline.

In **API Keys**, issue a read key for the collection you need. Supply it via the environment. The API port is separate from the gateway port. The example uses the default on a POSIX shell and keeps the key out of the URL and command arguments.

```sh
printf 'Authorization: Bearer %s\n' "${PROXY_WORKBENCH_KEY:?}" |
  curl -qfsS --noproxy '*' -H @- http://127.0.0.1:8765/v1/results
```

For HTTP 403, check the key's permissions and collection. For a lost response to a job submission, repeat the same request with its original idempotency key. [API guide and examples](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/api.md)

**Source checkout.** Use [ProxyBroker --verify-ssl](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/proxybroker.md#require-verified-service-certificates) to require verified HTTPS measurements of the target. Recheck older entries without that evidence. For an unconfirmed Webshare request use [the saved history in Desktop](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-replacement.md#recover-a-standalone-request-in-desktop) to avoid submitting it twice.

**Source checkout.** After losing a Webshare submission reply, [verify the existing job](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-replacement.md#recover-a-lost-queue-reply) against a fresh list. Do not send a second replacement request. [HAR measurements](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/owner-fetch.md#record-one-private-har) report response header, transfer and payload sizes separately.

**Source checkout.** [Open a result by ID](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/api.md#open-a-result-card-while-a-list-is-loading) with `read.results.detail`. In [ProxyBroker](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/proxybroker.md#match-any-verified-protocol-in-an-existing-script) use `--verified-types` with `find` or `grab` to select by measured capabilities.

**Source checkout.** To compare two approved ports, [open a signed test response in Chrome DevTools](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/owner-fetch.md#inspect-a-signed-text-response-in-chrome-devtools). Recording requires a matching digest and separate consent.

**Source checkout.** For a [ProxyBroker server script](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/proxybroker.md#require-response-codes-and-stop-on-errors), set matching thresholds on the private port before running the script. Only plain HTTP status codes are visible. A rejected request is never replayed.

**Source checkout.** For [self-hosted Firecrawl and Crawl4AI](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/change-monitor.md#run-the-self-hosted-http-servers-with-compose), review the pinned server images and add `--compose-server` to an approved Desktop page check. Workbench retrieves the page through one personal port. The local API receives the verified HTML. For changedetection.io, [prepare the dedicated proxy file](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/change-monitor.md#native-changedetectionio).

**Source checkout.** To reuse an older Python consumer, [preserve ProxyBroker 0.3.2 output](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/proxybroker.md#keep-proxybroker-032-output) with `--legacy-output`. The adapter reads approved private results.

**Source checkout.** For a private job, [watch-jobs --matches --wait-s 12](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/watch-jobs.md#see-partial-results-of-one-private-search) can wait on an unchanged result. Use [owner-har](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/owner-fetch.md#keep-and-repeat-several-verified-checks-in-one-har) for a private log of explicitly approved requests to your own test page. To [wait only for the first two usable results](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/watch-jobs.md#stop-after-the-first-n-current-matches), add `--until-matches 2 --min-valid-seconds 120` to a single-job `watch-jobs --matches` command. Use the private output only on exit 0. Exit 4 means the job ended below your target. The job and measurement cursor are unchanged.

**Source checkout.** To see addresses before a private search finishes, use [watch-jobs --job ID --matches](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/watch-jobs.md#see-partial-results-of-one-private-search) in a private terminal. The cursor file records positions only. Keep the printed addresses out of shared logs.

**Source checkout.** When [polling a private job](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/api.md#poll-the-results-of-a-private-job) with `matches=true`, send the last `ETag` unchanged in `If-None-Match`. A `304` keeps the previous sample and its original time. Check expiry before using each result.

**Source checkout.** For an approved test page, [check the diagnostic User-Agent](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/owner-fetch.md#check-the-headers-on-your-test-service). To [match observed protocols](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/proxybroker.md#match-any-verified-protocol-in-an-existing-script) in a local script use `proxybroker run --verified-types`.

**Source checkout.** A [storage failure during a signed request](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/owner-fetch.md#recover-from-a-storage-error) can leave a pending pause even after restart. Observe `Retry-After`. If the time is unknown, check with the service owner before continuing.

**Source checkout.** To reuse an existing ProxyBroker script, [keep shared arguments before find or grab](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/proxybroker.md#keep-a-shared-command-prefix). Use only local input files and allowed results.

**Source checkout.** A local page monitor can [keep one port across two trusted networks](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/change-monitor.md#keep-one-port-across-two-trusted-networks). Change networks between commands and use the new access ID with the existing state directory.

**Source checkout.** Run [a limited series of approved page checks](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/change-monitor.md#run-a-bounded-series) on Linux to save text revisions in changedetection.io. For a test service, [compare approved JSON fields in two HAR files](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/owner-fetch.md#compare-verified-json-fields) offline. Use the same signed page, group and preset for both recordings.

**Source checkout.** A [streaming run](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/api.md#start-a-run) keeps a single queue limit across sources. Use [one metered browser port across trusted networks](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/mcp-status.md#keep-one-browser-port-across-trusted-networks) with the current access ID. The [Windows instructions](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/mcp-windows.md) cover Playwright MCP and Browser Use. Native Windows operation remains unverified.

**Source checkout.** For an approved personal port, [set the TCP backlog and HTTP connection mode](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/proxybroker.md#choose-the-tcp-queue-and-http-request-mode) before starting `proxybroker serve`.

**Source checkout.** [Reconnect a saved SSH profile](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/ssh-port.md#reconnect-after-a-dropped-ssh-connection) after the old connection closes. When a personal TLS batch stops, Desktop can resume unfinished rows with fresh consent. A refusal from the service stops the batch. Use [saved receipts](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/owner-fetch.md#review-a-session-offline) to find failures in an authorized session offline.

**Source checkout.** Read [older ProxyBroker queue fields](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/proxybroker.md#read-a-legacy-queue-report) or [connect an existing script to a personal port](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/proxybroker.md#serve-an-existing-personal-port) from the owning Desktop process.

**Source checkout.** [Stream checked records to multiple consumers](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/proxybroker.md#stream-a-collection-to-several-consumers) or [look up your latest delivery](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/owner-fetch.md#look-up-the-latest-delivery-in-a-private-session) using a protected session file.

**Source checkout.** [Compare saved DNS answers](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/target-health.md#compare-saved-dns-answers) with your own reference or [test an installed Playwright MCP](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/mcp-status.md#run-the-export-through-installed-playwright-mcp) on one approved page. For a fixed subscription, the owner API can [verify a client upgrade](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-subscription.md#verify-a-core-upgrade-on-the-same-https-link).

**Source checkout.** [Review saved trust evidence](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-policy.md#screen-a-batch-of-saved-measurements) before approving a route. The report grants no access. For your own test site, [record an agreed diagnostic response in HAR](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/owner-fetch.md#record-a-verified-test-response).

**Source checkout.** [Test a Playwright MCP export in Chrome](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/mcp-status.md#test-the-playwright-mcp-export-in-local-chrome) before sharing it with a local client. Use [local lists with ProxyBroker](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/proxybroker.md#select-from-several-local-provider-lists) or [review proposed replacements](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-replacement.md#prepare-a-batch-of-proposals) without changing an account.

**Source checkout.** You can [compare one owned page through two groups](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/owner-fetch.md#compare-two-approved-groups) or [prepare paused watches](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/change-monitor.md#prepare-paused-watches) for up to five pages. Review each route, limit and monitoring interval before enabling scheduled requests.

**Source checkout.** [Allow a private search over MCP](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/mcp-status.md#let-an-agent-check-its-own-collection) only for the chosen collection, profile, countries and traffic limits. For [Crawlee](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/crawlee.md#verify-live-desktop-accounting-on-loopback), assign levels to your own ports and check each device allowance.

**Source checkout.** Install the [Python and JavaScript Crawlee adapters](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/crawlee.md#install-the-local-packages). To [choose among free, owned and paid routes](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/crawlee.md#use-a-native-crawlee-configuration), approve each listener and set a byte ceiling for paid access. To watch a page you control, use [Docker Compose](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/change-monitor.md#run-the-converters-with-docker-compose).

**Source checkout.** [Continue a private search](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/api.md#continue-a-private-search-after-a-short-queue) with its remaining budget. For diagnostics, [repeat one authorized GET](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/owner-fetch.md#repeat-one-recorded-get), [compare several pages on one host](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/change-monitor.md#check-several-pages-on-one-host) or [inspect a local ProxyBroker selection](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/proxybroker.md#inspect-a-local-selection).

**Source checkout.** To let trusted CI runners [fill a missing image through one private gateway](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/oci-cache.md#allow-private-runners-to-fill-the-cache), pin the digest and client certificates and explicitly approve the shared budget. Offline serving remains the default.

**Source checkout.** For repeat [private searches](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/quick-find.md#поиск-через-локальный-api), use the same request and key. To check a page you control, [select an approved Desktop listener](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/change-monitor.md#select-the-approved-port-through-desktop) or [choose a Crawlee tier before the session](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/crawlee.md#choose-an-approved-tier-before-a-session).

**Source checkout.** [Read progress](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/api.md#read-progress-and-decide-what-to-do-next) with `?progress=true`. MCP can [save an exact count](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/mcp-status.md#export-an-exact-count-without-showing-addresses-to-the-client) from an approved private job. For a service in LXC, [check which version actually started](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/proxmox.md#как-проверить-результат-обновления).

**Source checkout.** The [n8n Private Find node](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/n8n.md#find-approved-endpoints-by-country) handles API timestamps between two clock ticks. Expired results still fail validation.

**Source checkout.** [View the country recorded at check time](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/api.md#recorded-exit-geography). [Read several private queues together](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/api.md#continue-a-private-search-after-a-short-queue) and [authorize each HTTPS origin in an MCP run](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/mcp-status.md#require-the-owners-local-robotstxt-rules).

**Source checkout.** [Preview the next private queue](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/api.md#continue-a-private-search-after-a-short-queue) using `advance_from`. For a signed GET, a [temporary receipt tag](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/owner-fetch.md#match-an-exit-to-a-receipt) can compare the addresses reported by your service.

**Source checkout.** [Read several job counters in one request](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/api.md#poll-several-jobs-in-one-snapshot). In ProxyBroker, [require evidence of every requested protocol](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/proxybroker.md#require-verified-protocols) with `--strict` on a private collection.

**Source checkout.** [Serve an approved listener in a legacy script](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/proxybroker.md#serve-an-existing-personal-port) or [reuse one Crawlee session](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/crawlee.md#reuse-one-desktop-session). Check a [private OCI manifest](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/oci-cache.md#check-one-approved-manifest-from-the-runner) before a build. The [Home Assistant panel](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/home-assistant.md#проверка-установки) separates setup issues from API failures.

**Source checkout.** [Filter saved ProxyBroker results](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/proxybroker.md#filter-by-an-existing-address-list) by your own list, [compare two approved GETs](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/owner-fetch.md#record-and-compare-with-the-local-client) or [compare a page with the last successful check](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/change-monitor.md#compare-with-the-last-successful-check). MCP checks [local robots rules](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/mcp-status.md#require-the-owners-local-robotstxt-rules) when resuming. On Mac, [curl_get](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/app-routes.md#запуск-системного-curl-на-mac) binds a single request to a verified client.

**Source checkout.** In [ProxyBroker](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/proxybroker.md#read-a-private-collection-directly), use `--max-latency-ms` and `--sort latency` for fresh measured results. For a single page you own, [Crawlee can use the approved local port](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/crawlee.md#read-the-approved-port-from-desktop). A [Firecrawl converter](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/change-monitor.md#firecrawl) can compare page content offline after the approved request.

**Source checkout.** Use [proxybroker scopes](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/proxybroker.md#read-a-private-collection-directly) to choose an existing collection and profile. Supply their revisions to read fresh results without exporting a JSON file. Repeat the selection after a revision changes.

**Source checkout.** A local script can [report an incomplete response](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/owner-fetch.md#report-an-incomplete-response) to the signed GET API. Enable feedback at startup, request a receipt and return it within two minutes. This pauses the service for at least five minutes and sends no extra GET.

**Source checkout.** For one signed GET to your service, [choose a named preset](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/owner-fetch.md#named-request-presets) before comparing HAR files. Use the same page and request settings. For [an existing ProxyBroker script](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/proxybroker.md#run-an-existing-script), choose a trusted local script and a fresh export of your own results. The script runs with your normal Python permissions.

**Source checkout.** A service pause on [your signed GET](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/owner-fetch.md#read-the-response) survives a Desktop restart. Respect the local Retry-After header across pages of that service. When viewing [filtered results](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/api.md#page-through-a-filtered-result-list), keep the same filters to reuse the current index.

**Source checkout.** [Private search](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/quick-find.md) uses existing per-address indexes to avoid reading the entire access history on each refresh. If a provider limits requests, check the next retry time before refreshing. A missing live device counter is shown as unavailable.

To read fresh results without starting another check, use [the saved matches endpoint](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/api.md#read-saved-private-matches) or add `--cached-only` to `quick-find`. For example, `--min-valid-seconds 120` keeps results with more than two minutes of validity left. A short list does not trigger a retry.

**Source checkout.** When polling the same selection, send its previous `ETag` in `If-None-Match`. Keep the original data on a 304. For your own service, you can [allow another connection attempt to the local gateway](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/owner-fetch.md#optional-connection-retries) before sending a request.

**Source checkout.** To [page through filtered results](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/api.md#page-through-a-filtered-result-list), keep the filters unchanged between pages. For a service you control, you can [record one redacted HAR](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/owner-fetch.md#record-one-private-har) with separate approval at startup and in the request.

**Source checkout.** A [search of saved measurements](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/quick-find.md#получить-только-готовые-результаты) can return the requested number without another live check. If a job pauses with its request budget exhausted, [resume the same job](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/run-stream-recovery.md#поведение-после-возобновления) to settle the queue without raising the limit.

**Source checkout.** To [share an MCP budget](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/mcp-status.md#share-one-agent-budget-across-restarts) across processes for a single agent, create the file once with `--init-budget` and use the same path for `--budget-file` in each process. Restarting does not renew the byte allowance.

**Source checkout.** To check the remaining allowance without starting the server, run `proxy-workbench mcp-status --budget-status FILE` with an absolute path.

**Source checkout.** For a fixed MCP job, add `--run-robots` to `--allow-run` and [save local rules](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/mcp-status.md#require-the-owners-local-robotstxt-rules) for your service. Workbench reads them again on resume. This setting does not control an external browser.

**Source checkout.** To [cancel the approved MCP run](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/mcp-status.md#cancel-the-approved-run), start the server with `--allow-run` and `--allow-cancel`. The client calls `cancel_run()` without a job ID. The same key needs permission to read and control that job.

**Source checkout.** To [monitor one page you control with Crawl4AI](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/change-monitor.md#crawl4ai), confirm the host and ownership marker. The private gateway retrieves the page. A local container processes the verified response without network access.

<a id="export"></a>

## Export results

**Source checkout.** Use [signed installation instructions](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/device-invite.md#signed-install-guides) on the invitation page. For URI lists, [approve each unsupported `socks5h` row](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/device-bundle.md#approve-individual-uri-omissions) before leaving it out. The remaining rows must pass all selected client checks.

**Source checkout.** In **Sources → My proxies**, select checked personal SOCKS5 entries and choose [Telegram QR](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/telegram-profile.md#desktop). The saved HTML exposes logins and passwords. Keep it private. For [signed regional updates](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/region-presets.md#update-several-countries-together), repeat `--country` for each country you need.

**Source checkout.** [Download client requirements](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-subscription.md#compare-core-versions-for-all-active-subscriptions-offline) and use `vpn-compat` to check the declared versions offline. For Telegram, [combine checked SOCKS5 and MTProto links](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/telegram-profile.md#combine-checked-socks5-and-mtproto) in a private page. Its QR codes contain credentials.

**Source checkout.** [Reissue several client bundles](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/device-bundle.md#reissue-several-bundles-together) under a new folder with one approval. In **Results**, [compare verified JSON fields](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/owner-fetch.md#compare-verified-json-fields-in-desktop) in two local HAR files without repeating the requests.

**Source checkout.** [Verify saved bundles](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/device-bundle.md#verify-the-files-before-handoff) offline with `--verify-files` and the original manifest digests before sending them. You can also [reuse a ProxyBroker text report](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/proxybroker.md#reuse-a-saved-text-report) as a filter on current local results.

**Source checkout.** Use **Results → Owner HAR journals** to [review one saved series or compare two](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/owner-fetch.md#review-saved-journals-in-desktop). After assigning local DNS, [reopen the delivery receipt](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-subscription.md#reopen-a-dns-delivery-receipt) in the same listener session to check which files were sent.

**Source checkout.** In [paired IPv6 checks](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-history.md#check-a-site-and-a-separate-ipv6-echo), select rows under the site, exit or combined filter. Confirm any plaintext credential export separately. Use the [verified JSON journal](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/owner-fetch.md#keep-verified-json-in-desktop) only for test responses whose exact digest you know.

**Source checkout.** Keep the same files and order to [export selected personal nodes](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-nodes.md#export-selected-rows-from-several-files). The export can contain credentials. For your own signed requests, an optional [Desktop HAR journal](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/owner-fetch.md#keep-a-diagnostic-journal-in-desktop) collects up to 100 explicitly approved observations. Export it before closing the app.

**Source checkout.** For a saved [IPv6 check](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-history.md#export-completed-site-and-echo-matches), choose `--require exit` or `--require site` to filter on one observation. The default requires both. Use [`owner-har`](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/owner-fetch.md#compare-stability-and-speed-offline) to compare the success rates and median times of two saved series without sending requests.

**Source checkout.** Before a saved SSH batch, use [`ssh-port estimate --quote FILE`](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/ssh-port.md#estimate-monthly-vps-costs) with your own rates. The [signed domain list](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/asset-catalog.md#select-a-signed-domain-blocklist) can also be selected for offline policy or DNS export.

**Source checkout.** Match [private SOCKS5 setup links](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/telegram-profile.md#import-your-own-socks5-links) with `telegram-profile --socks-links FILE` and the original saved checks. For a [bundle for several clients](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/device-bundle.md#require-every-client-to-pass-in-offline-ci), `--require-client-matrix` stops delivery if a required check is missing or fails.

In **Results**, apply filters first and review the count. Choose TXT for one address per line, CSV for a table or JSON for another program. Exported files are snapshots. Check freshness again before using an old file. Keep credentials, private lists and diagnostic reports out of public issues.

To export existing measurements again without a new check, use the same directory as before.

```sh
proxy-workbench export --data ./my-run --top 20 --sort quality
```

**Source checkout.** For an [Android pool](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-vpn-android.md#export-from-workbench), choose previously checked Trojan rows, review their order and approve a fresh check. The file `pool.txt` contains plaintext passwords and omits the desktop destination limits. Transfer it privately and delete plaintext copies after import.

**Source checkout.** For devices on this computer you can [approve one measured DNS revision for several subscriptions](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-subscription.md#approve-one-dns-revision-for-several-local-subscriptions). To export a private snapshot on a local schedule, see [Gitea Actions](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/export-events.md#schedule-a-private-snapshot-with-local-gitea-actions).

**Source checkout.** On Linux, use [Open in Clash](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-share-tls.md#open-a-subscription-on-the-recipient-device) after checking the subscription. Refresh it in the client. Revoking the address does not delete the saved profile. A [regional DNS update in sing-box](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-subscription.md#deliver-a-measured-regional-dns-revision-to-local-sing-box) requires a fresh measurement and approval.

**Source checkout.** After [restoring a ZeroOmega backup](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/omega-profile.md#restore-your-previous-route), select your previous profile again. Restoring settings can leave the browser on the system proxy.

**Source checkout.** For a verified personal node, [export a password-protected local port](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-nodes.md#export-a-local-port-for-mihomo-or-sing-box) for Mihomo or sing-box. Keep the output directory private. Check the client with the single approved service.

**Source checkout.** In **Rotating Gateway → Group ports**, [export local HTTP ports as CSV](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/group-csv.md). Match the column order and delimiter to your client. The file contains no passwords.

**Source checkout.** Before [refreshing a regional sing-box profile](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/dns-lab.md#update-a-regional-sing-box-profile), save the previous revision and digests. Review the new preview before replacing the local file.

**Source checkout.** To [schedule private GitHub snapshots](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/export-events.md#schedule-a-private-github-snapshot), use `export-events github-workflow` with a list of your own approved addresses. Generating the workflow is offline. Only install it on a trusted runner for a private repository. Its commits retain addresses even after expiry.

**Source checkout.** For a one-time transfer, [create a private Git bundle](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/export-events.md#transfer-one-private-snapshot-offline) with the selected local group ports. Keep the unencrypted file private and check its expiry.

**Source checkout.** For a successful private node check in **Results**, [download a split TUN profile](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-nodes.md#download-from-desktop). To share your own SOCKS5 settings with your phone, [export a Telegram page from the encrypted file](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/telegram-profile.md#export-from-the-encrypted-file). Keep both files private. The page and its QR codes contain plaintext credentials.

**Source checkout.** [Export personal IPv6 matches](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-history.md#export-ipv6-matches-for-your-program) from the stopped encrypted vault after checking both the exit and the target. An export with credentials contains plaintext secrets. For local port snapshots, [resume the same Git history](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/export-events.md#continue-the-same-history) after checking the previous commit.

**Source checkout.** For a running personal gateway, choose **Gateway → Developer tools → ZeroOmega** to [download the backup](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/omega-profile.md#download-from-desktop). Save your original extension settings first. Restoring the file replaces them. To keep scheduled snapshots of local ports, [create a separate private Git repository](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/export-events.md#private-git-repository-of-running-group-ports).

**Source checkout.** For an activated Clash link, [review installed Mihomo](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-subscription.md#check-the-installed-mihomo-core-from-desktop) before pinning its profile. A change to the selected exits pauses delivery until the next check. This cannot verify the phone’s version.

**Source checkout.** Add a port to a [copy of your ZeroOmega settings](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/omega-profile.md#add-a-gateway-to-your-existing-settings). The separate [single-address TUN export](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/personal-nodes.md#export-a-split-tunnel) contains node credentials. Keep that folder private.

**Source checkout.** Use a separate local Git repository to [share aggregate reports](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/export-events.md#publish-reports-to-a-local-git-reader). To [install or update a community profile](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/profile-gallery.md#local-sync), obtain the approved commit from the moderator.

**Source checkout.** To [serve an approved profile to one router](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/router-profile.md#serve-one-router-over-https), use a private HTTPS address and name the router's IP. Keep the URL file private. The host needs current checks. Windows requires [owner-only TLS files](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-share-tls.md#windows-setup).

**Source checkout.** [Reissue a private bundle](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/device-bundle.md#reissue-a-checked-bundle) for compatible installed clients in a new directory. The old bundle stays intact.

**Source checkout.** On Windows with Python 3.13 or later, keep [periodic snapshots of running group ports](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/export-events.md#periodic-private-snapshots-of-running-ports) on a private local drive. Approve a new session after a port restarts.

**Source checkout.** [Save several authorized measurements in one HAR](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/owner-fetch.md#save-several-checks-in-one-har) with `owner-har --timeline`. To append a new measurement, pass the previous file with `--before` and select a fresh output file.

**Source checkout.** [Save one queue](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/proxybroker.md#save-a-queue-to-a-new-file) with `proxybroker find -f txt -o addresses.txt` and your input options. To replace a regional DNS pair, [stop both clients and approve the new revision](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/dns-lab.md#refresh-a-saved-regional-pair).

**Source checkout.** [Refresh a router file](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/router-profile.md#follow-my-proxies-without-re-exporting-checks) from personal measurement history. [Check profiles for several clients](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/device-bundle.md#check-several-saved-profiles-with-a-server-snapshot) against one saved server snapshot.

**Source checkout.** [Save one Podkop outbound](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/router-profile.md#save-a-podkop-outbound-directly-from-vpn-setup) in VPN setup. For an encrypted DNS profile, [check the export in your installed sing-box](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/dns-lab.md#check-the-dns-profile-with-an-installed-sing-box).

**Source checkout.** [Confirm exact DIRECT names for local subscriptions](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-subscription.md#allow-exact-direct-exceptions-on-a-local-subscription) separately. [Check device delivery](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/device-invite.md#как-читать-проверку-подключения) after activation or [export one Podkop outbound](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/router-profile.md#prepare-a-podkop-outbound-from-the-cli) for a router.

**Source checkout.** In VPN setup, [choose two private HTTPS proxies in order](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-devices.md#use-two-personal-https-proxies-in-order). The saved Mihomo profile permits just one checked hostname on TCP port 443. Keep the downloaded file private.

**Source checkout.** [Recheck a saved bundle](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/device-bundle.md#recheck-a-saved-bundle) after a client upgrade. On macOS or Linux, [save dated snapshots](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/export-events.md#periodic-private-snapshots-of-running-ports) of selected running group ports.

**Source checkout.** In VPN setup, [save the Passwall2 links and measurements](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/router-profile.md#save-passwall2-links-directly-from-vpn-setup) from the same selection.

**Source checkout.** For an OpenWrt router, [preview Passwall2 links](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/router-profile.md#prepare-passwall2-links-from-the-cli) and approve saving the new file. Keeping it up to date from local files requires a separate approval.

**Source checkout.** [Export a workspace from a stopped Compose volume](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/workspace-plan.md#export-from-the-compose-volume). Stop the API normally and keep the volume. A forced stop can leave pending SQLite changes. For a complete set of 3.1.0 downloads, use the [offline checksum list](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/signing.md#release-310).

**Source checkout.** To [serve images to CI runners](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/oci-cache.md#serve-private-ci-runners-over-mutual-tls), use mutual TLS and provide the IP and certificate fingerprint for each client.

**Source checkout.** Use `export-events --collect` to [keep local summaries](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/export-events.md#collect-summaries-on-disk) across interruptions without duplicating recent events. Summaries omit addresses. To [resume a saved queue](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/proxybroker.md#resume-a-saved-queue), pass its cursor with the same input file.

**Source checkout.** To save summaries for one collection in a [dedicated local folder](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/export-events.md#archive-reports-for-one-collection), run `export-events --archive DIR --collection ID --once`.

**Source checkout.** In VPN setup, choose HomeProxy and [save checks.json with the links](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/router-profile.md#choose-the-best-measured-nodes) before ranking nodes in the CLI. Keep the two files together without editing them. To [refresh from disk](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/router-profile.md#refresh-homeproxy-from-local-files), review the exact input and approve the new destination separately.

**Source checkout.** For an [activated device subscription](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-subscription.md#require-a-compatible-core-on-an-activated-device), the owner can set the minimum and installed version of the core. An incompatible or missing version blocks refresh, including a conditional request. For local applications, [export only your selected group ports](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/export-events.md#private-archive-of-local-group-ports) to a private folder.

**Source checkout.** Use [telegram-profile --batch](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/telegram-profile.md#choose-a-saved-address) for a local list of up to 32 of your checked SOCKS5 addresses without passwords. Keep the page private. Its freshness label cannot revoke copied links.

**Source checkout.** To [export your own MTProto settings](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/telegram-profile.md#export-your-own-mtproto-addresses), start with `telegram-profile --mtproto FILE`. Confirm the selected rows before saving. The HTML and QR codes contain unencrypted secrets. No Telegram connection is tested.

<a id="faq"></a>

## Frequently asked questions

### How do I filter by country offline?

Choose a local DB-IP Country Lite CSV or its gzip file in the country database settings, or pass `--geoip-db` in the CLI. This format contains a first address, last address and country code. An unknown address cannot satisfy a country filter. The address you connect to and the IP seen by your service may be in different countries. [Issue 5](https://github.com/DavidVoitenko/proxy-workbench/issues/5)

### Can I run this on a NAS without a desktop?

Yes. The [Docker guide](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/docker.md) covers the source checkout. Set different private credentials for the API and gateway and retain the data volume. For an existing export you can start only `api` and `gateway`. On an empty volume there are no results to serve yet. [Issue 4](https://github.com/DavidVoitenko/proxy-workbench/issues/4)

### How do I suggest a source?

Use **Sources → Suggest a source** in the source checkout. Check the catalog first. Review the counts and submit only a link you have permission to share. If the source already exists, you can enable it for the next collection. [Source formats and submission](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/source-proposal.md) · [Issue 6](https://github.com/DavidVoitenko/proxy-workbench/issues/6)

Leave the repository field empty for the project’s GitHub page, or [choose a GitHub or Gitea repository](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/source-proposal.md#send-a-proposal-to-a-different-repository). Opening the draft shares it with the selected host. Submit it yourself after review.

### Which changes are available in my version?

Compare your version with the [published releases](https://github.com/DavidVoitenko/proxy-workbench/releases). The [development matrix](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/implementation.ru.md) describes the checkout. The [roadmap discussion](https://github.com/DavidVoitenko/proxy-workbench/issues/17) is open to suggestions.

**Source checkout.** To repeat a [local DoT or DoH check](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/dns-lab.md#reuse-a-dot-or-doh-selection-in-dns-lab), run `dns-lab run-profile` with the saved selection, original profile and same CA certificate. This leaves the computer’s DNS settings unchanged.

**Source checkout.** Before an update, stop all database writers. You can [verify an encrypted recovery point](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/update-preflight.md#create-an-encrypted-recovery-point) and restore it to a new folder. For diagnostics, [compare TCP and UDP](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/network-lab.md#compare-tcp-and-udp-with-one-group-profile), [compare HAR files](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/redirect-report.md#before-and-after-a-network-change) or [review PAC rules](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/corporate-pac.md). If a restore stopped unexpectedly, first stop the old process. [Repeat the restore](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/update-preflight.md#check-the-saved-point-and-rehearse-a-restore) with `--resume-restore` for the same archive and destination.

**Source checkout.** On a Mac without a ready Apple model, you can [select a running local Ollama model](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/local-explanation.md#in-the-desktop-app). To compare repeated failures, [review incident history](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/target-health.md#review-incidents-and-recovery). Before updating, [rehearse opening the database](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/update-preflight.md#rehearse-database-opening) on a temporary copy.

**Source checkout.** After Wi-Fi sign-in, the [recovery panel](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-wake.md#recovering-an-interrupted-setup-after-wake) refreshes automatically. Creating a replacement link still requires confirmation. To [compare snapshots](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-leaks.md#combine-observer-and-webrtc-files-offline), add optional WebRTC files to the before and after observations in VPN setup. To [measure twice with one approval](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-leaks.md#measure-twice-with-one-approval), use your own service and keep this tab visible. Confirm the VPN connection separately. Observed addresses can be shown for 60 seconds and are excluded from the download.

**Source checkout.** [Desktop notices route loss](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-wake.md#events-and-limits) even with the browser closed. Review delivery again when the network returns.

**Source checkout.** On Linux with NetworkManager, set `PROXY_WORKBENCH_HOST_VPN=1` before launch to enable [temporary WireGuard profiles](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/wireguard-profile.md#временный-wireguard-в-desktop-linux) in **Gateway**. Confirming a connection can change system routes and DNS.

**Source checkout.** Open **Sources → VPN setup** and create an HTTPS invitation. To [include your screenshots](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/device-invite.md#invitation-pictures), attach them before sharing the link. The first person to activate the invitation receives the images.

**Source checkout.** Before saving a file, [check versions against the installed core](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/device-bundle.md#create-a-snapshot-from-the-installed-server-core). Review [direct connections for your own sites](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/country-routes.ru.md#как-подключаться-к-своим-сайтам-напрямую) and confirm exposure of your IP. [Separate UDP exports](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-devices.md#separate-measured-exports) use the measured address.

**Source checkout.** In VPN setup you can [check up to three ports from a phone](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-share-tls.md#check-up-to-three-ports-on-the-same-server) with one link. This requires a private HTTPS address, configured ports and recipient approval. For WhatsApp, [start the dedicated service on your Linux host](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/whatsapp-proxy.md#review-and-start).

**Source checkout.** [Check client requirements](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/device-bundle.md#apply-the-servers-client-requirements) before export. For [encrypted DNS in Mihomo](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/dns-lab.md#export-dot-or-doh-to-mihomo), confirm the client trusts the certificate issuer. To [refresh OpenClash](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/router-profile.md#refresh-openclash-from-a-local-subscription), use a local subscription file.

<a id="help"></a>

## Troubleshooting

**Source checkout.** If Webshare stopped responding, [retry verification in Desktop](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-allowlist.md#retry-verification-on-an-unstable-connection). The additional reads do not repeat the change. On the phone, [restore an interrupted report](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-share-tls.md#repeat-a-check-after-an-interruption) in the original tab before the deadline.

**Source checkout.** Under **VPN setup → Device access**, [review and assign the measured DNS revision](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-subscription.md#use-the-desktop-panel) for local subscriptions. Refresh each client, then check delivery before you close the panel. A full write does not establish that the client imported its file.

**Source checkout.** After a pause, [Proxy-Cheap and Proxy-Seller](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-adapters.md#retrying-proxy-cheap-and-proxy-seller-after-a-pause) recheck the account and saved entries before a retry from an encrypted file. After an update, [check the saved profiles and collection members](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/update-preflight.md#check-the-running-app-after-an-update) before removing your backup.

**Source checkout.** After an interruption, unlock the same encrypted file to [resume Decodo](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-adapters.md#recovering-a-decodo-refresh). For [Proxy-Seller](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-adapters.md#proxy-seller), review replaced logins and passwords before applying changes. A replacement can leave the total number of accounts unchanged. The [review](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-adapters.md#review-a-provider-list-before-applying-it) separates password changes, new addresses or logins, country labels and conflicts. To see which checks remain in an SSH batch, use [`--status NAME`](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/ssh-port.md#inspect-saved-progress-offline) with the original profiles.

**Source checkout.** On Linux, run [`vpn-policy linux-status --wait-recovered 90`](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-linux-status.md#wait-for-recovery-after-a-wi-fi-interruption) before reconnecting. The administrator must capture the firewall rules again after recovery. An earlier recovery cannot satisfy this wait.

**Source checkout.** To apply a [transferred DNS reference](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/dns-lab.md#apply-a-transferred-release), verify its publisher and digest. After an interrupted [LXC rollback](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/proxmox.md#если-обновление-прервалось), check the saved version before acting.

**Source checkout.** After an interrupted Webshare change, [check the saved addition](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-allowlist.md#recover-an-interrupted-home-addition) before sending anything else. The Desktop [proposal order](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-replacement.md#rank-webshare-proposals-in-desktop) reserves no replacements. For interrupted downloads, [resume with the same signed manifest](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/update-mirrors.md#resume-an-interrupted-fetch).

**Source checkout.** For managed installations, see [Kerberos for an approved Windows proxy](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/corporate-pac.md#windows-kerberos), [the macOS administrator command](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-macos-service.md#control-an-installed-job), [local Home Assistant packages](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/home-assistant.md#комплект-локального-приложения) and [offline release evidence](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/signing.md#repeat-the-check-offline).

**Source checkout.** After an interrupted [signed bundle download](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/asset-catalog.md#resume-an-interrupted-pair-download), retry with the same approval. For a [Proxmox deployment](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/proxmox.md#если-обновление-прервалось), inspect the pending version before choosing recovery or rollback.

**Source checkout.** For a connection problem, check the [approved network and exit](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/trusted-networks.md#choose-a-private-exit-for-each-trusted-network). Before switching on [DIRECT in a PAC file](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/corporate-pac.md#запуск-из-desktop), confirm each name. The destination can see your direct address.

**Source checkout.** Maintainers can [prepare a private Windows warning report](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/download-warnings.md#private-windows-alert-review-packet) and [check the WinGet installation result](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/package-managers.md#check-the-catalog-trees-from-actions). Neither action submits files to a vendor.

**Source checkout.** If several services fail together, [compare recent direct controls and recovery](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/target-health.md#check-for-a-shared-internet-connection-failure) before removing a proxy.

**Source checkout.** When Windows changes Wi-Fi networks, [review the current connection](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-wake.md#events-and-limits) before resuming the personal gateway. If the taskbar was restarted, use [tray recovery](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/platform-tray.md#windows-explorer-restarts).

**Source checkout.** For a managed corporate proxy, [compare and update an existing PAC](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/corporate-pac.md#personal-pac-update) with the personal port stopped. For the Mac service, [read local status](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-macos-status.md) as an ordinary user.

**Source checkout.** For measurements before and after a connection, [run your HTTPS observer](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-leaks.md#prepare-the-measurement-service). For an offline core check, use the [local Rust helper](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/vpn-helper.md#check-the-installed-core).

**Source checkout.** After a full Webshare sync, [review one suggested replacement](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/provider-replacement.md#find-a-single-webshare-change) and check it before acceptance. For SSH, [check HTTPS on the confirmed service](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/ssh-port.md#checking-https-with-my-proxies) through the running port.

**Source checkout.** Open [Recent errors](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/error-messages.md) to copy one translated report. In **Results**, [Explain check](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/check-explanation.md) uses saved evidence without repeating a request. Close the details with Esc to open another result. To verify a local desktop update before installation, use [update-preflight](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/update-preflight.md) with a trusted publisher key.

### Progress stalls when I measure speed

Leave the speed URL blank for the first pass. Measure only a small selection against a file you own. In a source checkout, cap both the bytes and total download time, for example `--speedtest-bytes 5000000 --speedtest-timeout 12`. The timer covers the entire download, including slow, continuous transfers. [Speed limits](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/speed-test.md) · [Issue 33](https://github.com/DavidVoitenko/proxy-workbench/issues/33)

### How do I change the terminal language?

Set `PROXY_WORKBENCH_LANG=en` or `PROXY_WORKBENCH_LANG=ru` before launch. In PowerShell use `$env:PROXY_WORKBENCH_LANG = 'en'`. In a POSIX shell use `export PROXY_WORKBENCH_LANG=en`. The desktop language is selected separately. [Issue 2](https://github.com/DavidVoitenko/proxy-workbench/issues/2)

### No fresh results appear

Review the original target, expected response, last check time and selected profile. If the target returns 429 or 503, respect the suggested delay. If only one login fails, check the account and expiration date in its private store. [Error messages](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/error-messages.md) · [Detailed guide](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/guide.md)
