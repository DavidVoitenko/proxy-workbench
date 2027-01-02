---
layout: guide
lang: en
title: "Scheduled tables and post-export commands"
description: "Write working proxies to a CSV or TSV table on a schedule and run one allowlisted local command after export."
entrance: proxies
order: 27
---

# Scheduled tables and post-export commands

[Русский](scheduled-export.ru.md)

After a scheduled export finishes, Proxy Workbench can write a clean CSV or TSV table to a path you choose and run one command from a local allowlist. Both options are off until you create the config file.

## Write a table on a schedule

Create `export-table-targets.json` inside your Proxy Workbench data folder (owned by you and writable only by you, for example `chmod 600` on macOS and Linux):

```json
{
  "daily-export": {
    "path": "/path/to/working-proxies.csv",
    "format": "csv",
    "fields": ["proxy", "country", "latency_ms", "min_target_reliability"]
  }
}
```

Replace `"daily-export"` with your schedule ID, or use `"default"` to apply to every scheduled export. `"format"` (`"csv"` or `"tsv"`, default `"csv"`) and `"fields"` (default `["proxy", "country", "latency_ms", "min_target_reliability"]`) are optional. Formula triggers in cells are neutralized automatically. The target must be an absolute path inside an existing directory and cannot be a symlink.

## Run one allowlisted command after export

Create `export-commands.json` inside your data folder (owned by you and writable only by you, for example `chmod 600` on macOS and Linux):

```json
{
  "commands": {
    "notify": {
      "argv": ["/usr/local/bin/my-export-hook"],
      "timeout_s": 30
    }
  },
  "schedules": {
    "daily-export": "notify"
  }
}
```

`"timeout_s"` is optional (1 to 300 seconds, default 30). Under `"schedules"`, you can also use `"default"` to match every scheduled export.

Rules enforced by the runner:

- Commands run directly (`shell=False`) with an absolute executable path.
- Network data (proxy addresses, URLs, responses, headers and logins) is never placed in arguments or environment variables.
- The command only receives fixed local metadata: `PROXY_WORKBENCH_EXPORT_DIR`, `PROXY_WORKBENCH_EXPORT_GENERATION`, `PROXY_WORKBENCH_EXPORT_COUNT`, `PROXY_WORKBENCH_EXPORT_CSV` (when `ranked.csv` exists) and `PROXY_WORKBENCH_EXPORT_TABLE` (only when a scheduled export wrote a table).
- Both config files (`export-table-targets.json` and `export-commands.json`) are rejected if they are symlinks, larger than 64 KiB, contain duplicate JSON keys, are not owned by you, or are group- or world-writable — and on macOS also if an access list (`ls -le`) lets other accounts edit them.

You can also run an allowlisted command after checking a published export:

```sh
proxy-workbench export-events --data /path/to/data --once --run-command notify
```

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
