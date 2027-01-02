---
layout: guide
lang: en
title: "Export proxies for another program"
description: "Export checked proxies to 3proxy, Squid, nginx stream, Glider, Xray, ProxyChains, Surge, Quantumult X, Playwright, Prometheus, ZeroOmega, curl, Telegram and Markdown."
entrance: proxies
order: 26
---

# Export proxies for another program

[Русский](export-formats.ru.md)

Turn a checked list of proxies into ready-to-use files for 14 external programs: **3proxy**, **Squid**, **nginx stream**, **Glider**, **Xray-core**, **ProxyChains**, **Surge**, **Quantumult X**, **Playwright**, **Prometheus** (`file_sd_configs`), **ZeroOmega**, **curl**, **Telegram** and **Markdown**.

## Choose a program in the window, CLI or API

1. On **Results**, keep using the existing **TXT**, **CSV**, **JSON**, **PAC**, **Clash** and **sing-box** buttons as before.
2. In the **For another program** menu beside them, pick a program. The app shows how many addresses fit, how many were skipped and why: unsupported protocol (with a breakdown by protocol), invalid address, duplicate or format limit.
3. Press **Download file** to save the config. Existing download buttons are unchanged. Running a command after export is not set in the window; use the CLI or configuration files for that ([scheduled export](scheduled-export.md)).

The same format key works in the command line and both APIs, and produces the same file:

```sh
proxy-workbench get --data ./my-run --format 3proxy
proxy-workbench get --data ./my-run --format squid
proxy-workbench get --data ./my-run --format playwright
```

- **CLI:** `proxy-workbench get --format <key>` accepts `3proxy`, `squid`, `nginx`, `glider`, `xray`, `proxychains`, `surge`, `quantumult`, `playwright`, `prometheus`, `zeroomega`, `curl`, `telegram` and `markdown` (plus aliases `threeproxy`, `nginx_stream` and `prometheus_sd`).
- **Legacy API:** `GET /proxies?format=<key>` and `GET /random?format=<key>` return the file with `X-Export-Included` and `X-Export-Skipped` headers.
- **v1 API:** `POST /v1/exports` with `{"kind": "published", "format": "<key>"}` followed by `GET /v1/exports/{id}/download/{file}`.
- **Desktop API:** `GET /api/export-program` lists the programs, `GET /api/export-program?format=<key>` returns the counts and skip reasons, and `GET /api/download/program/<key>` downloads the file.

## Safety and verification

- **Empty lists never go out directly.** When no address fits, the file fails closed: `deny *` (3proxy), `http_access deny all` (Squid), `deny all;` (nginx), `forward=reject://` (Glider), `blackhole` (Xray), `http 127.0.0.1 9` (ProxyChains), `FINAL,REJECT` (Surge), `final, reject` (Quantumult X), `[]` (Playwright and Prometheus), a blocked profile (ZeroOmega) or an error exit in the `curl` script.
- **3proxy parent weights sum to 1000.** In earlier versions every line wrote `parent 1000`, which caused 3proxy to chain through all proxies. Now the total weight is split evenly across one group so each connection uses a single proxy.
- **Surge and Quantumult X are checked by form only.** There is no Linux binary to run them in automated checks, and the window notes this when you select either format. Nine other programs (`3proxy`, `Squid`, `nginx`, `Glider`, `Xray`, `ProxyChains`, `Prometheus`, `Playwright` and `ZeroOmega`) are checked against fake local proxies in `.github/workflows/export-real.yml`; `curl`, `Telegram` and `Markdown` are checked by generated output and unit tests only.
- **Logins are stripped.** Invalid schemes, control characters, quotes, braces, semicolons and credentials are skipped or redacted before writing.

## Python renderers

All 14 programs are available through `proxy_workbench.proxies.export.programs.render_program(key, rows)` (which also returns counts, skip reasons and warnings) and through individual helpers in `proxy_workbench.proxies.export.service`:

- `render_threeproxy(rows)`, `render_squid(rows)`, `render_nginx_stream(rows)`, `render_glider(rows)`, `render_xray(rows)`, `render_proxychains_conf(rows)`
- `render_surge(rows)`, `render_quantumult(rows)`, `render_playwright(rows)`, `render_prometheus_sd(rows)`, `render_zeroomega(rows)`
- `render_curl_script(rows)`, `render_telegram_links(rows)`, `render_markdown_table(rows)`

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
