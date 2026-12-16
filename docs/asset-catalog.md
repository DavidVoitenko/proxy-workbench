# Signed data releases from public mirrors

Use `asset-catalog` to distribute a numbered set of Workbench JSON files.
`create` and `verify` work offline. `fetch` downloads the exact release you
request into a private directory. None of these commands imports profiles,
enables a filter, modifies installed resources or adds a trusted key.

## Fetch a release

Obtain the release number and publisher's Ed25519 public key through a
trusted channel independent of the mirrors. Save the **public** key as
`publisher.pub` outside the cache, using 64 hexadecimal digits for the 32
raw bytes. Check the system clock. Substitute your approved bucket names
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

## Prepare a release

Choose a new positive decimal version of up to 15 digits, without leading
zeros. Never reuse a number, including when renewing an expired release.
Supply one to three UTF-8 JSON files, at most one of each kind.

| `--asset` kind | Accepted input | Published name | Maximum |
| --- | --- | --- | --- |
| `geodata` | Country locale and time zone table following [exit-regions.json](../proxy_workbench/data/exit-regions.json) | `geodata.json` | 1 MiB |
| `filter` | Nonempty compiled [domain blocklist](domain-blocklist.md) | `filter.json` | 64 MiB |
| `profile` | One validated [profile gallery entry](profile-gallery.md) | `profile.json` | 64 KiB |

Use a new output directory. In this example `publisher.seed` is an existing
private file containing the 32-byte Ed25519 seed as 64 hexadecimal digits.
Keep it outside the release. `--key-stdin` reads it through redirected
standard input or a pipe. Never put the seed on the command line.

```sh
proxy-workbench asset-catalog create --output ./release --version 7 \
  --public-key-file ./publisher.pub --valid-days 30 --key-stdin \
  --asset geodata ./regions.json --asset filter ./compiled.json \
  --asset profile ./gallery-entry.json < ./publisher.seed
proxy-workbench asset-catalog verify --directory ./release --version 7 \
  --public-key-file ./publisher.pub
```

The default lifetime is 30 days, with a range of 1 to 90 days. `catalog.json`
records the publisher fingerprint, release number, issue and expiry times
(Unix seconds), byte counts and SHA-256 digests. `catalog.sig` is a detached
64-byte Ed25519 signature over `proxy-workbench/asset-catalog/v1`, one zero
byte and the exact manifest bytes. Both files and the original validated
JSON bytes are included in the release. No key is included.

Publish only material cleared for public redistribution. Copy the contents
of `release` unchanged into each bucket under `proxy-workbench/assets/v7/`.
The CLI does not upload files. Serve objects directly with no redirects or
HTTP content encoding. Never upload the private seed.

## Mirror behavior

Pass one to three distinct `--mirror` arguments in priority order. The
[public bucket naming rules](vpn-distribution.md#optional-public-mirrors)
apply. Only `gcs:BUCKET` and `s3:BUCKET` are accepted. Requests use HTTPS
on `storage.googleapis.com` or `s3.amazonaws.com` with the bucket name in
the path. These providers see the requesting IP and object paths. Workbench
sends no cookies, credentials or local file paths.

A connection failure, timeout or unavailable object can advance the request
to the next approved bucket. All requests share a 120-second download budget.
A blocking DNS lookup may delay return. The first authenticated manifest
continues to govern every file, including those from a backup. Redirects,
partial content, invalid signatures, unexpected file types, wrong versions,
size or SHA-256 mismatches stop the operation. Only a fully verified release
becomes visible at its final path.
