---
layout: guide
lang: en
title: "Find API, RSS and sitemap before scraping and sign your bot"
description: "Use polite-check to discover official data channels and optionally sign requests with Web Bot Auth."
entrance: proxies
order: 32
---

# Find API, RSS and sitemap before scraping and sign your bot

[По-русски](polite-data.ru.md)

Before parsing HTML pages, check whether the site already offers an API, an RSS/Atom/JSON feed or a sitemap. The `polite-check` command checks `robots.txt` first, looks for structured channels and can optionally sign HTTPS requests using [Web Bot Auth](web-bot-auth.md).

## Check a site politely

Open a terminal where Proxy Workbench is installed and run `polite-check` with the final `https://` address of the page (redirects are not followed). Add `--proxy http://127.0.0.1:PORT` if you want the request to go through a local proxy.

```sh
proxy-workbench polite-check --url https://example.org/
proxy-workbench polite-check --url https://example.org/ --json
```

What `polite-check` does:

1. Reads `/robots.txt` (including `Sitemap:` lines and `Crawl-delay`, which is shown in the output if present). If the target URL is disallowed or `/robots.txt` returns `401`/`403`, it stops without requesting the page.
2. Reads HTTP `Link` headers and HTML `<link>` tags in `<head>` to find API definitions (`service-desc`, `describedby`, `api`, OpenAPI), RSS/Atom/JSON feeds and sitemaps.
3. On `/robots.txt` and the target page, stops immediately on `401`, `403`, `429` or (on the target page) a human verification form. It never retries around a refusal.
4. For categories still missing, by default probes `/sitemap.xml`, `/openapi.json`, `/.well-known/openapi.json`, `/feed.xml` and `/rss.xml` (respecting `robots.txt` and a limit of 8 requests total). During these extra checks, `401`, `403` and `429` end the guessing at once; what the page itself offered stays in the report. Pass `--no-probe` to skip those checks.

The command waits the `Crawl-delay` of the site (at most 60 seconds) before every request, so one check can take a few minutes. If the page sends on to another address, the command names that address and stops. Check it with a command of its own.

## Sign your automated client (opt-in)

Signing is turned off by default. Turn it on only when you operate a named client and want the site owner to verify your key via [Web Bot Auth](web-bot-auth.md). Always pass `--key` and `--agent` together:

```sh
proxy-workbench polite-check \
  --url https://service.example.test/ \
  --key wba-private/agent.pem \
  --agent https://agent.example.test/.well-known/http-message-signatures-directory
```

The signature is pinned to one exact HTTPS origin. It is never sent to a different domain or over plain HTTP, and `/robots.txt` is fetched unsigned.

## Use from Python collection

Pass an optional `bot_signer` into `collection_run.collect(...)` together with `PolitePolicy` (see [Polite source collection](../proxies/polite-collection.md)). When `bot_signer` is omitted, behavior stays unchanged.

```python
from proxy_workbench.proxies.sources import collection_run, polite_hints
from proxy_workbench.proxies.sources.polite import PolitePolicy

signer = polite_hints.build_bot_signer(
    key_path="wba-private/agent.pem",
    agent="https://agent.example.test/.well-known/http-message-signatures-directory",
    origin="https://service.example.test",
)
policy = PolitePolicy(min_interval_s=1.0, max_concurrent_per_host=1, respect_robots=True)
result = await collection_run.collect(db, urls, [], polite=policy, bot_signer=signer)
```

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
