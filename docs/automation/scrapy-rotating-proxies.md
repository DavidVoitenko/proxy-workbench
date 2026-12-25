---
layout: guide
lang: en
title: "How to set a Scrapy proxy and verify the downloader middleware"
description: "Use a single permitted test URL to distinguish a broken Scrapy callback from a gateway configuration problem."
---

# How to set a Scrapy proxy and verify the downloader middleware

Use a single permitted test URL to distinguish a broken Scrapy callback from a gateway configuration problem.

Start with a saved HTML fixture and run the parser without a network request. Confirm that a known element produces the expected item. If the parser fails, changing the proxy cannot fix it.

For a live integration check, allow only your own staging host and use one approved private upstream. Disable retries for this smoke test. Verify that the spider received the expected marker exactly once. An empty item list alone doesn't tell you whether the parser or the transport failed.

Stop on a refusal, rate limit or challenge. Do not use a proxy pool to continue denied requests. The [client reference](clients.md) describes the Workbench helper and its optional dependencies.

## Wire the Workbench middleware into Scrapy

Use the same Python environment for Scrapy and Workbench. After the private listener is running, append this to the test project's `settings.py`:

```python
DOWNLOADER_MIDDLEWARES = {
    **globals().get("DOWNLOADER_MIDDLEWARES", {}),
    "proxy_workbench.gateway.client_adapters.ScrapyGatewayMiddleware": 760,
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

## Check the callback on the non-forwarding fixture

For the fixture used by `python -m tests.support.local_clients`, use one start URL, `http://workbench.invalid/local-only`, and assert `response.css("title::text").get() == "ok-fixture"`. The fixture implements the response itself; the hostname is not resolved publicly. For a real staging check, replace both the URL and the marker with values approved by the owner. Do not follow links from the response or retry a refusal. A single observed request and one expected item are stronger evidence than a crawler that exits without an error.

Unlike a spider that carries a local proxy list around, Workbench's supported middleware connects the spider to one configured local gateway. This lets you check an approved upstream against a target marker before the crawl and inspect a single fixture callback afterward. Its documented middleware disables downloader retries for the request. Keep cookies, headers and serialized request objects out of logs. If a workflow requires a stable authorized path, use one private upstream; a cookie jar maintains application state, not IP identity.

The supplied middleware owns its proxy settings. When testing an existing, separately configured Scrapy client that already sets `request.meta["proxy"]`, the same **fixed** standard desktop/CLI proxy username `session-smoke` can identify its approved test flow. Use either configuration mechanism, not both; never serialize a credential-bearing request. Keep the fixture, upstream and test name unchanged across callbacks.

[All guides](../pages/free-proxy-guides.md) · [Privacy and responsible use](../privacy.md)

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
