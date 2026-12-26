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

When Proxy Workbench fetches remote pages or discovers new open lists, `PolitePolicy` keeps traffic calm and follows site rules.

## What it enforces

- **Per-site spacing and concurrency limit.** At most one request at a time per host by default, with a configurable pause (`min_interval_s`) between requests.
- **`Retry-After`.** On HTTP `429` or `503`, both numeric seconds and HTTP dates pause further requests to that host until the requested time passes.
- **`robots.txt` and `Crawl-delay`.** The policy reads `<origin>/robots.txt` (up to 128 KiB), matches the bot group or `*`, honors `Allow`, `Disallow` and `Crawl-delay`, and stops on `401`, `403`, `429` or disallowed paths.
- **No anti-bot bypassing.** Captchas, bot checks and access refusals are never bypassed or retried around.

## Using it from Python

Pass `polite=PolitePolicy()` into `collection_run.collect(...)`. When `polite` is omitted, existing calls behave as before.

```python
from proxy_workbench.proxies.sources import collection_run
from proxy_workbench.proxies.sources.polite import PolitePolicy

policy = PolitePolicy(min_interval_s=1.0, max_concurrent_per_host=1, respect_robots=True)
result = await collection_run.collect(db, urls, [], polite=policy)
```

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
