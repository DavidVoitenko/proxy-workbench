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

Каждый скрипт в `examples/converters/` читает файл со списком прокси (по одному на строку) и печатает готовый конфиг:

```sh
python examples/converters/playwright.py proxies.txt
python examples/converters/prometheus_sd.py proxies.txt
python examples/converters/surge.py proxies.txt
python examples/converters/threeproxy.py proxies.txt
python examples/converters/nginx_stream.py proxies.txt
```

### Privoxy (версия из репозитория)

Создайте конфигурацию Privoxy, принимающего соединения только на `127.0.0.1:8118`:

```sh
python examples/converters/privoxy.py proxies.txt > privoxy.cfg
```

Скрипт берёт первый подходящий URL HTTP или SOCKS5 с явно указанным портом.
URL HTTP с логином пропускаются. Логины SOCKS5 сохраняются, только если
их можно безопасно записать в конфигурацию (буквы латиницы, цифры, `.`, `_`,
`~`, `-`). Если файл содержит пароль, храните его в закрытом месте.
Некорректные строки пропускаются; при пустом или полностью некорректном списке
скрипт завершится с кодом 1 и не создаст конфигурацию. Перед использованием
результата проверьте код завершения.

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
