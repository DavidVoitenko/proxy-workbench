---
layout: guide
lang: en
title: "Polite source collection"
description: "Limit requests per site, respect Retry-After and follow robots.txt when fetching pages."
entrance: proxies
order: 29
---

# Polite source collection

[Русский](polite-collection.ru.md)

When Proxy Workbench discovers new open lists (`discovery.discover_candidates`), `PolitePolicy` is enabled by default to keep traffic calm and follow site rules. In `collection_run.collect(...)`, it is optional and off unless you pass `polite=PolitePolicy()`.

## What it enforces

- **Per-site spacing and concurrency limit.** At most one request at a time per host by default, with a configurable pause (`min_interval_s`, default `1.0` second) between requests.
- **`Retry-After`.** When an HTTP `429` or `503` response includes `Retry-After` (numeric seconds or an HTTP date, capped at 24 hours), further requests to that host fail with `SOURCE_RATE_LIMITED` until that time passes.
- **`robots.txt` and `Crawl-delay`.** The policy reads `<origin>/robots.txt` (up to 128 KiB, cached in memory for 1 hour by default), matches the bot group (default user agent `proxy-workbench`) or `*`, honors `Allow`, `Disallow` and `Crawl-delay` (capped at 60 seconds), and stops on disallowed paths or on `401`, `403` (cached as disallow-all) and `429` responses from `robots.txt`. `404` and `410` allow access. When request or byte budgets are set in `collection_run.collect(...)`, `robots.txt` fetches count toward them.
- **No anti-bot bypassing.** Captchas, bot checks and access refusals are never bypassed or retried around.

## Using it from Python

Pass `polite=PolitePolicy()` into `collection_run.collect(...)`. When `polite` is omitted in `collection_run.collect(...)`, existing calls behave as before. (In `discovery.discover_candidates(...)`, omitting `polite` uses a default `PolitePolicy()`.)

```python
from proxy_workbench.proxies.sources import collection_run
from proxy_workbench.proxies.sources.polite import PolitePolicy

policy = PolitePolicy(min_interval_s=1.0, max_concurrent_per_host=1, respect_robots=True)
result = await collection_run.collect(db, urls, [], polite=policy)
```

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
