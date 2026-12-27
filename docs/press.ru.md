# Proxy Workbench для прессы

## В одну строку

Proxy Workbench помогает найти и проверить бесплатные VPN-серверы и прокси или подключиться через свой сервер. Код программы открыт.

## Как это устроено

На компьютере или Android выберите свой сервер или разрешите поиск по открытым спискам. Программа проверит соединение из вашей сети. На компьютере можно также найти прокси, через которые открывается нужный сайт.

[На iPhone](https://proxyworkbench.com/iphone.ru.html) компьютер не нужен. Своего приложения в App Store у Proxy Workbench нет. Установите бесплатный sing-box, добавьте наш профиль для одной или всех стран и включите VPN в sing-box. Приложение может сменить сервер, если он перестанет отвечать.

Другой вариант использует [встроенный VPN в iOS](https://proxyworkbench.com/iphone.ru.html#builtin). Профиль VPN Gate не подписан. Сервер выбирают и список обновляют вручную. При обрыве соединение может пойти мимо VPN.

## Основные факты

| Поле | Значение |
| --- | --- |
| Название | Proxy Workbench (компьютер) и Workbench VPN (Android) |
| Репозиторий | [github.com/DavidVoitenko/proxy-workbench](https://github.com/DavidVoitenko/proxy-workbench) |
| Сайт и инструкции | [proxyworkbench.com](https://proxyworkbench.com/index.ru.html) |
| Демо в браузере (без установки, примерные данные) | [proxyworkbench.com/try.ru.html](https://proxyworkbench.com/try.ru.html) |
| Платформы | Windows x64, macOS (Apple Silicon и Intel), Linux (x86_64 и ARM64), Android 10+ (ARM64, ARMv7, x86_64), Android TV и Google TV, Docker, Python 3.11+ |
| Браузеры | [Расширение](start/extension.ru.md) меняет прокси только в браузере. Для бесплатных прокси в Chrome, Edge и Firefox можно выбрать страну для сайта, а в Firefox ещё и для вкладки |
| Языки | 24 языка в программе для компьютера, приложении Android и расширении браузера |
| Конфиденциальность | Регистрация в проекте не нужна. Программа не отправляет проекту статистику использования или автоматические отчёты о сбоях. [Подробнее](privacy.ru.md) |
| Выпуски | [Последний выпуск](https://github.com/DavidVoitenko/proxy-workbench/releases/latest) · [Что изменилось](https://github.com/DavidVoitenko/proxy-workbench/blob/main/CHANGELOG.md) |

## Как читать результаты проверок

На [странице серверов](https://proxyworkbench.com/servers.ru.html) есть время проверки и число ответивших серверов по странам. Если приводите цифры, укажите время замера. Один и тот же сервер может отвечать в одной сети и быть недоступным в другой.

Бесплатными серверами и прокси из открытых списков управляют другие люди. Мы за эти серверы не отвечаем. Владельцы могут видеть адреса сайтов и читать или менять данные, переданные без шифрования. Для ввода паролей и банковских операций лучше выбрать соединение, которому вы доверяете.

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
- **Рассказать, где работает у вас:** [Форма отчёта о сети](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml)
- **Подробные заметки по сетям:** [GitHub Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions)
- **Видео:** [YouTube](https://www.youtube.com/@ProxyWorkbench) · [TikTok](https://www.tiktok.com/@proxyworkbench) · [Instagram](https://www.instagram.com/proxyworkbench/)

## Темы для обзора

- Как [выбрать профиль на iPhone](start/iphone-auto-switch.ru.md) и проверить, какую страну видят сайты.
- Как [сравнить задержку в игре](vpn/game-mode.ru.md) с VPN и без него и когда понадобится согласие на прямую проверку.
- Как [проверить одну страницу из разных стран](proxies/page-from-countries.ru.md) и сравнить результаты.
