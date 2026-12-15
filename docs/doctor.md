# Check an installation offline

Run the command from the environment where Proxy Workbench is installed. Put `doctor` first so the check can start even when a required third-party package is missing.

```sh
proxy-workbench doctor
proxy-workbench doctor --json
python -m proxy_workbench doctor --data ./data
```

The Windows console build accepts `proxy-workbench-cli.exe doctor`. The command does not start the desktop app. It reports each problem with a short action. Exit code 0 means all local checks passed, 1 means at least one check failed, and 2 means invalid command syntax.

## What the checks cover

- Python must be 3.11 or newer. The dependency check looks for installed modules and distribution metadata without calling keyring. It compares pinned versions from the checkout or installed wheel. Frozen packages can omit metadata, so a bundled module may have no reported version. Discovery does not test every module's runtime behaviour.
- The resource check parses the bundled JSON catalogs, service presets and API description. Desktop installations also need the local UI assets referenced by the start page, translations, demo and privacy files. The headless Docker image omits the desktop files.
- The data directory follows the usual application defaults unless you pass `--data`. The command writes a temporary probe only, using the nearest existing parent when necessary. It does not create a missing data directory or database. It reports available bytes and flags less than 1 MiB, the minimum workspace for initial schema creation. Upgrades and backups can require much more space.
- An existing Workbench database is opened read-only. The check compares the SQLite application ID and schema version, verifies key tables and requests `PRAGMA quick_check(1)`. The progress limit is approximately ten seconds. An incomplete check is reported as a problem. The command does not repair or migrate the database. Stop active workers and try again on a local copy if the check reports a busy database. Preserve the original and its journal files.
- The port check briefly binds IPv4 loopback sockets without listening or connecting. Defaults match the application, with a dynamic GUI port, API port 8765 and gateway port 8899. Use `--port`, `--api-port` and `--gateway-port` to test other choices. A running instance may already own the requested port. Port 0 asks the OS for a temporary free port. Reported ports are released when the check finishes.

The JSON output has `ok`, `checks` and `internet_checked`. Each check includes a stable name, status, code, details, suggested action and structured parameters. No database rows, credentials or data paths are printed. Internet access is never tested. For troubleshooting a completed scan, use `diagnose health` or `diagnose funnel` separately.
