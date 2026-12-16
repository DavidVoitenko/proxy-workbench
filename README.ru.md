# Proxy Workbench

[English](README.md) · **Русский** · [Руководство](docs/manual.ru.md) · [API](docs/api.md) · [Статус разработки](docs/implementation.ru.md)

Проверьте свои HTTP(S) и SOCKS-прокси на нужном сайте. Сохраните подходящие адреса или подключите приложение к локальному шлюзу.

<img src="docs/assets/screenshots/ru/results-dark.png" alt="Результаты проверки с задержкой и статусом каждого прокси" width="640">

**Установщики 3.1.0 выпущены без подписи издателя.** До запуска [сверьте SHA-256](docs/download-warnings.md) с доверенным значением для того же файла. Если оно отсутствует или не совпадает, не открывайте файл.

[Windows](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.1.0/proxy-workbench-3.1.0-windows-x64-setup.exe) · [macOS Apple Silicon](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.1.0/proxy-workbench-3.1.0-macos-arm64.dmg) · [macOS Intel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.1.0/proxy-workbench-3.1.0-macos-x86_64.dmg) · [Linux и Python](docs/manual.ru.md#install)

Для следующих выпусков с подтверждённым `SHA256SUMS` используйте доверенную установку и авторизованный GitHub CLI. Команда [`proxy-workbench verify-release vVERSION FILE`](docs/download-warnings.md#проверка-выпуска-через-github) не относится к 3.1.0.

## 🚀 Быстрый старт

С Python 3.11+, Git и pipx установите стабильную версию и запустите её.

```sh
pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@v3.1.0
proxy-workbench
```

Выберите свой сайт, запустите проверку, откройте **Результаты → Свежие**. Используйте только разрешённые адреса и доверенные выходы.

[Первый запуск и вопросы](docs/manual.ru.md) · [Все инструкции](docs/README.md) · [Docker](docs/docker.md) · [Что изменилось](CHANGELOG.md) · [MIT](LICENSE)

[Предварительная версия 3.2.0b2](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/preview-3.2.0b2) устанавливается отдельно. Новые функции из рабочей ветки ещё не выпущены.
