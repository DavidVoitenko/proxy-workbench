---
layout: guide
lang: ru
title: "Поиск API, RSS и карты сайта перед сбором и подпись робота"
description: "Команда polite-check подсказывает официальные каналы данных и по желанию подписывает запросы через Web Bot Auth."
entrance: proxies
order: 32
---

# Поиск API, RSS и карты сайта перед сбором и подпись робота

[In English](polite-data.md)

Прежде чем разбирать HTML-страницы, проверьте, нет ли у сайта готового API, ленты RSS/Atom/JSON или карты сайта. Команда `polite-check` сначала читает `robots.txt`, ищет структурированные каналы и по желанию подписывает HTTPS-запросы через [Web Bot Auth](web-bot-auth.md) (на английском).

## Проверьте сайт аккуратно

Откройте терминал, где установлен Proxy Workbench, и запустите `polite-check` с конечным `https://`-адресом страницы (перенаправления не выполняются). Если нужен локальный прокси, добавьте `--proxy http://127.0.0.1:PORT`.

```sh
proxy-workbench polite-check --url https://example.org/
proxy-workbench polite-check --url https://example.org/ --json
```

Что делает `polite-check`:

1. Читает `/robots.txt` (включая строки `Sitemap:` и `Crawl-delay`, который выводится в отчёте, если он указан). Если путь запрещён или `/robots.txt` вернул `401`/`403`, команда останавливается и страницу не запрашивает.
2. Разбирает заголовки `Link` и теги `<link>` в `<head>`, чтобы найти API (`service-desc`, `describedby`, `api`, OpenAPI), ленты RSS/Atom/JSON и карты сайта.
3. На `/robots.txt` и на самой странице сразу останавливается при `401`, `403`, `429` или (на самой странице) форме проверки человека. Отказы не обходятся и не повторяются.
4. Для не найденных типов по умолчанию проверяет `/sitemap.xml`, `/openapi.json`, `/.well-known/openapi.json`, `/feed.xml` и `/rss.xml` с соблюдением `robots.txt` и лимитом в 8 запросов всего. На этих дополнительных проверках `401`, `403` и `429` сразу прекращают перебор; то, что предложила сама страница, остаётся в отчёте. Флаг `--no-probe` отключает эти проверки.

Перед каждым запросом команда выдерживает `Crawl-delay` сайта (не дольше 60 секунд), поэтому проверка может занять несколько минут. Если страница отправляет на другой адрес, команда назовёт его и остановится. Проверьте его отдельной командой.

## Подпись робота (по желанию)

По умолчанию подпись выключена. Включайте её, только когда вы представляете свой автоматический клиент и хотите, чтобы владелец сайта мог проверить ваш ключ через [Web Bot Auth](web-bot-auth.md) (на английском). Флаги `--key` и `--agent` всегда указываются вместе:

```sh
proxy-workbench polite-check \
  --url https://service.example.test/ \
  --key wba-private/agent.pem \
  --agent https://agent.example.test/.well-known/http-message-signatures-directory
```

Подпись привязана ровно к одному HTTPS-домену. На другие домены и по обычному HTTP она не отправляется, а `/robots.txt` запрашивается без подписи.

## Использование в Python-сборе

Передайте необязательный `bot_signer` в `collection_run.collect(...)` вместе с `PolitePolicy` (подробнее в [Вежливом сборе источников](../proxies/polite-collection.ru.md)). Без `bot_signer` всё работает как раньше.

```python
from proxy_workbench.proxies.sources import collection_run, polite_hints
from proxy_workbench.proxies.sources.polite import PolitePolicy

signer = polite_hints.build_bot_signer(
    key_path="wba-private/agent.pem",
    agent="https://agent.example.test/.well-known/http-message-signatures-directory",
    origin="https://service.example.test",
)
policy = PolitePolicy(min_interval_s=1.0, max_concurrent_per_host=1, respect_robots=True)
result = await collection_run.collect(db, urls, [], polite=policy, bot_signer=signer)
```

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
