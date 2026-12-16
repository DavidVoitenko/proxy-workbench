# Signed regional check presets

An operator can distribute new check limits as a signed local file. The
recipient selects a country explicitly. The tool does no location lookup,
starts no check, and makes no network requests. A preset cannot set a target,
proxy, DNS resolver, tunnel, route, header or command.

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
values under `options`. The warning is plain display text. Never evaluate it
as code or pass it to a shell. The command writes one JSON object to stdout.
Exit 0 means success. Exit 2 returns a fixed error such as
`{"error":"revision_not_newer"}`.

In Python, call `region_presets.show(data, country, public_key, language="en")`
for review and `region_presets.select(data, country, public_key, confirmed=True,
language="en")` for use. Refusals raise `PresetError` with a fixed `.code`.
No country, language or profile fallback is applied. The optional `now`
argument exists for deterministic tests.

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

Use a separate offline signing tool. Sign `region_presets.signing_bytes(payload)`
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
