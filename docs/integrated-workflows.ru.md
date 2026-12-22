# Что доступно в версии 3.2.0

Для подсчёта функций используйте [сводку по исходным требованиям](implementation.ru.md). Здесь перечислены действия пользователя, несколько действий могут относиться к одному пункту.

В [выпуске 3.2.0](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.2.0) доступны исходники, wheel и настольные сборки. [Список 122 подтверждённых требований](confirmed-3.2.0.ru.md) охватывает все три исходных списка. Для мобильного клиента нужна отдельная сборка.

## Обновление с предыдущей беты

- В [«Моих прокси»](personal.ru.md#проверить-через-личный-https-прокси) доступна разовая проверка через личный HTTPS-прокси с возможностью оставить локальный порт для одного сервиса.
- [Проверяйте резервные копии](storage.md#verify-every-local-database-backup) до восстановления. При обновлении [списков провайдеров](provider-adapters.md#resume-an-interrupted-proxy-cheap-or-proxy-seller-list) незавершённое чтение может продолжиться после перезапуска.
- [Отбор разных адресов](watch-jobs.md#wait-for-distinct-addresses-across-jobs) поддерживает минимум от каждого задания. [История сервиса](target-health.md#decide-which-checks-need-attention) объясняет, какие результаты остались без вердикта.
- [Переиздание разных наборов](device-bundle.md#reissue-different-selections-after-an-update) сохраняет ограничения клиентов. В [отдельном приложении Android](personal-vpn-android.md#switch-servers-without-disconnecting) появился ручной переход на другой сервер.

## Новые команды и действия

- [Фильтр срока действия](watch-jobs.md#select-by-remaining-lifetime) действует до ограничения выдачи личного задания. [Сравнение HTTPS](target-health.md#locate-an-https-failure-in-a-saved-job) показывает этап сбоя по сохранённой прямой проверке и путям через прокси.
- При [проверке нескольких файлов узлов](personal-nodes.md#combine-several-private-files-in-the-cli) совпадения считаются один раз. В Desktop [проверка обновлений подписок](vpn-subscription.md#watch-several-device-refreshes-together) доступна сразу для нескольких устройств.
- [Расчёт затрат на серверы](ssh-port.md#estimate-monthly-vps-costs) использует введённые владельцем тарифы. [Подписанный список доменов](asset-catalog.md#select-a-signed-domain-blocklist) можно выбрать для проверки политики и выгрузки DNS.
- Восстановление поиска в [CLI и службе](run-stream-recovery.md#поведение-после-возобновления) сверяет сохранённую цель по действующим замерам. Для [сайта и эхо по IPv6](personal-history.md#resume-a-site-and-echo-check) можно выбрать до четырёх параллельных строк.
- [Сохранённых клиентов Scrapoxy](migration-from-scrapoxy.md#возобновление-работы-клиентов-после-перезапуска) можно перепроверить перед запуском порта. Из [файла ссылок SOCKS5](telegram-profile.md#import-your-own-socks5-links) в выгрузку попадают только совпавшие записи со свежими проверками.
- [Ожидание профиля](vpn-subscription.md#watch-one-refresh-after-a-core-or-profile-change) в API владельца позволяет отозвать ссылку во время ожидания. Для нескольких программ доступна [обязательная проверка совместимости](device-bundle.md#require-every-client-to-pass-in-offline-ci).
- [Ожидание результатов](watch-jobs.md#continue-an-interrupted-wait-for-matches) продолжается после перезапуска с исходным сроком. [Уже полученные пары IPv6](personal-history.md#export-completed-site-and-echo-matches) можно выгрузить без нового запроса.
- [Проверка SSH с `--exact`](ssh-port.md#keep-completed-failures-when-resuming-from-the-cli) сохраняет и ошибки. [Выбор одного узла](personal-nodes.md#open-one-passed-row-from-a-fresh-cli-check) по квитанции не требует повторной проверки всех строк.
- Для согласованного запроса к своей странице [резервная группа](owner-fetch.md#allow-a-second-listener-before-connect) доступна только до CONNECT. [Ожидание восстановления VPN](vpn-linux-status.md#wait-for-recovery-after-a-wi-fi-interruption) требует нового события и более поздней сверки правил.
- [Для Android](personal-vpn-android.md#export-from-workbench) можно сохранить до восьми своих проверенных серверов Trojan/TLS из CLI и Desktop. Ограничения сайтов в файл не входят. [Сборка для испытаний](../native/android-vpn/README.md#build-a-disposable-test-apk) подписывается одноразовым ключом.
- [Отбор проверенных сертификатов](proxybroker.md#require-verified-service-certificates) использует новые измерения без повторного обращения к сайту. В Desktop можно [проверить сайт и эхо по IPv6](personal-history.md#check-a-site-and-a-separate-ipv6-echo) и [сверить одиночную замену Webshare](provider-replacement.md#recover-a-standalone-request-in-desktop).
- На Mac доступен [запуск системных curl и nc через проверенный профиль](app-routes.md#запуск-из-командной-строки-на-mac). В Linux [изменения адресов](vpn-linux-tun.md#address-changes-without-a-new-activation) отслеживаются даже без предпочитаемого исходного адреса в маршруте.
- [Поиск в сохранённых результатах](quick-find.md#получить-только-готовые-результаты) быстрее обрабатывает редкие страны. [Проверка IPv6](personal-history.md#check-a-site-and-a-separate-ipv6-echo) разделяет доступность сайта и адрес выхода. В [анализе передач](target-health.md#interpret-failed-transfers) виден повторяемый порог обрыва.
- [Один узел](personal-nodes.md#check-several-services-on-the-same-node) можно проверить для восьми своих сайтов и скачать раздельный TUN. Для локальных подписок [подтвердите обновление DNS одной группой](vpn-subscription.md#approve-one-dns-revision-for-several-local-subscriptions). Для [Hiddify](device-bundle.md#check-a-hiddify-core-import) проверяется фактическое содержимое импорта.
- На [порту перенесённой группы](migration-from-scrapoxy.md#разные-клиенты-на-одном-защищённом-порту) можно повторно проверить одну строку без остановки остальных. Доступны [восстановление одиночной заявки Webshare](provider-replacement.md#recover-a-lost-queue-reply) и [сверка модема с активным маршрутом](trusted-networks.md#check-an-active-usb-modem-on-linux).
- [В Gitea Actions](export-events.md#schedule-a-private-snapshot-with-local-gitea-actions) доступна отдельная выгрузка по расписанию. Для [установщика другой платформы](update-mirrors.md#fetch-for-another-computer) используйте отдельный кеш.
- [Галерея сообщества](profile-gallery.md#gitea-review) поддерживает модерацию PR на Gitea и [импорт одобренной ревизии в Desktop](gallery-bundle.md#community-desktop). Устанавливайте или обновляйте выбранный профиль после сверки SHA.
- [Личные узлы](personal-nodes.md#prepare-a-private-list) поддерживают Shadowsocks AEAD, Hysteria 2 и TUIC v5. В Linux доступны импорт [через Clash](vpn-share-tls.md#open-a-subscription-on-the-recipient-device) и [восстановление после смены адреса DHCP](vpn-linux-tun.md#dhcp-sleep-and-portal-sign-in-in-one-session).
- При чтении [карточки результата](api.md#open-a-result-card-while-a-list-is-loading) индекс дополняется по мере обращения. В [Chrome DevTools](owner-fetch.md#inspect-a-signed-text-response-in-chrome-devtools) можно сравнить содержимое двух согласованных тестовых ответов.
- [Корпоративный шлюз](corporate-pac.md#pac-gateway) выбирает один HTTPS-прокси из согласованного PAC. Проверены взаимный вход через MIT Kerberos и исключения DIRECT. Для [ProxyBroker](proxybroker.md#require-response-codes-and-stop-on-errors) можно выставить порог ошибок и список разрешённых кодов HTTP.
- [На мобильном подключении](trusted-networks.md#return-on-mobile-data-and-pause-at-home-on-linux) можно согласовать автовозврат личного порта в Linux. [Восстановление после сна](vpn-wake.md#events-and-limits) учитывает счётчик ядра. С `--pause-on-portal` [смена точки без смены SSID](vpn-linux-tun.md#wi-fi-roaming-with-an-active-linux-tunnel) тоже запускает восстановление. При ошибке чтения маршрута защита остаётся активной.
- На Mac доступен [запуск дочерней программы с профилем Desktop](app-routes.md#файл-desktop-на-mac). В Linux [AppImage на FAT32](portable.md#fat32-usb-drives-on-linux) поддерживает файловое хранилище и штатный выход. Для [сверки IP без сети](connection-review.md#add-a-local-ip2proxy-snapshot) используется локальный снимок PX10.
- [Полные серверы Firecrawl и Crawl4AI](change-monitor.md#run-the-self-hosted-http-servers-with-compose) работают в изолированных проектах Compose. Для своего сайта можно сохранить один адрес и измеренный остаток лимита при смене двух разрешённых сетей.
- [Установка и откат LXC](proxmox.md#проверка-штатного-pct) и [обновление панели в Supervisor](home-assistant.ru.md#проверка-через-supervisor) проверены с настоящими пакетами платформ. Меню [трея Linux](platform-tray.md#x11-sign-in-check) обновляется сразу после регистрации адреса интерфейса.
- Для [личного узла TLS](personal-nodes.md#export-a-local-port-for-mihomo-or-sing-box) доступен локальный вход через Mihomo или sing-box. При [обновлении подписки Hiddify](vpn-subscription.md#check-an-import-in-hiddify) проверяйте фактический состав. Для старых скриптов есть [формат ProxyBroker 0.3.2](proxybroker.md#keep-proxybroker-032-output).
- [Отдельная сборка macOS для IKEv2](personal-vpn-macos.md) работает через NetworkExtension. Команда `host-vpn personal` проверяет приложение. Включение доступно только с разрешением Apple.
- На [одном порту Scrapoxy](migration-from-scrapoxy.md#разные-клиенты-на-одном-защищённом-порту) можно закрепить разные личные доступы за клиентами. Для локальных клиентов доступна [выгрузка CSV](group-csv.md).
- [Ожидание изменения поиска](watch-jobs.md#see-partial-results-of-one-private-search) уменьшает число обращений к API. Для своей цели можно [выбрать AAAA](personal-history.md#check-one-ipv6-destination-by-domain), [сопоставить результаты с контрольными запросами](target-health.md#compare-a-service-with-its-controls-and-follow-recovery) и [вести журнал HAR](owner-fetch.md#keep-and-repeat-several-verified-checks-in-one-har).
- Доступны [продолжение проверки своей подписки](personal-nodes.md#check-and-resume-a-pinned-subscription-in-memory), [проверка запущенного ядра в Linux](device-bundle.md#send-a-test-through-the-running-server) и [обновление регионального DNS в локальном профиле](vpn-subscription.md#deliver-a-measured-regional-dns-revision-to-local-mihomo).
- [Обычный поиск Desktop](run-stream-recovery.md#обычный-поиск-из-desktop) проверяет адреса по мере поступления списков. Продолжение с прежними условиями восстанавливает незавершённое задание. В терминале [watch-jobs --matches](watch-jobs.md#see-partial-results-of-one-private-search) выводит текущий результат личного поиска при изменениях.
- Доступны [продолжение проверки своих узлов](personal-nodes.md#continue-a-cli-check), [возврат к группе Scrapoxy из зашифрованного файла](migration-from-scrapoxy.md#открытие-группы-после-перезапуска-desktop) и [восстановление синхронизации Decodo](provider-adapters.md#recovering-a-decodo-refresh).
- Из Desktop запускаются [пакетная проверка SSH](ssh-port.md#from-desktop), [взаимная проверка Kerberos](corporate-pac.md#windows-kerberos-в-desktop) и [установка ядра с подписанными данными](asset-catalog.md#install-mihomo-in-desktop). В личных записях видны [последний результат UDP и его дата](personal.ru.md#socks5-udp-для-одного-сервиса). При обрыве связи [страница приглашения](vpn-subscription.md#automatic-recovery-on-the-invitation-page) один раз запрашивает ту же выдачу.
- [Повторный запрос результатов поиска](api.md#poll-the-results-of-a-private-job) может вернуть `304` без повторного чтения очереди. В Desktop видны [расхождение и восстановление IPv4 и IPv6](target-health.md#compare-ipv4-and-ipv6-proxy-paths).
- Из [уведомления о подписанном выпуске](update-preflight.md#update-from-a-live-signed-release-notice) можно перейти к загрузке, проверке, резервному копированию и обновлению Mac или Windows. Нужны подписанные сборки и подтверждения.
- Подключены [проверка нескольких профилей SSH](ssh-port.md#check-several-saved-ssh-profiles), [чтение результата замены Webshare](provider-replacement.md#recover-a-lost-reply-in-desktop), [выбор подтверждённых протоколов в скрипте](proxybroker.md#match-any-verified-protocol-in-an-existing-script) и [проверка заголовков своего GET](owner-fetch.md#check-the-headers-on-your-test-service).
- Для VPN доступны [проверка работающего ядра Linux](device-bundle.md#verify-the-running-mihomo-version-on-linux), [докачка ядра с подписанного зеркала](asset-catalog.md#install-the-mihomo-core-from-signed-mirrors) и [перенос регионального DNS в sing-box](dns-lab.md#update-a-regional-sing-box-profile). Корпоративный прокси поддерживает [многошаговый вход Kerberos](corporate-pac.md#взаимная-проверка-службы-и-многошаговый-обмен).
- Для [выгрузки проверенных личных адресов в закрытый GitHub](export-events.md#schedule-a-private-github-snapshot) доступны локальный предпросмотр, подтверждение и создание задания. Установка задания и доступ к репозиторию требуются отдельно.
- После потери ответа можно [сверить замену Webshare](provider-replacement.md#recover-a-lost-queue-reply), [повторить чтение списка](provider-allowlist.md#retry-verification-on-an-unstable-connection) и [подтвердить восстановление LXC](proxmox.md#если-обновление-прервалось). [Пауза собственного сервиса](owner-fetch.md#recover-from-a-storage-error) выдерживается при сбое записи.
- [Linux VPN](vpn-linux-tun.md#pause-on-a-captive-portal) умеет приостановить работу при обнаружении страницы входа в сеть. Для [активации](device-invite.md#если-связь-прервалась-во-время-активации) можно остановить ожидание, для [обновления подписки](vpn-subscription.md#retry-a-lost-https-refresh) повторить запрос с тем же кодом.
- [Резервная копия AppImage](portable.md#recover-a-linux-appimage-after-a-failed-upgrade) включает профиль. Для [подписанных источников и проверок](asset-catalog.md#recover-lost-bundle-history) добавлено восстановление после потери истории выбора. [Галерея](profile-gallery.md#local-proposal) обрабатывает предложения двух авторов и сохраняет локальные настройки при обновлении.
- При паузе сервиса [проверка перестаёт ждать открытия соединений](personal-check-performance.md). В истории доступны [выбор выходов IPv6](personal-history.md#select-rows-by-exit-history-for-another-check) и [сравнение семейств адресов прокси](target-health.md#compare-ipv4-and-ipv6-proxy-paths).
- Перед подключением по [SSH](ssh-port.md#desktop-gateway) можно выбрать одно обращение к своему сервису. [Возврат к доверенной сети](trusted-networks.md#returning-after-sleep-or-a-lost-route) на Linux учитывает нестабильный Wi-Fi.
- [Правила для приложений](app-routes.md#автоматический-выбор-на-mac) на Mac проверяют владельца локального соединения. Для Windows подготовлена [отдельная проверка](app-routes-windows.md).
- Доступны [перенос одного снимка Git](export-events.md#transfer-one-private-snapshot-offline), [сохранение общих параметров ProxyBroker](proxybroker.md#keep-a-shared-command-prefix) и [учёт прошлых измерений VPN](vpn-policy.md#include-earlier-measurements-in-a-review).
- Для [личных прокси с IPv4 и IPv6](personal.ru.md#если-нет-маршрута-по-ipv4-или-ipv6) добавлена попытка по другому семейству при отсутствии маршрута. [Быстрый поиск](quick-find.md#получить-только-готовые-результаты) быстрее отбирает короткую страницу, когда опубликована малая часть коллекции.
- Для [личной группы Scrapoxy](migration-from-scrapoxy.md#личная-группа-на-постоянном-порту-с-паролем) доступны постоянный номер порта и разовый пароль. [Наблюдение за страницей](change-monitor.md#keep-one-port-across-two-trusted-networks) поддерживает одно назначение порта при смене двух разрешённых сетей.
- В Desktop можно [скачать профиль TUN для личного узла](personal-nodes.md#download-from-desktop), в CLI [создать страницу QR-кодов Telegram из зашифрованного файла](telegram-profile.md#export-from-the-encrypted-file). Оба файла могут содержать открытые реквизиты.
- Для Linux есть [локальная проверка двух клиентов](device-bundle.md#test-a-local-server-and-client-together). Для Windows подготовлены [восстановление службы после сна](vpn-windows-service.md#sleep-wake-and-network-changes), [перенос между подписанными ZIP](portable.md#upgrade-a-signed-windows-kit-and-keep-the-previous-copy) и [перезапуск после установки](update-preflight.md#what-permits-the-restart). В Windows эти сценарии требуют испытания.
- [Источники, проверки и GeoIP](asset-catalog.md#update-sources-checks-and-geoip-together) можно получить с нескольких зеркал с повторным использованием полностью загруженных и сверенных файлов.
- В **Шлюзе** доступна [проверка IP по сведениям proxycheck.io](connection-review.md#check-my-ip-or-a-measured-exit). Двойной сигнал риска при проверке выбранного выхода ограничивает новые подключения в текущем процессе. Сетевой запрос возможен только после согласия.
- В Desktop появились [смена и возврат корпоративного PAC](corporate-pac.md#смена-и-возврат-в-desktop), [порог подтверждения домашнего IP](provider-allowlist.md#wait-for-a-stable-home-connection) и номер сервиса при HTTP 502, 503 или 504 на нескольких маршрутах.
- В CLI доступны [выборка по двум признакам IPv6](personal-history.md#export-ipv6-matches-for-your-program), [сверка полей двух HAR](owner-fetch.md#compare-verified-json-fields) и [продолжение архива локальных портов](export-events.md#continue-the-same-history).
- В Linux проверены [серия снимков в changedetection.io](change-monitor.md#run-a-bounded-series) и [перенос профиля в новый AppImage](portable.md#upgrade-a-linux-appimage-and-keep-the-previous-copy).
- [Домашняя раздача Linux](vpn-linux-tun.md#restore-active-home-sharing) может вернуться вместе с туннелем после потери маршрута. Ручная остановка раздачи сохраняется.
- [Откройте настройки ZeroOmega](omega-profile.md#download-from-desktop) в «Инструментах разработчика», [сверьте профиль устройства](device-invite.md#profile-check) или [проверьте выбранные клиенты через локальный сервер](device-bundle.md#test-a-local-server-and-client-together).
- В Desktop можно [за один раз добавить несколько подписанных профилей](asset-catalog.md#import-selected-profiles-in-desktop) и [продолжить очередь замен Webshare](provider-replacement.md#work-through-a-webshare-queue-in-desktop) после перезапуска.
- [Playwright MCP и Browser Use](mcp-status.md#keep-one-browser-port-across-trusted-networks) учитывают остаток трафика при смене личного выхода за тем же портом. На [Windows](mcp-windows.md) запуск программ моделировался.
- [Установленный туннель Windows](vpn-preview.ru.md#установленная-служба-windows) управляется через системную службу. На Mac проверены сборка и элементы управления с имитацией диспетчера. Блокировка WFP может сохраниться после перезапуска. [Снятие с локальной консоли](vpn-windows-service.md#local-recovery) и фильтрация на Windows не проверены.
- Для подписанного помощника macOS доступен [фильтр PF](vpn-macos-service.md#optional-pf-filter) при уже подготовленном якоре. Он не сбрасывает существующие соединения.
- Если оборвалось получение подписки, [повторите активацию](device-invite.md#claim-retry) один раз в той же вкладке до истечения 30 секунд. Прежняя ссылка возвращается только при совпадении приглашения, ключа и IP.
- В Desktop можно [приостановить отсутствующий доступ Scrapoxy](migration-from-scrapoxy.md#приостановка-отсутствующей-записи-и-возврат-срока) и [применить подписанные настройки DNS](dns-lab.md#apply-a-signed-revision-in-desktop). В CLI появились [пакетная установка профилей](asset-catalog.md#install-selected-profiles-offline), [очередь замены Webshare](provider-replacement.md#work-through-a-webshare-queue) и [порог стабильности домашнего IP](provider-allowlist.md#wait-for-a-stable-home-connection).
- Диагностика различает [согласованный отказ DNS и потерю соединения](target-health.md#distinguish-dns-failures-from-connection-loss). Для корпоративной сети доступен [возврат прежнего PAC](corporate-pac.md#personal-pac-rotation).
- Для [проверки семейств IP](personal-history.md#run-the-temporary-family-echo-on-your-server) есть временный ответчик. В Desktop можно [закрепить локальный Mihomo](vpn-subscription.md#check-the-installed-mihomo-core-from-desktop) для согласованного устройства.
- [Browser Use](mcp-status.md#browser-use) проверяет один разрешённый адрес, [ProxyBroker](proxybroker.md#stream-a-collection-to-several-consumers) поддерживает несколько читателей, [сессия доставки](owner-fetch.md#look-up-the-latest-delivery-in-a-private-session) позволяет узнать итог последнего запроса.
- [Согласуйте загрузку с зеркал в Desktop](update-mirrors.md#download-in-desktop), [перенесите подписанные региональные параметры](region-presets.md#transfer-a-signed-dns-reference-to-another-computer) или [проверьте состояние после прерванного отката LXC](proxmox.md#если-обновление-прервалось).
- [Результаты личных узлов](personal-nodes.md#see-live-results-and-continue-a-stopped-check) можно показать в общей таблице. Проверка после остановки продолжится с оставшихся строк после нового подтверждения. В Linux отдельное согласие разрешает [возвращать запущенный туннель](vpn-preview.ru.md#восстановление-после-потери-сети) после смены сетевого интерфейса.
- В результатах доступны [точные интервалы прямого контроля](control-intervals.md), а в CLI — [сравнение сохранённых DNS-ответов](target-health.md#compare-saved-dns-answers).
- В Desktop подключены [повторная проверка совпадений Scrapoxy](migration-from-scrapoxy.md#повторная-проверка-совпавших-записей), [подбор кандидатов на замену](provider-replacement.md#rank-webshare-proposals-in-desktop) и [Windows Kerberos](corporate-pac.md#windows-kerberos-в-desktop). После потери ответа Webshare [сверьте добавление IP](provider-allowlist.md#recover-an-interrupted-home-addition).
- Можно [проверить Playwright MCP](mcp-status.md#run-the-export-through-installed-playwright-mcp), [сверить обновлённую версию клиента](vpn-subscription.md#verify-a-core-upgrade-on-the-same-https-link) с действующей подпиской и [продолжить загрузку установщика](update-mirrors.md#resume-an-interrupted-fetch) в CLI.
- [Мои узлы](vpn-preview.ru.md#мои-узлы-tls) проверяют личные VLESS, VMess и Trojan и открывают порт выбранной строки. В CLI доступны [подписка с закреплённой суммой](personal-nodes.md#fetch-a-pinned-private-subscription) и [профиль одного IPv4](personal-nodes.md#export-a-split-tunnel).
- Для [профиля SSH](ssh-port.md#my-ssh-servers-in-my-proxies) сохраняется последняя проверка. В [ZeroOmega](omega-profile.md#add-a-gateway-to-your-existing-settings) можно дополнить существующую копию. Поддерживается [перенос настроек Windows и Linux](portable.md#transfer-settings-between-windows-and-linux).
- [Прямой контроль во время проверки](target-health.md#capture-a-control-during-a-long-check) привязывается к подходящей части очереди. [Тестовый ответ в HAR](owner-fetch.md#record-a-verified-test-response) требует подтверждённого хеша. [Проверка допуска](vpn-policy.md#screen-a-batch-of-saved-measurements) сравнивает сохранённые свидетельства.
- Для администратора есть [команда установленного помощника на Mac](vpn-macos-service.md#control-an-installed-job), [порт Kerberos](corporate-pac.md#windows-kerberos), [комплект Home Assistant](home-assistant.ru.md#комплект-локального-приложения) и [автономная проверка аттестаций выпуска](signing.md#repeat-the-check-offline).
- В **Ошибках локальных проверок** откройте [сравнение соединений](target-health.md#check-whether-connectivity-returned) за несколько заданий. В **Моих прокси** [сопоставьте семейства цели и выхода](personal-history.md#compare-exit-and-target-families-in-one-run) по двум ответам собственного сервиса.
- Для [домашнего шлюза Linux](vpn-linux-tun.md#control-home-sharing-in-desktop) в Desktop есть отдельные кнопки раздачи. После ручного входа в Wi-Fi [возврат личного порта](vpn-wake.md#events-and-limits) требует подтверждённой сети.
- [Предложения замены](provider-replacement.md#prepare-a-batch-of-proposals) группируются в пределах квоты. В [ProxyBroker](proxybroker.md#select-from-several-local-provider-lists) можно передать несколько локальных файлов. [Настройки Playwright MCP](mcp-status.md#test-the-playwright-mcp-export-in-local-chrome) можно проверить в Chrome.
- Для [подписанных файлов](asset-catalog.md#resume-an-interrupted-pair-download) предусмотрена дозагрузка целых объектов. В [Proxmox](proxmox.md#откат-работающей-службы-одной-командой) доступны отдельные команды восстановления и отката.
- В отчёте по сбоям выберите [сравнение всего задания](target-health.md#read-the-overall-diagnosis). Кнопка в сводке открывает историю единственного проблемного пути независимо от фильтра.
- В [Scrapoxy](migration-from-scrapoxy.md#сверка-и-повторный-перенос) совместите добавление и замену паролей. Для своих страниц можно [сравнить две группы](owner-fetch.md#compare-two-approved-groups) и [создать наблюдения на паузе](change-monitor.md#prepare-paused-watches).
- Подготовьте [автообновление для Mihomo](vpn-subscription.md#schedule-exit-updates-in-mihomo) или [проверьте совместимость клиента и сервера](device-bundle.md#test-a-local-server-and-client-together) на Mac. После прерывания проверьте [журнал системного прокси](system-proxy.md#if-the-session-was-interrupted) и [сохранённую версию Windows](update-preflight.md#recover-the-previous-windows-app-after-an-interrupted-installation).
- [Сводки без адресов](export-events.md#publish-reports-to-a-local-git-reader) и [одобренные профили](profile-gallery.md#local-sync) доступны через локальный Git.
- В Desktop доступны [парная проверка IPv4 и IPv6](personal-history.md#check-both-families-in-desktop), [защищённый личный порт VPN](vpn-devices.md#open-a-password-protected-personal-port) и [подключение независимого замера WebRTC](vpn-leaks.md#use-an-updating-webrtc-file).
- На отдельном компьютере Linux администратор может подготовить [домашний шлюз](vpn-linux-tun.md#use-a-dedicated-home-gateway). Для роутера есть [четыре формата](router-profile.md#offline-import-tests) с отбором по измерениям.
- [Поиск в MCP](mcp-status.md#let-an-agent-check-its-own-collection) работает в пределах разрешённой коллекции. [Crawlee](crawlee.md#verify-live-desktop-accounting-on-loopback) использует отдельный учёт трафика для каждого разрешённого порта.
- В [правилах PAC](corporate-pac.md#запуск-из-desktop) прямое подключение требует согласия на конкретные имена. В Windows добавлено управление портом [SSH из Desktop](ssh-port.md#desktop-gateway).
- В **Источниках** доступны [обновление IPRoyal по файлу](iproyal.md) и [сравнение показаний Decodo](provider-invoice.md#compare-two-saved-decodo-readings). Команда [ipv6-pair](personal-history.md#run-both-checks-now-from-the-cli) проверяет один домен по обоим адресам.
- [Crawlee](crawlee.md#use-a-native-crawlee-configuration) получает готовый объект настройки прокси от Desktop. [Два конвертера](change-monitor.md#run-the-converters-with-docker-compose) получают страницу от Workbench через стандартный ввод. Проверяется исходный порт.
- [Автоматическая защита Linux](vpn-linux-tun.md#enable-the-guard-at-boot) требует отдельного согласия. [Windows](vpn-wake.md#events-and-limits) может возвращать тот же личный порт после сна при подтверждённой связности.
- Для одного роутера есть [временная подписка HTTPS](router-profile.md#serve-one-router-over-https) на OpenClash, HomeProxy, Passwall2 или Podkop. Перед каждой выдачей сервер проверяет разрешение и свежие замеры. На Windows добавлена [загрузка сертификата и ключа](vpn-share-tls.md#windows-setup) с проверкой прав.
- В **Источниках** можно [подключить Decodo Residential](provider-adapters.md#decodo-residential) и сверять расход по выбранному логину. Для списка Scrapoxy доступна [замена выбранных паролей одной операцией](migration-from-scrapoxy.md#сверка-и-повторный-перенос).
- [Восстановление CLI](run-stream-recovery.md#очередь-cli-и-повторный-запуск-pipeline) сохраняет журнал до записи отчёта. В «Моих прокси» [сбой устройства](personal-history.md#when-a-manual-check-stops-on-this-device) не приводит к карантину. [Сравнение путей](target-health.md#check-for-a-shared-internet-connection-failure) отличает общий сбой от единичного по сохранённым проверкам.
- В CLI доступны [обновление пары подписанных файлов](asset-catalog.md#update-both-bundles-together), [повтор GET по записи HAR](owner-fetch.md#repeat-one-recorded-get), [проверка нескольких страниц](change-monitor.md#check-several-pages-on-one-host), [явный прямой маршрут PAC](corporate-pac.md#personal-pac-direct), [переиздание комплекта устройств](device-bundle.md#reissue-a-checked-bundle) и [отбор для OpenClash](router-profile.md#follow-personal-checks-with-openclash).

- [В истории API](api.md#recorded-exit-geography) появились сведения о проверенном выходе. Подписанную базу стран можно [обновить и вернуть в Desktop](asset-catalog.md#install-or-restore-geoip-in-desktop), а свой HTTPS-сервис [проверить по закреплённому IPv6](personal-history.md#use-a-fixed-ipv6-address-for-your-https-domain).
- В Desktop доступны [личный порт с корпоративным PAC](corporate-pac.md#запуск-из-desktop), [экспорт Podkop](router-profile.md#save-a-podkop-outbound-directly-from-vpn-setup) и [импорт Scrapoxy Proxy List](migration-from-scrapoxy.md#scrapoxy-proxy-list).

- [Продолжение поиска в Desktop](quick-find.md#продолжить-со-следующего-адреса-в-desktop) и [в API](api.md#continue-a-private-search-after-a-short-queue) сохраняет общий лимит и учитывает срок предыдущих измерений. Для анализа отказов доступны [сравнение объёмов при обрывах](target-health.md#compare-interrupted-downloads) и [метка ответа](owner-fetch.md#match-an-exit-to-a-receipt).
- В Desktop доступны [управление VPN Windows](host-vpn.md#windows-desktop), [домашняя пауза](trusted-networks.md#pause-at-home-and-resume-away), [профиль UDP для приложения без SOCKS](vpn-devices.md#send-udp-from-an-application-without-socks-support) и [подготовка обновления из кеша](update-mirrors.md#check-the-cache-in-desktop).

- [Продолжение ограниченного поиска](quick-find.md#продолжить-после-недобора) использует остаток квоты. В результатах Desktop доступно [сопоставление сбоев по всей очереди](target-health.md#compare-the-whole-saved-job).
- В истории провайдера можно [подтвердить соответствие замены](provider-replacement.md#match-a-completed-replacement-in-desktop), а в домашнем плане [сверить перенос Webshare](provider-allowlist.md#verify-an-interrupted-home-move) без повторной записи.
- [Маршрут через два личных HTTPS-прокси](vpn-devices.md#use-two-personal-https-proxies-in-order) доступен в Desktop. [Настройка DNS по подписанному профилю](dns-lab.md#save-a-regional-choice-for-desktop-and-mihomo) и [управление сохранённым VPN в Windows](host-vpn.md#windows-cli) доступны в CLI.

- [Профиль для одного UDP-сервиса](vpn-devices.md#limit-a-udp-profile-to-one-application-port) сохраняется после живого замера. Для обновлённого клиента есть [повторная проверка комплекта](device-bundle.md#recheck-a-saved-bundle).
- Для [старых скриптов ProxyBroker](proxybroker.md#serve-an-existing-personal-port) и [Crawlee](crawlee.md#reuse-one-desktop-session) можно закрепить уже согласованный порт. Есть [диагностика обрывов](owner-fetch.md#check-the-reported-route) и [сверка замены у провайдера](provider-replacement.md#match-a-completed-replacement-in-the-cli).

- [Проверка новых записей Scrapoxy](migration-from-scrapoxy.md#проверка-новых-записей), [продолжение Webshare](provider-adapters.md#resume-an-interrupted-webshare-list) и [сверка смены IP](provider-allowlist.md#verify-an-interrupted-home-move) доступны по отдельности. Для разбора неудач есть [отчёт по всей очереди](target-health.md#compare-the-whole-saved-job).
- В «Шлюзе» доступны [личный порт SSH](ssh-port.md#desktop-gateway), [откат PAC](corporate-pac.md#импорт-и-откат-в-desktop) и [общий выбор DNS для двух клиентов](dns-lab.md#prepare-desktop-and-mihomo-together). Настройки VPN выдают [ссылки Passwall2 и измерения](router-profile.md#save-passwall2-links-directly-from-vpn-setup).
- Для своих скриптов можно [сузить выборку адресов](proxybroker.md#filter-by-an-existing-address-list), [сопоставить HAR](owner-fetch.md#record-and-compare-with-the-local-client) или [сохранить отпечаток страницы](change-monitor.md#compare-with-the-last-successful-check).

- **Своя инфраструктура.** [Порт через SSH](ssh-port.md) привязан к одному серверу и сервису. В Desktop можно [подтвердить защищённый DNS](dns-lab.md#start-the-personal-gateway-in-desktop), а в лаборатории VPN [разрешить один перезапуск](vpn-lab-desktop.md#allow-one-automatic-restart). Для OpenWrt доступен [файл Passwall2](router-profile.md#prepare-passwall2-links-from-the-cli).
- **Проверки.** В личном списке [сравните IPv4 и IPv6](personal-history.md#compare-ipv4-and-ipv6), откройте [историю заявок](provider-replacement.md#follow-up-in-desktop). В [ProxyBroker](proxybroker.md#read-a-private-collection-directly) можно сортировать результаты по задержке. Для своей страницы доступны [Crawlee](crawlee.md#read-the-approved-port-from-desktop) и [конвертер Firecrawl](change-monitor.md#firecrawl).
- **Обновление.** Состояние [после установки](update-preflight.md#check-the-running-app-after-an-update) видно при следующем запуске подписанного Desktop.

- Для работы без PAC выберите [один порт CONNECT](route-policy.md#use-one-connect-port-without-pac). В редакторе подтвердите каждую группу и отдельную пару адреса и порта для своего прямого назначения.
- В Desktop доступны [прямой контроль своей цели](target-health.md#check-your-own-endpoint-once-in-desktop), [продление UDP](personal.ru.md#socks5-udp-для-одного-сервиса) и [создание плана Webshare](provider-allowlist.md#create-a-home-plan-in-desktop). Личную коллекцию теперь можно [передать в ProxyBroker](proxybroker.md#read-a-private-collection-directly) без сохранения файла с адресами.
- Для [sing-box](dns-lab.md#export-a-saved-selection-to-sing-box) выгружается одобренный профиль DNS. Для сборки есть [вариант GNOME](portable.md#optional-gnome-appimage) и [процесс ZIP для Windows](windows-embedded.md#build-with-github-actions).

- **Обратная связь от скрипта.** На [свой подписанный запрос](owner-fetch.md#report-an-incomplete-response) можно получить одноразовую квитанцию. Если данные не пришли, верните её с причиной в течение двух минут. В этом каталоге данных приостанавливаются новые запросы к этому сервису.

- **Свои адреса.** В Desktop можно [открыть порт UDP для одного сервиса](personal.ru.md#socks5-udp-для-одного-сервиса) и [запустить согласованный план Webshare](provider-allowlist.md#run-a-home-plan-in-desktop). Для [сопоставления с прямым запросом](target-health.md#pair-a-saved-direct-control) используйте явную команду `diagnose control`.
- **Подключение.** В редакторе групп [выгрузите PAC](route-policy.md#export-from-desktop). Для [PAC работодателя](corporate-pac.md#загрузка-актуального-pac-с-https-адреса-работодателя) заранее узнайте согласованный адрес и SHA-256. Своё приложение с очередью [ProxyBroker](proxybroker.md#run-an-existing-script) можно запустить с локальными результатами. В [HAR](owner-fetch.md#named-request-presets) сравнивайте одну страницу с одинаковыми параметрами.
- **VPN.** В [статусе подписки](vpn-subscription.md#diagnose-a-failed-update-on-android-or-iphone) виден результат последнего запроса. В Linux учитывается [требование войти в Wi-Fi](vpn-wake.md#events-and-limits). После потери ВМ доступен [один подтверждённый повтор](vpn-lab-desktop.md#return-after-a-lost-guest).

- В **Результаты → Ошибки локальных проверок** откройте [историю восстановления](target-health.md#local-job-failures) для строки. Отчёт охватывает до 20 завершённых заданий, включая более поздние. [Планировщик](personal-schedule.md#continuing-a-scheduled-check) сохраняет остаток в зашифрованном файле. После перезапуска нужно повторно подтвердить тот же план.
- В Desktop доступны [смена профилей WireGuard по расписанию](wireguard-port.md#schedule-profiles-in-desktop), [импорт профиля](asset-catalog.md#import-one-profile-in-desktop), [расчёт Webshare](provider-replacement.md#estimate-one-replacement-in-desktop) и [фильтры IPv6](personal-history.md#ipv6-for-a-selected-target). Для [своего UDP-сервиса](proxybroker.md#relay-udp-to-one-application-on-your-own-server) используйте отдельный порт CLI.
- [Системный прокси GNOME](system-proxy-gnome.md#linux-desktop) поддерживает личный шлюз и восстановление исходных параметров. На Mac из подписанного Desktop можно [подготовить копию и открыть проверенный DMG](update-preflight.md#open-a-dmg-from-macos-desktop). Для сборок Windows доступна [сверка издателя](signing.md#sign-a-windows-release).

- **Поиск и проверка.** [Первые результаты из базы](quick-find.md#получить-только-готовые-результаты) и [продолжение очереди](run-stream-recovery.md#поведение-после-возобновления) требуют меньше повторной обработки. При трёх одинаковых ответах HTTPS 502 или 504 за минуту через разные хосты [ручная проверка](personal.ru.md#как-продолжить-прерванную-проверку) сохраняет очередь и ждёт решения владельца.
- **Провайдер.** Подтвердите [свой набор домашних адресов](provider-allowlist.md#maintain-approved-home-addresses) на ограниченный срок. Отдельно можно [получить предварительный расчёт замены](provider-replacement.md#check-one-address-with-webshare). Менять тариф и просить замену эта команда не может.
- **Личный порт.** В [Desktop](wireguard-port.md#open-one-port-in-desktop) доступен отдельный порт WireGuard. Для ограниченного шлюза назначьте [выход на каждую доверенную сеть](trusted-networks.md#choose-a-private-exit-for-each-trusted-network). Для своего Python-клиента на Mac можно [привязать одно соединение](app-routes.md#отдельное-соединение-своего-клиента-на-mac).
- **Устройства.** Сохраните [измерения HomeProxy](router-profile.md#choose-the-best-measured-nodes) вместе с файлом ссылок. Для подписки укажите [версию ядра](vpn-subscription.md#require-a-compatible-core-on-an-activated-device). В DNS Lab [региональная запись](dns-lab.md#run-a-regional-dns-selection) выбирает профиль из предварительно согласованных.
- **Локальная работа.** Доступны [закрытый архив портов](export-events.md#private-archive-of-local-group-ports), [сверка своей страницы через Crawl4AI](change-monitor.md#crawl4ai), [установка одного профиля проверки](asset-catalog.md#install-one-verified-profile-offline) и [CLI помощника Rust](vpn-helper.md#keep-the-helper-running-while-a-local-owner-is-present) со встроенным примером.
- **Обновление.** Включите [проверку каталога GitHub](update-preflight.md#daily-github-checks) вместо локальной. Для сопровождающего доступны [присоединение подписанного каталога](update-preflight.md#attach-a-reviewed-catalog-to-a-stable-release), [контроль Windows в PR](ci-checks.md), [автономная сборка ZIP](windows-embedded.md) и [сверка готовых отчётов об угрозах](download-warnings.md#сверка-готовых-отчётов-перед-выпуском).

| Задача | Как выполнить |
| --- | --- |
| [Продолжить выборку](source-proposal.md#continue-or-reuse-a-saved-sample) | В форме откройте результат прежнего задания и подтвердите продолжение. В CLI передайте `source-sample --resume JOB --confirm` с прежними параметрами выборки. |
| [Перезапустить мониторинг Webshare](provider-allowlist.md#resume-after-a-restart) | Повторите команду с теми же `--watch-state`, `--snapshot` и путём черновика. Ключ вводится заново. |
| [Повторно импортировать список](migration-from-scrapoxy.md#сверка-и-повторный-перенос) | Выберите хранилище и сравните файл. Новые записи добавляются после подтверждения. Пароли прежних записей сохраняются. |
| [Продолжить чтение очереди](proxybroker.md#resume-a-saved-queue) | Запустите `proxybroker find` или `grab` с `--page-size`. В следующем запросе передайте `--cursor` со значением `next_cursor`. |
| [Подготовиться к обновлению](update-preflight.md#create-an-encrypted-recovery-point) | Для остановленной базы создайте точку через `update-preflight --create-recovery`. Сохраните SHA-256 отдельно. Восстанавливайте прежней версией только в новую папку. |
| [Сохранить сводки](export-events.md#collect-summaries-on-disk) | Запустите `export-events --collect`, прочтите журнал через `--inbox`. Повтор последней записи после сбоя не создаёт дубликат. |
| [Передать образ](oci-cache.md#transfer-one-image-to-an-offline-runner) | Выберите дайджест в `oci-cache export`. На втором клиенте выполните `oci-cache add` и `verify`. |
| [Сравнить PAC](corporate-pac.md) | В `pac-review` передайте `--urls-file` и `--previous-pac`. Вывод содержит номера строк вместо адресов. |
| [Сравнить два HAR](redirect-report.md#before-and-after-a-network-change) | Запустите `har-compare` с `--domain`, `--before` и `--after` для локальных файлов собственного сайта. |
| [Воспроизвести сбои](network-lab.md#compare-tcp-and-udp-with-one-group-profile) | Запустите `network-lab --compare-check --profile poor-wifi` и сравните доставку по TCP и UDP. |
| [Посмотреть остаток лимита MCP](mcp-status.md#share-one-agent-budget-across-restarts) | Запустите `mcp-status --budget-status` с абсолютным путём к файлу. Просмотр не расходует лимит и не запускает сервер. |


- [Сверка файлов 3.1.0](download-warnings.md#локальная-сверка-sha-256) работает без запуска установщиков. Полную папку можно сверить командой `python3 packaging/check_download.py --all ./downloads docs/checksums-v3.1.0.txt`.
- Для [экспорта рабочего пространства](workspace-plan.md#экспорт-из-тома-compose) сначала штатно остановите API. В Compose при остановке используется SIGINT, чтобы приложение успело закрыть SQLite. Сохраните том.
- [Правила Kyverno](workload-proxy.ru.md) теперь используют JSON Patch по индексу контейнера. Пересоберите правила первой версии перед строгой проверкой. [Импорт DNS-фильтра](domain-blocklist.md#import-and-refresh-a-local-file-in-adguard-home) позволяет обновить правила из проверенного локального файла.

- [Быстрая выдача](quick-find.md#получить-только-готовые-результаты) доступна через `quick-find --cached-only` и [GET /v1/collections/{id}/matches](api.md#read-saved-private-matches). Новое задание не создаётся. Через [MCP](mcp-status.md#optional-progress-for-selected-jobs) можно дождаться изменения сразу в нескольких заданиях.
- [Проверка двух эталонов в личном профиле](integrity.md#check-a-saved-pair-with-a-personal-profile) действует и при ручном запуске, и по расписанию. Для [получения IP от своего сервиса](owner-fetch.md#optional-exit-ip-reported-by-your-service) нужно явное согласие обеих сторон.
- Для [выбора страны с телефона](phone-control.md#choose-a-country) выдайте отдельное разрешение. [Проверка файла клиентом](device-bundle.md#check-with-installed-clients) требует подтверждённую локальную версию клиента и изоляцию сети.
- [Текущая сеть Wi-Fi на Windows](trusted-networks.md#current-wi-fi-on-windows) проверяется с согласия владельца. [Управление временным WireGuard в Linux](wireguard-profile.md) через NetworkManager доступно только для собственной регистрации.
- [Сужение правил для CI](allowlist-from-usage.md#narrow-a-stopped-ci-group-from-a-local-log) действует на остановленную группу и допускает отмену. В [экспорте фильтра DNS](domain-blocklist.md#use-the-same-rules-in-adguard-home) передайте `--confirm-sha256` для сверки с ранее проверенным файлом.
- Команда [asset-catalog](asset-catalog.md) проверяет подписанные файлы данных до установки. [Сборка OpenWrt](openwrt.md) работает с подготовленным SDK в Linux без загрузки пакетов.

| Задача | Как выполнить | Что учитывать |
| --- | --- | --- |
| Сверить два файла своего сайта | [integrity-pair](integrity.md#check-both-saved-files-in-one-run) сравнивает текст и JavaScript по одной ревизии. | В выборку matched-only попадают строки с двумя совпадениями. |
| Посмотреть сбой | [Недавние ошибки](error-messages.md) в верхней панели или [Разобрать проверку](check-explanation.md) в результатах. | Отчёт можно скопировать локально. Запрос не повторяется. |
| Освободить место в активной базе | [orphans --max-active-bytes](orphans.md#limit-the-active-database-on-a-stopped-copy) измеряет копию и проверяет восстановление. | Нужны остановленная копия, место под архив и подтверждение плана. |
| Оставить настройки APT и Docker CLI | [dev-clients setup](dev-clients.md#activate-apt-and-docker-in-new-shells) с --shell-profile. | Откройте новый терминал. Восстановление требует неизменённого файла. |
| Выбрать DNS для профиля | [dns-lab servers](dns-lab.md#save-the-selected-dns-server-in-a-mihomo-profile) с --apply-to-clash. | Нужен однозначный результат сравнения своих локальных серверов. |
| Проверить корпоративную сеть | [pac-review](corporate-pac.md) с --check-status и [проверка сертификата](corporate-setup.md). | Укажите свой HTTPS-сервис. Системные параметры сохраняются. |
| Обновить профиль устройства | [Источники → Обновление подписок](vpn-subscription.md#refresh-an-activated-device). Отдельно можно [подготовить правила приложений](app-routes.md). | Время следующего запроса определяет клиент. Профиль импортируется отдельно. |
| Передать список блокировки в DNS | [Экспорт AdGuard Home](domain-blocklist.md#use-the-same-rules-in-adguard-home). | Проверьте исключения перед импортом. |
| Закрепить тег контейнера | [oci-cache serve --tag](oci-cache.md#pin-local-tags-for-ci) связывает тег с разрешённым дайджестом. | Привязка действует, пока работает локальный сервер. |
| Следить за подписанными настройками | [region-presets update --watch](region-presets.md#automatic-local-updates) наблюдает за папкой. | Форма проверки не меняется автоматически. |
| Создать каталог профилей | [Команда подготовки галереи](profile-gallery.md#community-repository) создаёт локальный репозиторий. | Нужна рабочая копия исходников. Публикация остаётся за владельцем. |
| Проверить обновление | [update-preflight --catalog](update-preflight.md) выбирает пакет из подписанного каталога. | Нужен доверенный открытый ключ. Команда не устанавливает программу. |

## Изменения 17 декабря

- **Свои адреса.** Сохранённые страницы Webshare используются [после подтверждения актуальности](provider-adapters.md#resume-an-interrupted-webshare-list). Ответ 503 с действующим Retry-After переносит следующий запрос. В «Моих прокси» откройте [кандидатов на замену](provider-replacement.md#review-in-desktop). После ручной подачи заявки проверьте [последующую сверку](provider-replacement.md#follow-up-on-submitted-requests). В [сверке Scrapoxy](migration-from-scrapoxy.md#сверка-и-повторный-перенос) выберите запись по номеру и исправьте пароль вручную.
- **Сбои и результаты.** Используйте [историю одного адреса](target-health.md#follow-one-address-through-earlier-jobs) для разбора повторных обрывов, [фильтры API](api.md#page-through-a-filtered-result-list) для чтения страниц и [HAR](owner-fetch.md#record-one-private-har) для обезличенного отчёта об одном своём запросе. В MCP [отмену одобренной проверки](mcp-status.md#cancel-the-approved-run) разрешают отдельно.
- **Клиенты.** Проверьте адрес перед [выгрузкой PAC](route-policy.md#export-client-routes-to-a-local-pac). Для личных адресов SOCKS5 доступна [страница с QR](telegram-profile.md#choose-a-saved-address). Windows учитывает [смену сети](vpn-wake.md#events-and-limits) и [перезапуск Explorer](platform-tray.md#windows-explorer-restarts).
- **Обслуживание.** Доступны [открытие проверенного установщика Windows](update-preflight.md#open-setup-from-windows-desktop), [восстановление LXC](proxmox.md#если-обновление-прервалось), [сводка изменений галереи](profile-gallery.md#сравнить-две-ревизии-в-отдельной-галерее) и [подготовка каталогов](package-managers.md#check-the-catalog-trees-from-actions).

- **WireGuard для одной программы.** Установите закреплённое ядро и выполните `wireguard-port --data DATA --conf FILE --allow IP:PORT` в CLI приложения или пакета Python. Для [порта группы](wireguard-port.md#use-several-profiles-or-existing-group-ports) закройте Desktop и передайте `--group ID`. Для [расписания](wireguard-port.md#switch-profiles-on-one-port) укажите один порт и по одному времени UTC на профиль. Переподключите клиентов с долгоживущими соединениями. Поддержаны точные назначения TCP по IPv4.
- **Маршруты и устройства.** В [правилах сайтов](country-routes.ru.md#как-подключаться-к-своим-сайтам-напрямую) можно выбрать прямое подключение к точным доменам. Файл [UDP](vpn-devices.md#separate-measured-exports) сохраняет проверенный IPv4 своего прокси. [Проверка комплекта](device-bundle.md#create-a-snapshot-from-the-installed-server-core) сверяет выбранные минимумы клиентов с локальной версией ядра.
- **Устойчивость.** После [паузы в личных проверках](personal.ru.md#как-продолжить-прерванную-проверку) повторяются только незавершённые записи. Для [списка кандидатов на замену](provider-replacement.md#run-the-preview) используйте `provider-replacement --dry-run` с локальной политикой. Команда не меняет ничего у поставщика. В Linux с Gio и GLib [события сна и сети](vpn-wake.md#events-and-limits) обрабатываются без открытой вкладки.
- **API.** При [чтении прежней выборки](api.md#read-saved-private-matches) используйте `If-None-Match`. Для [подписанного GET](owner-fetch.md#optional-connection-retries) владелец может разрешить до двух повторов подключения к тому же локальному порту до CONNECT.
- **Обновление.** [Загрузка с зеркала](update-mirrors.md#fetch-and-check-a-release) требует подтверждённый ключ издателя, версию и SHA-256 каталога. Для подписанной версии Windows доступна [сверка подписей](update-preflight.md#verify-a-windows-installer) программы и установщика.

- **Связь с телефона.** Задайте один или два дополнительных порта с помощью `PROXY_WORKBENCH_SHARE_CHECK_PORTS` и нажмите [Проверить все порты](vpn-share-tls.md#check-up-to-three-ports-on-the-same-server). На телефоне подтвердите проверку по QR. Дополнительные порты не выдают подписки. Для [WhatsApp](whatsapp-proxy.md#review-and-start) команда `whatsapp-proxy plan` показывает параметры контейнера, а `guide` формирует локальную инструкцию после успешной проверки готовности.
- **DNS и сеть.** Параметр [`--save-client-pair`](dns-lab.md#save-one-selection-for-the-gateway-and-mihomo) записывает два файла с одним выбранным сервером. Для шлюза передайте исходный экспорт и файл `gateway.json` в [`proxybroker serve`](proxybroker.md#resolve-the-personal-proxy-over-dot-or-doh). В [настройках доверия](trusted-networks.md#pause-a-personal-gateway-when-the-network-changes) отдельно выберите сети для доступа и автоматического возврата.
- **Личные проверки.** При выборе профиля [фильтр IPv6](personal-history.md#ipv6-for-a-selected-target) использует результат последней проверки этой цели за семь дней. IP выхода показан отдельно. Для домена без явного адреса семейство цели неизвестно.
- **Подписанные пакеты.** В [панели источников](asset-catalog.md#review-a-local-release-in-desktop) выберите комплект и укажите версию, открытый ключ и SHA-256. Программа сверит подпись и покажет сводку без импорта.
- **Автоматизация.** Для [локальной истории](export-events.md#archive-reports-for-one-collection) укажите `--archive` и `--collection`. Параметр `--confirm-commit` включает локальные коммиты. Для [публичного образа Docker Hub](oci-cache.md#approve-docker-hub-blob-storage) можно отдельно разрешить переход за слоем. [Комплект WinGet](package-managers.md#stage-and-check-a-winget-catalog-offline) готовится локально по проверенному отчёту.

- **Продолжение проверки.** Для [повторного запуска](run-stream-recovery.md#очередь-cli-и-повторный-запуск-pipeline) сохраните входные данные. Завершённые источники пропускаются, прерванные проверки возвращаются в очередь. При опросе [прогресса](api.md#poll-several-jobs-in-one-snapshot) отправьте прежний ETag в `If-None-Match`. Сервер повторно проверит права и вернёт 304, если результат не менялся.
- **Свой порт из CLI.** Закройте Desktop. В [ProxyBroker](proxybroker.md#start-a-personal-port-from-the-cli) выполните `serve --data DATA --list-accounts`. Запустите тот же режим с `--account ID --revision N --confirm-owner --seconds 120`. Команда работает с зашифрованным файловым хранилищем. Порт на 127.0.0.1 доступен локальным приложениям без пароля.
- **Провайдер и каталоги.** Для [заранее одобренной привязки Webshare](provider-allowlist.md#schedule-one-approved-move) используйте `--sync-ip`. Команда [region-presets update](region-presets.md#automatic-remote-updates) принимает до трёх зеркал. В [asset-catalog verify](asset-catalog.md#pin-and-preview-a-release) параметр `--preview` показывает состав без импорта.
- **Клиенты.** [Проверка версий](device-bundle.md#apply-the-servers-client-requirements) сверяет локальный снимок требований сервера с версиями клиентских ядер. [DNS Lab](dns-lab.md#export-dot-or-doh-to-mihomo) сохраняет выбранный DoT или DoH в копию профиля. [OpenClash](router-profile.md#refresh-openclash-from-a-local-subscription) может обновляться из утверждённого локального файла. После [потери сети](vpn-wake.md#events-and-limits) прежние ссылки отзываются и без открытой вкладки.
- **OCI.** Для [доступа нескольких клиентов](oci-cache.md#serve-private-ci-runners-over-mutual-tls) запустите `oci-cache serve` на одном частном адресе с взаимным TLS. Ограничьте доступ адресом и отпечатком сертификата каждого клиента. Доступны только проверенные локальные образы.

- **Поиск и API.** При [предпросмотре поиска](quick-find.md#поиск-через-локальный-api) отпечаток всей коллекции вычисляется порциями. [API](api.md) выбирает полные записи только для нужной страницы и считает прогресс по индексу. При [обновлении Webshare](provider-adapters.md#resume-an-interrupted-webshare-list) обрыв больше не отменяет требование подтвердить исчезнувшие записи.
- **Сбои связи.** Откройте сохранённую историю версии 2 через `service-evidence --file`. Раздел [comparisons](target-health.md#compare-failures-across-addresses-and-targets) отделяет общие отказы устройства от ошибок одной цели или одного пути. При нехватке данных возвращается `unknown`.
- **Подключение.** В Linux задайте `PROXY_WORKBENCH_HOST_VPN=1` до открытия Desktop. В разделе «Шлюз» [временный WireGuard](wireguard-profile.md#временный-wireguard-в-desktop-linux) принимает полный путь к своему защищённому файлу. Регистрация, подключение и отключение подтверждаются отдельно. Для [приглашения по HTTPS](device-invite.md#invitation-pictures) можно прикрепить снимки до передачи ссылки.
- **Ограничения CI.** Для доверенной команды используйте [отдельное сетевое пространство](allowlist-from-usage.md#require-private-networking-on-linux) и [контроль адреса назначения](allowlist-from-usage.md#require-a-public-dns-answer-for-each-tunnel). Укажите `--connection-timeout` и `--max-connection-bytes` для одного соединения. Для [MCP](mcp-status.md#share-one-agent-budget-across-restarts) добавьте `--budget-tool` и вызовите `budget_status()` для просмотра остатка.
- **Обновление и перенос.** [Проверка DMG](update-preflight.md#verify-a-macos-disk-image) требует подписанной программы. Для [возобновления восстановления](update-preflight.md#check-the-saved-point-and-rehearse-a-restore) повторите команду с `--resume-restore`. Для [переноса нескольких образов](oci-cache.md#transfer-a-set-of-images-to-offline-runners) выберите один набор дайджестов в `oci-cache pack` и `unpack`.
- **Работа с файлами.** [Экспорт HAR](redirect-report.md#export-saved-runs-to-har) обезличивает сохранённые трассы. Перед [импортом PAC](route-policy.md#compare-back-up-and-restore-a-group) сравните правила и укажите `--expect-revision` и `--backup`. Для [подписи каталога](gallery-bundle.md#подписать-проверенный-каталог-сообщества) повторите проверку с подтверждённым SHA-256.

- **Сохранённые результаты.** При открытии задания личного поиска [Desktop и API](quick-find.md#поиск-через-локальный-api) читают измерения по 64 адреса. Если свежих повторно использованных измерений мало, поиск проходит до конца очереди.
- **Смена сети.** В [доверенных сетях](trusted-networks.md#pause-a-personal-gateway-when-the-network-changes) выберите действующий порт с лимитом трафика. Пауза и автовозобновление требуют отдельных подтверждений. Остановка с телефона имеет приоритет.
- **Парная проверка.** В [панели наблюдения](vpn-leaks.md#measure-twice-with-one-approval) подтвердите два измерения у своего сервиса в течение двух минут. Для подключения выбранного профиля VPN нужно отдельное подтверждение. При смене сети или скрытии вкладки замеры отменяются. Отдельная настройка позволяет видеть адреса в течение минуты. В скачанном отчёте остаются только счётчики и состояния.
- **Обновление.** В [уведомлении о подписанном каталоге](update-preflight.md#signed-catalog-notifications) можно сохранить проверенный установщик. Для [обновления OpenWrt](openwrt.md#upgrade-the-application-apks) используйте отдельный индекс пакетов приложения. После проверки данных запустите службу вручную.
- **Закрытый реестр.** Для [получения одного образа по дайджесту](oci-cache.md#pull-from-your-private-registry) в режиме `oci-cache pull` можно отдельно запросить скрытый ввод краткосрочного токена с правом чтения. Не указывайте токен в командной строке.


| Действие | Где и как выполнить |
| --- | --- |
| [Проверить локальное обновление](update-preflight.md#signed-catalog-notifications) | В «Как это работает → Уведомления о версиях» зарегистрируйте каталог и проверьте пакет. Ключ издателя должен быть получен из независимого источника. |
| [Управлять портом с телефона](phone-control.md#stop-and-start-one-limited-personal-port) | Разрешите управление одним портом, передайте одноразовый QR-код и подтвердите действие на телефоне. Остановка прерывает текущие подключения. |
| [Ограничить расписание одной сетью](trusted-networks.md#limit-an-existing-personal-schedule-to-one-network) | Откройте «Доверенные сети», включите наблюдение и выберите нужное расписание. Через час разрешение надо продлить. |
| [Вернуться к прерванным подпискам](vpn-wake.md#recovering-an-interrupted-setup-after-wake) | Открытая панель сама замечает восстановление сети. Проверьте прежний выбор перед выпуском ссылки. |
| [Объединить наблюдения WebRTC и сервиса](vpn-leaks.md#combine-observer-and-webrtc-files-offline) | В панели VPN сравните три обязательных файла и при необходимости один или два файла WebRTC. В отчёт входят состояния и счётчики, адреса исключены. |
| [Подготовить список разрешённых назначений из PAC](route-policy.md#import-destination-rules-from-a-local-pac) | В `route-policy from-pac` просмотрите изменения, сверьте хеши и сохраните файл. Импортируйте его с `--confirm-policy-sha256` для остановленной группы. Результат с DIRECT отвергается. |
| [Подготовить наблюдение за своей страницей](change-monitor.md) | Укажите `--compose-dir` при подготовке changedetection.io, затем запустите Compose. Наблюдение за страницами изначально выключено. |
| [Собрать пакет для OpenWrt](openwrt.md) | В подготовленном SDK собираются пакеты основного приложения и опциональной службы API. После установки служба выключена. |

## Поиск, API и диагностика

- [Сохранённые результаты](quick-find.md#получить-только-готовые-результаты) отбираются по действующему составу личной коллекции. При ограничении очереди команда прекращает отбор после заполнения страницы. История задания через [API](api.md) запрашивается сразу для группы строк.
- [Основную пару эталонов](integrity.md#default-pair-for-new-personal-checks) можно выбрать для новых проверок своего сервиса. Программа показывает оба URL до отправки и сбрасывает согласие при конфликте профилей.
- [История сбоев](target-health.md#review-incidents-and-recovery) отделяет локальные проблемы сети от недоступности сервиса. На Mac для [объяснения на месте](local-explanation.md#in-the-desktop-app) можно явно выбрать Ollama.
- [Режим UDP-эхо](network-lab.md#test-a-local-udp-client) позволяет проверить свой клиент на локальном порту с ограничениями времени и числа датаграмм. Передача на внешний сервер исключена.
- [Правила для MCP](mcp-status.md#require-the-owners-local-robotstxt-rules) проверяются для всех целей согласованного задания перед постановкой в очередь, при запуске и продолжении.
- Перед обновлением [откройте временную копию базы](update-preflight.md#rehearse-database-opening). Значение `previous` подтверждает открытие прежней версией. Для новой версии нужен отчёт `target`.
- Для автономной установки доступны [локальный индекс Python](python-package.md#install-by-name-without-internet-access) и [подготовка каталогов Homebrew и Scoop](package-managers.md#stage-a-local-homebrew-tap-or-scoop-bucket-offline). Чтобы уменьшить кэш образов без потери оригинала, создайте [новую копию по выбранным дайджестам](oci-cache.md#compact-a-ci-cache).

## Поиск и работа с результатами

| Что нужно сделать | Где это сделать |
| --- | --- |
| Найти заданное число адресов из своей коллекции | [quick-find](quick-find.md) использует свежие измерения и проверяет недостающие записи в рамках лимитов. Результат можно сохранить в новый файл. |
| Поставить несколько заданий на паузу, продолжить или отменить их | [POST /v1/jobs/batch](api.md) принимает до 50 идентификаторов и возвращает отдельный результат каждой операции. |
| Понять, сколько осталось до цели | [Пулы → Задания → Подробности](api.md#selected-desktop-job) показывает время до цели и до конца очереди, активное время и число повторно использованных измерений. |
| Разобрать конкретную попытку | [Результаты → Разобрать проверку](check-explanation.md) открывает сохранённые факты и предлагает сохранить HTML без повторного сетевого запроса. |
| Подготовить предложение источника | [Источники → Предложить источник](source-proposal.md) позволяет выбрать свою коллекцию, профиль и подтвердить проверку совпавших адресов. Числа переносятся в черновик. Можно открыть заполненную форму GitHub по подтверждению. Публикация остаётся ручной. |
| Сохранить отпечаток своей страницы | В [Моих прокси](integrity.md) выберите доверенный файл. Сохраните или удалите эталон конкретного URL, оставив другие пути без изменений. |
| Перенести параметры страны в форму | [Региональный пресет](region-presets.md) показывает пять значений и предупреждение перед применением. Изменения можно отменить. |
| Добавить сразу несколько профилей | [Галерея](gallery-bundle.md) принимает JSON-набор и показывает конфликты до подтверждения. |

## Провайдеры, сеть и устройства

| Что нужно сделать | Где это сделать |
| --- | --- |
| Настроить обновление разных аккаунтов | [Провайдеры](provider-adapters.md) позволяют выбрать интервал от 15 минут до суток или поставить обновление на паузу. |
| Оценить расход до сброса | [Бюджет провайдера](provider-budget.md) использует полные сутки наблюдений. Метка и хранилище определяют общую группу. Реальная оплата и остаток у поставщика неизвестны. |
| Подключить инструмент разработки | [Шлюз → Инструменты разработчика](dev-clients.md) готовит команду или файл проекта для Git, curl, pip, npm, Gradle и APT. |
| Ограничить срок маршрута в браузере | [Расширение](browser-extension.md) позволяет выбрать таймер или ручное отключение. Для таймера нужно разрешение alarms. |
| Подготовить правила для приложения или CI | [Наблюдение за группой](allowlist-from-usage.md) собирает имена активных соединений по согласию. Выберите нужные имена и сохраните правила. Применение отдельно. |
| Управлять доверием к сети | [Доверенные сети](trusted-networks.md) читают локальный снимок по кнопке или по явной настройке. В Linux можно выбрать NetworkManager, в macOS — доступные системе сведения об активном Wi-Fi. |
| Сохранить отобранные выходы для роутера | [Настройка VPN → OpenClash](router-profile.md) учитывает размер, лимит выходов и привязки сайтов. Установка на роутер выполняется отдельно. |
| Получить подтверждение UDP | [Панель UDP](vpn-devices.md) использует свой одноразовый ответчик и выбранный личный выход. Ручная отметка не даёт разрешения на экспорт. |
| Подготовить профили нескольких клиентов | [device-bundle](device-bundle.md) показывает, какие назначения поддерживают профиль и где будут потеряны ограничения. Запись требует подтверждения. |
| Сократить срок ссылок или отозвать выбранные | [vpn-grants](vpn-subscription.md) принимает несколько идентификаторов и подтверждение плана. |
| Распечатать приглашение | [Настройка VPN](vpn-share-tls.md) позволяет выбрать язык и платформу получателя. В диалоге печати можно сохранить PDF. |
| Передать ПО и профиль без сети | [family-kit](family-kit.md) объединяет подготовленные комплекты и шифрует профиль. Получателю нужна доверенная копия приложения. |

## Хранение и развёртывание

| Что нужно сделать | Где это сделать |
| --- | --- |
| Включить обратимое еженедельное архивирование | [orphans --weekly-archive](orphans.md) поддерживает предварительный план, включение, отключение и отмену последнего переноса. |
| Перенести настроенное рабочее пространство | [workspace-plan export](workspace-plan.md) создаёт переносимый YAML или JSON поддерживаемых настроек. Секреты не переносятся. |
| Обновить изолированную установку pipx | [pipx-update](pipx-update.md) использует подписанный локальный комплект и прежнее окружение для отката. Режим предназначен для POSIX. |
| Запустить одну доверенную задачу CI | [allowlist-from-usage run](allowlist-from-usage.md#run-one-trusted-ci-command) ограничивает имена, объём и время для временного порта. Правила действуют только для обращений через него. |
| Получить допущенный образ из локального кэша | [Загрузка через Docker](oci-cache.md#pull-a-local-image-with-docker) по дайджесту или закреплённому тегу с проверкой идентификатора образа. |
| Управлять приложением в Debian LXC | [Установщик Proxmox](proxmox.md) подключает службу внутри существующего непривилегированного контейнера. |
| Подключить выбранные нагрузки к корпоративному шлюзу | [workload-proxy kustomize](workload-proxy.ru.md) создаёт отдельный каталог наложения конфигурации без перезаписи исходных манифестов. |
| Загрузить недостающие слои образа | [oci-cache pull](oci-cache.md) принимает адрес разрешённого HTTPS-реестра и точный дайджест. Требуется собственный активный локальный шлюз. |

## Очередь, перерывы и данные после перезапуска

Пункты в таблицах указывают, к какому требованию относится изменение. Одна
задача из исходного списка может охватывать сразу несколько действий.

| Требование | Как воспользоваться | Что сохраняется |
| --- | --- | --- |
| 2.1 | [Проверка → Найти рабочие адреса в моей коллекции](quick-find.md#поиск-из-desktop) | Список, профиль, цель и лимиты образуют очередь. После завершения доступна выгрузка TXT или JSON. |
| 2.1 | [Недавние поиски](quick-find.md#вернуться-к-поиску-из-приложения) | Можно открыть результат после перезапуска и продолжить приостановленное задание с исходным профилем. |
| 2.1 | [Сохранить план CLI](quick-find.md#сохранить-план-и-продолжить-из-cli) | `--plan` и `--resume` используют исходную базу. Внешний файл не содержит адресов или паролей. |
| 1.2 | [Мои прокси → Продолжить незавершённые проверки](personal.ru.md#как-продолжить-прерванную-проверку) | По умолчанию список незавершённых попыток хранится до закрытия приложения. Прогресс обновляется отдельно от истории. |
| 3.1 | [Результаты → Повтор после сбоя сервиса](outage-retry.md) | Предпросмотр отделяет ответы 502, 503 и 504 от сетевых ошибок. Новое задание ограничено десятью личными записями. |
| API | [Пулы → Задания](api.md) | После выбора нескольких заданий можно поставить их на паузу, продолжить или отменить. Устаревший выбор требует обновления. |
| API | [Прогресс группы](api.md) | `GET /v1/jobs/progress?ids=…` возвращает до 50 заданий одним запросом. |
| API | [Ожидание изменений](api.md) | Передайте предыдущий ETag через `If-None-Match` и задайте `wait_s` до 15 секунд. Без изменений приходит пустой 304. |
| Второй список, 26 | [Proxy Workbench Checks в n8n](n8n.md) | Включите управление отдельно. Отмена задания требует подтверждения. |
| Второй список, 7 | [MCP → collection_health](mcp-status.md) | Оператор закрепляет одну коллекцию, профиль и порог. Ассистент видит числовую сводку без адресов и токенов. |
| Н31 | [Home Assistant](home-assistant.ru.md) | Файл watch.json задаёт наблюдаемые задания и личный пул. Локальные уведомления подключаются отдельно. |

## Покупки, провайдеры и обслуживание

| Требование | Как воспользоваться | Границы действия |
| --- | --- | --- |
| Второй список, 13 | [Источники → Импорт Scrapoxy](migration-from-scrapoxy.md) | Два разрешённых списка в одном импорте. Проверенные платные и бесплатные доступы назначаются отдельным клиентам с паролями на одном порту. База и сессии другого приложения не переносятся. |
| В24 | [Провайдеры → Расход по аккаунтам](provider-budget.md#traffic-by-account) | Персональный дневной или месячный предел работает вместе с общим бюджетом. История без достоверной связи показана отдельно. |
| Н24 | [Сверить счёт провайдера](provider-invoice.md) | CSV остаётся в браузере. Строки сопоставляются с аккаунтами. Для выгрузки есть обезличенный JSON. |
| Н25 | [Рассчитать тариф](provider-cost.md) | `provider-cost --tariffs` сравнивает 2–32 тарифа по трём вариантам нагрузки. Валюты не смешиваются. |
| Н22 | [Подготовить претензию](purchase-claim.md) | Укажите партию и условия покупки, отредактируйте описание, сохраните TXT. Автоматической отправки нет. |
| 1.2 | [Напоминания об окончании доступа](renewal-panel.md) | Из списка можно отложить уведомление или перейти к редактированию даты конкретной записи. |
| 5.6 | [Еженедельный архив](orphans.md) | В Desktop можно выбрать лимит и включить правило по предварительному расчёту. Отмена возвращает последнюю партию и отключает правило. |
| Н33 | [Экспорт и восстановление рабочего пространства](workspace-plan.md) | Desktop читает YAML и JSON. Восстановление создаёт отдельную папку, текущие данные остаются на месте. |
| 10.1 | [Перенос настроек расширения](browser-extension.md) | Можно перенести группы, назначения сайтов и длительность без включения подключения. Последний импорт можно отменить. В режиме выбранных сайтов остальные открываются напрямую. |
| Н35 | [Подписанная галерея](gallery-bundle.md) | После выбора издателя и подтверждения подписанного выпуска профили доступны в обычном каталоге. |
| Б14 | [Обновление с локального зеркала](pipx-update.md) | Для POSIX и pipx. Нужен доверенный открытый ключ. Поддерживается возврат к предыдущему окружению. |

## Личный VPN и устройства

| Требование | Как воспользоваться | Границы действия |
| --- | --- | --- |
| В1 | [host-vpn в Linux](host-vpn.md) | Выберите настроенный профиль VPN или WireGuard по UUID. Подключение и отключение требуют подтверждения. Маршрутами управляет NetworkManager. |
| В1 | [Шлюз → VPN в Linux](host-vpn.md#use-the-linux-desktop-panel) | Включается отдельно через `PROXY_WORKBENCH_HOST_VPN=1`. При доступе шлюза из LAN управление отключено. Закрытие окна не завершает соединение. |
| Н1 | [WireGuard → NetworkManager](wireguard-profile.md#закрытый-файл-для-linux-networkmanager) | Создаётся закрытый файл .nmconnection без автозапуска. В нём есть ключи. Для регистрации доступен отдельный режим --register-nm. |
| В25 | [Управление доступом устройств](vpn-grants.md) | В текущей сессии Desktop можно сократить срок нескольких ссылок или отозвать их с подтверждением. |
| В25 | [vpn-grants hours](vpn-grants.md) | Дни, время, часовой пояс и общий остаток минут действуют на личном порту Workbench. Время простоя открытого порта учитывается. |
| 10.2 | [Управление своей подпиской с телефона](phone-control.md) | Владелец разрешает на пять минут просмотр срока и расхода, по желанию также отзыв своей подписки. Нужна активированная HTTPS-ссылка. |
| Б16 | [mobile-kit install](mobile-kit.md) | Для установки заранее подготовленного APK нужно выбрать одно авторизованное USB-устройство и подтвердить план. |

## Работа с личной коллекцией и восстановление

Изменения этого раздела доступны в исходниках локальной ветки. Их приёмка
на установленных версиях приложения ещё не проводилась.

| Требование | Как воспользоваться | Что происходит |
| --- | --- | --- |
| 2.1, API | [Поиск в личной коллекции](api.md#find-matches-in-an-approved-private-collection) | `POST /v1/checks/run` с `private_find` и `no_sources` принимает цель, страны и предел выборки. Через `GET /v1/jobs/{id}?matches=true` можно получить уже пригодные результаты. |
| 1.2 | [Сохранить незавершённую проверку](personal.ru.md#как-продолжить-после-перезапуска-desktop) | По выбору владельца остаток ручной проверки хранится в одном постоянном хранилище. После перезапуска нужно открыть его и подтвердить продолжение. |
| 1.3 | [Обновление Webshare после обрыва](provider-adapters.md#resume-an-interrupted-webshare-list) | Приложение запоминает страницу до закрытия, дочитывает остаток и сверяет прежние страницы. При ошибке сохраняется прежняя выдача. |
| API | [watch-jobs](watch-jobs.md) | CLI читает до 50 заданий с ограничениями времени и объёма. Файл курсоров позволяет продолжить после разрыва. При сбое после вывода возможен повтор последней записи. |
| 2.4 | [Ошибки CLI](error-messages.md) | Русские и английские подсказки для команд запуска, импорта, экспорта и восстановления не повторяют введённые значения. |
| 3.3 | [Пакет эталонов страниц](integrity.md#update-several-desktop-defaults-from-local-files) | `reference-pack` обновляет до восьми путей одного сайта. Доступны предварительный просмотр и отмена последнего импорта. |
| Н28 | [Доверенный корпоративный сертификат](personal-ca.md) | `personal-ca` привязывает одобренный корневой сертификат к одному HTTPS-сервису при ручной личной проверке. Системное хранилище не меняется. |
| Н33 | [Перенос параметров аккаунтов](workspace-plan.md#transfer-linked-account-settings) | Настройки лимитов и обновлений переносятся выключенными. После импорта привяжите шаблон к конкретной записи системного хранилища. |
| Н30 | [Заполнение кэша при запросе](oci-cache.md#fill-an-approved-image-on-a-client-cache-miss) | `oci-cache serve --upstream` разрешает загрузку только заранее заданного образа по дайджесту. У параллельных загрузок общий бюджет. |
| Н19 | [Broker.serve](proxybroker.md#serve-an-existing-personal-port) | Код Python получает срочную привязку к уже открытому личному порту Workbench. Самостоятельного поиска в сети этот адаптер не запускает. |

В CLI добавлен `quick-find --max-items`. При продолжении плана проверяются
только закреплённые записи, без повторного формирования полной коллекции.
Прирост скорости не измерялся.

## Профили системного VPN и управление устройствами

| Требование | Как воспользоваться | Границы действия |
| --- | --- | --- |
| В1 | [host-vpn в macOS](host-vpn.md#macos-cli) | Команда `connect` удерживает соединение в открытом терминале. В другом терминале можно посмотреть статус или запросить отключение. Требуется поддерживаемая системная служба. |
| Н1 | [Временная регистрация WireGuard](wireguard-profile.md#временный-профиль-networkmanager-в-linux) | В Linux `wireguard-profile --register-nm` после подтверждения запрашивает создание профиля в памяти NetworkManager. Подключение выполняется отдельно. |
| Н3 | [Личный узел Tailscale](tailnet-exit.md) | `tailnet-exit` выбирает собственный ранее настроенный выход через локальную службу Linux. Автоматической установки службы нет. |
| Н15 | [Текущая сеть Linux](trusted-networks.md#linux-with-networkmanager) | Владелец может читать состояние NetworkManager вручную или разрешить наблюдение. Приложение не сканирует соседние сети. |
| В9 | [Два снимка VPN](vpn-leaks.md#capture-before-and-after-with-your-own-https-observer) | `vpn-observe before` и `after` используют свой HTTPS-измеритель. Для DNS нужен собственный журнал. Отсутствие результата не означает отсутствия утечки. |
| В26 | [HomeProxy](router-profile.md#prepare-homeproxy-links-from-a-reviewed-file) | `router-profile --target homeproxy` создаёт список личных узлов. Политика маршрутизации не переносится. |
| В24, В25 | [Расписание и предупреждения](vpn-grants.md#desktop-schedule-and-automatic-alerts) | В Desktop можно менять дни и часы работы отдельного порта, следить за остатком минут и трафика. Уведомления требуют видимого окна. |
| 10.2 | [Пауза с телефона](phone-control.md#pause-one-limited-personal-port) | Действует на одном выделенном порту. Пауза завершает активные подключения к нему и сохраняет ограничения. Право выдаётся отдельно. |

## Перенос и подключение

- [Переносимый профиль](portable.md) сохраняет данные рядом с Windows ZIP или Linux AppImage.
- [Семейный комплект](family-kit.md) с `--pdf-guide` готовит PDF и проверяемую подпапку комплекта за одну операцию.
- [Управление LAN](gateway-lan.md) показывает выбранный адаптер. [Проверка настройки](connection-review.md) работает отдельно и требует согласия на подключение к собственному серверу.
- [Наблюдение за редиректами](region-report.md#monitor-redirects-continuously) сравнивает соседние запуски в отдельной папке. Остановка через файл STOP либо Ctrl+C.
- [Панель Tailscale](tailnet-exit.md#linux-desktop) предлагает личные выходы в уже настроенной сети Linux.
- [Развёртывание на сервере](docker.md), [политика для Kubernetes](workload-proxy.ru.md), [Proxmox](proxmox.md), [Home Assistant](home-assistant.ru.md) и [OpenWrt](openwrt.md) описаны отдельно с ограничениями их сред.

Это перечень доступных действий. Некоторые относятся к разным частям одного исходного требования. Системный VPN на основном компьютере, нативные подписанные установщики и внешние публикации в этот перечень не входят.
