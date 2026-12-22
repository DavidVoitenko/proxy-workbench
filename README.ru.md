# Proxy Workbench

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

[English](README.md) · **Русский** · [Українська](README.uk.md) · [Polski](README.pl.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md) · [Português](README.pt.md) · [Italiano](README.it.md) · [Türkçe](README.tr.md) · [日本語](README.ja.md) <!-- 简体中文: README.zh-CN.md -->

[Скачать](#скачать-333) · [Руководство](docs/manual.ru.md) · [Карта возможностей](https://davidvoitenko.github.io/proxy-workbench/roadmap.html) · [VPN](docs/vpn-preview.ru.md) · [Планы](docs/next.md#ru)

**Найдите бесплатные прокси, которые работают с нужными вам сервисами.**

Свой список не нужен: Proxy Workbench собирает адреса из открытых источников, отправляет реальные запросы к выбранным сервисам и оставляет прокси, которые вернули ожидаемый ответ. В результатах видно время ответа и причины сбоев. Подходящие адреса можно выгрузить или использовать через один локальный шлюз. Свои прокси тоже можно добавить.

**[Попробовать демо](https://davidvoitenko.github.io/proxy-workbench/demo.html)　·　[Скачать 3.3.3](#скачать-333)　·　[Подключить Android](docs/vpn-preview.ru.md#личный-пул-для-android)**

<a href="https://davidvoitenko.github.io/proxy-workbench/demo.html"><img src="docs/assets/screenshots/ru/results-dark.png" alt="Таблица результатов Proxy Workbench с задержкой и статусом каждого прокси" width="900"></a>

*Нажмите на скриншот, чтобы попробовать интерфейс на демонстрационных данных.*

## Скачать 3.3.3

Для Windows и Mac Python уже включён в сборку. Перед обновлением сохраните копию данных.

> **Сборки 3.3.3 для Mac и Windows выпущены без подписи издателя.** Прежде чем открыть скачанный файл, сверьте все 64 символа его SHA-256 со значением из доверенного источника для той же версии и того же имени файла. **Не открывайте файл**, если суммы нет, она отличается или предупреждение осталось. Совпадение суммы не подтверждает издателя. [Что делать, если система предупредила о загрузке](docs/download-warnings.md)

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

1. Начните с открытых источников, уже выбранных в разделе **Источники**, или добавьте свои адреса HTTP, HTTPS, SOCKS4 либо SOCKS5. Записи с паролями храните в разделе **Мои прокси**.
2. Укажите сайт и ожидаемый ответ, затем запустите проверку. В разделе **Результаты → Свежие** откройте строку, чтобы увидеть результат каждой попытки.
3. Выгрузите список или запустите [локальный шлюз](docs/manual.ru.md#gateway). В настройках приложения укажите адрес шлюза.

## Что умеет Proxy Workbench

- **Сам находит и сравнивает источники.** При новой установке включены 106 поддерживаемых открытых источников. Можно добавить свои списки, посмотреть, какие источники дают уникальные рабочие адреса и как долго они остаются доступными.
- **Проверяет под вашу задачу.** Выберите один или несколько сервисов, которые вам разрешено проверять, и задайте ожидаемый статус или содержимое ответа. Сравнивайте задержки и причины сбоев, обновляйте результаты повторной проверкой. Успех относится к выбранному сервису и моменту проверки.
- **Передаёт рабочие адреса дальше.** Фильтруйте и выгружайте результаты, подключайте программы к локальному HTTP/SOCKS5-шлюзу или запускайте проверку на NAS через Docker. Для интеграций есть локальный API, MCP и n8n. Workbench VPN для Android — отдельное приложение для ваших серверов; серверы не входят в комплект.

## ИИ-агенты, n8n и скрипты

- **MCP-сервер для ИИ-агентов.** 18 инструментов: состояние пула и шлюза, ход задач, а с вашего явного разрешения и частная проверка или один одобренный запуск. По умолчанию доступ только для чтения, число запросов каждого агента ограничено. Сервер обращается только к Proxy Workbench, запущенному на `127.0.0.1`.
  Настройка клиента, инструменты и ограничения: [руководство по MCP](docs/mcp-status.md) (на английском)
- **Узлы сообщества для n8n.** Установите `n8n-nodes-proxy-workbench` в n8n на своём сервере (Settings → Community nodes): монитор шлюза, триггер, проверки и состояние запусков. [Руководство по n8n](docs/n8n.md) (на английском)
- **Любая программа или скрипт.** Укажите адрес ротирующего шлюза `127.0.0.1:8899` (HTTP и SOCKS5 на одном порту) или используйте [локальный API](docs/api.md) и [образ Docker](docs/docker.md) (на английском).

## Что нового в 3.3.3

- **VPN для Android.** Выберите свои серверы Trojan/TLS в Desktop и перенесите их на телефон одним файлом. По умолчанию список зашифрован. [Как подключиться](docs/vpn-preview.ru.md#личный-пул-для-android)
- **Тот же порт после смены сети.** В Windows локальный шлюз сохраняет порт при переключении сети. Перенастраивать приложения не нужно.
- **Управление через Alt+Tab.** Если Проводник Windows 11 ARM64 не показывает значок, переключитесь на окно Proxy Workbench. Из него можно открыть интерфейс, запустить или приостановить шлюз либо выйти.

## Карта возможностей

В открытом списке 196 пунктов. Из них **129 проверены**, ещё **24 реализованы и ждут проверки**. Нажмите на число в таблице, чтобы увидеть соответствующие функции, проверенные окружения и то, что осталось сделать.

| Раздел | [Проверено](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=verified) | [Ждёт проверки](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=review) | [Начато](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=partial) | [Не начато](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=open) | [Отложено](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=deferred) | [Вне планов](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=limited) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Основные функции](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core) | [54](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=verified) | [7](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=review) | [2](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=partial) | 0 | 0 | [1](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=limited) |
| [Дополнения](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra) | [22](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=verified) | [4](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=review) | [4](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=partial) | [1](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=open) | 0 | [3](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=limited) |
| [VPN и дополнения](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn) | [53](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=verified) | [13](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=review) | [8](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=partial) | 0 | [5](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=deferred) | [19](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=limited) |
| **[Все 196 пунктов](https://davidvoitenko.github.io/proxy-workbench/roadmap.html)** | **[129](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=verified)** | **[24](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=review)** | **[14](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=partial)** | **[1](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=open)** | **[5](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=deferred)** | **[23](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=limited)** |

**VPN и устройства.** Workbench VPN для Android 10+ ARM64 использует ваши серверы. Встроенных серверов нет. Для системного туннеля на компьютере нужны отдельные службы. [Как открыть настройки](docs/vpn-preview.ru.md#как-открыть-панель) · [Личные подключения](docs/vpn-personal.md) · [Профили устройств](docs/vpn-devices.md) · [Статус 31 функции VPN](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

## Как помочь проекту

Впервые здесь? Выберите задачу с меткой [good first issue](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue). В каждой указаны нужные файлы и способ проверить результат. Вопросы и идеи пишите в [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions), по-русски или по-английски. Порядок действий описан в [CONTRIBUTING.ru.md](CONTRIBUTING.ru.md).

Спасибо всем, кто помогает:

[![Участники](https://contrib.rocks/image?repo=DavidVoitenko/proxy-workbench)](https://github.com/DavidVoitenko/proxy-workbench/graphs/contributors)

[Все инструкции](docs/README.md) · [API](docs/api.md) · [Docker](docs/docker.md) · [Конфиденциальность](docs/privacy.ru.md) · [История версий](CHANGELOG.md) · [Как помочь проекту](CONTRIBUTING.ru.md) · [MIT](LICENSE)
