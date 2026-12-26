"""Scrapy through Proxy Workbench: turns upstream SOCKS5 or auth into local HTTP.

Run with:
    scrapy runspider scrapy_socks5_bridge.py

Set PROXY_WORKBENCH_GATEWAY_PORT (default 8899). When using a passwordless
private listener that wraps a SOCKS5 or authenticated proxy, unset
PROXY_WORKBENCH_GATEWAY_TOKEN.
"""
import os

import scrapy


LOCAL_PORT = os.environ.get("PROXY_WORKBENCH_GATEWAY_PORT", "8899")
LOCAL_PROXY = f"http://127.0.0.1:{LOCAL_PORT}"


class ExampleSpider(scrapy.Spider):
    name = "example_bridge"
    custom_settings = {
        "DOWNLOADER_MIDDLEWARES": {
            "proxy_workbench.gateway.client_adapters.ScrapyGatewayMiddleware": 760,
        },
        "RETRY_ENABLED": False,
        "REDIRECT_ENABLED": False,
        "CONCURRENT_REQUESTS": 1,
        "DOWNLOAD_TIMEOUT": 15,
        "LOG_LEVEL": "INFO",
    }

    def start_requests(self):
        yield scrapy.Request(
            "https://example.com/",
            callback=self.parse,
            dont_filter=True,
        )

    def parse(self, response):
        yield {"title": response.css("title::text").get()}


# Alternative when you do not use ScrapyGatewayMiddleware (for a passwordless
# local port wrapping SOCKS5 or an authenticated upstream):
def request_via_local_http(url, callback):
    return scrapy.Request(
        url,
        callback=callback,
        meta={"proxy": LOCAL_PROXY},
        dont_retry=True,
    )
