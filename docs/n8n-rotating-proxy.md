---
layout: guide
lang: en
title: "Test an n8n HTTP Request node with an approved gateway"
description: "Check the response from your own staging service before connecting an n8n workflow to a proxy."
---

# Test an n8n HTTP Request node with an approved gateway

Check the response from your own staging service before connecting an n8n workflow to a proxy.

Use a manual workflow with a single **HTTP Request** node. Select GET and a credential-free endpoint you control. Leave scheduling off. Run once without a proxy and check the response status and a known field in the response.

Repeat with a private gateway approved for this workflow. If n8n is containerized, its loopback address names the n8n container, not the host. Ask the administrator for the internal address reachable from the container; do not expose the gateway to the public internet.

Compare the response with the direct result. A 403, 429 or challenge is a stop condition. Do not send API keys or personal data through public proxies. See [Docker deployment](docker.md) for the supported network setup.

[All guides](guides.md) · [Privacy and responsible use](privacy.md)
