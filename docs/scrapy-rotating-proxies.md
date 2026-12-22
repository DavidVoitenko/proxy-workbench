---
layout: guide
lang: en
title: "Configure the Scrapy proxy middleware for one authorized staging check"
description: "Use a single permitted test URL to distinguish a broken Scrapy callback from a gateway configuration problem."
---

# Configure the Scrapy proxy middleware for one authorized staging check

Use a single permitted test URL to distinguish a broken Scrapy callback from a gateway configuration problem.

Start with a saved HTML fixture and run the parser without a network request. Confirm that a known element produces the expected item. If the parser fails, changing the proxy cannot fix it.

For a live integration check, allow only your own staging host and use one approved private upstream. Disable retries for this smoke test. Verify that the spider received the expected marker exactly once. An empty item list alone doesn't tell you whether the parser or the transport failed.

Stop on a refusal, rate limit or challenge. Do not use a proxy pool to continue denied requests. The [client reference](clients.md) describes the Workbench helper and its optional dependencies.

## Wire the Workbench middleware into Scrapy

Use the same Python environment for Scrapy and Workbench. After the private listener is running, append this to the test project's `settings.py`:

```python
DOWNLOADER_MIDDLEWARES = {
    **globals().get("DOWNLOADER_MIDDLEWARES", {}),
    "proxy_workbench.clients.ScrapyGatewayMiddleware": 760,
}
RETRY_ENABLED = False
REDIRECT_ENABLED = False
CONCURRENT_REQUESTS = 1
```

Check the effective settings from the Scrapy project directory, without running a crawl:

```sh
scrapy settings --get DOWNLOADER_MIDDLEWARES
```

Look for the Workbench middleware at 760. For a live smoke test, use one start URL on your own staging host and a callback that reads one marker and yields no follow-up requests. Do not log request headers: they may carry local gateway authentication.

[All guides](guides.md) · [Privacy and responsible use](privacy.md)
