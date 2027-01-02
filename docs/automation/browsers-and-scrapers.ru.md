---
layout: guide
lang: ru
title: "Playwright, Selenium и Scrapy через локальный адрес"
description: "Как использовать прокси с паролем и SOCKS5 в Playwright, Selenium и Scrapy через один локальный адрес HTTP."
entrance: proxies
order: 25
---

# Playwright, Selenium и Scrapy через локальный адрес

[In English](browsers-and-scrapers.md)

Флаг Chrome `--proxy-server` не принимает пароль, а Scrapy сам не работает с SOCKS5. В Proxy Workbench откройте **Источники → Мои прокси**, выберите проверенный прокси с логином и паролем и нажмите **Запустить личный шлюз** (см. [Мои прокси](../proxies/personal.ru.md)). Логин, пароль и SOCKS5 останутся внутри программы, а ваш скрипт увидит один обычный адрес `http://127.0.0.1:PORT`. Пользоваться этим личным шлюзом без пароля сможет любая программа на компьютере.

Готовые файлы:

- [playwright_proxy.py](../../examples/automation-clients/playwright_proxy.py)
- [playwright_proxy.mjs](../../examples/automation-clients/playwright_proxy.mjs)
- [selenium_proxy.py](../../examples/automation-clients/selenium_proxy.py)
- [scrapy_socks5_bridge.py](../../examples/automation-clients/scrapy_socks5_bridge.py)

Подробные проверки описаны на английском: [Playwright](playwright-rotating-proxy.md), [Scrapy](scrapy-rotating-proxies.md) и [Selenium](clients-other-languages.md#selenium-python).

## Playwright (Python)

Для личного порта без пароля задайте `PROXY_WORKBENCH_GATEWAY_PORT` и не задавайте `PROXY_WORKBENCH_GATEWAY_TOKEN`. Для обычного шлюза с паролем передайте пароль через `PROXY_WORKBENCH_GATEWAY_TOKEN`.

```python
import os
from playwright.sync_api import sync_playwright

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
```

Для Node.js возьмите [playwright_proxy.mjs](../../examples/automation-clients/playwright_proxy.mjs) и запустите `node playwright_proxy.mjs`.

## Selenium (Python)

Укажите Chrome локальный порт без пароля. Логин, пароль и SOCKS5 останутся внутри Proxy Workbench, и в аргументах браузера не будет секретов.

```python
import os
from selenium import webdriver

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
```

## Scrapy (SOCKS5 или прокси с паролем через локальный HTTP)

Подключите `ScrapyGatewayMiddleware` (пакет `proxy_workbench` должен быть доступен в окружении Scrapy) или укажите `request.meta["proxy"]` на локальный HTTP-порт без пароля, который сам идёт через ваш SOCKS5 или прокси с паролем. `ScrapyGatewayMiddleware` сам читает `PROXY_WORKBENCH_GATEWAY_PORT` (по умолчанию `8899`) и необязательный `PROXY_WORKBENCH_GATEWAY_TOKEN` из окружения и проверяет `GET /status` при запуске. Для порта без пароля не задавайте `PROXY_WORKBENCH_GATEWAY_TOKEN`. Оставляйте `RETRY_ENABLED = False` и не записывайте заголовки запросов в журнал.

```python
import scrapy

class ExampleSpider(scrapy.Spider):
    name = "example_bridge"
    custom_settings = {
        "DOWNLOADER_MIDDLEWARES": {
            "proxy_workbench.gateway.client_adapters.ScrapyGatewayMiddleware": 760,
        },
        "RETRY_ENABLED": False,
        "REDIRECT_ENABLED": False,
        "CONCURRENT_REQUESTS": 1,
    }

    def start_requests(self):
        yield scrapy.Request("https://example.com/", callback=self.parse, dont_filter=True)

    def parse(self, response):
        yield {"title": response.css("title::text").get()}
```

Запустить файл можно командой `scrapy runspider scrapy_socks5_bridge.py`. В этом же файле есть пример `request_via_local_http` с `meta={"proxy": ..., "dont_retry": True}` без middleware.

## Проверка

1. Для порта без пароля откройте `http://127.0.0.1:PORT/status` перед запуском скрипта. Шлюз с паролем вернёт `407` без заголовка `Proxy-Authorization` (`workbench` и `PROXY_WORKBENCH_GATEWAY_TOKEN`).
2. Убедитесь, что вывелось `Example Domain` (или Scrapy вернул один элемент с полем `title`).
3. Чтобы остановить работу, закройте скрипт или выключите локальный порт в Proxy Workbench.

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
