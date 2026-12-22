---
layout: guide
lang: en
title: "Configure a proxy for an n8n HTTP Request node on desktop or Docker"
description: "Check the response from your own staging service before connecting an n8n workflow to a proxy."
---

# Configure a proxy for an n8n HTTP Request node on desktop or Docker

Check the response from your own staging service before connecting an n8n workflow to a proxy.

Use a manual workflow with a single **HTTP Request** node. Select GET and a credential-free endpoint you control. Leave scheduling off. Run once without a proxy and check the response status and a known field in the response.

Repeat with a private gateway approved for this workflow. If n8n is containerized, its loopback address names the n8n container, not the host. Ask the administrator for the internal address reachable from the container; do not expose the gateway to the public internet.

Compare the response with the direct result. A 403, 429 or challenge is a stop condition. Do not send API keys or personal data through public proxies. See [Docker deployment](docker.md) for the supported network setup.

## Set up one manual request

| Node setting | Value for a smoke test |
| --- | --- |
| Trigger | Manual only |
| Method | GET |
| URL | Your fixture's credential-free health URL |
| Authentication | None |
| Proxy | The private listener address reachable from the n8n process |
| Retry on failure | Off |

When both programs run directly on the same host, the listener URL has the form `http://127.0.0.1:PORT`; replace `PORT` with the displayed private port. This address is **not** valid for reaching the host from inside a separate container. Do not publish a private listener to solve that mismatch. Use a gateway your network administrator has specifically configured for the container, or run the smoke test locally instead.

For a fixture that returns `{"ok":true}`, check both HTTP 200 and the boolean field. A login page with status 200 is a failure, even if n8n marks the request as executed.

[All guides](guides.md) · [Privacy and responsible use](privacy.md)
