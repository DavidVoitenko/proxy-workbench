# Check an installation offline

Run the command from the environment where Proxy Workbench is installed. Put `doctor` first so the check can start even when a required third-party package is missing.

```sh
proxy-workbench doctor
proxy-workbench doctor --json
proxy-workbench doctor --port-details --json
python -m proxy_workbench doctor --data ./data
```

The Windows console build accepts `proxy-workbench-cli.exe doctor`. The command does not start the desktop app. It reports each problem with a short action. Exit code 0 means all local checks passed, 1 means at least one check failed, and 2 means invalid command syntax.

## Look up an error code

Pass one code from a job, the API, a startup message or a previous installation check. Put `doctor` first. The lookup works offline even if application dependencies are missing. It skips installation checks, reads no data folder or logs, and opens no network sockets. It never resumes or changes a job.

```sh
python -m proxy_workbench doctor --explain E_DATA_WRITE
proxy-workbench doctor --explain E_STATE_JOB_INTERRUPTED --json
proxy-workbench doctor --explain STARTUP_ADDRESS_IN_USE
proxy-workbench doctor --explain HTTP_429
```

For `E_DATA_WRITE`, check free space and write permissions before retrying. For a [CLI run](resume-collection.md), repeat the original command with the same options and data folder. For an [API job](api-checkpoints.md), inspect the original job ID and resume only a paused job. Issuing another run can duplicate work.

Set `PROXY_WORKBENCH_LANG=ru` or `PROXY_WORKBENCH_LANG=en` to override the terminal language. Codes stay the same in either language. With `--json`, standard output contains one object with `ok`, `code`, `title`, `action` and `internet_checked` (always false). Exit status 0 means the code was recognized. Unknown or malformed codes return status 2 and `UNKNOWN_CODE`, with a fixed message on standard error in text mode.

Pass only the code. Command arguments can appear in shell history. Keep credentials, URLs and logs out of the command.

With [port details](port-diagnostics.md), matching saved assignments and requested ports appear in the report. Conflicting assignments produce exit code 1. The check does not identify other processes.

## What the checks cover

- Python must be 3.11 or newer. The dependency check looks for installed modules and distribution metadata without calling keyring. It compares pinned versions from the checkout or installed wheel. Frozen packages can omit metadata, so a bundled module may have no reported version. Discovery does not test every module's runtime behaviour.
- The resource check parses the bundled JSON catalogs, service presets and API description. Desktop installations also need the local UI assets referenced by the start page, translations, demo and privacy files. The headless Docker image omits the desktop files.
- The data directory follows the usual application defaults unless you pass `--data`. The command writes a temporary probe only, using the nearest existing parent when necessary. It does not create a missing data directory or database. It reports available bytes and flags less than 1 MiB, the minimum workspace for initial schema creation. Upgrades and backups can require much more space.
- An existing Workbench database is opened read-only. The check compares the SQLite application ID and schema version, verifies key tables and requests `PRAGMA quick_check(1)`. The progress limit is approximately ten seconds. An incomplete check is reported as a problem. The command does not repair or migrate the database. Stop active workers and try again on a local copy if the check reports a busy database. Preserve the original and its journal files.
- The port check briefly binds IPv4 loopback sockets without listening or connecting. Defaults match the application, with a dynamic GUI port, API port 8765 and gateway port 8899. Use `--port`, `--api-port` and `--gateway-port` to test other choices. A running instance may already own the requested port. Port 0 asks the OS for a temporary free port. Reported ports are released when the check finishes.

The JSON output has `ok`, `checks` and `internet_checked`. Each check includes a stable name, status, code, details, suggested action and structured parameters. No database rows, credentials or data paths are printed. Internet access is never tested. For troubleshooting a completed scan, use `diagnose health` or `diagnose funnel` separately.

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
