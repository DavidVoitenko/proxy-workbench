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

Когда Proxy Workbench скачивает страницы или ищет новые открытые списки, политика `PolitePolicy` держит спокойный темп и соблюдает правила сайтов.

## Что соблюдается

- **Пауза и предел параллельных запросов на сайт.** По умолчанию идёт не больше одного запроса за раз к одному узлу с паузой `min_interval_s`.
- **`Retry-After`.** При ответах `429` и `503` программа учитывает задержку и в секундах, и в виде даты HTTP, и не обращается к узлу до её окончания.
- **`robots.txt` и `Crawl-delay`.** Политика читает `<origin>/robots.txt` (до 128 КиБ), выбирает группу бота или `*`, учитывает `Allow`, `Disallow` и `Crawl-delay`, и останавливается при `401`, `403`, `429` или запрещённых путях.
- **Без обхода защиты от роботов.** Капчи, проверки на бота и отказы доступа никогда не обходятся.

## Как включить в Python

Передайте `polite=PolitePolicy()` в `collection_run.collect(...)`. Если параметр не задан, вызов работает точно как раньше.

```python
from proxy_workbench.proxies.sources import collection_run
from proxy_workbench.proxies.sources.polite import PolitePolicy

policy = PolitePolicy(min_interval_s=1.0, max_concurrent_per_host=1, respect_robots=True)
result = await collection_run.collect(db, urls, [], polite=policy)
```

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
