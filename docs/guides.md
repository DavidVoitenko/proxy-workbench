---
layout: guide
lang: en
title: Proxy Workbench guides
description: Find free proxy candidates, verify results and test client integrations on authorized infrastructure.
---

# Proxy Workbench guides

Start with an empty list: Workbench can discover free proxy candidates, check your permitted target and export matches. An open listing is neither permission to use a server nor a guarantee that it is safe. For app integration, use an approved private proxy and your own test fixture.

- [Check a proxy against your own website](check-proxies-against-website.md). A reachable proxy is not proof that your page loads. Check both the status and the content before exporting a result.
- [Read a failed proxy check](free-proxies-not-working.md). Recognize the difference between a connection failure, a target refusal and an unexpected response.
- [Check the local gateway before using Python Requests](python-requests-rotating-proxy.md). Verify that the local gateway has an available pool without contacting a target website.
- [Verify a Scrapy proxy integration](scrapy-rotating-proxies.md). Use a single permitted test URL to distinguish a broken Scrapy callback from a gateway configuration problem.
- [Check a Playwright browser against a staging fixture](playwright-rotating-proxy.md). Keep transport failures separate from rendering failures when testing your own web app.
- [Test an n8n HTTP Request node with an approved gateway](n8n-rotating-proxy.md). Check the response from your own staging service before connecting an n8n workflow to a proxy.
- [Inspect a Clash profile before testing on Android](free-proxies-android-clash.md). Check the selected proxies and app scope before turning on a client on your phone.

[Installation](https://davidvoitenko.github.io/proxy-workbench/#install) · [Offline demo](demo.html) · [Manual](manual.en.md)
