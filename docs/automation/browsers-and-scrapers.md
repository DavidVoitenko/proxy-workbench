---
layout: guide
lang: en
title: "Playwright, Selenium and Scrapy through the local address"
description: "Use proxies with a password and SOCKS5 proxies in Playwright, Selenium and Scrapy through one local HTTP address."
entrance: proxies
order: 25
---

# Playwright, Selenium and Scrapy through the local address

[По-русски](browsers-and-scrapers.ru.md)

Chrome's `--proxy-server` flag cannot carry a password, and Scrapy does not speak SOCKS5 by itself. In Proxy Workbench, open **Sources → My proxies**, select a checked proxy with a login and password, and choose **Start private gateway** (see [My proxies](../proxies/personal.md)). The upstream login, password or SOCKS5 connection stays inside the app, and your script sees one plain address: `http://127.0.0.1:PORT`. Any app on this computer can use that private gateway without a password.

Ready files:

- [playwright_proxy.py](../../examples/automation-clients/playwright_proxy.py)
- [playwright_proxy.mjs](../../examples/automation-clients/playwright_proxy.mjs)
- [selenium_proxy.py](../../examples/automation-clients/selenium_proxy.py)
- [scrapy_socks5_bridge.py](../../examples/automation-clients/scrapy_socks5_bridge.py)

For full fixture tests, see [Playwright](playwright-rotating-proxy.md), [Scrapy](scrapy-rotating-proxies.md) and [Selenium](clients-other-languages.md#selenium-python).

## Playwright (Python)

With a passwordless private listener, set `PROXY_WORKBENCH_GATEWAY_PORT` to its port and leave `PROXY_WORKBENCH_GATEWAY_TOKEN` unset. With the standard password-protected gateway, put the password into `PROXY_WORKBENCH_GATEWAY_TOKEN`.

```python
import os
from playwright.sync_api import sync_playwright

port = os.environ.get("PROXY_WORKBENCH_GATEWAY_PORT", "8899")
proxy = {"server": f"http://127.0.0.1:{port}"}
token = os.environ.get("PROXY_WORKBENCH_GATEWAY_TOKEN", "")
if token:
    proxy["username"] = "workbench"
    proxy["password"] = token

with sync_playwright() as pw:
    browser = pw.chromium.launch(proxy=proxy)
    try:
        page = browser.new_page()
        page.set_default_timeout(15000)
        page.goto("https://example.com/")
        print(page.title())
    finally:
        browser.close()
```

For Node.js, copy [playwright_proxy.mjs](../../examples/automation-clients/playwright_proxy.mjs) and run `node playwright_proxy.mjs`.

## Selenium (Python)

Point Chrome at a passwordless local port. The upstream login or SOCKS5 proxy stays inside Proxy Workbench, so nothing secret appears in browser flags.

```python
import os
from selenium import webdriver

port = os.environ.get("PROXY_WORKBENCH_GATEWAY_PORT", "8899")
options = webdriver.ChromeOptions()
options.add_argument(f"--proxy-server=http://127.0.0.1:{port}")
options.add_argument("--headless=new")

driver = webdriver.Chrome(options=options)
driver.set_page_load_timeout(15)
try:
    driver.get("https://example.com/")
    print(driver.title)
finally:
    driver.quit()
```

## Scrapy (SOCKS5 or authenticated proxy via local HTTP)

Add `ScrapyGatewayMiddleware` (requires `proxy_workbench` in Scrapy's Python environment) or set `request.meta["proxy"]` to the local HTTP address of a passwordless listener that forwards to your SOCKS5 or password-protected proxy. `ScrapyGatewayMiddleware` reads `PROXY_WORKBENCH_GATEWAY_PORT` (default `8899`) and optional `PROXY_WORKBENCH_GATEWAY_TOKEN` from the environment and checks `GET /status` on startup. Leave `PROXY_WORKBENCH_GATEWAY_TOKEN` unset for a passwordless listener. Keep `RETRY_ENABLED = False` and do not log request headers.

```python
import scrapy

class ExampleSpider(scrapy.Spider):
    name = "example_bridge"
    custom_settings = {
        "DOWNLOADER_MIDDLEWARES": {
            "proxy_workbench.gateway.client_adapters.ScrapyGatewayMiddleware": 760,
        },
        "RETRY_ENABLED": False,
        "REDIRECT_ENABLED": False,
        "CONCURRENT_REQUESTS": 1,
    }

    def start_requests(self):
        yield scrapy.Request("https://example.com/", callback=self.parse, dont_filter=True)

    def parse(self, response):
        yield {"title": response.css("title::text").get()}
```

Run a spider file with `scrapy runspider scrapy_socks5_bridge.py`. That file also includes a `request_via_local_http` helper that sets `meta={"proxy": ..., "dont_retry": True}` without the middleware.

## Check

1. On a passwordless port, open `http://127.0.0.1:PORT/status` before running the script. A password-protected gateway returns `407` without the `Proxy-Authorization` header (`workbench` and `PROXY_WORKBENCH_GATEWAY_TOKEN`).
2. Confirm that `Example Domain` prints (or that Scrapy yields one item with `title`).
3. To stop routing, close the script or stop the local listener in Proxy Workbench.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
