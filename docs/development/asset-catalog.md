# Signed data releases from public mirrors

Use `asset-catalog` to distribute a numbered set of data files.
`create` and `verify` work offline. `fetch` downloads the exact release you
request into a private directory. Importing one gallery profile requires explicit
confirmation in Desktop or `verify --install-profile` in the CLI.
For a `profile_bundle`, choose profiles in
[Desktop](#import-selected-profiles-in-desktop) or
[the CLI](#install-selected-profiles-offline).
For a signed Mihomo manifest, use [Desktop](#install-mihomo-in-desktop)
or [the CLI](#install-the-mihomo-core-from-signed-mirrors).
For a release containing GeoIP, use the [Desktop country database panel](#install-or-restore-geoip-in-desktop) or the CLI.
You can also [select a signed domain blocklist](#select-a-signed-domain-blocklist)
or [select signed sources and checks](#select-signed-sources-and-checks)
for explicit use in later commands. To approve all three files and GeoIP
together, use [Desktop](#apply-a-signed-data-set-in-desktop) or
[update-set with a domain filter](#include-the-signed-domain-filter). The `asset-catalog` commands never activate
filters, add a trusted key, contact addresses declared inside data files,
import source lists or run checks.

## Build a wheel with a trusted asset publisher

A distributor can pin one Ed25519 public key for signed data releases and
Mihomo metadata in a private wheel. Ordinary builds and the source checkout
still require the external public key shown in the examples below. The
[Desktop installer key](../program/update-mirrors.md#build-with-separate-asset-and-desktop-keys)
can be embedded separately in the same build. It cannot replace the
asset publisher key.

1. Use a trusted source checkout and a build environment with the project's
   runtime dependencies, setuptools 69 or later and wheel available offline.
   Obtain the publisher's **public** key as a regular local `.pub` file
   containing 64 hex digits. Keep signing seeds off the build machine.
2. Independently authenticate the publisher fingerprint and set
   `PUBLISHER_SHA256` to those 64 lowercase hex digits. This is the
   `publisher` value from a trusted release report, the SHA-256 of the
   **32 decoded bytes**. A signing seed has the same text format. Never
   derive the approval from the file you are about to package.
3. Run from the checkout root with a separate output directory.

   ```sh
   python packaging/build_asset_wheel.py --public-key-file ./publisher.pub \
     --publisher-sha256 "${PUBLISHER_SHA256:?verify the fingerprint first}" \
     --out-dir ./dist-private
   ```

The builder checks the fingerprint, builds from a temporary copy and checks
the wheel resources and embedded key before copying out one wheel. It
refuses to overwrite an existing wheel. Keep this build separate from
ordinary distributions with the same name and version. Authenticate the
reported `wheel_sha256` through your distribution channel. Pin rotation
requires another trusted build. Protect the installed program and preserve
existing cache and rollback history when upgrading.

In this build, omit `asset-publisher.pub` for the Desktop mirror panels,
signed GeoIP and CLI workspace operations. Omit `--public-key-file` for
`fetch`, `verify` and `restore-geoip`. The local Desktop file review and
`create` still ask for a public key. Any supplied key must match the
built-in publisher. A conflict returns `publisher_changed` and an invalid
file blocks the operation. Stop and verify the publisher independently.
Mirror plans, release numbers, digest checks, installation approvals and
Mihomo version pins still apply. Check `plan.assets.publisher` in the
offline review below before approving a download.

## Verify the publishers in a Desktop build

**After 3.2.0, from source.** To give a private PyInstaller build the same
two pins, use the [separate key procedure](../program/update-mirrors.md#build-with-separate-asset-and-desktop-keys)
with a fresh directory outside your trusted Git checkout. Run this from
the checkout root. Both keys are mandatory for this build.

```sh
python packaging/build_asset_wheel.py \
  --public-key-file ./assets.pub --publisher-sha256 "$ASSET_SHA256" \
  --desktop-key-file ./desktop.pub --desktop-key-sha256 "$DESKTOP_SHA256" \
  --desktop-source ../workbench-private
cd ../workbench-private
python -m proxy_workbench asset-catalog publishers \
  --expect-assets "$ASSET_SHA256" --expect-desktop "$DESKTOP_SHA256"
```

Compare the reported `source` commit with your approved revision. The
staging command reads committed inputs from local Git HEAD and ignores
uncommitted edits. It copies only runtime code, named resources and the
native build tools. It refuses to overwrite an existing destination.
Keep this directory private. Rebuild in another new directory when
either pin changes.

Use the normal packaging tools and dependencies on the target OS, from
the new directory. For example, to test locally on Apple Silicon without
an installer or a signing identity, run

```sh
python packaging/build_macos.py --arch arm64 --channel beta --no-sign --no-dmg
"./dist/Proxy Workbench.app/Contents/MacOS/Proxy Workbench" asset-catalog publishers \
  --expect-assets "$ASSET_SHA256" --expect-desktop "$DESKTOP_SHA256"
```

For Intel use `--arch x86_64` in the matching build environment. On
Windows, use `packaging/build_windows.py` and run the same fingerprint
check on its console executable. For a wheel, run the installed command.
An exit code of zero with both expectations means both compiled public
keys match. On a windowed build without stdout use the exit code. The
command does not read local key files, open an installer or contact a
mirror. Without expectations it reports SHA-256 fingerprints or `null`
for missing pins. A missing required pin, a mismatch or invalid pins
cause a nonzero exit. Verify the executable independently before running
it. This check covers the selected keys only. Platform signing and
notarization remain separate release steps.

On Linux, the [portable builders](../program/portable.md#build-a-private-linux-copy-with-two-publisher-keys)
use these same four key options on the Git checkout. Run the fingerprint
check on the resulting launcher. The Linux builder reads local Git HEAD
directly.

In a local test, executables built for Apple Silicon and Intel on macOS
checked both embedded fingerprints, then verified a signed set of geographic
data, a domain filter, a source catalog and a core manifest without a key
file. Both rejected swapped pins, a different signer and a conflicting
key file. The Intel executable ran under Rosetta. The temporary keys were
for this test only. The application bundles had no distribution signature.

## Prepare Desktop, Mihomo and data in one run

### Prepare updates in Desktop

1. Save the [asset plan and publisher key](#install-mihomo-in-desktop)
   for Mihomo or the data set. For the installer, follow the separate
   [Desktop mirror setup](../program/update-mirrors.md#download-in-desktop).
   Keep both mirror plans even if your build includes the corresponding
   public keys. A conflicting key file blocks preparation.
2. Wait for checks to finish. In the owner window open **Sources and your
   own lists → Signed data releases → Prepare updates**. Select any
   available combination of **Desktop installer**, **Mihomo archive**
   and **Sources, checks and GeoIP**. Add the domain filter if needed.
   The installer requires installed Desktop on a supported Mac or Windows
   host with daily GitHub catalog checks turned off. On Linux you can
   prepare the data set and a supported core.
3. To fetch the installer alongside the assets, select **Download the
   installer in parallel with signed assets** before review. Data and
   Mihomo share one release and always run in sequence. The cache holds
   the whole signed asset release, including any unselected files in it.
4. Choose **Review download plan**. This step works offline. Independently
   check the versions, publisher key fingerprints, catalog SHA-256 values,
   mirror order, target files, Mihomo hashes and selected components.
   Check the download mode and the plan digest. Changes require a new review.
5. Choose **Download or resume and verify** and confirm the exact plan
   within two minutes. Dismissing the prompt sends no mirror requests.
   Confirmation covers one attempt. Each provider can see your IP and
   the requested paths. **Cancel download** stops further requests after
   those in progress finish. Review again to resume. Workbench reuses
   verified files and checks the selected components together offline.
6. Use **Verify selected caches offline** at any time to repeat the checks
   without downloading missing files. Compare the reported hashes with
   trusted values. Preparation never changes active data or starts a program.

After a restart, open **Prepare updates**, repeat the component choices
and choose **Review download plan** again. If the signed data release
is unfinished, look for **Verified in the unfinished release** and
**Still needed for this release**. These lists cover the signed catalog,
including Mihomo metadata if present. The archive and Desktop installer
have separate caches. The review reads local files without changing
them. The previous confirmation expires when Desktop closes.

Confirm the reviewed plan again to continue. Workbench rechecks the files
and can [continue a partial file or recover a completed write](#resume-an-interrupted-pair-download).
A partial file stays under **Still needed for this release**. An empty list
of missing data can still require a final cache check or an archive download.
Verify the publisher and version again if the plan or the reported files
differ from expectations.

If a mirror goes offline, keep the same release numbers, publishers,
catalog digests and caches. You can reorder or replace approved mirrors
in either plan. Review the new lists and confirm again. Workbench tries
the new order for missing files. If you cancel between mirror attempts,
the private caches can retain interrupted data, Mihomo and Desktop transfers.
The new attempt rechecks saved bytes before resuming and verifies each
complete file against its own signed catalog.

For a separate installation review, use the [Desktop cache check](../program/update-mirrors.md#check-the-cache-in-desktop),
[core panel](#install-mihomo-in-desktop) or [four-part data panel](#apply-a-signed-data-set-in-desktop).
For a set without a domain filter, use the [three-part CLI workflow](#update-sources-checks-and-geoip-together).

### Prepare updates from the CLI

**Source checkout.** Use `asset-catalog prepare` to fetch a Desktop
installer, a pinned Mihomo archive and a signed data set before a
maintenance window. Choose the components you need. The command only
populates caches. It never replaces a running program, installs a core,
switches active data or opens an installer.

1. For `--core` or `--data-set`, save the [asset publisher key and plan](#install-mihomo-in-desktop)
   in the workspace. The two components share one asset release. Include
   `mihomo` metadata for the current platform and
   [selected CPU build](#keep-the-selected-mihomo-cpu-build) when choosing
   `--core`. Include `source_bundle`, `check_bundle` and `geoip` for
   `--data-set`. Add `--with-filter` when the same catalog also carries
   the `filter` you want to select.
2. For `--desktop` on a supported Mac or Windows host, set up the separate
   [Desktop key and plan](../program/update-mirrors.md#download-in-desktop). Each plan
   can name different mirrors. Verify the public keys and catalog hashes
   independently before use. Omit `--desktop` for a Linux data and core update.
3. Run the first command below offline. Review each version, publisher
   fingerprint, catalog digest, mirror list, requested data and host build.
   Save the `download_sha256` value as `APPROVAL` only if you approve all
   the requests. Use the exact same workspace and options each time.

```sh
set -- asset-catalog prepare --data ./data --desktop --core --data-set --with-filter
proxy-workbench "$@"
proxy-workbench "$@" --download "${APPROVAL:?review the offline plan first}"
proxy-workbench "$@" --verify-cache
```

Only `--download` can contact the selected mirrors. They see your IP
and the requested paths. Each component uses its existing verification,
retry and download limits. The local plans supply the allowed origins.
Changing a version, digest, publisher, mirror order, workspace or component
selection invalidates the approval.

By default Workbench downloads data, then core, then Desktop. To download
Desktop alongside the signed assets, append `--parallel` to the `set --`
line above **before review**. Select `--desktop` and at least one of
`--data-set` or `--core`. Check for `"parallel": true` in the plan and
keep the flag for `--download`. Switching modes requires a new approval.
Data and core still run in order and fetch their shared release once.
The two mirror services may receive requests at the same time. A request
already in progress can finish even if another component fails. Workbench
waits for the Desktop task before returning or starting the sequential
offline verification. `--verify-cache` always runs offline in the same order.

An interrupted operation can leave verified files and private partial
downloads. Repeat the offline plan to see `asset_progress.saved` and
`asset_progress.remaining` when an unfinished data release matches the
plan. These lists describe that release at review time. They do not
authorize requests. To continue, repeat the download with the same
approval if the plan is unchanged. A cached installer must still match
the reviewed Desktop version and digest. Workbench refuses a conflicting or corrupt cache. Check the
`phase`, `component` and `code` on failure. Review the plans again if
they changed. After editing a mirror list, omit `--download` to review
the new plan and use its new `download_sha256` for the next attempt.

For `updates_cached` Workbench has verified every requested component
again offline. Each selected item appears under `verified`. A failure
returns no partial approval list. You can repeat `--verify-cache` without
network access. Compare the report with your independent pins.

- Use `verified.data_set.set_sha256` for the separate
  [set approval](#update-sources-checks-and-geoip-together) with the same
  filter choice. A current set has no approval to apply.
- Use `verified.core.install_sha256` for [offline installation](#install-the-mihomo-core-from-signed-mirrors).
- For `verified.desktop`, [inspect the cache](../program/update-mirrors.md#check-the-cache-in-desktop)
  and follow the normal platform signature, backup and installation steps.

Each installation step checks its own inputs again. If the workspace
or an installed component changes, repeat the offline review first.

## Review a local release in Desktop

1. Obtain the publisher's **public** Ed25519 key file, release number and
   SHA-256 of the entire `catalog.json` through a trusted channel independent
   of the release. The key file contains 64 hexadecimal digits. Keep it
   outside the release folder. Never select a private signing seed.
2. In the owner window, open **Sources and your own lists → Signed data
   releases → Review a release**. Choose the trusted key file, enter the
   positive release number and paste the 64 lowercase hexadecimal digits
   of the manifest hash. Desktop requires all three values.
3. Choose the folder containing `catalog.json`, `catalog.sig` and only
   the declared data files. Select **Verify and preview**. The browser
   passes the selected bytes to the local app. No directory paths go
   to the server.
4. Check the version, expiry, publisher fingerprint and manifest digest.
   Each data file shows its byte count, SHA-256 and a summary such as
   rule counts or profile class. Any failed verification rejects the
   entire preview. Stop and check with the publisher on a mismatch.

Review works offline and leaves saved profiles unchanged. Desktop does
not store a trust decision, download files, visit listed addresses, run
checks or activate filters. The report covers the selected bytes at review
time. Changing any input clears it.

The browser may omit hidden files or empty directories and cannot prove
that a selection is free of links. Use the CLI below to verify the folder
on disk, for releases over 23 MiB total, or if your browser lacks folder
selection. For Mihomo metadata, use the [dedicated Desktop panel](#install-mihomo-in-desktop)
or the CLI. Use the CLI to import profiles from a release with Mihomo metadata.
For releases containing GeoIP, use the CLI for profile
imports and the [GeoIP panel](#install-or-restore-geoip-in-desktop) for
country data. The Desktop limit leaves room for encoding within the local
32 MiB request limit. Both interfaces enforce the per-file limits below.

### Import one profile in Desktop

1. If the verified release includes `profile.json`, select **Preview profile
   import**. Check the profile name, maintainer label, target IDs and settings
   digest against the file. The publisher signs the maintainer label. Verify
   the maintainer independently before trusting the settings.
2. Select **Import one profile** and confirm the name and digest in the
   dialog within two minutes, before the release expires. Cancel to leave
   the workspace unchanged. A new import preview supersedes the previous
   one. Repeat verification if the preview expires or the files or local
   profiles change.
3. Check the saved profile ID and revision. Desktop checks the entire
   release again and saves one profile in the current workspace in a
   transaction. It can initialize the database on first import. The
   current selection stays unchanged. All other assets stay in the folder.

A matching or similar name, even an archived one, blocks the import.
If a scan is running, wait for it to finish and start again. If the
connection is interrupted after confirmation, check saved profiles
before retrying.

### Import selected profiles in Desktop

1. [Verify the local release](#review-a-local-release-in-desktop). Under
   `profile_bundle.json`, compare each entry’s ID, name, maintainer,
   targets and settings digest with the file. Verify the maintainer
   independently and inspect the actual settings before choosing entries.
   No entry is selected initially. A separate `profile.json` has its own
   import button and stays out of the batch.
2. Select the profiles you want and choose **Preview selected profiles**.
   Review the exact list in publisher order. A saved or archived name,
   including a similar spelling, blocks the whole batch. If needed, use
   **Verify and preview** again and change the selection.
3. Choose **Import selected profiles** and confirm the count and IDs once
   within two minutes, before expiry. Cancel to leave the workspace
   unchanged. Desktop rechecks every file and the local profile library.
   All selected profiles are saved in one transaction. This can initialize
   the database on first use. Your default stays unchanged and no checks
   run. If interrupted, check saved profiles before retrying.
4. Save the gallery IDs, local profile IDs, revisions and **Archive
   receipt** hash with your release details. To undo the import immediately,
   choose **Archive this batch** and confirm. This option lasts up to two
   minutes or until release expiry, while this result stays open. It
   archives the entire selection together and retains history. Archived
   names remain reserved.

A new profile plan replaces the previous confirmation. After closing the
panel, use the saved receipt as `ARCHIVE_SHA256` in the
[CLI archive command](#undo-the-batch) with the same release, gallery IDs
and workspace. If the library changed or the release expired, review the
saved IDs and archive individual profiles as needed.

## Install or restore GeoIP in Desktop

Desktop reads the complete signed release from a fixed private cache. The
browser supplies the version and manifest hash. It cannot supply a path,
key or file for this operation. The 23 MiB browser upload limit does not
apply. Other assets are verified and stay in the cache.

1. In your current Workbench data directory, save the trusted public key
   as `asset-publisher.pub` (64 hex digits). Obtain the version and
   SHA-256 of `catalog.json` independently of the download. For version 7,
   place the complete release in `signed-assets/v7` or use
   [fetch](#fetch-a-release) with `--cache "$DATA/signed-assets"` and
   `--public-key-file "$DATA/asset-publisher.pub"`. Use regular files
   without links. On POSIX, own the data directory and key, disable group
   and other writes on both and use mode 0700 on `signed-assets` and
   `v7`. On Windows use private storage and Python 3.13 or later.
2. Wait for checks to finish. In the owner window open **Sources and your
   own lists → Signed data releases → Signed GeoIP database**. Enter the
   release number and the 64 lowercase hexadecimal digits of the manifest
   hash. Choose **Preview GeoIP installation**.
3. Check the version, expiry, publisher fingerprint, hashes and country
   and range counts. Save the version and hashes outside the data folder
   for recovery. Choose **Install GeoIP database** and confirm the version
   and database hash within two minutes, before expiry. Desktop rechecks
   the complete release and the current database before writing. Cancel
   to leave the database unchanged. If interrupted, preview again to
   resume or finish writing only the status, as described
   [below](#install-or-update-the-offline-country-database).
4. To roll back, enter the **last installed** release number and manifest
   hash. Choose **Preview GeoIP rollback**. Compare the previous database
   hash with your saved report. The first backup may come from an unsigned
   database. Select **Restore previous GeoIP database** and confirm the
   backup hash. Recovery needs the trusted key and local history. It works
   after expiry and without the cached release. If no previous database
   existed, there is no backup to restore.

Each preview replaces the previous GeoIP confirmation. A changed database
or a busy workspace can block the operation. Check the local files and
start a new preview. Keep `geoip/.signed-country` intact. A rollback keeps
the highest accepted version, so the next installation needs a newer
release. Avoid direct GeoIP downloads while using signed updates.

## Fetch a release

Obtain the release number and publisher's Ed25519 public key through a
trusted channel independent of the mirrors. Save the **public** key as
`publisher.pub` outside the cache, using 64 hexadecimal digits for the 32
raw bytes. Check the system clock. Substitute your [approved mirrors](#mirror-behavior)
in this example. Workbench supplies no hosted mirrors.

```sh
proxy-workbench asset-catalog fetch --version 7 --public-key-file ./publisher.pub \
  --cache ./assets --mirror gcs:your-first-bucket --mirror s3:your-backup-bucket
proxy-workbench asset-catalog verify --version 7 --public-key-file ./publisher.pub \
  --directory ./assets/v7
```

A successful `fetch` writes the whole release to `assets/v7` in a single
rename. Check `ok`, `version`, `publisher` (the SHA-256 of the public key)
and `assets` in the JSON report. Use `verify` to recheck the signature,
lifetime, complete file set, exact sizes, hashes and data formats offline
before using files. Review the content separately. A signature identifies
the publisher and cannot guarantee that a filter or profile suits your needs.

Keep the same dedicated local cache for all releases from this publisher.
The parent must exist. On POSIX the cache must belong to you with mode 0700.
On Windows use a private location and Python 3.13 or later. The program does
not audit existing Windows ACLs. Use regular files and directories without
links. Other entries in the cache can prevent updates.

- `fetch` requires a strictly higher number than the highest saved release,
  even after it expires. It checks the signature of that release with the
  supplied key. `version_not_newer` means you should use `verify` to inspect
  an existing copy. Older versions stay in their own directories.
- The protection depends on the local cache. Starting a new cache, deleting
  release directories or restoring an older snapshot can lose the version
  history. Protect it against local modification. On first use the trusted
  release number is essential. There is no automatic check for a later one.
- A failed download leaves previous releases in place. If the cache is
  damaged, restore the latest intact backup and confirm the current version
  with the publisher. For `catalog_expired`, check the clock and obtain a
  newer release. For signature or hash errors, stop and check the publisher
  and source independently.

## Pin and preview a release

For an exact match, obtain the publisher's `catalog_sha256` from the
`create` report through a trusted channel. Save those 64 lowercase hex
digits as `CATALOG_SHA256` in your shell. Pass this optional digest to
`fetch` on the first download and to `verify` for later reviews. Even a
second correctly signed manifest with the same release number will fail
with `catalog_mismatch`. On download the check happens before any asset
request. The digest covers `catalog.json` and binds all file hashes together.

```sh
proxy-workbench asset-catalog fetch --version 7 --public-key-file ./publisher.pub \
  --cache ./assets --mirror gcs:your-first-bucket --confirm-sha256 "$CATALOG_SHA256"
proxy-workbench asset-catalog verify --version 7 --public-key-file ./publisher.pub \
  --directory ./assets/v7 --confirm-sha256 "$CATALOG_SHA256" --preview \
  --target ads.example.invalid --country DE
```

`verify --preview` reports summaries from the verified bytes in memory.
Omit either lookup if you only need the counts. The example requires a
compiled filter and a region table containing DE.

- `--target` tests one name against the compiled filter locally, including
  exceptions. Read `preview.filter.blocked` and `reason`.
- `--country` looks up the language and time zones for a two-letter code in
  the supplied table. The report includes the table's tzdb and CLDR versions.
  This checks the data format and cannot establish geographic accuracy.
- Source bundles report unique and duplicate declarations. Check bundles
  report counts of checks and hosts, rule types and the SHA-256 of the
  configuration compiled in memory. The report omits URLs and host names.
  For a separate local review of addresses, use
  `proxy-workbench source-bundle preview ./assets/v7/source_bundle.json` or
  `proxy-workbench check-bundle preview ./assets/v7/check_bundle.json`.
  These commands reopen the files and do their own format checks. Recheck
  the signed release with `verify` if the directory may have changed.

## Select a signed domain blocklist

Use this offline workflow to review a compiled list and make it available
to specific `domain-blocklist` commands. Selection never enables a listener,
updates DNS settings or changes a running policy.

1. As publisher, [compile your approved rules](../vpn/domain-blocklist.md) and
   [prepare a release](#prepare-a-release) with the resulting file.

   ```sh
   proxy-workbench domain-blocklist compile ./domains.txt --strict --output ./compiled.json
   proxy-workbench asset-catalog create --output ./v7 --version 7 \
     --public-key-file ./publisher.pub --key-stdin --asset filter ./compiled.json < ./publisher.seed
   ```

2. As recipient, set `DATA` to your existing Workbench folder. Use the
   [protected key and cache locations](#install-or-restore-geoip-in-desktop).
   Place the complete release in `$DATA/signed-assets/v7`. Obtain the
   public key, release number and `CATALOG_SHA256` independently of the
   release files. Only the highest cached release can be selected.

   ```sh
   proxy-workbench asset-catalog verify --directory "$DATA/signed-assets/v7" \
     --public-key-file "$DATA/asset-publisher.pub" --version 7 \
     --confirm-sha256 "$CATALOG_SHA256" --filter "$DATA" --preview --target ads.example.test
   ```

3. Check `filter_selection_planned`, the publisher, expiry, `current`,
   `assets.filter.sha256` and the rule counts and optional match under
   `preview.filter`. Review `filter.json` locally, including its exceptions.
   Save the reviewed `select_sha256` as `SELECT_SHA256` and confirm.

   ```sh
   proxy-workbench asset-catalog verify --directory "$DATA/signed-assets/v7" \
     --public-key-file "$DATA/asset-publisher.pub" --version 7 \
     --confirm-sha256 "$CATALOG_SHA256" --filter "$DATA" --select-filter "$SELECT_SHA256"
   ```

4. Expect `filter_selected`. Use `--signed-filter "$DATA"` in place of
   `--list FILE` to check a name, save a [filtered policy copy](../vpn/domain-blocklist.md#use-with-route-and-vpn-policies)
   or [export DNS rules](../vpn/domain-blocklist.md#use-the-same-rules-in-adguard-home).
   For the last example, set `FILTER_SHA256` to `assets.filter.sha256`.
   The two output paths must be new. Existing exception and rule limits apply.

   ```sh
   proxy-workbench domain-blocklist check ads.example.test --signed-filter "$DATA"
   proxy-workbench domain-blocklist policy --signed-filter "$DATA" --base ./family.json --output ./filtered.json
   proxy-workbench domain-blocklist dns-export --signed-filter "$DATA" \
     --confirm-sha256 "$FILTER_SHA256" --output ./dns-rules.txt
   ```

Confirmation checks the release and workspace again before replacing
`$DATA/signed-filter.json` atomically. A repeated preview shows
`filter_current` for the same selection. Updates require a strictly higher
version. Keep the selection file and cache together and protect both
against deletion or restoration from older backups. To stop using the
selection, omit `--signed-filter` and supply a local file with `--list`.

Each signed use checks the selected release's signature, version, expiry,
manifest digest and **all** files again. A newer cached release alone
never changes the choice. A damaged or expired release stops the command
without falling back to another list. Files already exported stay unchanged.

## Select signed sources and checks

Use a [source bundle](../proxies/source-bundle.md), a [check bundle](../proxies/check-bundle.md)
or both from one release you control. The selection applies only where
you pass `@signed`. Other commands and Desktop keep their existing sources
and profiles. Selection and rollback work offline. For a release that must
include both files, use [update-bundles](#update-both-bundles-together).
To include the country database in the same approval, use
[update-set](#update-sources-checks-and-geoip-together).

1. Set `DATA` to an existing Workbench data directory. Use the same
   [protected key and cache locations](#install-or-restore-geoip-in-desktop)
   as Desktop. Only the publisher's **public** key belongs here. Obtain
   the release number and `CATALOG_SHA256` independently. Replace the
   example buckets with your approved mirrors. Skip the download if the
   complete release is already in this cache.

   ```sh
   proxy-workbench asset-catalog fetch --cache "$DATA/signed-assets" \
     --public-key-file "$DATA/asset-publisher.pub" --version 7 \
     --confirm-sha256 "$CATALOG_SHA256" --mirror gcs:your-first-bucket \
     --mirror s3:your-backup-bucket
   proxy-workbench asset-catalog verify --directory "$DATA/signed-assets/v7" \
     --public-key-file "$DATA/asset-publisher.pub" --version 7 \
     --confirm-sha256 "$CATALOG_SHA256" --bundles "$DATA" --preview
   ```

2. Check `bundle_selection_planned`, the publisher fingerprint, expiry,
   current selection, file hashes and counts. Check the actual addresses
   and rules in your local files. Selecting a release replaces the whole
   choice, so a missing bundle will no longer be available via `@signed`.
   Copy the reviewed `select_sha256` into `SELECT_SHA256`.

   ```sh
   proxy-workbench asset-catalog verify --directory "$DATA/signed-assets/v7" \
     --public-key-file "$DATA/asset-publisher.pub" --version 7 \
     --confirm-sha256 "$CATALOG_SHA256" --bundles "$DATA" \
     --select-bundles "$SELECT_SHA256"
   ```

3. Expect `bundles_selected`. Keep the report outside the cache. Use
   either preview below to inspect the selected bundle without contacting
   the declared destinations. The check preview can restrict the accepted
   hosts with repeated `--allow-host HOST` options.

   ```sh
   proxy-workbench source-bundle preview @signed --data "$DATA"
   proxy-workbench check-bundle preview @signed --data "$DATA"
   ```

4. Only when ready to contact your own approved services, use
   `--source-bundle @signed` with `collect` or `run`, or
   `--check-bundle @signed` with `test`, `scan` or `run`. To use both
   from the same signed release, run the following command.

   ```sh
   proxy-workbench run --data "$DATA" --source-bundle @signed --check-bundle @signed
   ```

Each launch verifies the signature, version, lifetime, manifest digest
and files again. A missing kind, expired release or changed bytes stop the
operation. There is no automatic fallback to other sources or targets.
`@signed` reserves the exact argument. Use `./@signed` for an ordinary
local file with that name.

### Update both bundles together

Use `update-bundles` to install or replace **both** `@signed` bundles in
one operation. Set `DATA` and obtain the key, version and manifest hash as
in step 1 above. The command uses `$DATA/asset-publisher.pub` and
`$DATA/signed-assets/v8` for version 8.

1. Preview the exact release. Omit both `--mirror` options for offline
   review. With approved mirrors, preview downloads the complete release
   only if its folder is missing. A damaged local copy blocks the update.
   Preview leaves the active selection unchanged. For unreliable connections,
   [enable resume](#resume-an-interrupted-pair-download) on the first attempt.

   ```sh
   proxy-workbench asset-catalog update-bundles --data "$DATA" --version 8 \
     --confirm-sha256 "$CATALOG_SHA256" --preview \
     --mirror gcs:your-first-bucket --mirror s3:your-backup-bucket
   ```

2. Check `bundle_selection_planned`, `current`, publisher, expiry, counts
   and the local addresses and rules. For each file, `bundle_changes` shows
   the SHA-256 declared by the old signed manifest (`before`, or `null`
   for a new file) and the verified candidate (`after`). Keep the previous
   signed manifest available even if it has expired. Copy `select_sha256`
   from this review into `SELECT_SHA256`.

   ```sh
   proxy-workbench asset-catalog update-bundles --data "$DATA" --version 8 \
     --confirm-sha256 "$CATALOG_SHA256" --select-bundles "$SELECT_SHA256"
   ```

3. Expect `bundles_selected`. Confirmation works offline and rechecks the
   release and current selection before changing one selection file
   atomically. Save the report for [rollback](#roll-back-a-bundle-selection).
   Use `@signed` as in steps 3 and 4 above.

After an interruption, repeat the same preview. A fresh download ignores
private, unfinished staging folders. A cached release is verified again.
`bundles_current` means the exact pair is already active. Otherwise review
the plan again before confirming. For `install_plan_mismatch`, check who
changed the selection and repeat the preview. Never combine approval
hashes from different releases or workspaces.

### Resume an interrupted pair download

Add `--resume` to the **first** mirror preview to keep verified files
and continue interrupted data transfers between attempts. Use the same
independent version and manifest digest, trusted key and approved mirrors
as above. Repeat this command after a connection failure or interruption.

```sh
proxy-workbench asset-catalog update-bundles --data "$DATA" --version 8 \
  --confirm-sha256 "$CATALOG_SHA256" --preview --resume \
  --mirror gcs:your-first-bucket --mirror s3:your-backup-bucket
```

The client saves the signed manifest and signature together under
`$DATA/signed-assets/.pwb-resume-<catalog_sha256>` after verifying both
bundle declarations. Each complete data file is saved after checking its
size, SHA-256 and format. Keep this folder private. It cannot be selected
as an `@signed` release.

On retry, the client checks the version history, signature, manifest
digest, expiry and saved files again. Only missing files are requested,
starting with the first listed mirror. These rules also apply to data
files in `update-set` and `update-core` previews with `--resume`, to
`prepare --download` and to confirmed Desktop downloads.

After a connection failure, cancellation or Ctrl+C, a private
`.pwb-<kind>.part` file can hold the received bytes, their length and
SHA-256, and the mirror validator if available. The saved position is
bound to the signed catalog, signature, release path, file size and hash.
These bytes are untrusted. They remain outside the list of verified files.

- Workbench rechecks the saved length and digest. On the same approved
  mirror it requests the remaining bytes with HTTP `Range`. When the
  mirror advertised byte ranges and supplied a strong ETag, Workbench
  also sends `If-Range` and requires that ETag on a 206 response.
- A different mirror, an incomplete or damaged checkpoint, or a full
  HTTP 200 response starts the file from byte zero. A forced exit can
  leave no usable checkpoint. HTTP 416 allows one full request within
  the same timeout if the mirror gives no conflicting size.
- A 206 response must cover exactly the remaining bytes and give the
  signed total size. A conflicting range, validator or file hash stops
  the attempt. Check the source before retrying.

Only complete files that pass size, SHA-256 and format checks enter the
release. Once the full release passes verification, the folder becomes
`v8` in one rename. `reused_assets` lists complete files read locally.
An existing complete release needs no download.

Continue with [step 2](#update-both-bundles-together) to review and confirm
offline. Omit `--resume` and all mirrors from confirmation. A failed
download leaves the previous selection intact. If confirmation itself
was interrupted, repeat the preview and check `current` before retrying.

If the app stopped while saving a data file, one private
`.pwb-write-<32 lowercase hex digits>` file can remain in the unfinished
folder. On resume Workbench can recover it when the size, SHA-256 and
format match a missing signed object. It discards an incomplete temporary
write and obtains the missing object again. Links, oversized temporary
files, multiple temporary files and other unexpected entries block reuse.

For a failed check, stop and confirm the key, digest and files independently.
After resolving the cause, omit `--resume` for a fresh download. This leaves
the partial folder in place. Never use its files directly or replace a
published version with it.

### Update sources, checks and GeoIP together

Use `update-set` for one release containing **all three** of
`source_bundle`, `check_bundle` and `geoip`. The checks contain the
declarative rules for your HTTPS targets. Additional signed files are
verified and cached. Gallery profiles stay unchanged. To change the
domain filter too, [add `--with-filter`](#include-the-signed-domain-filter)
to both steps. Without the option, the current filter stays in place.

1. Pause checks and other updates. Set `DATA` to your existing Workbench
   directory and put the trusted public key in `$DATA/asset-publisher.pub`
   as [described above](#install-or-restore-geoip-in-desktop). Obtain the
   release number and `CATALOG_SHA256` independently of the mirrors. Replace
   the example buckets with approved ones.

   ```sh
   proxy-workbench asset-catalog update-set --data "$DATA" --version 8 \
     --confirm-sha256 "$CATALOG_SHA256" --preview --resume \
     --mirror gcs:your-first-bucket --mirror s3:your-backup-bucket
   ```

   For offline use, place the complete release in `$DATA/signed-assets/v8`
   and omit `--resume` and both mirrors. A missing declaration stops a
   download before any data file is requested. An incomplete or damaged
   final directory blocks activation. After a network interruption, repeat
   the same mirror preview. The [resume rules](#resume-an-interrupted-pair-download)
   apply to all files, including GeoIP. Check `reused_assets` for locally
   verified files. Preview leaves the active files unchanged.

2. Expect `set_planned`. Review the publisher, expiry, addresses and check
   rules, `bundles.current`, `bundles.bundle_changes`, `geoip.previous_sha256`
   and `preview.geoip` range counts. Keep the report outside the cache.
   Copy `set_sha256` into `SET_SHA256`. Save this **original** digest
   separately for [selection recovery](#recover-lost-bundle-history) or
   [full rollback](#restore-the-previous-complete-set).
   Confirm once, offline.

   ```sh
   proxy-workbench asset-catalog update-set --data "$DATA" --version 8 \
     --confirm-sha256 "$CATALOG_SHA256" --apply-set "$SET_SHA256"
   ```

3. Expect `set_applied`. The approval binds both local plans to the
   reviewed release and workspace. Workbench rechecks all files and both
   histories before applying changes. New checks use the installed GeoIP
   database by default. Restart clients that already loaded the old ranges.
   Use `--source-bundle @signed --check-bundle @signed` to opt into the
   selected pair.

**After an interrupted confirmation**, keep checks paused and repeat
the offline preview. GeoIP, its status and the bundle selection are
published in separate steps. A crash or disk error can leave the new
database alongside the previous pair. `geoip.metadata_only` means the
status needs repair. `geoip.code` of `geoip_current` or `bundles.code`
of `bundles_current` means that part is already in place. Review the
remaining changes and approve the fresh `set_sha256`. `set_current`
means all three are in place and no confirmation is needed.

To cancel the update, use [full rollback](#restore-the-previous-complete-set)
before making separate changes. Independent [bundle rollback](#roll-back-a-bundle-selection)
and [GeoIP restore](#restore-the-previous-country-database) remain available
for individual changes. Both version histories remain in force.

### Apply a signed data set in Desktop

1. Wait for checks to finish and pause other updates and external GeoIP
   readers. Prepare `asset-publisher.pub` and `asset-mirrors.json` in the
   current data folder using [step 1 of the mirror setup](#install-mihomo-in-desktop).
   Get the key, release number and catalog SHA-256 independently. Use a
   release containing sources, checks, GeoIP and a domain filter. A Mihomo
   manifest is optional. Keep the same local settings even for offline use.
2. In **Sources and your own lists → Signed data releases → Signed data
   set**, choose **Review cached set offline** for an existing release in
   `signed-assets/v8` (for version 8). To fetch missing files, choose
   **Review approved mirrors**. Compare the publisher fingerprint,
   catalog hash, version and ordered destinations before confirming
   **Download or resume and verify**. This is the only network step.
   Providers can see your IP address and requested paths. The whole
   release goes into the private cache. Desktop reuses matching files
   from [earlier releases](#include-the-signed-domain-filter). If interrupted,
   repeat the mirror review and confirm again to [resume the interrupted
   file](#resume-an-interrupted-pair-download) and reuse verified files.
3. Review the target version and expiry, previous selections, GeoIP
   backup hash when present, counts and file hashes. Inspect the actual
   sources, checks and filter rules in the local release. Save the
   **first** `set_sha256` outside the workspace with the catalog hash,
   version and publisher. Keep it even if a retry shows a different hash.
4. Choose **Apply verified set** and confirm the release and plan hash.
   Desktop runs the same offline checks as [update-set --with-filter](#include-the-signed-domain-filter).
   New Workbench lookups use the installed GeoIP database. Restart
   clients that loaded older ranges. Use `@signed` for the source and
   check bundles and `--signed-filter` for the domain filter as shown
   below. This step leaves Desktop source and check defaults unchanged.
   It starts no checks or filtering and installs no other assets.

Each confirmation is single-use and valid for up to two minutes. A new
review replaces the pending one. Changing the trusted key, mirror list,
release or local plan requires a fresh review. Closing the panel after
confirmation does not stop an operation already in progress.

**After a failed or uncertain confirmation**, keep readers paused. Leave
the cache, selections and signed history in place. Review the same cached
release offline. If already current, no more changes are needed. Otherwise
check the remaining steps and approve the fresh plan to finish the switch.
For a lost or damaged selection during an interrupted update, expand
**Recover or roll back offline**, enter the first `set_sha256` and choose
**Review selection recovery**. Confirm **Apply verified set** only after
checking the saved selections. See [selection recovery](#recover-lost-bundle-history).

**To undo the latest update**, keep the mirror settings for the release
being undone. Enter its first `set_sha256` under **Recover or roll back
offline** and choose **Review full rollback**. Check the previous release,
hashes and counts. Confirm **Restore previous set**. If interrupted,
repeat that rollback review. This requires an eligible previous complete
set and both valid releases. The first installation has no rollback.
The version floor stays in force. See [full rollback](#restore-the-previous-complete-set).

### Include the signed domain filter

Use `update-set --with-filter` to approve `source_bundle`, `check_bundle`,
`geoip` and `filter` from one signed release. Choose a new version above
the installed and restored versions and use the highest cached release.
A release previously installed as a three-file set needs a newer version
for this workflow. To select just its filter, use
[separate selection](#select-a-signed-domain-blocklist).

During mirror preview, Workbench first verifies the new catalog signature,
publisher, version, expiry and independently supplied SHA-256. It checks
the active and highest cached releases for files with the same kind, size
and SHA-256 in their signed catalogs. Each match is read, hashed, validated
and copied into the new release. The mirrors only need to serve the catalog,
signature and any missing, changed or damaged files. For example, if only
the filter changed, the three other data files can be unavailable on every
mirror. Check `reused_assets` in the CLI or the reuse count in Desktop.

With `--resume` (automatic in Desktop), a retry also rechecks the saved
files. A damaged data file in the unfinished download is replaced only
after its replacement passes verification. Bad signatures, wrong pins,
unsafe links and unexpected files in the download still stop the preview.
Earlier releases stay untouched. If one was already damaged, restore its
verified original files before relying on it for rollback.

1. Pause checks and programs that open the country CSV directly. Use the
   same trusted key, version and independently obtained manifest digest
   as above. For an offline review run the first command below. To download,
   append the approved `--mirror` options and optionally `--resume` to the
   preview only. A missing filter stops the download before any data files.

   ```sh
   proxy-workbench asset-catalog update-set --with-filter --data "$DATA" --version 8 \
     --confirm-sha256 "$CATALOG_SHA256" --preview
   ```

2. Expect `set_planned`. Review the bundle and GeoIP details above, the
   outgoing choice in `filter.current`, the new rules and exceptions in
   `preview.filter`, and `assets.filter.sha256`. Inspect the local rules.
   Save the **first** `set_sha256` outside the workspace. Use that reviewed
   digest for `SET_SHA256`. A three-file approval or a file digest cannot
   approve this plan.

   ```sh
   proxy-workbench asset-catalog update-set --with-filter --data "$DATA" --version 8 \
     --confirm-sha256 "$CATALOG_SHA256" --apply-set "$SET_SHA256"
   ```

3. Expect `set_applied` and the same release in `filter.current` and
   `bundles.current`. Restart clients that already loaded GeoIP. The
   filter is selected for explicit use only. Check your own test domain
   and review both bundles offline.

   ```sh
   proxy-workbench domain-blocklist check ads.example.test --signed-filter "$DATA"
   proxy-workbench source-bundle preview @signed --data "$DATA"
   proxy-workbench check-bundle preview @signed --data "$DATA"
   ```

If interrupted, keep the cache, both selection files and signed country
history in place. During the switch, new Workbench reads of the database,
`@signed` and `--signed-filter` cannot use a partial set. External CSV
readers and already loaded copies need to stay paused. Repeat the offline
preview with `--with-filter`. For `set_planned` review and confirm the
fresh `set_sha256`, even if all component files are already current.
The last step commits the set. `set_current` means it is complete.

If a previous selection file was lost or damaged during this update,
use [recovery](#recover-lost-bundle-history) with `--with-filter` in both
commands and the original digest. To undo a four-file update, use
[restore-set](#restore-the-previous-complete-set) for the whole set.
Separate bundle rollback and GeoIP restore cannot undo this generation.

### Restore the previous complete set

Use `restore-set` offline to undo the latest confirmed `update-set`,
including an installation interrupted after it saved the GeoIP backup
and original plan. The previous selection and GeoIP must belong to one
signed release. A first installation, mixed versions or subsequent
individual changes can leave no eligible set.

For an update made with `--with-filter`, keep `signed-filter.json` too.
The original approval tells `restore-set` to include the filter automatically.
The previous signed filter must belong to the same release as the previous
pair and database. Review `filter.current` and `filter.previous` before
confirming. Afterward repeat the domain check. The filter also retains
the highest accepted version across the restore.

1. Pause checks and updates. Keep both complete release directories,
   `asset-publisher.pub`, `signed-bundles.json` and `geoip/.signed-country`
   in the original workspace. Both releases must still be valid. Use
   the version and manifest hash of the update **being undone** (8 here).
   Set `ORIGINAL_SHA256` to its first `set_sha256` saved independently
   before installation. Never copy a digest from local recovery files.

   ```sh
   proxy-workbench asset-catalog restore-set --data "$DATA" --version 8 \
     --confirm-sha256 "$CATALOG_SHA256" --original-sha256 "$ORIGINAL_SHA256" --preview
   ```

2. Expect `set_restore_planned`. Check `publisher`, `current`, `previous`,
   expiry, asset hashes, counts and `geoip.previous_sha256` against your
   independent records. During interrupted installation, `current` can
   still show the previous pair or be `null` if the selection was lost
   after GeoIP publication. Stop here to leave everything unchanged.
   To proceed, copy `restore_sha256` to `RESTORE_SHA256`.

   ```sh
   proxy-workbench asset-catalog restore-set --data "$DATA" --version 8 \
     --confirm-sha256 "$CATALOG_SHA256" --original-sha256 "$ORIGINAL_SHA256" \
     --restore-sha256 "$RESTORE_SHA256"
   ```

3. Expect `set_restored` with the previous release in `current`. Check
   both [bundle previews](#select-signed-sources-and-checks). Restart
   clients that had loaded the country database. The original GeoIP
   installation time is retained. Both histories keep version 8 as
   their minimum, so the next update must exceed 8.

Confirmation locks both writers, rechecks the signatures, files, backup
and live revisions, then records the restore before replacing files.
Until the final marker is in place, `set_restore_pending` blocks `@signed`,
new Workbench reads of the workspace country database and independent
changes. Workbench reports the database as unavailable and discards an
index if the restore overlaps loading. Programs that open the CSV directly
can still see individual file changes. Pause those programs throughout
the restore and restart clients holding an older in-memory index.

After an interruption repeat the same preview, check `resume` and approve
the new digest. A completed restore reports `set_already_restored` on
retry. Keep the public key, selection and signed history in place. When
loading the restored database Workbench checks the commit, status and
country file against that history.

On POSIX systems, Desktop can reuse its in-memory country index while
the database, status, key, selection, restore records, signed manifests
and history directories remain unchanged. It checks their file revisions
and permissions on each lookup. A change triggers fresh verification.
New database and status reads verify the restore again. Both `@signed`
previews still check the selected release independently. Windows keeps
the full checks on each lookup.

Use a newer signed release for the next country update. Before
`update-set` replaces a restored set, it verifies the restored history
and status again. A separate manual CSV stays independent. On an
unexpected change, expiry or failed verification, keep checks paused
and use a trusted independent backup if needed. Never remove markers or
edit history to force a retry.

### Recover lost bundle history

If the selection file is intact, use the normal offline preview above.
Use `--recover-set` only if an update replacing a previous pair stopped
after publishing the new GeoIP database and `signed-bundles.json` is
missing (`bundle_history_missing`) or damaged (`invalid_bundle_selection`).
Keep checks and other updates paused. Keep the original data directory,
key, both cached releases and `geoip/.signed-country` intact.

1. Set `ORIGINAL_SHA256` to the **first** `set_sha256` saved independently
   before applying this release. Never derive it from a local recovery file.
   Use the same version and catalog digest. Recovery works offline only.

   ```sh
   proxy-workbench asset-catalog update-set --data "$DATA" --version 8 \
     --confirm-sha256 "$CATALOG_SHA256" --recover-set "$ORIGINAL_SHA256" --preview
   ```

2. Check `set_planned`, `recovered_from`, the **saved** previous selection
   in `bundles.current`, `bundles.highest_version` and the file changes.
   The database must already match the release. A pending status repair
   appears as `geoip.metadata_only`. Preview leaves the selection untouched.
   Copy the **new** `set_sha256` into `RECOVERY_SHA256`.

   ```sh
   proxy-workbench asset-catalog update-set --data "$DATA" --version 8 \
     --confirm-sha256 "$CATALOG_SHA256" --recover-set "$ORIGINAL_SHA256" \
     --apply-set "$RECOVERY_SHA256"
   ```

3. Expect `set_applied`. Check `bundles.current` and `bundles.previous`.
   One rename publishes the selected pair with its rollback history.
   The GeoIP data file stays in place. If interrupted again, first try the
   normal offline preview. If the selection is still lost, repeat recovery
   with the same original digest and review a fresh plan.

The original approval authenticates `set-plan.json` saved with the GeoIP
backup before activation. Recovery rechecks the signed release, previous
manifest, local GeoIP history and live files. It refuses to overwrite a
valid selection, follow links, or reuse a completed recovery. A first
installation has no previous pair to recover. If the update predates
these records, the original digest is lost or verification fails, stop
and recover from a trusted independent backup. Never delete the selection
or alter history to force recovery.

### Roll back a bundle selection

Keep `$DATA/signed-bundles.json`, the trusted key and the full release
folders intact. The selection file stores the publisher fingerprint,
active and previous release pins and the highest accepted version.
Deleting it or restoring stale local data can lose that history.

Repeat the preview in step 1 with the **previous** version, folder and
original manifest digest from your saved report. Only the immediately
previous selection is eligible and it must still be valid. Check
`bundle_restore_planned` and copy `restore_sha256` into `RESTORE_SHA256`.
Repeat that same command with `--restore-bundles "$RESTORE_SHA256"`
in place of `--preview`. Expect `bundles_restored`. Further updates need
a version higher than the highest selected before recovery. If no valid
previous choice exists, omit `@signed` and use your own reviewed local
files until you have a newer signed release.

## Install one verified profile offline

Use the CLI with a local release containing `profile.json`. This format
supports one gallery entry. The importer validates every file, then applies
the [gallery bundle](../proxies/gallery-bundle.md) checks to that entry. Other asset
types stay in the release folder.

1. Set `CATALOG_SHA256` to the independently verified manifest digest and
   `WORKBENCH_DB` to your existing Workbench database or data directory.
   Use the current database schema and a regular file without links.
   On POSIX you must own the database. Request a read-only plan.

   ```sh
   proxy-workbench asset-catalog verify --version 7 --public-key-file ./publisher.pub \
     --directory ./assets/v7 --confirm-sha256 "$CATALOG_SHA256" \
     --db "$WORKBENCH_DB" --preview
   ```

2. Check for `profile_planned` and `applied: false`. Review the publisher
   fingerprint, version, expiry, profile name, class, target IDs and digest.
   The publisher signs the maintainer label, which does not independently
   establish the maintainer's identity. Review the settings in
   `profile.json` before approving. The plan binds the entire signed release
   to this database file and the current state of its profiles.

3. Copy the plan's `install_sha256` into `INSTALL_SHA256`. Keep the original
   catalog digest and replace `--preview` with the explicit import option.

   ```sh
   proxy-workbench asset-catalog verify --version 7 --public-key-file ./publisher.pub \
     --directory ./assets/v7 --confirm-sha256 "$CATALOG_SHA256" \
     --db "$WORKBENCH_DB" --install-profile "$INSTALL_SHA256"
   ```

On `profile_installed`, the JSON report includes `profile_id`,
`profile_revision`, `local_revision` before import and `local_revision_after`.
Keep the report for your records. The new profile is saved in one transaction
and stays unselected. The importer never overwrites a profile or runs a check.

For `install_plan_mismatch`, verify the chosen database and release, then
preview again. A catalog hash alone cannot authorize an import. A changed
file, invalid signature or expired release prevents the write. A name already
in use, including a similar spelling or archived name, returns
`profile_conflict`. A release without `profile.json` returns
`profile_unavailable`.

## Install selected profiles offline

A publisher can include a [gallery bundle](../proxies/gallery-bundle.md) with
`--asset profile_bundle ./entries.json` in [create](#prepare-a-release).
Supply a UTF-8 JSON array of 1–64 approved gallery entries. Workbench
checks every entry, including ones you leave out of the installation.
Duplicate IDs, equivalent names and duplicate settings invalidate the
whole bundle. For a graphical selection, use
[Desktop](#import-selected-profiles-in-desktop).

1. Obtain the public key, version and `CATALOG_SHA256` independently.
   Use an existing Workbench database as described [above](#install-one-verified-profile-offline).
   Review all entries first, without opening the workspace.

   ```sh
   proxy-workbench asset-catalog verify --directory ./assets/v7 --version 7 \
     --public-key-file ./publisher.pub --confirm-sha256 "$CATALOG_SHA256" --preview
   ```

2. Check the publisher and expiry. Compare names, maintainers, settings
   digests and targets in `preview.profile_bundle` with `profile_bundle.json`.
   Inspect the actual settings and choose only the approved entry IDs.
   Repeat `--profile-id` once per ID to preview this selection.

   ```sh
   proxy-workbench asset-catalog verify --directory ./assets/v7 --version 7 \
     --public-key-file ./publisher.pub --confirm-sha256 "$CATALOG_SHA256" \
     --db "$WORKBENCH_DB" --profile-id demo-public-api --profile-id demo-status-page --preview
   ```

3. Check `profiles_planned`, `applied: false` and the exact list in
   `profiles`. The list follows the order in the signed file. The separate
   `profile.json`, if present, stays out of the batch. Copy `install_sha256`
   to `INSTALL_SHA256` and repeat the same selection.

   ```sh
   proxy-workbench asset-catalog verify --directory ./assets/v7 --version 7 \
     --public-key-file ./publisher.pub --confirm-sha256 "$CATALOG_SHA256" \
     --db "$WORKBENCH_DB" --profile-id demo-public-api --profile-id demo-status-page \
     --install-profiles "$INSTALL_SHA256"
   ```

The importer checks the selection, release and local profile history again
before committing one transaction. A conflict with even one existing or
archived name blocks the batch. A failed write rolls back all new entries.
On `profiles_installed`, save the report with each new local `profile_id`,
its revision and the single `archive_sha256`. Your default stays unchanged.
No checks run.

### Undo the batch

To archive the entire batch, use the same release, database and gallery
IDs while the release is still valid. Compare the installed profiles
with your saved report and set `ARCHIVE_SHA256` to its `archive_sha256`.

```sh
proxy-workbench asset-catalog verify --directory ./assets/v7 --version 7 \
  --public-key-file ./publisher.pub --confirm-sha256 "$CATALOG_SHA256" \
  --db "$WORKBENCH_DB" --profile-id demo-public-api --profile-id demo-status-page \
  --archive-profiles "$ARCHIVE_SHA256"
```

Expect `profiles_archived`. History stays readable and archived names
remain reserved. A change to the profile library, even to an unrelated
profile, can invalidate the receipt. On `archive_plan_mismatch` or if the
release expired, review the saved IDs and archive individual profiles
manually as needed. Never roll back the whole database to remove a batch.

## Install or update the offline country database

For CLI installation, use a release containing the `geoip` asset. Workbench looks up country
codes for IP addresses in this file. The separate `geodata` JSON table
maps country codes to locales and time zones. Neither determines the
actual exit address of a connection.

Set `DATA` to your existing Workbench data directory. Keep the release
and key outside its `geoip` subdirectory. Use regular local files without
links in a directory you own, with group and other writes disabled.
On Windows use private storage and Python 3.13 or later. Close running
checks and avoid concurrent updates via Desktop or `update-geoip`.
Those direct downloads bypass signed release history.

1. Obtain the publisher's public key, version and catalog digest independently.
   Use `fetch` above or a local copy. For version 7, preview the exact change.

   ```sh
   proxy-workbench asset-catalog verify --directory ./assets/v7 --version 7 \
     --public-key-file ./publisher.pub --confirm-sha256 "$CATALOG_SHA256" \
     --data "$DATA" --preview
   ```

2. Check `geoip_planned`, `applied: false`, the publisher, expiry, version,
   `assets.geoip.sha256`, and the country, IPv4 and IPv6 counts in
   `preview.geoip`. Save `previous_sha256` for recovery. A null value means
   there was no previous database. Copy `install_sha256` to `INSTALL_SHA256`
   only after checking the destination and current database.

   ```sh
   proxy-workbench asset-catalog verify --directory ./assets/v7 --version 7 \
     --public-key-file ./publisher.pub --confirm-sha256 "$CATALOG_SHA256" \
     --data "$DATA" --install-geoip "$INSTALL_SHA256"
   ```

3. Check for `geoip_installed` and `applied: true`. New checks use
   `$DATA/geoip/dbip-country-lite.csv.gz` by default. Restart clients that
   have already loaded the old ranges. Status records `catalog-v7` as the
   release version. It does not certify the age or accuracy of the source data.
   Retain the report, including both digests, outside the data folder.

Repeat with a higher release number and the same key for each update.
The installer verifies the complete release again, checks the local plan,
saves the signed manifest and any prior database, then replaces the live
file in a single rename. Each version under `geoip/.signed-country` can
use up to one additional compressed database's worth of space. Protect
this history with the data folder. Removing or reverting local history
can defeat rollback protection. An unexpected database change or a
different publisher can prevent further signed updates.

If interrupted, verify the live file's SHA-256 against the saved report.
The database and its status metadata are replaced separately. Run the
preview again. If the new file is live and the previous status file is
unchanged, `metadata_only: true` offers to finish just the status update.
Use the new confirmation digest. The database and its backup stay in place,
and the repair preserves the database age. If the old file remains, repeat
the installation with the new preview digest.
`resume: true` permits a fresh confirmation for that exact unfinished release.
If the latest release is fully applied, use a newer release or recover the
previous database. A stale plan requires a fresh preview.

### Restore the previous country database

Use the version and manifest digest of the **latest installed release**
and the same trusted public key. The local backup remains usable after
the catalog expires, even without the original download.

```sh
proxy-workbench asset-catalog restore-geoip --data "$DATA" --version 7 \
  --public-key-file ./publisher.pub --confirm-sha256 "$CATALOG_SHA256" --preview
```

Check `geoip_restore_planned`, the range counts and the current digest.
Compare `previous_sha256` with your saved installation report. A backup
from before your first signed installation has only local provenance.
If the values match, copy `restore_sha256` to `RESTORE_SHA256`.

```sh
proxy-workbench asset-catalog restore-geoip --data "$DATA" --version 7 \
  --public-key-file ./publisher.pub --confirm-sha256 "$CATALOG_SHA256" \
  --restore-sha256 "$RESTORE_SHA256"
```

Expect `geoip_restored`. Recovery preserves the highest accepted release
number. A new installation still needs a higher number. If there was
no previous file, the command reports `geoip_backup_unavailable`.
Stop on a digest mismatch and recover from an independent trusted backup.

## Keep the selected Mihomo CPU build

Desktop and the CLI keep the selected CPU build by default. For a first
installation the default is `standard`. **After 3.2.0, from source**, you
can also choose the build in [Signed Mihomo core](#install-mihomo-in-desktop)
on a native x86-64 computer. Use `compatible` for older x86-64 processors
that may lack instructions required by `standard`. ARM64 computers,
including Macs running Desktop through Rosetta, use their native target
without an x86-64 selector. **Prepare updates** and the signed catalog
CLI still follow the default.

- In Desktop, compare the current target with the proposed target before
  approving. In the CLI, run `proxy-workbench vpn --data "$DATA" --status`. Look for
  `"cpu": "compatible"` alongside the base platform, such as `linux-amd64`.
- Check the full target, for example `linux-amd64-compatible`, and the
  archive name in Desktop or in the CLI reports `plan.core` for
  `prepare --core` and `core` for `update-core --preview`. Compare both
  SHA-256 values with your approved archive and executable.

Only builds that exactly match both the signed release and the installed
Workbench package for this OS and CPU can be selected. A missing or
different file never triggers an automatic switch. If the default is
unavailable, explicitly choose another matching build or obtain a suitable
release. Repair a damaged installation before switching builds.

**Switching CPU builds clears version rollback.** To switch back, repeat
the review and install the former build explicitly. If you prefer a local
archive, the [core installer](vpn-distribution.md) also accepts
`--cpu standard` or `--cpu compatible`.

## Install Mihomo in Desktop

1. Obtain the publisher's Ed25519 public key, catalog release number and
   SHA-256 of `catalog.json` independently of the mirrors. Save the public
   key as 64 hex digits in `asset-publisher.pub` in your current Workbench
   data folder. In the same folder, save `asset-mirrors.json` with exactly
   these three fields. Replace the sample number, digest and mirrors with
   your approved values. Use a positive integer of up to 15 digits, a
   64-digit lowercase hash and one to five distinct
   [public mirrors](#mirror-behavior) in priority order.

   ```json
   {
     "version": 7,
     "catalog_sha256": "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
     "mirrors": ["https://files.team.example/public/releases", "s3:your-backup-bucket"]
   }
   ```

   Use regular files without links. On POSIX, own both files and the data
   folder and disable group and other writes. On Windows use private
   storage with Python 3.13 or later. Keep these files in place through
   installation. The browser cannot supply mirrors, paths, files or keys.
2. Wait for checks to finish. In the owner window open **Sources and your
   own lists → Signed data releases → Signed Mihomo core → Review approved
   mirrors**. This reads the local settings offline. Compare the release,
   catalog hash, publisher fingerprint and ordered mirror addresses with
   your records. Check the full HTTPS host and path. If the default build
   is already cached, choose **Verify cached core offline** and skip to
   step 5.
3. On x86-64, if prompted, choose **Download signed release to check
   builds** and confirm the destinations. Each mirror you contact can see
   your IP address and the requested paths. This caches the entire signed
   release in `signed-assets`, including Mihomo metadata. The archive
   needs separate approval. With a cached release this review runs offline.
4. If **Mihomo build for this computer** appears, keep the default or
   select `compatible` or `standard`. Changing the choice replaces the
   earlier review. Check the proposed target, archive name, sizes and both
   hashes. Choose **Download or resume and verify** and confirm the
   destinations to cache the archive in `signed-core`. For an archive
   already on disk, choose **Verify cached core offline** with the desired
   build selected. Neither action installs it. After an interruption,
   review the mirrors again and select the same build to resume.
   The [CLI resume rules](#install-the-mihomo-core-from-signed-mirrors)
   also apply in Desktop.
5. Check the signed release, expiry, publisher, current installation,
   proposed version, [platform and CPU build](#keep-the-selected-mihomo-cpu-build),
   archive and executable sizes and hashes.
   Only the current Mihomo version pinned by this Workbench package can
   be installed. Choose **Install verified Mihomo core** and confirm the
   target version and executable hash. Desktop rechecks the signed release,
   archive and current selection offline before installing in the private
   `vpn-core` folder. It checks the approval before writing the executable
   and again before selecting it. Check the target next to the success
   message. This action never starts the core or applies other assets.

Each approval is single-use and lasts up to two minutes. Installation also
requires an unexpired release. A new review replaces the prior approval.
Changes to the mirror plan, key or active installation invalidate the
approval. Cancel a dialog to leave the installed core unchanged. Closing the
panel after confirming does not cancel an operation in progress. If you
lose the result, check the installed version with `vpn --data "$DATA" --status`
and repeat the offline verification before retrying. Avoid concurrent core changes.

## Install the Mihomo core from signed mirrors

Use this CLI workflow for the current core supported by your installed
Workbench package. Obtain the publisher's Ed25519 public key, the release
number and the SHA-256 of `catalog.json` independently of the mirrors.
Save the public key as 64 hex digits in `$DATA/asset-publisher.pub` in
your existing Workbench data directory. Use owner-controlled local storage
without links, with group and other writes disabled. On Windows use
private storage with Python 3.13 or later. Avoid concurrent core changes.

1. Set `CATALOG_SHA256` to the trusted digest. Replace the release number
   and buckets with your approved values. Preview downloads missing data
   into `$DATA/signed-assets/v7` and the archive into `$DATA/signed-core`.

   ```sh
   proxy-workbench asset-catalog update-core --data "$DATA" --version 7 \
     --confirm-sha256 "$CATALOG_SHA256" --preview --resume \
     --mirror gcs:your-first-bucket --mirror s3:your-backup-bucket
   ```

2. Check for `core_planned` and `applied: false`. Compare the publisher,
   expiry and catalog digest with your records. Check `current` for your
   existing installation and `core` for the [exact CPU build](#keep-the-selected-mihomo-cpu-build),
   Mihomo version, archive and executable sizes and SHA-256 digests.
   A mismatch with the local package prevents the archive request.
   Only the highest cached catalog release can authorize installation.
   To repeat the review offline, omit both mirrors and `--resume`.
3. After review set `INSTALL_SHA256` to `install_sha256` and confirm offline.

   ```sh
   proxy-workbench asset-catalog update-core --data "$DATA" --version 7 \
     --confirm-sha256 "$CATALOG_SHA256" --install-core "$INSTALL_SHA256"
   proxy-workbench vpn --data "$DATA" --status
   ```

Expect `core_installed`, `applied: true` and the verified version in
`current`. Confirmation rechecks the signed release, package pins,
downloaded bytes and local selection before invoking the
[standard installer](vpn-distribution.md#verification-and-rollback).
It neither starts the core nor applies other assets. If installation is
interrupted, inspect `--status` and repeat preview before confirming again.
A changed selection invalidates the plan.

After a connection failure or Ctrl+C during the archive transfer, repeat
step 1 with the same trusted values. The [release resume rules](#resume-an-interrupted-pair-download)
cover the catalog. For the archive, `--resume` keeps untrusted bytes in
a private `.part` file and their length and SHA-256 in a private `.resume`
file. Both belong to the exact signed catalog, platform and archive hash.
Desktop uses the same files after a new download approval. Workbench
rechecks the release and the saved bytes before requesting the remainder.
An expired release requires a new trusted catalog.

If Desktop closed after the last byte but before the archive entered
the cache, a complete `.part` file may have no `.resume` record. On a
confirmed retry, Workbench checks the archive and decompressed program
against the signed release and local pins before caching it. This takes
no archive request. An incomplete file without a record starts from
byte zero.

- When a mirror advertises `Accept-Ranges: bytes` and supplies a strong
  ETag, Workbench saves the validator and sends it as `If-Range` only
  to that mirror for that archive. A partial HTTP 206 response must
  return the same ETag. A missing or changed validator stops the attempt.
- If a validator is unavailable or the transfer moves to another approved
  mirror, Workbench can still request the remaining bytes using `Range`
  alone. Every 206 must match the exact remaining range and total size.
- HTTP 200 restarts from byte zero. If a mirror rejects a range with
  HTTP 416 and gives no conflicting size, Workbench makes one full
  request to that mirror within the existing timeout.
  `resume_offset` records the saved byte count at the start of the
  attempt, even if the server later restarts the transfer.

The complete archive and decompressed program must pass both size and
SHA-256 checks before installation. A mismatch stops the attempt and
leaves the current selection in place. Check the source before retrying.
To restart an incomplete transfer, omit `--resume`.
A cached complete file that fails verification blocks installation.
Check and isolate the damaged cache file before downloading a fresh copy.

## Prepare a release

Choose a new positive decimal version of up to 15 digits, without leading
zeros. Never reuse a number, including when renewing an expired release.
Supply one to eight files, at most one of each kind. JSON files use UTF-8.

| `--asset` kind | Accepted input | Published name | Maximum |
| --- | --- | --- | --- |
| `mihomo` | Current Workbench core manifest for the supported platforms | `mihomo.json` | 64 KiB |
| `geoip` | DB-IP Country Lite gzip CSV for offline lookup | `dbip-country-lite.csv.gz` | 64 MiB compressed |
| `geodata` | Country locale and time zone table following [exit-regions.json](../../proxy_workbench/data/exit-regions.json) | `geodata.json` | 1 MiB |
| `filter` | Nonempty compiled [domain blocklist](../vpn/domain-blocklist.md) | `filter.json` | 64 MiB |
| `profile` | One validated [profile gallery entry](../proxies/profile-gallery.md) | `profile.json` | 64 KiB |
| `profile_bundle` | [Gallery array](#install-selected-profiles-offline) of 1–64 entries | `profile_bundle.json` | 1 MiB |
| `source_bundle` | [Public source declarations](../proxies/source-bundle.md) | `source_bundle.json` | 256 KiB |
| `check_bundle` | [Declarative HTTPS checks](../proxies/check-bundle.md) | `check_bundle.json` | 256 KiB |

Clients that do not recognize a kind reject the whole release. Check client
support before including a bundle, GeoIP or Mihomo metadata.

For core delivery, add `--asset mihomo ./vpn-cores.json` to `create` using
the [manifest packaged with the matching Workbench version](../../proxy_workbench/vpn-cores.json).
Keep standard entries under `targets` and the optional baseline x86-64
entries under `compatible`. Older releases with only `targets` still work
for standard installations. Clients predating the `compatible` field
reject manifests containing it. Check client versions before publishing.
Publish the resulting `mihomo.json` with the other assets. Place each
unmodified compressed archive separately on the same approved mirrors
at [the standard core path](vpn-distribution.md#optional-public-mirrors)
`mihomo/<version>/<archive>`. Include the license and corresponding source
when redistributing the GPL-3.0 core. Workbench never uploads the archives.
A data-only `fetch` or `update-set` verifies the signed metadata and leaves
the archives alone.

Use `--asset geoip ./dbip-country-lite.csv.gz` with `create` to include
country ranges. Supply a single gzip member containing up to 128 MiB
and 2,000,000 unquoted ASCII rows of `first_ip,last_ip,CC` without a header.
Use uppercase country codes, numeric addresses of the same family, and
ascending nonoverlapping ranges within each family. `ZZ` rows are skipped
in lookups. At least one usable range is required. The installer applies
these checks to an existing database before saving a backup.
IP geolocation by [DB-IP](https://db-ip.com), CC BY 4.0.

Use a new output directory. In this example `publisher.seed` is an existing
private file containing the 32-byte Ed25519 seed as 64 hexadecimal digits.
Keep it outside the release. `--key-stdin` reads it through redirected
standard input or a pipe. Never put the seed on the command line.

```sh
proxy-workbench asset-catalog create --output ./release --version 7 \
  --public-key-file ./publisher.pub --valid-days 30 --key-stdin \
  --asset geodata ./regions.json --asset filter ./compiled.json \
  --asset source_bundle ./sources-bundle.json --asset check_bundle ./checks-bundle.json \
  --asset profile ./gallery-entry.json < ./publisher.seed
proxy-workbench asset-catalog verify --directory ./release --version 7 \
  --public-key-file ./publisher.pub
```

The default lifetime is 30 days, with a range of 1 to 90 days. `catalog.json`
records the publisher fingerprint, release number, issue and expiry times
(Unix seconds), byte counts and SHA-256 digests. `catalog.sig` is a detached
64-byte Ed25519 signature over `proxy-workbench/asset-catalog/v1`, one zero
byte and the exact manifest bytes. Both files and the original validated
data bytes are included in the release. No key is included.

Publish only material cleared for public redistribution. Copy the contents
of `release` unchanged into each mirror under `proxy-workbench/assets/v7/`.
The CLI does not upload files. Serve objects directly with no redirects or
HTTP content encoding. For catalog files, signatures and data objects, use
a single `Content-Length` for the exact size or chunked transfer encoding.
Sending both headers, or an unsupported transfer encoding, causes
`asset_mismatch` and stops the download. Never upload the private seed.

## Mirror behavior

Pass one to five distinct `--mirror` arguments in priority order. Each
argument approves that destination for this invocation. In Desktop, save
the same strings in [the local mirror plan](#install-mihomo-in-desktop)
and confirm the displayed list before downloading. A change to the list
requires a new review. A signed catalog cannot add mirrors.

- `gcs:BUCKET` and `s3:BUCKET` follow the
  [public bucket naming rules](vpn-distribution.md#optional-public-mirrors).
  Requests use HTTPS on `storage.googleapis.com` or `s3.amazonaws.com` with
  the bucket name in the path.
- `github:OWNER/REPO@COMMIT` uses [raw GitHub files](#use-a-direct-github-tree)
  from the exact commit, with no release API or access token.
- `jsdelivr:OWNER/REPO@COMMIT` selects a public GitHub repository at a
  full commit ID through [jsDelivr](#use-a-pinned-github-tree-through-jsdelivr).
  Put it first for primary delivery or after another mirror for backup.
- `https://host/path` selects a public, anonymous folder on your own HTTPS
  server. Use a lowercase ASCII DNS name with at least two labels and a
  nonempty path. Use only ASCII letters, digits, dots, underscores, hyphens
  and tildes within path segments. The entire URL may contain up to 512
  characters. Omit the port, credentials, query, fragment and trailing slash.
  Empty segments, `.`, `..`, percent escapes and IP literals are rejected.
  Keep secrets out of the path. Desktop displays the full address.

For example, replace the reserved example host with your own and use a
catalog digest obtained independently. A bucket can back up your server.

```sh
proxy-workbench asset-catalog fetch --version 7 --public-key-file ./publisher.pub \
  --cache ./assets --confirm-sha256 "$CATALOG_SHA256" \
  --mirror https://files.team.example/public/releases --mirror s3:your-backup-bucket
```

For this example, serve the signed files under
`/public/releases/proxy-workbench/assets/v7/` and the matching compressed
core under `/public/releases/mihomo/<version>/<archive>`. Use the same
mirror arguments with `update-bundles`, `update-set` or `update-core` during
preview. Installation and selection still require separate offline approval.

For a custom HTTPS root or any mirror in a list containing GitHub or jsDelivr,
Workbench resolves the exact DNS name before each request. It rejects
the whole answer if any address is private, special-use
or a blocked metadata endpoint. It connects directly to a checked address
on port 443 and verifies the TLS certificate for the approved name. A
refused destination or invalid certificate stops the operation with
`download_refused`. Mirrors see the requesting IP and object paths.
Workbench sends no cookies, credentials or local file paths.

A connection failure, timeout or unavailable object can advance the
request to the next approved mirror. Workbench starts the next file on
the last working mirror. If necessary it continues through the list and
returns to earlier mirrors, with one pass per file. For example,
the backup can supply GeoIP and the first mirror can supply a filter missing
from the backup. A new invocation starts at the top of the list. All requests
in one attempt share a 120-second download budget. A blocking DNS lookup
may delay return.

If a data transfer ends early after the server advertised the exact signed
size, Workbench requests that file from byte zero on the next mirror.
[Resumable previews](#resume-an-interrupted-pair-download) can continue
the file by byte range on a later attempt with the same mirror.
[Mihomo archives](#install-the-mihomo-core-from-signed-mirrors) can
also resume across approved mirrors. The first authenticated manifest
governs every file, including those from a backup. Redirects, unsolicited partial content,
invalid signatures, unexpected file types, wrong versions, conflicting
sizes or SHA-256 mismatches stop the operation. Only a fully
verified release becomes visible at its final path.

### Require an existing personal tunnel for the last mirror

**After 3.2.0, from source.** Add `tun+https://HOST/PATH` as the last
mirror in a local asset or installer plan. Use a public HTTPS folder you
control. A GitHub tree, CDN or bucket shorthand cannot follow `tun+`.
One tunnel entry may accompany up to five ordinary mirrors. Omit the
ordinary mirrors to require a tunnel for every file. For example, to
fetch a signed release through the existing tunnel only, run

```sh
proxy-workbench asset-catalog fetch --version 7 --public-key-file ./publisher.pub \
  --cache ./assets --confirm-sha256 "$CATALOG_SHA256" \
  --mirror tun+https://downloads.team.example/releases
```

An ordinary mirror follows the operating system's routing table, including
an active default VPN. It can expose your direct IP. A final `tun+https`
entry does not protect earlier entries. The owner must approve this
route explicitly. For each file it stays last, even if it worked for
the previous one. Normal TLS, signature, digest, version, expiry and
installation controls continue to apply.

Workbench requires an already running personal tunnel with both default
routes. It checks the operating system before resolving the name, checks
the specific destination and binds the HTTPS socket before connecting.
It checks the selected interface again before TLS and HTTP. Failure to
verify a route or bind the socket stops the download with `download_refused`.
Review the installed tunnel and its permissions before trying again.
This action never starts a VPN, changes routes or retries a tunnel-only
URL as an ordinary mirror.

- Linux checks the active Workbench system services and `pwbtun0`, then
  uses [SO_BINDTODEVICE](https://man7.org/linux/man-pages/man7/socket.7.html).
- macOS requires the installed service, a matching core and the same
  `utun` for both address families. It binds by system interface index.
- Windows checks the personal `pwbtun0` adapter and its best routes. It
  uses the Winsock interface index for [IPv4](https://learn.microsoft.com/en-us/windows/win32/winsock/ipproto-ip-socket-options)
  or [IPv6](https://learn.microsoft.com/en-us/windows/win32/winsock/ipproto-ipv6-socket-options).

The system resolver handles DNS separately. Interface checks do not prove
which recursive resolver or physical connection carries a query, independently
authenticate the VPN operator or verify firewall rules. A split tunnel without
both default routes does not qualify.

In an isolated Debian ARM64 guest with no external network adapter, the real
CLI downloaded and verified a four-component test catalog through the
installed personal TUN. After a simulated route loss, the installed service recovered the tunnel
on a new interface. The next download used the tunnel as the last mirror
for all six objects after ordinary HTTP 404 responses.
With the service stopped, a tunnel-only request was refused before reaching
the server. The macOS and Windows routes and socket options were tested
with simulated system responses. No public mirrors or real provider accounts
participated.

### Use a direct GitHub tree

**After 3.2.0, from source.** Prepare an immutable public tree with the
[same directory layout as jsDelivr](#use-a-pinned-github-tree-through-jsdelivr).
Use a full 40-character lowercase hexadecimal commit ID. Branch names,
tags, shortened IDs, extra paths and query strings in `github:` entries are
rejected before the request. Use ordinary files. Git LFS pointers and
release attachments cannot supply the bytes at these paths.

For example, the following ordered list can be used as `mirrors` in your
local asset plan or as five separate `--mirror` arguments. Replace the
examples with your own approved values.

```json
[
  "github:team/workbench-data@0123456789abcdef0123456789abcdef01234567",
  "jsdelivr:team/workbench-data@0123456789abcdef0123456789abcdef01234567",
  "https://downloads.team.example/releases",
  "s3:team-backup",
  "gcs:team-distribution"
]
```

Workbench requests `https://raw.githubusercontent.com/OWNER/REPO/COMMIT/proxy-workbench/assets/v7/catalog.json`
for version 7. The signature and files share its directory. The archive for
the core uses `/OWNER/REPO/COMMIT/mihomo/VERSION/ARCHIVE` on the same host.
GitHub can see the requesting IP and path. The direct host and CDN can
serve the same commit. A duplicate direct origin, including the equivalent
HTTPS spelling, is rejected. Each one needs your approval.
The asset plan file must fit in 4 KiB. Signed regional recommendations
retain their separate three-bucket limit.

A local HTTPS exercise used five synthetic origins. The first supplied
the signed manifest, the second its signature and the fifth a missing
component. The same approval prepared the Desktop installer and core
archive, without installing them. A changed commit invalidated approval.
An invalid signature stopped the run before any fallback. This exercise
did not contact the public providers.

### Use a pinned GitHub tree through jsDelivr

1. [Prepare the signed release](#prepare-a-release). In a public GitHub
   repository you control, commit the exact release files under
   `proxy-workbench/assets/v7/` at the repository root. For core delivery,
   include `mihomo/<version>/<archive>` in the same tree. Use regular files
   and preserve their bytes. GitHub Release attachments and Git LFS pointers
   do not supply those bytes at these paths.
2. Give recipients the full commit ID alongside the independently trusted
   version, public key and `catalog_sha256`. The commit selects a tree.
   Workbench still verifies the Ed25519 signature and the signed hashes.
3. Set `COMMIT` to the 40 lowercase hexadecimal digits and `CATALOG_SHA256`
   to the 64 lowercase hexadecimal digits. Replace the example owner,
   repository and backup bucket with your approved values.

   ```sh
   proxy-workbench asset-catalog fetch --version 7 --public-key-file ./publisher.pub \
     --cache ./assets --confirm-sha256 "$CATALOG_SHA256" \
     --mirror "jsdelivr:your-team/workbench-data@$COMMIT" --mirror s3:your-backup-bucket
   proxy-workbench asset-catalog verify --version 7 --public-key-file ./publisher.pub \
     --directory ./assets/v7 --confirm-sha256 "$CATALOG_SHA256"
   ```

Workbench requests the manifest from
`https://cdn.jsdelivr.net/gh/OWNER/REPO@COMMIT/proxy-workbench/assets/v7/catalog.json`.
The signature and data files use the same directory. jsDelivr sees your IP,
repository, commit and object paths. Keep a second mirror for objects the
CDN cannot serve. Reverse the two `--mirror` options to use jsDelivr as backup.

Use ASCII letters and digits with single interior hyphens for the owner
(up to 39 characters). Start the repository name with an ASCII letter or
digit and use ASCII letters, digits, dots, hyphens or underscores thereafter
(up to 100 characters total). Use the `jsdelivr:` form for `cdn.jsdelivr.net`.
Branch names, tags, shortened commit IDs, extra paths, query strings and
fragments are rejected. Update the commit in the CLI or Desktop Mihomo
mirror plan for each new release.
