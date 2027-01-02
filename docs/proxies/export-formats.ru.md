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

## Tinyproxy (версия из исходного кода)

Создайте конфиг Tinyproxy для первого корректного URL прокси HTTP или SOCKS5
с явным портом. Остальные URL пропускаются. Tinyproxy выбирает последнее
подходящее правило, поэтому скрипт записывает только один прокси по умолчанию,
а не список для переключения при сбоях.

```sh
python examples/converters/tinyproxy.py proxies.txt > tinyproxy.conf
```

Если подходящих строк нет, команда завершается с кодом 1 и не выводит конфиг;
перед запуском Tinyproxy проверьте код завершения. Конфиг слушает только
`127.0.0.1:8888`. Поддерживаются логины и пароли, которые после декодирования
URL состоят только из незарезервированных ASCII-символов. Они сохраняются
в открытом виде. Не передавайте этот файл другим людям.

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

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
