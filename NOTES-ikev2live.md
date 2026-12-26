# IKEv2 для iPhone / IKEv2 for iPhone

## Список изменений / Release notes

- RU. На Debian исправлены установка своего VPN для iPhone и вход по паролю. При удалении VPN сохраняется прежнее состояние службы strongSwan.
- EN. Fixed personal VPN setup and password sign-in for iPhone on Debian. Removing the VPN now restores the previous state of the strongSwan service.

## Список функций / Features

- RU. Свой VPN на iPhone. Настройте сервер и получите профиль для встроенного VPN. В командной строке откройте `proxy-workbench unblock ikev2 --help`. Перед установкой проверьте список изменений командой `preview`.
- EN. Personal VPN on iPhone. Set up a server and export a profile for the built-in VPN. Run `proxy-workbench unblock ikev2 --help` and review the changes with `preview` before installing.

## Карта идей

- idea-6. Полностью по задаче карты. Программа настраивает сервер и выдаёт профиль для каждого устройства. В GitHub Actions к серверу подключались клиенты strongSwan с данными из профилей. Для iPhone проверены файлы профилей. Подключение на самом телефоне осталось для проверки на устройстве.
- idea-79. Частично. Профиль поддерживает подключение по требованию и исключения Wi-Fi. Готовая команда для приложения «Команды» в эту задачу не входит.
- vpn-v29. Не закрыта. На macOS проверены профиль и доверие к сертификату по правилам IPsec. Для установки профиля требуется окно настроек.

## Границы проверки

В установочном списке Debian указан пакет `libcharon-extauth-plugins` с модулем strongSwan для уже используемого входа по паролю. Его видно до подтверждения установки. Для продления сертификата своего центра проверена функция `renew_certificate`. Отдельной команды продления в CLI нет.

Новых ключей перевода нет.
