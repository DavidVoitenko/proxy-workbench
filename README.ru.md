<!-- Generated. Edit packaging/readme/ru.yml and run python packaging/readme/build.py -->

<img src="docs/assets/icon.png" alt="" width="96" height="96">

# Proxy Workbench

**Одна бесплатная программа для двух дел: открыть заблокированные сайты и найти прокси, которые правда работают.** Она работает на вашем компьютере: находит сервер или прокси, который отвечает, и подключает через него браузер и другие программы. Код открыт, учётная запись не нужна.

[English](README.md) · **Русский** · [Українська](README.uk.md) · [Polski](README.pl.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md) · [Português](README.pt.md) · [Italiano](README.it.md) · [Türkçe](README.tr.md) · [日本語](README.ja.md) · [简体中文](README.zh-CN.md)

<table>
<tr>

<td width="50%" valign="top">

### Открыть сайты без блокировок

У вас не открываются новости, мессенджеры или другие сервисы.

**1.** В разделе **Открытый интернет** вставьте ключ и нажмите **Добавить ключ**. Ключ — это строка вида `vless://…` от VPN-сервиса, знакомого или своего сервера.

**2.** Нажмите **Подключить** (в первый раз **Скачать и подключить**) и дождитесь надписи **Подключено**.

**3.** Нет ключа? Нажмите **У меня нет ключа** и выберите другой способ.

**[Скачать →](#download)**

</td>

<td width="50%" valign="top">

### Найти рабочие прокси

Прокси передаёт ваши запросы сайту с другого адреса. Нужен для тестов, сбора данных и домашнего сервера.

**1.** Откройте **Проверка → Быстрый старт** и выберите цель или впишите сайт, который вам разрешено проверять.

**2.** Нажмите **Найти и проверить**. Программа проверит адреса из открытых списков, это займёт до трёх минут.

**3.** Нажмите **Скопировать** или дайте своей программе один адрес из раздела **Ротирующий шлюз**.

**[Попробовать демо →](https://davidvoitenko.github.io/proxy-workbench/demo.html)**

</td>

</tr>
</table>

**[Скачать 4.0.0](#download)** · [Руководство](docs/manual.ru.md) · [Все инструкции](docs/README.md) · [Сайт](https://davidvoitenko.github.io/proxy-workbench/)

## Что умеет

### Открыть сайты без блокировок

- **[Ключи и подписки](docs/start/i-have-a-key.ru.md).** VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC, WireGuard. Программа берёт самый быстрый ключ и меняет его, если он перестал работать.
- **Выбор сайтов.** Вы решаете, что открывать через ключ: всё подряд, только сайты из вашего списка или всё, кроме них, например кроме банка.
- **[Нет ключа](docs/start/no-key.ru.md).** Откройте некоторые сайты напрямую, верните переписку в [Telegram](docs/start/telegram.ru.md), включите Cloudflare WARP, публичные серверы или Tor (нужен Tor Browser).
- **[Почему сайт не открывается](docs/start/site-does-not-open.ru.md).** Вероятная причина и что может помочь. Отдельно про сети, где [открываются только банки и госуслуги](docs/start/allowed-sites-only.ru.md).
- **[Свой сервер](docs/start/own-server.ru.md).** Арендуйте сервер с Debian или Ubuntu. Программа покажет все изменения и настроит его.
- **Телефон и близкие.** [Android](docs/start/phone-android.ru.md), [iPhone](docs/start/phone-iphone.ru.md), [программа на флешке](docs/start/without-internet.ru.md) и [ваш интернет для родных](docs/start/help-relatives.ru.md), если провайдер пропускает подключения к вам.
- **[Не работает?](docs/start/it-does-not-work.ru.md)** Найдите своё сообщение и узнайте, что нажать.

### Найти рабочие прокси

- **[Собрать](docs/start/find-free-proxies.ru.md).** Сразу включены 112 открытых списков. Добавьте [свой список](docs/start/check-my-list.ru.md) и платные прокси.
- **Проверить.** Время ответа, страна и причина каждого сбоя. Запросы настоящие, к сайтам, которые вам разрешено проверять. Можно по расписанию, на компьютере или NAS.
- **[Подключить](docs/start/one-address.ru.md).** Один адрес `127.0.0.1:8899` принимает HTTP и SOCKS5 и сам меняет прокси. Список можно выгрузить в TXT, CSV или JSON.
- **[Автоматизировать](docs/start/api-mcp-n8n.ru.md).** Скрипты, ИИ-агенты и n8n.

<a href="https://davidvoitenko.github.io/proxy-workbench/demo.html"><img src="docs/assets/screenshots/ru/results-dark.png" alt="Таблица результатов Proxy Workbench: время ответа и итог проверки каждого прокси" width="900"></a>

*Результаты проверки прокси. Нажмите на скриншот, чтобы попробовать интерфейс на демонстрационных данных.*

<a id="download"></a>

## Скачать 4.0.0

На Windows и Mac больше ничего устанавливать не нужно. При первом подключении к заблокированным сайтам программа сама докачает с GitHub один компонент, около 20 МБ. Обновляете программу? Сначала [сохраните копию данных](docs/storage.md#copy-a-workspace-in-desktop) (по-английски).

> **Сборки 4.0.0 для Mac и Windows выпущены без подписи издателя.** Windows и macOS об этом предупредят. Сначала убедитесь, что файл не подменили: его SHA-256, «отпечаток» из 64 символов, должен совпасть со строкой этого файла в [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS). **Не открывайте файл**, если суммы нет, она отличается или взята с незнакомого сайта. Совпадение суммы не подтверждает издателя. [Что делать, если система предупредила о загрузке](docs/download-warnings.md)

<details>
<summary>Как сверить SHA-256</summary>

Вместо `FILE` впишите имя файла.

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`<br>
Linux · `sha256sum 'FILE'`

</details>

Берите первый файл в своей строке. Чип или процессор указан в меню Apple → **Об этом Mac**.

| Система | Скачать |
| --- | --- |
| Windows (x64, почти любой компьютер) | [Установщик](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe) · [Переносимый ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-portable.zip) |
| Mac, чип Apple (M1 и новее) | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.zip) |
| Mac, процессор Intel | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.zip) |
| Android 10+ (ARM64, большинство телефонов) | [Workbench VPN (APK)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk) · [SHA-256](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk.sha256) · [ARMv7](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-armv7.apk) · [x86-64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-x86_64.apk) |
| Linux | [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage) · [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-arm64.AppImage) |
| Linux, Python 3.11+ | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy_workbench-4.0.0-py3-none-any.whl) · [Установка](docs/manual.ru.md#install) |

[Все файлы](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v4.0.0) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) · [Исходный код](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-v4.0.0.tar.gz)

## Чего программа не обещает

- Ни один способ не работает во всех сетях. Там, где открываются только разрешённые сайты, всё зависит от адреса сервера, региона и оператора.
- Своих серверов у проекта нет, ключи он не продаёт. Публичные серверы и бесплатные прокси принадлежат незнакомым людям: не вводите через них пароли и не открывайте банк.
- Это не анонимность. Владелец сервера видит, какие сайты вы открываете, а хостинг обычно знает, кто арендует сервер.
- Успешная проверка относится к этому сайту и этому моменту.
- Законы о VPN и блокировках в разных странах разные и меняются. Сначала узнайте, что действует у вас.
- Не всё проверено в настоящих сетях, а приложение для Android ещё не запускали на настоящих телефонах. Что уже проверили: [прокси](https://davidvoitenko.github.io/proxy-workbench/roadmap.html), [VPN](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel).

## Конфиденциальность

Нет учётной записи, сбора статистики и автоматических отчётов о сбоях. Ключи и результаты остаются на вашем компьютере.<br>
Сайты, серверы и прокси, к которым вы подключаетесь, видят ваши запросы. [Подробнее](docs/privacy.ru.md)

## Разработчикам

- **[API](docs/api.md).** Запуск проверок и чтение результатов по локальному HTTP.
- **[MCP](docs/mcp-status.md).** Локальный сервер для ИИ-агентов, по умолчанию только чтение.
- **[n8n](docs/n8n.md).** Узлы сообщества `n8n-nodes-proxy-workbench`.
- **[Docker](docs/docker.md).** Проверка, API и шлюз для сервера или NAS.
- **[Командная строка](docs/guide.ru.md).** `proxy-workbench --help` из пакета Python или `proxy-workbench-cli --help` в Windows, если добавить её в PATH при установке.

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

## Как помочь проекту

Впервые здесь? Выберите задачу с меткой [good first issue](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue). В каждой указаны нужные файлы и способ проверить результат. Вопросы и идеи пишите в [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions), по-русски или по-английски. Порядок действий описан в [CONTRIBUTING.ru.md](CONTRIBUTING.ru.md).

Спасибо всем, кто помогает:

[![Участники](https://contrib.rocks/image?repo=DavidVoitenko/proxy-workbench)](https://github.com/DavidVoitenko/proxy-workbench/graphs/contributors)

## Лицензия

[MIT](LICENSE). У приложения для Android своя лицензия, [GPL-3.0](native/android-vpn/LICENSE).

[История версий](CHANGELOG.md) · [Планы](docs/next.md#ru)
