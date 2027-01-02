---
layout: guide
lang: en
title: "Connect a script, an AI agent or n8n"
description: "Get a working proxy from a local address and choose the right way to connect more."
entrance: proxies
order: 23
---

# Connect a script, an AI agent or n8n

[Русский](api-mcp-n8n.ru.md)

This page is for people who write scripts or build automations. Your script asks the app on your own computer and gets a proxy that works. Nothing is opened to the network.

First [find free proxies](find-free-proxies.md) or [check your own list](check-my-list.md). Strangers run free proxies, so do not send passwords or private data through them.

**The button you need: Copy**

## What to do

1. Open Proxy Workbench and choose **Gateway** on the left.
2. Open **More settings**. Under **For administrators and developers**, find the line **API for your programs:** and click **Copy**.
3. Paste the copied address into your browser. You see one proxy that works. Reload the page to get a random one again.
4. Use the same address in your script:

   ```sh
   curl 'http://127.0.0.1:8765/random?protocol=socks5&format=txt'
   ```

<!-- screenshot: ../assets/screenshots/open/api-line.png | alt: The line API for your programs with the button Copy -->

## When you need more

- **Start checks and read results from a program.** Turn on **Advanced mode** at the top, open **API Keys** and click **Issue the first key** (or **Issue a key** if a first key already exists). The secret is shown once. Then follow the [API guide](../automation/api.md).
- **An AI agent.** A local MCP server tells it how many proxies work and how a check is going. It only reads until you allow more. [MCP guide](../automation/mcp-status.md)
- **n8n.** On your own n8n server, install the community node `n8n-nodes-proxy-workbench` (from npm or the local archive). [n8n guide](../automation/n8n.md)

## If it did not work

- **The line **API for your programs:** is missing.** The local API port (usually `8765`) may have been busy when the app started. Close the other program using that port and restart Proxy Workbench.
- **The browser shows an error instead of a proxy.** There may be no SOCKS5 proxy at the moment. Change `socks5` to `all` in the address, or search again.
- **The browser cannot open the address.** Proxy Workbench must be running on the same computer. Compare the port with the one in the app.
- **The API answers 403.** On `/v1`, the key does not have the right it needs — issue another one with that right. On `/random`, check the `Host` or `Origin` header (use `127.0.0.1` or `localhost`).
- **You use Docker.** Inside a container, `127.0.0.1` is the container itself. See the [Docker guide](../automation/docker.md).
- **The names on the left are different.** **Advanced mode** is on. Press it at the top (or open **Settings → Interface** in a narrow window) to go back to the simple view that this page describes.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
