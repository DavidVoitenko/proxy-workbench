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

## Tinyproxy (development checkout)

Generate a loopback-only Tinyproxy configuration from the first valid HTTP or
SOCKS5 proxy URL with an explicit port. Other URLs are skipped. Tinyproxy's
last matching rule wins, so the generator writes exactly one default upstream,
not a list that looks like failover.

```sh
python examples/converters/tinyproxy.py proxies.txt > tinyproxy.conf
```

If no usable line remains, the command exits with status 1 and writes no
configuration; check the exit status before starting Tinyproxy. The generated
configuration listens on `127.0.0.1:8888`. Supported URL logins and passwords
contain only unreserved ASCII characters after URL decoding, and are stored in
plain text in the config. Keep the config private.

## Python renderers

All five functions live in `proxy_workbench.proxies.export.service` and redact logins before writing:

- `render_playwright(rows)` outputs a JSON array of `{"server": "..."}` entries for HTTP, HTTPS and SOCKS5.
- `render_prometheus_sd(rows)` outputs a JSON array for Prometheus `file_sd_configs` with `targets` and valid `proxy_protocol` / `proxy_country` labels.
- `render_surge(rows)` outputs a Surge INI config with `[Proxy]`, `[Proxy Group]` and `[Rule]`. An empty list writes `FINAL,REJECT`, never `DIRECT`.
- `render_threeproxy(rows)` outputs 3proxy `parent` directives. An empty list writes `deny *`.
- `render_nginx_stream(rows)` outputs an nginx `stream` block with an `upstream` pool. An empty list writes `deny all;`.

Lines with invalid schemes, control characters, quotes, braces or semicolons are skipped.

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
