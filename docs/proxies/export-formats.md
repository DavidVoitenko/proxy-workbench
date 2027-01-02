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

The proxies you have found can be saved at once as a file for your program. There are 14 of them: 3proxy, Squid, nginx, Glider, Xray, ProxyChains, Surge, Quantumult X, Playwright, Prometheus, ZeroOmega, curl, Telegram and Markdown.

## Save the file in the window

1. Find proxies and open their list. In the simple view press **Proxies → Filters and export**, in the advanced view open **Results** and the section **Save or use the list**.
2. Choose your program in **For another program**. The lines below say at once how many proxies are in the file, which ones are not and why.
3. Press **Save the file**.

If no proxy fits, the window says so and there is nothing to save. The buttons **TXT**, **CSV**, **JSON**, **PAC**, **Clash** and **sing-box** work as before. A command after the export is not set in the window, [scheduled export](scheduled-export.md) has it.

## What to do with the file

| Program | Proxies it takes | How to use the file |
| --- | --- | --- |
| 3proxy | HTTP, SOCKS4, SOCKS5 | Run `3proxy 3proxy.cfg` and enter the proxy `http://127.0.0.1:3128` |
| Squid | HTTP | Run `squid -N -f squid.conf` and enter the proxy `http://127.0.0.1:3128` |
| nginx | HTTP, SOCKS4, SOCKS5 | Add an `include` line with the path of the file to `nginx.conf`, outside the `http` block. The `stream` module is needed. Ports on `127.0.0.1`: 3128 for HTTP, 1080 for SOCKS5, 1081 for SOCKS4 |
| Glider | HTTP, SOCKS4, SOCKS5 | Run `glider -config glider.conf` and enter the proxy `http://127.0.0.1:3128` |
| Xray 25.10.15 and later | HTTP, SOCKS5 | Run `xray run -c xray.json` and enter the proxy `socks5://127.0.0.1:1080` |
| ProxyChains | HTTP, SOCKS4, SOCKS5 | `proxychains4 -f proxychains.conf curl https://example.com` |
| Surge | HTTP, HTTPS, SOCKS5 | Open the file as a profile |
| Quantumult X | HTTP, SOCKS5 | Copy the sections of the file into your configuration |
| Playwright | HTTP, HTTPS, SOCKS5 | Each entry of the list fits `launch({ proxy: entry })` |
| Prometheus | all | Name the file in `file_sd_configs` |
| ZeroOmega | HTTP, SOCKS4, SOCKS5 | **Import/Export → Restore from file**. The profiles you have are replaced, so save them first |
| curl | HTTP, SOCKS4, SOCKS5 | `sh proxies-curl.sh` shows the answer code through each proxy |
| Telegram | SOCKS5 | Open any link from the file |
| Markdown | all | A ready table of addresses |

The file for 3proxy holds up to 1000 proxies, the others up to 200, the best ones by rating.

## Why a proxy is not in the file

- **The program does not take this kind.** Squid, for example, can pass requests only to HTTP proxies.
- **The proxy needs a password.** The file carries no passwords, and without one the proxy refuses.
- **A name instead of an IP address.** 3proxy, nginx and ProxyChains look names up while they start. One dead name would keep them from starting, so these files hold IP addresses only.
- **A damaged address, a repeated one or the limit of the file.**

## Command line and API

The key of a program is the same everywhere, and so is the file:

```sh
proxy-workbench get --data ./my-run --format 3proxy > 3proxy.cfg
proxy-workbench get --data ./my-run --format squid --country DE > squid.conf
proxy-workbench get --data ./my-run --format playwright > playwright.json
```

The keys: `3proxy`, `squid`, `nginx`, `glider`, `xray`, `proxychains`, `surge`, `quantumult`, `playwright`, `prometheus`, `zeroomega`, `curl`, `telegram`, `markdown`. The command writes to the error stream what was left out, and ends with code 1 if no proxy fits.

- **Simple API:** `GET /proxies?format=<key>` and `GET /random?format=<key>`. The headers `X-Export-Included` and `X-Export-Skipped` say how many proxies are in the file and how many are not.
- **API v1:** `POST /v1/exports` with `{"kind": "published", "format": "<key>"}`, then `GET /v1/exports/{id}/download/{file}`.

## What is checked

- **Each connection takes one proxy.** The check on Linux starts 3proxy, Squid, nginx, Glider, Xray, ProxyChains, Playwright and ZeroOmega with these files and counts which proxy carried each request. `promtool` checks the file for Prometheus. The check itself is `.github/workflows/export-real.yml`.
- **An empty list never goes out directly.** The command line and the API give a file even then, but it is closed: 3proxy, Squid, nginx, Glider and Xray refuse the connection, ProxyChains, Playwright and ZeroOmega get an address where nobody answers.
- **Only the form of the files for Surge and Quantumult X is checked.** They exist for Apple devices only, and the window says so when you choose them.

## Python renderers

`proxy_workbench.proxies.export.programs.render_program(key, rows)` returns the text of the file, the numbers and the reasons. Single functions are in `proxy_workbench.proxies.export.service`, they never write logins or passwords:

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
