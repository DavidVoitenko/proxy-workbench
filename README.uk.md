<!-- Generated. Edit packaging/readme/uk.yml and run python packaging/readme/build.py -->

<img src="docs/assets/icon.png" alt="" width="96" height="96">

# Proxy Workbench

**Один безкоштовний застосунок для двох справ: відкрити сайти, які у вас заблоковані, і знайти проксі, які справді працюють.** Він працює на вашому комп’ютері: знаходить сервер або проксі, який відповідає, і підключає через нього браузер та інші програми. Код відкритий, обліковий запис не потрібен.

[English](README.md) · [Русский](README.ru.md) · **Українська** · [Polski](README.pl.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md) · [Português](README.pt.md) · [Italiano](README.it.md) · [Türkçe](README.tr.md) · [日本語](README.ja.md) · [简体中文](README.zh-CN.md)

<table>
<tr>

<td width="50%" valign="top">

### Відкрити заблоковані сайти

У вашій мережі не відкриваються новини, месенджери чи інші сервіси.

**1.** У розділі **Відкритий інтернет** вставте ключ і натисніть **Додати ключ**. Ключ — це рядок на зразок `vless://…`. Його дає VPN-сервіс, знайомий або ваш власний сервер.

**2.** Натисніть **Підключити** (першого разу **Завантажити й підключити**) і зачекайте, доки з’явиться **Підключено**.

**3.** Ключа немає? Натисніть **У мене немає ключа** й виберіть інший спосіб.

**[Завантажити →](#download)**

</td>

<td width="50%" valign="top">

### Знайти робочі проксі

Проксі передає ваші запити сайту з іншої адреси. Це потрібно для тестів, скриптів і домашніх серверів.

**1.** Відкрийте **Сканування → Швидкий старт** і виберіть мету або введіть сайт, який вам дозволено перевіряти.

**2.** Натисніть **Знайти і перевірити**. Застосунок перевіряє адреси з публічних списків, це триває до трьох хвилин.

**3.** Натисніть **Скопіювати** або дайте своїй програмі одну адресу з розділу **Ротаційний шлюз**.

**[Спробувати демо →](https://davidvoitenko.github.io/proxy-workbench/demo.html)**

</td>

</tr>
</table>

**[Завантажити 4.0.0](#download)** · [Посібник користувача](docs/manual.en.md) · [Усі інструкції](docs/README.md) · [Сайт](https://davidvoitenko.github.io/proxy-workbench/)

## Що вміє застосунок

### Відкрити заблоковані сайти

- **[Ключі й підписки](docs/start/i-have-a-key.md).** VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC, WireGuard. Застосунок бере найшвидший ключ і переходить на інший, якщо цей перестав працювати.
- **Сайти на ваш вибір.** Ви вирішуєте, що йде через ключ: усе, лише сайти з вашого списку або все, крім них, наприклад крім вашого банку.
- **[Без ключа](docs/start/no-key.md).** Відкрийте деякі сайти напряму, поверніть повідомлення [Telegram](docs/start/telegram.md) або скористайтеся Cloudflare WARP, публічними серверами чи Tor (якщо встановлено Tor Browser).
- **[Чому сайт не відкривається](docs/start/site-does-not-open.md).** Імовірна причина й те, що може допомогти, зокрема там, де [відкриваються лише дозволені сайти](docs/start/allowed-sites-only.md).
- **[Свій сервер](docs/start/own-server.md).** Орендуйте сервер із Debian або Ubuntu. Застосунок покаже кожну зміну, а потім налаштує його.
- **Телефон і рідні.** [Android](docs/start/phone-android.md), [iPhone](docs/start/phone-iphone.md), [застосунок на флешці](docs/start/without-internet.md) і [ваш інтернет для близької людини](docs/start/help-relatives.md), якщо ваш провайдер дає іншим підключатися до вас.
- **[Не працює?](docs/start/it-does-not-work.md)** Знайдіть своє повідомлення й дізнайтеся, що натиснути.

### Знайти робочі проксі

- **[Зібрати](docs/start/find-free-proxies.md).** Від самого початку ввімкнено 112 публічних списків. Додайте [власний список](docs/start/check-my-list.md) і платні проксі.
- **Перевірити.** Час відповіді, країна й причина кожної невдачі. Запити справжні, до сайтів, які вам дозволено перевіряти. Можна й за розкладом, на комп’ютері або NAS.
- **[Користуватися](docs/start/one-address.md).** Одна адреса, `127.0.0.1:8899`, приймає HTTP і SOCKS5 та сама змінює проксі. Список можна зберегти в TXT, CSV або JSON.
- **[Автоматизувати](docs/start/api-mcp-n8n.md).** Скрипти, ШІ-агенти й n8n.

<a href="https://davidvoitenko.github.io/proxy-workbench/demo.html"><img src="docs/assets/screenshots/results-dark.png" alt="Таблиця результатів Proxy Workbench: час відповіді й підсумок перевірки кожного проксі" width="900"></a>

*Результати перевірки проксі. Натисніть на знімок екрана, щоб роздивитися інтерфейс із даними для прикладу.*

<a id="download"></a>

## Завантажити 4.0.0

У Windows і на Mac більше нічого встановлювати не потрібно. Під час першого підключення до заблокованих сайтів застосунок завантажить із GitHub один компонент, близько 20 МБ. Оновлюєте застосунок? Спершу [збережіть копію своїх даних](docs/storage.md#copy-a-workspace-in-desktop).

> **Збірки 4.0.0 для Mac і Windows не мають підпису видавця.** Windows і macOS вас про це попередять. Спершу переконайтеся, що файл ніхто не підмінив: його SHA-256, «відбиток» із 64 символів, має збігатися з рядком цього файлу в [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS). **Не відкривайте файл**, якщо контрольної суми немає або вона відрізняється. Збіг контрольної суми не підтверджує видавця. [Що робити, якщо система вас попереджає](docs/download-warnings.md#if-your-system-warns-about-a-download)

<details>
<summary>Як перевірити SHA-256</summary>

Замість `FILE` підставте назву файлу.

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`<br>
Linux · `sha256sum 'FILE'`

</details>

Беріть перший файл у своєму рядку. Чип або процесор указано в меню Apple → **Про цей комп’ютер**.

| Система | Завантажити |
| --- | --- |
| Windows (x64, майже будь-який комп’ютер) | [Інсталятор](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe) · [Портативний ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-portable.zip) |
| Mac, чип Apple (M1 і новіші) | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.zip) |
| Mac, процесор Intel | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.zip) |
| Android 10+ (ARM64, більшість телефонів) | [Workbench VPN (APK)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk) · [SHA-256](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk.sha256) · [ARMv7](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-armv7.apk) · [x86-64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-x86_64.apk) |
| Linux | [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage) · [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-arm64.AppImage) |
| Linux, Python 3.11+ | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy_workbench-4.0.0-py3-none-any.whl) · [Встановлення](docs/manual.en.md#install) |

[Усі файли](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v4.0.0) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) · [Вихідний код](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-v4.0.0.tar.gz)

## Чого застосунок не обіцяє

- Жоден спосіб не працює в кожній мережі. Там, де відкриваються лише дозволені сайти, усе залежить від адреси сервера, регіону й оператора.
- Проєкт не тримає серверів і не продає ключів. Публічні сервери й безкоштовні проксі тримають незнайомі люди: ніколи не вводьте через них паролів і не відкривайте онлайн-банк.
- Це не анонімність. Власник сервера бачить, які сайти ви відкриваєте, а хостинг зазвичай знає, хто орендує сервер.
- Успішна перевірка стосується лише того сайту, який ви перевіряли, і лише тієї миті.
- Закони про VPN і заблоковані сайти в різних країнах різні й змінюються. Спершу дізнайтеся, що діє у вас.
- Не все перевірено в справжніх мережах, а застосунок для Android ще жодного разу не перевіряли на справжніх телефонах. Результати на сьогодні, російською: [проксі](https://davidvoitenko.github.io/proxy-workbench/roadmap.html), [VPN](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel).

## Конфіденційність

Немає ні облікового запису, ні статистики використання, ні автоматичних звітів про збої. Ключі й результати залишаються на вашому комп’ютері.<br>
Сайти, сервери й проксі, до яких ви підключаєтеся, бачать ваші запити. [Докладніше](docs/privacy.md)

## Для розробників

- **[API](docs/api.md).** Запускайте перевірки й читайте результати через локальний HTTP.
- **[MCP](docs/mcp-status.md).** Локальний сервер для ШІ-агентів, за замовчуванням лише для читання.
- **[n8n](docs/n8n.md).** Вузли спільноти `n8n-nodes-proxy-workbench`.
- **[Docker](docs/docker.md).** Перевірка проксі, API і шлюз для сервера або NAS.
- **[Командний рядок](docs/guide.md).** `proxy-workbench --help` з пакета Python, `proxy-workbench-cli --help` у Windows, якщо під час встановлення додати застосунок до PATH.

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

## Як допомогти проєкту

Ви тут уперше? Виберіть [завдання для початківців](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue). У кожному вказано потрібні файли й те, як перевірити результат. Запитання та ідеї пишіть у [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions), англійською або російською. Порядок дій описано в [CONTRIBUTING.uk.md](CONTRIBUTING.uk.md).

Дякуємо всім, хто допоміг:

[![Учасники](https://contrib.rocks/image?repo=DavidVoitenko/proxy-workbench)](https://github.com/DavidVoitenko/proxy-workbench/graphs/contributors)

## Ліцензія

[MIT](LICENSE). Застосунок для Android має власну ліцензію, [GPL-3.0](native/android-vpn/LICENSE).

[Історія змін](CHANGELOG.md) · [Плани](docs/next.uk.md)
