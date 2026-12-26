# Firefox 109 и новее

## Список изменений

- RU. Расширение сохраняет поддержку Firefox 109 и новее, включая 115 ESR. При обновлении остаются настройки и списки сайтов, а при сохранении правил сохраняется протокол шлюза.
- EN. The extension keeps support for Firefox 109 and later, including 115 ESR. Updates keep your settings and site lists, and saving rules preserves the gateway protocol.

## Список функций

- RU. Страна для сайта и вкладки в Firefox. В расширении выберите «Бесплатные» и откройте «Настройки» → «Страна для сайта». После подключения в режиме «Все сайты» откройте расширение в нужной вкладке и выберите «Страна для этой вкладки».
- EN. Site and tab countries in Firefox. In the extension, select Free checked and open Settings → Country by site. After connecting in All sites mode, open the extension in a tab and choose Country for this tab.

## Карта идей

Полностью закрытых идей нет. Совместимость с Firefox 115 ESR не выделена в отдельную идею.

- Частично `idea-162`. Правила стран для сайтов сохранены в расширении. Проверка VPN на компьютере выходит за рамки этой работы.
- Частично `idea-175`. В Firefox сохранены отдельные маршруты вкладок. В Chrome и Edge правило сайта действует во всех вкладках.
- Частично `idea-231`. Расширение объясняет отсутствие настроек WebRTC. Живая проверка ограничена локальными запросами и не проверяет внешний IP.

## Тексты

В `extensions/browser/shared/country-text.js` добавлены `extplus_rtc_limit_unavailable` и `extplus_rtc_full_unavailable` на русском и английском.

## Для сборки

Вне границ поручения остались `packaging/build_extension.py` и проверки в `tests/project/test_build_extension.py` и `tests/project/test_stores.py`. Для Firefox сборщику нужны Manifest V2, `browser_action` и строковая политика безопасности, включая удаление тестовых адресов в режиме магазина. Для Chromium остаётся V3. После согласования сборщика и тестов нужно пересобрать архивы сайта и магазинов.
