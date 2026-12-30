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

Create `export-table-targets.json` inside your data folder (readable only by you):

```json
{
  "daily-export": {
    "path": "/path/to/working-proxies.csv",
    "format": "csv",
    "fields": ["proxy", "country", "latency_ms", "min_target_reliability"]
  }
}
```

Use `"default"` instead of a schedule ID to apply to every scheduled export. Formula triggers in cells are neutralized automatically. The file must use an absolute path inside an existing directory and cannot be a symlink.

## Run one allowlisted command after export

Create `export-commands.json` inside your data folder (not world-writable):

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

Rules enforced by the runner:

- Commands run directly (`shell=False`) with an absolute executable path.
- Network data (proxy addresses, URLs, responses, headers and logins) is never placed in arguments or environment variables.
- The command only receives fixed local metadata: `PROXY_WORKBENCH_EXPORT_DIR`, `PROXY_WORKBENCH_EXPORT_GENERATION`, `PROXY_WORKBENCH_EXPORT_COUNT`, `PROXY_WORKBENCH_EXPORT_CSV` and optional `PROXY_WORKBENCH_EXPORT_TABLE`.
- Symlinked, oversized, duplicate-key or world-writable config files are rejected, and on macOS also files that an access list (`ls -le`) lets other accounts edit.

You can also run an allowlisted command after checking a published export:

```sh
proxy-workbench export-events --data /path/to/data --once --run-command notify
```

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
