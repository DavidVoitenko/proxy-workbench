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

Each script in `examples/converters/` reads one proxy per line from a file and prints the converted config:

```sh
python examples/converters/playwright.py proxies.txt
python examples/converters/prometheus_sd.py proxies.txt
python examples/converters/surge.py proxies.txt
python examples/converters/threeproxy.py proxies.txt
python examples/converters/nginx_stream.py proxies.txt
```

### Privoxy (development checkout)

Generate a configuration for Privoxy listening only on `127.0.0.1:8118`:

```sh
python examples/converters/privoxy.py proxies.txt > privoxy.cfg
```

The script takes the first usable HTTP or SOCKS5 URL with an explicit port.
HTTP URLs with a login are skipped. SOCKS5 logins are kept only when safely
representable in the config (letters, digits, `.`, `_`, `~`, `-`).
Keep that file private if it contains a password. Invalid lines are skipped;
an empty or entirely invalid list exits with status 1 and produces no config.
Check the exit status before using the result.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
