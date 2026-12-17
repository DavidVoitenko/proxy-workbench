# Fetch a signed Desktop update from public mirrors

`update-preflight --fetch-version` downloads one signed `updates.json` and
the installer for this computer. It supports macOS ARM64 and x86_64 DMGs
and Windows x64 setup EXEs. It never opens the installer, touches the live
database or starts an installation. After checking the report, you can
[stage the saved release for Desktop](#stage-the-release-for-desktop) offline.
The regular [local preview](update-preflight.md) and recovery commands stay offline.

## Fetch and check a release

Obtain these values through a trusted channel independent of the mirrors.

- `VERSION` is the exact stable version, with three numeric parts and no leading `v`.
- `PUBLIC_KEY_HEX` is the publisher's Ed25519 **public** key, in 64 hexadecimal digits.
  Never enter a private signing seed.
- `CATALOG_SHA256` is the SHA-256 of the complete original `updates.json`
  file in 64 lowercase hexadecimal digits, including any final newline.
  A checksum of the installer or of a data catalog cannot be used here.

Choose a dedicated private cache outside the application and data directories.
Replace the example buckets with one to three approved, distinct public buckets
in priority order. Workbench supplies no hosted mirrors. A normal release may
have no signed catalog.

```sh
proxy-workbench update-preflight \
  --fetch-version "${VERSION:?stable version required}" \
  --publisher-key "${PUBLIC_KEY_HEX:?trusted public key required}" \
  --confirm-sha256 "${CATALOG_SHA256:?catalog digest required}" \
  --cache ./desktop-updates \
  --mirror gcs:your-first-bucket --mirror s3:your-backup-bucket
```

On success the JSON report has `ok: true`, `code: "update_fetched"` and
`applied: false`. Check `version`, `key_id` (the SHA-256 of the raw public key),
`catalog_sha256`, `artifact`, `size` and the installer's `sha256`. Both files
appear together in `desktop-updates/vVERSION/` in one exclusive rename.
The command never overwrites a release.

The client checks the catalog hash, the Ed25519 signatures of the catalog
and **every** pointer, the requested version, the host target and this build's
supported data schema before requesting the installer. It checks the signed
size, SHA-256 and basic PE or UDIF header on disk before publishing. The signed
GitHub URLs must match the official release names. The client never follows them.

## Stage the release for Desktop

Use this step to continue in Desktop without downloading or copying the package
again by hand. Keep the same cache, version and independently obtained catalog
digest. Save the independently authenticated publisher key in
`DATA/update-publisher.pub` as described in
[Signed catalog notifications](update-preflight.md#signed-catalog-notifications).
Quit Desktop and all writers. Replace the sample path with the existing data
folder containing your database. The cache and data folder must be separate.

```sh
proxy-workbench update-preflight \
  --stage-version "${VERSION:?stable version required}" \
  --confirm-sha256 "${CATALOG_SHA256:?catalog digest required}" \
  --cache ./desktop-updates --data /local/offline-data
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
signature check. Staging neither verifies GitHub attestations nor creates a
backup or grants permission to run the installer.

- On macOS, [Back up and open DMG](update-preflight.md#open-a-dmg-from-macos-desktop)
  still requires the signed app and a matching live GitHub catalog check in this
  session. Enable daily GitHub checks separately if desired. A local catalog
  alone allows verification only.
- On Windows, [Prepare Windows update](update-preflight.md#open-setup-from-windows-desktop)
  requires a signed app and setup with matching certificates. Unsigned releases
  cannot proceed.

If staging stopped after publishing the package, keep Desktop closed, make
sure the earlier process exited and repeat the **same staging command**.
It rechecks both sources and any existing destination files, adds missing files
and never overwrites a different copy. If the destination already contains an
older catalog, check it and keep it separately before retrying. Never open
temporary files or continue with a failed check.

## Preview for a manual installation

**Before any manual installation**, complete [the separate release and platform
checks](signing.md). Mirror fetch does not check GitHub attestations,
Authenticode or Apple notarization. For [origin verification](signing.md#verify-the-build-origin),
obtain the matching release's `SHA256SUMS` separately. Use
`proxy-workbench verify-release vVERSION FILE` with that list beside the
installer and its original filename intact. Desktop's [GitHub download and verification
workflow](update-preflight.md#signed-catalog-notifications) is unchanged.
Stop Desktop and all database writers, then preview the two saved files against
the stopped data directory. Replace the sample data path with your own.

```sh
release="./desktop-updates/v${VERSION:?stable version required}"
proxy-workbench update-preflight \
  --catalog "$release/updates.json" --release-dir "$release" \
  --publisher-key "${PUBLIC_KEY_HEX:?trusted public key required}" \
  --data /local/offline-data
```

Check for `preview_only` and [create and verify a recovery point](update-preflight.md#recovery-plan).
Keep the installer closed if any check fails.

## Cache and troubleshooting

Keep the same cache for this publisher. Its parent must exist. On POSIX use
an owner-only cache with mode 0700. On Windows use a private location and
Python 3.13 or later. Existing Windows ACLs are not audited. Avoid links and
concurrent writers. A new, deleted or restored cache can lose the local
version history. The command cannot discover the latest published version.

| Refusal | What to check |
| --- | --- |
| `newer_stable_version_required`, `version_not_newer` | Fetch requires a release newer than both this build and the highest saved release. Use the offline preview to recheck a saved copy. |
| `latest_cached_version_required`, `catalog_rollback` | Check the latest signed version in this cache and the version already accepted by Desktop. Keep the existing history. |
| `trusted_public_key_required`, `database_required`, `instance_running` | Stage against the correct stopped Desktop data directory with its existing database and independent public key. |
| `invalid_cache`, `changed_file`, `changed_during_check` | Stop concurrent writes and check the cache. Restore the last intact backup if needed. The highest cached catalog must authenticate under the supplied key and match its folder. |
| `catalog_mismatch`, `version_mismatch`, `publisher_key_mismatch`, `invalid_publisher_signature`, `artifact_mismatch` | Leave all files closed. Confirm the publisher, version and original catalog digest independently. |
| `invalid_mirrors`, `download_refused`, `download_failed`, `download_timeout` | Check the approved bucket names, direct object availability and connection. Never use files from a temporary `.pwb-kit-*` directory. |

## Mirror layout and transport

Use the existing [signed Desktop catalog format](update-preflight.md#prepare-a-desktop-catalog-maintainers).
Serve the unchanged `updates.json` and each installer under its original
filename in `proxy-workbench/desktop/vVERSION/` in each bucket. Supply the
complete file digest separately. The client does no uploading.

The [bucket naming rules](vpn-distribution.md#optional-public-mirrors) apply.
Requests go over HTTPS to `storage.googleapis.com` or `s3.amazonaws.com`,
with the bucket in the path. Providers see the requesting IP and object paths.
No credentials, cookies, local paths or publisher keys are sent.

All requests share a 120-second download budget. A blocking DNS lookup may
delay return. If a connection or object is unavailable, the next approved
mirror can supply the missing object. A backup cannot change the approved
catalog or installer digest. Redirects, partial content, content encoding,
invalid signatures and mismatched sizes or hashes stop the operation.
