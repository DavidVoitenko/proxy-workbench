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

## Standalone converter scripts

Each script in `examples/converters/` reads one proxy per line from a file and prints the converted output:

```sh
python examples/converters/playwright.py proxies.txt
python examples/converters/prometheus_sd.py proxies.txt
python examples/converters/surge.py proxies.txt
python examples/converters/threeproxy.py proxies.txt
python examples/converters/nginx_stream.py proxies.txt
python examples/converters/curl.py proxies.txt
python examples/converters/glider.py proxies.txt
python examples/converters/markdown.py proxies.txt
python examples/converters/nginx.py proxies.txt
python examples/converters/quantumult.py proxies.txt
python examples/converters/squid.py proxies.txt
python examples/converters/telegram.py proxies.txt
python examples/converters/xray.py proxies.txt
python examples/converters/zeroomega.py proxies.txt
```

The other standalone converters produce these formats:

- `curl.py` — a shell script for curl checks; HTTP, SOCKS5 and SOCKS4.
- `glider.py` — a Glider config with a `forward=` line for each nonempty input line; no protocol filtering or validation.
- `markdown.py` — a Markdown table of type, address and port; HTTP, SOCKS5 and SOCKS4, with logins omitted.
- `nginx.py` — an nginx `stream` config for HTTP proxies without credentials.
- `quantumult.py` — a Quantumult X `[server_local]` section; HTTP and SOCKS5.
- `squid.py` — a Squid config with HTTP parent proxies, including supplied credentials.
- `telegram.py` — Telegram proxy links for SOCKS5, including supplied credentials.
- `xray.py` — an Xray JSON config with HTTP and SOCKS5 outbounds.
- `zeroomega.py` — a ZeroOmega JSON backup for HTTP, SOCKS5 and SOCKS4; only HTTP proxy credentials are supported. Export existing profiles before restoring the backup.

Keep any output containing proxy credentials private. The curl converter prints commands; it does not execute them.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
