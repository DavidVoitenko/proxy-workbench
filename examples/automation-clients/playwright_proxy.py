"""Playwright (Python) through the local Proxy Workbench address.

Supports either:
- a passwordless local port (for example a private listener that hides an
  upstream password or SOCKS5 proxy), or
- the standard authenticated gateway when PROXY_WORKBENCH_GATEWAY_TOKEN is set.
"""
import os

from playwright.sync_api import sync_playwright


def main():
    port = os.environ.get("PROXY_WORKBENCH_GATEWAY_PORT", "8899")
    proxy = {"server": f"http://127.0.0.1:{port}"}
    token = os.environ.get("PROXY_WORKBENCH_GATEWAY_TOKEN", "")
    if token:
        proxy["username"] = "workbench"
        proxy["password"] = token

    with sync_playwright() as pw:
        browser = pw.chromium.launch(proxy=proxy)
        try:
            page = browser.new_page()
            page.set_default_timeout(15000)
            page.goto("https://example.com/")
            print(page.title())
        finally:
            browser.close()


if __name__ == "__main__":
    main()
