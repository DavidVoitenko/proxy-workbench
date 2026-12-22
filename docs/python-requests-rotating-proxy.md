---
layout: guide
lang: en
title: Rotating proxies in Python requests with a free proxy pool
description: Rotate free proxies in Python requests or HTTPX through one local address. Covers why a Session keeps the same IP, sticky sessions, countries and dead proxies.
---

# Rotating proxies in Python requests with a free proxy pool

The usual recipe is a list, `random.choice()` and a `try/except`. It works until half the list is dead, and then most of your code is about proxies.

The alternative is one local proxy address that does the rotation. Your script always uses `http://127.0.0.1:8899`. Behind it, [Proxy Workbench](https://davidvoitenko.github.io/proxy-workbench/) picks a proxy that has already passed a check against your site, and moves on if that one stops answering.

## 1. Fill the pool

You need Python 3.11+, Git and pipx. Desktop builds are on the [home page](https://davidvoitenko.github.io/proxy-workbench/#install).

```sh
pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@v3.3.3
proxy-workbench run --url https://example.com/ --check-as-collected --want 20 --watch 30
```

Use the site you will actually request, and only if you are allowed to. Leave this running. It finds working proxies in public lists and rechecks them every 30 minutes.

## 2. Start the rotating address

In a second terminal:

```sh
proxy-workbench gateway
```

```text
Rotating proxy: 127.0.0.1:8899 (HTTP and SOCKS5 TCP), 20 proxies in the pool. Ctrl+C to stop.
```

The desktop app has the same gateway under **Rotating Gateway**. It sets a password for each run, so copy the full address from there.

## 3. Use it

Choose **one** example. Set `AUTHORIZED_PROBE_URL` to a test page you own or have permission to check, `EXPECTED_MARKER` to known text on that page, and `WORKBENCH_GATEWAY_PASSWORD` to your local gateway password. Use a private approved upstream. Each example sends one GET without following redirects; stop on a refusal (403), rate limit (429), or unexpected content.

**Requests**

```python
import os
from urllib.parse import quote

import requests

gateway = "http://session-smoke:{}@127.0.0.1:8899".format(
    quote(os.environ["WORKBENCH_GATEWAY_PASSWORD"], safe="")
)
target = os.environ["AUTHORIZED_PROBE_URL"]
marker = os.environ["EXPECTED_MARKER"]
if not marker:
    raise SystemExit("Set a nonempty marker before testing.")
with requests.Session() as client:
    client.trust_env = False
    response = client.get(target, proxies={"http": gateway, "https": gateway},
                          timeout=20, allow_redirects=False)
    if response.status_code != 200 or marker not in response.text:
        raise SystemExit(f"Stopped: status {response.status_code} or expected marker missing.")
    print("Probe passed.")
```

**HTTPX**

```python
import os
from urllib.parse import quote

import httpx

gateway = "http://session-smoke:{}@127.0.0.1:8899".format(
    quote(os.environ["WORKBENCH_GATEWAY_PASSWORD"], safe="")
)
target = os.environ["AUTHORIZED_PROBE_URL"]
marker = os.environ["EXPECTED_MARKER"]
if not marker:
    raise SystemExit("Set a nonempty marker before testing.")
with httpx.Client(proxy=gateway, timeout=20, trust_env=False, follow_redirects=False) as client:
    response = client.get(target)
    if response.status_code != 200 or marker not in response.text:
        raise SystemExit(f"Stopped: status {response.status_code} or expected marker missing.")
    print("Probe passed.")
```

The value for the `"https"` key also starts with `http://`. It is the address of the proxy, not of the site.

## Why does my Session keep the same IP?

The gateway changes the proxy for every new **connection**, not for every request. `requests.Session()` and a long-lived `httpx.Client` keep an HTTPS connection open and reuse it, so all their requests leave through one proxy.

You can choose either behaviour:

| You want | Do this |
| --- | --- |
| Reuse an open connection | A client session may reuse an existing TCP connection; this alone does not guarantee a particular exit address. |
| One proxy for a group of requests | Give the group a session name |

A session name goes into the proxy user name. The password can be anything if the gateway has none:

```python
import requests

def through(session_name):
    gateway = f"http://session-{session_name}:x@127.0.0.1:8899"
    return {"http": gateway, "https": gateway}

with requests.Session() as s:
    # Same name, same proxy for up to 10 minutes after the last use.
    s.get("https://example.com/", proxies=through("cart1"), timeout=20)
    s.get("https://example.com/", proxies=through("cart1"), timeout=20)
```

Use letters, digits and underscores in names. A dash separates options, so `session-my-job1` and `session-my-job2` are both read as session `my`.

If the proxy behind a session dies, the session moves to another one. Your code should cope with the address changing.

## Pick a country or protocol

The same user name carries filters:

```python
gateway = "http://country-de_nl-protocol-socks5-latency-1500:x@127.0.0.1:8899"
```

This asks for a German or Dutch SOCKS5 proxy with a measured latency of up to 1,500 ms. Countries come from an offline database, so run `proxy-workbench update-geoip` once before the check. If nothing matches, the gateway answers 502 and does not fall back to a direct connection.

## Handle failures

Even checked free proxies fail. The gateway already tries up to four of them when one can't connect, so your script needs a timeout and a clear stop, not a retry loop:

```python
import requests

try:
    r = requests.get("https://example.com/", proxies=proxies, timeout=20)
except requests.RequestException as error:
    raise SystemExit(f"No answer through the gateway: {type(error).__name__}")

if r.status_code in (403, 429):
    raise SystemExit(f"The site answered {r.status_code}. Stop here.")
r.raise_for_status()
```

A 403 may come from the gateway’s own policy, a proxy, or the target; a 429 indicates throttling somewhere on the route. Stop the run, check the permitted scope and respect any waiting instructions. Do not switch upstreams to continue.

| Gateway answer | Meaning |
| --- | --- |
| 502 | The pool is empty or none of the tried proxies answered. Check that `run --watch` is still working |
| 403 | Access refused. A gateway policy may block a sensitive destination, or the response may come from upstream. Status alone does not identify which layer refused. |
| 407 | The gateway has a password. Use `http://workbench:PASSWORD@127.0.0.1:8899` |

`curl http://127.0.0.1:8899/status` shows how many proxies are available.

## Limits worth knowing

- Over plain `http://`, the gateway removes `Cookie` and `Authorization` headers, because a free proxy could read them. Use `https://`.
- Never pass `verify=False`. A certificate error through a free proxy can mean someone is intercepting the connection.
- Free proxies are slow and short-lived. For work with a deadline, [add your own or paid proxies](personal.md) instead.

## Next

- [Ready-made helpers for requests, HTTPX, Playwright and Scrapy](clients.md)
- [Get proxies as JSON or text from the local API](api.md)
- [What each proxy error means](free-proxies-not-working.md)
