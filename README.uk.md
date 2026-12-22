<!-- Generated. Edit packaging/readme/uk.yml and run python packaging/readme/build.py -->

<div align="center">

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.webp"><img src="docs/assets/hero-light.webp" alt="Відчинена хвіртка, за нею світла стежка до сяйного глобуса; поруч ноутбук і телефон із великою круглою кнопкою живлення" width="100%"></picture>

# Proxy Workbench

**Безкоштовний VPN і проксі в одному застосунку. Одна кнопка, без облікового запису.**

Натисніть **Підключити**: застосунок сам знайде робочий спосіб і підключиться, а заблоковані сайти відкриються у браузері.

Windows · macOS · Linux · Android · iPhone із застосунком з App Store

<a href="#download"><img src="https://img.shields.io/github/v/release/DavidVoitenko/proxy-workbench?label=version&amp;color=0f9d6b" alt="version" height="20"></a> <a href="#download"><img src="https://img.shields.io/github/downloads/DavidVoitenko/proxy-workbench/total?label=downloads&amp;color=0f9d6b" alt="downloads" height="20"></a> <a href="LICENSE"><img src="https://img.shields.io/static/v1?label=license&amp;message=MIT&amp;color=0f9d6b" alt="license" height="20"></a>

<sub><a href="README.md">English</a> · <a href="README.ru.md">Русский</a> · <b>Українська</b> · <a href="README.pl.md">Polski</a> · <a href="README.de.md">Deutsch</a> · <a href="README.fr.md">Français</a> · <a href="README.es.md">Español</a> · <a href="README.pt.md">Português</a> · <a href="README.it.md">Italiano</a> · <a href="README.tr.md">Türkçe</a> · <a href="README.ja.md">日本語</a> · <a href="README.zh-CN.md">简体中文</a></sub>

</div>

<a id="download"></a>

## Завантажити 4.0.0

Виберіть перший файл у своєму рядку. Для Windows і Mac більше нічого встановлювати не треба. Під час першого підключення застосунок сам завантажить із GitHub ще одну частину, приблизно 20 МБ.

<details>
<summary>Windows або macOS попереджає про файл? Як перевірити й відкрити його</summary>

Збірки 4.0.0 для Mac і Windows не мають підпису видавця, тому система попереджає про них. Спершу переконайтеся, що файл ніхто не підмінив: його SHA-256 — відбиток із 64 символів — має збігатися з рядком у [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS). **Не відкривайте файл**, якщо контрольної суми немає або вона відрізняється. Збіг контрольної суми не підтверджує видавця.

Замість `FILE` впишіть назву файла:

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`<br>
Linux · `sha256sum 'FILE'`

[Що робити, якщо система попереджає: покрокова інструкція](docs/download-warnings.md#if-your-system-warns-about-a-download). Який у вас Mac? У меню Apple виберіть **Про цей Mac** — там указано чип або процесор. Оновлюєтеся? Спершу [збережіть копію своїх даних](docs/storage.md#move-to-another-computer): закрийте застосунок і самі скопіюйте всю папку даних. Вбудована копія не містить ваших посилань VPN, власних серверів і збережених проксі.

</details>

| Система | Завантажити |
| --- | --- |
| **Windows** (x64, майже будь-який комп’ютер) | [Інсталятор](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe) · [Портативний ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-portable.zip) |
| **Mac**, чип Apple (M1 і новіші) | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.zip) |
| **Mac**, процесор Intel | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.zip) |
| **Linux** | [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage) · [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-arm64.AppImage) |
| **Android** 10 або новіший (ARM64, більшість телефонів) | [Workbench VPN (APK)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk) · [SHA-256](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk.sha256) |
| **iPhone** | [Три способи підключитися без нашого застосунку](docs/start/phone-iphone.uk.md) |
| Будь-яка система з Python 3.11 або новішим | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy_workbench-4.0.0-py3-none-any.whl) · [Встановлення](docs/manual.en.md#install) |

[Усі файли](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v4.0.0) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) · [Вихідний код](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-v4.0.0.tar.gz)

GitHub does not open for somebody? [Pass the app on without internet](docs/start/without-internet.uk.md).

<p align="center"><a href="docs/start/connect.uk.md"><img src="docs/assets/screenshots/open/connected.webp" alt="Сторінка «Інтернет»: підключення активне, показано країну та велику круглу кнопку" width="76%"></a> <a href="docs/start/phone-android.uk.md"><img src="docs/assets/screenshots/open/android-on.webp" alt="Workbench VPN on a phone: Connected, the country and the speed" width="21%"></a></p>

<table>
<tr>

<td width="50%" valign="top">

### Відкрийте заблоковані сайти

Безкоштовний VPN для комп’ютера й телефона.

**1.** Відкрийте застосунок і виберіть **Інтернет**.

**2.** Натисніть **Підключити**. Застосунок один раз запитає, чи можна користуватися безкоштовними серверами інших людей.

**3.** Дочекайтеся напису **Ви підключені** або **Увімкнено, без сервера** й відкрийте сайт.

**[Як підключитися: покрокова інструкція →](docs/start/connect.uk.md)**

</td>

<td width="50%" valign="top">

### Знайдіть робочі проксі

Безкоштовні адреси для тестів, скриптів і програм.

**1.** Виберіть **Перевірка** та введіть сайт для перевірки або залиште поле порожнім.

**2.** Натисніть **Знайти**. Застосунок залишить лише ті проксі, через які сайт справді відкривається.

**3.** Натисніть **Скопіювати** або дайте програмі одну адресу: вона сама змінюватиме проксі.

**[Як знайти проксі: покрокова інструкція →](docs/start/find-free-proxies.uk.md)**

</td>

</tr>
</table>

## Безкоштовно або зі своїм проксі чи сервером

Застосунок завжди безкоштовний. Почніть з однієї кнопки. Якщо потрібна стала адреса, скористайтеся купленим проксі. Купили VPN? Тоді користуйтеся застосунком цього VPN.

|  | Безкоштовні сервери інших людей | Ваш власний проксі | Ваш власний сервер, для досвідчених |
| --- | --- | --- | --- |
| **Ціна** | Безкоштовно | Скільки просить продавець | Оренда невеликого сервера в хостингової компанії |
| **Швидкість** | Щоразу різна. Застосунок вибирає найшвидший із тих, що знайшов | Зазвичай стабільна, залежить від продавця | Стабільна, сервером користуєтеся лише ви |
| **Хто бачить, які сайти ви відкриваєте** | Незнайома людина, яка тримає сервер. З безкоштовним проксі або без сервера — ще й ваш інтернет-провайдер | Продавець і ваш інтернет-провайдер | Хостингова компанія бачить адреси сайтів і знає, хто платить |
| **Для чого підходить** | Сайти, новини й відео. Не для паролів і банку | На щодень, зі сталою адресою та вибором країни | На щодень, для пошти й роботи, можна поділитися з рідними |
| **З чого почати** | [Натиснути одну кнопку](docs/start/connect.uk.md) | [Вставити рядок від продавця](docs/start/own-proxy.uk.md) | [Дозволити застосунку налаштувати сервер](docs/start/own-server.uk.md) |

## Що вміє застосунок

| What it can do | On the computer | On an Android phone |
| --- | --- | --- |
| Open blocked sites with one button | ✓ | ✓ |
| Choose the country | ✓ | ✓ |
| Connect through your own proxy | ✓ | ✓ |
| Leave the bank outside the VPN | ✓ | ✓ |
| Find out why a site does not open | ✓ | ✓ |
| Find a way that AI services accept | ✓ |  |
| Bring Telegram back without a server | ✓ |  |
| Keep a reserve of servers for networks where only approved sites open | ✓ | ✓ |
| Find free proxies and check them on your sites | ✓ |  |
| One address for programs, with changing proxies behind it | ✓ |  |
| Pass the app on without internet | ✓ | ✓ |
| Connect again after a restart | ✓ | ✓ |
| Update itself | ✓ | ✓ |
| API, MCP, n8n and Docker | ✓ |  |

### VPN на комп’ютері

- **[Одна кнопка](docs/start/connect.uk.md).** Застосунок сам шукає спосіб: без сервера, через безкоштовні сервери або перевірені безкоштовні проксі.
- **[Країна](docs/start/connect.uk.md).** Найшвидша або будь-яка зі списку.
- **[Власний проксі](docs/start/own-proxy.uk.md).** Вставте рядок від продавця й натисніть **Перевірити й підключити**.
- **[Сервер перестав відповідати](docs/start/connect.uk.md)?** Застосунок перейде на наступний робочий.
- **[Увесь комп’ютер чи лише браузер](docs/start/whole-computer.uk.md).** Ви вирішуєте, які програми користуються VPN.
- **[Які сайти](docs/start/whole-computer.uk.md).** Усі, лише зі списку або всі, крім них, наприклад банку.
- **[Сайти, які мають відкриватися](docs/start/connect.uk.md).** Укажіть до восьми сайтів — застосунок підключиться лише способом, який відкриває їх усі.
- **[Приховати мою адресу](docs/start/connect.uk.md).** Застосунок пропускатиме способи, за яких сайти бачать вашу справжню адресу.
- **[Не виходити в інтернет, якщо VPN від’єднався](docs/start/whole-computer.uk.md).** Спочатку вимкнено. Тоді сайти в браузері чекатимуть на VPN, а не відкриватимуться напряму. Щоб це діяло для всіх програм, увімкніть також **Увесь комп’ютер**.
- **[Підключення після перезапуску](docs/start/connect.uk.md)** відновиться, якщо позначити **Підключатися під час увімкнення комп’ютера**. Якщо ввімкнено **Увесь комп’ютер**, щоразу натискайте **Підключити** самі: система проситиме дозволу.
- **[Меню біля годинника](docs/start/connect.uk.md)** на Mac. У Windows спершу ввімкніть **Розширений режим**, потім **Як це працює → Тловий шар → Показувати піктограму в системному лотку** й натисніть **Застосувати**.
- **[Сайт без сервера](docs/start/site-does-not-open.uk.md).** Застосунок надсилає назву сайту частинами, і деякі блокування її не помічають.
- **[Telegram](docs/start/telegram.uk.md).** Повідомлення знову працюють без сервера й облікового запису.
- **[Зашифрований DNS](docs/manual.en.md#open).** Мережа не зможе прочитати чи підмінити адреси сайтів, які ви шукаєте.
- **[Інша адреса](docs/manual.en.md#open).** Виберіть інший сервер або отримайте нову адресу для свого модема, мобільного проксі чи хмарного сервера.
- **[Чому сайт не відкривається](docs/start/site-does-not-open.uk.md).** Введіть адресу й дізнайтеся простими словами причину та який спосіб може допомогти.

### Android

- **[Та сама кнопка на телефоні](docs/start/phone-android.uk.md).** Наш застосунок, без комп’ютера й облікового запису.
- **[Країни](docs/start/phone-android.uk.md).** Найшвидша або на ваш вибір.
- **[Які програми використовують VPN](docs/start/phone-android.uk.md).** Банк та інші програми можна залишити поза ним.
- **[Ваш власний проксі](docs/start/phone-android.uk.md).** Вставте рядок від продавця або відскануйте код.
- **[Сайт не відкривається?](docs/start/phone-android.uk.md)** Телефон сам знайде причину.
- **[Поділитися з близькою людиною](docs/start/without-internet.uk.md).** Застосунок можна передати з телефона на телефон навіть без інтернету.

Застосунок новий, на справжньому телефоні його ще ніхто не пробував.

<p><img src="docs/assets/screenshots/open/android-on.webp" alt="Workbench VPN on a phone: Connected, the country and the speed" width="30%"> <img src="docs/assets/screenshots/open/android-countries.webp" alt="Workbench VPN: the page Countries, bars show how fast each one answers" width="30%"> <img src="docs/assets/screenshots/open/android-own-proxy.webp" alt="Workbench VPN: the page My own proxy with the button Check and connect" width="30%"></p>

### iPhone: три способи

- **[Якщо у вас немає нічого свого](docs/start/phone-iphone.uk.md).** Комп’ютер знайде безкоштовні сервери й дасть телефону список, який сам оновлюється.
- **[Зовсім без застосунків](docs/start/phone-iphone.uk.md).** iPhone виходить в інтернет через ваш комп’ютер у тій самій мережі Wi-Fi.
- **[З власним проксі](docs/start/phone-iphone.uk.md).** Після зчитування коду з комп’ютера телефон працює без нього.

Ці способи перевіряли без справжнього iPhone.

### Сервіси ШІ

- **[Справжня перевірка](docs/start/ai-services.uk.md).** ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney і Mistral: чи пускає кожен сервіс вашу адресу й країну?
- **[Знайти спосіб і підключитися](docs/start/ai-services.uk.md).** Позначте потрібні сервіси — застосунок шукатиме адресу, яку приймуть усі.

### Мережі, де відкриваються лише дозволені сайти

- **[Перевірте](docs/start/allowed-sites-only.uk.md)**, чи така у вас мережа. Поки що застосунок знає дозволені сайти лише однієї країни. В інструкції показано, як перевірити це вручну.
- **[Запас](docs/start/allowed-sites-only.uk.md).** Поки мережа ще відкрита, застосунок збереже до 200 робочих серверів на той день, коли завантажити вже нічого не можна буде.

Ніхто не може гарантувати вихід із такої мережі. Усе залежить від оператора й регіону та змінюється щодня.

### Для інших людей

- **[Передати застосунок без інтернету](docs/start/without-internet.uk.md).** На флешці, через Wi-Fi або кодами на екрані.
- **[Під паролем](docs/start/without-internet.uk.md).** Робочі сервери можна передати в одному захищеному файлі.
- **[Підключити телефон](docs/start/phone-iphone.uk.md)** за QR-кодом.

### Проксі

- **[Безкоштовні списки](docs/start/find-free-proxies.uk.md).** Від початку ввімкнено 112 відкритих списків, можна додати й свої.
- **[Ваші проксі в будь-якому вигляді](docs/start/own-proxy.uk.md).** Вставте рядок, таблицю, повідомлення від продавця або посилання.
- **[VPN через безкоштовні проксі](docs/start/free-proxies-vpn.uk.md).** Застосунок підключається, лише якщо через проксі відкриваються потрібні вам сайти.
- **[Перевірка на ваших сайтах](docs/start/check-my-list.uk.md).** Справжні запити, скільки треба разів, із потрібною вам відповіддю.
- **[Країна, швидкість і час відповіді](docs/speed-test.md)** кожного проксі.
- **[Анонімність](docs/manual.en.md#check).** Перевірте, чи передає проксі сайту вашу справжню адресу.
- **[Підроблені сертифікати](docs/start/free-proxies-vpn.uk.md).** Застосунок відкине проксі, який підмінює сертифікат сайту.
- **[Причини](docs/manual.en.md#check).** Пояснюється кожна помилка: немає відповіді, неправильний пароль, відмова сайту та інше.
- **[Історія](docs/manual.en.md#check).** Попередні перевірки зберігаються — видно, які проксі працюють довше.
- **[Розклад](docs/schedule-cli.md).** Застосунок повторює перевірки у заданий час, зокрема на домашньому сервері.
- **[Платні проксі](docs/provider-adapters.md).** Завантажте список від постачальника й перевірте постачальників на своїх сайтах.
- **[Менше навантаження на домашній роутер](docs/start/find-free-proxies.uk.md).** Якщо роутер відхиляє нові з’єднання, пошук сповільниться й спробує ще раз.

<a href="docs/start/find-free-proxies.uk.md"><img src="docs/assets/screenshots/open/quick-start-found.webp" alt="Застосунок знайшов робочі проксі й показує кнопку «Скопіювати»" width="100%"></a>

### Одна адреса для ваших програм

- **[Одна адреса](docs/start/one-address.uk.md),** `127.0.0.1:8899` з логіном і паролем приймає HTTP і SOCKS5 та підставляє робочий проксі для кожного з’єднання.
- **[Автоматична зміна](docs/exit-rotation.md)**, якщо перервався зв’язок або минуло кілька хвилин, коли її ввімкнено. Якщо сайт на https:// відмовляє, натисніть **Змінити зараз** або попросіть про це скрипт.
- **[Ваші й платні проксі](docs/exit-rotation.md)** теж можна використовувати; для платних є денний ліміт.
- **[Мобільні проксі](docs/exit-rotation.md).** Застосунок відкриває посилання постачальника й чекає на нову адресу.
- **[Та сама адреса](docs/manual.en.md#gateway).** Назва сеансу в логіні закріплює за вами один проксі на вибраний час.
- **[Групи](docs/group-ports.md).** Один порт для однієї країни, інший — для іншого завдання.
- **[Домашня мережа](docs/manual.en.md#gateway).** Інші пристрої підключаються до адреси за паролем.

### Експорт

- **[Файли](docs/manual.en.md#export).** TXT, CSV, JSON, список для proxychains, файл PAC або власний шаблон рядка.
- **[Антидетект-браузери](docs/antidetect.md).** AdsPower, Dolphin Anty, GoLogin, Multilogin, Octo Browser, Undetectable, Incogniton, MoreLogin і Kameleo.
- **[Clash і sing-box](docs/manual.en.md#export).** Готові профілі для цих програм.
- **[Власний діапазон IPv6](docs/ipv6-prefix.md).** Один орендований сервер стає проксі з новою адресою для кожного з’єднання.

### Автоматизація

- **[API](docs/api.md).** Запускайте перевірки й читайте результати через локальний HTTP.
- **[MCP](docs/mcp-status.md).** Локальний сервер для ШІ-агентів. Він лише читає, доки ви не дозволите більше.
- **[n8n](docs/n8n.md).** Вузли спільноти `n8n-nodes-proxy-workbench`.
- **[Docker](docs/docker.md).** Перевірки, API і шлюз на сервері або NAS.
- **[Browser extension](docs/browser-extension.md)** for Chrome and Firefox. There are ready files for [Home Assistant](docs/home-assistant.md), [Grafana](docs/group-metrics.md) and [Crawlee](docs/crawlee.md) too.
- **[Командний рядок](docs/guide.md).** Майже все працює і в терміналі: `proxy-workbench --help` з пакетом Python, `proxy-workbench-cli --help` з інсталятором для Windows.

### Зручність і приватність

- **12 мов,** темна й світла теми.
- **[The app updates itself](docs/auto-update.md)** from GitHub and checks the file first. On a Mac the last step is yours, and Android may ask you to confirm. You can turn this off.
- **Без облікового запису** й без статистики використання.
- **[Усе залишається у вас](docs/privacy.md).** Посилання, налаштування й результати зберігаються в одній папці на вашому комп’ютері.
- **[Перехід на інший комп’ютер](docs/start/new-computer.md).** Закрийте застосунок і самі скопіюйте всю папку даних. Вбудована копія не містить ваших посилань VPN, власних серверів і збережених проксі.

### Для досвідчених

- **[Підключити власний сервер](docs/start/i-have-a-key.uk.md).** Посилання й підписки: VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC, AnyTLS, WireGuard і AmneziaWG.
- **[Новий сервер за один раз](docs/start/own-server.uk.md).** Орендуйте сервер із Debian або Ubuntu. Застосунок покаже всі зміни й налаштує його.
- **[Поділитися інтернетом](docs/start/help-relatives.uk.md).** Близька людина виходить в інтернет через ваш комп’ютер; денний ліміт задаєте ви.
- **[Власний вхідний сервер](docs/start/own-entry-server.uk.md).** Сім кроків — і адресу перевірять, перш ніж ви заплатите за решту.
- **[Tor](docs/start/connect.uk.md).** Потрібен Tor Browser на комп’ютері. Є мости для мереж, де Tor заблоковано.
- **[Cloudflare WARP](docs/start/connect.uk.md).** Застосунок отримає для вас безкоштовне посилання, коли ви приймете умови Cloudflare.
- **[Psiphon](docs/manual.en.md#open).** Працює з консольним клієнтом Psiphon і його файлом налаштувань, які ви маєте принести самі.
- **[Коли більше нічого не проходить](docs/manual.en.md#open).** Тунель через DNS або сервер для дзвінків (TURN).
- **[Допомогти незнайомим людям підключитися до Tor](docs/manual.en.md#open).** Ваш комп’ютер передає зашифрований трафік у вибраний вами час.
- **[Розповісти, що працює у вашого оператора](docs/manual.en.md#open).** Текст без особистих даних ви прочитаєте перед надсиланням.

Щоб почати, нічого з цього не потрібно. Спершу спробуйте одну кнопку.

## Інструкції для різних потреб

Не знаєте, з чого почати? [Чотири запитання підкажуть потрібну сторінку](docs/start/choose.uk.md).

- **Відкрити сайти:** [на цьому комп’ютері](docs/start/connect.uk.md) · [на Android](docs/start/phone-android.uk.md) · [на iPhone](docs/start/phone-iphone.uk.md) · [через власний проксі](docs/start/own-proxy.uk.md) · [сервіси ШІ](docs/start/ai-services.uk.md) · [Telegram](docs/start/telegram.uk.md) · [на всьому комп’ютері](docs/start/whole-computer.uk.md)
- **Проксі:** [знайти безкоштовні](docs/start/find-free-proxies.uk.md) · [підключитися через них](docs/start/free-proxies-vpn.uk.md) · [перевірити список](docs/start/check-my-list.uk.md) · [одна адреса для програми](docs/start/one-address.uk.md) · [скрипти, ШІ-агенти, n8n](docs/start/api-mcp-n8n.uk.md)
- **Передати застосунок:** [без інтернету](docs/start/without-internet.uk.md)
- **Trouble:** [it does not work](docs/start/it-does-not-work.uk.md) · [a site does not open](docs/start/site-does-not-open.uk.md) · [only a few sites open](docs/start/allowed-sites-only.uk.md) · [move to a new computer](docs/start/new-computer.md) · [remove the app](docs/start/remove-the-app.md)
- **Для досвідчених:** [власний сервер](docs/start/i-have-a-key.uk.md) · [новий сервер](docs/start/own-server.uk.md) · [власний вхідний сервер](docs/start/own-entry-server.uk.md) · [поділитися інтернетом](docs/start/help-relatives.uk.md)

[Посібник користувача](docs/manual.en.md) · [Усі документи](https://davidvoitenko.github.io/proxy-workbench/guides.uk.html) · [Сайт](https://davidvoitenko.github.io/proxy-workbench/)

## Що варто знати заздалегідь

- Жоден спосіб не працює в усіх мережах. Застосунок пробує кілька, але іноді не допомагає жоден.
- У проєкту немає власних серверів, і він нічого не продає. Безкоштовні сервери й проксі належать незнайомим людям: не вводьте через них паролі й не відкривайте банк.
- VPN приховує вашу адресу від сайтів, але не від власника сервера.
- Успішна перевірка стосується лише цього сайту й цієї миті.
- Закони про VPN і заблоковані сайти різняться в різних країнах. Дізнайтеся, що дозволено там, де ви живете.
- The Android app was tested in an emulator with Android 10 and 14 and connected on one real phone. Nobody has tried it yet in a network with real blocking.
- VPN перевірили на справжньому ядрі, сервері з Ubuntu і в мережі Tor. У мережі зі справжніми блокуваннями й на справжньому телефоні його ще ніхто не пробував. [Що перевірено](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

## Приватність

Немає облікового запису, збору статистики й автоматичних звітів про збої. Посилання та результати залишаються на вашому комп’ютері.<br>
Сайти, сервери й проксі, до яких ви підключаєтеся, бачать ваші запити. [Що і де зберігається](docs/privacy.md)

## Для розробників

Python 3.11 або новіший, локальний вебінтерфейс і окремий застосунок для Android. [Як влаштовано й перевіряється код](CONTRIBUTING.uk.md) · [API](docs/api.md) · [MCP](docs/mcp-status.md) · [Плани](docs/next.uk.md) · [Історія змін](CHANGELOG.md)

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

## Як допомогти

Did the app help you? Put a star at the top of this page: that way other people find it too.

Розкажіть, що працює у вашій країні, а що ні: [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions), будь-якою мовою. Хочете писати код? Виберіть завдання з міткою [good first issue](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue): у кожному вказано файли й спосіб перевірки. Кроки описано в [CONTRIBUTING.md](CONTRIBUTING.uk.md).

Дякуємо всім, хто допоміг:

[![Учасники](https://contrib.rocks/image?repo=DavidVoitenko/proxy-workbench)](https://github.com/DavidVoitenko/proxy-workbench/graphs/contributors)

## Ліцензія

[MIT](LICENSE). Застосунок для Android має власну ліцензію, [GPL-3.0](native/android-vpn/LICENSE).
