---
layout: guide
lang: en
title: "How to test a Playwright proxy with Chromium and a local fixture"
description: "Keep transport failures separate from rendering failures when testing your own web app."
---

# How to test a Playwright proxy with Chromium and a local fixture

Keep transport failures separate from rendering failures when testing your own web app.

First load a static HTML fixture without an upstream proxy and confirm the expected heading is visible. This checks your selector and assertion independently of network access.

Then use a clean test context with a single approved private proxy and your own credential-free staging fixture. Compare the main document status with the rendered heading. If the status is correct but the heading is missing, inspect the fixture and browser console before changing proxy settings.

Close the context after the test. Do not reuse your personal browser profile or log in through a public proxy. A refusal or challenge ends the test. See the [client reference](clients.md) for the distinction between browser traffic and the Playwright request API.

## Test the browser without browsing the web

In a dedicated environment with Workbench installed, install the optional Playwright package and Chromium:

```sh
python -m pip install playwright
python -m playwright install chromium
```

With the approved private listener configured, run this script:

```python
from playwright.sync_api import sync_playwright
from proxy_workbench.clients import launch_chromium
with sync_playwright() as pw:
    browser = launch_chromium(pw)
    try:
        page = browser.new_page()
        page.set_content("<h1>Gateway fixture</h1>")
        assert page.get_by_role("heading").inner_text() == "Gateway fixture"
    finally:
        browser.close()
```

Passing verifies browser startup, local gateway availability and the selector. `set_content` makes **no upstream request**: to verify actual routing, compare one approved staging request, as described above, with the gateway counters.

## Distinguish a routing test from a rendering test

The checkout's `python -m tests.support.local_clients` additionally navigates Chromium to the non-forwarding fixture and checks the response status and page title. A page populated with `set_content` proves neither routing nor target reachability. If Chromium reports a proxy connection error, check the listener port and credentials. If it reports a certificate error, stop and check the approved upstream. Never disable browser certificate verification to make this check pass.

Keep the smoke test small: load a credential-free staging page under your control rather than an entire authenticated application. Use a fresh disposable browser context to isolate cookies and local storage, **not** to change network identity. A browser page can open multiple TCP connections; a browser context is not a guarantee of one IP. Use a single approved private upstream if the test requires a predictable path.

For one approved test on the standard authenticated desktop/CLI gateway, the proxy option has three fields: `server: "http://127.0.0.1:8899"`, `username: "session-smoke"`, and a password read from the test process's environment. Supply them once at browser launch; the password field is a value, not URL-encoded text. A fixed name associates eligible connections; it does not bind cookies to an exit or promise continuity.

[All guides](../pages/free-proxy-guides.md) · [Privacy and responsible use](../privacy.md)

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
