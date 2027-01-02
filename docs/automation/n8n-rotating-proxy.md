---
layout: guide
lang: en
title: "How to set an n8n HTTP Request proxy in Docker or on desktop"
description: "Check the response from your own staging service before connecting an n8n workflow to a proxy."
---

# How to set an n8n HTTP Request proxy in Docker or on desktop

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

## Which address belongs in the Proxy field?

| n8n location | Which address to use |
| --- | --- |
| Same host as the private Desktop listener | `http://127.0.0.1:PORT` with that listener's displayed port. |
| Same private Compose network as the Workbench **gateway** service | `http://gateway:8899` names the service inside the network. The complete proxy URL template is `http://workbench:GATEWAY_PASSWORD@gateway:8899`. Replace the placeholder privately with the URL-encoded **gateway** password, not the API token. Use secret-backed configuration; do not save credentials in a shareable workflow. Do not copy a live password into a shared workflow. |
| Docker Desktop with an approved **host-accessible** listener | `host.docker.internal` names the host, not a particular service. A listener restricted to the host's loopback may be unreachable. Verify the approved network path; don't widen its bind address. |
| Unrelated Linux container | Neither its own loopback nor another network's Compose service name points to the host gateway. Use an administrator-provided internal service or test from the host. |

In 3.3.3 the provided Compose file publishes port 8899 on host loopback by default. This is not a reason to use the container gateway for sensitive accounts or tokens. An immediate connection refusal is a transport problem; a 407 is gateway authentication. Neither calls for repeating the workflow. Disable **Retry On Fail**: it cannot distinguish every transport failure from a refusal. A target 403 means stop; on 429 stop the workflow and respect the service’s retry instructions.

For a single smoke test use one item, a bounded timeout (for example 30,000 milliseconds) and no automatic repeats. Keep **Ignore SSL Issues** disabled. A gateway 502 is not the same as a target 403 or 429: inspect the gateway's pool and private upstream configuration for 502; stop on denial or throttling rather than repeating the workflow.

For a same-host workflow using the standard authenticated desktop/CLI pool, the fixed test address template is `http://session-smoke:GATEWAY_PASSWORD@127.0.0.1:8899`. Inject a URL-encoded gateway secret privately; do not share the expanded workflow. Keep one name for the test. On Compose the same name works with its own gateway password. Never substitute a different session after an access refusal.

[All guides](../pages/free-proxy-guides.md) · [Privacy and responsible use](../privacy.md)

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
