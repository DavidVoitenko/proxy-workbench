# If your system warns about a download

The Windows and Mac builds of Proxy Workbench have no publisher signature yet, which is a paid proof of who the developer is. Your system may warn you even when the file is genuine. Compare the file first, then open it. You cannot manage the comparison? Ask someone who can, and do not open the file until then.

| What you see | What it means |
| --- | --- |
| **Windows:** “Windows protected your PC”, “Unknown publisher” | The usual warning about a file without a signature. Follow the three steps below. |
| **Mac:** “Not Opened”, “Apple could not verify … is free of malware that may harm your Mac”. On macOS 14 or earlier “cannot be opened because the developer cannot be verified” | Apple could not confirm the app is safe. Follow the three steps below only if you trust the source. |
| **Mac:** “App is damaged”, “Malware Blocked”, “contains malware”, “will damage your computer” | **Stop.** Do not open the file and do not turn your protection off. Go to [If something is wrong](#if-something-is-wrong). |
| **Your antivirus** names a virus or removes the file | **Stop.** Do the same as above. |

The Android file is signed with the project's own key, but the phone may still warn you that the app is not from the store. The [phone guide](../start/phone-android.md) says what to do there.

On a Mac you can [install with one command](../start/mac.md). The script checks the archive checksum before unpacking and tests startup before replacing your existing copy. If the app fails to start, read the message in Terminal. Stop if macOS reports damage or malware.

## Step 1. Download from the right page

Open the [download page](https://proxyworkbench.com/download.html) and click the file for your system. It comes from `github.com/DavidVoitenko/proxy-workbench`, as it should. Do not take the file from other sites or from chats.

The browser holds the file back and says that it is rarely downloaded or not verified? Open the list of downloads and choose “Keep” in the menu next to the file. The browser calls the file dangerous or a virus? Stop.

## Step 2. Compare the checksum

A checksum is a line of 64 letters and digits, like a fingerprint of the file. Your computer works it out, and you look for the same line on the release page.

1. On **Windows**, click Start, type `cmd` and press Enter. On a **Mac**, press Cmd and Space, type `Terminal` and press Enter.
2. Enter the command for your system and press Enter.

   On **Windows**, type `certutil.exe -hashfile` and a space. In File Explorer, hold Shift, right-click the installer or ZIP and choose **Copy as path**. Paste the path with its quotes into Command Prompt, add a space and type `SHA256`. Your path replaces `"FILE"` below. This also works if you saved the file in OneDrive.

   ```bat
   certutil.exe -hashfile "FILE" SHA256
   ```

   Mac:

   ```sh
   shasum -a 256 ~/Downloads/*workbench*
   ```

   The Mac may ask whether Terminal may look into the Downloads folder. Allow it. If the Mac does not let you paste the command, type it by hand.
3. Copy the 64 letters and digits. Windows shows them on the line below the file name. On a Mac they come before the name.
4. In the browser, open the [releases page](https://github.com/DavidVoitenko/proxy-workbench/releases) and find your version. If the list of files under it is shortened, open all of it.
5. Press Ctrl+F (Cmd+F on a Mac) and paste the line. Capital and small letters do not matter.

**The browser found it next to the name of your file?** The file is the same as on the page of the project, and nobody replaced it on the way. Go to step 3.

**Not found?** Do not open the file. Delete it and download it again. If the line is not found again, [tell us](#if-something-is-wrong).

A checksum does not say who made the file or whether it is safe. Here you trust the project and its page on GitHub.

You can also open a terminal in the folder with the file. Replace `FILE` with the exact file name and keep the quotes.

- PowerShell 7 · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`
- macOS Terminal · `shasum -a 256 'FILE'`
- Linux terminal · `sha256sum 'FILE'`

The same checksums are in the file `SHA256SUMS` on the release page. To open it, right-click it, choose “Open with” and then Notepad or TextEdit.

## Step 3. Open the file

**Windows**

For a ZIP, [extract the whole folder](../start/free-vpn-windows.md#how-to-run-the-zip-without-installing). For an installer, open the file ending in `setup.exe`.

1. If SmartScreen says “Windows protected your PC”, click **More info** and check the file name.
2. Choose **Run anyway** only if the checksum matches, you trust the source and the warning is about an unrecognised app or unknown publisher. If Windows names a threat, [stop here](#if-something-is-wrong).
3. Keep the suggested folder. Click **Next**, then **Install** and **Finish**. Since 4.8.0, Setup speaks the language of your Windows, and the buttons are named in it. Installation under your own account needs no administrator password. The app opens in your browser. You can find it again in the Start menu under Proxy Workbench.

There is no such button, and Windows mentions Smart App Control? This protection does not let programs without a signature in. Do not turn it off for us. Use another computer or an [Android phone](../start/phone-android.md).

**Mac**

1. Open the verified DMG, drag Proxy Workbench into Applications and eject the disk.
2. Open the copy in Applications. Apple cannot verify it? The following steps apply only to this warning. They depend on your macOS: its number is in the Apple menu → **About This Mac**.

   | macOS | What to do |
   | --- | --- |
   | 15 or later | Click **Done**, not **Move to Trash**. Open the Apple menu → **System Settings** → **Privacy & Security** and scroll down to “Security”. Next to the message about Proxy Workbench, click **Open Anyway** and confirm. This button stays there for about an hour after the warning. |
   | 11 to 14 | Click **Cancel**, not **Move to Trash**. In the Finder open **Applications**, hold Control and click Proxy Workbench, choose **Open**, then click **Open** in the window. A double click has no such button, and neither has Launchpad. |

3. The Mac may ask for the password of your computer. The system itself asks, to make sure that it is you. The app does not see the password. If a site or a person asks for it, do not give it.

You do this once for each version that you download. If the **Open Anyway** button is missing, try opening the verified copy again. On macOS 13 and 14 it is in the same place, on macOS 11 and 12 under **System Preferences → Security & Privacy → General**. An organization may restrict apps on a managed Mac. Leave security on. Once the app opens, you will see its page in your browser. [Apple describes the same steps](https://support.apple.com/guide/mac-help/open-a-mac-app-from-an-unknown-developer-mh40616/mac).

**Linux**

1. Allow the downloaded AppImage to run: in the properties of the file, or in a terminal with `chmod u+x 'FILE'`.
2. Open the file. The app opens as a page in your browser.

## If something is wrong

- **The antivirus found a threat.** Write down its name, the filename and the version. The alert alone does not prove that the file has a virus, and it does not prove the opposite. Do not add an exception for the file. Post these details in the [project discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions) without personal data or keys. You need a free GitHub account. You do not need to attach the file.
- **The checksum differed twice in a row.** Do not open the file. Post in the same place and say where you downloaded it.
- **Somebody sent you the file or brought it on a USB stick.** Still take the checksum from the releases page, not from that person. GitHub does not open for you? Then take the file only from someone you know in person, and ask them to compare the checksum first.
- **There is no `SHA256SUMS` on the page.** Older releases keep the checksum next to the file: the same name with `.sha256` at the end, and for a Mac `SHA256SUMS-macos-arm64` or `SHA256SUMS-macos-x86_64`. None of these either? Take a newer release.
- **It is a work computer.** Ask the person who is responsible for it.

## The antivirus removes only the network component

The Windows, Mac and Linux downloads hold a separate program of other authors: [Mihomo](../development/vpn-distribution.md#inside-the-desktop-downloads). The app starts it to connect you. Attackers use programs of this kind too, so some antivirus products take every one of them away. The app itself stays and offers to install the component again.

1. Open the log of your antivirus and look at the file name. On Windows it is **Windows Security → Virus & threat protection → Protection history**.
2. The name usually starts with `mihomo-`. The archive sits beside the app and the program goes in `vpn-core` inside your data folder. The name alone cannot identify a file. If your antivirus names a threat, leave the file in quarantine and [report the warning](#if-something-is-wrong).
3. On Windows, `mihomo-SOURCE.txt` beside the app lists the source and the archive checksum. If the component is missing and you have resolved the warning, press **Connect**. The app checks the bundled archive first and can download a new copy if needed. It verifies the checksum before installation. Keep antivirus protection on.

You would rather not allow it? Proxy lists, checks and the rest work without it. Connecting with a key and the free VPN do not.

## If you want to check more

The 4.7.0, 4.6.1, 4.6.0, 4.5.0, 4.4.0, 4.3.1, 4.3.0, 4.2.0, 4.1.1, 4.1.0, 4.0.0, 3.3.3, 3.3.2, 3.3.1, 3.3.0, 3.2.0 and 3.1.0 installers have no publisher signature. For 3.2.0 there is a [separate list covering all 12 files](../checksums-v3.2.0.txt), including `SHA256SUMS`, and a [verification command](../development/signing.md#release-320) that works offline. For signed files, check the publisher in the digital signature details. If the release provides a build attestation, [verify the build origin](../development/signing.md#verify-the-build-origin) against the expected repository and commit.

## Microsoft Defender looks at every release

Since 4.8.0, a release becomes the newest one only after Microsoft Defender with that day's data has looked at every file of it: for Windows, Mac, Linux and Android. First it has to find a harmless test text, so a scanner that is switched off cannot pass for a clean result. A finding stops the release and names the file. The [download page](https://proxyworkbench.com/download.html#check) shows the date and the version of the data. This is the answer of one scanner on one day. Another antivirus can still warn you, and a clean result does not replace the checksum.

## Check a release through GitHub

Releases 3.1.0 and 3.2.0 lack a full set of attestations. For releases with attestations and a common `SHA256SUMS`, download that file alongside the asset. Use a separately trusted installation of Proxy Workbench with `verify-release` and an authenticated GitHub CLI (`gh`). Replace `vVERSION` with the exact tag and `FILE` with your download path. For a full check, use a dedicated directory `DIR` with every attachment, including manifests and checksum lists. Exclude the two automatic GitHub “Source code” links.

```sh
proxy-workbench verify-release vVERSION FILE
proxy-workbench verify-release vVERSION --all DIR
```

The command uses `gh` to look up tag and asset metadata and attestations by digest. File contents stay local. Add `--commit` followed by all 40 characters of an independently reviewed commit to pin it. Success confirms the checked bytes came from the project's release workflow. [Check the publisher signature separately](../development/signing.md). Stop on any failure, including a possible manual re-upload. Release 3.1.0 has no such proof.

## Offline SHA-256 check

For 3.1.0 use the [complete list](../checksums-v3.1.0.txt) and follow the [single file or complete folder instructions](../development/signing.md#release-310). The list was compiled after the release. It does not provide a publisher signature or a build attestation.

For an automated comparison, use a separately trusted project checkout and Python 3.11 or newer. Run the commands from the project root and replace the example filenames containing `VERSION` with the actual names.

For a single download, place its matching `.sha256` file next to it. Alternatively, supply the common `SHA256SUMS` or the matching macOS architecture's checksum list as the second argument.

```sh
python packaging/check_download.py proxy-workbench-VERSION-windows-x64-setup.exe
python packaging/check_download.py proxy-workbench-VERSION-macos-arm64.dmg SHA256SUMS-macos-arm64 --json
```

The checker reads local files without running the download or sending data. It requires one exact, case-sensitive filename match. Exit code 0 means the checksum matched, 1 means a mismatch or incomplete check, and 2 means invalid command syntax.

**A matching SHA-256 does not prove safety or authorship.** An attacker who replaced both the file and the checksum could produce a match. The result is never clearance to run the file.

## JSON and checksum format

`--json` returns `ok`, `code`, `message`, `expected_sha256`, `actual_sha256`, `publisher_verified` and `malware_scan_performed`. Both verification flags remain false. Use the stable `code` field for automation. The message follows the terminal language.

The list must be UTF-8, at most 1 MiB, with one 64-digit hexadecimal SHA-256 per line followed by two spaces or a space and `*`, then the bare filename. Paths, duplicate names, malformed lines and unnamed digests are rejected. Only the download explicitly selected on the command line is hashed.

## Review existing reports before a release

Use the offline command below with one to 32 packages.
```sh
python packaging/review_release_reports.py --reports ./reports ./dist/proxy-workbench-cli.exe
```
 Store trusted, unmodified [file report responses](https://docs.virustotal.com/reference/file-info) as `<lowercase-sha256>.json` in the reports directory. The tool hashes each package locally, checks the file identifier, digest, size, [analysis time and counts](https://docs.virustotal.com/reference/files), and checks for changes before returning. It cannot authenticate a local JSON file. Obtain it from a trusted source.

Exit 0 means no alerts in the matching reports from the last seven days. It does not certify safety. Exit 1 requires human review of alerts, missing reports, stale analysis or inconclusive results. Exit 2 indicates invalid data, missing credentials or transport failure. Keep the release on hold and investigate any alert before contacting an antivirus vendor.

To query existing reports, replace `--reports ./reports` with `--lookup-hashes` and provide `PWB_VT_API_KEY` through a secret manager. Check the [API terms and limits](https://docs.virustotal.com/reference/public-vs-premium-api) for your use first. The tool sends only a digest and authentication header to VirusTotal. A lookup reveals the caller's IP and interest in the file. The tool never uploads samples, requests rescans or contacts vendors.

GitHub Actions review is off by default. To enable it, set the repository variable `PWB_VT_REVIEW=enabled` and secret `PWB_VT_API_KEY`. Only the lookup steps receive the key. Each build checks its packages. New binaries often have no report yet. Any missing, stale, flagged, inconclusive or invalid report blocks **all** attachments from this run. Missing credentials and lookup failures also stop publication.

After the source archive, wheel, Windows builds and both macOS architectures pass, one job checks the exact inventory, compares package names and SHA-256 digests with the accepted sets and verifies every attachment's attestation against the source commit. The five staging sets are GitHub Actions artifacts with normal repository access rules and one-day retention. Rerun the whole workflow if they are unavailable. After attachment, a separate job checks the published files and adds the common `SHA256SUMS`. A failure during upload can still leave a partial release. Previously published files are never recalled.

With review disabled the builds still attach their files directly. In both modes the common checksum job, container publication and any eligible PyPI publication wait for all package jobs to succeed.

### Private Windows alert review packet

For release maintainers. Save full VirusTotal v3 file reports with `last_analysis_results`. Use a private local folder called `private` outside release and synced folders. On Windows check who can access that folder. Replace `vVERSION` with the release tag and `COMMIT` with the full source commit (40 lowercase hexadecimal digits). Check both independently. Supply the exact package name.

```sh
python packaging/review_release_reports.py --reports ./reports --review-packet ./private/review.json --tag vVERSION --commit COMMIT --checksums ./dist/SHA256SUMS ./dist/proxy-workbench-VERSION-windows-x64-setup.exe
```

You can list several Windows x64 files, including the CLI, GUI, installer, portable ZIP and embedded ZIP. Before the common index is available, omit `--checksums ./dist/SHA256SUMS` to use each file's adjacent `.sha256`. The command matches names and SHA-256 against those checksums. The tag, commit and links describe the declared origin. Publication, attestations and signatures remain unverified. [Check origin separately](#check-a-release-through-github).

- With any `suspicious` or `malicious` alerts the command creates a new JSON file covering only flagged packages, prints `packet_written: true` and exits **1**. Keep the release on hold. The `stale` flag marks analysis older than seven days.
- Without alerts no packet is written. Check the exit code and each file's status, including `no_report`. Checksum errors, incomplete engine results or attempts to overwrite a packet exit **2**.
- The packet lists release filenames, sizes, digests, analysis timestamps, counts, recognized engines and categories. A `null` engine or link means the name is unrecognized or the channel is unavailable. Consult the original report and [VirusTotal guidance](https://docs.virustotal.com/docs/false-positive). Samples, local paths, keys and free text from reports are excluded. Packets require offline mode (`--reports`).

Investigate with your security team. Only after review and owner approval, choose the channel for the detecting vendor. [Microsoft's software developer form](https://www.microsoft.com/en-us/wdsi/filesubmission), [Avast](https://www.avast.com/report-false-positive), [AVG](https://www.avg.com/en-ww/report-false-positive) and [ESET guidance](https://support.eset.com/en/kb141-submit-a-virus-website-or-potential-false-positive-sample-to-the-eset-lab) have their own requirements. Keep this packet private. The command sends nothing.

### Vendor draft and follow-up

Select one Windows x64 file and exactly one detecting engine, spelled `Microsoft`, `Avast`, `AVG` or `ESET-NOD32`. Keep the full original trusted report as `./reports/<sha256>.json`. The combined private packet cannot substitute for it. The engine must have reported `suspicious` or `malicious` within the past seven days. Substitute the tag, commit and filename as in the [private packet instructions](#private-windows-alert-review-packet).

```sh
python packaging/review_release_reports.py --reports ./reports --vendor Microsoft --vendor-draft ./private/request.txt --tag vVERSION --commit COMMIT --checksums ./dist/SHA256SUMS ./dist/proxy-workbench-VERSION-windows-x64-setup.exe
```

When `draft_written` is true, preserve both the new TXT and the original JSON unchanged. The private header lists the vendor channel and the local report's SHA-256. The English request for manual review begins after `----- Request text -----`. It includes the version, filename, size, file SHA-256, expected contents from the build recipe, category, UTC analysis time and links to the declared release and commit. The tool never unpacks or runs the file. Check origin and contents separately. Only after investigation and owner approval, use the reviewed request text for any contact. Leave out the private packet, TXT file, original report and sample.

Before contact, check the draft with the following command omitting `--follow-up-reports ./later`. To compare after investigation, save a later full report for the same SHA-256 in `./later` and run the complete command.

```sh
python packaging/review_release_reports.py --reports ./reports --vendor Microsoft --check-draft ./private/request.txt --follow-up-reports ./later --tag vVERSION --commit COMMIT --checksums ./dist/SHA256SUMS ./dist/proxy-workbench-VERSION-windows-x64-setup.exe
```

- Exit **1** keeps the release on hold even when creation or comparison succeeds. `draft_matched: true` means the regenerated draft matches byte for byte. The original report may have aged beyond seven days when checking an existing draft.
- In `follow_up.status`, `alert_persists` means another detection. `vendor_no_alert` means `undetected` or `harmless` **for that engine only**. Check the overall `follow_up.counts` for other alerts.
- `no_report`, `stale_report`, `engine_missing` and `inconclusive` indicate a missing follow-up report, analysis older than seven days, a missing engine or no conclusive result respectively. Exit **2** indicates an error such as an edited draft, a checksum mismatch or a follow-up analysis timestamp no later than the original.
- Both actions are offline. A match cannot establish report authenticity, a vendor decision or file safety. The tool makes no requests, initiates no scans and sends nothing.

### Whole-release follow-up after vendor replies

Collect all 22 build attachments in a dedicated `dist` folder. Include the 10 packages (source archive, wheel, four Windows x64 builds, ZIP and DMG for each macOS architecture), manifests and checksum lists. The tool checks the common `SHA256SUMS` automatically when present. You may also include the Windows x64 embedded ZIP with its `.sha256`. Keep release notes, the update catalog and unrelated files outside this folder.

Use the command below with the tag and full commit hash.
```sh
python packaging/review_release_reports.py --reports ./reports --follow-up-reports ./later --follow-up-packet ./private/follow-up.json --tag vVERSION --commit COMMIT ./dist
```
 Prepare a separate private folder for the new file. For each package, place trusted full VirusTotal v3 JSON responses with engine results in `reports` and later responses in `later`, both named `<lowercase-sha256>.json`. Vendor emails, drafts and summaries cannot substitute for those reports.

Exit **1** with `packet_written: true` means the new private packet is ready. Keep the release on hold. The packet records attachment and report SHA-256 values. For each package inspect `original`, `follow_up`, analysis age and `alerts`. A `null` engine name means you need to consult the source report.

- `unresolved` counts outstanding alerts, including repeat detections (`alert_persists`) and new detections (`new_alert`, also counted in `new_alerts`).
- `no_baseline` identifies a detection without an original report. Check missing or outdated evidence for `no_report`, `engine_missing`, `inconclusive` or `stale: true` (analysis older than seven days). Zero alert counts can still accompany incomplete evidence.
- `vendor_no_alert` means that engine returned `harmless` or `undetected` in a fresh follow-up. It cannot confirm a vendor decision or file safety.

Exit **2** indicates an error such as incomplete release contents, a checksum mismatch, inconsistent results, a follow-up analysis no later than the original or an existing output file. The command makes no requests, initiates no scans and sends nothing. Verify report authenticity, build origin and signatures separately.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
