---
layout: guide
lang: en
title: "Ready n8n workflow for the local proxy gateway"
description: "Import a manual n8n workflow that checks gateway health and fetches one page through Proxy Workbench."
entrance: proxies
order: 34
---

# Ready n8n workflow for the local proxy gateway

[По-русски](n8n-proxy-workflow.ru.md)

Use [n8n-proxy-workflow.json](n8n-proxy-workflow.json) when you want a ready workflow with built-in n8n nodes only. No community package is needed for this file.

If you want to start Proxy Workbench checks and read fresh results from n8n, see the [n8n community node guide](n8n.md).

## Three steps

1. Start Proxy Workbench and open a [private listener](../proxies/personal.md) or the local gateway. The workflow starts with `127.0.0.1:8899` (if your listener displays another port, you will enter it in step 3).
2. In n8n, open **Workflows**, click the menu button and choose **Import from File**. Select `docs/automation/n8n-proxy-workflow.json`. It imports inactive, and execution history is off, so responses stay out of n8n logs.
3. Open the **Settings** node. Replace `https://example.org/` with a page you are allowed to read, change `gatewayPort` if your listener uses another port, and click **Execute workflow**.

The page address and the port live only in **Settings**. The two HTTP Request nodes read them from there.

## What each node does

| Node | Role |
| --- | --- |
| Manual start | Starts the workflow only when you click run |
| Settings | Holds `pageUrl` and `gatewayPort`, the only two fields you edit |
| Check gateway status | Calls `GET http://127.0.0.1:<gatewayPort>/status` without visiting any website |
| Gateway has proxies | Continues only when `available` is greater than zero |
| Stop: no proxies | Ends the run with an error when the pool is empty |
| Fetch page via proxy | Sends one `GET` through `http://127.0.0.1:<gatewayPort>` with TLS checks enabled, redirects off and retries off |
| Response is 2xx | Splits successful `2xx` replies from redirects, errors, or refusals |
| Page fetched | End of a successful run. The page is in this node's output |
| Stop: refused or failed | Ends the run with an error that names the status code |

## If the run stops

A red node is the intended result of a refusal. Do not repeat the run until you know why.

- **Stop: no proxies**: the gateway answered, but its pool has no working proxies. Check the pool in Proxy Workbench.
- **Check gateway status** shows a connection error: the gateway is not running on that port, or n8n runs in Docker (see below).
- Invalid `pageUrl` or `gatewayPort` (or status `unknown`): fix the values in **Settings** and run again.
- `407`: the gateway requires a password, and this workflow has no password field. **Check gateway status** itself fails with `407` before the page is requested. Switch to a passwordless local listener.
- `301`, `302` or other `3xx`: redirects are turned off, so the workflow stops at **Stop: refused or failed**. Update `pageUrl` in **Settings** to the final allowed address if needed.
- `403` or `429`: stop the workflow and do not switch addresses to bypass a refusal.
- `502`: check that the gateway pool still has working proxies.

## Password and Docker notes

- What others see: the website sees the proxy's address instead of yours; a public proxy sees which site you request and any unencrypted HTTP data, so use HTTPS and never send logins, keys or personal data through public proxies.
- The example has no n8n credentials, and the **Proxy** field of the HTTP Request node cannot use one. Do not save a live gateway password in a workflow file you plan to share. Use a passwordless private listener on loopback.
- Putting the password into the **Proxy** field through `$env` does not work by default in n8n 2.0, which blocks environment variables in expressions (`N8N_BLOCK_ENV_ACCESS_IN_NODE`). Do not switch that protection off for this workflow.
- The **Proxy Workbench Gateway API** credential of the [community node](n8n.md) holds a gateway password, but only for reading gateway counters. It does not authenticate page requests.
- Inside a separate Docker container, `127.0.0.1` points to that container instead of your computer. See [n8n rotating proxy setup](n8n-rotating-proxy.md) and [Docker deployment](docker.md).
- Keep **Retry On Fail** disabled and **Ignore SSL Issues** disabled.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
