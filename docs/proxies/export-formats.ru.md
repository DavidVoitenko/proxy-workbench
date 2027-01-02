---
layout: guide
lang: ru
title: "Выгрузка прокси для другой программы"
description: "Выгрузка проверенных прокси для 3proxy, Squid, nginx stream, Glider, Xray, ProxyChains, Surge, Quantumult X, Playwright, Prometheus, ZeroOmega, curl, Telegram и Markdown."
entrance: proxies
order: 26
---

# Выгрузка прокси для другой программы

[English](export-formats.md)

Превратите проверенный список прокси в готовые файлы для 14 внешних программ: **3proxy**, **Squid**, **nginx stream**, **Glider**, **Xray-core**, **ProxyChains**, **Surge**, **Quantumult X**, **Playwright**, **Prometheus** (`file_sd_configs`), **ZeroOmega**, **curl**, **Telegram** и **Markdown**.

## Выбор программы в окне, командной строке и API

1. На странице **Результаты** прежние кнопки **TXT**, **CSV**, **JSON**, **PAC**, **Clash** и **sing-box** работают как раньше.
2. Рядом в меню **Для другой программы** выберите нужную программу. Программа покажет, сколько адресов подошло, сколько пропущено и почему: неподдерживаемый протокол (с разбивкой по протоколам), неверный адрес, повторы или предел формата.
3. Нажмите **Скачать файл**. Старые кнопки скачивания не менялись. Команда после выгрузки в окне не задаётся: для этого есть командная строка и файл настроек ([выгрузка по расписанию](scheduled-export.ru.md)).

Один и тот же ключ формата работает в командной строке и в обоих API и даёт одинаковый файл:

```sh
proxy-workbench get --data ./my-run --format 3proxy
proxy-workbench get --data ./my-run --format squid
proxy-workbench get --data ./my-run --format playwright
```

- **Командная строка:** `proxy-workbench get --format <key>` принимает `3proxy`, `squid`, `nginx`, `glider`, `xray`, `proxychains`, `surge`, `quantumult`, `playwright`, `prometheus`, `zeroomega`, `curl`, `telegram` и `markdown` (а также псевдонимы `threeproxy`, `nginx_stream` и `prometheus_sd`).
- **Старое API:** `GET /proxies?format=<key>` и `GET /random?format=<key>` возвращают файл с заголовками `X-Export-Included` и `X-Export-Skipped`.
- **API v1:** `POST /v1/exports` с `{"kind": "published", "format": "<key>"}`, затем `GET /v1/exports/{id}/download/{file}`.
- **API окна:** `GET /api/export-program` отдаёт список программ, `GET /api/export-program?format=<key>` — счётчики и причины пропусков, `GET /api/download/program/<key>` — сам файл.

## Безопасность и проверка

- **Пустой список никогда не выходит напрямую.** Если ни один адрес не подошёл, файл закрывает соединения: `deny *` (3proxy), `http_access deny all` (Squid), `deny all;` (nginx), `forward=reject://` (Glider), `blackhole` (Xray), `http 127.0.0.1 9` (ProxyChains), `FINAL,REJECT` (Surge), `final, reject` (Quantumult X), `[]` (Playwright и Prometheus), профиль блокировки (ZeroOmega) и выход с ошибкой в скрипте `curl`.
- **Веса `parent` в 3proxy в сумме равны 1000.** Раньше в каждой строке писалось `parent 1000`, из-за чего 3proxy строил цепочку сразу через все прокси. Теперь 1000 делится поровну между записями одной группы, и каждое соединение идёт ровно через один прокси.
- **Surge и Quantumult X проверены только по форме.** Для Linux нет их бинарных файлов, чтобы запустить их в автопроверке, и окно честно предупреждает об этом при выборе формата. Девять остальных программ (`3proxy`, `Squid`, `nginx`, `Glider`, `Xray`, `ProxyChains`, `Prometheus`, `Playwright` и `ZeroOmega`) проверяются на поддельных локальных прокси в `.github/workflows/export-real.yml`; `curl`, `Telegram` и `Markdown` проверяются только по тексту вывода в автотестах.
- **Логины и пароли убираются.** Недопустимые схемы, управляющие символы, кавычки, фигурные скобки, точки с запятой и учётные данные пропускаются или очищаются до записи.

## Функции выгрузки в Python

Все 14 программ доступны через `proxy_workbench.proxies.export.programs.render_program(key, rows)` (возвращает текст, счётчики, причины пропусков и предупреждения) и через отдельные функции в `proxy_workbench.proxies.export.service`:

- `render_threeproxy(rows)`, `render_squid(rows)`, `render_nginx_stream(rows)`, `render_glider(rows)`, `render_xray(rows)`, `render_proxychains_conf(rows)`
- `render_surge(rows)`, `render_quantumult(rows)`, `render_playwright(rows)`, `render_prometheus_sd(rows)`, `render_zeroomega(rows)`
- `render_curl_script(rows)`, `render_telegram_links(rows)`, `render_markdown_table(rows)`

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
