---
layout: guide
lang: en
title: "See which hosts an AI tool connects to"
description: "View only host names, byte counts and timestamps for one command started with tools run --watch, with no TLS decryption."
entrance: proxies
order: 28
---

# See which hosts an AI tool connects to

[По-русски](watch-ai-traffic.ru.md)

The watcher is **off by default**. First start a [passwordless local port](../gateway/group-ports.md) or connect the VPN without a password prompt, then add `--watch` before `--` in `tools run` to see which hosts a program talks to and how much data moves in each direction:

```sh
proxy-workbench tools run --watch -- claude
proxy-workbench tools run --watch -- cursor
```

When the command exits, Proxy Workbench prints a table to `stderr` (leaving the program's `stdout` untouched):

```text
Host summary (names, sizes and time only; no TLS decryption, no content saved):
  HOST                                       SENT       RECV  CONN     FIRST      LAST
  api.example.com                         42.1 KB   128.4 KB     2  12:00:01  12:00:08
```

If no connections passed through the relay, it prints `No connections recorded.`.

## What is and is not recorded

- **Recorded in memory for this run only:** destination host name (from `CONNECT`, request URI or `Host`), bytes sent, bytes received, connection count, first and last UTC time.
- **Never done:** no TLS decryption, no root certificates installed; request paths, query strings, headers, cookies and request or file contents are never saved or printed.
- **Bounded limits:** at most 512 distinct host names are tracked per run (extra hosts are grouped under `<other>`), up to 64 simultaneous connections are relayed, and connections that stay silent for 15 minutes close.
- **Off when omitted:** without `--watch`, the relay does not start at all.

The tool must honor `HTTP_PROXY` / `HTTPS_PROXY` (or `ALL_PROXY`) to appear in the summary. Connections that ignore proxy variables or match `NO_PROXY` (`localhost`, `127.0.0.1`, `::1`) are not visible here.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
