# Proxy Workbench

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

[English](README.md) · [Русский](README.ru.md) · **Українська** · [Polski](README.pl.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md) · [Português](README.pt.md) · [Italiano](README.it.md) · [Türkçe](README.tr.md) · [日本語](README.ja.md) <!-- 简体中文: README.zh-CN.md -->

[Завантажити](#завантажити-333) · [Посібник](docs/manual.en.md) · [Карта функцій · RU](https://davidvoitenko.github.io/proxy-workbench/roadmap.html) · [VPN](docs/vpn-personal.md) · [Плани](docs/next.md#en)

*Посилання на посібник вище веде до англійської версії.*

**Знайдіть безкоштовні проксі, які працюють із потрібними вам сервісами.**

Власний список не потрібен: Proxy Workbench збирає адреси з відкритих джерел, надсилає справжні запити до вибраних вами сервісів і залишає проксі, які повернули очікувану відповідь. Ви бачите час відповіді та причини збоїв. Відповідні адреси можна експортувати або використовувати через один локальний шлюз. Власні проксі теж можна імпортувати.

**[Спробувати демо](https://davidvoitenko.github.io/proxy-workbench/demo.html)　·　[Завантажити 3.3.3](#завантажити-333)　·　[Налаштувати VPN на Android](docs/personal-vpn-android.md)**

<a href="https://davidvoitenko.github.io/proxy-workbench/demo.html"><img src="docs/assets/screenshots/results-dark.png" alt="Таблиця результатів Proxy Workbench із часом відповіді та підсумком перевірки кожного проксі" width="900"></a>

*Натисніть на знімок екрана, щоб випробувати інтерфейс на демонстраційних даних.*

## Завантажити 3.3.3

Збірки для Windows і Mac уже містять Python. Перед оновленням зробіть резервну копію робочих даних.

> **Збірки 3.3.3 для Mac і Windows не мають підпису видавця.** Перш ніж відкрити завантажений файл, порівняйте його SHA-256 зі значенням із надійного джерела для тієї самої версії та назви файлу, усі 64 символи. **Не відкривайте файл**, якщо контрольної суми немає, вона відрізняється або попередження не зникає. Збіг контрольної суми не підтверджує особу видавця. [Що робити, якщо система показує попередження](docs/download-warnings.md#if-your-system-warns-about-a-download)

<details>
<summary>Як перевірити SHA-256</summary>

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`

</details>

| Система | Завантажити |
| --- | --- |
| Windows x64 | [Інсталятор](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-setup.exe) · [Портативний ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-portable.zip) |
| Mac · Apple Silicon | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.zip) |
| Mac · Intel | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.zip) |
| Android 10+ · ARM64 · Workbench VPN | [APK](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/workbench-vpn-3.3.3-android-arm64.apk) · [SHA-256](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/workbench-vpn-3.3.3-android-arm64.apk.sha256) |
| Linux · Python 3.11+ | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy_workbench-3.3.3-py3-none-any.whl) · [Встановлення](docs/manual.en.md#install) |

[Усі файли](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.3.3) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/SHA256SUMS) · [Вихідний код](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-v3.3.3.tar.gz)

## Швидкий старт

1. Почніть із відкритих джерел, уже вибраних у розділі **Джерела**, або додайте власні адреси HTTP, HTTPS, SOCKS4 чи SOCKS5. Записи з паролями зберігайте в розділі **Мої проксі**.
2. Вкажіть сайт і очікувану відповідь, а потім запустіть перевірку. Відкрийте рядок у розділі **Результати → Свіжі**, щоб побачити кожну спробу.
3. Експортуйте відповідні адреси або запустіть [локальний шлюз](docs/manual.en.md#gateway) і вкажіть його адресу у своїй програмі.

## Що можна робити

- **Знаходити й порівнювати джерела.** У новій інсталяції ввімкнено 106 підтримуваних відкритих джерел. Додавайте власні списки, дивіться, які джерела дають унікальні робочі адреси, і перевіряйте, як довго результати залишаються придатними.
- **Перевіряти для свого завдання.** Перевіряйте один або кілька сервісів, які вам дозволено тестувати. Задайте умову успіху за статусом або вмістом відповіді, порівнюйте час відповіді й причини збоїв та повторюйте перевірку, щоб результати були свіжими. Успіх стосується лише цього сервісу й цієї перевірки.
- **Використовувати перевірені адреси.** Фільтруйте й експортуйте результати, підключайтеся через локальний HTTP/SOCKS5-шлюз або запускайте перевірку на NAS у Docker. Для інтеграцій є локальний API, MCP і n8n. Workbench VPN для Android — окремий застосунок для ваших власних серверів; VPN-серверів він не надає.

## ШІ-агенти, n8n і скрипти

- **MCP-сервер для ШІ-агентів.** 18 інструментів: стан пулу та шлюзу, перебіг завдань, а з вашого явного дозволу — приватна перевірка або один схвалений запуск. За замовчуванням доступ лише для читання, а кількість запитів кожного агента обмежена. Сервер звертається тільки до Proxy Workbench, запущеного на `127.0.0.1`.
  Налаштування клієнта, інструменти й обмеження: [посібник з MCP](docs/mcp-status.md)
- **Вузли спільноти для n8n.** Установіть `n8n-nodes-proxy-workbench` у власному n8n (Settings → Community nodes): монітор шлюзу, тригер, перевірки та стан запусків. [Посібник з n8n](docs/n8n.md)
- **Будь-яка програма чи скрипт.** Вкажіть адресу ротаційного шлюзу `127.0.0.1:8899` (HTTP і SOCKS5 на одному порту) або скористайтеся [локальним API](docs/api.md) чи [образом Docker](docs/docker.md).

## Нове у 3.3.3

- **VPN для Android.** Виберіть власні сервери Trojan/TLS у настільній програмі й перенесіть їх на телефон одним файлом. За замовчуванням програма шифрує список. [Налаштувати Workbench VPN](docs/personal-vpn-android.md)
- **Порт шлюзу не змінюється.** Перемикайте мережі у Windows, не змінюючи налаштування проксі в кожній програмі.
- **Керування у Windows через Alt+Tab.** Якщо у Windows 11 ARM64 немає значка в області сповіщень, перейдіть до вікна Proxy Workbench. З нього можна відкрити інтерфейс, запустити чи призупинити шлюз або вийти.

## Карта функцій

Зі 196 пунктів **129 перевірено**, ще **24 реалізовані й чекають на перевірку**. Натисніть на число, щоб побачити конкретні функції, середовища, у яких їх перевірено, і що залишилося зробити. Інтерактивна карта — російською.

| Розділ | [Перевірено](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=verified) | [Чекає на перевірку](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=review) | [Розпочато](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=partial) | [Не розпочато](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=open) | [Відкладено](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=deferred) | [Поза планами](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=limited) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Основні функції](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core) | [54](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=verified) | [7](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=review) | [2](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=partial) | 0 | 0 | [1](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=limited) |
| [Доповнення](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra) | [22](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=verified) | [4](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=review) | [4](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=partial) | [1](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=open) | 0 | [3](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=limited) |
| [VPN і пов’язані інструменти](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn) | [53](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=verified) | [13](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=review) | [8](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=partial) | 0 | [5](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=deferred) | [19](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=limited) |
| **[Усі 196 пунктів](https://davidvoitenko.github.io/proxy-workbench/roadmap.html)** | **[129](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=verified)** | **[24](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=review)** | **[14](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=partial)** | **[1](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=open)** | **[5](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=deferred)** | **[23](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=limited)** |

**VPN і пристрої.** Workbench VPN для Android 10+ ARM64 потребує ваших власних серверів. Серверів у комплекті немає. Для загальносистемного тунелю на комп’ютері потрібні окремі служби. [Особисті підключення](docs/vpn-personal.md) · [Профілі пристроїв](docs/vpn-devices.md) · [31 пункт про VPN · RU](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

## Як долучитися

Ви тут уперше? Виберіть [задачу для новачків](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue). У кожній указано потрібні файли та спосіб перевірити результат. Запитання й ідеї пишіть у [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions) англійською або російською. Порядок дій описано в [CONTRIBUTING.md](CONTRIBUTING.md).

Дякуємо всім, хто допоміг:

[![Учасники](https://contrib.rocks/image?repo=DavidVoitenko/proxy-workbench)](https://github.com/DavidVoitenko/proxy-workbench/graphs/contributors)

[Усі посібники](docs/README.md) · [API](docs/api.md) · [Docker](docs/docker.md) · [Конфіденційність](docs/privacy.md) · [Історія змін](CHANGELOG.md) · [Як долучитися](CONTRIBUTING.md) · [MIT](LICENSE)
