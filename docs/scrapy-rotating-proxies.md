---
layout: guide
lang: en
title: Scrapy rotating proxies with a free, self-checking pool
description: Send Scrapy requests through one local rotating proxy. Set it up in one middleware, keep one proxy for a session, and choose which errors to retry.
---

# Scrapy rotating proxies with a free, self-checking pool

Scrapy sends a request through a proxy when you set `request.meta["proxy"]`. It doesn't come with a proxy list, and it doesn't know which addresses are dead.

Here the list lives outside the spider. [Proxy Workbench](https://davidvoitenko.github.io/proxy-workbench/) finds free proxies, checks them against the site you crawl and serves the working ones behind `127.0.0.1:8899`. The spider needs one setting.

Crawl only sites that allow it, and keep `ROBOTSTXT_OBEY = True`.

## 1. Start the pool

```sh
pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@v3.3.3
proxy-workbench run --url https://example.com/ --check-as-collected --want 20 --watch 30
```

In a second terminal:

```sh
proxy-workbench gateway
```

## 2. Point Scrapy at it

Add a small middleware to `middlewares.py`:

```python
class LocalGatewayMiddleware:
    def process_request(self, request, spider=None):
        request.meta.setdefault("proxy", "http://127.0.0.1:8899")
```

Enable it in `settings.py`. A number below 750 runs it before Scrapy's own proxy middleware, which reads the address:

```python
DOWNLOADER_MIDDLEWARES = {
    "myproject.middlewares.LocalGatewayMiddleware": 740,
}

ROBOTSTXT_OBEY = True
DOWNLOAD_TIMEOUT = 30
CONCURRENT_REQUESTS_PER_DOMAIN = 4
RETRY_TIMES = 1
RETRY_HTTP_CODES = [502, 503, 504]
```

Replace `myproject` with your project name. To send only some requests through proxies, skip the middleware and set `meta={"proxy": "http://127.0.0.1:8899"}` on those requests.

## 3. Keep one proxy per session

The gateway picks a proxy for each new connection, and Scrapy may reuse open ones. If your spider uses cookies, its pages should come from one address. Put a session name into the proxy user name in the middleware:

```python
request.meta.setdefault("proxy", "http://session-crawl1:x@127.0.0.1:8899")
```

A session keeps its proxy for 10 minutes after the last use. If that proxy dies, the session moves to another one, so the address can still change. Names can contain letters, digits and underscores, but no dashes.

Scrapy turns the user name and password into a header for the proxy. The site never sees it.

## 4. Choose what to retry

The gateway already tries up to four proxies when one can't connect, so Scrapy needs few retries of its own:

- **`RETRY_TIMES = 1`** gives a failed request one more chance.
- **502 means the gateway found no working proxy.** On `https://` pages it appears as `TunnelError`. If it repeats, check that `run --watch` is still working.
- **403 and 429 are left out of `RETRY_HTTP_CODES`.** Scrapy retries 429 by default. The site is refusing or asking you to slow down, so stop, then lower `CONCURRENT_REQUESTS_PER_DOMAIN` or turn on `AUTOTHROTTLE_ENABLED`.
- **`DOWNLOAD_TIMEOUT = 30`** stops slow proxies from holding slots. The default is 180 seconds.

If you already have your own list and want rotation inside the spider, look at the [scrapy-rotating-proxies](https://github.com/TeamHG-Memex/scrapy-rotating-proxies) middleware.

## Good to know

- Over plain `http://`, the gateway removes `Cookie` and `Authorization` headers, because a free proxy could read them. Crawl over `https://`.
- Use the HTTP address in Scrapy. Its built-in handlers mostly don't support SOCKS proxies.
- There is also a [ready-made middleware](clients.md#5-connect-an-existing-scrapy-project). It handles a gateway password and turns Scrapy retries off.
- When the pool is empty, requests fail with 502 and never go out directly.

## Next

- [Check proxies against your site first](check-proxies-against-website.md)
- [Rotating proxies in Python requests](python-requests-rotating-proxy.md)
- [What each proxy error means](free-proxies-not-working.md)
