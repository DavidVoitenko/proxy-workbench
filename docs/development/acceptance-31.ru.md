# Пакетная проверка 31 направления

18 декабря 2026 года. Срез на основе `a0d7dc34` с изменениями этой партии. В шести параллельных группах собраны 525 разных тестов. После исправлений 521 прошёл на Mac, ещё два из этой выборки прошли в изолированной Linux. Два теста требуют Windows. Всего выполнено **523 из 525**. Каждое направление прошло локальные проверки в доступной среде. Полные условия приёмки перечислены в [матрице требований](implementation.ru.md).

После HTTP-ответа подписки могла продолжаться запись квитанции. Сохранение состава теперь ждёт освобождения блокировки до 100 мс, затем возвращает ошибку занятости. Повторно запрос сам не отправляется. Для changedetection.io исправлена запись двух снимков в одну секунду. Одинаковый текст не дублируется, новое содержимое получает отдельную отметку времени. Оба пути перепроверены.

В графе «Пройдено» перечислены тесты, а в последней графе указано, что ещё требуется подтвердить. Ссылки открывают исходники проверок. Использовались временные данные, локальные сетевые службы и заменители внешних систем.

| Пункт | Проверенное действие | Пройдено | Осталось подтвердить |
| --- | --- | ---: | --- |
| Первый список, 7.2 | Обновление с резервной копией ([1](../../tests/test_updateflow212.py) · [2](../../tests/test_windowsupdate209.py) · [3](../../tests/test_macupdate212.py)) | 26/26 | Подписанный выпуск и нативное обновление на двух ОС |
| VPN, И3 | Задание экспорта для закрытого репозитория ([1](../../tests/test_publish211.py)) | 5/5 | Фактическая запись в GitHub Actions |
| Второй список, 31 | Согласие и приостановка по ответу об IP ([1](../../tests/test_exitscreen208.py)) | 7/7 | Точность данных внешних сервисов |
| VPN, В19 | Восстановление маршрута, защита от портала ([1](../../tests/test_linuxresume202.py) · [2](../../tests/test_vpsroute211.py) · [3](../../tests/test_linuxresume207.py)) | 19/19 | Сон оборудования и реальные сетевые переходы |
| Второй список, 15 | Проверка TLS и продолжение из файла и подписки ([1](../../tests/test_nodes201.py) · [2](../../tests/test_batch206.py) · [3](../../tests/test_resumeprofile213.py) · [4](../../tests/test_subscriptionhost214.py)) | 25/25 | Другие источники и протоколы |
| VPN, В12 | Получение раздельного профиля узла из Desktop ([1](../../tests/test_desktopnode209.py) · [2](../../tests/test_node_results202.py)) | 9/9 | Системный маршрут на Mac и Windows |
| Второй список, 14 | Переход между сетями и история страницы ([1](../../tests/test_monitor196.py) · [2](../../tests/test_monitor199.py) · [3](../../tests/test_change_monitor193.py) · [4](../../tests/test_changemonitor209.py)) | 26/26 | Серверные установки Firecrawl и Crawl4AI |
| VPN, В6 | Проверка команд и разрешений помощника ([1](../../tests/test_vpn_helper.py) · [2](../../tests/test_helper_confirm.py) · [3](../../tests/test_helper_pair.py) · [4](../../tests/test_macpf204.py)) | 8/8 | Запуск подписанного помощника |
| VPN, Н26 | Восстановление очереди Webshare по ID ([1](../../tests/test_desktopquota212.py) · [2](../../tests/test_providerwatch211.py) · [3](../../tests/test_webshare207.py)) | 13/13 | Провайдер и реальный тариф |
| Первый список, 10.8 | Профиль системного туннеля и локальное управление ([1](../../tests/test_default_tun193.py) · [2](../../tests/test_linux_controls193.py)) | 10/10 | Провайдер и физическое устройство |
| VPN, В1 | Статус службы и восстановление профиля ([1](../../tests/test_service203.py) · [2](../../tests/test_vpn_recover182.py)) | 16/16 | Запуск драйвера и системного туннеля на других ОС |
| VPN, В5 | Проверка профиля, образцов DNS и маршрутов ([1](../../tests/test_guard197.py) · [2](../../tests/test_home_gateway198.py) · [3](../../tests/test_vpn_leaks.py) · [4](../../tests/test_vpn_leak_pair.py) · [5](../../tests/test_vpn_leak_evidence.py)) | 35/35 | Измерение утечек на физической сети |
| VPN, В10 | Валидация правил фильтра и контроль восстановления ([1](../../tests/test_linux_guard193.py) · [2](../../tests/test_linux_firewall194.py)) | 11/11 | Нативное включение PF и WFP |
| Первый список, 4.6 | Ответы UDP, отказ и повторное согласие ([1](../../tests/test_verifyudp213.py) · [2](../../tests/test_personal_udp178.py) · [3](../../tests/test_udp179.py)) | 20/20 | Звонок через Telegram |
| Первый список, 8.4 | Состав и условия проверок слияния ([1](../../tests/test_ci_gate148.py) · [2](../../tests/test_ci175.py)) | 15/15 | Действующий обязательный результат GitHub |
| Второй список, 27 | Список адресов и сверка после сбоя у провайдера ([1](../../tests/test_providerquota208.py) · [2](../../tests/test_allowlist211.py) · [3](../../tests/test_allowlist_reconcile183.py)) | 21/21 | Фактическая правка разрешённых адресов по тарифу |
| VPN, Н15 | Стабилизация и восстановление доверенной сети ([1](../../tests/test_networkwatch210.py) · [2](../../tests/test_network_accept198.py) · [3](../../tests/test_trust_resume185.py)) | 10/10 | Переходы между физическими сетями |
| Второй список, 10 | Состояние и действия в трее ([1](../../tests/test_tray_states194.py) · [2](../../tests/test_platform_tray.py) · [3](../../tests/test_wintray203.py) · [4](../../tests/test_tray_windows195.py)) | 34/34 | Вход в учётную запись Windows |
| Первый список, 5.5 | Подготовка предложения источника ([1](../../tests/test_source_proposal.py)) | 6/6 | Приём заявки проектом |
| VPN, Н31 | Установка и восстановление LXC и панели на моделях ([1](../../tests/test_restoresite211.py) · [2](../../tests/test_deploy200.py) · [3](../../tests/test_proxmox172.py) · [4](../../tests/test_ha_setup184.py) · [5](../../tests/test_homeassistant201.py)) | 24/24 | Живые Proxmox и Supervisor |
| VPN, Н32 | Перенос и восстановление переносимой копии ([1](../../tests/test_portablelinux211.py) · [2](../../tests/test_winportable209.py) · [3](../../tests/test_portableupgrade208.py)) | 11/11 | Windows и физический носитель |
| Первый список, 4.3 | Возврат системного прокси при сбое ([1](../../tests/test_system_proxy_watch150.py) · [2](../../tests/test_sysrestore199.py) · [3](../../tests/test_system_proxy_recovery136.py)) | 17/17 | Реальная сеть на отдельных машинах |
| Первый список, 7.6 | Проверка происхождения и состава выпуска ([1](../../tests/test_release_provenance.py) · [2](../../tests/test_reports197.py) · [3](../../tests/test_vtrelease213.py)) | 15/15 | Аттестация следующего релиза |
| VPN, В14 | Правила для стран и прямых исключений ([1](../../tests/test_country_live198.py) · [2](../../tests/test_direct_sites170.py)) | 5/5 | Внешние IP в выбранных странах |
| VPN, Н8 | Проверка настроек и QR для WhatsApp ([1](../../tests/test_whatsapp_proxy169.py)) | 5/5 | Импорт и передача сообщения на устройстве |
| VPN, Б19 | Проверка нескольких входов одного сервера ([1](../../tests/test_reach_accept198.py) · [2](../../tests/test_reach_variants169.py) · [3](../../tests/test_reach_flow140.py)) | 14/14 | Физический телефон |
| VPN, Н19 | Перенос скрипта ProxyBroker и очередь ([1](../../tests/test_savedbroker212.py) · [2](../../tests/test_broker_accept198.py) · [3](../../tests/test_brokers207.py) · [4](../../tests/test_brokercli210.py)) | 18/18 | Полный набор прежних флагов и состояний |
| VPN, Б17 | Выдача приглашения, повтор при обрыве, сверка файла ([1](../../tests/test_mobilehandoff213.py) · [2](../../tests/test_paired211.py) · [3](../../tests/test_invitation199.py) · [4](../../tests/test_recipient207.py)) | 10/10 | Нативный импорт Android и iOS |
| VPN, В8 | Сроки, отзыв и повтор выдачи подписки ([1](../../tests/test_subscription_client151.py) · [2](../../tests/test_subscriptions199.py) · [3](../../tests/test_rollover211.py)) | 13/13 | Обновление в мобильном клиенте |
| VPN, В13 | Выбор приложения, проверка владельца сокета ([1](../../tests/test_appbinding205.py) · [2](../../tests/test_app_accept198.py) · [3](../../tests/test_winapp210.py) · [4](../../tests/test_macapp210.py)) | 14/16 | Два теста Windows, штатный PROCESS-NAME на Mac |
| VPN, Н35 | Модерация и установка из временного Git ([1](../../tests/test_profilegal211.py) · [2](../../tests/test_gallery199.py) · [3](../../tests/test_gallery_install.py) · [4](../../tests/test_profile_gallery.py)) | 61/61 | Реальный PR в публичном проекте |
