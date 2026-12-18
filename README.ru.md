# Proxy Workbench

[English](README.md) · **Русский** · [Руководство](docs/manual.ru.md) · [API](docs/api.md) · [Статус разработки](docs/implementation.ru.md)

Проверьте свои HTTP(S) и SOCKS-прокси на нужном сайте. Сохраните подходящие адреса или подключите приложение к локальному шлюзу.

<img src="docs/assets/screenshots/ru/results-dark.png" alt="Результаты проверки с задержкой и статусом каждого прокси" width="640">

**Установщики 3.1.0 выпущены без подписи издателя.** [Проверьте SHA-256 перед первым запуском](docs/download-warnings.md). Сверьте все 64 символа со значением из доверенного источника для той же версии и файла. **Не открывайте файл**, если суммы нет, она отличается или предупреждение осталось. Совпадение суммы не подтверждает издателя.

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`

[Контрольные суммы всех 20 файлов 3.1.0](docs/checksums-v3.1.0.txt) · [Проверка всей папки](docs/download-warnings.md#локальная-сверка-sha-256)

[Windows](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.1.0/proxy-workbench-3.1.0-windows-x64-setup.exe) · [macOS Apple Silicon](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.1.0/proxy-workbench-3.1.0-macos-arm64.dmg) · [macOS Intel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.1.0/proxy-workbench-3.1.0-macos-x86_64.dmg) · [Linux и Python](docs/manual.ru.md#install)

Для следующих выпусков с подтверждённым `SHA256SUMS` используйте доверенную установку и авторизованный GitHub CLI. Команда [`proxy-workbench verify-release vVERSION FILE`](docs/download-warnings.md#проверка-выпуска-через-github) не относится к 3.1.0.

Для полной сборки по тегу [сохраните доказательства онлайн и проверьте их офлайн](docs/signing.md#repeat-the-check-offline) командами `proxy-workbench verify-release save` и `proxy-workbench verify-release check`. Храните SHA-256 доказательства и проверенный коммит отдельно. Для одного файла из полного набора доказательств примените `verify-release check vVERSION --file FILE` с прежними доказательствами, хешем и коммитом. Положите рядом `SHA256SUMS`. Результат относится только к этим двум файлам. Чтобы проверить несколько файлов вместе, повторите `--file`.

## 🚀 Быстрый старт

С Python 3.11+, Git и pipx установите стабильную версию и запустите её.

```sh
pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@v3.1.0
proxy-workbench
```

Выберите свой сайт, запустите проверку, откройте **Результаты → Свежие**. Используйте только разрешённые адреса и доверенные выходы.

[Первый запуск и вопросы](docs/manual.ru.md) · [Все инструкции](docs/README.md) · [Docker](docs/docker.md) · [Что изменилось](CHANGELOG.md) · [Приватность](docs/privacy.ru.md) · [MIT](LICENSE)

**[Попробуйте 3.2.0b7](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/preview-3.2.0b7)** в отдельном окружении Python 3.11+ с новой папкой данных. Скачайте wheel или переносимый ZIP с исходниками и сверьте `SHA256SUMS`. [Инструкция к предрелизу](docs/manual.ru.md#install) включает новые функции. Нативные приложения VPN собираются отдельно.
