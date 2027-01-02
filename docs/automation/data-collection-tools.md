---
layout: guide
lang: en
title: "Five more open-source data collection tools via the local gateway"
description: "Ready proxy settings for BeautifulSoup4, Trafilatura, Cheerio, Colly and rvest through 127.0.0.1:8899."
entrance: proxies
order: 33
---

# Five more open-source data collection tools via the local gateway

[По-русски](data-collection-tools.ru.md)

These tools are already covered in separate guides:

- Python Requests and HTTPX: [clients.md](clients.md), [python-requests-rotating-proxy.md](python-requests-rotating-proxy.md)
- Scrapy, Playwright and Selenium: [browsers-and-scrapers.md](browsers-and-scrapers.md), [scrapy-rotating-proxies.md](scrapy-rotating-proxies.md), [playwright-rotating-proxy.md](playwright-rotating-proxy.md)
- Crawlee: [crawlee.md](crawlee.md)
- changedetection.io, Crawl4AI and Firecrawl: [change-monitor.md](change-monitor.md)
- n8n: [n8n.md](n8n.md), [n8n-rotating-proxy.md](n8n-rotating-proxy.md), [n8n-proxy-workflow.md](n8n-proxy-workflow.md)

Below are ready settings for five more open-source tools. Every example keeps TLS verification on and reads `PROXY_WORKBENCH_GATEWAY_PORT` (default `8899`) and optional `PROXY_WORKBENCH_GATEWAY_TOKEN` from the environment. Examples 1, 3 and 5 explicitly stop on `403` or `429`; examples 2 and 4 do not add explicit `403`/`429` handling.

First check that a passwordless gateway is running and has proxies: `http://127.0.0.1:8899/status`. A password-protected gateway returns `407` without the `Proxy-Authorization` header (`workbench` and `PROXY_WORKBENCH_GATEWAY_TOKEN`).

## 1. BeautifulSoup4 + urllib3 (Python)

Install: `pip install beautifulsoup4 urllib3`.

```python
import os
from bs4 import BeautifulSoup
import urllib3

port = int(os.environ.get("PROXY_WORKBENCH_GATEWAY_PORT", "8899"))
token = os.environ.get("PROXY_WORKBENCH_GATEWAY_TOKEN", "")
proxy_headers = urllib3.make_headers(proxy_basic_auth=f"workbench:{token}") if token else None

http = urllib3.ProxyManager(
    f"http://127.0.0.1:{port}",
    proxy_headers=proxy_headers,
    timeout=urllib3.Timeout(connect=10.0, read=15.0),
    retries=False,
)
try:
    response = http.request("GET", "https://example.org/", redirect=False)
    if response.status in (403, 429):
        raise SystemExit(f"Stopped on HTTP {response.status}")
    if response.status != 200:
        raise SystemExit(f"Unexpected HTTP {response.status}")
    soup = BeautifulSoup(response.data, "html.parser")
    print(soup.title.string.strip() if soup.title and soup.title.string else "")
finally:
    http.clear()
```

## 2. Trafilatura (Python)

Install: `pip install trafilatura`.

Trafilatura uses standard `HTTP_PROXY` and `HTTPS_PROXY` environment variables. Keep certificate verification enabled (`no_ssl=False`) and set limits for timeout, redirects and pause between requests.

```python
import os
from urllib.parse import quote
import trafilatura
from trafilatura.settings import use_config

port = os.environ.get("PROXY_WORKBENCH_GATEWAY_PORT", "8899")
token = os.environ.get("PROXY_WORKBENCH_GATEWAY_TOKEN", "")
auth = f"workbench:{quote(token, safe='')}@" if token else ""
proxy_url = f"http://{auth}127.0.0.1:{port}"

os.environ["HTTP_PROXY"] = proxy_url
os.environ["HTTPS_PROXY"] = proxy_url

config = use_config()
config.set("DEFAULT", "DOWNLOAD_TIMEOUT", "15")
config.set("DEFAULT", "MAX_REDIRECTS", "2")
config.set("DEFAULT", "SLEEP_TIME", "2")

downloaded = trafilatura.fetch_url("https://example.org/", config=config, no_ssl=False)
if downloaded:
    print(trafilatura.extract(downloaded) or "")
```

## 3. Cheerio + undici (Node.js)

Install: `npm install cheerio undici@6`. Requires Node.js 18.17 or later.

```js
import * as cheerio from "cheerio";
import { fetch, ProxyAgent } from "undici";

const port = process.env.PROXY_WORKBENCH_GATEWAY_PORT || "8899";
const token = process.env.PROXY_WORKBENCH_GATEWAY_TOKEN || "";
const auth = token ? `workbench:${encodeURIComponent(token)}@` : "";
const dispatcher = new ProxyAgent(`http://${auth}127.0.0.1:${port}`);

try {
  const response = await fetch("https://example.org/", {
    dispatcher,
    redirect: "manual",
    signal: AbortSignal.timeout(15_000),
  });
  if (response.status === 403 || response.status === 429) {
    throw new Error(`Stopped on HTTP ${response.status}`);
  }
  const html = await response.text();
  const $ = cheerio.load(html);
  console.log($("title").text().trim());
} finally {
  await dispatcher.close();
}
```

## 4. Colly (Go)

Install: `go get github.com/gocolly/colly/v2`. Colly respects `robots.txt` when `IgnoreRobotsTxt` is left `false`.

```go
package main

import (
	"fmt"
	"net/url"
	"os"
	"time"

	"github.com/gocolly/colly/v2"
)

func main() {
	port := os.Getenv("PROXY_WORKBENCH_GATEWAY_PORT")
	if port == "" {
		port = "8899"
	}
	proxyURL := &url.URL{Scheme: "http", Host: "127.0.0.1:" + port}
	if token := os.Getenv("PROXY_WORKBENCH_GATEWAY_TOKEN"); token != "" {
		proxyURL.User = url.UserPassword("workbench", token)
	}

	c := colly.NewCollector(
		colly.AllowedDomains("example.org"),
		colly.MaxDepth(1),
	)
	c.AllowURLRevisit = false
	c.SetRequestTimeout(15 * time.Second)
	if err := c.SetProxy(proxyURL.String()); err != nil {
		panic(err)
	}
	c.Limit(&colly.LimitRule{DomainGlob: "*", Parallelism: 1, Delay: 1 * time.Second})
	c.OnHTML("title", func(e *colly.HTMLElement) {
		fmt.Println(e.Text)
	})
	if err := c.Visit("https://example.org/"); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
```

## 5. rvest + httr2 (R)

Install: `install.packages(c("rvest", "httr2"))`.

```r
library(httr2)
library(rvest)

port <- as.integer(Sys.getenv("PROXY_WORKBENCH_GATEWAY_PORT", unset = "8899"))
token <- Sys.getenv("PROXY_WORKBENCH_GATEWAY_TOKEN", unset = "")

req <- request("https://example.org/") |>
  req_timeout(15) |>
  req_error(is_error = \(resp) FALSE) |>
  req_proxy(
    url = "127.0.0.1",
    port = port,
    username = if (nzchar(token)) "workbench" else NULL,
    password = if (nzchar(token)) token else NULL
  )

resp <- req_perform(req)
status <- resp_status(resp)
if (status %in% c(403L, 429L)) {
  stop(sprintf("Stopped on HTTP %d", status))
}
doc <- read_html(resp_body_string(resp))
print(html_text2(html_element(doc, "title")))
```

## Safety notes

- Never print or commit `PROXY_WORKBENCH_GATEWAY_TOKEN`.
- Keep TLS certificate verification enabled.
- Respect `robots.txt` and site terms. Check [polite-data.md](polite-data.md) first to look for an official API, RSS feed or sitemap.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
