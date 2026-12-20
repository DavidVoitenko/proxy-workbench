# Proxy Workbench

[English](README.md) · **Русский** · [Руководство](docs/manual.ru.md) · [Все инструкции](docs/README.md) · [API](docs/api.md)

**Найдите прокси, которые на самом деле работают с нужным вам сайтом.** Proxy Workbench проверяет HTTP(S), SOCKS4 и SOCKS5-прокси на выбранном вами сервисе, а не только на то, отвечают ли они, и оставляет те, что прошли.

- **Проверка на своём сайте.** Вставьте список, загрузите публичные источники или подключите аккаунт провайдера и смотрите задержку и результат по каждому прокси.
- **Результаты по ходу проверки.** Рабочие прокси появляются до конца проверки, а прерванная проверка продолжается с того места, где остановилась.
- **Сразу в дело.** Сохраните подходящие адреса или подключите приложение через локальный шлюз.
- **Свои прокси.** Импортируйте личные списки или подключите Webshare, Proxy-Cheap, Proxy-Seller, IPRoyal, Decodo или Oxylabs.
- **Автоматизация.** Локальный API, Python CLI и Docker для скриптов и серверов.

<img src="docs/assets/screenshots/ru/results-dark.png" alt="Результаты проверки с задержкой и статусом каждого прокси" width="640">

## Скачать 3.2.0

Приложения для Mac с чипом Apple Silicon и Windows x64. Python не нужен.

> **Установщики 3.2.0 выпущены без подписи издателя.** Перед первым запуском сверьте SHA-256 файла со значением из доверенного источника для той же версии и файла, все 64 символа. **Не открывайте файл**, если суммы нет, она отличается или предупреждение осталось. Совпадение суммы не подтверждает издателя. [Что делать, если система предупредила о загрузке](docs/download-warnings.md)
>
> Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
> macOS · `shasum -a 256 'FILE'`

- **Mac с чипом M (Apple Silicon)** · [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-macos-arm64.zip)
- **Windows x64** · [Установщик](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-windows-x64-setup.exe) · [Переносимый ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-windows-x64-portable.zip)
- [Linux и Python](docs/manual.ru.md#install) · [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy_workbench-3.2.0-py3-none-any.whl) · [Полный архив исходников](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-source.tar.gz) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/SHA256SUMS)

Обновляетесь с прошлой версии? Сначала сохраните резервную копию данных.

<details>
<summary>Известные ограничения 3.2.0</summary>

- Сборка для Mac с Intel не запустилась и в выпуск не вошла.
- Часть проверок Windows и Linux при сборке выпуска завершилась с ошибками.
- Для нативных приложений VPN, включая [Android](native/android-vpn/README.md), нужна отдельная сборка из исходников.

</details>

## Быстрый старт через Python

Для установки из Git нужны Python 3.11 или новее, Git и pipx.

```sh
pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@v3.2.0
proxy-workbench
```

Выберите свой сайт, запустите проверку, откройте **Результаты → Свежие**. Используйте только разрешённые адреса и доверенные выходы.

## Что нового в 3.2.0

Результаты приходят ещё во время сбора источников, приостановленную проверку личного списка можно продолжить, а API отбирает стабильные адреса по сохранённой истории. Списки провайдеров можно импортировать и обновлять, а отказы диагностировать, сравнивая DNS и HTTPS. [Полная история изменений](CHANGELOG.md) · [Страница выпуска](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.2.0)

[Первый запуск и вопросы](docs/manual.ru.md) · [Docker](docs/docker.md) · [Приватность](docs/privacy.ru.md) · [Статус разработки](docs/implementation.ru.md) · [Как помочь проекту](CONTRIBUTING.md) · [MIT](LICENSE)
