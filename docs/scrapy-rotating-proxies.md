---
layout: guide
lang: en
title: "Verify a Scrapy proxy integration"
description: "Use a single permitted test URL to distinguish a broken Scrapy callback from a gateway configuration problem."
---

# Verify a Scrapy proxy integration

Use a single permitted test URL to distinguish a broken Scrapy callback from a gateway configuration problem.

Start with a saved HTML fixture and run the parser without a network request. Confirm that a known element produces the expected item. If the parser fails, changing the proxy cannot fix it.

For a live integration check, allow only your own staging host and use one approved private upstream. Disable retries for this smoke test. Verify that the spider received the expected marker exactly once. An empty item list alone doesn't tell you whether the parser or the transport failed.

Stop on a refusal, rate limit or challenge. Do not use a proxy pool to continue denied requests. The [client reference](clients.md) describes the Workbench helper and its optional dependencies.

[All guides](guides.md) · [Privacy and responsible use](privacy.md)
