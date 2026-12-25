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

## Make one request through a controlled gateway

For the project's non-forwarding loopback fixture below, the target URL is intentionally under `.invalid`: the fixture acts as the upstream, returns synthetic HTML itself and never resolves the hostname. This is not a public test URL. For a live deployment, supply your own authorized staging URL, one approved private upstream and no credentials in the request.

```python
from proxy_workbench.clients import httpx_client
with httpx_client() as client:
    result = client.get("http://workbench.invalid/local-only",
                         timeout=4, follow_redirects=False)
    if result.status_code in (403, 429):
        raise SystemExit(f"Stopped: status {result.status_code}")
    if result.status_code != 200 or "ok-fixture" not in result.text:
        raise SystemExit("Stopped: unexpected page")
```

### Python Requests: one GET, no redirects

Use this **instead of**, not after, the HTTPX example for the same smoke test.

```python
from proxy_workbench.clients import requests_session
with requests_session() as session:
    result = session.get("http://workbench.invalid/local-only",
                         timeout=4, allow_redirects=False)
    if result.status_code in (403, 429):
        raise SystemExit(f"Stopped: status {result.status_code}")
    if result.status_code != 200 or "ok-fixture" not in result.text:
        raise SystemExit("Stopped: unexpected page")
```

A 403 is an access refusal; a 429 requests a pause. Stop the whole run on either, or on an unexpected challenge page even if it returns HTTP 200. Don't switch upstreams or turn on automatic retries.

Connection reuse is normal: one Session can reuse a TCP connection. Neither a persistent connection nor a fresh one guarantees a particular IP. The goal here is one correctly routed request, not a new identity. In a trusted checkout with the optional clients and Chrome installed, `python -m tests.support.local_clients` sets up the local fixture and exercises all four clients.

## What address does my app connect to?

The standard local gateway defaults to `http://127.0.0.1:8899`; the private listener may have a different displayed port. For the standard listener, configure `PROXY_WORKBENCH_GATEWAY_PORT=8899` and supply its gateway password through `PROXY_WORKBENCH_GATEWAY_TOKEN` in your environment. Do **not** substitute the control API token or put a real secret into a proxy URL in logs or source code. The helpers above configure both HTTP and HTTPS and attach the gateway credential to the proxy hop.

With a single **owned or authorized** test upstream and the listener running, this Requests example makes one call to your credential-free fixture. Set `WORKBENCH_FIXTURE_URL` to the URL agreed for this test. Use HTTPS for a live fixture; the project's non-forwarding loopback harness alone uses an HTTP test URL.

```python
import os
from proxy_workbench.clients import requests_session
with requests_session(port=8899) as session:
    reply = session.get(os.environ["WORKBENCH_FIXTURE_URL"],
                        timeout=4, allow_redirects=False)
    if reply.status_code != 200 or "workbench-fixture-ready" not in reply.text:
        raise SystemExit(f"Stopped: unexpected fixture response ({reply.status_code})")
```

| Status | Next action |
| --- | --- |
| 407 | Verify the current gateway password and port. Do not forward the password to the target. |
| 502 | The gateway could not complete the request. Check the local pool and the authorized upstream; this is not evidence that the site returned 502. |
| 403 or a challenge, including one returned with 200 | Stop. Confirm the test is permitted and the expected marker is correct. |
| 429 | Stop the run and respect the service's waiting instructions. |

A client session can reuse transport connections. If a selected upstream goes offline, do not assume the same exit address persists for the rest of the workflow; one authorized private upstream is simpler when reproducibility matters.

## Run the standard gateway and connect without a Workbench helper

Use an isolated data directory whose current export contains only your approved test upstreams. Supply the gateway password in the process environment using your secret manager. This POSIX shell guard checks that the variable exists without printing its value. Do not bind the listener to your LAN for this test.

```sh
: "${PROXY_WORKBENCH_GATEWAY_TOKEN:?Set the gateway password privately first}"
proxy-workbench gateway --data ./fixture-run --host 127.0.0.1 --port 8899
```

With the gateway running, here is the equivalent ordinary Requests call. `session-smoke` is one **fixed** name for your test, not a way to generate a different exit for each request. URL-encoding the password keeps punctuation from being interpreted as part of the address. Set `WORKBENCH_FIXTURE_URL` to the approved, non-sensitive health URL.

```python
import os
from urllib.parse import quote
import requests

password = quote(os.environ["PROXY_WORKBENCH_GATEWAY_TOKEN"], safe="")
proxy = f"http://session-smoke:{password}@127.0.0.1:8899"
with requests.Session() as client:
    client.trust_env = False
    try:
        response = client.get(os.environ["WORKBENCH_FIXTURE_URL"],
                              proxies={"http": proxy, "https": proxy},
                              timeout=4, allow_redirects=False)
    except requests.RequestException:
        raise SystemExit("Stopped: could not reach the fixture via the gateway") from None
    if response.status_code != 200 or "workbench-fixture-ready" not in response.text:
        raise SystemExit(f"Stopped: unexpected fixture response ({response.status_code})")
```

Never print the proxy URL. For Compose use its documented login `workbench` and gateway password; don't assume that optional usernames from the desktop/CLI pool are available there. For the standard pool a named session defaults to a 600-second idle lifetime. Reuse renews it while the upstream remains eligible; expiry or upstream failure can change the route. If a location is part of an authorized regional test, select it once before starting (for example the fixed username `country-de-session-smoke`). Keep that selection unchanged on refusals or certificate errors.

[All guides](../pages/free-proxy-guides.md) · [Privacy and responsible use](../privacy.md)

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
