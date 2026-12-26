# iosbrowser

## Список изменений

- RU. Для iPhone и iPad появился отдельный браузер Proxy Workbench. Сайты внутри него открываются через выбранный сервер, остальные приложения используют обычное подключение.
- EN. A separate Proxy Workbench browser is available for iPhone and iPad. It opens sites through your chosen server and leaves other apps on their usual connection.

## Список функций

- RU. Браузер для iOS 17 и новее. Выберите сервер на главном экране, откройте «Браузер» и введите адрес или запрос. Глобус задаёт страну для сайта, в меню есть личные вкладки, закладки, скачивание и фильтр рекламы. [Установка с компьютера](docs/phone/ios-browser.ru.md).
- EN. Browser for iOS 17 and later. Choose a server on the home screen and open Browser to enter an address or search. Use the globe for a site's country and the menu for private tabs, bookmarks, downloads and optional ad blocking. [Install from a computer](docs/phone/ios-browser.md).

## Карта

- Полностью закрытых идей нет.
- `vpn-v30` (В30) закрыта частично. Браузер обслуживает сайты внутри приложения. Системный VPN требует отдельных прав Apple.
- `mob-41` (41) закрыта частично. Есть цель для iPhone и iPad, Apple TV в неё не входит.

## Тексты

В 24 наборах iOS добавлены `browser_app`, `browser_title`, `browser_off`, `browser_address`, `browser_reload`, `browser_tabs`, `browser_new`, `browser_private`, `browser_bookmark`, `browser_bookmarks`, `browser_country`, `browser_default`, `browser_wait`, `browser_scope`, `browser_profile`, `browser_catalog`, `browser_license`.
Из Android добавлены `ads_title`, `update_download`, `subscription_ask`, `subscription_load`. Новых ключей веб-интерфейса нет.

## Сборка

`ios-unsigned-build` содержит `WorkbenchBrowser-unsigned.ipa`, `apps.json` и `SHA256SUMS.txt`. Ссылка AltStore станет доступна после публикации IPA и источника в выпуске проекта. CI их не публикует.
