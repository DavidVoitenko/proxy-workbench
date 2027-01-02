---
layout: guide
lang: ru
title: "Поиск новых открытых списков прокси"
description: "Проверка найденных открытых списков на лицензию, живые адреса и подмены сайтов без автоматического включения."
entrance: proxies
order: 28
---

# Поиск новых открытых списков прокси

[English](source-discovery.md)

Модуль поиска проверяет найденные открытые списки прокси и сохраняет их только как предложения. Он не меняет `sources.json` и не включает новые источники сам.

## Запуск поиска и просмотр предложений

Запустите `check` с одной или несколькими публичными ссылками на списки (если папка данных не стандартная, укажите `--data /path/to/data` перед подкомандой). Значение `id` из JSON-вывода (например `prop-...`) подставьте вместо `PROPOSAL_ID` в команды `approve` или `dismiss`:

```sh
python -m proxy_workbench.proxies.sources.discovery check https://list.example/proxies.txt
python -m proxy_workbench.proxies.sources.discovery list
python -m proxy_workbench.proxies.sources.discovery approve PROPOSAL_ID
python -m proxy_workbench.proxies.sources.discovery dismiss PROPOSAL_ID
```

Каждое предложение сохраняется в файл `source-proposals.json` в папке данных и содержит:

- `id`, `url`, `name`, `origin`, `checked_at`
- `license` (распознанный код SPDX или `unknown`)
- `unique_candidates`, `sampled`, `alive` и `forged`
- `status` (`proposed`, `approved` или `dismissed`) и `enabled: false`

## Правила безопасности

- Каждая загрузка идёт через `PolitePolicy` (пауза между запросами к сайту, `Retry-After` и `robots.txt`).
- Адреса, которые уже есть в каталоге или списке предложений, пропускаются.
- Локальные и внутренние адреса источников и прокси по умолчанию запрещены, редиректы не выполняются, размер ответа ограничен 2 МиБ (до 50 000 разобранных строк), а `check` по умолчанию проверяет выборку до 30 адресов (`--sample`, максимум 50), пропуская адреса из локального бан-листа. Если ссылка пропущена или отклонена, `check` выводит `[]`.
- Одобрение предложения готовит запись для ручного добавления; источник остаётся выключенным, пока вы сами его не включите.

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
