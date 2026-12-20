# Proxy Workbench

[English](README.md) · **Русский** · [Скачать](#скачать-330) · [Руководство](docs/manual.ru.md) · [Планы](docs/next.md#ru)

**Узнайте, какие прокси открывают нужный сайт и как быстро он отвечает.** Загрузите список, выберите страницу, которую вам разрешено проверять, и укажите ожидаемый ответ. Подходящие адреса появляются в таблице по мере проверки.

<img src="docs/assets/screenshots/ru/results-dark.png" alt="Результаты проверки с задержкой и статусом каждого прокси" width="760">

## Первая проверка

1. В «Источниках» добавьте свои адреса HTTP, HTTPS, SOCKS4 или SOCKS5. Записи с паролями храните отдельно в «Моих прокси».
2. Выберите сайт и запустите проверку. В **Результаты → Свежие** откройте строку, чтобы увидеть время ответа и причину сбоя.
3. Сохраните подходящие адреса в TXT или CSV. Чтобы использовать их в приложении, включите [локальный шлюз](docs/manual.ru.md#gateway) и скопируйте его адрес в настройки приложения.

## Что нового в 3.3.0

- **Один список для нескольких сайтов.** Выберите до восьми поисков в личной коллекции и сохраните адреса, которые прошли все проверки.
- **Сравнение провайдеров.** Проверьте одну выборку на нескольких сервисах, сравните цену успешного запроса и сохраните отчёт без адресов.
- **Восстановление после сбоя.** Продолжите прерванную проверку большого списка. Для личного HTTPS-запроса видно, на каком этапе прервалось соединение.

## Скачать 3.3.0

Для Windows и Mac отдельная установка Python не нужна. Перед обновлением сохраните резервную копию данных. На Windows ARM64 при входе в систему значок может не появиться в трее. Используйте обычный запуск приложения.

> **Установщики 3.3.0 выпущены без подписи издателя.** Перед первым запуском сверьте SHA-256 файла со значением из доверенного источника для той же версии и файла, все 64 символа. **Не открывайте файл**, если суммы нет, она отличается или предупреждение осталось. Совпадение суммы не подтверждает издателя. [Что делать, если система предупредила о загрузке](docs/download-warnings.md)
>
> Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
> macOS · `shasum -a 256 'FILE'`

| Система | Скачать |
| --- | --- |
| Windows x64 | [Установщик](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.0/proxy-workbench-3.3.0-windows-x64-setup.exe) · [Переносимый ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.0/proxy-workbench-3.3.0-windows-x64-portable.zip) |
| Mac · Apple Silicon | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.0/proxy-workbench-3.3.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.0/proxy-workbench-3.3.0-macos-arm64.zip) |
| Mac · Intel | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.0/proxy-workbench-3.3.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.0/proxy-workbench-3.3.0-macos-x86_64.zip) |
| Linux · Python 3.11+ | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.0/proxy_workbench-3.3.0-py3-none-any.whl) · [Установка](docs/manual.ru.md#install) |

[Все файлы](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.3.0) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.0/SHA256SUMS) · [Исходный код](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.0/proxy-workbench-v3.3.0.tar.gz)

[Все инструкции](docs/README.md) · [API](docs/api.md) · [Docker](docs/docker.md) · [Конфиденциальность](docs/privacy.ru.md) · [История версий](CHANGELOG.md) · [MIT](LICENSE)
