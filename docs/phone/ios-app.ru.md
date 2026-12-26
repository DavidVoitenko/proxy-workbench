---
layout: guide
lang: ru
title: "Приложение для iPhone и iPad (для разработчиков)"
description: "Исходный код, закреплённые ядра туннеля, локальная сборка, тесты в симуляторе и список шагов для публикации в App Store."
entrance: open
order: 43
---

# Приложение для iPhone и iPad (для разработчиков)

[English](ios-app.md) · [Подключить iPhone: три способа](../start/phone-iphone.ru.md)

Исходный код приложения Proxy Workbench для iPhone и iPad лежит в папке `native/ios-vpn/`. Это самостоятельное приложение на SwiftUI с расширением `NetworkExtension` Packet Tunnel. В App Store его пока нет: для публикации нужна платная учётная запись организации в программе разработчиков Apple.

## Что умеет приложение

- Одна большая кнопка, выбор страны, состояние подключения, таймер сеанса, график скорости, тёмная и светлая темы в стиле приложения для Android.
- Поддержка iPhone и iPad (`NavigationSplitView` на широком экране), подписи для VoiceOver и 24 языка, собранные из строк Android.
- Открытый список серверов (`fresh.json`, `fresh.txt` и `servers/XX.txt`): файлы с зеркал проверяются подписью Ed25519 и хешами SHA-256 по 50 строк, теми же ключами и правилами, что на Android и компьютере.
- Свои ссылки (`vless://`, `vmess://`, `trojan://`, `ss://`, `socks5://`, `http://`, `host:port:user:pass`), подписки `https://`, импорт из файла и сканирование QR-кода.
- Проверка выхода и сертификатов известных сайтов до слова «подключено», автоматическая смена сервера при обрыве или подмене сертификата, режим **Всегда через VPN (On Demand)** и **Защита при обрыве** (`includeAllNetworks` и `enforceRoutes`).

## Ядра и лицензии

- Наш код приложения и расширения распространяется по `GPL-3.0-only` с дополнительным разрешением для App Store (`native/ios-vpn/APP_STORE_EXCEPTION.md`).
- Туннель использует `XTLS/libXray` (`Xray-core`, `MPL-2.0`) и `heiher/hev-socks5-tunnel` (`MIT`). Версии, коммиты и суммы SHA-256 закреплены в `native/ios-vpn/deps.json`.
- Настройки памяти (`GOMEMLIMIT=30MiB`, `GOGC=20` и компактные буферы `hev-socks5-tunnel`) удерживают расширение в пределах ограничения Apple в 50 МБ.

## Локальная сборка и проверка

Проект Xcode (`native/ios-vpn/WorkbenchVPN.xcodeproj`) написан вручную с синхронизируемыми папками Xcode 16, без `xcodegen`.

1. Обновить 24 папки `.lproj` из строк Android:

   ```bash
   python3 native/ios-vpn/scripts/sync_l10n.py
   plutil -lint native/ios-vpn/Resources/*.lproj/Localizable.strings
   ```

2. Запустить быстрые тесты логики Swift на macOS (работает даже без установленного образа симулятора):

   ```bash
   native/ios-vpn/scripts/run_host_tests.sh
   ```

3. Собрать приложение для симулятора без подписи (с заглушкой `StubCore`):

   ```bash
   DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer xcodebuild \
     -project native/ios-vpn/WorkbenchVPN.xcodeproj \
     -scheme WorkbenchVPN \
     -sdk iphonesimulator \
     -destination 'generic/platform=iOS Simulator' \
     -derivedDataPath "$TMPDIR/pw-ios-dd" \
     CODE_SIGNING_ALLOWED=NO \
     build-for-testing
   ```

4. Собрать настоящие ядра (`LibXray.xcframework` и `HevSocks5Tunnel.xcframework`):

   ```bash
   native/ios-vpn/scripts/build_cores.sh
   ```

## Автоматическая сборка в GitHub

Workflow `.github/workflows/ios-app.yml` работает на машине `macos-15`:

- запускает `tests/project/test_ios_app.py` и проверяет `plutil -lint` для всех 24 языков;
- создаёт временный симулятор `pw-ios`, выполняет все тесты XCTest, сохраняет снимки экранов и удаляет симулятор;
- собирает закреплённые ядра, архивирует неподписанные `.xcarchive` и `.ipa` и сохраняет их в артефактах.

## Что нужно для публикации в App Store

Чтобы подписать и выложить приложение, владельцу проекта потребуются:

1. Платная учётная запись организации в программе разработчиков Apple.
2. Идентификаторы `org.proxyworkbench.vpn` и `org.proxyworkbench.vpn.tunnel` с включёнными правами **Network Extensions (Packet Tunnel)** и **App Groups (`group.org.proxyworkbench.vpn`)**.
3. Сертификат распространения и профили обеспечения для обеих целей.
4. Заполнение раздела о приватности и проверка экспортных требований перед отправкой.

Подробный список шагов есть в `native/ios-vpn/README.md`.

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
