---
layout: guide
lang: en
title: "Read a failed proxy check"
description: "Recognize the difference between a connection failure, a target refusal and an unexpected response."
---

# Read a failed proxy check

Recognize the difference between a connection failure, a target refusal and an unexpected response.

| Result | What to check |
| --- | --- |
| Timeout | Check that your own fixture is listening and the proxy operator allows the connection. A timeout alone does not identify which hop failed. |
| 407 | The proxy requires authentication. Configure only a proxy you own or are authorized to use. Never submit credentials to a public proxy. |
| 403 or a challenge page | Stop. Confirm the intended access with the service owner. |
| 429 | Stop the run and respect the service's retry instructions. |
| Certificate error | Verify the test hostname and certificate chain. Do not disable TLS verification. |
| 200 but wrong content | Check the marker against your fixture directly. Do not count this result as a pass. |

Use a timestamp and an anonymized error message when asking for help. Leave out tokens, request bodies and full proxy URLs.

[All guides](guides.md) · [Privacy and responsible use](privacy.md)
