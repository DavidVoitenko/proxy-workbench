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

Найденные прокси можно сразу сохранить файлом для своей программы. Их 14: 3proxy, Squid, nginx, Glider, Xray, ProxyChains, Surge, Quantumult X, Playwright, Prometheus, ZeroOmega, curl, Telegram и Markdown.

## Сохранить файл в окне программы

1. Найдите прокси и откройте их список. В обычном виде нажмите **Прокси → Фильтры и экспорт**, в расширенном режиме откройте **Результаты** и раздел **Сохранить или использовать список**.
2. В списке **Для другой программы** выберите свою программу. Под списком сразу видно, сколько прокси вошло в файл, какие не вошли и почему.
3. Нажмите **Сохранить файл**.

Если не подошёл ни один прокси, окно так и скажет, и сохранять будет нечего. Прежние кнопки **TXT**, **CSV**, **JSON**, **PAC**, **Clash** и **sing-box** работают как раньше. Команда после выгрузки в окне не задаётся, для неё есть [выгрузка по расписанию](scheduled-export.ru.md).

## Что делать с файлом

| Программа | Какие прокси берёт | Как использовать файл |
| --- | --- | --- |
| 3proxy | HTTP, SOCKS4, SOCKS5 | Запустите `3proxy 3proxy.cfg` и укажите прокси `http://127.0.0.1:3128` |
| Squid | HTTP | Запустите `squid -N -f squid.conf` и укажите прокси `http://127.0.0.1:3128` |
| nginx | HTTP, SOCKS4, SOCKS5 | Добавьте в `nginx.conf` вне блока `http` строку `include` с путём к файлу. Нужен модуль `stream`. Порты `127.0.0.1`: 3128 для HTTP, 1080 для SOCKS5, 1081 для SOCKS4 |
| Glider | HTTP, SOCKS4, SOCKS5 | Запустите `glider -config glider.conf` и укажите прокси `http://127.0.0.1:3128` |
| Xray 25.10.15 и новее | HTTP, SOCKS5 | Запустите `xray run -c xray.json` и укажите прокси `socks5://127.0.0.1:1080` |
| ProxyChains | HTTP, SOCKS4, SOCKS5 | `proxychains4 -f proxychains.conf curl https://example.com` |
| Surge | HTTP, HTTPS, SOCKS5 | Откройте файл как профиль |
| Quantumult X | HTTP, SOCKS5 | Перенесите разделы файла в свою настройку |
| Playwright | HTTP, HTTPS, SOCKS5 | Каждая запись списка подходит для `launch({ proxy: запись })` |
| Prometheus | все | Назовите файл в `file_sd_configs` |
| ZeroOmega | HTTP, SOCKS4, SOCKS5 | **Импорт/Экспорт → Восстановить из файла**. Профили, которые уже есть, будут заменены, поэтому сначала сохраните их |
| curl | HTTP, SOCKS4, SOCKS5 | `sh proxies-curl.sh` показывает код ответа через каждый прокси |
| Telegram | SOCKS5 | Откройте любую ссылку из файла |
| Markdown | все | Готовая таблица адресов |

В файл для 3proxy входит до 1000 прокси, в остальные до 200, лучшие по рейтингу.

## Почему прокси не вошёл в файл

- **Программа не принимает такой вид.** Например, Squid умеет передавать запросы только HTTP-прокси.
- **Прокси с паролем.** Пароль в файл не пишется, а без него прокси откажет.
- **Имя вместо IP-адреса.** 3proxy, nginx и ProxyChains ищут адреса имён при запуске. Одно неработающее имя не даст им запуститься, поэтому в эти файлы идут только IP-адреса.
- **Повреждённый адрес, повтор или предел файла.**

## Командная строка и API

Ключ программы везде один, и файл получается одинаковый:

```sh
proxy-workbench get --data ./my-run --format 3proxy > 3proxy.cfg
proxy-workbench get --data ./my-run --format squid --country DE > squid.conf
proxy-workbench get --data ./my-run --format playwright > playwright.json
```

Ключи: `3proxy`, `squid`, `nginx`, `glider`, `xray`, `proxychains`, `surge`, `quantumult`, `playwright`, `prometheus`, `zeroomega`, `curl`, `telegram`, `markdown`. Команда пишет в поток ошибок, что не вошло, и завершается с кодом 1, если не подошёл ни один прокси.

- **Простое API:** `GET /proxies?format=<ключ>` и `GET /random?format=<ключ>`. Сколько прокси вошло и не вошло, говорят заголовки `X-Export-Included` и `X-Export-Skipped`.
- **API v1:** `POST /v1/exports` с телом `{"kind": "published", "format": "<ключ>"}`, затем `GET /v1/exports/{id}/download/{file}`.

## Что проверено

- **Каждое соединение идёт через один прокси.** Проверка на Linux запускает 3proxy, Squid, nginx, Glider, Xray, ProxyChains, Playwright и ZeroOmega с этими файлами и считает, какой прокси передал каждый запрос. Файл Prometheus проверяет `promtool`. Сама проверка лежит в `.github/workflows/export-real.yml`.
- **Пустой список не выходит напрямую.** Командная строка и API и тогда отдают файл, но он закрыт: 3proxy, Squid, nginx, Glider и Xray отказывают в соединении, ProxyChains, Playwright и ZeroOmega получают адрес, на котором никто не отвечает.
- **У Surge и Quantumult X проверена только форма файла.** Они есть только для устройств Apple, и окно говорит об этом при выборе.

## Функции выгрузки в Python

`proxy_workbench.proxies.export.programs.render_program(key, rows)` возвращает текст файла, числа и причины. Отдельные функции лежат в `proxy_workbench.proxies.export.service`, логины и пароли они в файл не пишут:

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
