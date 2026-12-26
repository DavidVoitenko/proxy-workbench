# NOTES-iosapp

## Changelog
- **RU:** Добавлен исходный проект приложения для iPhone и iPad (`native/ios-vpn/`): экран с одной кнопкой, 24 языка, проверка подписи открытого списка, свои ссылки и QR-код, расширение Packet Tunnel с закреплёнными ядрами `libXray` и `hev-socks5-tunnel`, а также сборка и тесты в GitHub Actions.
- **EN:** Added the iPhone and iPad app source project (`native/ios-vpn/`): one-button UI, 24 languages, signed open-list verification, own links and QR scanning, a Packet Tunnel extension using pinned `libXray` and `hev-socks5-tunnel` cores, and a GitHub Actions build and simulator test workflow.

## Functions list
- **RU:** Приложение для iPhone и iPad — самостоятельный клиент SwiftUI с проверкой выхода, сертификатов, режимом On Demand и защитой при обрыве; исходники и сборка лежат в `native/ios-vpn/`, руководство в `docs/phone/ios-app.ru.md`.
- **EN:** iPhone and iPad app — standalone SwiftUI client with exit and certificate checks, On Demand reconnect, and drop protection; source and builds live in `native/ios-vpn/`, guide in `docs/phone/ios-app.md`.

## Roadmap ideas
- `mob-41`: **частично** — готово приложение для iPhone и iPad, расширение Packet Tunnel, закреплённые ядра, 24 языка, тесты в симуляторе и неподписанная сборка в GitHub Actions; для публикации в App Store нужна платная учётная запись организации Apple, а Apple TV остаётся отдельной задачей.

## New UI text keys
- Ключи в `frontend/app/en.mjs` и `frontend/app/ru.mjs` не добавлялись.
- Все 261 ключ интерфейса iOS хранятся отдельно в `native/ios-vpn/Resources/*.lproj/Localizable.strings` (собраны из `native/android-vpn/res/values*` скриптом `native/ios-vpn/scripts/sync_l10n.py`).
