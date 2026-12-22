---
layout: guide
lang: en
title: Free proxy guides
description: Practical guides to finding free proxies that work, checking them against your own site and using them in Python, Scrapy, Playwright, n8n and on Android.
---

# Free proxy guides

Short guides for common proxy jobs. Each one starts from an empty list and ends with something that works, with the limits stated. They use [Proxy Workbench](https://davidvoitenko.github.io/proxy-workbench/), a free open-source app for Windows, macOS, Linux and Docker.

## Find and check

- **[How to check if a proxy works with a specific website](check-proxies-against-website.md).** Test a list against your own URL and require the right page, not only an answer.
- **[Free proxies not working? What each error means](free-proxies-not-working.md).** Timeouts, 407, 403, 429, certificate errors and wrong content.

## Use them in code

- **[Rotating proxies in Python requests](python-requests-rotating-proxy.md).** One local address for requests and HTTPX, and why a Session keeps its IP.
- **[Scrapy rotating proxies](scrapy-rotating-proxies.md).** One middleware, one proxy for a session, and which errors to retry.
- **[Playwright rotating proxy](playwright-rotating-proxy.md).** A separate exit for every browser context, in Python and Node.js.

## Use them without code

- **[Rotating proxy for the n8n HTTP Request node](n8n-rotating-proxy.md).** Proxy addresses for desktop and Docker, and common errors.
- **[Free proxies on Android with a Clash config](free-proxies-android-clash.md).** Import working HTTP and SOCKS5 proxies into FlClash and choose which apps use them.

## Reference

[First check and FAQ](manual.en.md) · [API](api.md) · [Docker](docker.md) · [Python helpers](clients.md) · [Your own and paid proxies](personal.md) · [Privacy](privacy.md)
