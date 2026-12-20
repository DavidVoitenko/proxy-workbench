# Proxy Workbench

[English](README.md) · **Русский** · [Скачать](#скачать-333) · [Руководство](docs/manual.ru.md) · [Карта возможностей](https://davidvoitenko.github.io/proxy-workbench/roadmap.html) · [VPN](docs/vpn-preview.ru.md) · [Планы](docs/next.md#ru)

**Узнайте, какие прокси открывают нужный сайт и как быстро он отвечает.** Загрузите список, выберите страницу, которую вам разрешено проверять, и укажите ожидаемый ответ. Подходящие адреса появляются в таблице по мере проверки.

<img src="docs/assets/screenshots/ru/results-dark.png" alt="Результаты проверки с задержкой и статусом каждого прокси" width="760">

## Скачать 3.3.3

Для Windows и Mac отдельная установка Python не нужна. Перед обновлением сохраните резервную копию данных. В Windows 11 ARM64 значок в трее может не появиться. Нажмите **Alt+Tab** и выберите окно Proxy Workbench или запустите приложение ещё раз.

> **Сборки 3.3.3 для Mac и Windows выпущены без подписи издателя.** Перед первым запуском сверьте SHA-256 файла со значением из доверенного источника для той же версии и файла, все 64 символа. **Не открывайте файл**, если суммы нет, она отличается или предупреждение осталось. Совпадение суммы не подтверждает издателя. [Что делать, если система предупредила о загрузке](docs/download-warnings.md)

<details>
<summary>Как сверить SHA-256</summary>

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`

</details>

| Система | Скачать |
| --- | --- |
| Windows x64 | [Установщик](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-setup.exe) · [Переносимый ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-portable.zip) |
| Mac · Apple Silicon | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.zip) |
| Mac · Intel | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.zip) |
| Android 10+ · ARM64 · Workbench VPN | [APK](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/workbench-vpn-3.3.3-android-arm64.apk) · [SHA-256](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/workbench-vpn-3.3.3-android-arm64.apk.sha256) |
| Linux · Python 3.11+ | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy_workbench-3.3.3-py3-none-any.whl) · [Установка](docs/manual.ru.md#install) |

[Все файлы](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.3.3) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/SHA256SUMS) · [Исходный код](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-v3.3.3.tar.gz)

## Первая проверка

1. В «Источниках» добавьте свои адреса HTTP, HTTPS, SOCKS4 или SOCKS5. Записи с паролями храните отдельно в «Моих прокси».
2. Выберите сайт и запустите проверку. В **Результаты → Свежие** откройте строку, чтобы увидеть время ответа и причину сбоя.
3. Сохраните подходящие адреса в TXT или CSV. Чтобы использовать их в приложении, включите [локальный шлюз](docs/manual.ru.md#gateway) и скопируйте его адрес в настройки приложения.

## Что уже работает

Все функции взяты из открытого списка запланированных возможностей. 129 из них готовы и проверены, ещё 24 уже работают, но пока проверяются. Нажмите на любое число, чтобы увидеть функции за ним.

| Раздел | [Проверено](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=verified) | [Ждёт проверки](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=review) | [Начато](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=partial) | [Не начато](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=open) | [Отложено](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=deferred) | [Вне планов](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=limited) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Основные функции](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core) | 54 | 7 | 2 | 0 | 0 | 1 |
| [Дополнения](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra) | 22 | 4 | 4 | 1 | 0 | 3 |
| [VPN и дополнения](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn) | 53 | 13 | 8 | 0 | 5 | 19 |
| **[Все 196 пунктов](https://davidvoitenko.github.io/proxy-workbench/roadmap.html)** | **129** | **24** | **14** | **1** | **5** | **23** |

**VPN и устройства.** Используйте свои узлы для подключения приложения, подготовки профиля для телефона или роутера. Для системного туннеля нужны отдельные службы. [Как открыть настройки](docs/vpn-preview.ru.md#как-открыть-панель) · [Статус 31 функции VPN](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

## Что нового в 3.3.3

- **Workbench VPN для Android.** Подключение к своим серверам Trojan/TLS и защищённому пулу из Desktop.
- **Переключение локального порта Windows.** Исправлено переключение локального порта на Windows.

### Поиск и работа со списками

- **Один список для нескольких сайтов.** Выберите до восьми поисков в личной коллекции и сохраните адреса, которые прошли все проверки.
- **Сравнение провайдеров.** Проверьте одну выборку на нескольких сервисах, сравните цену успешного запроса и сохраните отчёт без адресов.
- **Восстановление после сбоя.** Продолжите прерванную проверку большого списка. Для личного HTTPS-запроса видно, на каком этапе прервалось соединение.

[Все инструкции](docs/README.md) · [API](docs/api.md) · [Docker](docs/docker.md) · [Конфиденциальность](docs/privacy.ru.md) · [История версий](CHANGELOG.md) · [Как помочь проекту](CONTRIBUTING.ru.md) · [MIT](LICENSE)
