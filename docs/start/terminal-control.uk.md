---
layout: guide
lang: uk
title: "Керування Proxy Workbench із термінала"
description: "Підключайтеся, перевіряйте стан і сайти та відключайтеся, не відкриваючи вікна застосунку."
entrance: expert
order: 35
---

# Керування Proxy Workbench із термінала

[English](terminal-control.md)

Ви хочете підключитися, перевірити, чи відкривається сайт, і відключитися з термінала, не відкриваючи вікна, або керувати вже запущеним підключенням.

Для пакета Python команда називається `proxy-workbench`. Для встановлювача Windows це `proxy-workbench-cli`.

1. Один раз установіть компонент підключення, якщо його бракує: `proxy-workbench unblock install`. Якщо завантаження заблоковано, передайте збережений архів Mihomo або файл `.pwopen` через `--file FILE`.
2. За бажанням збережіть власний ключ або проксі командою `proxy-workbench unblock add` (вставте рядок і натисніть Ctrl+D) або `proxy-workbench unblock add --file FILE`. Пропустіть цей крок для автоматичного режиму.
3. Підключіться й не закривайте цей термінал:

   ```sh
   proxy-workbench unblock up --auto --system-proxy
   ```

   Додайте `--agree`, щоб дозволити публічні сервери без запиту, або використайте `--own` лише для власних ключів. Приберіть `--system-proxy`, щоб отримати лише локальний проксі `127.0.0.1:PORT` (HTTP і SOCKS5). Додайте `--try-minutes 5`, щоб підключення саме завершилося через п’ять хвилин.
4. У другому терміналі перевірте стан і сайти:

   ```sh
   proxy-workbench unblock status
   proxy-workbench unblock check example.com
   ```

   Без назви сайту `check` перевіряє сервіси ШІ.
5. Відключіться, натиснувши `Ctrl+C` у першому терміналі, або виконайте `proxy-workbench unblock down` з іншого термінала.
6. Для скриптів додайте `--json` до `up`, `status`, `check` або `down`.

## Якщо не вийшло

- **Немає компонента (`core_missing`).** Спершу виконайте `proxy-workbench unblock install` або додайте `--archive FILE` до `up`.
- **Немає збережених ключів.** Виконайте `proxy-workbench unblock add` або передайте `--auto --agree` до `up`.
- **Інший термінал не бачить підключення.** Передайте однаковий параметр `--data FOLDER` обом командам.
- **Після збою залишилися змінені налаштування мережі.** Виконайте `proxy-workbench unblock recover`.
- **Більше параметрів.** Дивіться [Усе про підключення](../vpn/connection-control.md) та [Сервер Linux без екрана](../vpn/linux-server.md).

Щось не працює? Запитайте ШІ або напишіть проєкту в [Telegram](https://t.me/david1799) чи на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
