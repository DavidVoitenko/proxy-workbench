<!-- Generated. Edit packaging/readme/uk.yml and run python packaging/readme/build.py -->

<div align="center">

<sub><a href="../../README.md">English</a> · <a href="README.ru.md">Русский</a> · <b>Українська</b> · <a href="README.pl.md">Polski</a> · <a href="README.de.md">Deutsch</a> · <a href="README.fr.md">Français</a> · <a href="README.es.md">Español</a> · <a href="README.pt.md">Português</a> · <a href="README.it.md">Italiano</a> · <a href="README.tr.md">Türkçe</a> · <a href="README.ja.md">日本語</a> · <a href="README.zh-CN.md">简体中文</a></sub>

<img src="../assets/icon.png" alt="" width="88">

# Proxy Workbench

### Безкоштовний VPN і проксі в одному застосунку.<br>Одна кнопка, без облікового запису.

VPN: one button looks for a live server and connects when pages open through it.

Proxies: the app knows 112 public lists and keeps only the proxies that answer now.

Windows, macOS, Linux and Android. An iPhone connects through a computer.

<a href="#download"><img src="https://img.shields.io/github/v/release/DavidVoitenko/proxy-workbench?label=%D0%B2%D0%B5%D1%80%D1%81%D1%96%D1%8F&amp;color=0f9d6b" alt="версія" height="20"></a> <a href="#download"><img src="https://img.shields.io/github/downloads/DavidVoitenko/proxy-workbench/total?label=%D0%B7%D0%B0%D0%B2%D0%B0%D0%BD%D1%82%D0%B0%D0%B6%D0%B5%D0%BD%D1%8C&amp;color=0f9d6b" alt="завантажень" height="20"></a> <a href="#license"><img src="https://img.shields.io/static/v1?label=%D0%BB%D1%96%D1%86%D0%B5%D0%BD%D0%B7%D1%96%D1%8F&amp;message=MIT%20%C2%B7%20GPL-3.0&amp;color=0f9d6b" alt="ліцензія" height="20"></a>

<a href="https://davidvoitenko.github.io/proxy-workbench/start/connect.uk.html"><picture><source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/readme/connected-dark.uk.webp"><img src="../assets/screenshots/readme/connected-light.uk.webp" alt="Сторінка «Інтернет»: підключення активне, показано країну та велику круглу кнопку" width="410"></picture></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.uk.html"><picture><source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/readme/quick-start-found-dark.uk.webp"><img src="../assets/screenshots/readme/quick-start-found-light.uk.webp" alt="Застосунок знайшов робочі проксі й показує кнопку «Скопіювати»" width="410"></picture></a>

<sub>The app with example data.</sub>

<a href="https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk"><img src="../assets/buttons/android.svg" height="44" alt="Download for Android"></a> <a href="https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe"><img src="../assets/buttons/windows.svg" height="44" alt="Download for Windows"></a> <a href="#download"><img src="../assets/buttons/mac.svg" height="44" alt="Choose the file for a Mac"></a> <a href="https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage"><img src="../assets/buttons/linux.svg" height="44" alt="Download for Linux"></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.uk.html"><img src="../assets/buttons/iphone.svg" height="44" alt="Connect an iPhone, step by step"></a>

<sub>The files have no publisher signature yet: [how to check and open them](#check-the-file).</sub>

[Try it in the browser](https://davidvoitenko.github.io/proxy-workbench/demo.html?lang=uk) · [Is it safe?](#know) · [Everything it can do](#everything) · [Guides](#guides)

</div>

> Why free? The servers belong to other people, the project has none of its own. Do not type passwords or open your bank through them.

<a id="free-vpn"></a>

## Free VPN

1. Відкрийте застосунок і виберіть **Інтернет**.
2. Натисніть **Підключити**. Застосунок один раз запитає, чи можна користуватися безкоштовними серверами інших людей.
3. Дочекайтеся напису **Ви підключені** або **Увімкнено, без сервера** й відкрийте сайт.

[Як підключитися: покрокова інструкція](https://davidvoitenko.github.io/proxy-workbench/start/connect.uk.html)

<p align="center"><a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-android.uk.html"><img src="../assets/screenshots/readme/android-on.webp" alt="Workbench VPN на телефоні: підключено, показано країну й швидкість" width="31%"></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-android.uk.html"><img src="../assets/screenshots/readme/android-countries.webp" alt="Workbench VPN: сторінка «Країни», смужки показують швидкість відповіді" width="31%"></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-android.uk.html"><img src="../assets/screenshots/readme/android-own-proxy.webp" alt="Workbench VPN: сторінка «Мій проксі» з кнопкою «Перевірити й підключити»" width="31%"></a><br><sub>The same button on an Android phone.</sub></p>

<a id="free-proxies"></a>

## Free proxies

1. Виберіть **Перевірка** та введіть сайт для перевірки або залиште поле порожнім.
2. Натисніть **Знайти**. Застосунок залишить лише ті проксі, через які сайт справді відкривається.
3. Натисніть **Скопіювати** або дайте програмі одну адресу: вона сама змінюватиме проксі.

20 working proxies were found in 4 to 5 seconds, version 3.3.3 took 10 to 31 (our measurement on a home connection).

On an Android phone: **More → Free proxies → Find proxies**.

[Як знайти проксі: покрокова інструкція](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.uk.html)

<a id="know"></a>

## Що варто знати заздалегідь

| You use | Хто бачить, які сайти ви відкриваєте | Для чого підходить |
| --- | --- | --- |
| **Безкоштовні сервери інших людей**<br><sub>Безкоштовно</sub> | Незнайома людина, яка тримає сервер. З безкоштовним проксі або без сервера — ще й ваш інтернет-провайдер | Сайти, новини й відео. Не для паролів і банку<br>**Never:** passwords and the bank |
| **Ваш власний проксі**<br><sub>Скільки просить продавець</sub> | Продавець і ваш інтернет-провайдер | На щодень, зі сталою адресою та вибором країни<br>**Never:** passwords without HTTPS |
| **Ваш власний сервер, для досвідчених**<br><sub>Оренда невеликого сервера в хостингової компанії</sub> | Хостингова компанія бачить адреси сайтів і знає, хто платить | На щодень, для пошти й роботи, можна поділитися з рідними<br>**Never:** giving its link to strangers |

Your address is not always hidden. If the screen says **On, without a server**, sites see your real one. [Always hide my address](https://davidvoitenko.github.io/proxy-workbench/start/connect.uk.html) rules that out. [Who sees what, in full](https://davidvoitenko.github.io/proxy-workbench/start/is-it-safe.html)<sup>EN</sup>

<details>
<summary><b>What else to know</b></summary>

- Жоден спосіб не працює в усіх мережах. Застосунок пробує кілька, але іноді не допомагає жоден.
- When everything but a few sites is closed for you, nobody gets out, and neither does this app.
- The owner of a free server or proxy can read and change pages without HTTPS.
- Закони про VPN і заблоковані сайти різняться в різних країнах. Дізнайтеся, що дозволено там, де ви живете.

Немає облікового запису, збору статистики й автоматичних звітів про збої. Посилання та результати залишаються на вашому комп’ютері. Сайти, сервери й проксі, до яких ви підключаєтеся, бачать ваші запити. [Що і де зберігається](../privacy.md)<sup>EN</sup>

</details>

<details>
<summary><b>How to check us</b></summary>

- GitHub builds the files from this code and signs a record of it: `gh attestation verify FILE --repo DavidVoitenko/proxy-workbench`.
- More than 18 000 automated tests run on Windows, macOS and Linux. [See the runs](https://github.com/DavidVoitenko/proxy-workbench/actions/workflows/ci.yml)
- Found a weakness? Tell us [privately](https://github.com/DavidVoitenko/proxy-workbench/security/advisories/new), not in a public issue.

Inside is [Mihomo v1.19.35](https://github.com/MetaCubeX/mihomo), the open-source program that carries the VPN. An installation with pip, or Docker, downloads it at the first connection, about 20 MB.

</details>

<a id="download"></a>

## Завантажити 4.0.0

<a id="check-the-file"></a>

<details>
<summary>Windows або macOS попереджає про файл? Як перевірити й відкрити його</summary>

Збірки 4.0.0 для Mac і Windows не мають підпису видавця, тому система попереджає про них. Спершу переконайтеся, що файл ніхто не підмінив: його SHA-256 — відбиток із 64 символів — має збігатися з рядком у [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS). **Не відкривайте файл**, якщо контрольної суми немає або вона відрізняється. Збіг контрольної суми не підтверджує видавця.

Замість `FILE` впишіть назву файла:

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`<br>
Linux · `sha256sum 'FILE'`

[Що робити, якщо система попереджає: покрокова інструкція](../program/download-warnings.md#if-your-system-warns-about-a-download)<sup>EN</sup>. Який у вас Mac? У меню Apple виберіть **Про цей Mac** — там указано чип або процесор. Оновлюєтеся? Спершу [збережіть копію своїх даних](../program/storage.md#move-to-another-computer)<sup>EN</sup>: закрийте застосунок і самі скопіюйте всю папку даних. Вбудована копія не містить ваших посилань VPN, власних серверів і збережених проксі.

</details>

| Система | Завантажити |
| --- | --- |
| **Android** 10 або новіший (ARM64, більшість телефонів) | [Download Workbench VPN (APK)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk) · [How to install, step by step](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.uk.html) · [TV, old phone, Chromebook](../phone/personal-vpn-android.md#which-file-to-take)<sup>EN</sup> |
| **iPhone** | [Три способи підключитися без нашого застосунку](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.uk.html) |
| **Windows** (x64, майже будь-який комп’ютер) | [Інсталятор](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe) · [Портативний ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-portable.zip) |
| **Mac**, чип Apple (M1 і новіші) | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.zip) |
| **Mac**, процесор Intel | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.zip) |
| **Linux** | [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage) · [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-arm64.AppImage) |
| Будь-яка система з Python 3.11 або новішим | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy_workbench-4.0.0-py3-none-any.whl) · [Встановлення](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#install) |

[Усі файли](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v4.0.0) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) · [Вихідний код](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-v4.0.0.tar.gz)

Did it help? A star on the [project page](https://github.com/DavidVoitenko/proxy-workbench) makes the app easier to find. Everybody can see who gave one.

<a href="https://github.com/DavidVoitenko/proxy-workbench"><img src="../assets/buttons/star.svg" height="44" alt="Star"></a>

GitHub не відкривається? [Передайте застосунок без інтернету](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.uk.html).

---

<a id="everything"></a>

# Що вміє застосунок

## Simple

| Function | <sub>На комп’ютері</sub> | <sub>На телефоні Android</sub> |
| --- | :---: | :---: |
| Відкривати заблоковані сайти однією кнопкою | ✓ | ✓ |
| Вибрати країну | ✓ | ✓ |
| Перевірити швидкість, надійність адреси й чи не обходить щось VPN | ✓ | ✓ |
| Підключатися через власний проксі | ✓ | ✓ |
| Знайти спосіб, який приймають сервіси ШІ | ✓ | ✓ |
| Знайти безкоштовні проксі й перевірити їх на своїх сайтах | ✓ | ✓ |
| Дізнатися, чому сайт не відкривається | ✓ | ✓ |
| Залишити банк поза VPN | ✓ | ✓ |
| Підключатися лише через сервер, який відкриває потрібні вам сайти | ✓ | ✓ |
| Два сервери поспіль: жоден власник не бачить і вас, і сайти, які ви відкриваєте | ✓ | ✓ |
| Відсіяти сервер незнайомця, який підмінює сайти, і не пускати через нього незашифровані сторінки | ✓ | ✓ |
| Блокувати рекламу й стеження під час підключення | ✓ | ✓ |
| Перевірити, чи працюють ігри й дзвінки | ✓ | ✓ |
| Мати запас серверів для мереж, де відкриваються лише дозволені сайти | ✓ | ✓ |
| Передати застосунок без інтернету | ✓ | ✓ |
| Підключитися знову після перезапуску | ✓ | ✓ |
| Наш застосунок для телевізора з Android TV або Google TV | – | ✓ |
| Повернути Telegram без сервера | ✓ | – |
| Не використовувати країни, у яких ви не хочете бути | ✓ | – |
| Підключити ігрову приставку, телевізор або роутер | ✓ | – |
| Check proxies on your own site | ✓ | – |
| Повернути всі налаштування перед видаленням застосунку | ✓ | – |

The same and more, each function with its guide:

<details>
<summary><b>VPN на комп’ютері</b> · <b>19</b></summary>

- [Одна кнопка](https://davidvoitenko.github.io/proxy-workbench/start/connect.uk.html). Застосунок сам шукає спосіб: без сервера, через безкоштовні сервери або перевірені безкоштовні проксі.
- [Country](https://davidvoitenko.github.io/proxy-workbench/start/choose-country.html)<sup>EN</sup>. The fastest one, or any country of the free lists: the app looks for a server there and checks that sites really see that country.
- [Leave out countries](../vpn/internet-connection.md)<sup>EN</sup> where you do not want to be, for example your own.
- [Speed and a clean address](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup>. One button shows the speed, how sites see the address and whether anything goes past the VPN.
- [Власний проксі](https://davidvoitenko.github.io/proxy-workbench/start/own-proxy.uk.html). Вставте рядок від продавця й натисніть **Перевірити й підключити**.
- [Сервер перестав відповідати](https://davidvoitenko.github.io/proxy-workbench/start/connect.uk.html)? Застосунок перейде на наступний робочий. Якщо ви дозволили безкоштовні сервери, це може бути один із них.
- [Увесь комп’ютер чи браузер](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.uk.html). Один перемикач підключає всі програми. Без нього VPN працює для браузера й більшості програм.
- [A console, a TV or a router](https://davidvoitenko.github.io/proxy-workbench/start/tv-console-router.html)<sup>EN</sup>. The computer gives a PlayStation, a Switch or a TV an address, and a router a file.
- [Які сайти](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.uk.html). Усі, лише зі списку або всі, крім них, наприклад банку.
- [Programs without the VPN](https://davidvoitenko.github.io/proxy-workbench/start/one-program.html)<sup>EN</sup>. Choose the file of the program itself: Snap, Flatpak and AppImage do not work this way. On a Mac with macOS 27 list the sites instead.
- [Block ads and trackers](../vpn/internet-connection.md)<sup>EN</sup>. Off at first. Ads inside videos may stay.
- [Завжди приховувати мою адресу](https://davidvoitenko.github.io/proxy-workbench/start/connect.uk.html). Застосунок пропускатиме способи без сервера. Без **Увесь комп’ютер** дзвінки в браузері й деякі програми все одно можуть обходити VPN.
- [Protection from strangers’ servers](../vpn/strangers-servers.md)<sup>EN</sup>. A free server that swaps a certificate or changes a page is dropped, and unencrypted pages do not go through it.
- [Double protection](../vpn/double-protection.md)<sup>EN</sup>. Two servers in a row in two countries: nobody on the way knows both you and your sites. It is slower.
- [Не виходити в інтернет, якщо VPN від’єднався](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.uk.html). Спочатку вимкнено. Тоді сайти в браузері чекатимуть на VPN, а не відкриватимуться напряму. Щоб це діяло для всіх програм, увімкніть також **Увесь комп’ютер**.
- [A message when the connection is lost](../vpn/internet-connection.md)<sup>EN</sup>, also while the page is closed.
- [Підключення після перезапуску](https://davidvoitenko.github.io/proxy-workbench/start/connect.uk.html) відновиться, якщо позначити **Підключатися під час увімкнення комп’ютера**. Якщо ввімкнено **Увесь комп’ютер**, щоразу натискайте **Підключити** самі: система проситиме дозволу.
- [Telegram](https://davidvoitenko.github.io/proxy-workbench/start/telegram.uk.html). Повідомлення знову працюють без сервера й облікового запису.
- [Чому сайт не відкривається](https://davidvoitenko.github.io/proxy-workbench/start/site-does-not-open.uk.html). Введіть адресу й дізнайтеся простими словами причину та який спосіб може допомогти.

</details>

<details>
<summary><b>Проксі</b> · <b>8</b></summary>

- [Free lists](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.uk.html). **Find** reads 13 lists chosen for a quick start. Tick **All enabled sources** under **More settings**, and it reads all 112. You can add your own.
- [Ваші проксі в будь-якому вигляді](https://davidvoitenko.github.io/proxy-workbench/start/own-proxy.uk.html). Вставте рядок, таблицю, повідомлення від продавця або посилання.
- [VPN через безкоштовні проксі](https://davidvoitenko.github.io/proxy-workbench/start/free-proxies-vpn.uk.html). Застосунок підключається, лише якщо через проксі відкриваються потрібні вам сайти.
- [Перевірка на ваших сайтах](https://davidvoitenko.github.io/proxy-workbench/start/check-my-list.uk.html). Справжні запити, скільки треба разів, із потрібною вам відповіддю.
- [Response time](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup> of every proxy that works, with each search.
- [Country](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup> after one free download of the country database on the page **Sources**.
- [Speed and black lists](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup> with the button **Check speed and cleanliness**. Or tick **Only fast** or **Only clean** before the search.
- [Причини](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup>. Пояснюється кожна помилка: немає відповіді, неправильний пароль, відмова сайту та інше.

</details>

<details>
<summary><b>Android</b> · <b>16</b></summary>

- [Та сама кнопка на телефоні](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.uk.html). Наш застосунок, без комп’ютера й облікового запису.
- [Countries](https://davidvoitenko.github.io/proxy-workbench/start/choose-country.html)<sup>EN</sup>. The fastest one or any country of the free lists.
- [Check the connection](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup>. Speed, a clean address and leaks.
- [AI services](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.uk.html). The app looks for a server that ChatGPT, Claude, Gemini and others accept.
- [Free proxies](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.uk.html). Up to 30 that work now, by country. Copy them or connect through one.
- [Які програми використовують VPN](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.uk.html). Банк та інші програми можна залишити поза ним.
- [Ваш власний проксі](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.uk.html). Вставте рядок від продавця або відскануйте код.
- [Double protection](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.uk.html). Two servers in two countries: the first knows you and not the sites, the second the other way round.
- [Protection from strangers’ servers](../vpn/strangers-servers.md)<sup>EN</sup>. While you are connected the app goes on checking the certificates of well-known sites and drops a server that forges them.
- [Сайт не відкривається?](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.uk.html) Телефон сам знайде причину.
- [Sites that must open](../phone/phone-extras.md)<sup>EN</sup>. Name up to four, and the app takes only a server that opens them all.
- [Block ads and trackers](../phone/phone-extras.md)<sup>EN</sup>. The list comes with the app. Ads inside videos may stay.
- [Calls and games](../phone/phone-extras.md)<sup>EN</sup>. After connecting, the app says whether they get through this server.
- [A button in the quick settings](../phone/phone-extras.md)<sup>EN</sup>. One tap turns the VPN on and off.
- [Android TV and Google TV](../phone/other-devices.md#android-tv)<sup>EN</sup>. The same app, with the remote.
- [Поділитися з близькою людиною](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.uk.html). Застосунок можна передати з телефона на телефон навіть без інтернету.

</details>

<details>
<summary><b>iPhone: три способи</b> · <b>3</b></summary>

- [Якщо у вас немає нічого свого](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.uk.html). Комп’ютер знайде безкоштовні сервери й дасть телефону список, який сам оновлюється.
- [Зовсім без застосунків](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.uk.html). iPhone виходить в інтернет через ваш комп’ютер у тій самій мережі Wi-Fi.
- [З власним проксі](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.uk.html). Після зчитування коду з комп’ютера телефон працює без нього.

</details>

<details>
<summary><b>Сервіси ШІ</b> · <b>2</b></summary>

- [Справжня перевірка](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.uk.html). ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney і Mistral: чи пускає кожен сервіс вашу адресу й країну?
- [Знайти спосіб і підключитися](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.uk.html). Позначте потрібні сервіси — застосунок шукатиме адресу, яку приймуть усі.

</details>

<details>
<summary><b>Мережі, де відкриваються лише дозволені сайти</b> · <b>2</b></summary>

- [Перевірте](https://davidvoitenko.github.io/proxy-workbench/start/allowed-sites-only.uk.html), чи така у вас мережа. Поки що застосунок знає дозволені сайти лише однієї країни. В інструкції показано, як перевірити це вручну.
- [Запас](https://davidvoitenko.github.io/proxy-workbench/start/allowed-sites-only.uk.html). Поки мережа ще відкрита, застосунок збереже до 200 робочих серверів на той день, коли завантажити вже нічого не можна буде.

Ніхто не може гарантувати вихід із такої мережі. Усе залежить від оператора й регіону та змінюється щодня.

</details>

<details>
<summary><b>Для інших людей</b> · <b>3</b></summary>

- [Передати застосунок без інтернету](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.uk.html). На флешці, через Wi-Fi або кодами на екрані.
- [Під паролем](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.uk.html). Робочі сервери можна передати в одному захищеному файлі.
- [Підключити телефон](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.uk.html) за QR-кодом.

</details>

<details>
<summary><b>Зручність і приватність</b> · <b>7</b></summary>

- 12 мов, темна й світла теми.
- [All tools on one page](../program/all-tools.md)<sup>EN</sup>, with a search for what you want to do.
- [Застосунок оновлюється сам](../program/auto-update.md)<sup>EN</sup> з GitHub і спершу перевіряє файл. На Mac останній крок за вами, а Android може попросити підтвердження. Це можна вимкнути.
- Без облікового запису й без статистики використання.
- [Ваші посилання й результати залишаються на комп’ютері](../privacy.md)<sup>EN</sup>, в одній папці з налаштуваннями.
- [Перехід на інший комп’ютер](https://davidvoitenko.github.io/proxy-workbench/start/new-computer.uk.html). Закрийте застосунок і самі скопіюйте всю папку даних. Вбудована копія не містить ваших посилань VPN, власних серверів і збережених проксі.
- [Remove everything](https://davidvoitenko.github.io/proxy-workbench/start/remove-the-app.uk.html). One button gives the computer its own settings back and checks that.

</details>

<a id="experts"></a>

## Для досвідчених

You do not need this to begin.

<details>
<summary><b>Your own server, Tor and other ways</b> · <b>11</b></summary>

- [Підключити власний сервер](https://davidvoitenko.github.io/proxy-workbench/start/i-have-a-key.uk.html). Посилання й підписки: VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC, AnyTLS, WireGuard і AmneziaWG.
- [A safe VPN of your own](https://davidvoitenko.github.io/proxy-workbench/start/buy-own-vpn.html)<sup>EN</sup>. Which server to rent, where, what it costs and what to press after that.
- [Новий сервер за один раз](https://davidvoitenko.github.io/proxy-workbench/start/own-server.uk.html). Орендуйте сервер із Debian або Ubuntu. Застосунок покаже всі зміни й налаштує його.
- [Поділитися інтернетом](https://davidvoitenko.github.io/proxy-workbench/start/help-relatives.uk.html). Близька людина виходить в інтернет через ваш комп’ютер; денний ліміт задаєте ви.
- [Власний вхідний сервер](https://davidvoitenko.github.io/proxy-workbench/start/own-entry-server.uk.html). Сім кроків — і адресу перевірять, перш ніж ви заплатите за решту.
- [Tor](../vpn/tor-and-warp.md)<sup>EN</sup>. On a computer it needs Tor Browser, on Android it is inside the app. With bridges for networks that block Tor.
- [Cloudflare WARP](../vpn/tor-and-warp.md)<sup>EN</sup>, on a computer and on Android, after you accept the terms of Cloudflare.
- [Psiphon](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. Працює з консольним клієнтом Psiphon і його файлом налаштувань, які ви маєте принести самі.
- [Коли більше нічого не проходить](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. Тунель через DNS або сервер для дзвінків (TURN).
- [Допомогти незнайомим людям підключитися до Tor](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. Ваш комп’ютер передає зашифрований трафік у вибраний вами час.
- [Розповісти, що працює у вашого оператора](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. Текст без особистих даних ви прочитаєте перед надсиланням.

</details>

<details>
<summary><b>The VPN in detail</b> · <b>5</b></summary>

- [Сайти, які мають відкриватися](https://davidvoitenko.github.io/proxy-workbench/start/connect.uk.html). Укажіть до восьми сайтів — застосунок підключиться лише способом, який відкриває їх усі.
- [Меню біля годинника](https://davidvoitenko.github.io/proxy-workbench/start/connect.uk.html) на Mac. У Windows спершу ввімкніть **Розширений режим**, потім **Як це працює → Тловий шар → Показувати піктограму в системному лотку** й натисніть **Застосувати**.
- [Сайт без сервера](https://davidvoitenko.github.io/proxy-workbench/start/site-does-not-open.uk.html). Застосунок надсилає назву сайту частинами, і деякі блокування її не помічають.
- [Зашифрований DNS](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. Застосунок запитує адреси сайтів захищеним каналом. Якщо там ніхто не відповість, він запитає вашу мережу, як і раніше.
- [Інша адреса](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. Виберіть інший сервер або отримайте нову адресу для свого модема, мобільного проксі чи хмарного сервера.

</details>

<details>
<summary><b>Checks of proxies in detail</b> · <b>7</b></summary>

- [Many proxies of your own](../proxies/own-proxies.md)<sup>EN</sup>. Paste the whole list from the seller. The address can change every few minutes, and each browser profile can have one of its own.
- [Анонімність](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup>. Перевірте, чи передає проксі сайту вашу справжню адресу.
- [Підроблені сертифікати](https://davidvoitenko.github.io/proxy-workbench/start/free-proxies-vpn.uk.html). Застосунок відкине проксі, якщо помітить, що той підмінює сертифікат перевіреного сайту.
- [Історія](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup>. Попередні перевірки зберігаються — видно, які проксі працюють довше.
- [Розклад](../automation/schedule-cli.md)<sup>EN</sup>. Застосунок повторює перевірки у заданий час, зокрема на домашньому сервері.
- [Платні проксі](../proxies/provider-adapters.md)<sup>EN</sup>. Завантажте список від постачальника й перевірте постачальників на своїх сайтах.
- [Менше навантаження на домашній роутер](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.uk.html). Якщо роутер відхиляє нові з’єднання, пошук сповільниться й спробує ще раз.

</details>

<details>
<summary><b>Одна адреса для ваших програм</b> · <b>7</b></summary>

- [Одна адреса](https://davidvoitenko.github.io/proxy-workbench/start/one-address.uk.html), `127.0.0.1:8899` з логіном і паролем приймає HTTP і SOCKS5 та підставляє робочий проксі для кожного з’єднання.
- [Автоматична зміна](../gateway/exit-rotation.md)<sup>EN</sup>, якщо перервався зв’язок або минуло кілька хвилин, коли її ввімкнено. Якщо сайт на https:// відмовляє, натисніть **Змінити зараз** або попросіть про це скрипт.
- [Ваші й платні проксі](../gateway/exit-rotation.md)<sup>EN</sup> теж можна використовувати; для платних є денний ліміт.
- [Мобільні проксі](../gateway/exit-rotation.md)<sup>EN</sup>. Застосунок відкриває посилання постачальника й чекає на нову адресу.
- [Та сама адреса](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#gateway)<sup>EN</sup>. Назва сеансу в логіні закріплює за вами один проксі на вибраний час.
- [Групи](../gateway/group-ports.md)<sup>EN</sup>. Один порт для однієї країни, інший — для іншого завдання.
- [Домашня мережа](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#gateway)<sup>EN</sup>. Інші пристрої підключаються до адреси за паролем.

</details>

<details>
<summary><b>Експорт</b> · <b>4</b></summary>

- [Файли](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#export)<sup>EN</sup>. TXT, CSV, JSON, список для proxychains, файл PAC або власний шаблон рядка.
- [Антидетект-браузери](../gateway/antidetect.md)<sup>EN</sup>. AdsPower, Dolphin Anty, GoLogin, Multilogin, Octo Browser, Undetectable, Incogniton, MoreLogin і Kameleo.
- [Clash і sing-box](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#export)<sup>EN</sup>. Готові профілі для цих програм.
- [Власний діапазон IPv6](../gateway/ipv6-prefix.md)<sup>EN</sup>. Один орендований сервер стає проксі з новою адресою для кожного з’єднання.

</details>

<details>
<summary><b>Автоматизація</b> · <b>7</b></summary>

- [API](../automation/api.md)<sup>EN</sup>. Запускайте перевірки й читайте результати через локальний HTTP.
- [MCP](../automation/mcp-status.md)<sup>EN</sup>. Локальний сервер для ШІ-агентів. Він лише читає, доки ви не дозволите більше.
- [n8n](../automation/n8n.md)<sup>EN</sup>. Вузли спільноти `n8n-nodes-proxy-workbench`.
- [Docker](../automation/docker.md)<sup>EN</sup>. Перевірки, API і шлюз на сервері або NAS.
- [A Linux server without a screen](../vpn/linux-server.md)<sup>EN</sup>. A VPN for the whole server over SSH, and a start together with the system.
- [Розширення для браузера](../automation/browser-extension.md)<sup>EN</sup> для Chrome і Firefox. Також є готові файли для [Home Assistant](../automation/home-assistant.md)<sup>EN</sup>, [Grafana](../gateway/group-metrics.md)<sup>EN</sup> та [Crawlee](../automation/crawlee.md)<sup>EN</sup>.
- [Командний рядок](../program/guide.md)<sup>EN</sup>. Майже все працює і в терміналі: `proxy-workbench --help` з пакетом Python, `proxy-workbench-cli --help` з інсталятором для Windows.

</details>

<details>
<summary><b>Why not just take a list from GitHub?</b></summary>

<p align="center"><a href="https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.uk.html"><picture><source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/readme/proxies-dark.uk.webp"><img src="../assets/screenshots/readme/proxies-light.uk.webp" alt="The page Proxies: twenty addresses, each with its country, its kind and how fast it answers" width="100%"></picture></a><br><sub>Example data.</sub></p>

The addresses are the same, the app reads such lists too. The check is different.

|  | A ready-made list | The app |
| --- | --- | --- |
| **When** | When the file was made: minutes, hours or days ago | Now, after you press **Find** |
| **From where** | The computer of its author | Your computer and your network |
| **On what** | A site of the author’s choice, if any | The site that you type |
| **One dies** | Your script gets an error | The gateway takes the next one |

Many free proxies die within minutes. Search right before you need them.

**What you learn about every proxy**

- **With every search:** whether it opens your site, how fast it answers, and the reason when it fails.
- **With one more button,** **Check speed and cleanliness:** the speed in Mbit/s and whether black lists name the address.
- **After one free download:** the country of every proxy. The **Country database** is on the page **Sources**.
- **In Advanced mode:** whether the proxy passes your own address on, and whether public spam lists (DNSBL) name it.

</details>

<details>
<summary><b>For your script</b></summary>

```sh
# one checked proxy from the running app
curl 'http://127.0.0.1:8765/random?protocol=socks5&format=txt'

# five proxies that open your site, then stop (Python package)
proxy-workbench run --url https://example.com/ --check-as-collected --want 5 --cancel-on-goal
```

Or enter one address, `127.0.0.1:8899`, and the app changes the proxies behind it. [How to do it](https://davidvoitenko.github.io/proxy-workbench/start/one-address.uk.html) · [API, MCP, n8n](https://davidvoitenko.github.io/proxy-workbench/start/api-mcp-n8n.uk.html)

</details>

[Every single function, one line each](../program/functions.md)<sup>EN</sup>

<a id="guides"></a>

## Інструкції для різних потреб

Не знаєте, з чого почати? [Чотири запитання підкажуть потрібну сторінку](https://davidvoitenko.github.io/proxy-workbench/start/choose.uk.html).

Pages marked EN are in English.

- **Open sites:** [on this computer](https://davidvoitenko.github.io/proxy-workbench/start/connect.uk.html) · [on Android](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.uk.html) · [on an iPhone](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.uk.html) · [choose a country](https://davidvoitenko.github.io/proxy-workbench/start/choose-country.html)<sup>EN</sup> · [through my own proxy](https://davidvoitenko.github.io/proxy-workbench/start/own-proxy.uk.html) · [AI services](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.uk.html) · [Telegram](https://davidvoitenko.github.io/proxy-workbench/start/telegram.uk.html) · [for the whole computer](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.uk.html) · [one program](https://davidvoitenko.github.io/proxy-workbench/start/one-program.html)<sup>EN</sup> · [a TV, a console or a router](https://davidvoitenko.github.io/proxy-workbench/start/tv-console-router.html)<sup>EN</sup>
- **Проксі:** [знайти безкоштовні](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.uk.html) · [підключитися через них](https://davidvoitenko.github.io/proxy-workbench/start/free-proxies-vpn.uk.html) · [перевірити список](https://davidvoitenko.github.io/proxy-workbench/start/check-my-list.uk.html) · [одна адреса для програми](https://davidvoitenko.github.io/proxy-workbench/start/one-address.uk.html) · [скрипти, ШІ-агенти, n8n](https://davidvoitenko.github.io/proxy-workbench/start/api-mcp-n8n.uk.html)
- **Передати застосунок:** [без інтернету](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.uk.html)
- **Trouble:** [it does not work](https://davidvoitenko.github.io/proxy-workbench/start/it-does-not-work.uk.html) · [a site does not open](https://davidvoitenko.github.io/proxy-workbench/start/site-does-not-open.uk.html) · [is this server any good?](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup> · [only a few sites open](https://davidvoitenko.github.io/proxy-workbench/start/allowed-sites-only.uk.html) · [move to a new computer](https://davidvoitenko.github.io/proxy-workbench/start/new-computer.uk.html) · [remove the app](https://davidvoitenko.github.io/proxy-workbench/start/remove-the-app.uk.html)
- **For experienced people:** [a VPN of your own: what to buy](https://davidvoitenko.github.io/proxy-workbench/start/buy-own-vpn.html)<sup>EN</sup> · [your own server](https://davidvoitenko.github.io/proxy-workbench/start/i-have-a-key.uk.html) · [a new server](https://davidvoitenko.github.io/proxy-workbench/start/own-server.uk.html) · [your own entry server](https://davidvoitenko.github.io/proxy-workbench/start/own-entry-server.uk.html) · [share your internet](https://davidvoitenko.github.io/proxy-workbench/start/help-relatives.uk.html)

[Посібник користувача](https://davidvoitenko.github.io/proxy-workbench/manual.en.html)<sup>EN</sup> · [Усі документи](https://davidvoitenko.github.io/proxy-workbench/guides.uk.html) · [Сайт](https://davidvoitenko.github.io/proxy-workbench/index.uk.html)

<a id="where-it-works"></a>

## Where it works

No table yet: it needs five answers about the same kind of network in one country.

[Tell us about yours](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml): four questions, two minutes. What you write on GitHub is public. If that can harm you, do not write.

<a id="help"></a>

## Help in 5 minutes

- **1 minute.** [Vote for what comes next](https://github.com/DavidVoitenko/proxy-workbench/discussions/categories/ideas?discussions_q=category%3AIdeas+sort%3Atop): press the arrow beside an idea.
- **2 minutes.** [Tell whether it works in your network](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml): the country, the kind of network and what helped.
- **5 minutes.** [Correct a clumsy phrase](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=translation.yml) in your language.
- **5 minutes.** [Send a list](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=list.yml) of free proxies or servers that you have found or keep yourself.

Розкажіть, що працює у вашій країні, а що ні: [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions), будь-якою мовою. Хочете писати код? Виберіть завдання з міткою [good first issue](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue): у кожному вказано файли й спосіб перевірки. Кроки описано в [CONTRIBUTING.md](../contributing/CONTRIBUTING.uk.md).

Дякуємо всім, хто допоміг:

<a href="https://github.com/olaf6630"><img src="https://avatars.githubusercontent.com/u/218727472?s=96&amp;v=4" alt="olaf6630" title="olaf6630" width="48" height="48"></a>
<a href="https://github.com/MuhammadArsalanSiddique"><img src="https://avatars.githubusercontent.com/u/354846928?s=96&amp;v=4" alt="MuhammadArsalanSiddique" title="MuhammadArsalanSiddique" width="48" height="48"></a>
<a href="https://github.com/offline20"><img src="https://avatars.githubusercontent.com/u/125842988?s=96&amp;v=4" alt="offline20" title="offline20" width="48" height="48"></a>
<a href="https://github.com/nextammy"><img src="https://avatars.githubusercontent.com/u/211279635?s=96&amp;v=4" alt="nextammy" title="nextammy" width="48" height="48"></a>
<a href="https://github.com/Thejas10042001"><img src="https://avatars.githubusercontent.com/u/124007430?s=96&amp;v=4" alt="Thejas10042001" title="Thejas10042001" width="48" height="48"></a>
<a href="https://github.com/sapeyasapeya-create"><img src="https://avatars.githubusercontent.com/u/369740036?s=96&amp;v=4" alt="sapeyasapeya-create" title="sapeyasapeya-create" width="48" height="48"></a>
<a href="https://github.com/Ayuush2444"><img src="https://avatars.githubusercontent.com/u/100771119?s=96&amp;v=4" alt="Ayuush2444" title="Ayuush2444" width="48" height="48"></a>
<a href="https://github.com/m7wr"><img src="https://avatars.githubusercontent.com/u/191619217?s=96&amp;v=4" alt="m7wr" title="m7wr" width="48" height="48"></a>
<a href="https://github.com/gravion-ux"><img src="https://avatars.githubusercontent.com/u/257365443?s=96&amp;v=4" alt="gravion-ux" title="gravion-ux" width="48" height="48"></a>
<a href="https://github.com/epangar"><img src="https://avatars.githubusercontent.com/u/27685802?s=96&amp;v=4" alt="epangar" title="epangar" width="48" height="48"></a>
<a href="https://github.com/techkayacodes"><img src="https://avatars.githubusercontent.com/u/74741855?s=96&amp;v=4" alt="techkayacodes" title="techkayacodes" width="48" height="48"></a>
<a href="https://github.com/Preethikka12"><img src="https://avatars.githubusercontent.com/u/228422776?s=96&amp;v=4" alt="Preethikka12" title="Preethikka12" width="48" height="48"></a>
<a href="https://github.com/sapeya-dev"><img src="https://avatars.githubusercontent.com/u/371130022?s=96&amp;v=4" alt="sapeya-dev" title="sapeya-dev" width="48" height="48"></a>
<a href="https://github.com/vishwajeetbedse"><img src="https://avatars.githubusercontent.com/u/224478983?s=96&amp;v=4" alt="vishwajeetbedse" title="vishwajeetbedse" width="48" height="48"></a>
<a href="https://github.com/wilsonccccc"><img src="https://avatars.githubusercontent.com/u/6146503?s=96&amp;v=4" alt="wilsonccccc" title="wilsonccccc" width="48" height="48"></a>
<a href="https://github.com/dantebo3010"><img src="https://avatars.githubusercontent.com/u/307646199?s=96&amp;v=4" alt="dantebo3010" title="dantebo3010" width="48" height="48"></a>
<a href="https://github.com/ds0008"><img src="https://avatars.githubusercontent.com/u/174370393?s=96&amp;v=4" alt="ds0008" title="ds0008" width="48" height="48"></a>
<a href="https://github.com/Pushkar-33"><img src="https://avatars.githubusercontent.com/u/311401442?s=96&amp;v=4" alt="Pushkar-33" title="Pushkar-33" width="48" height="48"></a>

## Для розробників

A service in Python on your own computer with a web page, data in SQLite, Mihomo for the VPN. The Android app is separate: Java and an engine in Go.

```mermaid
flowchart LR
  P["Web page<br>frontend/"] --> S["Local service<br>proxy_workbench/"]
  S --> D[("SQLite")]
  S --> L["Public lists"] --> C["Check on your sites"]
  S --> G["One address<br>127.0.0.1:8899"]
  S --> M["Mihomo"] --> I(("Internet"))
  A["Android app<br>native/android-vpn/"] --> I
```

Python 3.11 або новіший, локальний вебінтерфейс і окремий застосунок для Android. [Як влаштовано й перевіряється код](../contributing/CONTRIBUTING.uk.md) · [API](../automation/api.md)<sup>EN</sup> · [MCP](../automation/mcp-status.md)<sup>EN</sup> · [Плани](../development/next.uk.md) · [Історія змін](../../CHANGELOG.md)

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

## What is where

- [`proxy_workbench`](../../proxy_workbench): The app for the computer, in Python
- [`frontend`](../../frontend): Its pages, before they are built
- [`native`](../../native): The Android app and the Mac app
- [`docs`](..): Guides, this website and the translations
- [`packaging`](../../packaging): How the files for download, the demo and this page are made
- [`integrations`](../../integrations): n8n, Home Assistant, Grafana, browsers and others
- [`examples`](../../examples): Files to copy and change
- [`tests`](../../tests): What runs before every version

<a id="license"></a>

## Ліцензія

Code of the program: [MIT](../../LICENSE). The Android app as a whole: [GPL-3.0](../../native/android-vpn/LICENSE), with the engine Mihomo inside. [All parts and their licences](../../THIRD_PARTY_NOTICES.md)
