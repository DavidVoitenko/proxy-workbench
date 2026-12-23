# Как помочь Proxy Workbench

[English](CONTRIBUTING.md) · **Русский** · [Українська](CONTRIBUTING.uk.md) · [Deutsch](CONTRIBUTING.de.md) · [Español](CONTRIBUTING.es.md) · [Français](CONTRIBUTING.fr.md) · [Italiano](CONTRIBUTING.it.md) · [Polski](CONTRIBUTING.pl.md) · [Português](CONTRIBUTING.pt.md) · [Türkçe](CONTRIBUTING.tr.md) · [日本語](CONTRIBUTING.ja.md) · [简体中文](CONTRIBUTING.zh-CN.md)

Спасибо, что помогаете. Нужны сообщения об ошибках, новые публичные источники прокси, переводы, документация и код. Писать можно по-русски или по-английски.

## Быстрые способы помочь

- **Сообщить об ошибке.** Откройте [issue](https://github.com/DavidVoitenko/proxy-workbench/issues/new/choose) и укажите систему, версию приложения и что вы ожидали увидеть.
- **Предложить источник.** Добавьте его в [issue #6](https://github.com/DavidVoitenko/proxy-workbench/issues/6) с адресом и форматом списка.
- **Улучшить перевод.** Следуйте [инструкции по переводу](docs/translating.md).
- **Задать вопрос или предложить идею.** Пишите в [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions).
- **Взять задачу.** Ищите issue с метками [`good first issue`](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) и [`help wanted`](https://github.com/DavidVoitenko/proxy-workbench/labels/help%20wanted).

## Первый pull request

1. Выберите задачу с меткой `good first issue` и напишите в ней комментарий, чтобы её не взял кто-то ещё. В каждой задаче указаны нужные файлы и способ проверить результат.
2. Сделайте форк и подготовьте окружение (ниже).
3. Внесите изменение и запустите тесты, указанные в задаче. Перед отправкой по возможности запустите все тесты: `python packaging/run_tests.py`.
4. Откройте pull request: опишите, что пользователь видел до и после, и укажите номер задачи (`Fixes #123`).

## Окружение для разработки

Нужны Python 3.11 или новее и Git.

```sh
git clone https://github.com/DavidVoitenko/proxy-workbench.git
cd proxy-workbench
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m proxy_workbench --version
```

В Windows активируйте окружение в PowerShell командой `.venv\Scripts\Activate.ps1`. Команда `python -m proxy_workbench` открывает приложение.

## Лицензия вашего изменения

Изменение получает лицензию папки, в которой сделано: GPL-3.0-only в `native/android-vpn`, MIT во всех остальных. В [условиях GitHub](https://docs.github.com/en/site-policy/github-terms/github-terms-of-service#6-contributions-under-repository-license) такое же правило для любого репозитория: добавленное получает ту лицензию, которая там уже есть. Авторское право остаётся вашим, подписывать ничего не нужно.

- Присылайте только то, что написали сами или вправе передать. Для чужого кода назовите автора, адрес и лицензию.
- Не копируйте код из `native/android-vpn` в другие папки: вместе с ним придёт GPL. Наоборот — можно.
- Из-за новой библиотеки сборка может остановиться со словами «no known license». [Что тогда делать](docs/licences.ru.md#тем-кто-присылает-изменения).

## Правила для pull request

- Одно изменение на один pull request, с новыми или обновлёнными тестами.
- Если меняется то, что видит пользователь, обновите [руководство на русском](docs/manual.ru.md) и [на английском](docs/manual.en.md) вместе.
- Добавьте строку в раздел **Unreleased** в [CHANGELOG.md](CHANGELOG.md).

[Где что лежит](docs/architecture.ru.md) — в какую папку класть файл. Если ваша ветка или pull request старше папок, ничего не пропадёт: влейте в ветку `main` и выполните `python packaging/layout/move.py`. Скрипт разложит ваши новые файлы и поправит импорты, пути и ссылки. Если слить ветки трудно, оставьте pull request как есть: мы перенесём его сами через `packaging/layout/patch.py`.

Подробности о сборке интерфейса, проверках и API — в [английской версии](CONTRIBUTING.md).

## Безопасность

Об уязвимостях сообщайте закрыто через [GitHub security advisories](https://github.com/DavidVoitenko/proxy-workbench/security/advisories/new), а не в открытом issue.
