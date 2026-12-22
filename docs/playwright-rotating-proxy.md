---
layout: guide
lang: en
title: "Use Playwright with the local proxy gateway and verify a browser fixture"
description: "Keep transport failures separate from rendering failures when testing your own web app."
---

# Use Playwright with the local proxy gateway and verify a browser fixture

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

[All guides](guides.md) · [Privacy and responsible use](privacy.md)
