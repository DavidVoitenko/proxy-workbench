# Как помочь Proxy Workbench

[English](../../CONTRIBUTING.md) · **Русский** · [Українська](CONTRIBUTING.uk.md) · [Deutsch](CONTRIBUTING.de.md) · [Español](CONTRIBUTING.es.md) · [Français](CONTRIBUTING.fr.md) · [Italiano](CONTRIBUTING.it.md) · [Polski](CONTRIBUTING.pl.md) · [Português](CONTRIBUTING.pt.md) · [Türkçe](CONTRIBUTING.tr.md) · [日本語](CONTRIBUTING.ja.md) · [简体中文](CONTRIBUTING.zh-CN.md)

Спасибо, что помогаете. Нужны сообщения об ошибках, новые публичные источники прокси, переводы, документация и код. Писать можно по-русски или по-английски.

Нужно просто настроить приложение? [Бот в Telegram](https://t.me/ProxyWorkbenchBot) проведёт по шагам. Новости и новые версии — в [канале Telegram](https://t.me/ProxyWorkbench).

## Быстрые способы помочь

**За пять минут и без кода.** Всё, что вы пишете на GitHub, видно всем вместе с вашим именем там. Если это может вам навредить, не пишите.

- **[Рассказать, работает ли в вашей сети](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml).** Четыре ответа на выбор. Из них складывается таблица [«Где работает»](../readme/README.ru.md#where-it-works).
- **[Проголосовать за идею](https://github.com/DavidVoitenko/proxy-workbench/discussions/categories/ideas?discussions_q=category%3AIdeas+sort%3Atop)** стрелкой рядом с ней или предложить свою.
- **[Прислать список](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=list.yml)** бесплатных прокси или серверов, который обновляется сам.
- **[Назвать фразу, которая звучит неправильно](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=translation.yml)** на вашем языке.

**Если времени больше**

- **Сообщить об ошибке.** Заполните [форму](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=bug_report.yml): система, версия программы и что вы ожидали увидеть.
- **Улучшить перевод.** Следуйте [инструкции по переводу](../development/translating.md).
- **Задать вопрос.** Пишите в [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions).
- **Взять задачу** с меткой [`good first issue`](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) или [`help wanted`](https://github.com/DavidVoitenko/proxy-workbench/labels/help%20wanted).

Каждый, чьё изменение принято, назван в тексте следующей версии и показан на главной странице. Не хотите — напишите об этом в pull request. Прочитайте, пожалуйста, [как мы общаемся](../../.github/CODE_OF_CONDUCT.md).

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

Новые изменения получают лицензию папки, в которой сделаны: GPL-3.0-only в `native/android-vpn`, MIT в `integrations/n8n`, `integrations/home-assistant`, `examples/` и рецептах в `integrations/`, AGPL-3.0-only во всех остальных.

Отправляя изменение, вы также разрешаете автору проекта (Davyd Voitenko) публиковать его на других условиях. Авторское право и право использовать свой код где угодно остаются за вами. Подписывать ничего не нужно.

- Присылайте только то, что написали сами или вправе передать. Для чужого кода назовите автора, адрес и лицензию.
- Не копируйте код из `native/android-vpn` в другие папки: вместе с ним придёт GPL. Наоборот можно.
- Из-за новой библиотеки сборка может остановиться со словами «no known license». [Что тогда делать](../program/licences.ru.md#тем-кто-присылает-изменения).

## Правила для pull request

- Одно изменение на один pull request, с новыми или обновлёнными тестами.
- Если меняется то, что видит пользователь, обновите [руководство на русском](../program/manual.ru.md) и [на английском](../program/manual.en.md) вместе.
- Добавьте строку в раздел **Unreleased** в [CHANGELOG.md](../../CHANGELOG.md).

[Где что лежит](../architecture.ru.md) — в какую папку класть файл. Если ваша ветка или pull request старше папок, ничего не пропадёт: влейте в ветку `main` и выполните `python packaging/layout/move.py`. Скрипт разложит ваши новые файлы и поправит импорты, пути и ссылки. Если слить ветки трудно, оставьте pull request как есть: мы перенесём его сами через `packaging/layout/patch.py`.

Подробности о сборке интерфейса, проверках и API — в [английской версии](../../CONTRIBUTING.md).

## Безопасность

Об уязвимостях сообщайте закрыто через [GitHub security advisories](https://github.com/DavidVoitenko/proxy-workbench/security/advisories/new), а не в открытом issue.
