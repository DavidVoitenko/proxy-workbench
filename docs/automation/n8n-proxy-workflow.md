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

## Import into n8n

1. Start Proxy Workbench and open a [private listener](../proxies/personal.md) or the local gateway on `127.0.0.1:8899`.
2. In n8n, open **Workflows**, click the menu button and choose **Import from File**.
3. Select `docs/automation/n8n-proxy-workflow.json`.
4. The workflow imports inactive (`active: false`) with execution history disabled so responses stay out of n8n logs.
5. Open **Fetch page via proxy** and replace `https://example.org/` with a URL you are allowed to read.
6. If your listener uses another port, update both **Check gateway status** and **Fetch page via proxy**.
7. Click **Execute workflow** to run it once manually.

## What each node does

| Node | Role |
| --- | --- |
| Manual start | Starts the workflow only when you click run |
| Check gateway status | Calls `GET http://127.0.0.1:8899/status` without visiting any website |
| Gateway has proxies | Continues only when `available` is greater than zero |
| Fetch page via proxy | Sends one `GET` through `http://127.0.0.1:8899` with TLS checks enabled, redirects off and retries off |
| Response is 2xx | Splits successful `2xx` replies from errors or refusals |

## Password and Docker notes

- Do not save a live gateway password in a workflow file you plan to share. Use a passwordless private listener on loopback, or inject the password privately through n8n environment variables as described in [n8n rotating proxy setup](n8n-rotating-proxy.md).
- Inside a separate Docker container, `127.0.0.1` points to that container instead of your computer. See [n8n rotating proxy setup](n8n-rotating-proxy.md) and [Docker deployment](docker.md).
- Keep **Retry On Fail** disabled and **Ignore SSL Issues** disabled.

## Stop conditions

- `407`: check the gateway password or use a passwordless local listener.
- `403` or `429`: stop the workflow and do not switch addresses to bypass a refusal.
- `502`: check that the gateway pool still has working proxies.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
