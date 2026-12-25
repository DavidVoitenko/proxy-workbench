# Check an installation

Run the command from the environment where Proxy Workbench is installed. Put `doctor` first so the check can start even when a required third-party package is missing.

```sh
proxy-workbench doctor
proxy-workbench doctor --json
proxy-workbench doctor --port-details --json
python -m proxy_workbench doctor --data ./data
```

The Windows console build accepts `proxy-workbench-cli.exe doctor`. The command does not start the desktop app. It runs locally by default and reports each problem with a short action. Exit code 0 means all requested checks passed, 1 means at least one check failed, and 2 means invalid command syntax.

For launch failures, see [when the application does not start](#when-the-application-does-not-start) and [builds without a console](#builds-without-a-console).

## Plan an upgrade of a stopped database

**After 3.2.0, from source.** Before running the new application on your
usual data folder, close Desktop, API servers and background writers.
Use a trusted copy of the new code and name the existing local profile
explicitly. A source checkout normally uses its own `data/`, even if
you change `HOME`. A portable copy accepts only its own data directory.

```sh
python -m proxy_workbench doctor --migration-plan --data ./work --json
```

The command reads the closed database in immutable mode. It takes the
existing workspace locks for the duration of the check. It creates no
locks, directories, database journals or port listeners. It does not run
the other Doctor checks. Omit `--json` for a short text report.

| Result | Next step |
| --- | --- |
| `current` | There are no migration steps for this build. No trial copy is made, even when requested. |
| `upgrade` | Review `schema`, `expected`, `steps` and `space`. Expect a fresh backup on the first real upgrade. The boundary step repeats the existing version. A rebuild may need space for a second database. |
| `newer_database` | Use a compatible build. If you need older data, [recover a verified backup](storage.md#recover-the-last-good-database-backup) into another directory. |
| `instance_running`, `pending_wal_changes`, `pending_changes` or `source_changed` | Finish open work and close the writers. Preserve all journals. Check the original profile again once it is stopped. |
| `pending_update` | Follow [the interrupted installation procedure](../development/update-preflight.md#first-launch-after-an-interrupted-installation). |
| `database_missing` or `folder_missing` | Check the profile path. This command never initializes a new profile. |
| `backup_refused` | Resolve the [sensitive data warning](storage.md#workbench-database-backups) before trying to copy the profile. |
| `insufficient_space` or `scratch_full` | Review `space` or `trial_space` and free space on the affected volume. Estimates use the initial SQLite space checks. Other writers, temporary files and storage quotas can change the outcome. |

`last_good` describes the first local backup that passed verification in
newest-first order. A null result means no usable backup was found.
`skipped_backups` counts rejected candidates seen during selection.
The report omits file names, paths, account details and row contents.
Run [backup verification](storage.md#verify-every-local-database-backup)
separately for a complete inventory.

### Try the migration on a disposable copy

Choose an existing private local directory outside the data folder.
On macOS and Linux use a directory owned by your account with mode 0700.
On Windows use a private directory on a fixed drive with an owner-only
or equivalent protected ACL. Keep the directory out of cloud sync.

```sh
python -m proxy_workbench doctor --migration-plan --data ./work --rehearse-in ./private --json
```

This option writes a temporary **unencrypted** copy of the scan database
and its pre-migration backup inside that directory. Workbench checks the
copy, runs the same migration code as startup, checks its backup, final
schema, SQLite integrity and foreign keys, then removes the trial files.
If the process is killed, keep any remaining `.pwb-migration-*` directory
private. It can contain addresses, schedules and measurements.

For a transition from schemas 18, 19 or 20 to 21, `trial.content_tables`
counts tables where all original fields and rows matched. The migration
journal is excluded because it records new steps. Earlier upgrades can
change the layout or consolidate rows. For those, `trial.identity_tables`
lists the tables checked for preservation of the original keys.
The trial excludes the separate personal vault, OS keyring, device settings
and installation of the program itself. Keep your own backups.

Exit 0 means the requested check passed, 1 means it was blocked and 2
means invalid arguments. Require a non-null `trial` with
`backup_verified: true` to confirm that a migration was rehearsed. A plan
by itself is a preview. Neither mode approves installation or changes the
source profile.

## Optional direct internet check

Only run this command if you want to contact Google directly. Spell out
`--check-internet` in full. You can omit `--json` for text output.

```sh
proxy-workbench doctor --check-internet --json
```

In addition to the local checks, the command asks the system resolver for
`www.google.com` and makes one HTTPS GET to
`https://www.google.com/generate_204` on port 443. The resolver can see
the name and Google can see your public IP address. This request bypasses
application and environment proxies. It uses no cookies, credentials,
installation identifiers or diagnostic report. It does not follow redirects
or retry. The certificate and hostname must verify.

The probe uses a five-second deadline for DNS, connection, TLS and response.
It expects HTTP 204 with no body. It reads at most 8 KiB for the response
headers and at most one more byte to detect unexpected content. It saves
neither headers nor body. A late DNS answer cannot start a connection.

JSON sets `internet_checked` to true when this check was attempted. The
`internet` entry in `checks` has the usual `ok`, `code`, `detail` and
`action` fields. Its `params` contain the fixed host and an HTTP status or
null. A failed check describes this one destination. Other sites and
connections through a proxy can behave differently.

| Code | What to check |
| --- | --- |
| `INTERNET_DNS` | DNS did not yield a public address for the host. Check the resolver. |
| `INTERNET_TIMEOUT` | The deadline expired. Try again later. |
| `INTERNET_CONNECT` | Check whether the network permits a direct connection to this host. |
| `INTERNET_TLS` | Check the device clock and trusted certificate authorities. |
| `INTERNET_RESPONSE` | The response did not match the expected empty 204. Check whether the network requires sign-in. |

`doctor --explain INTERNET_TLS` and other code lookups always stay offline,
even if the direct-check flag is present.

## Look up an error code

Pass one code from a job, the API, a startup message or a previous installation check. Put `doctor` first. The lookup works offline even if application dependencies are missing. It skips installation checks, reads no data folder or logs, and opens no network sockets. It never resumes or changes a job.

```sh
python -m proxy_workbench doctor --explain E_DATA_WRITE
proxy-workbench doctor --explain E_STATE_JOB_INTERRUPTED --json
proxy-workbench doctor --explain STARTUP_ADDRESS_IN_USE
proxy-workbench doctor --explain HTTP_429
```

For `E_DATA_WRITE`, check free space and write permissions before retrying. For a [CLI run](../automation/resume-collection.md), repeat the original command with the same options and data folder. For an [API job](../automation/api-checkpoints.md), inspect the original job ID and resume only a paused job. Issuing another run can duplicate work.

Set `PROXY_WORKBENCH_LANG=ru` or `PROXY_WORKBENCH_LANG=en` to override the terminal language. Codes stay the same in either language. With `--json`, standard output contains one object with `ok`, `code`, `title`, `action` and `internet_checked` (always false). Exit status 0 means the code was recognized. Unknown or malformed codes return status 2 and `UNKNOWN_CODE`, with a fixed message on standard error in text mode.

Pass only the code. Command arguments can appear in shell history. Keep credentials, URLs and logs out of the command.

With [port details](../gateway/port-diagnostics.md), matching saved assignments and requested ports appear in the report. Conflicting assignments produce exit code 1. The check does not identify other processes.

## Leftovers after an interrupted write or restore

After a crash, power loss or a killed process, ask for a count of files left by unfinished operations. The option needs an explicit data folder and never uses the default installation.

```sh
proxy-workbench doctor --data ./data --recovery
proxy-workbench doctor --data ./data --recovery --json
```

The check lists names and file metadata inside that folder, up to four levels deep and 20,000 entries. It never opens file contents, never follows a symbolic link and skips the `vault` folder. A data folder that is itself a symbolic link is refused. Nothing is deleted, moved or repaired. The only lock activity is a non-blocking shared probe on existing `*.lock` files, released at once.

Types reported, each with a count and advice:

| Type | Typical cause | Advice |
| --- | --- | --- |
| `sqlite_journal` | `-journal`, `-wal` or `-shm` next to a SQLite file | Keep it. Close all copies, start the app once, check again |
| `temporary_file` | `*.tmp` or staging file of an atomic write | The target was not replaced. Repeat the operation |
| `restore_temp` | `*.restore-tmp` from a file restore | Repeat the restore |
| `backup_snapshot` | `.pwb-snapshot-*` folder from a backup or restore | Repeat the backup or restore |
| `backup_unverified` | A database backup in `backups` without its manifest | Do not restore from it. Create a new backup |
| `interrupted_update` | `update-state.json.pending` without a receipt | Keep it for the update rollback |
| `system_proxy_journal` | An unfinished system proxy change | Keep it and accept recovery in the app |

Each file is classified as `active`, `recent` or `stale`. A held Workbench lock marks SQLite sidecars as active, because an open WAL database keeps them while idle. Files changed in the last 15 minutes, or stamped in the future, count as recent. Everything else is stale.

The `outcome` field summarizes the result:

- `clean`: nothing found. The check passes.
- `in_progress`: only active or recent files. An operation may still be running. The check passes. Retry later with the app closed.
- `interrupted`: at least one stale file. The check fails with exit code 1. Follow the advice per type.
- `incomplete`: the entry limit was reached and nothing stale was found. The check fails.
- `unavailable`: the folder is missing or a symbolic link. The check fails.

JSON output adds a `recovery` object with `outcome`, `ok`, `active`, `total`, `stale`, `recent`, `bytes`, `skipped`, `truncated`, `action` and `types`, plus `removed` (always 0). `skipped` counts symbolic links and unreadable entries. No names, paths or contents are printed. `--recovery` without `--data` is a syntax error with exit code 2.

A file can look stale if another program wrote it with an old timestamp, or if a Workbench command was paused for over 15 minutes without a lock. Treat the report as advice. Make a copy of the data folder before removing anything by hand.

## What the checks cover

- Python must be 3.11 or newer. The dependency check looks for installed modules and distribution metadata without calling keyring. It compares pinned versions from the checkout or installed wheel. Frozen packages can omit metadata, so a bundled module may have no reported version. Discovery does not test every module's runtime behaviour.
- The resource check parses the bundled JSON catalogs, service presets and API description. Desktop installations also need the local UI assets referenced by the start page, translations, demo and privacy files. The headless Docker image omits the desktop files.
- The data directory follows the usual application defaults unless you pass `--data`. The command writes a temporary probe only, using the nearest existing parent when necessary. It does not create a missing data directory or database. It reports available bytes and flags less than 1 MiB, the minimum workspace for initial schema creation. Upgrades and backups can require much more space.
- An existing Workbench database is opened read-only. The check compares the SQLite application ID and schema version, verifies key tables and requests `PRAGMA quick_check(1)`. The progress limit is approximately ten seconds. An incomplete check is reported as a problem. The command does not repair or migrate the database. Stop active workers and try again on a local copy if the check reports a busy database. Preserve the original and its journal files.
- The port check briefly binds IPv4 loopback sockets without listening or connecting. Defaults match the application, with a dynamic GUI port, API port 8765 and gateway port 8899. Use `--port`, `--api-port` and `--gateway-port` to test other choices. A running instance may already own the requested port. Port 0 asks the OS for a temporary free port. Reported ports are released when the check finishes.

The JSON output has `ok`, `checks` and `internet_checked`. Each check includes a stable name, status, code, details, suggested action and structured parameters. No database rows, credentials or data paths are printed. Internet access is tested only with `--check-internet`. For troubleshooting a completed scan, use `diagnose health` or `diagnose funnel` separately.

## When the application does not start

A launch without a command, `proxy-workbench gui` and `--no-desktop` print a short message instead of a Python traceback when the cause is known. The message names the problem, the next step and the matching `doctor` command, followed by a stable code:

| Code | Cause | What to do |
| --- | --- | --- |
| `STARTUP_DEPENDENCY_MISSING` | A required package (for example `httpx`, `keyring`, `cryptography`) cannot be imported | Reinstall the application in the same environment |
| `STARTUP_ACCESS_DENIED` | The system refused a file, folder or port | Check the data folder permissions or choose another `--data`; allow local ports |
| `STARTUP_ADDRESS_IN_USE` | A local port is already taken | Close the other copy or program, or pass `--port`, `--api-port` or `--gateway-port` |
| `STARTUP_DISK_FULL` | No space left on the data disk | Free space or choose another `--data` |
| `STARTUP_DATABASE` | SQLite could not open or migrate the database | Close other copies and retry; keep the database and its journal files |
| `STARTUP_DATABASE_NEWER` | The database comes from a newer version | Install that version or choose another `--data` |
| `STARTUP_DATABASE_FOREIGN` | The data folder holds another application's database | Choose another `--data` |

The message never repeats the error text, arguments, paths or credentials. If you launched with `--data`, the suggested command reminds you to pass the same option without printing its value. The exit code is 1, the same as an unhandled error before this change.

Other failures still end with a traceback, because they indicate a defect that needs a report. Help, `--version`, Ctrl+C and the codes returned by the desktop host are unchanged. Command-line verbs (`scan`, `run` and others) and the worker process of packaged builds keep their own messages. Set `PROXY_WORKBENCH_TRACEBACK=1` to see the original traceback for a known cause as well. With this setting no alert is shown either.

### Builds without a console

The Windows GUI build (`proxy-workbench-gui.exe`), `pythonw` and the macOS app started from Finder or the Dock have no console. For the known causes above they show the same text in a native alert: a Windows message box, or a macOS alert shown by `/usr/bin/osascript`. The alert includes the title, cause, action, `doctor` command and code. The message is passed to the system as plain data, not as part of a command or script. It is never run through a shell. An unanswered macOS alert closes after two minutes. The macOS app also writes the message to standard error. Launching the macOS executable from a terminal prints the message only.

The exit code stays 1. If the alert cannot be shown, for example on Linux without a console, the launch fails with the original error, as before this change. Unknown errors never produce an alert; they keep the normal crash path and its traceback. Command-line verbs and the worker process never show an alert.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
