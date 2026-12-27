---
layout: guide
lang: en
title: "Why free proxies fail: 407, 403, 429, timeouts and wrong content"
description: "Recognize the difference between a connection failure, a target refusal and an unexpected response."
---

# Why free proxies fail: 407, 403, 429, timeouts and wrong content

Most free proxies from public lists stop answering within hours or return the wrong page. Recognize the difference between a connection failure, a target refusal and an unexpected response.

## Check free proxies automatically in Proxy Workbench

Instead of testing addresses by hand, Proxy Workbench reads public lists and checks every proxy against the exact site you need. It filters out timeouts, `407` login prompts, `403` blocks, `429` rate limits, bad certificates and HTTP 200 pages with the wrong content, keeping only working proxies.

- See how it works on the [Free proxies](https://proxyworkbench.com/proxies.html) page.
- [Download Proxy Workbench](https://proxyworkbench.com/download.html) for Windows, Mac, Linux or Android.

## What each result means

| Result | What to check |
| --- | --- |
| Timeout | Check that your own target is reachable and the proxy operator allows the connection. A timeout alone does not identify which hop failed. |
| 407 | The proxy requires authentication. Configure only a proxy you own or are authorized to use. Never submit credentials to a public proxy. |
| 403 or a challenge page | Stop. Confirm the intended access with the service owner. |
| 429 | Stop the run and respect the service's retry instructions. |
| Certificate error | Verify the test hostname and certificate chain. Do not disable TLS verification. |
| 200 but wrong content | Check the expected text marker against your target directly. Do not count this result as a pass. |

Use a timestamp and an anonymized error message when asking for help. Leave out tokens, request bodies and full proxy URLs.

## When the protocol is wrong

HTTP and SOCKS5 describe different proxy protocols, not just different port numbers. Match the scheme to the specification from your approved proxy operator. Do not infer the protocol from a port or disable verification because a TLS handshake failed. If the same entry passed yesterday, check the last measurement time and repeat a single authorized health check before relying on it today.

## A proxy can be reachable and still fail the test

If the target returns a login page or challenge with HTTP 200, record a content mismatch, not a pass. A certificate error is not proof of interception on its own: a wrong hostname, clock, certificate chain or proxy configuration can also explain it. Stop rather than disabling verification. When yesterday's entry fails, compare timestamps and inspect the same approved upstream against the same fixture before assuming the site changed.

## Optional: verify a test target locally

This standalone exercise uses only loopback, not a public proxy. In an empty temporary directory on macOS/Linux, start a fixture in one terminal:

```sh
printf 'workbench-fixture-ready\n' > health.txt
python3 -m http.server 8760 --bind 127.0.0.1
```

In another terminal run:

```sh
curl --noproxy '*' --max-time 3 -i http://127.0.0.1:8760/health.txt
```

Expect HTTP 200 and your marker. Request `/missing.txt` instead: expect 404 and no marker. Stop the fixture with Ctrl+C. This proves that the checks distinguish the two responses; it does not prove a remote proxy can reach your laptop.

See also [Privacy and responsible use](../privacy.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
