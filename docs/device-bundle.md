# Prepare one private profile for several clients

`device-bundle` reads one local [Workbench device export](vpn-devices.md).
It previews each requested client format and writes complete profiles for
compatible targets after confirmation. By default it checks structure
without running any client. You can also ask locally installed clients
to validate the generated files offline. Neither mode starts a proxy
service or a subscription.

Use only a file you exported from Workbench and reviewed yourself. The
file cannot prove ownership, the current status of an account or whether
a grant has since been revoked. Supply `--confirm-owner` only if you still
have permission to use every access in the file.

## Preview

Choose a new directory under a trusted, existing local parent. For example,
to compare two sing-box versions with Clash and plain URI output, run

```sh
python -m proxy_workbench device-bundle \
  --input ./personal-device.yaml --input-format clash \
  --client sing-box@1.10.0 --client sing-box@1.14.0 \
  --client clash --client links \
  --output ./family-devices --confirm-owner --table
```

Each row gives the client, the input types it can represent, the rejected
record numbers with a reason and the proposed filename. Numbers start at
one in the input member list or the decoded URI lines. The selector itself
does not count as a member. One rejected record prevents that client's
file from being written. Compatible clients still get the whole selection.

Omit `--table` to receive JSON. The `clients` array contains
`supported_input_types`, `rejected_records`, `rejected`, `ready` and
`filename` for each target. `confirmation` is null if no file can be
prepared. The preview creates no directory. Its output excludes addresses,
rules, credentials, local paths and the profile contents.

## Check with installed clients

Use this mode when you have trusted local executables and independently
verified SHA-256 digests **of the executable files**. Use an absolute
path to each real file. Workbench rejects symbolic links and never
searches PATH, downloads a client or installs one.

```sh
python -m proxy_workbench device-bundle \
  --input ./personal-device.yaml --input-format clash \
  --client sing-box@1.14.0 --client clash \
  --check-client sing-box@1.14.0 /opt/clients/sing-box "$SING_BOX_SHA256" \
  --check-client clash /opt/clients/mihomo "$MIHOMO_SHA256" \
  --confirm-client-check --output ./checked-devices --confirm-owner
```

`--confirm-client-check` allows local programs to read candidate profiles
**even during preview**, including credentials if you explicitly retain
them. Use only a trusted program. A matching digest verifies the selected
bytes and cannot establish the publisher's identity. Supply one
`--check-client TARGET PATH SHA256` for every structured target in this
mode. URI lists (`links` and `base64`) always receive structural checks
only and cannot take a checker.

| Target | Workbench minimum | Checks |
| --- | --- | --- |
| `sing-box@VERSION` | 1.11.0 | `sing-box version` must match the requested release exactly. Then `sing-box check -c config.json` must succeed. |
| `clash` | Mihomo 1.19.35 | `mihomo -v` must meet the project baseline in the [core manifest](../proxy_workbench/vpn-cores.json). Then `mihomo -t -d . -f config.yaml` must succeed. |

Each structured row includes `client_check` with `program`,
`minimum_version`, `installed_version` and `status`. Only `passed` allows
that file to be written. `not_run` means the structural check refused it
first. Check the digest for `wrong_hash`, compare versions for
`version_too_old` or `version_mismatch`, and review the profile locally
for `invalid_config`. A timeout, unreadable version or unavailable
isolation also prevents that file from being written.

The checker runs a verified private copy with a clean environment and
network access blocked by macOS `/usr/bin/sandbox-exec` or Linux
`/usr/bin/unshare` with user and network namespaces. Both commands
have a five-second timeout each. Platforms without working isolation
can still use the default structural preview. Each check uses a temporary
directory (mode `0700`) with a private candidate file (mode `0600`).
Workbench removes it on return, discards diagnostics and only reports
the parsed version and status. A forced shutdown may leave temporary
files behind. Successful validation does not establish mobile import,
connectivity or DNS behavior.

## Write the reviewed bundle

Repeat the same command with the digest from the preview.

```sh
python -m proxy_workbench device-bundle \
  --input ./personal-device.yaml --input-format clash \
  --client sing-box@1.10.0 --client sing-box@1.14.0 \
  --client clash --client links \
  --output ./family-devices --confirm-owner --confirm "$CONFIRMATION"
```

The digest covers the input and destination paths, source bytes, credential
decision, requested targets and generated files. If the plan changes,
preview it again. In installed-client mode keep all checker arguments
when adding `--confirm "$CONFIRMATION"` to your preview command. The digest
also covers checker paths, executable digests and results. Workbench
repeats the checks before writing. The exporter stages the files privately, reads the source
again before publishing and refuses to replace an existing destination.
Keep both the original and the new files private. On POSIX, the input
must belong to the current user with no group or other permissions. The
output parent must belong to that user and exclude group and other writes.
New files use mode `0600` inside a `0700` directory.

By default the export omits credentials. If the input contains credentials,
the receiving device may need a separate login. To retain them, add both
`--include-credentials` and `--confirm-credentials` to the preview and the
write command. This writes reusable credentials in plaintext or reversible
encoding. Missing credentials cannot be reconstructed.

## Compatibility boundaries

Choose one input format and up to 16 distinct targets.

| Target | Output and limits |
| --- | --- |
| `sing-box@VERSION` | `sing-box-VERSION.json`. The personal selector uses rule actions. The project version gate currently accepts 1.11.0 through 1.15.0. |
| `clash` | `personal-device.yaml`. Workbench's JSON-compatible manual selector. No version claim for a particular Clash build. |
| `links` | `personal-device.txt`. Canonical UTF-8 proxy URIs with one entry per line. |
| `base64` | `personal-device-base64.txt`. The same URI list in reversible Base64. |

For `--input-format`, use `sing-box` without a version, `clash`, `links`
or `base64`. Only the Workbench manual `Personal` selector and its exact
destination rules are recognized for structured input. Arbitrary YAML,
additional listeners, per-site exit assignments, ambiguous duplicate
identities and unsupported policy shapes are refused. URI inputs must
use Workbench's canonical spelling and LF terminators.

- A structured profile always rejects UDP. Neither URI format can preserve
  that rule or a destination policy, so both URI targets are refused for
  structured input. An empty destination rule list still blocks every site.
- A URI list can contain `http`, `https`, `socks5` and `socks5h`. The
  structured renderers cannot encode the remote DNS marker in `socks5h`.
  The affected rows appear in the preview and the structured file is refused.
- Supported types refer to the supplied records. The default assessment
  covers structure only. Client import, DNS behavior, availability and
  network performance remain unknown in both modes.
