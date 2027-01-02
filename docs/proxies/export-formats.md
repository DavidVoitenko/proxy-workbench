---
layout: guide
lang: en
title: "Extra export formats and converters"
description: "Export checked proxies for Playwright, Prometheus file_sd, Surge, 3proxy and nginx stream."
entrance: proxies
order: 26
---

# Extra export formats and converters

[Русский](export-formats.ru.md)

Turn a checked list of proxies into ready-to-use files for Playwright, Prometheus `file_sd_configs`, Surge, 3proxy and nginx `stream`.

## Python renderers

All five functions live in `proxy_workbench.proxies.export.service` and redact logins before writing:

- `render_playwright(rows)` outputs a JSON array of `{"server": "..."}` entries for HTTP, HTTPS and SOCKS5.
- `render_prometheus_sd(rows)` outputs a JSON array for Prometheus `file_sd_configs` with `targets` and valid `proxy_protocol` / `proxy_country` labels.
- `render_surge(rows)` outputs a Surge INI config with `[Proxy]`, `[Proxy Group]` and `[Rule]`. An empty list writes `FINAL,REJECT`, never `DIRECT`.
- `render_threeproxy(rows)` outputs 3proxy `parent` directives. An empty list writes `deny *`.
- `render_nginx_stream(rows)` outputs an nginx `stream` block with an `upstream` pool. An empty list writes `deny all;`.

Lines with invalid schemes, control characters, quotes, braces or semicolons are skipped.

## Check generated configurations

Run the optional standard-library verifier in a local Docker installation
(using Linux containers):

```sh
python examples/converters/verify.py
```

The verifier generates a small example and an empty configuration using the
standalone nginx, Squid and Xray converters. It runs each program's own
configuration check in a version-pinned official image, without starting a
proxy server. Only synthetic documentation-range addresses are used, only
the generated file is mounted read-only, and every container uses
`--network none`. Docker may download the pinned images if they are not yet
available locally. The pinned images and check commands (with the usual
container entrypoints overridden) are:

- `nginx:1.30.9-trixie`: `/usr/sbin/nginx -t -c /tmp/proxy-workbench-check.conf`.
- `ubuntu/squid:7.2-26.04_stable`: `/usr/sbin/squid -k parse -f /tmp/proxy-workbench-check.conf`.
- `ghcr.io/xtls/xray-core:26.12.22`: `/usr/local/bin/xray run -test -config /tmp/proxy-workbench-check.json`.

One result line reports both cases for each program: accepted, rejected
(with the diagnostic), or skipped when Docker or its daemon is unavailable.
A rejected check causes exit status 1. A skip is not a successful validation.
This is an optional manual check, not part of CI or a proxy reachability test.

## Standalone converter scripts

Each script in `examples/converters/` reads one proxy per line from a file and prints the converted config:

```sh
python examples/converters/playwright.py proxies.txt
python examples/converters/prometheus_sd.py proxies.txt
python examples/converters/surge.py proxies.txt
python examples/converters/threeproxy.py proxies.txt
python examples/converters/nginx_stream.py proxies.txt
```

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
