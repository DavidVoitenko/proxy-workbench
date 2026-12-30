# Proxy Workbench: страница для прессы

Факты, проверенные числа, картинки, лицензии и контакты для журналистов, блогеров, авторов обзоров и редакторов каталогов.

## Описание в одну строку

Proxy Workbench: бесплатная программа с открытым кодом, которая сама находит в открытых списках бесплатные серверы VPN и прокси, проверяет их с вашего устройства и оставляет рабочие.

## Описание в три строки

Люди выкладывают в открытые списки бесплатные серверы и прокси, но большая часть из них не отвечает. Proxy Workbench проверяет их прямо с вашего компьютера или телефона и оставляет те, что работают сейчас.
Кому нужен закрытый сайт, нажимает одну кнопку и получает VPN. Кому нужны прокси для программы, вписывает сайт и копирует те, что его открывают. Свои серверы и прокси тоже подходят.
Работает на Windows, macOS, Linux и Android, iPhone подключается без компьютера через бесплатное приложение sing-box. Регистрации и сбора статистики нет, код открыт.

## Основные факты

| Поле | Значение |
| --- | --- |
| Название | Proxy Workbench (компьютер) и Workbench VPN (Android) |
| Репозиторий | [github.com/DavidVoitenko/proxy-workbench](https://github.com/DavidVoitenko/proxy-workbench) |
| Сайт и инструкции | [proxyworkbench.com](https://proxyworkbench.com/index.ru.html) |
| Демо в браузере (без установки, примерные данные) | [proxyworkbench.com/try.ru.html](https://proxyworkbench.com/try.ru.html) |
| Платформы | Windows x64, macOS (Apple Silicon и Intel), Linux (x86_64 и ARM64), Android 10+ (ARM64, ARMv7, x86_64, Android TV и Google TV), Docker, Python 3.11+ |
| iPhone | Без компьютера: [наш профиль](https://proxyworkbench.com/iphone.ru.html) в бесплатном sing-box или встроенный VPN. Своего приложения в App Store нет |
| Бот в Telegram | [@ProxyWorkbenchBot](https://t.me/ProxyWorkbenchBot): по шагам настраивает VPN на iPhone, Android и компьютере, даёт прокси для Telegram |
| Канал в Telegram | [@ProxyWorkbench](https://t.me/ProxyWorkbench): новые версии и новости |
| Видео | [YouTube](https://www.youtube.com/@ProxyWorkbench) · [TikTok](https://www.tiktok.com/@proxyworkbench) · [Instagram](https://www.instagram.com/proxyworkbench/) |
| Устройство | Компьютер: Python, локальный веб-интерфейс, SQLite, ядро Mihomo. Android: Java и движок Go/Mihomo |
| Учётная запись и статистика | Нет аккаунта, нет аналитики использования, нет отчётов о сбоях ([Конфиденциальность](privacy.ru.md)) |
| Свои серверы | Нет. Приложение бесплатное, не держит своих серверов и не продаёт ключи |
| Первый коммит | 24 сентября 2026 года |
| Языки | 24 на компьютере, на Android, на сайте и в расширении для браузера |
| Текущая версия | 4.6.1 (подробности в [CHANGELOG.md](https://github.com/DavidVoitenko/proxy-workbench/blob/main/CHANGELOG.md)) |

### Важные ограничения, о которых стоит сказать прямо

- Бесплатные серверы и прокси принадлежат незнакомым людям. Владелец видит, какие сайты вы открываете, и может читать незащищённые страницы. Не вводите через них пароли и не открывайте банк.
- Установщики для Windows и macOS пока не имеют подписи издателя. Перед запуском пользователи сверяют SHA-256 с файлом `SHA256SUMS` на странице релизов GitHub. APK для Android подписан ключом проекта.
- Проверка в GitHub Actions отсеивает мёртвые адреса, но доступность зависит от вашей сети и меняется каждый час. Приложение всё равно проверяет каждый сервер локально перед подключением.

## Проверенные числа

Всегда указывайте дату и поясняйте, что публичные серверы меняются каждый час.

### Каталог и автотесты

| Показатель | Число | Источник |
| --- | --- | --- |
| Включённых открытых списков прокси | 113 (всего в каталоге 163) | `proxy_workbench/source-catalog.json` |
| Открытых списков VPN-серверов | 23 общих списка и 45 файлов по странам | `proxy_workbench/unblock/public_sources.json` |
| Автоматические тесты | более 22 000 на Windows, macOS и Linux | GitHub Actions `ci.yml` |

### Робот в GitHub Actions каждые три часа (23 декабря 2026 года)

Сценарий `.github/workflows/fresh-servers.yml` запускается на `ubuntu-latest` примерно каждые 3 часа (дважды в час он смотрит, не старше ли список 2 часов 45 минут) и записывает `fresh.txt`, `proxies.txt` и `fresh.json` в отдельную ветку `servers` из одного коммита.

| Запуск (UTC) | Опрошено | Открыли страницу | Реальная страна (без WARP) | Опубликовано | Стран |
| --- | --- | --- | --- | --- | --- |
| VPN-серверы, 12:26:27 UTC | 8 193 | 5 462 (66,7%) | 5 345 (65,2%) | 1 282 | 56 |
| VPN-серверы, 13:15:03 UTC | 8 230 | 5 446 (66,2%) | 5 318 (64,6%) | 1 308 | 54 |
| HTTP/SOCKS5 прокси, 13:22:29 UTC | 10 000 | 186 (1,86%, HTTPS дважды) | 153 (1,53%) | 149 (109 HTTP, 40 SOCKS5) | 47 |

- **Смена серверов за 49 минут (12:26 - 13:15 UTC):** 819 серверов остались в обоих снимках, 463 выпали, 489 добавились. Выпали `KZ` (1) и `TH` (1); `BG` изменилась с 28 до 38, `IN` с 13 до 23, `TR` с 36 до 29.
- **Протоколы (13:15 UTC):** Shadowsocks (`ss`) 499, VLESS 424, VMess 234, Hysteria 2 87, Trojan 64.
- **Баланс стран:** 18 стран упёрлись в предел 40 серверов на страну; редкие страны сохранили все рабочие серверы (`IS` 2, `LV` 2, `LU` 3, `AE` 3).
- **Топ стран у прокси (13:22 UTC):** ID 18, US 17, JP 8, BD 7, MX 7, CN 6, SG 6, VE 6, IN 5, PH 5.

### Более ранний замер с одного подключения (22 декабря 2026 года)

- Из 129 открытых списков (639 767 разных адресов) случайная выборка из 20 122 адресов дала 83 рабочих HTTPS-прокси (0,4%) и 651 адрес с недоверенным сертификатом.
- Пересечение списков: адреса из 12 и более списков сработали в 63 случаях из 4 746; адреса только из одного списка сработали в 3 случаях из 3 849.
- Влияние темпа: без ограничения скорости соединений домашний роутер терял живые прокси (нашлись 89 из 191 против 187 из 191 с ограничением).
- Заявленная и реальная страна у VPN-списков: из 16 списков по странам 180 из 445 серверов открыли страницу, 114 из 445 оказались в заявленной стране. В списке с проверкой выхода (`Au1rxx/free-vpn-subscriptions`) страницу открыли 287 из 392, страна совпала у 286 из 392.

## Картинки для публикаций

Подписывайте скриншоты с пометкой «примерные данные».

| Превью | Файл | Описание |
| --- | --- | --- |
| <img src="assets/icon.png" alt="Иконка Proxy Workbench" width="72"> | [PNG 256×256](assets/icon.png) | Иконка приложения |
| <img src="assets/social-preview.png" alt="Карточка для соцсетей" width="140"> | [PNG 1280×640](assets/social-preview.png) | Карточка для соцсетей |
| <img src="assets/screenshots/open/connected.ru.webp" alt="Компьютер, подключено" width="140"> | [WebP](assets/screenshots/open/connected.ru.webp) · [EN](assets/screenshots/open/connected.webp) | Компьютер, подключено (примерные данные) |
| <img src="assets/screenshots/open/android-on.ru.webp" alt="Android, подключено" width="72"> | [WebP](assets/screenshots/open/android-on.ru.webp) · [EN](assets/screenshots/open/android-on.webp) | Android, подключено (примерные данные) |
| <img src="assets/screenshots/open/android-countries.ru.webp" alt="Android, список стран" width="72"> | [WebP](assets/screenshots/open/android-countries.ru.webp) · [EN](assets/screenshots/open/android-countries.webp) | Android, список стран (примерные данные) |
| <img src="assets/screenshots/open/quick-start-found.ru.webp" alt="Найденные рабочие прокси" width="140"> | [WebP](assets/screenshots/open/quick-start-found.ru.webp) · [EN](assets/screenshots/open/quick-start-found.webp) | Найденные рабочие прокси (примерные данные) |
| <img src="assets/screenshots/open/gateway.ru.webp" alt="Локальный шлюз" width="140"> | [WebP](assets/screenshots/open/gateway.ru.webp) · [EN](assets/screenshots/open/gateway.webp) | Локальный шлюз со сменой прокси (примерные данные) |

## Лицензия

- Программа для компьютера и расширение для браузера: [AGPL-3.0](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE). Версии до 4.0.0 включительно остаются под MIT: [COPYRIGHT.md](https://github.com/DavidVoitenko/proxy-workbench/blob/main/COPYRIGHT.md#ru)
- Приложение для Android целиком (с движком Mihomo внутри): [GPL-3.0](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE)
- Сторонние компоненты и их лицензии: [THIRD_PARTY_NOTICES.md](https://github.com/DavidVoitenko/proxy-workbench/blob/main/THIRD_PARTY_NOTICES.md)

## Контакты

По вопросам прессы и партнёрства пишите автору проекта в Telegram: [@david1799](https://t.me/david1799). Всё остальное идёт через GitHub, там сообщения видны всем рядом с вашим именем на GitHub:

- **Общие вопросы:** [GitHub Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions)
- **Ошибки и предложения:** [GitHub Issues](https://github.com/DavidVoitenko/proxy-workbench/issues)
- **Уязвимости безопасности (закрыто):** [GitHub Security Advisories](https://github.com/DavidVoitenko/proxy-workbench/security/advisories/new)
- **Рассказать, где работает у вас (4 выбора, автоматический подсчёт):** [Форма отчёта о сети](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml)
- **Подробные заметки по сетям:** [GitHub Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions)
- **Новые версии и новости:** [канал в Telegram @ProxyWorkbench](https://t.me/ProxyWorkbench)
- **Настройка по шагам:** [бот в Telegram @ProxyWorkbenchBot](https://t.me/ProxyWorkbenchBot)
- **Видео:** [YouTube](https://www.youtube.com/@ProxyWorkbench) · [TikTok](https://www.tiktok.com/@proxyworkbench) · [Instagram](https://www.instagram.com/proxyworkbench/)

## Напишите о нас

Пять конкретных тем с проверяемыми данными прямо в репозитории:

- **64,6% против 1,53% за один час:** почему бесплатные VPN-ссылки отвечали в сорок с лишним раз чаще, чем бесплатные HTTP и SOCKS5 прокси на одном и том же сервере GitHub Actions (`fresh-servers.yml`).
- **Смена списка за 49 минут:** как за неполный час выпали 463 сервера и появились 489 новых, и как ветка `servers` из одного коммита не раздувает историю репозитория.
- **Почему флаг в названии сервера ничего не гарантирует:** сравнение 16 списков по странам (114 из 445 совпали) со списком с проверкой выхода (286 из 392 совпали) и проверка реального выхода самим движком.
- **Как домашний роутер превращает живые прокси в мёртвые:** почему агрессивная параллельность снизила результат с 187 до 89 из 191 и как ограничение темпа это исправляет.
- **Честный интерфейс для чужих серверов:** предупреждение о рисках до согласия, блокировка незащищённого трафика на бесплатных серверах, правило «без паролей и банков» и приоритет собственного сервера.
