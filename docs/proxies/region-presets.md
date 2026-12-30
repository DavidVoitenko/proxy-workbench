# Signed regional check presets

An operator can distribute new check limits as a signed file locally or
through approved HTTPS mirrors. Only `update --mirror` with `--allow-download`
and either `--preview` or `--confirm` contacts a mirror. The recipient selects a country
explicitly. Preset commands never look up your location or start a check.
A preset cannot supply a target, proxy, resolver address, tunnel, route,
header or command. An optional [DNS Lab reference](#dns-lab-reference)
can name a locally approved DoT or DoH selection for a separate lab run.
A country can also recommend [asset mirrors](#choose-asset-mirrors-by-country).
For [subscriptions you select](../vpn/vpn-subscription.md#follow-signed-regional-updates),
it can restrict existing site rules and [exit protocols](#limit-exit-protocols)
on approved links or select an approved DNS Lab profile for clients on this computer.
Changing the local download order requires explicit approval, either on its
own or [together with the check and DNS Lab settings](#prepare-a-country-for-checks-assets-and-dns-lab).

## Review and install

Obtain the operator's 32-byte Ed25519 **public** key separately from the
package. Verify its fingerprint with the operator through a trusted channel.
The examples use `PUBLIC_KEY` for the resulting 64 hexadecimal characters.
Do not use a key supplied by the file itself.

```sh
python -m proxy_workbench.region_presets verify release.json --public-key "$PUBLIC_KEY"
python -m proxy_workbench.region_presets install release.json --data ./data --public-key "$PUBLIC_KEY" --confirm
python -m proxy_workbench.region_presets show --data ./data --public-key "$PUBLIC_KEY" --country DE --language en
```

`verify` checks the whole file, signature and validity period without storing
it. `install` requires confirmation and a strictly newer revision. Both return
the schema, revision, issue and expiry times and sorted country codes.
`show` displays the complete selected check profile and its warning before
you approve its use. For example, an installed DE preset might reference
the built-in `standard` request profile.

```json
{
  "country": "DE",
  "revision": 7,
  "expires_at": 1800086400,
  "warning": "Review the rate limit before checking your service.",
  "options": {
    "timeout": 8,
    "rate": 25,
    "workers": 16,
    "max_bytes": 65536,
    "request_profile": "standard"
  }
}
```

To select that country for a check, review the warning and explicitly confirm.

```sh
python -m proxy_workbench.region_presets select --data ./data --public-key "$PUBLIC_KEY" --country DE --language en --confirm
```

`select` verifies the installed release again and returns the same JSON
shape as `show`. It never persists an active country. The caller should compare
the revision with the one reviewed, stop on a change and apply only the five
values under `options` to a scan. If present, `dns_lab` appears alongside
`options`. To query that selection, [run DNS Lab](../vpn/dns-lab.md#run-a-regional-dns-selection)
with its own approval. The warning is plain display text. Never evaluate it
as code or pass it to a shell. The command writes one JSON object to stdout.
Exit 0 means success. Exit 2 returns a fixed error such as
`{"error":"revision_not_newer"}`.

In Python, call `region_presets.show(data, country, public_key, language="en")`
for review and `region_presets.select(data, country, public_key, confirmed=True,
language="en")` for use. Refusals raise `PresetError` with a fixed `.code`.
No country, language or profile fallback is applied. The optional `now`
argument exists for deterministic tests.

## Prepare a country for checks, assets and DNS Lab

Use `prepare` when one installed country includes both `asset_mirrors` and
`dns_lab`. First [provision the asset plan](#choose-asset-mirrors-by-country)
with a different publisher key. Keep the signed file's SHA-256 from the
operator in `RELEASE_SHA`. For the example below, revision 7 names `office`.
Use the original device export, saved selection and CA from your
[DNS Lab comparison](../vpn/dns-lab.md#run-a-regional-dns-selection). Set
`OFFICE_BINDING` to the trusted digest you kept at that time. A digest read
from an untrusted copy of the selection cannot establish prior approval.

```sh
proxy-workbench region-presets prepare --data ./data --public-key "$PUBLIC_KEY" \
  --country DE --revision 7 --sha256 "$RELEASE_SHA" \
  --local-profile office personal-device.yaml selected-dns.json "$OFFICE_BINDING" \
  --ca-file lab-ca.pem
```

The offline preview writes nothing. For a private device export containing a
login, add `--confirm-credentials` to both commands. Use `--language ru` on
both to read the signed warning in Russian. Review the country, revision,
expiry, warning, both publisher fingerprints and the three effects.

- `options` returns the five check settings for the caller. No active country
  is saved and no scan starts.
- `dns_lab` identifies the signed name and transport. Workbench verifies the
  local binding to the device, loopback endpoint, transport and CA. This
  does not measure availability or change the profile. A later DNS Lab run
  still requires its own approval.
- Compare `previous_mirrors` with `plan.mirrors`. Approval replaces the
  **entire** asset mirror order while retaining `plan.version` and
  `plan.catalog_sha256`. An identical list stays in place.

To accept all three together, set `PREVIEW_SHA` to this `preview_sha256`.

```sh
proxy-workbench region-presets prepare --data ./data --public-key "$PUBLIC_KEY" \
  --country DE --revision 7 --sha256 "$RELEASE_SHA" \
  --local-profile office personal-device.yaml selected-dns.json "$OFFICE_BINDING" \
  --ca-file lab-ca.pem --confirm-plan "$PREVIEW_SHA"
```

Use the returned settings only on `applied` or `unchanged`. Workbench
rechecks the signed release, asset pins and DNS inputs under the regional
install lock. The only persistent setting it changes is `asset-mirrors.json`.
If validation or staging fails, the original plan remains in place. For
`plan_changed`, review the inputs again. For `lab_binding_mismatch`, check
the original local approval. Once the atomic replacement succeeds, a
`directory_sync_failed` warning means you should verify it after restart.
No download, DNS request, VPN activation or system network change occurs.

## Choose asset mirrors by country

First install the regional release and review the selected country with
`show`. Look for `asset_mirrors`. Independently provision the asset publisher
and [local asset plan](../development/asset-catalog.md#install-mihomo-in-desktop) in the same
data folder. Set `asset-publisher.pub` or use a [pinned build](../development/asset-catalog.md#build-a-wheel-with-a-trusted-asset-publisher).
The `asset-mirrors.json` file must contain the approved version, catalog
hash and current mirror list. Keep the
regional publisher key separate. If the workspace has `region-publisher.pub`,
the supplied regional key must match it.

### Compare and replace mirrors in Desktop

1. Open **Signed regional presets** under the scan parameters. Enter your
   country and regional public key, or leave the key blank to use
   `region-publisher.pub`. Leave the file empty and choose **Preview preset**.
   You can also start just after [installing a signed file](#import-a-signed-regional-update-in-desktop).
   A file under review shows its recommendation but cannot change mirrors.
2. If the installed country recommends mirrors, choose **Compare mirrors**.
   Check both lists in order, including any custom HTTPS or CDN destinations
   that would disappear. Verify the asset publisher fingerprint, catalog
   version, catalog SHA-256 and current plan SHA-256. If the lists already
   match, the app leaves the file untouched.
3. Choose **Replace mirror list** and confirm the entire replacement.
   Cancel to keep the current plan. Desktop rechecks the signed package,
   country, keys and local plan before writing `asset-mirrors.json`.
   If a file or selection changes, repeat the review. Both publisher keys,
   the approved version and catalog hash, and current and previous catalogs
   stay intact. No download or scan starts.

**Apply to form** works independently, including when the recommendation
or local asset plan is missing. **Undo changes** affects only the form.
To restore a previous mirror order, keep a copy of your approved plan.

### Compare and replace mirrors on the command line

```sh
proxy-workbench region-presets asset-mirrors --data ./data --public-key "$PUBLIC_KEY" \
  --country DE --language en
```

This offline preview writes nothing. Check the country, warning, revision,
expiry, regional `publisher_sha256` and `release_sha256`. Compare
`previous_sha256` with the SHA-256 of the current local plan file. Check
`asset_publisher_sha256`, `plan.version` and `plan.catalog_sha256` against
your asset approval. Review every entry in `plan.mirrors` in order.
The new list replaces **all** current destinations. No bucket is contacted
or tested for availability. To accept, copy the returned `preview_sha256`
into `PREVIEW_SHA` and repeat the same command with confirmation.

```sh
proxy-workbench region-presets asset-mirrors --data ./data --public-key "$PUBLIC_KEY" \
  --country DE --language en --confirm-mirrors "$PREVIEW_SHA"
proxy-workbench asset-catalog prepare --data ./data --data-set
```

`applied` means Workbench atomically replaced the local asset plan, preserving
its version and catalog hash. `unchanged` leaves an identical order in place.
For `plan_changed` or `changed_file`, repeat the preview and verify the
current values. For `directory_sync_failed`, verify the plan after restart.
A missing recommendation (`asset_mirrors_unavailable`), invalid signature,
expired preset, missing owner plan or rollback conflict prevents the change.

The second command reads the saved order offline. Review and approve any
[actual downloads](../development/asset-catalog.md#prepare-desktop-mihomo-and-data-in-one-run)
separately. The order also applies to asset preparation with `--core`. It
persists until changed explicitly, including after the preset expires.
Installing a regional update, selecting a scan preset or running a watcher
never changes it. Desktop installer mirrors and the mirrors used to obtain
the regional release stay separate.

## Transfer a signed DNS reference to another computer

On the sender, check the installed revision with `show`. To transfer
revision 8 with a DE [DNS Lab reference](#dns-lab-reference), choose
a **new** file outside the managed folders.

```sh
proxy-workbench region-presets export-dns --data ./data --public-key "$PUBLIC_KEY" \
  --country DE --revision 8 --output release.json
```

Check for `exported`. The file contains the exact signed schema 1 release,
including **all** countries, warnings and scan options. Removing entries
would invalidate the signature. Workbench adds no local server, CA, digest
of a local selection, credential or signing key. Copy only `release.json`
to local storage on the recipient. Convey `release_sha256` separately over
a trusted channel. Verify the publisher’s public key independently on both
computers. Compare `publisher_sha256` with the fingerprint of the raw key.

On the receiver, set `RELEASE_SHA` to the trusted file digest. Use the
existing Desktop data folder for a refresh. Review before installing.

```sh
proxy-workbench region-presets import-dns release.json --data ./data --public-key "$PUBLIC_KEY" \
  --country DE --sha256 "$RELEASE_SHA"
```

- `preview` writes nothing. Check the revision against the operator’s
  announcement, the validity dates, `warning`, `options` and the change
  from `previous_dns_lab` to `dns_lab`. Review the lists of country codes
  `added`, `removed` and `changed`. Installation updates the whole catalog.
- `release_digest_mismatch` includes changes to formatting alone.
  `invalid_signature` means verification with the trusted key failed.
  Stop and check the source. Never take a replacement key from the file.
  A missing reference, expired or future release, rollback or different
  file at the installed revision also stops import.
- To approve, set `PREVIEW_SHA` to `preview_sha256` from this review.
  This binds approval to the destination path, installed revision and
  digest, publisher, requested country and incoming release.

```sh
proxy-workbench region-presets import-dns release.json --data ./data --public-key "$PUBLIC_KEY" \
  --country DE --sha256 "$RELEASE_SHA" --confirm-import "$PREVIEW_SHA"
```

After an interruption repeat the command. `installed` means the release was
published. `unchanged` means the exact file is already current. For
`plan_changed`, review the new state first. If `storage_warning` is
`directory_sync_failed`, verify the installation again after restart.
Installation leaves existing client files intact. To use the signed
reference, [apply it with local approvals](../vpn/dns-lab.md#apply-a-transferred-release)
on the receiver. Installation alone cannot enable subscription updates.

## Automatic local updates

Put the operator’s signed files in an existing local directory, for example
`./updates`. Use a separate data directory for Workbench. Keep both paths on
local storage. The updater rejects URLs, UNC paths, `..` components and
symlinked directories. It cannot identify a network share mounted as a local
disk. Supply a trusted key independently as described above.

To import the highest valid revision that includes Germany, run once with
the following command. Omit `--country DE` to accept any country list.

```sh
proxy-workbench region-presets update --source ./updates --data ./data --public-key "$PUBLIC_KEY" --country DE --confirm
```

To update without a new Workbench release, keep this command running in
the foreground. It checks immediately and waits 60 seconds after each pass.
Use an integer from 1 to 86400 seconds. Press Ctrl+C to stop after the
current pass. On POSIX, SIGTERM also stops the watcher.

```sh
proxy-workbench region-presets update --source ./updates --data ./data --public-key "$PUBLIC_KEY" --country DE --confirm --watch 60
```

`--confirm` authorizes installation for the duration of this command.
Each installation replaces the entire available country list. The country
filter requires the new release to include every named country.
No checks start and no form fields change. Review the new release with
`show` or Desktop before applying it. Checks pinned to an earlier revision
require a new review. With `--source`, the watcher downloads nothing and
installs no service.

- Place up to 128 files ending in `.json` directly in the source directory.
  To avoid partial reads, finish writing a `.tmp` file before renaming it.
  The updater checks each signature, schema, country list and validity
  period. Names and modification times never determine the winner.
- Each pass writes one JSON line. On success, `status` is `installed` or
  `unchanged`. The latter means that the same signed settings were already
  installed. The summary includes `revision` and the number of `rejected`
  candidates, including files that lack any requested country.
- An empty or entirely unsuitable directory reports `no_matching_release`.
  Different signed settings at the highest eligible revision or a conflict
  with the installed revision report `revision_conflict`. Older revisions
  report `revision_not_newer`. These errors, excess files and failed writes
  before publication leave the installed file intact. The watcher retries
  on the next pass. An invalid source directory, unsafe store or bad
  invocation stops the command. A single failed pass without `--watch`
  exits with code 2.
- A `directory_sync_failed` warning means the new revision is already
  visible but the filesystem could not confirm durability. Check the disk
  and verify the installed revision again after a restart.

## Update several countries together

Repeat `--country` once for each country you need. Include your current
Desktop country to keep it available. For example, to keep Germany and
update the Netherlands in the same operation, run

```sh
proxy-workbench region-presets update --source ./updates --data ./data \
  --public-key "$PUBLIC_KEY" --country DE --country NL --confirm
```

One confirmation installs the highest valid signed revision containing
both codes. The same filter works with `--watch` and approved mirrors.
Codes are case insensitive. Repeating a code has no extra effect.
The updater never combines countries from different files. If every
candidate lacks at least one requested country, `no_matching_release`
leaves the previous catalog in place.

Check `revision` and `countries` in the result. The list covers the full
signed release. Countries you omitted can disappear if the operator
removed them. The CLI leaves the Desktop selection and form unchanged.
Review each new preset with `show` or Desktop before applying it.

## Preview a regional update

To see what would change before approving an installation, run

```sh
proxy-workbench region-presets update --source ./updates --data ./data \
  --public-key "$PUBLIC_KEY" --country DE --country NL --preview
```

The command selects the highest valid signed release containing every
country in `required_countries`. It checks the installed revision, including
expired releases, without creating a data folder or writing any files.
For an approved mirror, replace `--source ./updates` with
`--mirror gcs:your-first-bucket --allow-download` on both commands.
Each invocation downloads the file separately.

In the `preview` result, compare `previous_revision` with `revision` and
check `expires_at`. Review `added`, `removed` and `changed` across the **whole
catalog**, including countries outside your filter. Under `changes`, each
affected country has `before` and `after` check options. A missing country
has `null` on that side. The flags `warning_changed` and `dns_lab_changed`
indicate changes without printing warning text or local profile names.
A change to the recommended download order adds `asset_mirrors_changed: true`.
A change to [subscription restrictions](#subscription-restrictions) adds
`subscription_rules_changed: true`. Under `changes.DE.subscription_rules`,
compare `before` and `after`. For a [TCP port limit](#limit-tcp-destination-ports),
`denied_tcp_ranges` shows every excluded interval, including both endpoints.
A new revision can have identical country settings.

To approve the exact file, copy the reviewed `release_sha256` into
`RELEASE_SHA` and repeat the same country filters.

```sh
proxy-workbench region-presets update --source ./updates --data ./data \
  --public-key "$PUBLIC_KEY" --country DE --country NL --confirm --sha256 "$RELEASE_SHA"
```

The updater repeats selection and all signature, validity and revision
checks. A different winning file, even a formatting change, causes
`release_digest_mismatch`. Review again before approving. The digest
covers the incoming file only. If the installed catalog changed in the
meantime, repeat the preview to see the new comparison. Use `--preview`
and `--confirm --sha256` for separate single runs. For unattended updates,
continue using `--confirm --watch SECONDS`.

## Automatic remote updates

Obtain the operator’s public key and approved mirror roots independently.
Use the same data directory and key as for local updates. Supply up to
three distinct `--mirror` entries in priority order. For example, replace
the example server and backup bucket below to install a signed catalog
only if it includes Germany.

```sh
proxy-workbench region-presets update --mirror https://files.team.example/public \
  --mirror gcs:your-backup-bucket --allow-download --data ./data \
  --public-key "$PUBLIC_KEY" --country DE --confirm
```

Choose from these roots for a [preview](#preview-a-regional-update), one-time
installation or watch.

- `https://host/path` selects a public, anonymous folder on your HTTPS
  server. Follow the [asset mirror naming rules](../development/asset-catalog.md#mirror-behavior).
  Use a lowercase DNS name and a nonempty path. Omit the port, credentials,
  query, fragment and trailing slash.
- `github:OWNER/REPO@COMMIT` selects a public GitHub tree. For example,
  use `--mirror "github:your-team/regions@$COMMIT"` with the full 40-character
  lowercase hexadecimal commit ID. Workbench uses `raw.githubusercontent.com`
  directly and requires the `github:` form. A watcher stays on that commit.
  Restart with a newly approved ID to receive another revision from GitHub.
- `gcs:BUCKET` and `s3:BUCKET` use `storage.googleapis.com` and
  `s3.amazonaws.com`, respectively.

Only the listed roots are contacted. This command accepts neither
`jsdelivr:` nor `tun+https:` roots. The [bucket recommendations](#asset-mirror-recommendations)
inside a signed file remain separate and cannot add update sources.

Add `--watch 3600` to check immediately and then hourly in the foreground.
Use Ctrl+C to stop. For the lifetime of the command, `--allow-download`
permits HTTPS requests and `--confirm` permits installation.
Use either `--mirror` or `--source`. A successful pass prints the same JSON
as a local update with `rejected` set to zero. Review the installed revision
with `show` before applying any settings. The updater never selects a country
for you, starts a check or changes your network.

- Providers see your IP and the object path. The updater fetches the whole
  catalog and checks country requirements locally. Requests contain no
  credentials, country choice, public key or data directory.
- If the list includes a custom HTTPS root or GitHub, Workbench checks the
  DNS answers for each request, including bucket fallbacks. Any unsafe address
  stops the download. Workbench connects to a checked address on port 443 and
  verifies the certificate for the approved host.
- If a mirror is unavailable, the next approved mirror can serve the file.
  A pass shares a 120-second download budget. DNS resolution can delay return.
  Redirects, partial or encoded content, files larger than 256 KiB and failed
  signature or schema checks stop the command without trying a backup.
- The watcher retries unavailable downloads, timeouts, missing countries,
  expired or future releases and revision conflicts or rollbacks at the next
  interval. Every pass verifies the operator signature and checks the signed
  revision against the same local history as `--source`. A mirror can withhold
  a newer release. On first use, check the installed revision against the
  operator’s announcement before applying it.

**For operators**, sign the complete country list with
[`region-presets sign`](#operator-format). Publish the resulting file unchanged
at `proxy-workbench/assets/v1/region-presets.json` under each approved folder,
repository root or bucket. For the HTTPS example above, the request path is
`/public/proxy-workbench/assets/v1/region-presets.json`. The `v1` path identifies
the preset schema. Publish higher signed revisions at the same path and
share each new Git commit ID independently. Serve the file directly without
compression or redirects and keep the signing key offline.
Workbench provides no hosted buckets and uploads nothing.

## Apply a preset to the scan form

### Import a signed regional update in Desktop

Use a local JSON file and obtain the operator's Ed25519 public key separately.
Keep the signing key offline. No CLI, mirror connection or system update is
needed. Desktop never starts a check during import.

1. Open **Signed regional presets** under the scan parameters. Enter the
   two-letter country code you want to keep, for example `RU`, `IR`,
   `CN`, `TM` or `MM` if supplied by your publisher. If the new release omits it,
   installation stops. Review a different country explicitly to switch.
2. Enter the verified public key, or leave the key field empty if
   `region-publisher.pub` is already in the Desktop data folder.
   This optional file contains the 64 hexadecimal characters of the regional
   public key, with an optional final newline. Use a regular local file.
   When present, it must be valid and any manually entered key must match.
   Desktop checks it again at confirmation. The regional key is independent
   of the application update key.
3. Select the local signed JSON file (up to 256 KiB) and choose **Review
   signed file**. Only the contents go to the local app. Verify the publisher
   fingerprint (SHA-256 of the raw 32-byte key) and the file SHA-256 against
   the operator's announcement. To review the installed release instead,
   leave the file selection empty and choose **Preview preset**.
4. Check the installed and incoming revisions, expiry, and the added,
   removed and changed countries. Open **Compare settings by country**
   for differences from the installed catalog. The comparison flags changes
   to warnings, DNS Lab references, subscription restrictions and recommended asset mirrors. DNS approval
   and [mirror replacement](#compare-and-replace-mirrors-in-desktop) remain separate.
   Read the selected country's warning and compare the proposed timeout,
   request rate, worker count, response byte limit and request profile with
   the current form. The warning appears in Russian for the Russian
   interface and in English for other interface languages.
5. If you have enabled [signed subscription updates](../vpn/vpn-subscription.md#follow-signed-regional-updates),
   review **Signed updates**. The list covers active links that follow
   regional packages in this Desktop session, across **all**
   countries. Match the last eight characters of each grant ID, country,
   format and last prepared revision. The preview leaves subscriptions
   untouched and makes no requests to clients or DNS servers.
   - For signed rules on HTTPS and local links, check the positions of
     additional site blocks, destination ports and allowed exit protocols.
     The comparison uses the restrictions already accepted for
     the whole approved group, including devices that skipped a refresh.
   - For local DNS, measure and approve the new revision after installation,
     even when the transport stays the same. Keep the approved account,
     profile and CA.
   - If updates would pause, check the reason before installing. A missing
     country, incompatible site list, removed block or different DNS profile
     can prevent a refresh. Cancel to keep the current catalog. A paused
     link cannot fall back to a less restrictive profile.
6. Choose **Install package** and confirm the exact revision and digest only
   if you approve replacing the entire catalog. Cancel to keep the previous
   release. Desktop rechecks the file, signature, dates, selected country
   and installed catalog. It also checks the subscription list and
   restrictions again before publishing the file. If the file, catalog
   or subscription plan changed, choose **Review signed file** again.
   The revision must be strictly newer, even after expiry.
   The selected country stays in the panel and the country suggestions now
   reflect the installed package. No country preference is written to disk.
7. To check existing subscriptions against the installation, select
   **Choose subscriptions**. Select previously approved links and choose
   [Compare approved subscriptions](../vpn/vpn-subscription.md#compare-and-apply-an-installed-revision).
   Review what can advance now, what is current and what would pause.
   Confirm the group separately if you want to apply the installed revision
   immediately. Cancelling leaves existing automatic approvals in effect.
8. Choose **Apply to form** and confirm the country and revision. The app
   reopens the signed release and checks its digest and reviewed values.
   If the release or any of the five fields changed, preview again.

**Apply to form** affects only the current form. The target list, country filter,
connection timeout and system network settings stay unchanged. Save the
form or start a check separately. **Undo changes** restores the last five
values while those fields still match the applied preset. Editing another
field keeps that edit. Undo does not remove an installed release or change
settings already saved on disk.

## Run with a reviewed revision

The main CLI accepts the reviewed country, public key and revision for
`test`, `scan` and `run`. For example, to check your own existing collection
with revision 7, run the following command after reviewing the selected profile.

```sh
proxy-workbench scan --data ./data --url "$MY_SERVICE_URL" \
  --region-preset DE --region-key "$PUBLIC_KEY" --region-revision 7 --confirm-region
```

The check contacts the requested service. The command refuses to proceed
if the installed revision changed. Supplying `--timeout`, `--rate`, `--workers`,
`--max-bytes` or `--request-profile` alongside a preset is an error. The country
selects a set of check parameters. It does not filter the collection by exit
country or configure system networking.

## Limit a protected private search

**After 3.2.0, from source.** You can apply one installed country to one
[protected CLI search](quick-find.md#региональные-ограничения-для-защищённого-плана).
Use an active private collection of your own approved entries and a saved
HTTPS profile. Review the installed revision and its warning first. This
example assumes DE revision 7 and a matching request profile.

```sh
proxy-workbench region-presets show --data ./data --public-key "$PUBLIC_KEY" --country DE --language en
proxy-workbench quick-find --data ./data --collection "$COLLECTION_ID" \
  --profile "$PROFILE_ID" --profile-revision 1 --want 3 --max-items 5 \
  --workers 2 --rate 5 --max-requests 32 --max-bytes 32768 --deadline 60 \
  --plan ./regional.plan --pause-on-interruption --plan-only \
  --region-preset DE --region-key "$PUBLIC_KEY" --region-revision 7 --confirm-region
```

The second command saves the fixed queue offline. Verify `region.warning`,
`region.expires_at` and the publisher and release SHA-256 values. Compare
the signed `region.options` with `region.effective`.

- Workers and request rate can only decrease from your CLI limits. The
  goal and request budget can further reduce parallelism.
- Timeout and body size per response can only decrease from the saved
  profile. The CLI `--max-bytes` is a separate **total** allowance. The
  request count, total bytes and time budget still cover the whole queue.
- The HTTP request profile must match. A mismatch or a response rule
  requiring more body bytes than permitted stops plan creation. No target,
  protocol, country filter, DNS setting, mirror or saved profile is changed.

To start, or to continue after an interruption, approve the **same**
selection again. Omit `--plan-only` from the creation command only if
you want the checks to start immediately.

```sh
proxy-workbench quick-find --data ./data --resume ./regional.plan --json \
  --region-preset DE --region-key "$PUBLIC_KEY" --region-revision 7 --confirm-region
```

All four options are required together each time. The key must also match
`region-publisher.pub` if present. Workbench verifies the signature, validity
and approved release again before new requests. A changed or expired
release stops further dispatch. Previously spent requests remain charged.
For `revision_changed` or `region_policy_changed`, review the current release
and create a new plan if you wish to use it. A new revision cannot replace
the approval inside an existing plan. Old plans cannot gain a preset through
`--resume`. No `--advance`, background update or automatic retry is enabled.

## Operator format

The following example shows the unsigned payload. It uses synthetic Unix
timestamps. Set real issue and expiry times before signing a release.

```json
{
  "schema": 1,
  "revision": 7,
  "issued_at": 1800000000,
  "expires_at": 1800086400,
  "countries": {
    "DE": {
      "warning": {
        "en": "Review the rate limit before checking your service.",
        "ru": "Перед проверкой своего сервиса сверьте лимит запросов."
      },
      "options": {
        "timeout": 8,
        "rate": 25,
        "workers": 16,
        "max_bytes": 65536,
        "request_profile": "standard"
      }
    }
  }
}
```

To sign the file on the operator's offline computer, supply a 32-byte Ed25519
seed encoded as 64 hex characters on standard input. Use a dedicated signing
key outside the workspace. The public key must match. The output path must
be new. This command rejects unknown settings before signing.

```sh
proxy-workbench region-presets sign settings.json --output release.json \
  --public-key "$PUBLIC_KEY" --key-stdin < "$PRIVATE_SIGNING_KEY_FILE"
```

If using a separate signing tool, sign `region_presets.signing_bytes(payload)`
with Ed25519. The bytes are the ASCII prefix `proxy-workbench-region-presets-v1`,
one zero byte and UTF-8 encoded JSON produced by Python's
`json.dumps(payload, sort_keys=True, separators=(',', ':'), ensure_ascii=False,
allow_nan=False)`. Add the resulting 64-byte signature as a top-level
`signature` field using standard padded Base64. Never distribute a private key.

- The complete file must be a regular UTF-8 JSON file of at most 256 KiB.
  Duplicate keys, extra fields or any invalid country entry reject the entire file.
- Revisions are positive integers up to 9,007,199,254,740,991. Use positive
  integer Unix seconds. A release applies at `issued_at` and expires exactly
  at `expires_at`.
- Use uppercase ISO 3166-1 alpha-2 codes from the installed `tzdata` table.
  Supply both English and Russian warnings of 1–400 printable characters,
  without surrounding whitespace or angle brackets.
- All five options are required. The four numeric values must be integers.

| Option | Allowed value |
| --- | --- |
| `timeout` | 1–60 seconds per request |
| `rate` | 1–100 request starts per second |
| `workers` | 1–128 concurrent checks |
| `max_bytes` | 1,024–1,048,576 bytes per response |
| `request_profile` | Existing built-in ID, currently `workbench`, `standard` or `minimal` |

### Subscription restrictions

Agree on one ordered list of exact site rules with the owner. Optionally add
the following field inside a country entry, alongside `warning` and `options`.
Older versions that reject unknown fields need a package without this field.

```json
{"subscription_rules":{"count":3,"block":[1,3]}}
```

In this example, selected HTTPS subscriptions must already have three rules.
The first and third must allow their sites. The delivered profile rejects
both sites and leaves the middle rule unchanged. Count from one in the
original policy, excluding the automatic UDP and final rejection rules.
Use an integer `count` from 1 through 256 and a strictly increasing list
of unique integer positions within that range. An empty list adds no
blocks. The signed field cannot contain domains, addresses or actions.

Use the existing signing and installation commands. Verify the warning,
country, positions and publisher fingerprint, then
[approve the intended subscriptions](../vpn/vpn-subscription.md#follow-signed-regional-updates).
For example, the next signed revision could use `"block":[1,2,3]`.
Keep all previous blocks. Removing one pauses delivery to that group.
The [local updater](#automatic-local-updates) can install subsequent
packages without an application release. Clients request their existing
links on their own schedules. Neither installation nor a client request
reports the chosen country, site list or device identity to the publisher.

#### Limit TCP destination ports

For a full Clash (Mihomo) or sing-box profile, add `allowed_ports` to
the signed rules for the country. For example, with three approved sites,
this keeps the first site blocked and limits the others to TCP port 443
if the owner already allows them.

```json
{"subscription_rules":{"count":3,"block":[1],"allowed_ports":[443]}}
```

Use up to 32 unique integers from 1 to 65535 in increasing order. An empty
array blocks every destination. Omitting the field preserves the original
site-only behavior until the group accepts a port limit. The limit applies
to the **destination** on each allowed site. It cannot change a proxy
address, proxy port, credential or selected exit. UDP and unlisted sites
stay blocked. The client must retain all profile rules. A port number
alone does not verify the protocol used by the site.

1. [Sign the release](#operator-format) and place the signed
   file in the local updates folder. In Desktop, choose **Review signed file**
   to see the before and after lists in the country comparison and the
   affected HTTPS subscriptions. A change to ports alone also requires
   review. Check the port list again in the confirmation. The same
   information for the signed files is available from the CLI.

   ```sh
   proxy-workbench region-presets update --source ./updates --data ./data \
     --public-key "$PUBLIC_KEY" --country DE --preview
   ```

2. Check the revision, site positions and `changes.DE.subscription_rules`.
   In this example the denied TCP ranges are `[[1,442],[444,65535]]`.
   `would_relax: true` flags a removed block, widened port list or removed
   restriction compared with the installed package. The CLI compares files
   offline. Each active group can have stricter limits.
3. If the changes match your intent, set `RELEASE_SHA` to the reviewed
   `release_sha256` and install the exact package.

   ```sh
   proxy-workbench region-presets update --source ./updates --data ./data \
     --public-key "$PUBLIC_KEY" --country DE --confirm --sha256 "$RELEASE_SHA"
   ```

4. [Enable signed updates](../vpn/vpn-subscription.md#follow-signed-regional-updates)
   for activated HTTPS links with identical approved site rules. Local
   links also need a signed [protocol list](#limit-exit-protocols).
   Existing followers check the installed release on their next refresh.
   Check the resulting full profile in each client. An imported copy can
   survive revocation.

Each later accepted list must be a subset of the previous one. Removing
the list, adding a port or lifting a site block pauses delivery for that
group, even on a device that missed the last refresh. Installation can
still succeed for the rest of the catalog. A paused link returns an empty
`503` without an ETag. Publish a newer compatible release to resume.
To broaden permissions, revoke the affected links and approve new ones.

#### Limit exit protocols

Add `allowed_protocols` inside a country's `subscription_rules`. This example
blocks the first of three approved sites and requires every selected proxy
to use HTTPS, regardless of the destination port.

```json
{"subscription_rules":{"count":3,"block":[1],"allowed_protocols":["https"]}}
```

Use an array of unique, lowercase strings in this order, omitting any
protocols you wish to exclude.

```json
["http","https","socks5","socks5h"]
```

An empty array stops profile delivery for existing followers. Unknown
names, duplicates, extra fields or a different order invalidate the entire
package. Keep `count` and `block` even for a protocol-only change. The
signed list checks the owner's original proxy schemes. Clash and sing-box
both represent SOCKS5H as SOCKS5, so the file cannot guarantee where DNS
resolution takes place. HTTPS invitations still require HTTPS proxies.
An explicit nonempty `allowed_ports` list also requires HTTPS on every exit.

1. [Sign the release](#operator-format) and run the [local preview and
   confirmation](#limit-tcp-destination-ports). In
   `changes.DE.subscription_rules`, check `before`, `after` and
   `denied_protocols`. For the example, the excluded protocols are
   `["http","socks5","socks5h"]`. Adding a protocol or dropping the field
   sets `would_relax` when compared with an installed limit.
2. In Desktop, **Review signed file** shows the effect on active followers.
   A link with even one excluded exit will pause. Cancel before installation
   if that is unintended. **Install package** also shows the change in
   permitted protocols. Only the owner can [enroll existing links](../vpn/vpn-subscription.md#follow-signed-regional-updates).
3. Keep the same or a smaller list in later revisions. Once a client
   encounters a valid narrowing on refresh, the entire approved group
   retains that limit, even if the request had to stop. A later package
   cannot reallow an excluded protocol for those links. To change the
   selection or widen access, revoke the affected links and approve new ones.

Omitting the field leaves legacy packages unchanged. It cannot enroll
local links in signed site rules or remove a previously accepted protocol
limit. Older Workbench versions that reject new fields require a compatible
release before using this option.

### Asset mirror recommendations

Before signing, optionally add `"asset_mirrors": ["gcs:team-de", "s3:team-backup"]`
beside `warning` and `options` in a country entry. Use one to three distinct
public buckets in priority order. Each entry starts with `gcs:` or `s3:`.
Bucket names use 3–63 lowercase ASCII letters, digits or hyphens, beginning
and ending with a letter or digit. Never put credentials in a bucket name.
URLs, IP addresses, paths, access parameters, publisher keys and asset
version or hash fields are rejected. An invalid entry in any country rejects
the complete release. The field is optional in schema 1. Omit it for older
clients that reject unknown country fields.

### DNS Lab reference

Before signing, you can add the optional field
`"dns_lab": {"profile": "office", "transport": "dot"}` alongside `warning`
and `options` inside a country entry.

Agree on the profile name with the recipient. Use 1–32 lowercase ASCII
letters, digits or hyphens, beginning with a letter. The transport must
be `dot` or `doh`. Extra fields, paths and URLs invalidate the release.
Keep individual endpoints, files and fingerprints on the recipient’s machine.
Older Workbench versions that require exactly two country fields will reject
releases containing this extension. Omit it for those clients.

An update verifies and stores the signed reference without opening any local
profile. It grants no DNS permissions. After reviewing `region-presets show`,
the owner can [run the named selection](../vpn/dns-lab.md#run-a-regional-dns-selection)
with the exact revision and an independently retained binding. A profile
missing from the owner's list cannot run. A new release without the reference
disables this choice for subsequent regional runs. Desktop and scan commands
continue to use only the five check options.

To [prepare Desktop and Mihomo from the signed choice](../vpn/dns-lab.md#save-a-regional-choice-for-desktop-and-mihomo),
the owner must explicitly add `--save-desktop-pair INPUT DATA` and confirm
Mihomo's existing CA trust. DNS Lab verifies the current release again
before publishing the measured pair in a new `DATA/dns-lab` folder.
Installing, updating or expiring a preset never starts a client or changes
files already exported.

After reviewing a newer signed release, the owner can
[refresh the existing pair](../vpn/dns-lab.md#refresh-a-saved-regional-pair)
with `dns-lab run-region` and `--refresh-desktop-pair PREVIOUS_REVISION DESKTOP_BINDING`
in place of `--save-desktop-pair`. Keep the old revision and Desktop binding
independently. The command verifies the old pair, requires fresh local
approvals and tests the new loopback selection before exchanging both
profiles together. This requires macOS or Linux with atomic directory exchange.
The local and mirror watchers have no permission to refresh these files.

For a **local Mihomo subscription**, first use
[Desktop measurement and publication](../vpn/dns-lab.md#apply-a-signed-revision-in-desktop)
with one checked file-vault account. In that unlocked session,
[bind the measured revision to the link](../vpn/vpn-subscription.md#deliver-a-measured-regional-dns-revision-to-local-mihomo)
through the owner API. Each newer revision needs fresh measurement.
Repeat the link confirmation by default, or separately
[enable updates for selected links](../vpn/vpn-subscription.md#follow-signed-regional-updates).
The existing URL pauses delivery while
the installed release or saved pair differs from the approval. Keep the
same country and publisher and refresh the link in Mihomo after approval.

For a private sing-box selector, [export or refresh the regional profile](../vpn/dns-lab.md#update-a-regional-sing-box-profile)
with `dns-lab export-region-sing-box`. It reuses a saved local selection
offline. Each new signed release requires a new preview and confirmation,
even if the reference stays the same. Keep the old selection and binding
to replace only an exact previous export with `--refresh-from`. This is a
local file update on each device. The watcher only installs the catalog.

## Rollback protection

Installations are serialized in the private `region-presets` subdirectory of
the chosen data folder. Each verified release is flushed to a temporary file
and atomically renamed to a filename containing the revision and file digest.
The highest installed revision sets the floor even after expiry. Earlier files
are retained. A damaged latest file, a changed signing key or an expired
release stops selection instead of falling back to an older preset.

All readers must use the same persistent data directory, trusted public key
and a reliable clock. This local revision check cannot detect deletion or
restoration of the entire store by someone with write access. Back up the
directory with the rest of the Workbench data. Changing operator keys
requires a separately reviewed migration.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
