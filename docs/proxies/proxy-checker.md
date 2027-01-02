---
layout: guide
lang: en
title: "One-command proxy checker"
description: "Paste a list of proxies and get alive addresses, country, speed and site-forgery warnings."
entrance: proxies
order: 25
---

# One-command proxy checker

[Русский](proxy-checker.ru.md)

Paste your list of proxies into one command and see which ones work, their estimated country, speed and whether any proxy forges websites.

## Quick start

From a terminal with Proxy Workbench installed:

```sh
python -m proxy_workbench.proxies.checks.checker --alive-only < my-list.txt
```

You can also pass a file path (`--input FILE`, or `-` for stdin), inline addresses, or ask for speed measurement and structured output (`--format` supports `table`, `json`, `csv`, `txt` and `html`):

```sh
python -m proxy_workbench.proxies.checks.checker my-list.txt --speedtest --speedtest-url https://files.example/sample.bin --format json
python -m proxy_workbench.proxies.checks.checker 203.0.113.5:8080 socks5://203.0.113.6:1080 --format csv
```

Without `--speedtest-url`, `--speedtest` reuses `--url`.

Lines without a scheme are tested as HTTP, SOCKS5 and SOCKS4 by default. Add `--no-detect-protocols` if every line already has its scheme (lines without a scheme are then skipped as invalid).

## What the output shows

| Field | Meaning |
| --- | --- |
| `ALIVE` / `alive` | The proxy passed the target check and no website forgery was detected. With `--no-cert-check` or for SOCKS4 proxies, certificates are not compared. |
| `FORGED` / `forged` | The proxy returned a false TLS certificate (`TLS_CERT_FORGED`) or changed the reference response. It is excluded from `--alive-only`. |
| `FAIL` | The connection timed out, failed, or did not meet the target check. In the summary (`failed`), `forged` proxies are also included in the count. |
| `country` | Estimated country from the local offline database (empty in JSON/CSV and `--` in table output if no database is installed). |
| `latency_ms`, `mbps` | Measured response time and optional download speed when `--speedtest` is set. |

Exit code is `0` when at least one proxy is alive, `1` when none passed, and `2` on invalid input.

## Safety limits

- Input is bounded by the same byte (32 MiB), line (64 KiB) and candidate (500,000) limits as source collection, shared across all inputs in one command.
- CSV output neutralizes spreadsheet formula triggers.
- Test only sites and proxies you are allowed to check. For the desktop workflow, see [Check my own list of proxies](../start/check-my-list.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
