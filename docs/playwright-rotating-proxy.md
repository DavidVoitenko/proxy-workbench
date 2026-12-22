---
layout: guide
lang: en
title: Playwright rotating proxy setup with free proxies
description: Use a rotating proxy in Playwright for Python or Node.js. Give every browser context its own exit, keep it stable while a page loads, and fix common proxy errors.
---

# Playwright rotating proxy setup with free proxies

Playwright takes one proxy per browser or per context. It has no pool, no health checks and no failover.

A page may open multiple connections. For a reproducible check, keep one authorized upstream, one context and one fixed gateway session throughout the test. A browser context isolates cookies and storage, not the exit IP.

This guide does that with [Proxy Workbench](https://davidvoitenko.github.io/proxy-workbench/), which finds and checks free proxies and serves them behind one local address. Open only sites you are allowed to automate.

## 1. Fill the pool

```sh
pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@v3.3.3
proxy-workbench run --url https://example.com/ --check-as-collected --want 20 --watch 30
```

Leave it running.

## 2. Start the gateway with a password

In a second terminal, choose any password:

```sh
proxy-workbench gateway --gateway-token choose-a-password
```

The password matters here. A browser sends a proxy user name only after the proxy asks for a login. The user name is what carries the session, so without a password the browser would never send it.

## 3. One fixed context for an authorized smoke test

Use one approved test upstream, one fixed session name and a disposable browser context with no accounts or cookies. Set `WORKBENCH_FIXTURE_URL` to the exact credential-free fixture you control. The fixture returns a small HTML document containing `workbench-fixture-ready`; it should not need redirects or subresources. The examples below allow only that URL and always close the browser. The gateway secret comes from the environment, not the URL or the source file.

**Python**

```python
import os
from playwright.sync_api import sync_playwright

url = os.environ["WORKBENCH_FIXTURE_URL"]
proxy = {"server": "http://127.0.0.1:8899", "username": "session-smoke",
         "password": os.environ["PROXY_WORKBENCH_GATEWAY_TOKEN"]}
with sync_playwright() as pw:
    browser = pw.chromium.launch(proxy=proxy)
    try:
        context = browser.new_context(service_workers="block")
        context.route("**/*", lambda route: route.continue_()
                      if route.request.url == url else route.abort())
        page = context.new_page()
        response = page.goto(url, timeout=10000)
        if not response or response.status != 200 or "workbench-fixture-ready" not in page.content():
            raise SystemExit("Stopped: unexpected fixture response")
    finally:
        browser.close()
```

**Node.js**

```js
const { chromium } = require('playwright');
(async () => {
  const url = process.env.WORKBENCH_FIXTURE_URL;
  const password = process.env.PROXY_WORKBENCH_GATEWAY_TOKEN;
  if (!url || !password) throw Error('Set the fixture URL and gateway secret');
  const browser = await chromium.launch({proxy: {
    server: 'http://127.0.0.1:8899', username: 'session-smoke', password
  }});
  try {
    const context = await browser.newContext({serviceWorkers: 'block'});
    await context.route('**/*', route =>
      route.request().url() === url ? route.continue() : route.abort());
    const page = await context.newPage();
    const response = await page.goto(url, {timeout: 10000});
    if (!response || response.status() !== 200 ||
        !(await page.content()).includes('workbench-fixture-ready')) {
      throw Error('Stopped: unexpected fixture response');
    }
  } finally { await browser.close(); }
})().catch(() => { console.error('Fixture check failed'); process.exitCode = 1; });
```

The standard gateway’s fixed session defaults to a 600-second idle lifetime. An upstream can fail, so the name is not an IP guarantee. Choose any approved region once, before the test; stop on a refusal, challenge or certificate error.

## Common errors

| Error | Cause | Fix |
| --- | --- | --- |
| `ERR_PROXY_CONNECTION_FAILED` | Nothing listens on that address | Start the gateway and check the port |
| `ERR_TUNNEL_CONNECTION_FAILED` | The gateway found no proxy that could reach the site, or refused the site | Run `proxy-workbench get --top 1`. If it prints nothing, the pool is empty |
| `goto` times out | The proxy is slow, or the password is wrong | Raise the timeout, then test the same login with curl |
| `ERR_CERT_AUTHORITY_INVALID` | The certificate doesn't match the site. The proxy may be interfering with HTTPS | Stop and open the site without a proxy to compare. Don't set `ignore_https_errors` |
| "Browser does not support socks5 proxy authentication" | Chromium can't log in to SOCKS5 proxies | Use the `http://` address as above |

Playwright can report a wrong password as a plain timeout. curl shows it right away:

```sh
curl -x http://session-test:choose-a-password@127.0.0.1:8899 -I https://example.com/
```

## Keep it light

Free proxies are slow. If you only need text, block heavy files:

```python
context.route("**/*.{png,jpg,jpeg,webp,gif,woff2,mp4}", lambda route: route.abort())
```

## Limits

- Don't sign in to accounts through free proxies. The gateway refuses many banking, email and sign-in domains through the public pool.
- If the proxy behind a session dies, the session moves to another one, so an address can change in the middle of a visit.
- A working proxy doesn't make automation invisible. If a site doesn't want bots, changing the address won't settle that.

## Next

- [Check which proxies open your site](check-proxies-against-website.md)
- [Python helpers, including one that launches Chromium](clients.md)
- [Rotating proxies in Python requests](python-requests-rotating-proxy.md)
