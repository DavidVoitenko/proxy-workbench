---
layout: guide
lang: ru
title: "Управление Proxy Workbench из терминала"
description: "Как подключиться, проверить связь и сайты и отключиться без окна программы."
entrance: expert
order: 35
---

# Управление Proxy Workbench из терминала

[English](terminal-control.md)

Нужно подключиться, проверить сайты и отключиться из терминала без окна программы, либо проверить и остановить уже запущенное подключение.

С пакетом Python команда называется `proxy-workbench`. После установщика Windows используйте `proxy-workbench-cli`.

1. Один раз установите компонент подключения (Mihomo), если его ещё нет: `proxy-workbench unblock install`. Если скачивание закрыто, передайте сохранённый точный архив Mihomo или файл `.pwopen` через `--file FILE` (пароль для этого не нужен).
2. При желании сохраните свой ключ, прокси или адрес подписки: `proxy-workbench unblock add` (вставьте строку и нажмите `Ctrl+D`, а на Windows — `Ctrl+Z` и `Enter`) или `proxy-workbench unblock add --file FILE`. Для автоматического режима этот шаг можно пропустить.
3. Подключитесь и оставьте этот терминал открытым:

   ```sh
   proxy-workbench unblock up --auto --system-proxy
   ```

   Добавьте `--agree`, чтобы разрешить публичные серверы без вопроса. Если нужны только ваши ключи, запускайте `proxy-workbench unblock up --own` (без `--auto`). Добавьте `--no-system-proxy`, чтобы получить только локальный прокси `127.0.0.1:PORT` (HTTP и SOCKS5), даже если системный прокси был включён раньше. С `--try-minutes 5` подключение закроется само через пять минут.
4. Во втором терминале проверьте состояние и сайты:

   ```sh
   proxy-workbench unblock status
   proxy-workbench unblock check example.com
   ```

   Без имени сайта `check` проверяет нейросети.
5. Отключитесь клавишами `Ctrl+C` в первом терминале или командой `proxy-workbench unblock down` из другого терминала.
6. Для скриптов добавьте флаг `--json` к `up`, `status`, `check` или `down`. В `up` флаг `--json` выводит по одной строке JSON на каждое изменение и не задаёт вопросов (передайте `--install` или `--archive FILE`, если компонента нет, и `--agree`, чтобы разрешить публичные серверы).

## Если не получилось

- **Не хватает компонента (`core_missing`).** Сначала выполните `proxy-workbench unblock install` или передайте `--install` либо `--archive FILE` в `up`.
- **Нет сохранённых ключей.** Добавьте ключ командой `proxy-workbench unblock add` либо запустите `up --auto --agree`.
- **Другой терминал не видит подключение.** Передайте обеим командам одинаковый путь `--data FOLDER`.
- **После сбоя остались настройки прокси.** Выполните `proxy-workbench unblock recover`.
- **Подробнее.** Смотрите [Всё о подключении](../vpn/connection-control.ru.md) и [Сервер Linux без экрана](../vpn/linux-server.ru.md).

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
