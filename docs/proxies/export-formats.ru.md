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

## Проверка сгенерированных конфигураций

Запустите необязательную проверку на стандартной библиотеке Python в
локальной установке Docker (контейнеры Linux):

```sh
python examples/converters/verify.py
```

Скрипт создаёт пример конфигурации и конфигурацию для пустого списка с помощью
отдельных конвертеров nginx, Squid и Xray. Каждая программа проверяет
конфигурацию в официальном образе с фиксированной версией, без запуска
прокси-сервера. Используются только тестовые адреса из диапазонов для
документации. Подключается только сгенерированный файл в режиме чтения,
а каждый контейнер запускается с `--network none`. Если образа ещё нет
локально, Docker может его загрузить. Используются следующие образы и
команды проверки (обычные точки входа контейнеров заменяются):

- `nginx:1.30.9-trixie`: `/usr/sbin/nginx -t -c /tmp/proxy-workbench-check.conf`.
- `ubuntu/squid:7.2-26.04_stable`: `/usr/sbin/squid -k parse -f /tmp/proxy-workbench-check.conf`.
- `ghcr.io/xtls/xray-core:26.12.22`: `/usr/local/bin/xray run -test -config /tmp/proxy-workbench-check.json`.

По каждой программе выводится одна строка с результатами обеих проверок:
accepted, rejected (с сообщением об ошибке) или skipped, если Docker
или его демон недоступен. При ошибке код завершения равен 1. Пропуск не
означает успешную проверку. Это необязательная ручная проверка, а не часть CI
и не проверка доступности прокси.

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
