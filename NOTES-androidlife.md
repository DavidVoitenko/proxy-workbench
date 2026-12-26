# Android · androidlife

## Для списка изменений

- RU. Если VPN выключается сам, приложение подскажет, где проверить настройки батареи на вашем телефоне. На главный экран можно поставить ярлык запуска VPN.
- EN. If the VPN stops on its own, the app shows where to check your phone’s battery settings. You can add a shortcut to start the VPN from your home screen.

## Для списка функций

- RU. **Работа VPN в фоне**. В «Ещё → Включать автоматически → VPN выключается сам?» есть подсказки для вашего телефона, настройки батареи и уведомлений. В «Включать автоматически» можно добавить плитку, виджет и ярлык «Запустить».
- EN. **VPN in the background**. More → Turn on automatically → Does the VPN stop by itself? shows steps for your phone and opens battery and notification settings. The same Turn on automatically page offers the tile, widget and Start shortcut.

## Для руководства

**RU**. Закрытие окна обычно оставляет VPN включённым. Уведомление показывает состояние и позволяет отключиться. Если Android выгрузит приложение, оно попробует вернуть активное соединение с прежними настройками. Так же оно поступит после обновления и после перезагрузки телефона. После перезагрузки сначала разблокируйте телефон. Для частного пула нужно новое подтверждение. После принудительной остановки откройте приложение снова. Телефон может ограничить работу в фоне даже при снятой экономии заряда. Разрешение на работу в фоне может увеличить расход заряда. Чтобы вернуть ограничения, выберите прежний вариант в том же меню.

Если VPN нужен во всех сетях, в настройках Android рядом с Workbench VPN можно включить «Постоянная VPN». Пока соединение восстанавливается, трафик может идти напрямую. Чтобы это исключить, там же включите «Блокировать соединения без VPN». Тогда приложения вне VPN останутся без интернета. Обе настройки можно выключить там же.

Плитка и виджет включают и выключают VPN. Ярлык «Запустить» только включает его. Если соединение уже есть или нужно ваше решение, откроется приложение. Чтобы убрать ярлык, нажмите на него и удерживайте.

Не получилось? Спросите ИИ или напишите проекту.

**EN**. Closing the window normally leaves the VPN on. The notification shows its status and lets you disconnect. The app tries to restore an active connection with your saved settings if Android ends the process or updates the app. It also tries after the first unlock following a restart. A private pool needs fresh approval. After Force stop, open the app again. Your phone may still limit background activity even with battery optimization off. Allowing background use can increase battery use. To restore the limits, return to the same menu and select your previous setting.

For all networks, you can turn on Always-on VPN next to Workbench VPN in Android settings. Traffic may go outside the VPN during recovery. To prevent this, turn on Block connections without VPN there too. Apps you excluded from the VPN will lose internet access. You can turn both settings off in the same menu.

The tile and widget turn the VPN on and off. The Start shortcut only turns it on. If already connected or a choice is needed, it opens the app. Press and hold the shortcut to remove it.

Something does not work? Ask an AI or write to the project.

## Карта и тексты

- Полностью закрытых новых идей нет.
- Частично `idea-107`. Добавлена проверка возврата связи после 10 минут глубокого сна на эмуляторе Android. Нужны реальные телефоны и ночные проверки настольных ОС.
- Частично `mob-32`. Возврат открытого режима и системная «Постоянная VPN» уже были. На эмуляторе Android 16 проверены восстановление и запуск системой после перезагрузки. Остались испытания на телефонах производителей.
- `mob-10`, `mob-11`, `mob-33` уже реализованы в Widget, TunnelService и QuickTile. Ярлык использует правила виджета. `idea-15` остаётся открытой до ночных замеров расхода.
- Новые массивы Android в `res/values{,-ru}/life.xml` для перевода на остальные языки
  `life_android`, `life_samsung`, `life_xiaomi`, `life_huawei`, `life_oppo`, `life_vivo`, `life_oneplus`, `life_recovery`, `life_shortcut`.
  У производителя первый элемент называет оболочку, дальше идут шаги. У ярлыка три элемента задают заголовок, пояснение и сообщение об отказе.
- Уточнены строки RU и EN `auto_lead`, `auto_battery_hint`, `auto_silent`, `auto_silent_hint`, `health_msg_notif_off`, `health_msg_battery_ok`. Новых разрешений и сохранённых настроек нет.

## Источники и пределы проверки

- Android Developers [VPN](https://developer.android.com/develop/connectivity/vpn), [Doze](https://developer.android.com/training/monitoring-device-state/doze-standby), [остановка приложения](https://developer.android.com/develop/background-work/services/fgs/handle-user-stopping), [ярлыки](https://developer.android.com/develop/ui/views/launch/shortcuts/creating-shortcuts).
- DontKillMyApp [Samsung](https://dontkillmyapp.com/samsung), [Xiaomi](https://dontkillmyapp.com/xiaomi), [Huawei](https://dontkillmyapp.com/huawei), [OPPO](https://dontkillmyapp.com/oppo), [vivo](https://dontkillmyapp.com/vivo), [OnePlus](https://dontkillmyapp.com/oneplus). Названия меню зависят от версии оболочки.
- В `tests/device/life.py` отдельное приложение проверяет ответ по TCP через VPN на одноразовом эмуляторе. Адрес назначения зарезервирован для тестов. Только исходящее соединение ядра направляется на локальный ответчик. Проверяется связь после пробуждения. Непрерывная передача данных во время сна и расход батареи не измеряются.
