# Proxy Workbench

[English](README.md) · **Русский** · [Руководство](docs/manual.ru.md) · [API](docs/api.md) · [Статус разработки](docs/implementation.ru.md)

Проверьте свои HTTP(S) и SOCKS-прокси на нужном сайте. Сохраните подходящие адреса или подключите приложение к локальному шлюзу.

<img src="docs/assets/screenshots/ru/results-dark.png" alt="Результаты проверки с задержкой и статусом каждого прокси" width="640">

**Установщики 3.2.0 выпущены без подписи издателя.** [Проверьте SHA-256 перед первым запуском](docs/download-warnings.md). Сверьте все 64 символа со значением из доверенного источника для той же версии и файла. **Не открывайте файл**, если суммы нет, она отличается или предупреждение осталось. Совпадение суммы не подтверждает издателя.

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`

[Контрольные суммы 3.2.0](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/SHA256SUMS) · [Проверка происхождения файлов](docs/signing.md#verify-the-build-origin) · [Архив 3.1.0](docs/checksums-v3.1.0.txt)

[Windows](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-windows-x64-setup.exe) · [macOS Apple Silicon](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-macos-arm64.dmg) · [macOS Intel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-macos-x86_64.dmg) · [Linux и Python](docs/manual.ru.md#install)

В доверенной установке с авторизованным GitHub CLI запустите [`proxy-workbench verify-release v3.2.0 FILE`](docs/download-warnings.md#проверка-выпуска-через-github). Для выпуска 3.1.0 доступна отдельная сверка по контрольным суммам.

Для полной сборки по тегу [сохраните доказательства онлайн и проверьте их офлайн](docs/signing.md#repeat-the-check-offline) командами `proxy-workbench verify-release save` и `proxy-workbench verify-release check`. Храните SHA-256 доказательства и проверенный коммит отдельно. Для одного файла из полного набора доказательств примените `verify-release check vVERSION --file FILE` с прежними доказательствами, хешем и коммитом. Положите рядом `SHA256SUMS`. Результат относится только к этим двум файлам. Чтобы проверить несколько файлов вместе, повторите `--file`.

## 🚀 Быстрый старт

С Python 3.11+, Git и pipx установите стабильную версию и запустите её.

```sh
pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@v3.2.0
proxy-workbench
```

Выберите свой сайт, запустите проверку, откройте **Результаты → Свежие**. Используйте только разрешённые адреса и доверенные выходы.

[Первый запуск и вопросы](docs/manual.ru.md) · [Все инструкции](docs/README.md) · [Docker](docs/docker.md) · [Что изменилось](CHANGELOG.md) · [Приватность](docs/privacy.ru.md) · [MIT](LICENSE)

**[Версия 3.2.0](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.2.0)** ускоряет выдачу первых результатов и возобновляет прерванные проверки. [122 подтверждённых требования](docs/confirmed-3.2.0.ru.md) перечислены с условиями приёмки. Для нативных приложений VPN, включая [Android](native/android-vpn/README.md), нужна отдельная сборка из исходников.
