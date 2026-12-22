---
layout: guide
lang: en
title: "Check a Playwright browser against a staging fixture"
description: "Keep transport failures separate from rendering failures when testing your own web app."
---

# Check a Playwright browser against a staging fixture

Keep transport failures separate from rendering failures when testing your own web app.

First load a static HTML fixture without an upstream proxy and confirm the expected heading is visible. This checks your selector and assertion independently of network access.

Then use a clean test context with a single approved private proxy and your own credential-free staging fixture. Compare the main document status with the rendered heading. If the status is correct but the heading is missing, inspect the fixture and browser console before changing proxy settings.

Close the context after the test. Do not reuse your personal browser profile or log in through a public proxy. A refusal or challenge ends the test. See the [client reference](clients.md) for the distinction between browser traffic and the Playwright request API.

[All guides](guides.md) · [Privacy and responsible use](privacy.md)
