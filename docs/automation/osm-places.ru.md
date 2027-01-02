---
layout: guide
lang: ru
title: "Список заведений района из OpenStreetMap в таблицу"
description: "Сохраняйте кафе, магазины и другие места небольшого района в CSV или JSON с указанием источника и лицензии ODbL."
entrance: proxies
order: 31
---

# Список заведений района из OpenStreetMap в таблицу

[In English](osm-places.md)

Команда `places` получает заведения района из открытой карты OpenStreetMap через Overpass API и сохраняет их в CSV или JSON. В каждом файле сразу указаны источник, авторство и лицензия `ODbL-1.0`.

## Сначала проверьте запрос без сети

Добавьте `--dry-run`, чтобы проверить границы района (`south,west,north,east`) и увидеть запрос к Overpass без выхода в сеть.

```sh
proxy-workbench places --bbox 48.85,2.34,48.86,2.36 --category cafe --dry-run
```

## Сохраните таблицу в CSV или JSON

```sh
proxy-workbench places --bbox 48.85,2.34,48.86,2.36 --category cafe --format csv --output cafes.csv
proxy-workbench places --bbox 48.85,2.34,48.86,2.36 --category shop=bakery --format json --output bakeries.json
```

Готовые категории: `all`, `cafe`, `restaurant`, `pharmacy`, `shop`, `hotel`, `bank`, `fuel`, `hospital`, `bar`, `bakery`, `supermarket`. Также можно указать `key=value` для ключей `amenity`, `shop`, `tourism`, `leisure`, `healthcare`, `office` или `craft`.

Если нужно отправить запрос через локальный прокси, добавьте `--proxy http://127.0.0.1:8899`.

## Встроенные ограничения

- **Предел площади:** не больше 25 км² за один запрос (можно уменьшить через `--max-area`). Слишком большой район отклоняется ещё до выхода в сеть.
- **Предел запросов (только в памяти):** внутри одного процесса Python (вызовы `fetch_places` из кода) не больше 10 запросов в час к одному серверу, пауза не меньше 5 секунд между запросами и пауза по `Retry-After` при ответах `429`, `503` или `504` (не больше 24 часов; 60 секунд по умолчанию, если заголовок не указан или нечитаем). Счётчик не сохраняется на диск, поэтому отдельные запуски команды `proxy-workbench places` между собой не ограничиваются.
- **Предел ответа:** не больше 4 МиБ и 5 000 записей. Если мест больше или сервер не успел их собрать, команда скажет, что список неполный, а `truncated` будет `true`: выберите район поменьше. Таймаут запроса к Overpass (`--timeout`) ограничен от 5 до 30 секунд (по умолчанию 20 с; HTTP-клиент ждёт на 5 секунд дольше).
- **Без повторов:** при ошибке или перегрузке программа сразу останавливается.

## Источник и лицензия в каждом файле

- **Колонки CSV:** `osm_type`, `osm_id`, `name`, `category`, `address`, `phone`, `website`, `opening_hours`, `lat`, `lon`, `source`, `attribution`, `license`. В каждой строке указаны OpenStreetMap и `ODbL-1.0` со ссылкой на лицензию.
- **Поля JSON:** верхний уровень содержит `source`, `attribution`, `license` (`ODbL-1.0`), `license_url`, `bbox`, `area_km2`, `category`, `count`, `truncated` и `places`. Каждая запись в `places` также содержит `source`, `attribution` и `license` со ссылкой.

Сохраняйте указание источника и лицензию ODbL-1.0, когда делитесь таблицей или публикуете её.

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
