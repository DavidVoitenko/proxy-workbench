# Fetch a signed Desktop update from public mirrors

[Installed Desktop](#download-in-desktop) and
[`update-preflight --fetch-version`](#fetch-and-check-a-release) can download
a signed `updates.json` and this computer’s installer from your own public
HTTPS servers, GCS buckets, S3 buckets or
[a pinned GitHub tree through jsDelivr](#use-a-pinned-github-tree-through-jsdelivr).
Both support macOS ARM64 and x86_64 DMGs and Windows x64 setup EXEs.
The download never opens the installer, inspects the live database or starts
an installation. After checking the report, you can
[stage the saved release for Desktop](#stage-the-release-for-desktop) offline.
The regular [local preview](../development/update-preflight.md) and recovery commands stay offline.

To prepare the host installer with Mihomo and signed data, use the
[combined preparation command](../development/asset-catalog.md#prepare-desktop-mihomo-and-data-in-one-run).
The Desktop publisher, cache and installation checks remain separate.

## Build with separate asset and Desktop keys

A distributor who controls both signing processes can ship a private
wheel with two independently authenticated Ed25519 public keys. The
ordinary source checkout and ordinary wheels have no embedded keys.
Follow the [asset wheel prerequisites](../development/asset-catalog.md#build-a-wheel-with-a-trusted-asset-publisher).
Use two different public keys and obtain both expected SHA-256 values
through a trusted channel. Each digest covers the 32 decoded bytes,
excluding any text encoding or newline. Never supply a private seed.

```sh
python packaging/build_asset_wheel.py \
  --public-key-file ./assets.pub --publisher-sha256 "${ASSET_SHA256:?}" \
  --desktop-key-file ./desktop.pub --desktop-key-sha256 "${DESKTOP_SHA256:?}" \
  --out-dir ./dist-private
```

Keep this wheel separate from other builds with the same filename,
check its `wheel_sha256` independently and install it before use.
Only a build with the Desktop key can omit `update-publisher.pub` and
`--publisher-key` in the instructions below. The asset key by itself
does not enable this. If a local key or explicit argument is present,
it must match its own embedded key. An invalid or conflicting key
blocks the operation. After changing a local key file, start a new review.

You still supply approved mirror plans and catalog digests. For an offline
review of both plans, use `proxy-workbench asset-catalog prepare --data
./data --desktop --data-set` on a supported Desktop host. Compare
`plan.desktop.key_id` and `plan.assets.publisher` with your two fingerprints.
No download starts from this command. Platform signing checks, backups,
version history and explicit approval to launch an installer still apply.

A new trusted build is required to rotate an embedded key. Keep the
previous trusted program for recovery points signed under the old key.
No secret material, default mirror or permission to update is added.

**After 3.2.0, from source.** For a native distribution,
[stage the Desktop sources and check both publishers](../development/asset-catalog.md#verify-the-publishers-in-a-desktop-build).
Run `asset-catalog publishers` on the packaged executable before distribution.
A fingerprint obtained from an unverified program cannot establish its origin.

## Download in Desktop

Use the installed, non-portable app. On Windows this requires a build with
Python 3.13 or later. Obtain the exact version, the SHA-256 of the original
`updates.json`, the publisher’s public key and the approved server addresses
through an independent trusted channel. Workbench supplies no hosted mirrors.

1. Save the [publisher key](../development/update-preflight.md#signed-catalog-notifications)
   in `DATA/update-publisher.pub`. Save `DATA/update-mirrors.json` beside it
   as UTF-8. Replace all example values below. Use the three fields shown
   and one to five distinct [public mirrors](#mirror-layout-and-transport)
   in priority order. Include the full HTTPS base path for your own server.
   Commands, keys, credentials and extra fields in the JSON file are rejected.
   Use regular local files without links. On POSIX, your account must own
   both files and the data folder. Only the owner may have write access.

   ```json
   {
     "version": "2.3.4",
     "catalog_sha256": "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
     "mirrors": ["https://downloads.example.org/releases", "s3:your-backup-bucket"]
   }
   ```

2. Open **How it works → Version notifications → Signed desktop catalog**.
   Turn off daily GitHub **catalog** checks. Choose **Review mirror download**.
   This reads the saved settings offline. Compare the version, installer name,
   catalog SHA-256, Ed25519 key ID and mirror order against your own records.
   The key ID is the SHA-256 of the raw public key.
3. Choose **Download or resume from mirrors** and confirm. Cancel sends no
   request. Approval covers one attempt with the reviewed values and expires
   after 24 hours. Desktop rechecks those values before each request. The
   providers see your IP address and the requested object paths. A failed
   connection or overloaded mirror can trigger a retry on the next mirror.
4. Desktop checks the release and the saved copy in
   `~/.proxy-workbench-desktop-updates`. On success, continue at
   [step 2 of the cache check](#check-the-cache-in-desktop).
   Copying, native signature verification and installation require separate
   actions. Mirror downloads leave the daily GitHub preferences unchanged.

If you already fetched this release, use **Check mirror cache** directly.
A saved mirror list alone never starts a download.

## Fetch and check a release

Obtain these values through a trusted channel independent of the mirrors.

- `VERSION` is the exact stable version, with three numeric parts and no leading `v`.
- `PUBLIC_KEY_HEX` is the publisher's Ed25519 **public** key, in 64 hexadecimal digits.
  Never enter a private signing seed.
- `CATALOG_SHA256` is the SHA-256 of the complete original `updates.json`
  file in 64 lowercase hexadecimal digits, including any final newline.
  A checksum of the installer or of a data catalog cannot be used here.

Choose a dedicated private cache outside the application and data directories.
For the [Desktop controls](#check-the-cache-in-desktop), use exactly the
home folder path shown below. In PowerShell, the same path is
`"$HOME/.proxy-workbench-desktop-updates"`. Other private caches work with
[CLI staging](#stage-the-release-for-desktop).
Replace the example sources with one to five approved, distinct public mirrors
in priority order. Workbench supplies no hosted mirrors. A normal release may
have no signed catalog.

```sh
proxy-workbench update-preflight \
  --fetch-version "${VERSION:?stable version required}" \
  --publisher-key "${PUBLIC_KEY_HEX:?trusted public key required}" \
  --confirm-sha256 "${CATALOG_SHA256:?catalog digest required}" \
  --cache "$HOME/.proxy-workbench-desktop-updates" \
  --mirror https://downloads.example.org/releases --mirror s3:your-backup-bucket
```

On success the JSON report has `ok: true`, `code: "update_fetched"` and
`applied: false`. Check `version`, `key_id` (the SHA-256 of the raw public key),
`catalog_sha256`, `artifact`, `size` and the installer's `sha256`. Both files
appear together in `vVERSION/` inside the cache in one exclusive rename.
In the Desktop cache only, the same operation also saves the independently
supplied catalog digest as `updates.json.sha256`. Keep your separate record
of this value and the fetch report for comparison.
The command never overwrites a release.

The client checks the catalog hash, the Ed25519 signatures of the catalog
and **every** pointer, the requested version, the selected target and this build's
supported data schema before requesting the installer. It checks the signed
size, SHA-256 and basic PE or UDIF header on disk before publishing. The signed
GitHub URLs must match the official release names. The client never follows them.

### Fetch for another computer

To prepare an offline transfer, including from Linux, use the same command
with `--fetch-target macos-arm64`, `--fetch-target macos-x86_64` or
`--fetch-target windows-x64`. Replace the cache argument with a separate
private directory for that platform, for example `--cache "$HOME/pwb-win-x64"`
for Windows. The Desktop cache is reserved for automatic host selection.
The publisher's public key and original catalog digest remain mandatory.

Transfer the verified `vVERSION/` folder to a separate private cache on
the target computer. [Stage it there](#stage-the-release-for-desktop) with
the independent catalog digest and locally pinned publisher key. Staging
and preview always detect the actual host and reject `--fetch-target`.
The explicit selection only downloads files. It grants no permission to
open a package.

### Fetch for several computers in one pass

**After 3.2.0, from source.** If the same signed release is needed on
two or three platforms, request the complete set in one command. Use a
dedicated private cache outside the Desktop cache. Obtain the public
key and catalog SHA-256 independently as [above](#fetch-and-check-a-release).
Remove the line for any platform you do not need.

```sh
proxy-workbench update-preflight \
  --fetch-version "$VERSION" --publisher-key "$PUBLIC_KEY_HEX" \
  --confirm-sha256 "$CATALOG_SHA256" --cache "$HOME/pwb-mixed-cache" \
  --mirror https://downloads.example.org/releases \
  --fetch-target macos-arm64 \
  --fetch-target macos-x86_64 \
  --fetch-target windows-x64
```

Workbench authenticates one catalog, checks all requested entries and
their schema compatibility, then retrieves the packages in the specified
order. It verifies all files again before making one `vVERSION` directory
available. A missing target prevents every installer request. A failed
verification leaves the version directory unpublished. Repeated platform
names are invalid. Include every target on the first fetch because a
verified version cannot be extended in place.

On success look for `updates_fetched`, `artifacts` in request order and
`total_size` in bytes. Allow free space for twice that package total.
All transfers share a 120-second network deadline. If interrupted, repeat
the same command. Workbench fetches and verifies the catalog again and
rechecks the complete local copies against it. Only incomplete or missing
packages need another download. Keep `.part` and `.resume` files private.
A single target retains the `update_fetched` response with `artifact`,
`size` and `sha256`.

For each recipient, copy the version folder or just `updates.json` and the
matching installer inside that folder to a separate private cache.
[Stage the release](#stage-the-release-for-desktop) on that computer.
The stage operation chooses the local platform and handles only its
installer. The signature of the publisher's catalog and the platform's
own signature and launch checks are separate. Fetching installs nothing.

## Resume an interrupted fetch

If the installer transfer breaks, Workbench asks the next approved mirror
for the remaining bytes automatically. If all mirrors fail, repeat
**Review mirror download** and **Download or resume from mirrors** in Desktop
or repeat the same fetch command. Keep the same target, cache, publisher, version and
catalog digest. Each attempt downloads and authenticates the catalog again.
The previous release stays available throughout.

If you cancel [combined preparation](../development/asset-catalog.md#prepare-updates-in-desktop)
before switching mirrors, Workbench can keep both partially downloaded
files in their separate caches. To use another server, edit the relevant
mirror plan, review the new order and confirm again. The installer cache
still requires the exact Desktop catalog, host package and publisher. A
different mirror receives no ETag from the previous server. The combined
download confirmation grants no permission to stage or open an installer.

Workbench keeps interrupted installer bytes in a private `.pwb-*.part`
file at the cache root. Only the matching catalog, target and signed package
digest can select that file. A different catalog starts a fresh transfer.

A matching private `.resume` file records the saved byte count, SHA-256 of
those bytes, a fingerprint of the source and object path, and any usable
ETag. After authenticating the catalog again, Workbench checks the record
and saved bytes before requesting the installer. A mismatch stops the
fetch with `artifact_mismatch`. Confirm the release details before retrying.
Older clients or an abrupt shutdown may leave a `.part` file alone.
Workbench can resume it without a validator or check a complete file
locally. The signed size and SHA-256 still have to match.

Allow room for two copies of the installer during verification. Never run or
stage a partial file. To abandon a download, remove the matching `.part`
and `.resume` files only when no fetch is running. Leave the version folders
and lock file intact.

Before publication, Workbench verifies the assembled file against the signed
size and SHA-256, checks its container and authenticates the catalog and its
Ed25519 signatures again. If a check fails, keep the previous version and
confirm your release details independently. Desktop's native signature check
remains a separate step.

## Check the cache in Desktop

The installed, non-portable macOS and Windows apps can stage the release
without a second command. On Windows, both the CLI and Desktop must be
built with Python 3.13 or later for private directory creation. If an older
Desktop reports `private_storage_unavailable`, use a supported CLI to stage
the files with Desktop closed. Fetch under the same user account.
Save the independently verified public key as
[`DATA/update-publisher.pub`](../development/update-preflight.md#signed-catalog-notifications).
Use the same data folder for both launches. Keep other database writers stopped.

1. Open **How it works → Version notifications → Signed desktop catalog**.
   Turn off daily GitHub **catalog** checks before using the local source.
   Choose **Check mirror cache**. This checks only the highest release in
   `~/.proxy-workbench-desktop-updates`. It checks the saved digest, the
   publisher’s signatures, this computer’s target and the local package bytes.
   The running database is not inspected. No network request or installation
   starts. A conflicting catalog or package in `DATA/updates/` blocks copying.
2. Compare the version, platform, filename, size, Ed25519 key ID and both
   SHA-256 digests with your independent records and any CLI fetch report.
   Stop on any difference. Choose **Quit and copy for verification** and
   confirm only when ready to disconnect clients and stop jobs. Cancel keeps
   Desktop running. Approval applies to this check only and expires in 24 hours.
3. Wait for the result dialog. After normal shutdown the app runs the same
   offline checks and copy as [CLI staging](#stage-the-release-for-desktop).
   A busy, missing or incompatible database blocks the copy. A changed package
   or different catalog cannot replace the approved release. If the check
   fails or no result appears, keep the installer closed and use the CLI
   staging command below with the original digest to diagnose or retry.
4. After `update_staged`, reopen Desktop yourself. Choose **Check catalog**,
   compare the release again and choose **Verify local package**. Confirm the
   native signature check separately. On macOS you can then
   [check GitHub once](#check-github-once-on-macos) without enabling daily
   GitHub checks. A cache check grants no permission to install or open the package.

For a cache from an older CLI without the saved digest, use the next command
with your independent record. Never derive a replacement digest from a
download you are trying to authenticate.

## Stage the release for Desktop

Use this step to continue in Desktop without downloading or copying the package
again by hand. Keep the same cache, version and independently obtained catalog
digest. Save the independently authenticated publisher key in
`DATA/update-publisher.pub` as described in
[Signed catalog notifications](../development/update-preflight.md#signed-catalog-notifications).
Quit Desktop and all writers. Replace the sample path with the existing data
folder containing your database. The cache and data folder must be separate.
If you require GitHub Actions attestations, use the
[offline proof command](#require-offline-build-origin-before-staging) below
for every staging attempt. The standard command and the Desktop cache button
skip that check.

```sh
proxy-workbench update-preflight \
  --stage-version "${VERSION:?stable version required}" \
  --confirm-sha256 "${CATALOG_SHA256:?catalog digest required}" \
  --cache "$HOME/.proxy-workbench-desktop-updates" --data /local/offline-data
```

This command authorizes copying only. It runs the signed catalog preview again
using the local public key and stopped database. An optional `--publisher-key`
must match that file. Only the highest cached version above this build is
eligible. A higher version recorded by Desktop's GitHub checks also blocks
staging. The command checks the host package and publishes a separate copy in
`DATA/updates/`, followed by the pinned `updates.json`. Allow space for the
installer on a local volume that supports hard links. On POSIX, use mode 0700
for `updates/` and 0600 for any existing package or catalog. The command leaves
your settings, key, database and network preferences unchanged.

Look for `update_staged`, `next_action` set to `verify_local_package` and
`applied` set to `false`. Start the installed Desktop app with the same data
folder. In **How it works → Version notifications → Signed desktop catalog**,
choose **Check catalog** and compare the version, filename, size, SHA-256 and
key ID with the report. Choose **Verify local package** and confirm the native
signature check. Staging creates no backup and grants no permission to run
the installer.

- On macOS, [Back up and open DMG](../development/update-preflight.md#open-a-dmg-from-macos-desktop)
  requires the signed app and a matching live GitHub check in this session.
  Use [Check GitHub once](#check-github-once-on-macos) with the Desktop
  cache or enable [daily GitHub checks](../development/update-preflight.md#daily-github-checks)
  separately. A local catalog alone allows verification only.
- On Windows, [Prepare Windows update](../development/update-preflight.md#open-setup-from-windows-desktop)
  requires a signed app and setup with matching certificates. Unsigned releases
  cannot proceed.

If staging stopped after publishing the package, keep Desktop closed, make
sure the earlier process exited and repeat the **same staging command**.
It rechecks both sources and any existing destination files, adds missing files
and never overwrites a different copy. If the destination already contains an
older catalog, check it and keep it separately before retrying. Never open
temporary files or continue with a failed check.

### Require offline build origin before staging

**After 3.2.0, from source.** Add `--proof` to require the
[single-file offline check](../development/signing.md#repeat-the-check-offline) before
copying the installer. You need a trusted `gh` on PATH, the complete proof
created by `verify-release save` for the release tag and the original common
`SHA256SUMS`. Releases 3.2.0 and 3.1.0 lack the required attestations.

Keep the evidence outside the cache in regular local files without links.
The proof contains the trust roots. Obtain its SHA-256 and the reviewed
40-digit hexadecimal commit independently of those files. Keep the separate
catalog digest and publisher key required for [staging](#stage-the-release-for-desktop).
With Desktop and all writers stopped, run

```sh
proxy-workbench update-preflight \
  --stage-version "${VERSION:?stable version required}" \
  --confirm-sha256 "${CATALOG_SHA256:?catalog digest required}" \
  --cache "$HOME/.proxy-workbench-desktop-updates" --data /local/offline-data \
  --proof ./evidence/proof.json --proof-sha256 "${PROOF_SHA256:?proof digest required}" \
  --commit "${COMMIT:?reviewed commit required}" --checksums ./evidence/SHA256SUMS
```

The CLI selects the host installer from the signed catalog and derives the
tag by adding `v` to the version. It checks the complete proof inventory,
matches the installer bytes to both records and asks `gh` to verify the
saved attestations for the installer and the list under the project's
release workflow, tag and commit. Omit `--checksums` only if `SHA256SUMS`
is beside the cached installer. An explicit path takes precedence.

Require exit 0, `update_staged` and `origin_verified: true`. Compare
`origin.tag`, `origin.commit`, `origin.proof_sha256` and `origin.verified_files`
against your records. The check runs again on retries. It does not download,
extract or run anything from the release. It cannot detect later changes on
GitHub. Continue with the separate Desktop checks above, including Windows
Authenticode or macOS signing and notarization.

If `gh` is missing, either attestation fails, or an input changes, stop and
keep the package closed. Check the original evidence and retry with the
same options. Never drop `--proof` to work around a refusal.

## Check GitHub once on macOS

Keep the private Desktop cache and the staged files in place. In the signed,
installed Mac app, leave daily GitHub catalog checks off. After **Check catalog**
and **Verify local package**, compare the release details and confirm
**Verify macOS signature**. Apple may be contacted for this check.

1. If the staged catalog matches the saved SHA-256 for the highest release
   in the Desktop cache and the GitHub check is due, a separate macOS prompt
   shows the version and catalog SHA-256. Compare them with your independent
   record. **Cancel** keeps the DMG closed and sends nothing to GitHub.
2. **Check GitHub once** requests only the latest release metadata from the
   GitHub API. GitHub sees the requesting IP and the public repository request.
   Desktop checks the release tag, uploader, checksum index, catalog digest
   and every signed package digest against the publication. It reuses the
   local catalog and DMG. It does not download either file again or change
   your daily preferences.
3. On a match, choose [Back up and open DMG](../development/update-preflight.md#open-a-dmg-from-macos-desktop).
   Keep the previous app and save the recovery details. Desktop rechecks
   the pinned local release after shutdown and requires separate confirmation
   before opening the image. Verify and copy the app manually. Launch it
   with the same data folder and [check the running version and publisher](../development/update-preflight.md#check-the-running-app-after-an-update).
   If installation failed, keep the backup and follow the
   [recovery plan](../development/update-preflight.md#recovery-plan).

The one-time and daily GitHub catalog checks share one attempt per 24 hours,
including failed attempts. Restarting Desktop, changing the catalog source
or waiting 24 hours ends the permission to proceed. Rechecking the signature
cannot extend it. If the prompt is missing, check the cache location,
saved digest and last GitHub attempt. For a mismatch or an unpublished
catalog, leave the image closed and consult the publisher.

## Preview for a manual installation

**Before any manual installation**, complete [the separate release and platform checks](../development/signing.md). Mirror fetch does not check GitHub attestations,
Authenticode or Apple notarization. For [origin verification](../development/signing.md#verify-the-build-origin),
obtain the matching release's `SHA256SUMS` separately. Use
`proxy-workbench verify-release vVERSION FILE` with that list beside the
installer and its original filename intact. Desktop's [GitHub download and verification workflow](../development/update-preflight.md#signed-catalog-notifications) is unchanged.
Stop Desktop and all database writers, then preview the two saved files against
the stopped data directory. Replace the sample data path with your own.

```sh
release="$HOME/.proxy-workbench-desktop-updates/v${VERSION:?stable version required}"
proxy-workbench update-preflight \
  --catalog "$release/updates.json" --release-dir "$release" \
  --publisher-key "${PUBLIC_KEY_HEX:?trusted public key required}" \
  --data /local/offline-data
```

Check for `preview_only` and [create and verify a recovery point](../development/update-preflight.md#recovery-plan).
Keep the installer closed if any check fails.

## Cache and troubleshooting

Keep the same cache for this publisher. Its parent must exist. On POSIX use
an owner-only cache with mode 0700. On Windows use a private location and
Python 3.13 or later. Existing Windows ACLs are not audited. Avoid links and
concurrent writers. A new, deleted or restored cache can lose the local
version history. The command cannot discover the latest published version.

| Refusal | What to check |
| --- | --- |
| `mirror_plan_required`, `invalid_mirror_plan`, `invalid_digest` | Check the data folder and the three fields in `update-mirrors.json`. Use the original catalog’s SHA-256 in 64 lowercase hexadecimal digits. |
| `newer_stable_version_required`, `version_not_newer` | Fetch requires a release newer than both this build and the highest saved release. Use the offline preview to recheck a saved copy. |
| `latest_cached_version_required`, `catalog_rollback` | Check the latest signed version in this cache and the version already accepted by Desktop. Keep the existing history. |
| `trusted_public_key_required`, `database_required`, `instance_running` | Stage against the correct stopped Desktop data directory with its existing database and independent public key. |
| `invalid_update_history` | Preserve the damaged Desktop update history and restore a verified copy before staging. |
| `separate_cache_required` | Choose a platform-specific cache outside `.proxy-workbench-desktop-updates` for `--fetch-target`. |
| `invalid_cache`, `changed_file`, `changed_during_check` | Stop concurrent writes and check the cache. Restore the last intact backup if needed. The highest cached catalog must authenticate under the supplied key and match its folder. |
| `catalog_mismatch`, `version_mismatch`, `publisher_key_mismatch`, `invalid_publisher_signature`, `artifact_mismatch` | Leave all files closed. Confirm the publisher, version and original catalog digest independently. |
| `origin_invalid_proof`, `origin_local_files`, `origin_mismatch`, `origin_changed` | Check the complete proof, independent pin, commit, tag, original installer and common list. Stop concurrent writes. |
| `origin_gh_missing`, `origin_attestation` | Check your trusted GitHub CLI and both saved attestations. No online lookup or weaker check follows. |
| `invalid_mirrors`, `download_refused`, `download_failed`, `download_timeout` | Check the approved mirror addresses, certificate, direct object availability and connection. Never use files from a temporary `.pwb-kit-*` directory. |

## Mirror layout and transport

Use the existing [signed Desktop catalog format](../development/update-preflight.md#prepare-a-desktop-catalog-maintainers).
Serve the unchanged `updates.json` and each installer under its original
filename in `proxy-workbench/desktop/vVERSION/` below every approved base
path, bucket or repository root. Supply the complete catalog digest separately.

- For your own server, use a lowercase public DNS name and a nonempty
  path, such as `https://downloads.example.org/releases`. For version 2.3.4
  the catalog path is `/releases/proxy-workbench/desktop/v2.3.4/updates.json`.
  Use ASCII letters, digits and `._~-` between slashes. Omit a trailing slash,
  empty or dot segments, an explicit port, credentials, query and fragment.
  The entire base URL must fit within 512 characters.
- For `gcs:BUCKET` or `s3:BUCKET`, follow the
  [bucket naming rules](../development/vpn-distribution.md#optional-public-mirrors).
  Requests go to `storage.googleapis.com` or `s3.amazonaws.com`,
  with the bucket in the path.
- For `github:OWNER/REPO@COMMIT`, use a [direct pinned tree](../development/asset-catalog.md#use-a-direct-github-tree).
  Serve `updates.json` at
  `https://raw.githubusercontent.com/OWNER/REPO/COMMIT/proxy-workbench/desktop/vVERSION/updates.json`
  with the exact installer in the same folder. The commit is part of the approval.
- For `jsdelivr:OWNER/REPO@COMMIT`, follow the
  [repository instructions](#use-a-pinned-github-tree-through-jsdelivr) below.

**After 3.2.0, from source.** One optional
[personal-tunnel HTTPS root](../development/asset-catalog.md#require-an-existing-personal-tunnel-for-the-last-mirror)
can follow the ordinary mirrors or stand alone. For example, use
`["tun+https://downloads.team.example/releases"]` to require the active
tunnel for both the catalog and installer. Do not list ordinary mirrors
if you require this check for all requests. The system resolves DNS
separately. The mode cannot set up a tunnel or change the device configuration.

A plan containing your own server, GitHub or jsDelivr checks every DNS answer before connecting,
including on fallback to a bucket. A private or unsafe address stops the fetch.
The client connects to a checked IP on port 443 and verifies the TLS certificate
against the approved hostname. Certificate failures stop the fetch. Mirrors see
the requesting IP and object paths. Workbench sends no credentials, cookies,
local paths or publisher keys.

All requests share a 120-second download budget. A blocking DNS lookup may
delay return. The next approved mirror can supply a missing object after a
connection failure, timeout, interrupted installer transfer or HTTP status
404, 408, 410, 429, 500, 502, 503 or 504. Other HTTP errors stop the download.
Each object starts in the configured
priority order. An installer request may include `Range: bytes=N-`, where
`N` is the number of saved bytes. A `206` response must cover exactly the
requested suffix through the last byte of the signed size. A valid full
`200` response restarts from byte zero. If a mirror rejects a range with
`416` and reports no conflicting size, Workbench retries once from byte zero
within that mirror's time budget.

When a full response advertises `Accept-Ranges: bytes` and has a strong
ETag, Workbench sends that ETag in `If-Range` only for the same mirror and
object. A conditional `206` must include the same ETag. A backup mirror
can supply the remaining bytes without receiving the first mirror's ETag.
After combining bytes from different mirrors, Workbench relies on the signed
whole-file hash and sends no validator. Redirects, unsolicited or inconsistent
ranges, content encoding, invalid signatures and mismatched hashes stop the
operation.

### Use a pinned GitHub tree through jsDelivr

Commit the original `updates.json` and installers as regular files in a
public repository under `proxy-workbench/desktop/vVERSION/`. Git LFS
pointers and GitHub Release attachments do not supply the file bytes at
these paths. Check that the CDN can serve files of the required size.
Keep a separate approved mirror for larger packages.

Obtain the full commit ID independently along with the version, public key
and catalog SHA-256. In the [fetch command](#fetch-and-check-a-release),
set `COMMIT` to the 40 lowercase hexadecimal digits and use
`--mirror "jsdelivr:your-team/workbench-releases@$COMMIT"`.
For Desktop, replace the `mirrors` value in
[`update-mirrors.json`](#download-in-desktop) with a list like this one,
substituting your approved repository, commit and backup bucket.

```json
["jsdelivr:your-team/workbench-releases@0123456789abcdef0123456789abcdef01234567", "s3:your-backup-bucket"]
```

Use the [same owner and repository syntax as signed data mirrors](../development/asset-catalog.md#use-a-pinned-github-tree-through-jsdelivr).
Direct `https://cdn.jsdelivr.net/…` roots, branches, tags, short IDs and
extra paths are rejected. Review the exact commit and mirror order before
confirming. A changed commit requires a fresh review. The catalog digest,
Ed25519 signatures and signed installer size and hash are still required.

Workbench requests
`https://cdn.jsdelivr.net/gh/OWNER/REPO@COMMIT/proxy-workbench/desktop/vVERSION/updates.json`
and the selected installer in the same directory. jsDelivr sees your IP
address, repository, commit and requested paths. Put jsDelivr last to use
it as a backup.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
