# NOTES-home2

## Список изменений (CHANGELOG)
- **RU:** Исправлена проверка `localhost.` с точкой на конце. Подготовка файла WireGuard для роутера теперь отклоняет адреса `Endpoint`, ведущие на сам роутер или в никуда, с понятной ошибкой; домашние адреса разрешены. При остановке приложения Home Assistant по сигналу `SIGTERM` во время подготовки временная папка удаляется. Исправлена опечатка в русской инструкции по Home Assistant.
- **EN:** Fixed `localhost.` detection with a trailing dot. Router WireGuard export now rejects `Endpoint` addresses pointing to the router itself or nowhere with a clear error, while home LAN addresses remain allowed. The Home Assistant app now removes its temporary folder when stopped with `SIGTERM` during preparation. Fixed a typo in the Russian Home Assistant guide.

## Список функций
Новых пользовательских функций нет; уточнены существующие проверки (`profile.is_local`, экспорт WireGuard в `proxy_workbench.vpn.home_router`, очистка временной папки в `proxy_workbench.vpn.home_assistant`) и текст инструкции `docs/start/home-assistant-vpn.ru.md`.

## Идеи карты
Не относятся к карте идей (мелкие исправления по дому и роутерам).

## Новые ключи текста
Новых ключей в `frontend/` нет. Добавлена пара `tr(...)` в `proxy_workbench/vpn/home_router.py`:
- RU: `Endpoint указывает на сам роутер или в никуда. Такой файл лишит роутер интернета.`
- EN: `Endpoint points to the router itself or nowhere. This file would cut the router off from the internet.`
