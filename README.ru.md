# Proxy Workbench

[English](README.md) · **Русский** · [Руководство](docs/manual.ru.md) · [API](docs/api.md) · [Статус разработки](docs/implementation.ru.md)

Проверьте свои HTTP(S) и SOCKS-прокси на нужном сайте. Сохраните подходящие адреса или подключите приложение к локальному шлюзу.

## Выпуск 3.2.0

**Установщики 3.2.0 выпущены без подписи издателя.** [Проверьте SHA-256 перед первым запуском](docs/download-warnings.md). Сверьте все 64 символа со значением из доверенного источника для той же версии и файла. **Не открывайте файл**, если суммы нет, она отличается или предупреждение осталось. Совпадение суммы не подтверждает издателя.

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`

- **Mac с чипом M (Apple Silicon)** · [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-macos-arm64.zip)
- **Windows x64** · [Установщик](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-windows-x64-setup.exe) · [Переносимый ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-windows-x64-portable.zip)
- [Linux и Python](docs/manual.ru.md#install) · [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy_workbench-3.2.0-py3-none-any.whl) · [Полный архив исходников](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-source.tar.gz) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/SHA256SUMS)

Перед установкой сохраните резервную копию данных. Часть проверок Windows и Linux завершилась с ошибками. Сборка для Mac с Intel не запустилась и в выпуск не вошла.

<img src="docs/assets/screenshots/ru/results-dark.png" alt="Результаты проверки с задержкой и статусом каждого прокси" width="640">

Для [сверки всей версии 3.2.0](docs/signing.md#release-320) положите 12 вложений выпуска в пустую папку `downloads`. Два автоматических архива GitHub оставьте за её пределами. Из доверенной копии проекта с отдельным списком сумм выполните команду ниже. Совпадение подтверждает только содержимое файлов. Аттестации всего выпуска нет.

```sh
python3 packaging/check_download.py --all ./downloads docs/checksums-v3.2.0.txt --json
```

**В исходниках после 3.2.0.** Повторную загрузку файла с прежней контрольной суммой можно обнаружить командой [`proxy-workbench verify-release inventory v3.2.0 --github --all ./downloads`](docs/signing.md#detect-a-replaced-release-attachment). Команда получает публичные сведения о выпуске без ключа. Происхождение сборки она не подтверждает.

## 🚀 Быстрый старт

Для установки из Git нужны Python 3.11 или новее, Git и pipx.

```sh
pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@v3.2.0
proxy-workbench
```

Выберите свой сайт, запустите проверку, откройте **Результаты → Свежие**. Используйте только разрешённые адреса и доверенные выходы.

[Первый запуск и вопросы](docs/manual.ru.md) · [Все инструкции](docs/README.md) · [Docker](docs/docker.md) · [Что изменилось](CHANGELOG.md) · [Приватность](docs/privacy.ru.md) · [MIT](LICENSE)

**[Версия 3.2.0](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.2.0)** ускоряет выдачу первых результатов и возобновляет прерванные проверки. [122 подтверждённых требования](docs/confirmed-3.2.0.ru.md) перечислены с условиями приёмки. Для нативных приложений VPN, включая [Android](native/android-vpn/README.md), нужна отдельная сборка из исходников.

**В разработке после 3.2.0.** [Сравнение сохранённых выборок](docs/api.md#compare-saved-matches-from-one-collection), [ход загрузки большого TXT](docs/api.md#poll-several-jobs-in-one-snapshot) и [проверка нескольких профилей](docs/device-bundle.md#test-each-protocol-across-several-bundles). [Разбор личных проверок](docs/api.md#explain-saved-private-https-checks), [пробное обновление базы](docs/doctor.md#plan-an-upgrade-of-a-stopped-database) и [маршрут IPv6](docs/vpn-preview.ru.md#когда-можно-включить-tcp-по-ipv6). [Что уже проверено](docs/implementation.ru.md#приёмка-после-320).

При запуске из исходников можно [найти общие адреса нескольких проверок](docs/quick-find.md#общие-адреса-нескольких-поисков), [сравнить провайдеров на одной выборке](docs/provider-trial-ui.md#test-the-same-accesses-on-two-to-four-services) и [продолжить поиск с подписанными лимитами](docs/signed-find.md). Для настройки и восстановления доступны [совместимое ядро для старых компьютеров x86‑64](docs/vpn-distribution.md#older-intel-or-amd-computers), [сверка восстановленной базы](docs/storage.md#verify-an-existing-restore) и [резервная копия AppImage для Linux](docs/portable.md#manage-a-linux-appimage-without-a-python-installation).
