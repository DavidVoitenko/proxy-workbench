---
layout: guide
lang: ru
title: "Спокойный сбор данных с сайтов"
description: "Ограничение частоты запросов на сайт, уважение Retry-After и правил robots.txt."
entrance: proxies
order: 29
---

# Спокойный сбор данных с сайтов

[English](polite-collection.md)

Когда Proxy Workbench ищет новые открытые списки (`discovery.discover_candidates`), политика `PolitePolicy` включена по умолчанию, чтобы держать спокойный темп и соблюдать правила сайтов. В `collection_run.collect(...)` она необязательна и выключена, пока вы не передадите `polite=PolitePolicy()`.

## Что соблюдается

- **Пауза и предел параллельных запросов на сайт.** По умолчанию идёт не больше одного запроса за раз к одному узлу с паузой `min_interval_s` (по умолчанию `1.0` секунды).
- **`Retry-After`.** Если ответ `429` или `503` содержит заголовок `Retry-After` (число секунд или дату HTTP, не больше 24 часов), дальнейшие запросы к этому узлу отклоняются с ошибкой `SOURCE_RATE_LIMITED` до окончания задержки.
- **`robots.txt` и `Crawl-delay`.** Политика читает `<origin>/robots.txt` (до 128 КиБ, кэш в памяти по умолчанию 1 час), выбирает группу бота (по умолчанию `proxy-workbench`) или `*`, учитывает `Allow`, `Disallow` и `Crawl-delay` (не больше 60 секунд) и останавливается на запрещённых путях или при ответах `401`, `403` (кэшируются как полный запрет) и `429` на запрос `robots.txt`. Коды `404` и `410` разрешают доступ. Если в `collection_run.collect(...)` заданы лимиты запросов или байтов, загрузка `robots.txt` учитывается в них.
- **Без обхода защиты от роботов.** Капчи, проверки на бота и отказы доступа никогда не обходятся.

## Как включить в Python

Передайте `polite=PolitePolicy()` в `collection_run.collect(...)`. Если параметр не задан в `collection_run.collect(...)`, вызов работает точно как раньше. (В `discovery.discover_candidates(...)` при отсутствии параметра используется `PolitePolicy()` по умолчанию.)

```python
from proxy_workbench.proxies.sources import collection_run
from proxy_workbench.proxies.sources.polite import PolitePolicy

policy = PolitePolicy(min_interval_s=1.0, max_concurrent_per_host=1, respect_robots=True)
result = await collection_run.collect(db, urls, [], polite=policy)
```

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
