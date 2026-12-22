---
layout: guide
lang: en
title: "How to connect Python Requests and HTTPX to the local proxy gateway"
description: "Verify that the local gateway has an available pool without contacting a target website."
---

# How to connect Python Requests and HTTPX to the local proxy gateway

Verify that the local gateway has an available pool without contacting a target website.

With Workbench running and the gateway enabled, run this in the Python environment where Workbench is installed:

```python
from proxy_workbench.clients import check_gateway
print(check_gateway())
```

This queries the local listener, not a website. A positive integer is a snapshot, not an assurance that every entry works. If it raises a GatewayError indicating an empty pool, review the scan and filters first.

For Requests, use the project's `requests_session()` context manager; for HTTPX, `httpx_client()`. Keep passwords out of logs. For an end-to-end test use one approved private upstream, a credential-free fixture owned by your team and a bounded timeout. Do not retry an access refusal with another address. See [Python clients](clients.md) for installation and error codes.

## Configure and verify the listener

For an approved private proxy, in **Sources → Add my proxies** import your own upstream, check it, then choose **Start private gateway**. Use the temporary port displayed there, not the public pool port. The private listener holds the upstream credentials. Keep it on loopback; stop it when finished.

In the same shell as your client (macOS/Linux), set the displayed port, replacing the example number:

```sh
export PROXY_WORKBENCH_GATEWAY_PORT=18899
unset PROXY_WORKBENCH_GATEWAY_TOKEN
```

The token instruction is for the private listener only. For the password-protected public-pool listener, use its current gateway password, never the control API key. Don't print either.

```python
from urllib.parse import urlsplit
from proxy_workbench.clients import requests_session, httpx_client
with requests_session() as session:
    assert urlsplit(session.proxies["https"]).hostname == "127.0.0.1"
with httpx_client() as client:
    print("HTTPX client initialized")
```

These checks initialize the clients without fetching a remote page. Install Requests in your application environment if the optional dependency is missing.

[All guides](guides.md) · [Privacy and responsible use](privacy.md)
