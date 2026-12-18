# Proxy Workbench

[English](README.md) · **Русский** · [Руководство](docs/manual.ru.md) · [API](docs/api.md) · [Статус разработки](docs/implementation.ru.md)

Проверьте свои HTTP(S) и SOCKS-прокси на нужном сайте. Сохраните подходящие адреса или подключите приложение к локальному шлюзу.

<img src="docs/assets/screenshots/ru/results-dark.png" alt="Результаты проверки с задержкой и статусом каждого прокси" width="640">

**Установщики 3.2.0 выпущены без подписи издателя.** [Проверьте SHA-256 перед первым запуском](docs/download-warnings.md). Сверьте все 64 символа со значением из доверенного источника для той же версии и файла. **Не открывайте файл**, если суммы нет, она отличается или предупреждение осталось. Совпадение суммы не подтверждает издателя.

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`

[Контрольные суммы 3.2.0](https://github.com/DavidVoitenko/proxy-workbench/releases/download/preview-3.2.0/SHA256SUMS) · [Стабильный выпуск 3.1.0](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.1.0) · [Суммы 3.1.0](docs/checksums-v3.1.0.txt)

[Windows x64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/preview-3.2.0/proxy-workbench-3.2.0-windows-x64-setup.exe) · [macOS Apple Silicon](https://github.com/DavidVoitenko/proxy-workbench/releases/download/preview-3.2.0/proxy-workbench-3.2.0-macos-arm64.zip) · [Linux и Python](docs/manual.ru.md#install)

**3.2.0 — предварительный выпуск.** Не все проверки Windows и Linux прошли. Сборка для Mac с Intel не запустилась и не включена. Перед установкой сохраните резервную копию. Подробности и файлы есть [на странице выпуска](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/preview-3.2.0).

Для предрелиза доступна проверка SHA-256. [Проверка происхождения](docs/signing.md#verify-the-build-origin) предназначена для выпусков с аттестациями.

## 🚀 Быстрый старт

С Python 3.11+, Git и pipx установите стабильную версию и запустите её.
Чтобы установить предрелиз, используйте Python 3.11 или новее, Git и pipx.
```sh
pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@preview-3.2.0
proxy-workbench --data ./preview-data
```

Выберите свой сайт, запустите проверку, откройте **Результаты → Свежие**. Используйте только разрешённые адреса и доверенные выходы.

[Первый запуск и вопросы](docs/manual.ru.md) · [Все инструкции](docs/README.md) · [Docker](docs/docker.md) · [Что изменилось](CHANGELOG.md) · [Приватность](docs/privacy.ru.md) · [MIT](LICENSE)

**[Версия 3.2.0](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/preview-3.2.0)** ускоряет выдачу первых результатов и возобновляет прерванные проверки. [122 подтверждённых требования](docs/confirmed-3.2.0.ru.md) перечислены с условиями приёмки. Для нативных приложений VPN, включая [Android](native/android-vpn/README.md), нужна отдельная сборка из исходников.
