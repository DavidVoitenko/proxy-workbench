<!-- Generated. Edit packaging/readme/ru.yml and run python packaging/readme/build.py -->

<div align="center">

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.webp"><img src="docs/assets/hero-light.webp" alt="Открытые садовые ворота, светлая дорога к сияющему глобусу, ноутбук и телефон с большой круглой кнопкой включения" width="100%"></picture>

# Proxy Workbench

**Бесплатный VPN и бесплатные прокси в одной программе. Одна кнопка, без регистрации.**

Нажмите **Подключить**: программа поищет способ, который открывает заблокированные сайты, и подключится сама.

<a href="#download"><img src="docs/assets/readme/download.ru.svg" alt="Скачать" height="56"></a>

Windows · macOS · Linux · Android · iPhone через приложение из App Store

<a href="#download"><img src="https://img.shields.io/github/v/release/DavidVoitenko/proxy-workbench?label=%D0%B2%D0%B5%D1%80%D1%81%D0%B8%D1%8F&amp;color=0f9d6b" alt="версия" height="20"></a> <a href="#download"><img src="https://img.shields.io/github/downloads/DavidVoitenko/proxy-workbench/total?label=%D1%81%D0%BA%D0%B0%D1%87%D0%B8%D0%B2%D0%B0%D0%BD%D0%B8%D0%B9&amp;color=0f9d6b" alt="скачиваний" height="20"></a> <a href="LICENSE"><img src="https://img.shields.io/static/v1?label=%D0%BB%D0%B8%D1%86%D0%B5%D0%BD%D0%B7%D0%B8%D1%8F&amp;message=MIT&amp;color=0f9d6b" alt="лицензия" height="20"></a>

<sub><a href="README.md">English</a> · <b>Русский</b> · <a href="README.uk.md">Українська</a> · <a href="README.pl.md">Polski</a> · <a href="README.de.md">Deutsch</a> · <a href="README.fr.md">Français</a> · <a href="README.es.md">Español</a> · <a href="README.pt.md">Português</a> · <a href="README.it.md">Italiano</a> · <a href="README.tr.md">Türkçe</a> · <a href="README.ja.md">日本語</a> · <a href="README.zh-CN.md">简体中文</a></sub>

</div>

<a id="download"></a>

## Скачать 4.0.0

Берите первый файл в своей строке. На Windows и Mac больше ничего ставить не нужно. При первом подключении программа сама докачает ещё одну часть, около 20 МБ, с GitHub или из копии на SourceForge.

<details>
<summary>Windows или macOS предупреждает о файле? Как его проверить и открыть</summary>

Сборки 4.0.0 для Mac и Windows выпущены без подписи издателя, поэтому система о них предупреждает. Сначала убедитесь, что файл не подменили: его SHA-256, «отпечаток» из 64 символов, должен совпасть со строкой этого файла в [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS). **Не открывайте файл**, если суммы нет, она отличается или взята с незнакомого сайта. Совпадение суммы не подтверждает издателя.

Вместо `FILE` впишите имя файла:

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`<br>
Linux · `sha256sum 'FILE'`

[Что делать, если система предупредила, по шагам](docs/download-warnings.md). Какой у вас Mac? Чип или процессор указан в меню Apple, пункт **Об этом Mac**. Обновляете программу? Сначала [сохраните копию данных](docs/storage.md#move-to-another-computer): закройте программу и сами скопируйте всю папку данных. Во встроенную копию не входят ссылки на VPN, свои серверы и сохранённые прокси.

</details>

| Система | Скачать |
| --- | --- |
| **Windows** (x64, почти любой компьютер) | [Установщик](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe) · [ZIP без установки](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-portable.zip) |
| **Mac**, чип Apple (M1 и новее) | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.zip) |
| **Mac**, процессор Intel | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.zip) |
| **Linux** | [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage) · [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-arm64.AppImage) |
| **Android** 10 и новее (ARM64, большинство телефонов) | [Workbench VPN (APK)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk) · [SHA-256](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk.sha256) |
| **iPhone** | [Три способа подключить, наше приложение не нужно](docs/start/phone-iphone.ru.md) |
| Любая система с Python 3.11+ | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy_workbench-4.0.0-py3-none-any.whl) · [Установка](docs/manual.ru.md#install) |

[Все файлы](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v4.0.0) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) · [Исходный код](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-v4.0.0.tar.gz)

У кого-то не открывается GitHub? [Передайте программу без интернета](docs/start/without-internet.ru.md).

<p align="center"><a href="docs/start/connect.ru.md"><img src="docs/assets/screenshots/open/connected.ru.webp" alt="Страница «Интернет»: подключено, видны страна и большая круглая кнопка" width="76%"></a> <a href="docs/start/phone-android.ru.md"><img src="docs/assets/screenshots/open/android-on.ru.webp" alt="Workbench VPN на телефоне: «Подключено», страна и скорость" width="21%"></a></p>

<table>
<tr>

<td width="50%" valign="top">

### Открыть заблокированные сайты

Бесплатный VPN для компьютера и телефона.

**1.** Откройте программу и выберите **Интернет**.

**2.** Нажмите **Подключить**. Программа один раз спросит, можно ли брать бесплатные серверы других людей.

**3.** Дождитесь надписи **Вы подключены** или **Включено, без сервера** и открывайте сайт.

**[Как подключиться, по шагам →](docs/start/connect.ru.md)**

</td>

<td width="50%" valign="top">

### Найти рабочие прокси

Бесплатные адреса для проверок, скриптов и программ.

**1.** Выберите **Проверка** и впишите сайт, который вам можно проверять, или оставьте поле пустым.

**2.** Нажмите **Найти**. Останутся только прокси, через которые он правда открывается.

**3.** Нажмите **Скопировать** или дайте своей программе один адрес, который меняет прокси сам.

**[Как найти прокси, по шагам →](docs/start/find-free-proxies.ru.md)**

</td>

</tr>
</table>

## Бесплатно или со своим прокси или сервером

Сама программа бесплатна всегда. Начните с одной кнопки. Хотите один постоянный адрес? Возьмите прокси, который вы купили. Купили VPN? Тогда пользуйтесь его приложением.

|  | Бесплатные серверы других людей | Ваш прокси | Ваш сервер, для опытных |
| --- | --- | --- | --- |
| **Цена** | Бесплатно | Сколько просит продавец | Аренда небольшого сервера, платите хостингу |
| **Скорость** | Каждый раз разная. Программа берёт самый быстрый из найденных | Обычно ровная, зависит от продавца | Ровная, сервер ни с кем не делите |
| **Кто видит, какие сайты вы открываете** | Незнакомый человек, который держит сервер. С бесплатным прокси или без сервера ещё и ваш интернет-провайдер | Продавец и ваш интернет-провайдер | Хостинг может видеть адреса и знает, кто платит |
| **Для чего подходит** | Сайты, новости и видео. Не для паролей и банка | На каждый день, один постоянный адрес, нужная страна | На каждый день, почта и работа, доступ для семьи |
| **С чего начать** | [Нажать одну кнопку](docs/start/connect.ru.md) | [Вставить строку от продавца](docs/start/own-proxy.ru.md) | [Программа настроит его сама](docs/start/own-server.ru.md) |

## Всё, что умеет программа

| Что умеет | На компьютере | На телефоне Android |
| --- | --- | --- |
| Открыть заблокированные сайты одной кнопкой | ✓ | ✓ |
| Выбрать страну | ✓ | ✓ |
| Подключиться через свой прокси | ✓ | ✓ |
| Оставить банк вне VPN | ✓ | ✓ |
| Узнать, почему не открывается сайт | ✓ | ✓ |
| Найти способ, который принимают нейросети | ✓ |  |
| Вернуть Telegram без сервера | ✓ |  |
| Держать запас серверов для сетей, где открываются только разрешённые сайты | ✓ | ✓ |
| Найти бесплатные прокси и проверить их на ваших сайтах | ✓ |  |
| Один адрес для программ, за которым меняются прокси | ✓ |  |
| Передать программу без интернета | ✓ | ✓ |
| Подключиться снова после перезагрузки | ✓ | ✓ |
| Обновляться без вас | ✓ | ✓ |
| API, MCP, n8n и Docker | ✓ |  |

Программа вам помогла? Поставьте ей звезду, так её найдут и другие. Кнопка открывает главную страницу проекта, звезда там вверху. Все видят, кто её поставил.

<a href="https://github.com/DavidVoitenko/proxy-workbench"><img src="docs/assets/readme/star.svg" alt="Star" height="44"></a>

Нет аккаунта GitHub? Отправьте кому-нибудь [ссылку на сайт](https://davidvoitenko.github.io/proxy-workbench/).

### VPN на компьютере

- **[Одна кнопка](docs/start/connect.ru.md).** Программа сама ищет способ: без сервера, через бесплатные серверы или через проверенные бесплатные прокси.
- **[Страна](docs/start/connect.ru.md).** Самая быстрая или любая из списка.
- **[Свой прокси](docs/start/own-proxy.ru.md).** Вставьте строку от продавца и нажмите **Проверить и подключить**.
- **[Сервер перестал отвечать](docs/start/connect.ru.md)?** Программа перейдёт на следующий рабочий. Если вы разрешили бесплатные серверы, это может быть один из них.
- **[Весь компьютер или браузер](docs/start/whole-computer.ru.md).** Один переключатель берёт с собой все программы. Без него через VPN идут браузер и большинство программ.
- **[Какие сайты](docs/start/whole-computer.ru.md).** Все, только из вашего списка или все, кроме них, например кроме банка.
- **[Сайты, которые должны открываться](docs/start/connect.ru.md).** Назовите до восьми, и программа подключится только тем способом, который открывает их все.
- **[Всегда скрывать мой адрес](docs/start/connect.ru.md).** Программа пропустит способы без сервера. Если **Весь компьютер** выключен, звонки в браузере и некоторые программы могут идти мимо VPN.
- **[Не выходить в сеть без VPN](docs/start/whole-computer.ru.md).** Сначала выключено. Если связь оборвалась, сайты в браузере ждут её возвращения. Для всех программ включите ещё и **Весь компьютер**.
- **[Подключение после перезагрузки](docs/start/connect.ru.md)** вернётся само, если отметить **Подключаться при включении компьютера**. Если включён **Весь компьютер**, нажмите **Подключить** сами: система каждый раз спрашивает разрешение.
- **[Меню у часов](docs/start/connect.ru.md)** на Mac. В Windows сначала включите **Расширенный режим**, затем **Как это работает → Фоновый слой → Показывать значок в трее** и нажмите **Применить**.
- **[Сайт без сервера](docs/start/site-does-not-open.ru.md).** Программа отправляет имя сайта по частям, и некоторые блокировки его не замечают.
- **[Telegram](docs/start/telegram.ru.md).** Переписка возвращается без сервера и без новых учётных записей.
- **[Защищённый DNS](docs/manual.ru.md#open).** Программа узнаёт адреса сайтов по защищённому каналу. Если там не отвечают, она спросит вашу сеть, как раньше.
- **[Другой адрес](docs/manual.ru.md#open).** Возьмите другой сервер или получите новый адрес для своего модема, мобильного прокси или облачного сервера.
- **[Почему сайт не открывается](docs/start/site-does-not-open.ru.md).** Впишите адрес и получите причину простыми словами и кнопку, которая может помочь.

### Android

- **[Та же кнопка на телефоне](docs/start/phone-android.ru.md).** Наше приложение, без компьютера и без регистрации.
- **[Страны](docs/start/phone-android.ru.md).** Самая быстрая или на ваш выбор.
- **[Какие приложения через VPN](docs/start/phone-android.ru.md).** Банк и другие можно оставить снаружи.
- **[Свой прокси](docs/start/phone-android.ru.md).** Вставьте строку от продавца или отсканируйте код.
- **[Сайт не открывается?](docs/start/phone-android.ru.md)** Телефон сам найдёт причину.
- **[Поделиться с близким](docs/start/without-internet.ru.md).** Приложение передаётся с телефона на телефон даже без интернета.

Приложение для Android проверено в эмуляторе на Android 10 и 14 и подключилось на одном настоящем телефоне. В сетях с настоящими блокировками его ещё никто не проверял.

<p><img src="docs/assets/screenshots/open/android-on.ru.webp" alt="Workbench VPN на телефоне: «Подключено», страна и скорость" width="30%"> <img src="docs/assets/screenshots/open/android-countries.ru.webp" alt="Workbench VPN: страница «Страны», полоски показывают, как быстро отвечает каждая" width="30%"> <img src="docs/assets/screenshots/open/android-own-proxy.ru.webp" alt="Workbench VPN: страница «Свой прокси» с кнопкой «Проверить и подключить»" width="30%"></p>

### iPhone, три способа

- **[Если своего ничего нет](docs/start/phone-iphone.ru.md).** Компьютер найдёт бесплатные серверы и даст телефону список, который обновляется сам.
- **[Совсем без приложений](docs/start/phone-iphone.ru.md).** iPhone выходит в интернет через ваш компьютер по тому же Wi-Fi.
- **[Со своим прокси](docs/start/phone-iphone.ru.md).** После одного кода с компьютера телефон работает без него.

Эти способы проверены без настоящего iPhone.

### Нейросети

- **[Настоящая проверка](docs/start/ai-services.ru.md).** ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney и Mistral: пускает ли каждый сервис ваш адрес и страну.
- **[Найти способ и подключиться](docs/start/ai-services.ru.md).** Отметьте нужные сервисы, и программа поищет адрес, который примут все.

### Сети, где открываются только разрешённые сайты

- **[Проверка](docs/start/allowed-sites-only.ru.md).** Узнайте, такая ли у вас сеть. Пока программа знает разрешённые сайты трёх стран. Как проверить вручную, сказано в инструкции.
- **[Запас](docs/start/allowed-sites-only.ru.md).** Пока сеть открыта, программа хранит до 200 живых серверов на день, когда скачать уже ничего нельзя.

Выход из такой сети не может обещать никто. Всё зависит от оператора и региона и меняется каждый день.

### Для других людей

- **[Передать программу без интернета](docs/start/without-internet.ru.md).** На флешке, по Wi-Fi или кодами на экране.
- **[Под паролем](docs/start/without-internet.ru.md).** Рабочие серверы можно передать вместе с программой в одном защищённом файле.
- **[Подключить телефон](docs/start/phone-iphone.ru.md)** по QR-коду.

### Прокси

- **[Бесплатные списки](docs/start/find-free-proxies.ru.md).** Сразу включены 112 открытых списков, можно добавить свои.
- **[Свои прокси в любом виде](docs/start/own-proxy.ru.md).** Вставьте строку, таблицу, сообщение продавца или ссылку.
- **[VPN через бесплатные прокси](docs/start/free-proxies-vpn.ru.md).** Программа подключается, только если ваши сайты открываются через прокси.
- **[Проверка на ваших сайтах](docs/start/check-my-list.ru.md).** Настоящие запросы, сколько нужно раз, с ответом, которого вы ждёте.
- **[Страна, скорость и время ответа](docs/speed-test.md)** каждого прокси.
- **[Анонимность](docs/manual.ru.md#check).** Видно, передаёт ли прокси сайту ваш настоящий адрес.
- **[Поддельные сертификаты](docs/start/free-proxies-vpn.ru.md).** Прокси, пойманный на подмене сертификата проверенного сайта, отбрасывается.
- **[Причины](docs/manual.ru.md#check).** Каждый сбой объяснён: нет ответа, неверный пароль, отказ сайта и другие.
- **[История](docs/manual.ru.md#check).** Прошлые проверки сохраняются, и видно, какие прокси живут долго.
- **[Расписание](docs/schedule-cli.md).** Программа повторяет проверку в заданное время, в том числе на домашнем сервере.
- **[Платные прокси](docs/provider-adapters.md).** Загрузите список от провайдера и сравните провайдеров на своих сайтах.
- **[Бережно к домашнему роутеру](docs/start/find-free-proxies.ru.md).** Если роутер отклоняет новые подключения, поиск замедляется и пробует ещё раз.

<a href="docs/start/find-free-proxies.ru.md"><img src="docs/assets/screenshots/open/quick-start-found.ru.webp" alt="Программа нашла рабочие прокси, видна кнопка «Скопировать»" width="100%"></a>

### Один адрес для ваших программ

- **[Один адрес](docs/start/one-address.ru.md)** `127.0.0.1:8899` с логином и паролем принимает HTTP и SOCKS5 и сам ставит рабочий прокси на каждое подключение.
- **[Смена без вас](docs/exit-rotation.ru.md)**, когда связь оборвалась или прошло несколько минут, если её включить. Когда отказал сайт с https://, нажмите **Сменить сейчас** или попросите об этом из скрипта.
- **[Свои и платные прокси](docs/exit-rotation.ru.md)** тоже участвуют, для платных есть предел на день.
- **[Мобильные прокси](docs/exit-rotation.ru.md).** Программа вызывает ссылку провайдера и ждёт новый адрес.
- **[Один и тот же адрес](docs/manual.ru.md#gateway).** Имя сеанса в логине держит за вами один прокси столько, сколько вы зададите.
- **[Группы](docs/group-ports.md).** Один порт для одной страны, другой порт для другой задачи.
- **[Домашняя сеть](docs/manual.ru.md#gateway).** Другие устройства подключаются к адресу по паролю.

### Экспорт

- **[Файлы](docs/manual.ru.md#export).** TXT, CSV, JSON, список для proxychains, файл PAC или свой шаблон строки.
- **[Антидетект-браузеры](docs/antidetect.ru.md).** AdsPower, Dolphin Anty, GoLogin, Multilogin, Octo Browser, Undetectable, Incogniton, MoreLogin и Kameleo.
- **[Clash и sing-box](docs/manual.ru.md#export).** Готовые профили для этих программ.
- **[Свой диапазон IPv6](docs/ipv6-prefix.ru.md).** Один арендованный сервер становится прокси с новым адресом на каждое подключение.

### Автоматизация

- **[API](docs/api.md).** Запуск проверок и чтение результатов по локальному HTTP.
- **[MCP](docs/mcp-status.md).** Локальный сервер для ИИ-агентов. Он только читает, пока вы не разрешите большее.
- **[n8n](docs/n8n.md).** Узлы сообщества `n8n-nodes-proxy-workbench`.
- **[Docker](docs/docker.md).** Проверки, API и шлюз на сервере или NAS.
- **[GitHub Action](docs/github-action.ru.md).** Проверяет в репозитории список прокси или ваш прокси-сервер и делает значок с настоящими числами.
- **[Расширение для браузера](docs/browser-extension.md)** для Chrome и Firefox. Есть готовые файлы и для [Home Assistant](docs/home-assistant.ru.md), [Grafana](docs/group-metrics.md) и [Crawlee](docs/crawlee.md).
- **[Командная строка](docs/guide.ru.md).** Почти всё работает и в терминале: `proxy-workbench --help` с пакетом Python, `proxy-workbench-cli --help` после установщика Windows.

### Удобство и конфиденциальность

- **12 языков,** тёмная и светлая тема.
- **[Программа обновляется сама](docs/auto-update.ru.md)** с GitHub и сначала проверяет файл. На Mac последний шаг за вами, а Android может попросить подтверждения. Это можно выключить.
- **Без учётной записи** и без сбора статистики.
- **[Ссылки и результаты остаются на вашем компьютере](docs/privacy.ru.md),** в одной папке вместе с настройками.
- **[Переезд на другой компьютер](docs/start/new-computer.ru.md).** Закройте программу и сами скопируйте всю папку данных. Во встроенную копию не входят ссылки на VPN, свои серверы и сохранённые прокси.

### Для опытных

- **[Подключить свой сервер](docs/start/i-have-a-key.ru.md).** Ссылки и подписки: VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC, AnyTLS, WireGuard и AmneziaWG.
- **[Новый сервер за один заход](docs/start/own-server.ru.md).** Арендуйте сервер с Debian или Ubuntu. Программа покажет все изменения и настроит его.
- **[Поделиться своим интернетом](docs/start/help-relatives.ru.md).** Близкий человек выходит в сеть через ваш компьютер, предел на день задаёте вы.
- **[Свой сервер входа](docs/start/own-entry-server.ru.md).** Семь шагов, и адрес проверяется раньше, чем вы заплатите за остальное.
- **[Tor](docs/start/connect.ru.md).** Нужен Tor Browser на компьютере. Есть мосты для сетей, где Tor закрыт.
- **[Cloudflare WARP](docs/start/connect.ru.md).** Программа получит для вас бесплатную ссылку, когда вы примете условия Cloudflare.
- **[Psiphon](docs/manual.ru.md#open).** Работает с консольным клиентом Psiphon и файлом его настроек, их нужно принести самому.
- **[Когда не проходит ничего другое](docs/manual.ru.md#open).** Туннель через DNS или сервер для звонков (TURN).
- **[Помочь незнакомым людям попасть в Tor](docs/manual.ru.md#open).** Ваш компьютер передаёт чужой зашифрованный трафик в выбранные вами часы.
- **[Рассказать, что работает у вашего оператора](docs/manual.ru.md#open).** Текст без личных данных, и вы читаете его до отправки.

Чтобы начать, ничего из этого не нужно. Сначала попробуйте одну кнопку.

<a id="where-it-works"></a>

## Где работает

Таблицы пока нет. Она появится, когда об одном и том же виде сети в одной стране напишут хотя бы пять человек.

**[Рассказать, работает ли в вашей сети](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml)**: четыре ответа на выбор, две минуты. Всё, что вы пишете на GitHub, видно всем вместе с вашим именем там. Если это может вам навредить, не пишите: в программе всё работает и без этого.

## Инструкции по желаниям

Не знаете, с чего начать? [Четыре вопроса приведут на нужную страницу](docs/start/choose.ru.md).

- **Открыть сайты:** [на этом компьютере](docs/start/connect.ru.md) · [на Android](docs/start/phone-android.ru.md) · [на iPhone](docs/start/phone-iphone.ru.md) · [через свой прокси](docs/start/own-proxy.ru.md) · [нейросети](docs/start/ai-services.ru.md) · [Telegram](docs/start/telegram.ru.md) · [для всего компьютера](docs/start/whole-computer.ru.md)
- **Прокси:** [найти бесплатные](docs/start/find-free-proxies.ru.md) · [подключиться через них](docs/start/free-proxies-vpn.ru.md) · [проверить список](docs/start/check-my-list.ru.md) · [один адрес для программы](docs/start/one-address.ru.md) · [скрипты, ИИ-агенты, n8n](docs/start/api-mcp-n8n.ru.md)
- **Передать программу другому:** [без интернета](docs/start/without-internet.ru.md)
- **Не получается:** [программа не работает](docs/start/it-does-not-work.ru.md) · [сайт не открывается](docs/start/site-does-not-open.ru.md) · [открываются только некоторые сайты](docs/start/allowed-sites-only.ru.md) · [переехать на новый компьютер](docs/start/new-computer.ru.md) · [удалить программу](docs/start/remove-the-app.ru.md)
- **Для опытных:** [свой сервер](docs/start/i-have-a-key.ru.md) · [новый сервер](docs/start/own-server.ru.md) · [свой сервер входа](docs/start/own-entry-server.ru.md) · [поделиться интернетом](docs/start/help-relatives.ru.md)

[Руководство](docs/manual.ru.md) · [Все документы](https://davidvoitenko.github.io/proxy-workbench/guides.ru.html) · [Сайт](https://davidvoitenko.github.io/proxy-workbench/)

## Что важно знать заранее

- Ни один способ не работает во всех сетях. Программа пробует несколько, и бывает, что не помогает ни один.
- Своих серверов у проекта нет, и он ничего не продаёт. Бесплатные серверы и прокси принадлежат незнакомым людям: не вводите через них пароли и не открывайте банк.
- VPN скрывает ваш адрес от сайтов, но не от владельца сервера.
- Успешная проверка говорит об этом сайте и этой минуте.
- Законы о VPN и блокировках в разных странах разные. Узнайте, что действует у вас.
- Приложение для Android проверено в эмуляторе на Android 10 и 14 и подключилось на одном настоящем телефоне. В сетях с настоящими блокировками его ещё никто не проверял.
- VPN на компьютере проверен на настоящем ядре, настоящем сервере с Ubuntu и в настоящей сети Tor, но тоже не в сети с настоящими блокировками. [Что проверено](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

## Конфиденциальность

Нет учётной записи, сбора статистики и автоматических отчётов о сбоях. Ссылки и результаты остаются на вашем компьютере.<br>
Сайты, серверы и прокси, к которым вы подключаетесь, видят ваши запросы. [Что и где хранится](docs/privacy.ru.md)

## Разработчикам

Python 3.11 и новее, локальный веб-интерфейс и отдельное приложение для Android. [Как устроен и проверяется код](CONTRIBUTING.ru.md) · [API](docs/api.md) · [MCP](docs/mcp-status.md) · [Планы](docs/next.md#ru) · [История версий](CHANGELOG.md)

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

<a id="help"></a>

## Помочь за 5 минут

Всё, что вы пишете на GitHub, видно всем вместе с вашим именем там. Если это может вам навредить, не пишите: в программе всё работает и без этого.

- **1 минута.** [Проголосуйте за то, что делать дальше](https://github.com/DavidVoitenko/proxy-workbench/discussions/categories/ideas?discussions_q=category%3AIdeas+sort%3Atop): нажмите стрелку рядом с идеей.
- **2 минуты.** [Расскажите, работает ли в вашей сети](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml): страна, вид сети и что помогло.
- **5 минут.** [Исправьте неудачную фразу](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=translation.yml) на своём языке.
- **5 минут.** [Пришлите список](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=list.yml) бесплатных прокси или серверов, который нашли или ведёте сами.
- **Без аккаунта GitHub.** Отправьте [ссылку на сайт](https://davidvoitenko.github.io/proxy-workbench/) тому, кому это нужно. Для голоса и ответа на GitHub нужен аккаунт, для программы нет.

**Час и больше.** Возьмите задачу с меткой [good first issue](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue): в каждой названы файлы, шаги и способ проверить результат. С чего начать, написано в [CONTRIBUTING.ru.md](CONTRIBUTING.ru.md). Вопросы и разговоры: [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions), на любом языке.

Спасибо всем, кто помогает:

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

## Лицензия

[MIT](LICENSE). У приложения для Android своя лицензия, [GPL-3.0](native/android-vpn/LICENSE).
