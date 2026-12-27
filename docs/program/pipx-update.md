# Local updates for an isolated pipx installation

`proxy-workbench pipx-update` prepares a second, private pipx environment
and switches a single launcher symlink after installation. The existing
environment stays in place. The command performs no in-place pip upgrade,
shell setup, browser launch or database migration. It is intended for a
dedicated POSIX pipx installation with one standard `proxy-workbench` entry,
no injected packages and no system site-packages.

## Required inputs

- Use the **existing trusted installation** to run this command. Supply
  the path to its public `proxy-workbench` symlink as `--entry`. Its target
  must be this process's pipx environment. Supply the actual existing
  Workbench data directory as `--data`.
- Obtain a [signed offline delivery](../proxies/offline-kit.md) whose app is a newer
  `proxy_workbench-VERSION-py3-none-any.whl`, together with the detached
  Ed25519 signature. The delivery must be compatible with the current
  verifier's pinned core inventory. The updater does not install the cores.
  The candidate must retain this updater and the standard console entry point.
- Use an independently trusted publisher public-key file and application
  SHA-256. Keep the public key and signature outside the delivery. Do not
  use a key supplied by an untrusted download. No private signing key is needed.
- Supply the complete local Python wheel kit for the candidate's exact
  runtime requirements and this Python interpreter, platform and CPU.
  Its trusted `lock_sha256` comes from the offline kit preparation step.
  The application signature alone does not authenticate third-party wheels.
  Direct URL dependencies are refused.
- Supply the absolute path and independently trusted SHA-256 of your
  installed pipx executable. Use a trusted pipx installation supporting
  the pip backend, `--skip-maintenance` and `--fetch-python never`. The
  executable digest covers the launcher file. The local interpreter,
  pipx installation and their libraries must already be trusted.

Keep a separate backup of application data and settings before switching.
Stop desktop, GUI and CLI writers, including other package managers.
Use a private, owner-controlled installation location with space for
another virtual environment, a local copy of the wheels and the previous
installation. Keep the data directory separate from the program files.

## Prepare a signed removable mirror

The owner can collect several releases in one offline directory. The
destination machine reads a local catalog without a GitHub account,
registry, HTTP service or network connection. No online fallback is
configured. The existing single-delivery commands remain available.

On the publishing computer, prepare each [offline delivery and its detached signature](../proxies/offline-kit.md#authenticate-the-complete-delivery-with-ed25519)
and the matching [Python wheel kit](../proxies/offline-kit.md#carry-the-python-dependencies-separately).
Use the application wheel digest and the dependency lock digest obtained
independently when approving those inputs. Each delivery and the catalog
must use the same publisher key. Keep the trusted public key outside every
delivery and the new mirror. Keep the private seed on the signing computer.

Choose a new directory under a trusted, writable parent. Supply one to eight
`--release` groups. Each group takes exactly five arguments in this order.

1. The signed delivery directory containing an application wheel and the
   complete pinned core kit.
2. Its detached Ed25519 signature file.
3. The dependency wheel kit directory for this release and target.
4. The application's 64-digit lowercase SHA-256.
5. The 64-digit lowercase SHA-256 of `requirements.lock`.

The example publishes two releases for seven days. The signing seed is
64 hexadecimal digits read from redirected standard input. It never belongs
in the arguments or on the transfer medium.

```sh
proxy-workbench pipx-update mirror-create \
  --mirror ./updates --public-key-file "$PUBLIC_KEY_FILE" --valid-days 7 \
  --release "$DELIVERY_A" "$SIGNATURE_A" "$WHEELS_A" "$APP_SHA_A" "$LOCK_SHA_A" \
  --release "$DELIVERY_B" "$SIGNATURE_B" "$WHEELS_B" "$APP_SHA_B" "$LOCK_SHA_B" \
  --key-stdin < ./private/publisher.seed
```

The publisher reads release metadata from the signed delivery, application
wheel and hash-pinned dependency lock. It copies the complete inputs into
numbered directories and checks the staged copies. It rejects duplicate
version and target pairs. The new directory is published without replacing
an existing one. Copy the entire `updates` directory to the recipient,
including `catalog.json`, `catalog.sig` and every release directory. Keep
the catalog digest from the receipt with the release records. The catalog
does not contain local source paths, pipx binaries or signing keys.

The catalog signature covers the ASCII prefix
`proxy-workbench/pipx-mirror/v1`, a zero byte and the exact canonical JSON.
The catalog binds the publisher, issue and expiry times, versions,
compatibility metadata, application and lock digests and each signed
delivery manifest. The validity window is 1–90 days, default 7. Both
computers need accurate clocks. Expiry is enforced using local time.
Offline verification cannot detect a newer catalog that has been withheld
while an older signed one remains valid.

## Select and apply from the mirror

Use the trusted installation on the receiving computer. Obtain the public
key independently. Point `MIRROR` at the transferred directory and run

```sh
proxy-workbench pipx-update mirror-check \
  --mirror "$MIRROR" --public-key-file "$PUBLIC_KEY_FILE"
```

This command performs no installation. It authenticates the catalog
and all listed delivery signatures and inventories. A changed, missing
or extra file stops the operation. It selects the highest strictly newer
compatible release using Python package version ordering. It checks the
Python interpreter, OS, CPU, schema constants and the local wheel set.
An incompatible target can be skipped. An integrity failure stops selection.
The selected dependency graph must match the application's requirements.

By default only stable versions qualify. To accept a preview, add
`--include-preview` to `mirror-check` and to both commands below. The
receipt reports the selected version, publisher fingerprint, target,
catalog SHA-256 and expiration in Unix seconds.

```sh
entry="$(command -v proxy-workbench)"
pipx_path="$(command -v pipx)"

workbench_mirror_update() {
  "$entry" pipx-update "$@" \
    --entry "$entry" --data "$DATA" --mirror "$MIRROR" \
    --public-key-file "$PUBLIC_KEY_FILE" \
    --pipx "$pipx_path" --pipx-sha256 "$PIPX_SHA256"
}

workbench_mirror_update review
# Save the returned plan outside the installation, then set PLAN to it.
workbench_mirror_update apply --plan "$PLAN" --confirm
```

Use the plan from `review`, not the catalog digest. The plan binds the
selected release, catalog, preview preference, installed launcher, data
and trusted installer. Do not mix `--mirror` with direct delivery flags.
Keep the medium available throughout preparation. Before switching, the
updater rechecks the catalog and media and requires an unexpired selection.
A refusal may leave a private candidate directory. The normal
[rollback](#failure-and-rollback) requires the saved plan and unchanged
workspace but no mirror, even after catalog expiry.

## Review and apply

Set the shell variables below to the reviewed local paths and trusted
hashes. The shell function passes the same inputs to both phases.

```sh
entry="$(command -v proxy-workbench)"
pipx_path="$(command -v pipx)"

workbench_local_update() {
  "$entry" pipx-update "$@" \
    --entry "$entry" --data "$DATA" \
    --delivery "$DELIVERY" --signature "$SIGNATURE" \
    --public-key-file "$PUBLIC_KEY_FILE" --app-sha256 "$APP_SHA256" \
    --wheelhouse "$PYTHON_KIT" --lock-sha256 "$LOCK_SHA256" \
    --pipx "$pipx_path" --pipx-sha256 "$PIPX_SHA256"
}

workbench_local_update review
```

Review reads the signed distribution, installed launcher, dependency lock
and data schema. It does not install or start the candidate. Existing
application locks are acquired without waiting. The JSON result names the
current and proposed versions, publisher fingerprint, interpreter target,
wheel count and digests. Keep the returned `plan` value outside the installation
for a possible rollback. After reviewing this exact plan, set `PLAN` to
that value and explicitly confirm.

```sh
workbench_local_update apply --plan "$PLAN" --confirm
```

Apply acquires the update, desktop, GUI and workspace locks and reconstructs
the plan from the current inputs. A changed plan requires another review.
An open SQLite journal, incompatible schema, unresolved installation
identity, failed signature or mismatched digest stops activation.

The selected wheels go into a new private sibling below the launcher's
directory. Pipx uses a separate home and bin directory, the existing
Python interpreter, local wheels only and disabled index access. The
updater compares installed application files with the signed wheel and
runs the new command with `--version` using an empty data directory.
Only then can it atomically replace the public launcher symlink.

The new environment remains under its separate pipx home. The original
pipx home's listing still describes the original installation. Do not
run a competing pipx upgrade, reinstall or uninstall against the shared
launcher. A failed preparation can leave a private `.pwb-pipx-*` directory.
Never remove one while the current launcher or a rollback depends on it.

## Failure and rollback

Before activation, a refusal leaves the active launcher untouched. If
activation fails after the swap, the updater attempts to restore the prior
link only while the link still points to its own candidate. It will not
overwrite a different intervening target. Neither environment is deleted.

For a separate rollback after successful activation, use the saved digest
of the plan that installed the currently active version.

```sh
"$entry" pipx-update rollback --entry "$entry" --data "$DATA" \
  --plan "$PLAN" --confirm
```

Rollback requires the original workspace identity, unchanged database
snapshot and previous launcher and Python module fingerprints. It switches
only the launcher. If the database has changed, preserve the current data
and use the appropriate verified backup before attempting recovery. The
updater cannot undo user data edits or repair an interrupted external
installer.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
