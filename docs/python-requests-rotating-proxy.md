---
layout: guide
lang: en
title: "Check the local gateway before using Python Requests"
description: "Verify that the local gateway has an available pool without contacting a target website."
---

# Check the local gateway before using Python Requests

Verify that the local gateway has an available pool without contacting a target website.

With Workbench running and the gateway enabled, run this in the Python environment where Workbench is installed:

```python
from proxy_workbench.clients import check_gateway
print(check_gateway())
```

This queries the local listener, not a website. A positive integer is a snapshot, not an assurance that every entry works. If it raises a GatewayError indicating an empty pool, review the scan and filters first.

For Requests, use the project's `requests_session()` context manager; for HTTPX, `httpx_client()`. Keep passwords out of logs. For an end-to-end test use one approved private upstream, a credential-free fixture owned by your team and a bounded timeout. Do not retry an access refusal with another address. See [Python clients](clients.md) for installation and error codes.

[All guides](guides.md) · [Privacy and responsible use](privacy.md)
