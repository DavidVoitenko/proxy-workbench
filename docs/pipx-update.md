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
- Obtain a [signed offline delivery](offline-kit.md) whose app is a newer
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
