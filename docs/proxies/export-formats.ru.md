---
layout: guide
lang: ru
title: "Дополнительные форматы выгрузки и конвертеры"
description: "Выгрузка проверенных прокси для Playwright, Prometheus file_sd, Surge, 3proxy и nginx stream."
entrance: proxies
order: 26
---

# Дополнительные форматы выгрузки и конвертеры

[English](export-formats.md)

Превратите проверенный список прокси в готовые файлы для Playwright, Prometheus `file_sd_configs`, Surge, 3proxy и nginx `stream`.

## Функции выгрузки в Python

Все пять функций находятся в `proxy_workbench.proxies.export.service` и убирают логины и пароли перед записью:

- `render_playwright(rows)` возвращает JSON-массив объектов `{"server": "..."}` для HTTP, HTTPS и SOCKS5.
- `render_prometheus_sd(rows)` возвращает JSON-массив для Prometheus `file_sd_configs` с `targets` и метками `proxy_protocol` и `proxy_country`.
- `render_surge(rows)` собирает конфиг Surge с разделами `[Proxy]`, `[Proxy Group]` и `[Rule]`. Для пустого списка пишется `FINAL,REJECT`, а не `DIRECT`.
- `render_threeproxy(rows)` собирает правила `parent` для 3proxy. Для пустого списка пишется `deny *`.
- `render_nginx_stream(rows)` собирает блок `stream` для nginx с пулом `upstream`. Для пустого списка пишется `deny all;`.

Строки с неизвестной схемой, управляющими символами, кавычками, фигурными скобками или точкой с запятой пропускаются.

## Отдельные скрипты-конвертеры

Каждый скрипт в `examples/converters/` читает файл со списком прокси (по одному на строку) и печатает результат:

```sh
python examples/converters/playwright.py proxies.txt
python examples/converters/prometheus_sd.py proxies.txt
python examples/converters/surge.py proxies.txt
python examples/converters/threeproxy.py proxies.txt
python examples/converters/nginx_stream.py proxies.txt
python examples/converters/curl.py proxies.txt
python examples/converters/glider.py proxies.txt
python examples/converters/markdown.py proxies.txt
python examples/converters/nginx.py proxies.txt
python examples/converters/quantumult.py proxies.txt
python examples/converters/squid.py proxies.txt
python examples/converters/telegram.py proxies.txt
python examples/converters/xray.py proxies.txt
python examples/converters/zeroomega.py proxies.txt
```

Остальные отдельные конвертеры создают такие файлы:

- `curl.py` — shell-скрипт для проверок через curl; HTTP, SOCKS5 и SOCKS4.
- `glider.py` — конфиг Glider со строкой `forward=` для каждой непустой строки входного файла; без фильтрации и проверки протоколов.
- `markdown.py` — таблица Markdown с типом, адресом и портом; HTTP, SOCKS5 и SOCKS4, без логинов и паролей.
- `nginx.py` — конфиг nginx `stream` для HTTP-прокси без логина и пароля.
- `quantumult.py` — раздел `[server_local]` для Quantumult X; HTTP и SOCKS5.
- `squid.py` — конфиг Squid с родительскими HTTP-прокси, включая указанные логины и пароли.
- `telegram.py` — ссылки на SOCKS5-прокси для Telegram, включая указанные логины и пароли.
- `xray.py` — JSON-конфиг Xray с исходящими подключениями через HTTP и SOCKS5.
- `zeroomega.py` — резервная копия ZeroOmega в JSON для HTTP, SOCKS5 и SOCKS4; логины и пароли поддерживаются только для HTTP-прокси. Перед восстановлением сохраните текущие профили.

Не публикуйте файлы и ссылки с логинами и паролями прокси. Конвертер curl только печатает команды, но не выполняет их.

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
