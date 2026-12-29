"""Selenium (Chrome) through a passwordless local Proxy Workbench port.

Chrome's --proxy-server flag cannot carry a username and password. Point it at
a local Proxy Workbench private listener (which handles upstream authentication
and SOCKS5 transparently) and keep credentials out of browser flags and code.
"""
import os

from selenium import webdriver


def main():
    port = os.environ.get("PROXY_WORKBENCH_GATEWAY_PORT", "8899")
    options = webdriver.ChromeOptions()
    options.add_argument(f"--proxy-server=http://127.0.0.1:{port}")
    options.add_argument("--headless=new")

    driver = webdriver.Chrome(options=options)
    driver.set_page_load_timeout(15)
    try:
        driver.get("https://example.com/")
        print(driver.title)
    finally:
        driver.quit()


if __name__ == "__main__":
    main()
