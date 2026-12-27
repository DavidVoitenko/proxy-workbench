---
layout: guide
lang: en
title: Proxy Workbench guides
description: Find free proxy candidates, verify results and test client integrations on authorized infrastructure.
---

# Proxy Workbench guides

Start with an empty list: Workbench can discover free proxy candidates, check your permitted target and export matches. An open listing is neither permission to use a server nor a guarantee that it is safe. For app integration, use an approved private proxy and your own test fixture.

- [Find free proxy candidates and check against your website](../proxies/check-proxies-against-website.md). A reachable proxy is not proof that your page loads. Check both the status and the content before exporting a result.
- [Why free proxies fail](../proxies/free-proxies-not-working.md). Recognize the difference between a connection failure, a target refusal and an unexpected response.
- [Connect Python Requests and HTTPX to the local gateway](../automation/python-requests-rotating-proxy.md). Verify that the local gateway has an available pool without contacting a target website.
- [Configure Scrapy proxy middleware for one staging check](../automation/scrapy-rotating-proxies.md). Use a single permitted test URL to distinguish a broken Scrapy callback from a gateway configuration problem.
- [Use Playwright with the local gateway and a browser fixture](../automation/playwright-rotating-proxy.md). Keep transport failures separate from rendering failures when testing your own web app.
- [Configure a proxy for an n8n HTTP Request node](../automation/n8n-rotating-proxy.md). Check the response from your own staging service before connecting an n8n workflow to a proxy.
- [Export a Clash/Mihomo profile for Android](../phone/free-proxies-android-clash.md). Check the selected proxies and app scope before turning on a client on your phone.

[Installation](https://proxyworkbench.com/#install) · [Browser demo](https://proxyworkbench.com/try.html) · [Manual](../program/manual.en.md)
