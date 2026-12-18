---
layout: manual
lang: ru
title: Первые шаги в Proxy Workbench
description: Установка, первая проверка личного списка, подключение к шлюзу, API, выгрузка и решение частых проблем.
---

# Первые шаги в Proxy Workbench

[Установка](#install) · [Первая проверка](#check) · [Шлюз](#gateway) · [API](#api) · [Экспорт](#export) · [Частые вопросы](#faq) · [Решение проблем](#help)

Руководство относится к [выпуску 3.2.0](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.2.0). Для действий с пометкой «Рабочая ветка» используйте исходники из этого тега. Нативные VPN-клиенты собираются отдельно. [История версий](../CHANGELOG.md) · [122 подтверждённых требования](confirmed-3.2.0.ru.md).

<a id="install"></a>

## Установка Proxy Workbench

> **Установщики не подписаны издателем.** Сравните SHA-256 с доверенным значением для того же файла. Если оно отсутствует или не совпадает, не открывайте файл. [Предупреждения при загрузке](download-warnings.md). Сверка суммы не подтверждает издателя. Для этих файлов недоступны обновление по подписанному каталогу и проверка происхождения по аттестации.

- **Mac с чипом M (Apple Silicon)** · [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-macos-arm64.zip)
- **Windows x64** · [Установщик](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-windows-x64-setup.exe) · [Переносимый ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-windows-x64-portable.zip)
- [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy_workbench-3.2.0-py3-none-any.whl) · [Полный архив исходников](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-source.tar.gz) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/SHA256SUMS)

Перед установкой сохраните резервную копию данных. Часть проверок Windows и Linux завершилась с ошибками. Сборка для Mac с Intel не запустилась и в выпуск не вошла.

**Установка wheel.** После проверки SHA-256 активируйте отдельное окружение с Python 3.11 или новее. Выполните команды в папке загрузки.

```sh
python -m pip install ./proxy_workbench-3.2.0-py3-none-any.whl
proxy-workbench
```

В Linux или на другом компьютере с Python 3.11+, Git и pipx установите версию из тега и запустите приложение.

```sh
pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@v3.2.0
proxy-workbench
```

Это способ установки для [задачи №3](https://github.com/DavidVoitenko/proxy-workbench/issues/3). Если команда недоступна после установки, выполните `pipx ensurepath` и откройте новый терминал. В папке с исходниками используйте `Start.bat`, `Start.command` или `./run.sh`.

**При наличии подписанного каталога.** В «Подписанных пакетах данных» можно [вместе подготовить Desktop, ядро и данные](asset-catalog.md#prepare-updates-in-desktop). Предпросмотр не начинает загрузку. Перед сменой зеркал [сравните списки для своей страны](region-presets.md#compare-and-replace-mirrors-in-desktop). После перезапуска сверяйте список проверенных файлов и подтвердите загрузку недостающих. Если загрузка установщика прервалась, [повторите исходный запрос](update-preflight.md#continue-after-an-interrupted-mirror-download). Программа проверит подписанный каталог и использует полностью полученный файл.

[Сборка с закреплёнными ключами](update-mirrors.md#build-with-separate-asset-and-desktop-keys) предназначена для распространителей с независимо проверенными открытыми ключами.

**Рабочая ветка.** [Проверить все копии базы](storage.md#verify-every-local-database-backup) можно командой `backup verify --all --data ./work --json`. Для [проверки части файлов выпуска](signing.md#repeat-the-check-offline) укажите `--subset`, доверенное подтверждение происхождения и полный исходный `SHA256SUMS`.

**Рабочая ветка.** Если база не открывается, [проверьте план восстановления](storage.md#recover-the-last-good-database-backup) и свободное место на целевом диске. Подойдёт копия рабочей папки только для чтения. Для [дозагрузки установщика](update-mirrors.md#resume-an-interrupted-fetch) используйте прежний план. Чтобы [вернуться к копии до ошибочной правки](storage.md#recover-the-last-good-database-backup), добавьте `--before YYYY-MM-DDTHH:MM:SSZ` при просмотре и восстановлении. Для [одновременной загрузки Desktop и подписанных файлов](asset-catalog.md#prepare-desktop-mihomo-and-data-in-one-run) укажите `--parallel` при просмотре и подтверждении плана.

**Рабочая ветка.** Команда [`asset-catalog prepare`](asset-catalog.md#prepare-desktop-mihomo-and-data-in-one-run) за одно подтверждение загружает в кеш подписанные данные, ядро Mihomo и установщик Desktop. Если свежая копия базы повреждена, [найдите последнюю исправную](storage.md#recover-the-last-good-database-backup) и сверьте план восстановления в новую папку.

**Рабочая ветка.** Для [проверки происхождения файла](signing.md#repeat-the-check-offline) с отдельным списком `SHA256SUMS` укажите `verify-release check --checksums ПУТЬ`. Чтобы продолжить [загрузку Mihomo](asset-catalog.md#install-the-mihomo-core-from-signed-mirrors), сохраните вместе оба файла прогресса.

**Рабочая ветка.** Если [файл восстановления пропал](update-preflight.md#retry-after-losing-the-encrypted-backup), сверьте путь и контрольную сумму новой копии текущих данных перед подтверждением. При обновлении [подписанного набора](asset-catalog.md#include-the-signed-domain-filter) Workbench сверяет местные файлы с новым каталогом и загружает недостающие или изменившиеся компоненты.

**Рабочая ветка.** Если обновление прервалось до записи квитанции, [сохраните зашифрованную копию и папку установки](update-preflight.md#check-the-running-app-after-an-update). Повторите проверку с прежней фразой. Перед переносом каталогов [проверьте сохранённое подтверждение выпуска](package-managers.md#update-local-checkouts-from-a-validated-artifact).

**Рабочая ветка.** В разделе «Источники» [проверьте подписанный набор данных](asset-catalog.md#apply-a-signed-data-set-in-desktop) перед загрузкой, применением или откатом. Сохраните первый `set_sha256` вне каталога данных. Для больших баз [храните файл отпечатков](update-preflight.md#check-the-running-app-after-an-update) вместе с квитанцией обновления.

**Рабочая ветка.** Для общего обновления источников, профилей проверок, GeoIP и фильтра доменов используйте [`asset-catalog update-set --with-filter`](asset-catalog.md#include-the-signed-domain-filter). Сверьте все четыре компонента перед подтверждением.

**Рабочая ветка.** Перед обновлением [подписанной переносимой сборки Windows](portable.md#recover-a-signed-windows-kit-after-a-failed-upgrade) сохраните пакет и профиль командой `backup`. Для восстановления в новую папку укажите сохранённый хеш и идентификатор копии в `restore`. Испытания в Windows ещё предстоят.

**Рабочая ветка.** Для проверки нескольких [файлов одного выпуска](signing.md#repeat-the-check-offline) повторите `--file ПУТЬ` в автономной команде. Держите файлы и `SHA256SUMS` в одной папке. После перезапуска [проверьте состояние базы](update-preflight.md#check-the-running-app-after-an-update). Сравнение количества записей не исключает замену данных. Для проверки папки укажите `--platform` для каждой ожидаемой платформы.

**Рабочая ветка.** Для [возврата предыдущего подписанного набора](asset-catalog.md#restore-the-previous-complete-set) остановите другие процессы чтения, вызовите `asset-catalog restore-set` с `--preview` и подтвердите новый хеш. Нужны оба выпуска. Workbench не загружает базу стран, пока восстановление не завершено.

**Рабочая ветка.** Чтобы [повторить проверку релиза без сети](signing.md#repeat-the-check-offline), выполните `proxy-workbench verify-release save` на доверенном компьютере с интернетом. Сохраните хеш доказательств и коммит отдельно. Для автономной проверки передайте их и полный комплект загрузок команде `proxy-workbench verify-release check`. Для обеих команд нужен `gh`.

**Рабочая ветка.** Для одного файла из полного набора доказательств примените `verify-release check vVERSION --file FILE` с прежними доказательствами, хешем и коммитом. Положите рядом `SHA256SUMS`. Результат относится только к этим двум файлам.

**Рабочая ветка.** Перед установкой TUN в Windows [сверьте комплект и состояние системы](vpn-windows-service.md#offline-preflight) с помощью `Test-WindowsTunnel.ps1` в обычном 64-разрядном PowerShell. При отказе или неполном результате остановите установку. Скрипт ничего не устанавливает и не запускает службу.

**Рабочая ветка.** [Отдельный клиент для Android](personal-vpn-android.md) использует ваши серверы Trojan/TLS. Тестовая сборка предназначена для ARM64 с Android 10 и новее. Выпуска с подписью издателя нет. Работа VPN на телефоне пока требует проверки.

**Рабочая ветка.** Для [загрузки на другой компьютер](update-mirrors.md#fetch-for-another-computer) укажите `--fetch-target` и отдельный кеш. Установка не запускается. Перед выдачей профиля [проверьте, что именно импортировал Hiddify Core](device-bundle.md#check-a-hiddify-core-import).

**Рабочая ветка.** Для [подписанных файлов и ядра](asset-catalog.md#mirror-behavior) можно согласовать собственное зеркало HTTPS с публичным DNS-именем. Отдельно сверьте адрес и ключ издателя.

**Рабочая ветка.** Для [загрузки подписанных данных и ядра через jsDelivr](asset-catalog.md#use-a-pinned-github-tree-through-jsdelivr) укажите репозиторий и полный хеш коммита в `--mirror jsdelivr:OWNER/REPO@COMMIT`. Ключ издателя и хеш каталога остаются обязательными.

**Рабочая ветка.** Для [подписанных обновлений Desktop](update-mirrors.md#use-a-pinned-github-tree-through-jsdelivr) также доступно зеркало `jsdelivr:OWNER/REPO@COMMIT`. Укажите полный хеш коммита. Перед загрузкой проверьте закреплённый каталог и версию.

**Рабочая ветка.** Для [AppImage на FAT32](portable.md#fat32-usb-drives-on-linux) в Linux нужен доверенный том с разрешением на запуск и закрытыми для других пользователей файлами и каталогами. Перед извлечением накопителя выполните `--quit` и дождитесь завершения приложения.

**Рабочая ветка.** На Linux [проверьте трей при входе](platform-tray.md#x11-sign-in-check). Меню теперь обновляется сразу после появления адреса локального интерфейса.

**Рабочая ветка.** [Установите службу в LXC или восстановите её](proxmox.md#развернуть-одной-командой-с-автозапуском). Для просмотра последнего снимка очереди [включите административную панель](home-assistant.md#снимок-из-lxc) в Home Assistant Supervisor.

**Рабочая ветка.** Для выпуска Windows через [SignPath](signing.md#signpath-foundation-for-windows) нужны принятый проект и отдельные подтверждения подписи. Старые загрузки остаются без изменений.

**Рабочая ветка.** В Desktop откройте раздел подписанных данных и [проверьте зеркала для установки Mihomo](asset-catalog.md#install-mihomo-in-desktop). Сверьте версию и хеши, затем отдельно подтвердите установку. Ядро не запускается.

**Рабочая ветка.** В поддерживаемой установленной сборке Mac или Windows x64 выберите [«Обновить до…»](update-preflight.md#update-from-a-live-signed-release-notice) после получения подписанного каталога. Подтвердите загрузку и сверку подписей. Оставьте вкладку открытой для перехода к резервному копированию. Сохраните парольную фразу отдельно. Неподписанные сборки 3.1.0 и 3.2.0 не поддерживают этот путь.

**Рабочая ветка.** Для [докачки Mihomo](asset-catalog.md#install-the-mihomo-core-from-signed-mirrors) используйте `asset-catalog update-core --preview --resume` с подписанным каталогом и согласованными зеркалами. После сверки версии и хешей подтвердите установку офлайн.

**Рабочая ветка.** Перед обновлением переносимой версии Linux [сохраните AppImage и профиль](portable.md#recover-a-linux-appimage-after-a-failed-upgrade), а идентификатор копии держите отдельно. При [потере ответа Proxmox](proxmox.md#если-обновление-прервалось) повторите восстановление с прежними хешем и идентификатором.

**Рабочая ветка.** Чтобы [восстановить выбор подписанных наборов](asset-catalog.md#recover-lost-bundle-history), укажите исходный хеш при новом предпросмотре. При [обновлении из галереи](profile-gallery.md#local-sync) параметр `--keep-local-as` сохраняет изменённый профиль под отдельным именем.

**Рабочая ветка.** В Windows x64 для [обновления переносимой копии](portable.md#upgrade-a-signed-windows-kit-and-keep-the-previous-copy) сохраните оба подписанных ZIP. Для установленной копии [подтвердите перезапуск](update-preflight.md#what-permits-the-restart) после успешной установки и сверки. Оба способа требуют подписи, которой у загрузок 3.1.0 и 3.2.0 нет.

**Рабочая ветка.** Чтобы [обновить источники, проверки и GeoIP](asset-catalog.md#update-sources-checks-and-geoip-together) с одобренных зеркал, сверьте оба выбора перед применением. После обрыва повторите предпросмотр.

**Рабочая ветка.** В Linux [обновите переносимый AppImage](portable.md#upgrade-a-linux-appimage-and-keep-the-previous-copy) в отдельной приватной папке. Остановите прежнюю копию и сверьте хеши обоих образов. Сохраните прежнюю программу и профиль для возврата.

**Рабочая ветка.** Проверьте [установку pipx в Chrome](python-package.md#test-the-installed-interface-in-chrome) через локальный индекс. Если на Mac прервался возврат резервной копии, [сверьте данные и продолжите восстановление](update-preflight.md#retry-a-macos-desktop-restore-after-a-forced-exit).

**Рабочая ветка.** В Desktop можно [проверить параметры и продолжить загрузку с зеркал](update-mirrors.md#download-in-desktop). Предварительно сверьте ключ издателя, выпуск и контрольную сумму. Установка выполняется отдельно.

**Рабочая ветка.** [Перенесите настройки переносимой сборки](portable.md#transfer-settings-between-windows-and-linux) между Windows и Linux AppImage. JSON не зашифрован. Выберите новую копию и проверьте контрольную сумму.

**Рабочая ветка.** После прерывания установки в Windows [проверьте сохранённую программу](update-preflight.md#recover-the-previous-windows-app-after-an-interrupted-installation) перед запуском. Если [восстановление системного прокси](system-proxy.md#if-the-session-was-interrupted) обнаружило посторонние изменения, сохраните журнал и проверьте настройки.

**Рабочая ветка.** В [уведомлениях о версии](update-preflight.md#check-the-platform-signature-before-saving-a-download) можно подтвердить загрузку с проверкой системной подписи. Открытие установщика требует отдельного разрешения.

**Рабочая ветка.** Для [совместного обновления источников и проверок](asset-catalog.md#update-both-bundles-together) изучите состав подписанной пары и подтвердите её отпечаток без повторной загрузки.

**Рабочая ветка.** В Windows в разделе «Помощь» можно одновременно настроить [фоновый запуск при входе и значок в трее](windows-login.md). Desktop откроет выбранный профиль. Перед установкой проверьте [совместимость с x64 и ARM64](portable.md#windows-architecture-and-core-selection). Если обновление прервалось, [возобновите восстановление](update-preflight.md#retry-a-windows-desktop-restore-after-a-forced-exit).

**Рабочая ветка.** В подписанной версии Mac можно [однократно сверить подготовленный выпуск](update-mirrors.md#check-github-once-on-macos) без включения ежедневного опроса GitHub. Для резервного копирования и открытия DMG нужно отдельное подтверждение.

**Рабочая ветка.** [Зашифрованный перенос](workspace-transfer.md#scope) со схемы 20 восстанавливает коллекции в новой папке со схемой 21. Сохраните исходные файлы до сравнения коллекций.

**Рабочая ветка.** [Сохраните копию, созданную перед переходом на схему 21](storage.md#workbench-database-backups). С заранее проверенным ключом можно [установить или восстановить базу стран в Desktop](asset-catalog.md#install-or-restore-geoip-in-desktop).

**Рабочая ветка.** Перед подготовкой обновления [проверьте кеш зеркал в Desktop](update-mirrors.md#check-the-cache-in-desktop). Через CLI можно [установить и восстановить подписанную базу стран](asset-catalog.md#install-or-update-the-offline-country-database).

**Рабочая ветка.** После проверенной загрузки с зеркала закройте приложение и [подготовьте пакет для Desktop](update-mirrors.md#stage-the-release-for-desktop). При обрыве повторите ту же команду. Перед установкой проверьте локальный пакет.

**Рабочая ветка.** После возврата к подтверждённой предыдущей версии [восстановите копию в отдельную закрытую папку](update-preflight.md#restore-a-separate-copy-in-desktop). Текущие данные останутся на месте.

**Рабочая ветка.** После подтверждения обновления [проверьте версию и издателя приложения](update-preflight.md#check-the-running-app-after-an-update) при следующем запуске. При расхождении изучите сохранённую точку восстановления.

**Рабочая ветка.** На Mac в подписанной сборке [создайте копию и откройте DMG](update-preflight.md#open-a-dmg-from-macos-desktop) после проверки каталога GitHub в текущем сеансе. Сохраните пароль копии и подтвердите открытие образа после остановки Desktop. Установка выполняется вручную.

**Рабочая ветка.** Для [значка в Wayland](platform-tray.md#wayland-graphical-acceptance) нужны AppIndicator и панель с поддержкой StatusNotifier. Если панель не подтвердит регистрацию за 15 секунд, статус укажет на недоступность трея. После перезапуска панели значок восстанавливается автоматически.

**Рабочая ветка.** Для компьютера без интернета подготовьте [локальный индекс Python](python-package.md#install-by-name-without-internet-access). Для установки по имени выберите каталог с зависимостями для вашей ОС, архитектуры и версии Python.

**Рабочая ветка.** В «Как это работает → Уведомления о версиях» можно включить [проверку локального подписанного каталога](update-preflight.md#signed-catalog-notifications) раз в сутки. После проверки локального каталога можно нажать **Скачать и проверить**. Сверьте версию, размер и имя файла. Для проверки происхождения нужен настроенный GitHub CLI (`gh`). Установщик сохраняется в `updates/`, запускать его надо отдельно. В подписанной версии для Mac выберите [Проверить подпись macOS](update-preflight.md#verify-a-macos-disk-image) для файла DMG. Может потребоваться связь с Apple.

**Рабочая ветка.** Вместо локальной проверки можно [проверять подписанный каталог на GitHub](update-preflight.md#daily-github-checks). Сначала укажите доверенный открытый ключ. После каждой попытки, даже неудачной, следующая проверка запускается через 24 часа. Загрузку установщика подтверждают отдельно.

**Рабочая ветка.** В установленной подписанной сборке Windows проверьте [Authenticode](update-preflight.md#verify-a-windows-installer) и [подготовьте обновление](update-preflight.md#open-setup-from-windows-desktop). Закройте другие программы, записывающие данные, и сохраните пароль восстановления. Desktop завершит работу, проверит зашифрованную копию и отдельно запросит согласие на открытие установщика. В переносимой версии этот путь недоступен. Команда [загрузки с зеркала](update-mirrors.md#fetch-and-check-a-release) только сохраняет файлы.

**Рабочая ветка.** Для автономного компьютера с Windows x64 можно [подготовить ZIP со встроенным Python](windows-embedded.md). При предупреждении антивируса остановитесь и [проверьте загрузку](download-warnings.md). Оставьте защиту включённой.

**После 3.2.0, в исходниках.** Если приложение остановилось при [первом запуске после обновления](update-preflight.md#first-launch-after-an-interrupted-installation), сохраните папку установки и [сравните данные с зашифрованной копией](update-preflight.md#compare-data-after-an-interrupted-update). [Переносимую версию Windows](portable.md#after-an-interrupted-windows-install) с прерванной установкой можно открыть только после восстановления. [Список 12 файлов](signing.md#release-320) охватывает и сам файл контрольных сумм выпуска 3.2.0.

<a id="check"></a>

## Первая проверка

**3.2.0.** По расписанию [списки разных провайдеров](provider-adapters.md#when-several-schedules-are-due) читаются параллельно. В «Источниках» [сверьте два показания трафика для каждого доступа](provider-invoice.md#compare-two-provider-counters) с журналом шлюза. [Подключите один список Oxylabs Enterprise](oxylabs.md) по UUID с отдельными парами логина и пароля для API и прокси. Здесь же можно [импортировать свою HTML-страницу для Telegram](telegram-profile.md#import-your-own-page-in-desktop).

**3.2.0.** В «Провайдерах» [подключите IPRoyal Residential](personal.ru.md#подключение-провайдера) по API-токену. Для Datacenter по-прежнему нужен локальный файл. Для сохранённого задания откройте «Результаты» и [сравните DNS и HTTPS](target-health.md#compare-a-job-with-saved-dns-replies) по двум локальным файлам. В терминале доступна та же сверка через `service-evidence --batch`. Чтобы узнать время ближайших запусков до сохранения расписания, используйте [`schedule preview`](schedule-cli.md).

**3.2.0.** Если проверка прервалась, можно [сверить обрывы передачи с DNS](target-health.md#compare-saved-transfers-with-dns). Для [IPRoyal Residential](iproyal.md#if-a-residential-download-stops) предусмотрен один повтор чтения оборванной страницы в том же сеансе. В группе SSH [выберите тайм-ауты подключения](ssh-port.md#retry-selected-connection-timeouts-in-desktop) для повтора. После восстановления сервиса [сверьте список незавершённых проверок](target-health.md#find-checks-still-missing-after-recovery) перед повторным запуском. Чтобы [вернуться к незавершённым проверкам](personal.md#continue-after-restarting-desktop), нажмите «Сохранить остаток проверки перед выходом». Все записи должны быть из одного постоянного хранилища.

**3.2.0.** [Proxy-Cheap и Proxy-Seller](provider-adapters.md#resume-an-interrupted-proxy-cheap-or-proxy-seller-list) могут продолжить загрузку списка после обрыва, если открыт зашифрованный файл с аккаунтом и сервер поддерживает диапазоны байтов. В «Результатах» можно [сравнить два сохранённых обмена](owner-fetch.md#inspect-saved-exchanges-in-desktop) без повторных запросов.

**Рабочая ветка.** В «Моих прокси» можно [проверить разрешённый HTTP-прокси через личный HTTPS-прокси](personal.ru.md#проверить-через-личный-https-прокси) для одного сервиса. Выбор действует только в этой панели. В Desktop также доступны [сравнение подписанных настроек стран](region-presets.md#import-a-signed-regional-update-in-desktop) и [сверка нескольких заявок Webshare](provider-replacement.md#check-selected-webshare-jobs-in-desktop).

**Рабочая ветка.** Для своей тестовой страницы [запишите один согласованный GET](owner-fetch.md#record-and-review-one-exchange) и откройте его без сети. Файл содержит согласованное тело ответа. Если изменился сертификат или содержимое, перед повторной проверкой [посмотрите срок карантина](vpn-policy.md#read-the-quarantine-deadline). При сравнении задания целиком [посмотрите, какие проверки требуют разбора](target-health.md#decide-which-checks-need-attention). Команда `region-presets update --preview` показывает [изменения региональных настроек](region-presets.md#preview-a-regional-update) до установки.

**Рабочая ветка.** В [отчёте сервиса](target-health.md#read-a-service-pause-with-unfinished-checks) видны причина остановки и число незавершённых проверок. В «Результатах» можно [повторить согласованный GET](owner-fetch.md#recheck-one-get-through-the-second-group) через вторую группу. После синхронизации аккаунта доступна [сверка нескольких замен Webshare](provider-replacement.md#check-several-recorded-webshare-jobs).

**Рабочая ветка.** [Выберите две выгрузки Scrapoxy](migration-from-scrapoxy.md#личный-и-бесплатный-списки-в-одной-группе) и зашифрованное хранилище. После проверки назначьте клиентам свои и разрешённые бесплатные доступы на одном защищённом порту. В [парной проверке IPv6](personal-history.md#check-a-site-and-a-separate-ipv6-echo) можно отдельно повторить только неудачные измерения сайта или эхо-сервиса.

**Рабочая ветка.** В «Результатах» [сравните ответы HTTPS-сервисов](target-health.md#confirm-a-service-recovery) в нескольких заданиях. После восстановления всех проверенных путей можно разрешить один прямой запрос к своему сервису. Сервис увидит ваш IP. При обрыве синхронизации [продолжите загрузку списка Decodo](provider-adapters.md#resume-an-interrupted-decodo-user-list) с тем же зашифрованным файлом и настройками, если сервер поддерживает диапазоны байтов.

**Рабочая ветка.** В [отчёте по сервису](target-health.md#did-the-service-recover-or-did-one-proxy-path-fail) можно отличить отказ одного прокси от общей ошибки HTTP. При `paths_recovered` можно [подтвердить восстановление](target-health.md#confirm-a-service-recovery) прямым запросом. Ваш сервис увидит ваш IP. Для [парной проверки IPv6](personal-history.md#recheck-selected-site-or-echo-results) откройте список неудачных измерений и повторите только выбранные.

**Рабочая ветка.** В разделе «Шлюз → Мои узлы» [сверьте до четырёх личных HTTPS-подписок](personal-nodes.md#check-private-https-subscriptions-in-desktop). У каждой свой файл, имя сервера и контрольная сумма. Для локального разбора замеров откройте [«Проверить доверие к выходам»](vpn-policy.md#check-the-same-files-in-desktop).

**Рабочая ветка.** Можно объединить до четырёх [своих HTTPS-подписок](personal-nodes.md#combine-private-https-subscriptions-in-the-cli). Для каждого дополнительного файла укажите `--add-subscription ФАЙЛ ХОСТ SHA256`. Перед подтверждением сверьте издателей и контрольные суммы. Для личных серверов MTProto можно [повторно проверить ответившие адреса](telegram-profile.md#check-responders-a-second-time-before-exporting) перед созданием QR-кодов.

**Рабочая ветка.** В разделе **Результаты** откройте историю неудачной проверки и [выберите сервис](target-health.md#check-one-selected-service). Перед прямым запросом сверьте точный адрес. Сервис увидит ваш IP. В разделе **Мои SSH-серверы** можно добавить в предпросмотр [расчёт расходов за месяц](ssh-port.md#from-desktop). Программа ничего не покупает.

**Рабочая ветка.** Для проверки своих узлов из нескольких файлов укажите [`node-port --conf ФАЙЛ --add-conf ФАЙЛ`](personal-nodes.md#combine-several-private-files-in-the-cli). Совпадающие подключения проверяются один раз. В **Результатах** для завершённого задания с прямой проверкой можно сравнить [ошибки сертификатов, соединения TLS и ответы HTTP](target-health.md#locate-an-https-failure-in-a-saved-job). В [Desktop](personal-nodes.md#combine-several-private-files-in-desktop) введите каждый дополнительный путь с новой строки. [Сравнение HTTPS](target-health.md#compare-https-paths-for-each-service) показывает результаты по каждому сервису и номер записи при сбое на одном пути.

**Рабочая ветка.** После прерывания повторите [тот же поиск](run-stream-recovery.md#поведение-после-возобновления). Если свежие замеры по-прежнему подтверждают цель `--want`, Workbench пропустит оставшиеся загрузки. При устаревших результатах сбор может продолжиться в исходных пределах. Для проверки сайта и эхо по IPv6 с сохранением прогресса [`--workers 2`](personal-history.md#resume-a-site-and-echo-check) запускает две строки параллельно.

**Рабочая ветка.** Чтобы [продолжить проверку сайта и эхо](personal-history.md#resume-a-site-and-echo-check), начните `ipv6-pair site` с `--checkpoint morning`. В течение часа укажите `--resume morning` с прежними параметрами и новым подтверждением. Выполненные измерения сохраняются. С теми же исходными данными [`ipv6-pair export --checkpoint morning`](personal-history.md#export-completed-site-and-echo-matches) выгружает готовые совпадения без сети.

**Рабочая ветка.** Для [проверки своих серверов MTProto](telegram-profile.md#check-your-own-mtproto-servers) выполните предпросмотр `telegram-profile --mtproto ФАЙЛ` и добавьте `--select TOKEN --check-mtproto --confirm --confirm-network`. Сервер увидит ваш IP. Проверяется только первый ответ. Для [личных ссылок](telegram-profile.md#import-your-own-mtproto-links) вместо параметра JSON используйте `--mtproto-links FILE`.

**Рабочая ветка.** В «Моих прокси» выберите до 20 строк, нажмите [«Проверить сайт и выход по IPv6»](personal-history.md#check-a-site-and-a-separate-ipv6-echo) и подтвердите оба адреса. Успешный ответ эхо-сервиса не доказывает доступность сайта. При [ошибке сертификата](error-messages.md) проверьте имя, часы и цепочку доверия.

**Рабочая ветка.** Для [сохранённых результатов](api.md#read-saved-private-matches) добавьте к `quick-find --cached-only` параметры `--sort latency --max-latency-ms 150`. В API им соответствуют `sort=latency` и `max_latency_ms=150`. Порог исключает записи без замера. Новых проверок нет. [Параллельные запросы](api.md#concurrent-latency-searches) с одинаковым ключом и параметрами могут использовать один проход при любом порядке выдачи, если `max_items` не меньше 400. Каждый запрос расходует квоту. Перед выдачей адресов API повторно проверяет доступ.

**Рабочая ветка.** В [поиске по коллекции](quick-find.md#только-готовые-проверки) выберите **«Только готовые проверки, сначала самые быстрые»**. Поиск работает без фонового обработчика. Перед копированием и выгрузкой приложение заново читает результаты. Если выборка изменилась, просмотрите её ещё раз. Укажите 120 в поле «Остаток срока действия больше (секунд)», чтобы видеть адреса с остатком больше двух минут. Панель убирает просроченные строки без сетевых запросов. Для замены запросите список заново.

**Рабочая ветка.** Для [поиска по стране в сохранённых результатах](quick-find.md#получить-только-готовые-результаты) API и CLI могут использовать дополнительный индекс без изменения результатов. [Отдельная проверка IPv6 через эхо-сервис](personal-history.md#check-a-site-and-a-separate-ipv6-echo) отличает семейство адресов выхода от результата запроса к сайту.

**Рабочая ветка.** Для своей страницы [сравните длину прямого ответа](target-health.md#measure-a-direct-response-body-once) с обрывом на проверяемом пути. После согласия выполняется один прямой GET вне прокси. Сохраняются счётчики и состояние чтения.

**Рабочая ветка.** В [Desktop](target-health.md#check-your-own-endpoint-once-in-desktop) откройте **Результаты → Ошибки локальных проверок → Проверить восстановление → Посмотреть условия измерения ответа**. Проверьте лимит в байтах и предупреждение о раскрытии прямого IP перед нажатием «Измерить напрямую один раз».

**Рабочая ветка.** В [истории проверок сервиса](target-health.md#compare-a-service-with-its-controls-and-follow-recovery) признак `path_interruption` отслеживает один выход даже после перестановки в очереди. Восстановление подтверждается, когда каждый путь получил больше байтов, чем при любом обрыве серии. Прямой HTTP 200 подтверждает только получение заголовков.

**Рабочая ветка.** Если передача обрывается на одинаковом объёме данных, [сопоставьте обрывы с лимитом клиента и контрольными запросами](target-health.md#interpret-failed-transfers). По одному размеру нельзя установить, кто закрыл соединение.

**Рабочая ветка.** В разделе «Источники → Галерея профилей проверки» выберите [профиль из одобренной main](gallery-bundle.md#community-desktop). Перед импортом сверьте хеш файла и параметры. При изменении ветки обновите список. Одобренное обновление сохраняет ID и историю.

**Рабочая ветка.** В разделе «Шлюз → Проверить настройку» можно [сверить измеренные выходы с локальным файлом PX10](connection-review.md#add-a-local-ip2proxy-snapshot). Нужна независимо полученная сумма SHA-256. Одна отметка из файла не приостанавливает подключение.

**Рабочая ветка.** При [проверке IP](connection-review.md#what-the-offline-check-covers) истёкшие или изменённые правилами отметки не подтверждают текущий риск. Даже сочетание двух признаков не доказывает использование вашего устройства посторонними.

**Рабочая ветка.** Для своего домена [сверьте адрес IPv6](personal-history.md#check-one-ipv6-destination-by-domain) перед проверкой списка. Системный DNS увидит имя цели. [Сравните сервис с контрольными запросами](target-health.md#compare-a-service-with-its-controls-and-follow-recovery), чтобы увидеть восстановившиеся подключения.

**Рабочая ветка.** Откройте [личный список Clash в JSON](personal-nodes.md#import-a-clash-or-mihomo-json-list) в разделе **Шлюз → Мои узлы**. Нужен только массив `proxies` с 1–8 согласованными записями. Неподдерживаемые параметры отклоняют весь список.

**Рабочая ветка.** Для [HTTPS-подписки с закреплённой суммой](personal-nodes.md#check-and-resume-a-pinned-subscription-in-memory) запустите `node-port --resumable`. Подтвердите просмотр и проверки отдельно. После прерывания используйте последнюю квитанцию в пределах исходных пяти минут.

**Рабочая ветка.** Для своего HTTPS-сервиса [выберите 2–8 личных узлов в нужном порядке](personal-nodes.md#choose-an-available-node-before-opening-one-port). Первый доступный узел должен пройти HTTPS-проверку до открытия порта. Из CLI можно [открыть порт из подписки в памяти](personal-nodes.md#open-a-local-port-from-a-subscription-without-saving-the-list), отдельно подтвердив две загрузки. Со свежей квитанцией [`--from-check RECEIPT --serve N`](personal-nodes.md#open-one-passed-row-from-a-fresh-cli-check) повторно проверяет все согласованные сервисы только для выбранного узла. Можно также [открыть список Clash YAML](personal-nodes.md#import-a-clash-or-mihomo-yaml-list), содержащий только согласованные узлы.

**Рабочая ветка.** В полной форме **Найти и проверить** теперь [проверяет адреса во время загрузки списков](run-stream-recovery.md#обычный-поиск-из-desktop). Чтобы продолжить сбор после остановки, снова нажмите **Найти и проверить** с теми же настройками. **Продолжить** проверяет только базу.

**Рабочая ветка.** Добавьте `--checkpoint morning` в предварительную и подтверждённую команды [проверки SSH](ssh-port.md#resume-an-interrupted-cli-batch). Для продолжения выберите `--resume morning` и подтвердите новый план. Прежние успехи сохраняют исходное время и не проверяются повторно. Укажите [`--exact`](ssh-port.md#keep-completed-failures-when-resuming-from-the-cli) с первого запуска, чтобы не повторять и завершённые ошибки. Выберите один или два потока через `--workers`.

**Рабочая ветка.** В [разделе «Мои серверы SSH»](ssh-port.md#save-and-resume-in-desktop) выберите «Сохранить ход проверки» и задайте имя. После перезапуска выберите «Продолжить проверку», укажите то же имя и порядок профилей. Подтвердите оставшиеся проверки.

**Рабочая ветка.** В разделе **Мои прокси → Мои серверы SSH** [выберите 2–8 сервисов](ssh-port.md#from-desktop) и подтвердите одну проверку HTTPS для каждого. Для своих узлов TLS в CLI начните с `node-port --resumable`, а после прерывания используйте [последнюю квитанцию](personal-nodes.md#continue-a-cli-check).

**Рабочая ветка.** После обрыва [обновления Decodo](provider-adapters.md#recovering-a-decodo-refresh) оставьте тот же сеанс разблокированным до следующей синхронизации. Чтобы повторно открыть список после импорта, [сохраните группу Scrapoxy](migration-from-scrapoxy.md#открытие-группы-после-перезапуска-desktop) в зашифрованном файле.

**Рабочая ветка.** В Desktop можно [сравнить оба семейства IP прокси](target-health.md#compare-ipv4-and-ipv6-proxy-paths) по нескольким заданиям. Чтобы проверить [несколько сохранённых SSH-профилей](ssh-port.md#check-several-saved-ssh-profiles), сначала просмотрите список сервисов в `ssh-port check-saved` и подтвердите выбор.

**Рабочая ветка.** Если ответ Webshare потерян, обновите список того же аккаунта и [сверьте последнюю замену в Desktop](provider-replacement.md#recover-a-lost-reply-in-desktop) по идентификатору завершённого задания. Эта операция только читает данные.

**Рабочая ветка.** Если ответ о замене Webshare потерян, обновите список того же аккаунта и [сверьте задание](provider-replacement.md#recover-a-lost-queue-reply). При обрыве сверки домашнего адреса можно [повторить только чтение](provider-allowlist.md#retry-verification-on-an-unstable-connection).

**Рабочая ветка.** Для [обслуживания Webshare в терминале](provider-allowlist.md#resume-matching-checks-in-the-terminal) укажите `--resume-polls` и `--stable-polls N` уже при первом запуске. После перезапуска проверьте сохранённый счётчик и подтвердите план заново. В [Desktop](provider-allowlist.md#resume-matching-checks-in-desktop) перед первым запуском включите «Сохранять совпадения при паузе или перезапуске». После перезапуска просмотрите и подтвердите счётчик и точный план заново. Автоматического переноса при открытии нет.

**Рабочая ветка.** Если сервис запросил паузу, позже [продолжите незавершённые проверки](personal-check-performance.md). Программа перестаёт ждать DNS и TCP. Системный запрос DNS может ещё выполняться. В **Моих прокси** [выберите строки по истории выходов](personal-history.md#select-rows-by-exit-history-for-another-check) для нужного профиля и периода. Проверьте выделение перед запуском.

**Рабочая ветка.** Сравните [пути к IPv4- и IPv6-прокси](target-health.md#compare-ipv4-and-ipv6-proxy-paths) по завершённым заданиям. Для локальной оценки VPN [добавьте прежние измерения](vpn-policy.md#include-earlier-measurements-in-a-review) в той же сети.

**Рабочая ветка.** Если к первому адресу [личного прокси](personal.ru.md#если-нет-маршрута-по-ipv4-или-ipv6) нет маршрута, программа может один раз попробовать другое семейство IP. Оба адреса должны пройти проверку по вашим правилам. При ошибке авторизации или таймауте повтора нет.

**Рабочая ветка.** При одинаковом ответе **HTTP 502, 503 или 504** [сравнение заданий](target-health.md#identify-a-gateway-error-when-the-direct-check-covered-another-service) показывает номер сервиса. Если прямой запрос проверял другой сервис, причина остаётся неизвестной. Проверьте работу нужного сервиса перед удалением адресов.

**Рабочая ветка.** Для домашнего плана Webshare можно [потребовать 3–10 одинаковых наблюдений](provider-allowlist.md#wait-for-a-stable-home-connection) перед переносом доступа. Незнакомый IP останавливает выполнение. До подтверждения уточните права и стоимость.

**Рабочая ветка.** В Desktop можно [просмотреть и импортировать несколько подписанных профилей](asset-catalog.md#import-selected-profiles-in-desktop) одной операцией. Для замены адресов [сохраните очередь Webshare](provider-replacement.md#work-through-a-webshare-queue-in-desktop). Самостоятельно проверьте стоимость и подтвердите каждую необратимую замену отдельно. При потере ответа сначала уточните состояние заявки.

**Рабочая ветка.** В **Результатах** сравните задания, чтобы [отличить сбой DNS от потери связи](target-health.md#distinguish-dns-failures-from-connection-loss). Нужны две независимые прямые проверки в течение минуты. Перед изменениями повторите устаревшие замеры.

**Рабочая ветка.** При переносе из Scrapoxy можно [приостановить отсутствующую запись или вернуть прежний срок](migration-from-scrapoxy.md#приостановка-отсутствующей-записи-и-возврат-срока). Для Webshare [составьте очередь замен](provider-replacement.md#work-through-a-webshare-queue) и подтвердите каждую отдельно. При перебоях [дождитесь стабильного домашнего IP](provider-allowlist.md#wait-for-a-stable-home-connection).

**Рабочая ветка.** В CLI можно [установить сразу несколько подписанных профилей](asset-catalog.md#install-selected-profiles-offline). Если проверки завершились ошибкой, [сравните результаты DNS и соединения](target-health.md#distinguish-dns-failures-from-connection-loss) и уточните давность последнего замера.

**Рабочая ветка.** [Временный сервер IPv4 и IPv6](personal-history.md#run-the-temporary-family-echo-on-your-server) возвращает семейство адреса, которое видит в TCP-соединении. [Проверка Browser Use](mcp-status.md#browser-use) открывает одну свою страницу через одобренный личный порт.

**Рабочая ветка.** В **Результатах** [включите последние проверки личных узлов](personal-nodes.md#see-live-results-and-continue-a-stopped-check). Если проверка прервалась, сверьте незавершённые строки в шлюзе. Для длинного задания [посмотрите охват прямого контроля](control-intervals.md). Для повторной проверки списка [сверьте все совпавшие записи Scrapoxy](migration-from-scrapoxy.md#повторная-проверка-совпавших-записей).

**Рабочая ветка.** При долгой проверке можно [сохранить один прямой контроль](target-health.md#capture-a-control-during-a-long-check) своего сервиса. Запрос раскрывает ваш прямой IP. Отдельный результат относится только к подходящему интервалу очереди.

**Рабочая ветка.** В окне «Сравнить всё задание» выберите [«Сравнить подключение в сохранённых заданиях»](target-health.md#check-whether-connectivity-returned), чтобы узнать, восстановилась ли связь. Если ваш HTTPS-сервис возвращает IP клиента, в «Моих прокси» [сравните семейства выхода и цели](personal-history.md#compare-exit-and-target-families-in-one-run) и отфильтруйте результаты по обоим.

**Рабочая ветка.** В разделе «Результаты → Ошибки локальных проверок» выберите [«Сравнить всё задание»](target-health.md#read-the-overall-diagnosis). Если отказал один путь, откройте его историю из сводки. При [переносе из Scrapoxy](migration-from-scrapoxy.md#сверка-и-повторный-перенос) сверьте новые записи и выбранные изменения паролей вместе.

**Рабочая ветка.** [Сравните IPv4 и IPv6 в Desktop](personal-history.md#check-both-families-in-desktop) для одного HTTPS-домена. Для проверки VPN выберите [файл независимых замеров WebRTC](vpn-leaks.md#use-an-updating-webrtc-file). При нехватке данных отчёт останется неполным.

**Рабочая ветка.** [Обновляйте записи из файла IPRoyal](personal.ru.md) или [сравнивайте показания Decodo](provider-invoice.md#compare-two-saved-decodo-readings). Команда [ipv6-pair](personal-history.md#run-both-checks-now-from-the-cli) проверяет один HTTPS-сайт по двум принадлежащим вам адресам IPv4 и IPv6.

**Рабочая ветка.** В «Источниках» [подключите Decodo Residential](provider-adapters.md#decodo-residential) или [замените выбранные пароли из списка Scrapoxy](migration-from-scrapoxy.md#сверка-и-повторный-перенос). При [нехватке ресурсов устройства](personal-history.md#when-a-manual-check-stops-on-this-device) незавершённые проверки останутся в очереди. Если прервалась [потоковая проверка из CLI](run-stream-recovery.md#очередь-cli-и-повторный-запуск-pipeline), повторите прежнюю команду.

**Рабочая ветка.** При [повторном переносе из Scrapoxy](migration-from-scrapoxy.md#сверка-и-повторный-перенос) можно выбрать одну запись и подтвердить замену пароля. Результат проверки сбрасывается. Отдельная [команда замены Webshare](provider-replacement.md#submit-one-included-webshare-replacement) необратимо меняет адрес у провайдера и расходует одну замену. Перед применением сверьте условия и остаток квоты.

**Рабочая ветка.** [Проверки по расписанию](personal-schedule.md#continuing-a-scheduled-check) сохраняют очередь до отправки запросов. Таймаут без достаточных данных и [ответ сайта внутри TLS](personal-history.md) не считаются ошибкой пароля прокси. При потере ответа Webshare [сверьте результат на следующем опросе](provider-allowlist.md#verify-a-lost-reply-on-the-next-poll).

**Рабочая ветка.** [Выберите подписанные источники и правила](asset-catalog.md#select-signed-sources-and-checks) для `run --source-bundle @signed --check-bundle @signed`. После паузы [возобновите то же задание](run-stream-recovery.md#поведение-после-возобновления), чтобы использовать уже полученные адреса. Для [сравнения отказов](target-health.md#compare-recovery-with-other-addresses) укажите номер записи и параметры `service-evidence --recovery --peers`.

**Рабочая ветка.** [Закрепите IPv6-адрес цели](personal-history.md#use-a-fixed-ipv6-address-for-your-https-domain), сохранив имя HTTPS-сервиса. Для своих записей доступны [продолжение загрузки Webshare по расписанию](provider-adapters.md#resume-an-interrupted-webshare-list) и [импорт Scrapoxy Proxy List](migration-from-scrapoxy.md#scrapoxy-proxy-list).

**Рабочая ветка.** Если ограниченная очередь не дала нужного числа адресов, [продолжите со следующего адреса](quick-find.md#продолжить-со-следующего-адреса-в-desktop). Лимиты остаются общими. При неполных ответах [сопоставьте объёмы загрузки до обрыва](target-health.md#compare-interrupted-downloads).

**Рабочая ветка.** Если найдено меньше нужного, [продолжите ограниченный план](quick-find.md#продолжить-после-недобора) с `--advance JOB_ID`. [Ручная проверка](provider-limits.md#remember-a-limit) распределяет места между провайдерами. В Desktop можно [сравнить всё задание](target-health.md#compare-the-whole-saved-job), [сопоставить замену с заявкой](provider-replacement.md#match-a-completed-replacement-in-desktop) и [сверить прерванный перенос домашнего адреса](provider-allowlist.md#verify-an-interrupted-home-move).

**Рабочая ветка.** Для [подписанного запроса](owner-fetch.md#identify-the-proxy-for-one-delivery) параметр `PROXY_WORKBENCH_FETCH_UPSTREAM=1` разрешает получить точный адрес прокси по сессии и ID доставки в течение 120 секунд. Храните сессию в секрете. В POSIX добавьте `--include-upstream` к `owner-har --session-file FILE` с обычными параметрами порта и файла заголовка. Программа покажет адрес прокси в терминале без нового обращения к сайту.

**Рабочая ветка.** После синхронизации [сопоставьте замену](provider-replacement.md#match-a-completed-replacement-in-the-cli) с прежней заявкой. Отметка остаётся локальной. При жалобе на обрыв [запросите диагностику](owner-fetch.md#check-the-reported-route), чтобы отличить обращения по разным запускам порта.

**Рабочая ветка.** [Продолжите загрузку Webshare](provider-adapters.md#resume-an-interrupted-webshare-list) с сохранённой страницы или [сверьте перенос домашнего IP](provider-allowlist.md#verify-an-interrupted-home-move) после потери ответа. После [импорта Scrapoxy](migration-from-scrapoxy.md#проверка-новых-записей) выберите новые записи перед запуском. Команда [service-evidence --batch](target-health.md#compare-the-whole-saved-job) сопоставляет сбои по всей очереди без повторных запросов.

**Рабочая ветка.** В «Моих прокси» отметьте нужные строки и [сравните IPv4 и IPv6](personal-history.md#compare-ipv4-and-ipv6) по двум сопоставимым профилям HTTPS. Для удалённой записи откройте [«Историю заявок»](provider-replacement.md#follow-up-in-desktop). Выберите исходного провайдера и период. По исчезновению записи нельзя подтвердить замену.

**Рабочая ветка.** В настройках Webshare [создайте план домашних IP](provider-allowlist.md#create-a-home-plan-in-desktop). Сверьте привязку, свои 2–8 адресов, срок и число переносов. Сохранение плана не запускает его.

**Рабочая ветка.** При недавней ошибке [посмотрите условия прямой проверки](target-health.md#check-your-own-endpoint-once-in-desktop). Сверьте адрес и подтвердите владение. Это действие раскрывает прямой IP и включает запросы DNS и отдельную проверку TCP. Замер должен завершиться в течение 60 секунд после исходной проверки.

**Рабочая ветка.** Для [отдельной прямой проверки](target-health.md#pair-a-saved-direct-control) вскоре после завершения задания запустите `diagnose control` с теми же настройками профиля и цели. Запросы пойдут напрямую. Сохранённое сравнение поможет отличить отказ сервиса от сбоя на выбранном пути. При нехватке или противоречии данных причина останется неизвестной.

**Рабочая ветка.** В [настройках Webshare](provider-allowlist.md#run-a-home-plan-in-desktop) сверьте свой план домашних адресов и запись системного хранилища. Перед запуском подтвердите адреса и срок сопровождения. Пауза завершает текущий запуск. Отзыв также запрещает повторно использовать этот план.

**Рабочая ветка.** В разделе **Результаты → Ошибки локальных проверок** выберите завершённое задание и нажмите [«Проверить восстановление»](target-health.md#local-job-failures) в нужной строке. Видны и последующие проверки того же пути. Промежуток между проверками не доказывает длительность или причину сбоя.

**Рабочая ветка.** Для [продолжения проверки по расписанию](personal-schedule.md#continuing-a-scheduled-check) откройте зашифрованный файл, выберите те же записи, профиль и интервал. Повторно подтвердите план и при необходимости требование доверенной сети. Срок ожидания сервиса сохраняется.

**Рабочая ветка.** Для [импорта подписанного профиля в Desktop](asset-catalog.md#import-one-profile-in-desktop) проверьте пакет, откройте предпросмотр и подтвердите импорт в течение двух минут. Перед запуском проверки выберите добавленный профиль.

**Рабочая ветка.** В «Моих прокси» [отберите IPv6](personal-history.md#ipv6-for-a-selected-target) отдельно для выхода и для цели. Можно потребовать два недавних подтверждения. В [панели замен](provider-replacement.md#estimate-one-replacement-in-desktop) выберите тариф и подтвердите расчёт для одной подходящей записи. Для поданных заявок доступна [повторная сверка](provider-replacement.md#follow-up-in-desktop). Расчёт не отправляет заявку на замену.

**Рабочая ветка.** Для [проверки IPv6 конкретной цели](personal-history.md#ipv6-for-a-selected-target) выберите профиль. Отметка требует успешной проверки HTTPS с явным IPv6-адресом. Семейство IP выхода показано отдельно.

**Рабочая ветка.** В разделе «Источники и свои списки» откройте [Подписанные пакеты данных](asset-catalog.md#review-a-local-release-in-desktop). Укажите доверенный открытый ключ, версию и SHA-256 манифеста. Проверка не запускает импорт.

**Рабочая ветка.** Для [установки одного подписанного профиля проверки](asset-catalog.md#install-one-verified-profile-offline) просмотрите каталог и целевую базу в CLI. Подтвердите полученный хеш установки. Новый профиль останется неактивным до явного выбора.

1. Возьмите собственный список. В «Источниках» добавьте адрес без пароля. Для записей с логином и паролем используйте [«Мои прокси» в рабочей ветке](personal.ru.md).
2. Во вкладке проверки выберите свой HTTPS-сайт или страницу, которую вам разрешено проверять. Укажите ожидаемый код. Если сайт отвечает кодом 200 даже при ошибке, добавьте короткий фрагмент текста, характерный для успешного ответа.
3. Запустите проверку. Откройте **Результаты → Свежие** и разверните одну строку. Убедитесь, что получен нужный ответ сайта. Самого факта соединения недостаточно.
4. Скопируйте подходящий адрес или выгрузите список. Если результатов мало, сначала посмотрите причины отказов и фильтр стран.

![Статусы и задержки в таблице результатов](assets/screenshots/ru/results-dark.png)

Для локального списка без паролей можно использовать терминал. Замените имя файла и URL на свои. Команда создаст отдельную папку данных.

```sh
proxy-workbench run --no-sources --input ./my-proxies.txt --url https://example.org/health --data ./my-run
```

**Рабочая ветка.** [Быстрый поиск](quick-find.md) учитывает свежие результаты личной коллекции. Если сохранить план, после обрыва можно продолжить прежнюю очередь.

Для своего сайта [сверьте сохранённые текст и JavaScript](integrity.md#check-both-saved-files-in-one-run) через `proxy-workbench integrity-pair`. В выборку `--matched-only` попадут строки с двумя совпадениями. Если загрузка Webshare прервалась, [возобновите обновление](provider-adapters.md) перед сверкой числа доступов.

Для регулярной проверки [сохраните два файла в личном профиле](integrity.md#check-a-saved-pair-with-a-personal-profile) и подтвердите имя своего сервера. Для каждого адреса профиль может выполнить до двух дополнительных запросов GET. При недоступности эталона результат сравнения останется неподтверждённым.

**Рабочая ветка.** В [результатах](integrity.md#filter-saved-checks) фильтр «Только честные» показывает свежие совпадения с эталоном. Чтобы увидеть отклонённую строку, выберите расхождения или незавершённые сравнения и откройте «Ошибки локальных проверок». Расхождение возможно и при обновлении файла на самом сайте.

**Рабочая ветка.** Если проверка своего источника прервалась, [продолжите прежнюю выборку](source-proposal.md#continue-or-reuse-a-saved-sample). При повторном импорте [сверьте файл с записями Scrapoxy](migration-from-scrapoxy.md#сверка-и-повторный-перенос) и добавьте только новые. Для [мониторинга Webshare](provider-allowlist.md#resume-after-a-restart) после перезапуска укажите прежний файл `--watch-state`.

**Рабочая ветка.** В «Мои прокси → Проверки и профили» можно [сделать пару эталонов основной](integrity.md#default-pair-for-new-personal-checks). Для новых проверок того же сервиса появятся оба адреса. Отключите пару для одной проверки или сбросьте выбор в профиле. Действующие расписания не меняются.

**Рабочая ветка.** Если проверка должна идти только в одной сети, [ограничьте личное расписание на час](trusted-networks.md#limit-an-existing-personal-schedule-to-one-network). При потере доверия планировщик остановит его проверку. Ручной запуск и другие расписания останутся доступны. Для [порта одного устройства](trusted-networks.md#pause-a-personal-gateway-when-the-network-changes) можно отдельно разрешить паузу при смене сети и возобновление после возврата. Пауза с телефона остаётся в силе. В Linux при смене интерфейса Ethernet или IP шлюза проверка приостанавливается даже при прежнем MAC.

**Рабочая ветка.** Если несколько личных прокси подряд перестали отвечать, проверьте сеть и [продолжите незавершённые проверки](personal.ru.md#как-продолжить-прерванную-проверку). Чтобы оценить устойчивые отказы, запустите [предпросмотр возможных замен](provider-replacement.md#run-the-preview) без обращения к поставщику.

**Рабочая ветка.** Если HTTPS-сервис за минуту трижды вернул один и тот же код 502 или 504 через разные хосты, ручная проверка приостановится и сохранит очередь. Проверьте сервис и [продолжите вручную](personal.ru.md#как-продолжить-прерванную-проверку). По этим ответам нельзя точно установить причину.

**Рабочая ветка.** После обрыва [возобновите Webshare](provider-adapters.md#resume-an-interrupted-webshare-list), когда провайдер разрешит следующий запрос. В «Моих прокси» [просмотрите кандидатов на замену](provider-replacement.md#review-in-desktop) и [сверьте уже поданную заявку](provider-replacement.md#follow-up-on-submitted-requests). Просмотр не отправляет заявку провайдеру. Из [сверки Scrapoxy](migration-from-scrapoxy.md#сверка-и-повторный-перенос) можно выбрать сохранённый доступ для ручной смены пароля.

**Рабочая ветка.** Для одной IP-привязки Webshare [укажите свои разрешённые домашние адреса](provider-allowlist.md#maintain-approved-home-addresses) в закрытом файле. Проверьте план до включения. Неизвестный адрес останется без допуска. Локальный отзыв не отменяет уже отправленный запрос.

**Рабочая ветка.** Если один статический адрес Webshare отказал в подключении по TCP, после проверки записи можно [запросить предварительный расчёт замены](provider-replacement.md#check-one-address-with-webshare). Команда отправит только пробный запрос. При потере ответа сверьте состояние в кабинете провайдера.

**Рабочая ветка.** Для порта устройства теперь можно выбрать несколько [доверенных сетей](trusted-networks.md#pause-a-personal-gateway-when-the-network-changes). Автоматический возврат разрешите только в нужных сетях. Ручная остановка остаётся в силе.

**Рабочая ветка.** При [продолжении проверки](run-stream-recovery.md#очередь-cli-и-повторный-запуск-pipeline) сохраняйте прежние параметры. Полностью обработанные источники пропускаются. Для [переноса одной привязки Webshare](provider-allowlist.md#schedule-one-approved-move) проверьте снимок и подтвердите конкретный адрес.

**Рабочая ветка.** Разберите [обрывы и восстановление](target-health.md#follow-one-address-through-earlier-jobs) командой `service-evidence --data ./data --item 1 --recovery`. Укажите номер нужной строки. Наблюдений на одном пути недостаточно для подтверждения сбоя сервиса.

**После 3.2.0, в исходниках.** В разделе «Мои прокси» отметьте строки и откройте [«История IPv6 для сайта и выхода»](personal-history.md#compare-saved-site-and-exit-checks). Выберите сайт, при необходимости профиль эхо-сервиса и период в 24 часа или семь дней. Отсутствие замера показано отдельно от неудачной проверки. Совпадение замеров двух профилей в пределах часа не доказывает, что они прошли по одному маршруту.

В [календаре провайдеров](provider-adapters.md#retry-failed-accounts) можно повторить неудачные чтения до закрытия сеанса. Если Webshare не вернул ответ, [проверьте очередь](provider-replacement.md#recover-a-lost-reply-in-desktop) перед новой заменой. При смене сети сначала [сверьте уже начатый перенос](provider-allowlist.md#verify-after-a-home-network-switch). Чтобы снова открыть [завершённый отчёт о личных узлах](personal-nodes.md#resume-a-named-cli-check), укажите `node-port --resume NAME` с прежними параметрами. Для сверки содержимого подписки всё ещё нужно согласие.

<a id="gateway"></a>

## Подключить приложение к шлюзу

**3.2.0.** Для [Hiddify на Android](hiddify-android.md) выдайте ссылки в Base64. На странице приглашения выберите **Hiddify · Android**, проверьте подписку и нажмите **Открыть в Hiddify**. Перед подтверждением сверьте адрес сервера. Чтобы получить изменения, нажмите **Update profile** в приложении. Для [FlClash](flclash-android.md) выберите Clash. Оба приложения сохраняют последнюю копию профиля после отзыва ссылки. [Сверьте активацию и получение](device-invite.md#как-читать-проверку-подключения) по отдельности. На Mac [проверьте маршруты приложений](app-routes.md#проверка-на-своём-mac) командой `app-routes check-mac --data ./data`.

**Восстановление в 3.2.0.** [Сверьте план восстановления системного прокси](system-proxy.md#review-recovery-on-macos-and-windows), затем подтвердите его. При ошибке службы Windows 1067 можно [повторно запустить установленный туннель](vpn-windows-service.md#restart-after-an-unexpected-service-exit), сохранив защиту сети. Перед обновлением прежней службы прочитайте предупреждение о переходе.

**3.2.0.** Для [восстановления именованной проверки в Desktop](personal-nodes.md#resume-a-named-check-in-desktop) укажите прежние файлы и цели, затем подтвердите доступ. В настройках VPN нажмите «Обновить» и [«Сверить исходные выходы»](vpn-personal.md#review-a-subscriptions-original-exits) у подписки. Проверьте выбранные записи в «Моих прокси». В [sing-box для Android](vpn-subscription.md#refresh-a-remote-profile-in-sing-box-for-android) задайте интервал в приложении. Отзыв ссылки не удаляет прежнюю загрузку. В Linux можно [приостановить один порт модема](trusted-networks.md#resume-a-reviewed-port-after-a-brief-interruption) при кратковременном обрыве.

**3.2.0.** При [продолжении проверки узла](personal-nodes.md#resume-at-the-next-service) работа начинается с первого неподтверждённого сервиса. Можно [проверять до восьми своих сервисов по файлам и подпискам вместе](personal-nodes.md#mix-files-and-subscriptions-in-desktop). Перед открытием порта все цели проверяются заново. Чтобы использовать [один профиль из проверенной группы SSH](ssh-port.md#open-one-port-from-a-finished-group), просмотрите параметры и подтвердите подключение. В отдельном Android-клиенте можно [выбрать приложения на один сеанс](personal-vpn-android.md#choose-apps-for-one-session). Остальные приложения используют обычную сеть. После восстановления связи [отложенные запросы DNS](personal-vpn-android.md#verification-scope) могут дойти через одобренный сервер даже после тайм-аута. Если Android сообщает, что сетью по умолчанию стал сам VPN, Workbench [проверяет доступную сеть](personal-vpn-android.md#on-the-phone) перед подключением. В терминале [сохраните ход работы](personal-nodes.md#resume-a-named-cli-check) через `--checkpoint morning` и продолжите через `--resume morning` в пределах исходных пяти минут.

**3.2.0.** В «Личных узлах» доступен импорт [списка выходов sing-box](personal-nodes.md#import-a-sing-box-json-list). На [Android](personal-vpn-android.md#switch-servers-without-disconnecting) выберите сервер и подтвердите переход. При неудачной проверке трафик блокируется до ручного повтора или отключения.

**Рабочая ветка.** На Android после отключения можно [сделать сервер первым или исключить его](personal-vpn-android.md#edit-the-saved-pool). На Mac [сохраните подключения IKEv2 под разными именами](personal-vpn-macos.md#switching-connections) и примените выбранное в macOS перед подключением.

**Рабочая ветка.** В Android перед подключением можно выбрать [«Только на мобильной сети»](personal-vpn-android.md#pause-on-wi-fi). На **любом** Wi-Fi трафик защищаемых приложений блокируется. Для приглашённого устройства [сравните две проверки тех же портов](vpn-share-tls.md#check-up-to-three-ports-on-the-same-server), чтобы увидеть изменения связи. В Android нажмите [«Проверить пул без VPN»](personal-vpn-android.md#check-the-pool-before-connecting), затем «Проверить все». Можно выбрать первый сервер с подтверждённым ответом DNS. Для запуска VPN нажмите «Подключить» отдельно.

**Рабочая ветка.** В разделе «Шлюз → Личные узлы» [проверьте файлы и подписки вместе](personal-nodes.md#mix-files-and-subscriptions-in-desktop). В «Источниках» откройте настройку VPN и [сравните версии клиентов](vpn-subscription.md#in-desktop) с `server.json`. В Linux можно [вместе запустить проверенные порты USB-модемов](trusted-networks.md#start-reviewed-ports-together).

**Рабочая ветка.** [Запустите свой сервис по сохранённому профилю SSH](ssh-port.md#use-one-saved-ssh-profile-for-hosting) или [проверьте локальные файлы вместе с личной подпиской](personal-nodes.md#mix-files-and-subscriptions-in-the-cli). Для одной проверки по USB можно [временно пробросить порт Android](personal-vpn-android.md#check-with-a-temporary-usb-forward) на разрешённом устройстве.

**Рабочая ветка.** После потери связи [VPN на Android](personal-vpn-android.md#on-the-phone) сохраняет маршруты до повторной проверки сети. [Приложение для Mac](personal-vpn-macos.md#retry-once-after-sleep-or-network-loss) может один раз повторить подключение с вашего согласия. В перерыве на Mac возможен обычный выход в сеть. В Linux [сверьте USB-модемы](trusted-networks.md#check-several-usb-slots-before-starting-ports) перед запуском отдельных портов.

**Рабочая ветка.** При нестабильной связи укажите [число попыток SSH](ssh-port.md#retry-a-failed-tcp-connection) до подтверждения профилей. Повторяется только начальное подключение по TCP. В [квитанции DNS](vpn-subscription.md#follow-up-on-partial-delivery) посмотрите, каким устройствам ещё нужно обновить подписку.

**Рабочая ветка.** Для двух временных входов к одному сервису на своём сервере Linux [откройте предпросмотр `ssh-port host`](ssh-port.md#start-a-temporary-private-server). Перед передачей сверяйте ключ хоста и порты. Подписка HTTPS и QR-код дают доступ. Оставьте команду открытой на время работы.

**Рабочая ветка.** Чтобы проверить свой HTTPS-сервис через мобильную сеть телефона, откройте [**Мобильный прокси по USB**](personal-vpn-android.md#mobile-proxy-over-usb) в тестовом клиенте Android. Сверьте домен, IPv4 и условия тарификации. Команда [`trusted-networks android-usb`](personal-vpn-android.md#verify-a-forward-from-the-computer) проверяет существующий проброс и отправляет один HTTPS-запрос HEAD. После работы остановите сеанс на телефоне и снимите проброс ADB.

**Рабочая ветка.** В Linux можно открыть [отдельный локальный порт HTTPS для каждого активного USB-модема](trusted-networks.md#run-a-private-https-port-per-usb-modem). Сверьте номер модема, имя и IPv4 своего сервиса. Порт требует пароль. Для него задаются срок и общий лимит байтов. Оператор может тарифицировать трафик.

**Рабочая ветка.** После замены паролей из импортированного списка [восстановите привязки клиентов](migration-from-scrapoxy.md#восстановление-привязок-после-замены-паролей) и заново проверьте клиентов перед открытием порта. Для локальных подписок [проверка доставки настроек DNS](vpn-subscription.md#check-delivery-of-the-approved-dns-revision) показывает, какие профили сервер отправил целиком с одобренной редакцией.

**Рабочая ветка.** В настройках VPN можно [проверить сразу несколько профилей устройств](vpn-subscription.md#watch-several-device-refreshes-together). Выберите от 2 до 32 активированных ссылок и обновите подписки на устройствах. Владелец увидит, какие файлы отправлены целиком. Импорт проверьте на самом устройстве. Для проверки нескольких комплектов перед передачей повторите [`--recheck-bundle КАТАЛОГ SHA256`](device-bundle.md#recheck-several-saved-bundles-offline) с утверждённой контрольной суммой каждого каталога.

**Рабочая ветка.** Чтобы заново открыть [сохранённый порт Scrapoxy](migration-from-scrapoxy.md#возобновление-работы-клиентов-после-перезапуска), выберите сохранённый профиль HTTPS с определением страны. Нажмите **Перепроверить сохранённых клиентов**. Подтвердите порт и выдачу новых паролей отдельно после успешной проверки всех назначенных записей и стран.

**Рабочая ветка.** Для подписанного GET к своей странице [разрешите две группы без общих адресов](owner-fetch.md#allow-a-second-listener-before-connect). При наличии `failover_group` и разрешённого повтора второй порт используется только при сбое подключения TCP до CONNECT. При отказе сервиса запрос завершается. Для отдельно сохранённой сессии можно [посмотреть IP по данным сайта](owner-fetch.md#read-the-service-ip-alongside-the-proxy) или [сообщить об отказе](owner-fetch.md#pause-a-reported-proxy-for-your-own-service) без нового GET. Чтобы Playwright или Scrapy могли [сообщить о совпадении с образцом отказа](clients.md#report-a-signed-service-refusal), запросите заголовки маршрута и не передавайте квитанцию посторонним.

**Рабочая ветка.** В разделе [«Мои узлы»](personal-nodes.md#open-a-subscription-port-in-desktop) выберите «Открыть порт по HTTPS-подписке». Подтвердите первую загрузку, сверьте строки, подтвердите повторную загрузку и открытие порта. Для семейной подписки [проверяйте время полной отправки](vpn-subscription.md#check-which-file-was-sent) отдельно от импорта на самом устройстве.

**Рабочая ветка.** Для [возобновления работы клиентов](migration-from-scrapoxy.md#возобновление-работы-клиентов-после-перезапуска) подтвердите порт, привязки и страны заново. Передайте клиентам новые пароли. Для разбора перезапуска туннеля Linux используйте [`vpn-policy linux-status`](vpn-linux-status.md#read-the-recovery-timeline).

Откройте «Шлюз», включите локальный порт и скопируйте адрес. Укажите его в настройках прокси нужной программы. Обычно это `http://127.0.0.1:8899` или `socks5h://127.0.0.1:8899`. Используйте порт, который показывает приложение. Оставьте доступ из локальной сети выключенным, если вам не нужно подключать другие устройства.

Откройте свою страницу из подключённой программы. Если браузер не подключается, убедитесь, что шлюз запущен и есть хотя бы один свежий адрес. При остановке верните прежние настройки браузера. Для конфиденциальных данных используйте только доверенные выходы.

**Рабочая ветка.** На Mac команда [app-routes run-mac](app-routes.md#запуск-из-командной-строки-на-mac) проверяет профиль с системным curl или nc. В Linux заново создайте и установите комплект служб, чтобы [обнаруживать смену адресов без переподключения](vpn-linux-tun.md#address-changes-without-a-new-activation).

**Рабочая ветка.** В разделе «Мои узлы» можно [проверить несколько HTTPS-сервисов](personal-nodes.md#check-several-services-on-the-same-node). Введите до восьми имён через запятую без пробелов. Порт откроется после успеха всех проверок. Для раздельного TUN укажите IPv4 в том же порядке.

**Рабочая ветка.** На общем порту после переноса выберите [«Перепроверить этот выход»](migration-from-scrapoxy.md#разные-клиенты-на-одном-защищённом-порту), чтобы подтвердить исходную страну перед новыми подключениями. В Linux можно [сверить модем с активным портом](trusted-networks.md#check-an-active-usb-modem-on-linux) без переподключения.

**Рабочая ветка.** Для [личных узлов QUIC](personal-nodes.md#use-a-private-quic-server) нужен UDP до сервера. Для приложений остаётся TCP 443. Если в Linux используется Wi-Fi с DHCP, [заново сформируйте и установите комплект служб](vpn-linux-tun.md#dhcp-sleep-and-portal-sign-in-in-one-session), чтобы учитывать смену адреса при прежнем шлюзе.

**Рабочая ветка.** При [сопровождении списка IP провайдера](provider-allowlist.md#retry-verification-on-an-unstable-connection) параметр `--retry-reads` позволяет повторить прерванное чтение. Изменение плана останавливает проверку без новой записи.

**Рабочая ветка.** Для [корпоративного прокси с Kerberos в Linux](corporate-pac.md#pac-gateway) подтвердите сумму PAC. Перед разрешением всех подходящих имён HTTPS проверьте маршрут и прямые исключения. При ошибке входа запрос блокируется.

**Рабочая ветка.** В Linux с NetworkManager можно [ограничить порт с лимитом трафика текущим мобильным подключением](trusted-networks.md#return-on-mobile-data-and-pause-at-home-on-linux). Автовозврат требует отдельного согласия. Если включено [восстановление туннеля Linux](vpn-linux-tun.md#recover-after-a-network-change), служба также замечает пробуждение по счётчику сна ядра, когда он доступен. Для [роуминга в одной сети](vpn-linux-tun.md#wi-fi-roaming-with-an-active-linux-tunnel) нужен заново сформированный и установленный комплект с `--pause-on-portal`.

**Рабочая ветка.** На Mac [профиль для дочерних программ](app-routes.md#файл-desktop-на-mac) использует проверку процесса и сокета. Встроенное правило Mihomo по имени процесса на испытанном Mac не сработало.

**Рабочая ветка.** После [обновления подписки Hiddify](vpn-subscription.md#check-an-import-in-hiddify) сверьте список внутри клиента. Даже успешная команда может вернуть прежний профиль из кеша. Перед включением системного туннеля изучите [ограничения восстановления в Linux](vpn-linux-tun.md#five-consecutive-core-crashes-on-a-protected-gateway).

**Рабочая ветка.** Для своего сервера IKEv2 на Mac [проверьте отдельное приложение Personal VPN](personal-vpn-macos.md#use-a-signed-app) командой `host-vpn personal --app PATH --team-id TEAM`. Нужна сборка с разрешением Apple. Чтобы остановить туннель, нажмите **Отключить** до закрытия окна.

**Рабочая ветка.** Откройте сохранённую группу Scrapoxy из зашифрованного файла и [назначьте клиентам разные доступы](migration-from-scrapoxy.md#разные-клиенты-на-одном-защищённом-порту). Номер порта общий, у каждого клиента свои временные логин и пароль. При отказе доступ не переключается.

**Рабочая ветка.** Можно [проверить работающий сервер Mihomo в изолированной Linux](device-bundle.md#send-a-test-through-the-running-server) и [передать проверенный региональный DNS в локальную подписку](vpn-subscription.md#deliver-a-measured-regional-dns-revision-to-local-mihomo). При изменении выбора DNS повторите замер и подтверждение.

**Рабочая ветка.** В [настройках Kerberos для Windows](corporate-pac.md#windows-kerberos-в-desktop) включите взаимную проверку до сверки корпоративного прокси. Для нового [сеанса SOCKS5 UDP](personal.ru.md#socks5-udp-для-одного-сервиса) нужен свежий замер, даже если на экране остался предыдущий результат.

**Рабочая ветка.** При обрыве во время подтверждённой передачи профиля [страница приглашения](vpn-subscription.md#automatic-recovery-on-the-invitation-page) может один раз повторить выдачу в течение 30 секунд. Оставьте исходную вкладку открытой.

**Рабочая ветка.** Для Kerberos в Windows можно [потребовать взаимную проверку](corporate-pac.md#взаимная-проверка-службы-и-многошаговый-обмен) флагом `--require-kerberos-mutual` в CLI. В Linux укажите PID собственного процесса и закрытый файл конфигурации для [сверки запущенной версии Mihomo](device-bundle.md#verify-the-running-mihomo-version-on-linux).

**Рабочая ветка.** Для Linux без домашней раздачи можно [приостановить туннель при обнаружении страницы входа в сеть](vpn-linux-tun.md#pause-on-a-captive-portal). Требуется NetworkManager. Автоматического входа нет.

**Рабочая ветка.** Если активация зависла, [остановите ожидание и повторите в той же вкладке](device-invite.md#если-связь-прервалась-во-время-активации). Клиент с поддержкой повтора может один раз [восстановить потерянный ответ подписки](vpn-subscription.md#retry-a-lost-https-refresh) в течение 30 секунд.

**Рабочая ветка.** В [профиле SSH](ssh-port.md#desktop-gateway) можно выбрать проверку HTTPS до подтверждения подключения. В [Linux с NetworkManager](trusted-networks.md#returning-after-sleep-or-a-lost-route) для возврата к доверенному выходу Wi-Fi обычно нужны два совпадающих показания. При повторной попытке за десять секунд нужны три совпадения с интервалом не менее секунды.

**Рабочая ветка.** Проверьте правило для своего локального приложения на [Mac](app-routes.md#автоматический-выбор-на-mac) или в [Windows](app-routes-windows.md). Эти проверки не включают системную маршрутизацию.

**Рабочая ветка.** После сверки импорта из Scrapoxy [откройте личную группу на постоянном порту](migration-from-scrapoxy.md#личная-группа-на-постоянном-порту-с-паролем). До остановки используется один проверенный доступ. При каждом запуске копируйте новый пароль.

**Рабочая ветка.** В Linux можно [проверить два клиента с одним сервером](device-bundle.md#test-a-local-server-and-client-together) на локальном интерфейсе. В Windows после сна [проверьте состояние установленной службы](vpn-windows-service.md#sleep-wake-and-network-changes) перед продолжением работы.

**Рабочая ветка.** Откройте **Шлюз → Проверка по базам прокси**. После подтверждения [«Проверить мой IP»](connection-review.md#check-my-ip-or-a-measured-exit) обращается напрямую к ipify и proxycheck.io. «Показать измеренные выходы» работает без сети. При проверке выбранного выхода его IP передаётся proxycheck.io. Если сервис одновременно отметил прокси и возможную компрометацию, новые соединения через этот выход в общем шлюзе и на портах групп приостанавливаются на час во всех процессах с этой папкой данных. Другие процессы применяют паузу при обновлении. Хеш адреса с солью и отметки времени сохраняются после перезапуска. По одному отчёту нельзя установить заражение устройства.

**Рабочая ветка.** Перед [сменой корпоративного прокси или возвратом PAC из копии](corporate-pac.md#смена-и-возврат-в-desktop) остановите личный порт. При [проверке клиентов на Mac](device-bundle.md#test-a-local-server-and-client-together) локальная проба HTTPS сверяет сертификат самого прокси.

**Рабочая ветка.** В Linux администратор может [разрешить восстановление домашней раздачи](vpn-linux-tun.md#restore-active-home-sharing) после краткого обрыва на том же подключении. Если раздачу остановили вручную, она останется выключенной. На Windows [применяйте региональные настройки DNS](dns-lab.md#regional-dns-pairs-on-windows) только после остановки обоих клиентов.

**Рабочая ветка.** После активации приглашения [проверьте подписку целиком](device-invite.md#profile-check), чтобы скопировать ссылку или открыть приложение. Ограничение размера составляет 1 МиБ. При изменении профиля нужно новое приглашение. Импорт проверьте в самом приложении. Для автономного комплекта можно [проверить каждый клиент и протокол](device-bundle.md#test-a-local-server-and-client-together) перед записью.

**Рабочая ветка.** Если получение доступа прервалось, [повторите активацию в той же вкладке](device-invite.md#claim-retry) в течение 30 секунд с первого нажатия. IP должен остаться прежним. В Desktop можно [измерить ответы DNS для подписанной ревизии](dns-lab.md#apply-a-signed-revision-in-desktop) перед обновлением двух остановленных клиентов.

**Рабочая ветка.** В Windows [сверьте маршруты с экспортированным файлом](vpn-windows-status.md#compare-your-windows-export). На Mac с подписанным системным помощником заранее подготовьте команды для [включения и снятия фильтра PF](vpn-macos-service.md#optional-pf-filter) из локальной консоли. После остановки туннеля новые соединения могут остаться заблокированными. Действующие соединения могут сохраниться.

**Рабочая ветка.** Для экспериментального [установленного туннеля Windows](vpn-preview.ru.md#установленная-служба-windows) нужна отдельная установка службы администратором. Изменения затрагивают всех пользователей. Правила могут оставить компьютер без сети после сбоя или перезагрузки. Заранее подготовьте [комплект](windows-tunnel-kit.md) и сохраните [инструкцию восстановления](vpn-windows-service.md#local-recovery). Фильтрация на Windows пока не проверена.

**Рабочая ветка.** Администратор может [разрешить восстановление туннеля Linux после смены сети](vpn-preview.ru.md#восстановление-после-потери-сети). Служба может подключиться повторно через другую сеть. В Windows [проверьте точное имя службы Kerberos](corporate-pac.md#windows-kerberos-в-desktop) перед открытием порта PAC.

**Рабочая ветка.** В разделе [«Мои узлы»](vpn-preview.ru.md#мои-узлы-tls) проверьте свои VLESS, VMess, Trojan, Shadowsocks AEAD, Hysteria 2 или TUIC v5. Порт открывается только после успешной проверки. В «Моих прокси» можно [сохранить профиль SSH](ssh-port.md#my-ssh-servers-in-my-proxies).

**Рабочая ветка.** На выделенном шлюзе Linux [остановите раздачу с сохранением туннеля](vpn-linux-tun.md#control-home-sharing-in-desktop). При перезапуске туннеля раздача может возобновиться. Для [автоматического возврата](vpn-wake.md#events-and-limits) личного порта после входа в Wi-Fi нужны предварительное разрешение и свежая проверка.

**Рабочая ветка.** Для совместимого клиента Android проверьте приглашение Clash и [скачайте секретный файл YAML](device-invite.md#mihomo). Новое приглашение можно открыть в той же вкладке и активировать отдельно. Отзыв остановит обновления. Удалите также профиль и кеш выходов на устройстве. На Mac можно [проверить связку клиента и сервера](device-bundle.md#test-a-local-server-and-client-together) с временными локальными реквизитами.

**Рабочая ветка.** При [замене личного порта на вход VPN с паролем](vpn-devices.md#open-a-password-protected-personal-port) проверьте, какие соединения закроются. Для [домашнего шлюза Linux](vpn-linux-tun.md#use-a-dedicated-home-gateway) нужны изолированная проводная сеть, локальная консоль администратора и отдельный компьютер. Защита может отключить сеть у всех пользователей.

**Рабочая ветка.** После сна [Windows может возобновить работу того же порта](vpn-wake.md#events-and-limits) в согласованной сети. При обнаружении страницы входа нужно подтверждение. В Linux [защита при загрузке](vpn-linux-tun.md#enable-the-guard-at-boot) может отключить сеть у всех пользователей. Включайте её только при доступе к локальной консоли.

**Рабочая ветка.** Для [личного порта с PAC](corporate-pac.md#personal-pac-direct) подтвердите каждое прямое назначение отдельно. При прямом подключении локальный DNS видит имя, а сервис видит ваш исходящий IP. [OpenClash](router-profile.md#follow-personal-checks-with-openclash) может обновлять согласованный профиль по свежим личным проверкам.

**Рабочая ветка.** Для [личного туннеля Windows](vpn-preview.ru.md#профиль-для-windows) выберите Windows в настройках VPN. Сохраните профиль для маршрута по умолчанию или списка адресов. Запустите совместимый клиент отдельно и [проверьте маршруты](vpn-windows-status.md#check-selected-ipv4-routes). Для одного разрешённого TCP-сервиса есть команды [WireGuard](wireguard-port.md#open-one-port-on-windows) и [OpenSSH](ssh-port.md#windows-command-line).

**Рабочая ветка.** В настройках VPN можно [открыть порт с паролем](vpn-preview.ru.md#локальный-порт-с-паролем) для одного проверенного личного прокси. Для Mac [выберите macOS при выгрузке](vpn-preview.ru.md#профиль-для-macos). Для установки службы нужен подписанный помощник. В Linux [сверьте свежий снимок правил](vpn-linux-status.md#verify-a-recent-firewall-snapshot) через `vpn-policy linux-status --verify-firewall`.

**Рабочая ветка.** Для Linux [подготовьте профиль личного HTTPS-прокси и службы](vpn-preview.ru.md#личный-tun-для-маршрута-по-умолчанию). Используйте локальную консоль. В настройках VPN откройте «Установленный туннель Linux» и [проверьте оба маршрута](vpn-linux-status.md). Остановка туннеля сохраняет блокировку трафика до отдельного подтверждения. В доверенной сети можно [приостановить автовозврат личного шлюза](trusted-networks.md#temporarily-pause-the-port-and-automatic-return).

**Рабочая ветка.** В **Источниках** выберите [Показать настройки VPN в этом сеансе](vpn-preview.ru.md#профиль-tun-для-выбранных-адресов). Подтвердите перезагрузку страницы и выберите один проверенный личный прокси для профиля TUN. Запросы DNS пойдут напрямую к вашему серверу по TLS. Остальные назначения останутся вне туннеля. После [смены сети](vpn-wake.md#events-and-limits) личный шлюз дожидается повторной проверки маршрута.

**Рабочая ветка.** [Проверьте UDP-клиент локально](network-lab.md#test-a-local-udp-client). При обычном опросе состояния приём пакета продолжается. Изменение группы или завершение сеанса останавливает ответы.

**Рабочая ветка.** В «Шлюзе» [проверьте корпоративный PAC и запустите личный порт](corporate-pac.md#запуск-из-desktop). В изолированной Linux можно проверить [отдельные маршруты TUN с DNS поверх TLS](vm-lab.md#personal-split-tun-with-dns-over-tls).

**Рабочая ветка.** Включите [паузу для домашней сети](trusted-networks.md#pause-at-home-and-resume-away), [управляйте VPN Windows](host-vpn.md#windows-desktop) или [ограничьте личный порт корпоративным PAC](corporate-pac.md#personal-pac-port). Для приложения без SOCKS можно [добавить локальный UDP-порт](vpn-devices.md#send-udp-from-an-application-without-socks-support) в проверенный профиль.

**Рабочая ветка.** В командной строке можно [подключить сохранённый личный VPN в Windows](host-vpn.md#windows-cli), [сравнить правила для трёх классов доверия](vpn-policy.md#compare-the-three-trust-classes) и [подготовить DNS для двух клиентов](dns-lab.md#save-a-regional-choice-for-desktop-and-mihomo) после нового замера. Для личного шлюза проверьте [условия возврата после сна](vpn-wake.md#events-and-limits).

**Рабочая ветка.** [Профиль UDP](vpn-devices.md#limit-a-udp-profile-to-one-application-port) можно ограничить одним портом своего сервера после замера. В Windows доступна [локальная проверка владельца портов ядра](vpn-port-windows.md). [Помощник](vpn-helper.md#use-a-reviewed-local-profile) проверяет содержимое файла профиля по утверждённому отпечатку.

**Рабочая ветка.** В «Шлюзе» [откройте личный порт SSH](ssh-port.md#desktop-gateway), [перенесите назначения из PAC](corporate-pac.md#импорт-и-откат-в-desktop) в остановленную группу или [сравните наблюдения браузера](vpn-leaks.md#browser-evidence). Можно [выбрать общий зашифрованный DNS](dns-lab.md#prepare-desktop-and-mihomo-together) для личного шлюза и локального Mihomo. Запуск каждого клиента подтверждается отдельно.

**Рабочая ветка.** В разделе [«Шлюз → DNS Lab»](dns-lab.md#start-the-personal-gateway-in-desktop) выберите личную запись и сверьте отпечаток сохранённого DNS-сервера. Подтвердите выбор на этот сеанс. Для изолированной гостевой Linux можно отдельно [разрешить один автоматический перезапуск](vpn-lab-desktop.md#allow-one-automatic-restart). Маршруты основной ОС сохраняются.

**Рабочая ветка.** Для [подключения через свой SSH-сервер](ssh-port.md#review-and-connect) сверьте отпечаток сервера и точное назначение TCP командой `ssh-port`. Подтвердите владение и задайте отдельный пароль локального SOCKS5. Проверьте доставку в клиенте.

**Рабочая ветка.** Linux AppImage очищает унаследованные настройки Workbench. Для [одного сеанса UDP](portable.md#pass-an-echo-key-to-one-appimage-session) передайте адрес и ключ эхо-сервера через закрытый канал с `--udp-echo-stdin`. Сам запуск приложения не начинает проверку UDP.

**Рабочая ветка.** Для [выгрузки DNS в sing-box](dns-lab.md#export-a-saved-selection-to-sing-box) укажите сохранённый отпечаток и версию клиента. Перед записью нового файла подтвердите хеш предпросмотра, затем проверьте результат в целевом клиенте.

**Рабочая ветка.** Для [продления UDP-сеанса](personal.ru.md#socks5-udp-для-одного-сервиса) подтвердите новый замер до истечения срока. Сохраняются клиент, порт, IP выхода и счётчики трафика. Неудачный или запоздалый замер времени не добавляет.

**Рабочая ветка.** Для HTTPS-клиента без PAC [откройте временный порт CONNECT](route-policy.md#use-one-connect-port-without-pac) в редакторе групп. Сверьте назначения и подтвердите порты запущенных групп. Для прямого маршрута укажите точные IPv4 и порт. Работайте только на личном доверенном компьютере. Подключиться к порту могут и другие локальные процессы.

**Рабочая ветка.** В [«Обновлениях подписок устройств»](vpn-subscription.md#diagnose-a-failed-update-on-android-or-iphone) по номеру последнего запроса проверьте, повторило ли устройство попытку. Уточните версию на самом устройстве до исправления. Можно отозвать одну ссылку. На Linux при [требовании войти в Wi-Fi](vpn-wake.md#events-and-limits) выдача ждёт восстановления связи и вашего повторного согласия.

**Рабочая ветка.** В [редакторе группы](route-policy.md#export-from-desktop) проверьте маршруты клиента, выбранную группу и каждое прямое назначение. Импортируйте PAC в совместимую программу. Работа PAC зависит от клиента и действующего порта группы. Файл не заменяет межсетевой экран.

**Рабочая ветка.** В разделе [«Мои прокси → SOCKS5 UDP для одного сервиса»](personal.ru.md#socks5-udp-для-одного-сервиса) выберите одобренную запись в зашифрованном файле. Подтвердите адрес приложения и срок до измерения. Этот порт обслуживает только UDP. Перед сменой записи остановите его.

**Рабочая ветка.** Для [UDP к своему сервису](proxybroker.md#relay-udp-to-one-application-on-your-own-server) используйте отдельный личный порт SOCKS5 и проверочный сервер на том же IPv4. Клиент должен указать свой реальный исходный порт UDP. У остальных приложений UDP автоматически не включится.

**Рабочая ветка.** Чтобы [выбрать сохранённые ответы проверочного сервиса](proxybroker.md#select-a-saved-judge), укажите `proxybroker find --judge URL` для личной коллекции. Адрес должен точно совпасть с адресом в выбранной ревизии профиля. Новых запросов нет.

**Рабочая ветка.** Фильтр [`proxybroker find --dnsbl`](proxybroker.md#filter-by-saved-dnsbl-answers) требует сохранённых ответов `clear` для зон выбранного профиля. Новых DNS-запросов нет.

**Рабочая ветка.** В [Linux с GNOME](system-proxy-gnome.md#linux-desktop) запустите личный шлюз при выключенном системном прокси. Проверьте параметры перед подтверждением. Некоторые приложения могут их игнорировать. Не изменяйте настройки прокси во время сеанса.

**Рабочая ветка.** В [панели личного порта WireGuard](wireguard-port.md#schedule-profiles-in-desktop) выберите расписание на сутки, укажите от двух до восьми файлов и время начала в UTC. Подтвердите каждую пару. В панели меняется номер профиля, порт остаётся прежним. При необходимости переподключите клиентов с долгоживущими соединениями.

**Рабочая ветка.** [Проверьте соединение](connection-review.md) через собственный HTTPS-сервис. [Системный прокси](system-proxy.md) изначально выключен и действует на приложения, которые учитывают настройки ОС. Чтобы APT и Docker CLI подхватывали настройки в новых терминалах, [выберите файл запуска оболочки](dev-clients.md#activate-apt-and-docker-in-new-shells). Для активированного устройства [измените подписку](vpn-subscription.md#refresh-an-activated-device) и обновите её в клиенте.

Владелец может [разрешить телефону выбрать страну](phone-control.md#choose-a-country) из разрешённых для устройства выходов. Изменение вступает в силу при обновлении подписки. Перед импортом файла можно [проверить его установленным клиентом](device-bundle.md#check-with-installed-clients).

В [расширении браузера](browser-extension.md#optional-manual-ip-measurement) запросите проверку IP после выбора группы. При отключении результат очищается. Для [доступа из локальной сети](gateway-lan.md) используйте отдельный пароль. После сна или смены адреса проверьте сеть ещё раз.

**Рабочая ветка.** Для [одной доверенной команды CI](allowlist-from-usage.md#run-one-trusted-ci-command) выберите остановленную группу. Укажите разрешённые имена, лимит байтов и время работы. Команда `allowlist-from-usage run` применяет эти ограничения к трафику через временный порт. По умолчанию правила не охватывают прямые подключения. В Linux для доверенного задания с HTTPS включите [изоляцию процессов](allowlist-from-usage.md#require-private-networking-on-linux) и [проверку адресов](allowlist-from-usage.md#require-a-public-dns-answer-for-each-tunnel) флагами `--strict-linux --public-dns`. В этом режиме обычный HTTP отклоняется.

**Рабочая ветка.** Для одной программы в Linux или macOS откройте [отдельный порт WireGuard](wireguard-port.md#use-several-profiles-or-existing-group-ports) через CLI приложения или пакета Python. Подтвердите точные назначения и подключитесь к 127.0.0.1 с временным паролем. Для [смены профилей на одном порту](wireguard-port.md#switch-profiles-on-one-port) укажите время начала в UTC для каждого файла. После смены переподключите клиентов с долгоживущими соединениями. Системные маршруты сохраняются.

**Рабочая ветка.** Для одного сервиса откройте в Desktop [«Шлюз → Личный порт WireGuard»](wireguard-port.md#open-one-port-in-desktop). Проверьте файл, адрес и время работы, затем подтвердите открытие порта. Пароль доступен только в этой вкладке до перезагрузки. Когда закончите, закройте порт отдельной кнопкой.

**Рабочая ветка.** Для одного клиента с поддержкой PAC [проверьте назначение](route-policy.md#export-client-routes-to-a-local-pac) и подтвердите каждый прямой маршрут, включая [локальные устройства](route-policy.md#create-and-move-a-local-device-list). Блокировка зависит от настроек клиента и свободного 127.0.0.1:9. Перед остановкой группы отключите PAC.

**Рабочая ветка.** Чтобы [назначить свой выход каждой доверенной сети](trusted-networks.md#choose-a-private-exit-for-each-trusted-network), запомните согласованные выходы и подтвердите автоматический возврат для выбранных сетей. При смене сети соединения обрываются, номер порта сохраняется. В неизвестной сети порт остаётся на паузе.

**Рабочая ветка.** Для [регионального выбора в DNS Lab](dns-lab.md#run-a-regional-dns-selection) подтвердите ревизию и отпечаток проверенного локального профиля. Системные параметры DNS сохраняются.

**Рабочая ветка.** В [DNS Lab](dns-lab.md#save-one-selection-for-the-gateway-and-mihomo) один замер выбирает сервер DoT или DoH для профиля Mihomo и [личного порта](proxybroker.md#resolve-the-personal-proxy-over-dot-or-doh). Для каждой программы подтвердите использование выбранного сервера отдельно.

**Рабочая ветка.** Для отдельного [порта личной записи](proxybroker.md#start-a-personal-port-from-the-cli) закройте Desktop. Команда `proxybroker serve --data DATA --list-accounts` выводит адреса и ревизии локально. Для запуска укажите выбранную запись, ревизию и `--confirm-owner`. Порт доступен другим процессам этого компьютера.

**Рабочая ветка в Linux.** Если выбрали [свой узел Tailscale](tailnet-exit.md#linux-desktop), обновите статус после перезапуска службы. Если поставили соединение на паузу или возобновили его вне Workbench, управляйте им в самом Tailscale.

**Рабочая ветка.** Для телефона можно [разрешить остановку и запуск одного порта](phone-control.md#stop-and-start-one-limited-personal-port) на пять минут. После остановки клиентам придётся подключиться заново. Исходные сроки и расход трафика сохраняются.

**После 3.2.0, в исходниках.** Чтобы добавить несколько [пар доменов DIRECT](country-routes.ru.md), введите свои домены через запятую в поле «Ваш домен без www». Просмотрите каждый адрес. При прямом соединении сайт видит ваш IP. Перед экспортом [сверьте изменения допуска](vpn-policy.md#understand-a-change-on-replay). Если другая программа изменила [системный прокси](system-proxy.md), устраните конфликт и снова проверьте план восстановления.

На [Android](personal-vpn-android.md#mobile-proxy-over-usb) дождитесь подтверждения мобильной сети в течение десяти секунд. Потеря сети завершает сеанс USB. Если [загрузка профиля](device-invite.md) оборвалась, вернитесь в исходную вкладку и нажмите «Запросить тот же файл». Доступен один повтор в течение 30 секунд от начала загрузки до истечения срока активации.

<a id="api"></a>

## Получить результаты через локальный API

**3.2.0.** Через локальный API на POSIX [загрузите личный список по частям](api.md#check-a-large-local-list), сверьте счётчики и отправьте подтверждённые идентификаторы в `/v1/checks/run`. Файлы останутся в папке данных. В Python [продолжайте ожидание группы](watch-jobs.md#resume-a-typed-union-watch-in-python) с параметром `resume_matches`.

**3.2.0.** Запрос [`GET /v1/results?stable_only=true`](api.md#list-stable-proxies) отбирает адреса по истории успешных проверок. Нужны оба разрешения на чтение результатов. В скриптах ProxyBroker [найдите запись последней выдачи по адресу](proxybroker.md#look-up-a-queued-result-by-address). Тот же фильтр работает в `/v1/results/top` и `/v1/results/random` до ограничения числа адресов.

**3.2.0.** Для получения общих результатов нескольких поисков из Python используйте [`read_match_union`](watch-jobs.md#read-a-typed-union-in-python). Если [сбор и проверка](run-stream-recovery.md) прервались при закрытии полностью сохранённого списка, повторная загрузка ему не нужна. [Фильтр сохранённых HTTP-измерений](proxybroker.md#filter-by-saved-http-level) в ProxyBroker принимает `--lvl` для личной коллекции. В выгрузке Fresh JSON нет записей эталонного сервиса. Уровень относится к предыдущей проверке на вашем эхо-сервисе. Чтобы отслеживать выдачу до выполнения квот или завершения заданий, используйте [`watch_match_union`](watch-jobs.md#watch-a-typed-union-in-python). Из [отчёта ProxyBroker](proxybroker.md#reuse-a-saved-text-report) можно взять адреса без старых оценок.

**3.2.0.** Команда `region-presets asset-mirrors` показывает [зеркала для выбранной страны](region-presets.md#choose-asset-mirrors-by-country). Применение подписанной рекомендации нужно подтвердить отдельно. Затем сверьте новый план загрузки.

**Рабочая ветка.** В `find` и `grab` можно отбирать локальные результаты по [JSON-отчёту ProxyBroker](proxybroker.md#reuse-a-saved-json-report). Отчёт задаёт адреса и порты, актуальные замеры берутся из Workbench.

**Рабочая ветка.** Для [общего списка по нескольким заданиям](watch-jobs.md#wait-for-distinct-addresses-across-jobs) используйте `watch-jobs --snapshot-matches --until-unique N`. Команда обычно запрашивает только N разных адресов. Добавьте [`--min-per-job M`](watch-jobs.md#require-a-minimum-contribution-from-each-job), чтобы получить хотя бы M адресов от каждого задания. С `--sort latency` приоритет получают меньшие задержки с учётом этих минимумов.

Для двух заданий добавьте `matches=true&until_unique=5&min_per_job=2` к [запросу прогресса API](api.md#read-one-set-of-distinct-private-addresses). Берите результаты только при `union.ready=true`. Для [сортировки по задержке](api.md#require-time-left-before-selecting-a-job-result) добавьте `sort=latency`. При [продолжении поиска](run-stream-recovery.md#поведение-после-возобновления) программа сохраняет все прежние позиции очереди, включая незавершённые, и заполняет только свободные места.

**Рабочая ветка.** Команда [`watch-jobs --inspect-matches FILE`](watch-jobs.md#inspect-a-saved-wait-offline) показывает, сколько времени и запросов осталось после прерывания. Подлинность файла проверяется при продолжении с исходным ключом.

**Рабочая ветка.** Чтобы продолжить групповое ожидание после перезапуска, добавьте [`--match-checkpoint ФАЙЛ`](watch-jobs.md#resume-a-group-wait) к `--snapshot-matches --until-matches N`. При продолжении укажите `--resume-matches ФАЙЛ` в прежней рабочей области. Сохраните порядок заданий, ключ и лимиты.

**Рабочая ветка.** Чтобы дождаться одновременной готовности нескольких заданий, передайте их ID в [`watch-jobs --snapshot-matches --until-matches 5`](watch-jobs.md#wait-for-every-selected-job). Команда выдаст по пять актуальных личных адресов из одного снимка. Сначала проверьте код завершения.

**Рабочая ветка.** Для сравнения личных заданий на один момент времени используйте [`GET /v1/jobs/progress?ids=A,B&matches=true`](api.md#read-private-matches-for-several-jobs-together). В терминале подставьте свои ID в [`watch-jobs --job A --job B --snapshot-matches --match-limit 20`](watch-jobs.md#take-one-private-snapshot). Команда выводит личные адреса и завершается. Для непрерывного наблюдения есть `--batch-matches`.

**Рабочая ветка.** Чтобы получить свежие результаты во время поиска, добавьте [`min_valid_seconds=60`](api.md#require-time-left-before-selecting-a-job-result) к `matches=true`. Сначала сервер исключит адреса, действующие не дольше минуты, затем выберет первые результаты. В [watch-jobs](watch-jobs.md#select-by-remaining-lifetime) вместе с `--matches` можно указать `--min-valid-seconds 60`, в том числе для непрерывного вывода. Для 2–50 личных заданий повторите `--job ID` с [`--batch-matches`](watch-jobs.md#follow-several-private-searches). Обновляйте каждый список отдельно по ID задания. В выводе есть личные адреса.

**Рабочая ветка.** В [`wait-profile`](vpn-subscription.md#watch-one-refresh-after-a-core-or-profile-change) передайте ревизию подписки и прежнее значение счётчика. Поле `full` показывает новую полную запись. Ни 304, ни успешная отправка не подтверждают импорт файла на телефоне.

**Рабочая ветка.** Чтобы [продолжить ожидание свежих результатов](watch-jobs.md#continue-an-interrupted-wait-for-matches), укажите `--match-checkpoint FILE` вместе с `--until-matches`. После прерывания замените его на `--resume-matches FILE`. Сохраните ключ, фильтры и лимиты. Клиент заново запросит результаты в пределах исходного срока.

**Рабочая ветка.** Во время частного поиска укажите [`watch-jobs --matches --sort latency --max-latency-ms 150`](watch-jobs.md#select-by-measured-latency). Те же параметры доступны в [API](api.md#poll-the-results-of-a-private-job). Меняется выдача, задание продолжает работать с исходной целью.

**Рабочая ветка.** Для своих подписанных запросов добавьте `--diagnostics` при записи. Затем вызовите [`owner-har --review-failures first.har second.har`](owner-fetch.md#review-http-failures-offline) без сети, чтобы отличить отказ прокси от ответа сервиса и определить самый поздний срок ожидания.

В «Ключах API» создайте ключ с правом чтения нужной коллекции. Передайте его через переменную окружения. Порты API и шлюза различаются. В этом примере для оболочки POSIX используется стандартный порт. Ключ не попадает в URL или аргументы программы.

```sh
printf 'Authorization: Bearer %s\n' "${PROXY_WORKBENCH_KEY:?}" |
  curl -qfsS --noproxy '*' -H @- http://127.0.0.1:8765/v1/results
```

При HTTP 403 проверьте права ключа и выбранную коллекцию. Если потерялся ответ на запуск задания, повторите тот же запрос с исходным ключом идемпотентности. [Описание API и примеры](api.md)

**Рабочая ветка.** Для отбора измерений с проверенным сертификатом сервиса используйте [ProxyBroker --verify-ssl](proxybroker.md#require-verified-service-certificates). Старые записи без такого подтверждения нужно перепроверить. При потере ответа Webshare [сверьте заявку из истории в Desktop](provider-replacement.md#recover-a-standalone-request-in-desktop), чтобы не отправлять её повторно.

**Рабочая ветка.** При потере ответа Webshare [сверьте уже созданную заявку](provider-replacement.md#recover-a-lost-queue-reply) со свежим списком. Не отправляйте запрос замены повторно. В [отчёте HAR](owner-fetch.md#record-one-private-har) заголовки ответа, весь объём передачи и тело учитываются отдельно.

**Рабочая ветка.** [Открывайте карточку результата по ID](api.md#open-a-result-card-while-a-list-is-loading) с правом `read.results.detail`. В [ProxyBroker](proxybroker.md#match-any-verified-protocol-in-an-existing-script) ключ `--verified-types` с `find` или `grab` отбирает строки по проверенным протоколам.

**Рабочая ветка.** Для сравнения двух согласованных портов [откройте тестовый ответ на подписанный запрос в Chrome DevTools](owner-fetch.md#inspect-a-signed-text-response-in-chrome-devtools). Для записи требуются совпадающий хеш и отдельное согласие.

**Рабочая ветка.** Для [серверного скрипта ProxyBroker](proxybroker.md#require-response-codes-and-stop-on-errors) перед запуском укажите такие же пороги на личном порту. Видны только коды незашифрованного HTTP. Отклонённый запрос повторно не отправляется.

**Рабочая ветка.** Для [локальных серверов Firecrawl и Crawl4AI](change-monitor.md#run-the-self-hosted-http-servers-with-compose) проверьте список образов и добавьте `--compose-server` к согласованной проверке страницы через Desktop. Workbench получает страницу через один личный порт и передаёт серверу проверенный HTML. Для changedetection.io [подготовьте файл прокси](change-monitor.md#native-changedetectionio).

**Рабочая ветка.** Для старого скрипта Python [сохраните формат вывода ProxyBroker 0.3.2](proxybroker.md#keep-proxybroker-032-output) флагом `--legacy-output`. Адаптер читает разрешённые результаты личной коллекции.

**Рабочая ветка.** Для личного задания [watch-jobs --matches --wait-s 12](watch-jobs.md#see-partial-results-of-one-private-search) может ждать изменения выдачи. Для журнала запросов к собственной тестовой странице используйте [owner-har](owner-fetch.md#keep-and-repeat-several-verified-checks-in-one-har) с отдельным согласием на каждый запрос. Чтобы [дождаться первых двух подходящих адресов](watch-jobs.md#stop-after-the-first-n-current-matches), добавьте `--until-matches 2 --min-valid-seconds 120` к команде `watch-jobs --matches` для одного задания. Используйте частный вывод только при коде 0. Код 4 означает недобор по окончании задания. Само задание и позиция чтения измерений не меняются.

**Рабочая ветка.** Чтобы видеть адреса ещё до завершения личного поиска, запустите [watch-jobs --job ID --matches](watch-jobs.md#see-partial-results-of-one-private-search) в закрытом терминале. Файл продолжения хранит только позиции. Не записывайте выведенные адреса в общие журналы.

**Рабочая ветка.** При [опросе личного задания](api.md#poll-the-results-of-a-private-job) с `matches=true` отправьте последнюю метку `ETag` без изменений в `If-None-Match`. При `304` используйте прежнюю выборку с исходной отметкой времени. Сверяйте срок действия каждого результата.

**Рабочая ветка.** На своей тестовой странице [проверьте диагностический User-Agent](owner-fetch.md#check-the-headers-on-your-test-service). Для [отбора по подтверждённым протоколам](proxybroker.md#match-any-verified-protocol-in-an-existing-script) в локальном скрипте используйте `proxybroker run --verified-types`.

**Рабочая ветка.** После [сбоя записи во время подписанного запроса](owner-fetch.md#recover-from-a-storage-error) пауза может сохраниться при перезапуске. Соблюдайте `Retry-After`. Если срок потерян, уточните его у владельца сервиса до продолжения.

**Рабочая ветка.** При переносе скрипта ProxyBroker [сохраните общие параметры перед find или grab](proxybroker.md#keep-a-shared-command-prefix). Используйте локальные файлы и разрешённые результаты.

**Рабочая ветка.** Для наблюдения за страницей можно [сохранить один порт в двух доверенных сетях](change-monitor.md#keep-one-port-across-two-trusted-networks). Меняйте сеть между командами и передавайте новый идентификатор доступа с прежней папкой состояния.

**Рабочая ветка.** В Linux можно [ограничить число проверок своей страницы](change-monitor.md#run-a-bounded-series) и сохранить версии текста в changedetection.io. Для тестового сервиса [сравните разрешённые поля JSON из двух HAR](owner-fetch.md#compare-verified-json-fields) без сети. Нужны одна и та же подписанная страница, группа и настройки.

**Рабочая ветка.** При [одновременном сборе и проверке](api.md#start-a-run) лимит очереди действует сразу для всех источников. В разных доверенных сетях можно [сохранить один порт для браузера](mcp-status.md#keep-one-browser-port-across-trusted-networks). Используйте идентификатор активного доступа. [Инструкция для Windows](mcp-windows.md) охватывает Playwright MCP и Browser Use. Нативный запуск на Windows ещё не проверен.

**Рабочая ветка.** Перед запуском `proxybroker serve` для согласованного личного порта можно [задать размер очереди TCP и режим подключения HTTP](proxybroker.md#choose-the-tcp-queue-and-http-request-mode).

**Рабочая ветка.** После закрытия прежнего соединения [подключите сохранённый SSH-профиль снова](ssh-port.md#reconnect-after-a-dropped-ssh-connection). Если прервалась серия проверок личных узлов TLS, подтвердите продолжение оставшихся строк в Desktop. При отказе сервиса серия прекращается. Для локального разбора ошибок в разрешённой сессии используйте [сохранённые квитанции](owner-fetch.md#review-a-session-offline).

**Рабочая ветка.** В ProxyBroker можно [прочитать прежние поля очереди](proxybroker.md#read-a-legacy-queue-report) и [подключить старый скрипт к личному порту](proxybroker.md#serve-an-existing-personal-port) из процесса Desktop, которому принадлежит порт.

**Рабочая ветка.** Можно [передавать результаты нескольким читателям](proxybroker.md#stream-a-collection-to-several-consumers) или [получить итог последней доставки](owner-fetch.md#look-up-the-latest-delivery-in-a-private-session) через закрытый файл сеанса.

**Рабочая ветка.** [Сравните сохранённые ответы DNS](target-health.md#compare-saved-dns-answers) со своим эталоном или [проверьте установленный Playwright MCP](mcp-status.md#run-the-export-through-installed-playwright-mcp) на одной разрешённой странице. Через Python-интерфейс владельца можно [проверить обновление клиента для фиксированной подписки](vpn-subscription.md#verify-a-core-upgrade-on-the-same-https-link).

**Рабочая ветка.** Перед согласованием маршрута [сопоставьте сохранённые данные о доверии](vpn-policy.md#screen-a-batch-of-saved-measurements). Отчёт не выдаёт доступ. Для своего тестового сайта можно [записать согласованный диагностический ответ в HAR](owner-fetch.md#record-a-verified-test-response).

**Рабочая ветка.** [Проверьте настройки Playwright MCP в Chrome](mcp-status.md#test-the-playwright-mcp-export-in-local-chrome) перед передачей локальному клиенту. Можно [передать ProxyBroker несколько списков](proxybroker.md#select-from-several-local-provider-lists) или [посмотреть предложения по замене](provider-replacement.md#prepare-a-batch-of-proposals) без изменений в аккаунте.

**Рабочая ветка.** Для своих страниц можно [сравнить два маршрута](owner-fetch.md#compare-two-approved-groups) или [подготовить до пяти наблюдений на паузе](change-monitor.md#prepare-paused-watches). Перед включением расписания сверьте маршруты, лимиты и интервал.

**Рабочая ветка.** При [поиске через MCP](mcp-status.md#let-an-agent-check-its-own-collection) заранее выберите личную коллекцию, профиль, разрешённые страны и лимиты. Для [Crawlee](crawlee.md#verify-live-desktop-accounting-on-loopback) назначьте категории своим портам и проверьте лимиты устройств.

**Рабочая ветка.** [Установите пакеты Crawlee для Python и JavaScript](crawlee.md#install-the-local-packages). Для [выбора бесплатного, собственного или платного подключения](crawlee.md#use-a-native-crawlee-configuration) подтвердите каждый порт и задайте верхнюю границу платного лимита в байтах. Для наблюдения за своим сайтом доступен [Docker Compose](change-monitor.md#run-the-converters-with-docker-compose).

**Рабочая ветка.** [Продолжайте поиск в своей коллекции](api.md#continue-a-private-search-after-a-short-queue) с остатком исходного лимита. Можно [повторить один разрешённый GET](owner-fetch.md#repeat-one-recorded-get), [сравнить несколько страниц одного сайта](change-monitor.md#check-several-pages-on-one-host) или [посмотреть статистику локальной выборки ProxyBroker](proxybroker.md#inspect-a-local-selection).

**Рабочая ветка.** Чтобы разрешить доверенным клиентам CI [загрузку отсутствующего образа через личный шлюз](oci-cache.md#allow-private-runners-to-fill-the-cache), закрепите хеш, сертификаты клиентов и общий лимит. По умолчанию раздача остаётся автономной.

**Рабочая ветка.** При повторном [поиске в личной коллекции](quick-find.md#поиск-через-локальный-api) используйте тот же запрос и ключ. Для проверки своей страницы [выберите подтверждённый порт Desktop](change-monitor.md#select-the-approved-port-through-desktop) или [уровень Crawlee до начала сеанса](crawlee.md#choose-an-approved-tier-before-a-session).

**Рабочая ветка.** Для [получения прогресса](api.md#read-progress-and-decide-what-to-do-next) добавьте `?progress=true`. MCP может [сохранить заданное число адресов](mcp-status.md#export-an-exact-count-without-showing-addresses-to-the-client) из разрешённой личной очереди. В LXC [проверьте, какая версия запустилась](proxmox.md#как-проверить-результат-обновления).

**Рабочая ветка.** [Узел Private Find в n8n](n8n.md#find-approved-endpoints-by-country) учитывает разную точность часов приложения и API. Просроченные результаты по-прежнему отклоняются.

**Рабочая ветка.** [Посмотрите страну выхода на момент проверки](api.md#recorded-exit-geography). Доступны [совместное чтение очередей поиска](api.md#continue-a-private-search-after-a-short-queue) и [отдельные правила для каждого HTTPS-сервиса в задании MCP](mcp-status.md#require-the-owners-local-robotstxt-rules).

**Рабочая ветка.** [Подготовьте следующую очередь](api.md#continue-a-private-search-after-a-short-queue) с помощью `advance_from`. При подписанном GET [временная метка в квитанции](owner-fetch.md#match-an-exit-to-a-receipt) позволяет сопоставить адреса, о которых сообщил ваш сервис.

**Рабочая ветка.** [Запросите счётчики нескольких заданий](api.md#poll-several-jobs-in-one-snapshot) одним обращением. В ProxyBroker для личной коллекции используйте `--strict`, чтобы [потребовать подтверждение всех выбранных протоколов](proxybroker.md#require-verified-protocols).

**Рабочая ветка.** [Передайте работающий личный порт старому скрипту](proxybroker.md#serve-an-existing-personal-port) или [повторно используйте сеанс Crawlee](crawlee.md#reuse-one-desktop-session). Перед сборкой проверьте [манифест OCI](oci-cache.md#check-one-approved-manifest-from-the-runner). В [Home Assistant](home-assistant.md#проверка-установки) ошибки настройки показаны отдельно от сбоев API.

**Рабочая ветка.** [Ограничьте результаты ProxyBroker](proxybroker.md#filter-by-an-existing-address-list) своим списком, [сравните два согласованных GET](owner-fetch.md#record-and-compare-with-the-local-client) или [сверьте страницу с последней удачной проверкой](change-monitor.md#compare-with-the-last-successful-check). MCP учитывает [локальные правила robots.txt](mcp-status.md#require-the-owners-local-robotstxt-rules) при продолжении. На Mac [curl_get](app-routes.md#запуск-системного-curl-на-mac) связывает один запрос с проверенным клиентом.

**Рабочая ветка.** В [ProxyBroker](proxybroker.md#read-a-private-collection-directly) используйте `--max-latency-ms` и `--sort latency` для отбора свежих замеров. Для одной своей страницы [Crawlee может получить одобренный порт](crawlee.md#read-the-approved-port-from-desktop). [Конвертер Firecrawl](change-monitor.md#firecrawl) обрабатывает содержимое без сети после согласованного запроса.

**Рабочая ветка.** Через [proxybroker scopes](proxybroker.md#read-a-private-collection-directly) выберите коллекцию и профиль. Укажите их ревизии для чтения свежих результатов без промежуточного JSON. После изменения ревизии повторите выбор.

**Рабочая ветка.** Скрипт может [сообщить о неполном ответе](owner-fetch.md#report-an-incomplete-response) в API подписанного GET. Разрешите обратную связь при запуске, запросите квитанцию и верните её в течение двух минут. Это приостановит запросы к сервису минимум на пять минут без повторного GET.

**Рабочая ветка.** Для подписанного GET к своему сервису [выберите именованный набор параметров](owner-fetch.md#named-request-presets). Сравнивайте HAR одной страницы с одинаковыми настройками запроса. Для [переноса скрипта ProxyBroker](proxybroker.md#run-an-existing-script) выберите доверенный локальный скрипт и свежую выгрузку своих результатов. Скрипт запускается с обычными правами Python.

**Рабочая ветка.** Пауза [подписанного GET](owner-fetch.md#read-the-response) сохраняется после перезапуска Desktop. Соблюдайте срок Retry-After для всех страниц этого сервиса. При [чтении результатов](api.md#page-through-a-filtered-result-list) сохраняйте фильтры, чтобы повторно использовать индекс.

**Рабочая ветка.** [Поиск в личной коллекции](quick-find.md) использует имеющийся индекс адресов и пропускает посторонние записи при обновлении выдачи. Если провайдер ограничил частоту запросов, проверьте срок ожидания. Когда счётчик работающего устройства нельзя прочитать, приложение отмечает его как недоступный.

Чтобы прочитать свежие результаты без новой проверки, используйте [запрос к сохранённым данным](api.md#read-saved-private-matches) или добавьте `--cached-only` к `quick-find`. Параметр `--min-valid-seconds 120` оставит результаты со сроком действия больше двух минут. Недобор адресов не запускает повторную проверку.

**Рабочая ветка.** При повторном запросе той же выборки передайте прежний `ETag` в `If-None-Match`. При ответе 304 сохраните данные первого ответа. Для своего сервиса можно [разрешить повторное подключение к локальному шлюзу](owner-fetch.md#optional-connection-retries) до отправки запроса.

**Рабочая ветка.** При [чтении результатов по страницам](api.md#page-through-a-filtered-result-list) сохраняйте фильтры между запросами. Для своего сервиса можно [получить обезличенный HAR](owner-fetch.md#record-one-private-har) с отдельным согласием при запуске и в самом запросе.

**Рабочая ветка.** Для [поиска по сохранённым измерениям](quick-find.md#получить-только-готовые-результаты) можно указать нужное число результатов без новых сетевых запросов. Если задание прервалось с исчерпанным лимитом, [возобновите то же задание](run-stream-recovery.md#поведение-после-возобновления), чтобы завершить обработку очереди без увеличения лимита.

**Рабочая ветка.** Чтобы несколько процессов одного агента расходовали [общий лимит MCP](mcp-status.md#share-one-agent-budget-across-restarts), создайте файл один раз через `--init-budget` и передавайте тот же путь в `--budget-file`. Перезапуск не восстанавливает запас байтов.

**Рабочая ветка.** Для проверки остатка без запуска сервера используйте `proxy-workbench mcp-status --budget-status FILE` с абсолютным путём к файлу.

**Рабочая ветка.** Для фиксированного задания MCP добавьте `--run-robots` к `--allow-run` и [сохраните локальные правила](mcp-status.md#require-the-owners-local-robotstxt-rules) своего сервиса. При возобновлении программа перечитает их. Действия стороннего браузера остаются вне этого режима.

**Рабочая ветка.** Чтобы [отменить согласованное задание MCP](mcp-status.md#cancel-the-approved-run), запустите сервер с `--allow-run` и `--allow-cancel`. Клиент вызывает `cancel_run()` без номера задания. У того же ключа должны быть права чтения и управления заданием.

**Рабочая ветка.** Для [наблюдения за своей страницей с Crawl4AI](change-monitor.md#crawl4ai) подтвердите хост и метку владельца. Личный шлюз загрузит страницу, а локальный контейнер обработает проверенный ответ без доступа к сети.

**После 3.2.0, в исходниках.** При продолжении [проверки подготовленных TXT](api.md#check-a-large-local-list) с `check_as_collected` приложение снова сверяет файл и пропускает сохранённое начало. Бюджет на эти байты второй раз не расходуется. При [чтении стабильных результатов по страницам](api-results-performance.md) оставляйте фильтры прежними. В Python [подтвердите обработку результата](watch-jobs.md#acknowledge-processed-updates-in-python), вернув `True` из асинхронного обработчика после сохранения. Если процесс остановится до записи подтверждения, результат может прийти повторно.

<a id="export"></a>

## Выгрузить результаты

**В версии 3.2.0** для выгрузки локальных портов можно [задать порядок столбцов по заголовку CSV](group-csv.md#настройка-по-заголовку-csv-из-клиента). Для экспорта [передайте пул на Android](personal-nodes.md#export-a-checked-mix-of-files-and-subscriptions-in-desktop) после проверки до восьми своих HTTPS-сервисов. Каждый выбранный узел должен повторно пройти все цели. В сохранённой [серии HAR](owner-fetch.md#replay-one-entry-from-a-series) можно воспроизвести один ответ без сети. Команда [`region-presets prepare`](region-presets.md#prepare-a-country-for-checks-assets-and-dns-lab) сверяет параметры региона и DNS перед заменой зеркал.

**3.2.0.** Есть [автономный повтор проверенного обмена HAR](owner-fetch.md#replay-one-exchange-offline) с записью в новый файл. В истории парных проверок можно [выбрать доступы с двумя подтверждениями IPv6](personal-history.md#download-rows-confirmed-in-the-last-two-runs). Нужны сопоставимые результаты текущего сеанса. Для одного сайта можно [выгрузить адреса с двумя успешными проверками по IPv4 и IPv6](personal-history.md#download-proxies-that-reached-the-same-site-twice-over-both-families). В Desktop [скачайте проверенный ответ HAR](owner-fetch.md#replay-and-download-in-desktop) в закрытую папку. Перед выдачей комплектов можно [сверить отдельную версию клиента у каждого получателя](device-bundle.md#check-different-upgrades-of-the-same-client). Из зашифрованного файла [выгрузите две парные проверки через CLI или Python](personal-history.md#export-two-dual-family-runs-from-the-cli-or-python). Для [сверки сохранённого решения о доверии](vpn-policy.md#save-and-verify-a-batch-decision) нужны исходные данные и отдельно полученная контрольная сумма эталона.

**3.2.0.** Добавьте [проверенные записи MTProto на страницу SOCKS5](telegram-profile.md#add-mtproto-to-the-desktop-page). В загруженном HTML есть открытые пароли. При [переиздании комплектов](device-bundle.md#reissue-different-selections-after-an-update) подтверждайте новые пропуски отдельно для каждого получателя.

**Рабочая ветка.** В Desktop можно [выгрузить пул Android из файлов и подписок](personal-nodes.md#export-a-checked-mix-of-files-and-subscriptions-in-desktop). Храните `pool.txt` в закрытой папке. Для [разных наборов по клиентам](device-bundle.md#keep-a-different-selection-for-each-client) используйте `device-bundle --require-client-matrix --per-client-subsets` и подтвердите каждый пропуск отдельно.

**Рабочая ветка.** Для страницы приглашения можно подключить [подписанные инструкции по установке](device-invite.md#signed-install-guides). В версии 3.2.0 они проверяются заново перед печатью или сохранением PDF. С телефона можно [проверить порты по IPv4](vpn-share-tls.md#проверка-нескольких-портов-с-телефона) до трёх раз по одной ссылке. При выдаче ссылок [подтверждайте пропуск каждой несовместимой строки `socks5h`](device-bundle.md#approve-individual-uri-omissions) отдельно. Оставшиеся записи должны пройти проверку всеми выбранными клиентами. Для Android можно [собрать один пул из проверенных записей Trojan в файлах и подписках](personal-nodes.md#export-a-checked-mix-of-files-and-subscriptions-from-the-cli). Храните `pool.txt` в закрытой папке. Файл содержит пароли без ограничений по адресам назначения.

**Рабочая ветка.** В «Источниках» откройте «Мои прокси», отметьте проверенные личные SOCKS5 и выберите [QR для Telegram](telegram-profile.md#desktop). HTML содержит логины и пароли в открытом виде. Храните его в закрытой папке. При [обновлении региональных настроек](region-presets.md#update-several-countries-together) повторите `--country` для каждой нужной страны.

**Рабочая ветка.** [Выгрузите требования активных подписок](vpn-subscription.md#compare-core-versions-for-all-active-subscriptions-offline) и сверьте версии клиентов без сети командой `vpn-compat`. Для Telegram можно [собрать проверенные ссылки SOCKS5 и MTProto](telegram-profile.md#combine-checked-socks5-and-mtproto) на одной приватной странице. QR-коды содержат реквизиты.

**Рабочая ветка.** [Переиздайте несколько комплектов](device-bundle.md#reissue-several-bundles-together) в новую папку за одно подтверждение. В «Результатах» можно [сравнить проверенные поля JSON](owner-fetch.md#compare-verified-json-fields-in-desktop) в двух локальных HAR без повторения запросов.

**Рабочая ветка.** Перед передачей [проверьте комплекты](device-bundle.md#verify-the-files-before-handoff) без сети с `--verify-files` и исходными хешами манифестов. Для отбора адресов из текущих результатов подходит [старый текстовый отчёт ProxyBroker](proxybroker.md#reuse-a-saved-text-report).

**Рабочая ветка.** В разделе «Результаты → Журналы owner-har» [просмотрите сохранённую серию или сравните две](owner-fetch.md#review-saved-journals-in-desktop). После назначения локального DNS [откройте квитанцию отправки](vpn-subscription.md#reopen-a-dns-delivery-receipt) в том же сеансе сервера.

**Рабочая ветка.** В [парной проверке IPv6](personal-history.md#check-a-site-and-a-separate-ipv6-echo) отберите результаты по сайту, выходу или обоим признакам. Отметьте нужные строки. Выгрузка открытых паролей требует отдельного подтверждения. В [журнал проверенного JSON](owner-fetch.md#keep-verified-json-in-desktop) записывайте только тестовые ответы с известной контрольной суммой.

**Рабочая ветка.** Для [выгрузки выбранных личных узлов](personal-nodes.md#export-selected-rows-from-several-files) сохраните те же файлы и их порядок. Выгрузка может содержать реквизиты доступа. Для собственных подписанных запросов можно включить [журнал HAR в Desktop](owner-fetch.md#keep-a-diagnostic-journal-in-desktop). Он хранит в памяти до 100 отдельно одобренных измерений. Сохраните их перед выходом.

**Рабочая ветка.** Для сохранённой [проверки IPv6](personal-history.md#export-completed-site-and-echo-matches) задайте `--require exit` для адреса выхода или `--require site` для сайта. По умолчанию нужны оба подтверждения. В [`owner-har`](owner-fetch.md#compare-stability-and-speed-offline) можно сравнить доли успеха и медианы времени для двух серий без новых запросов.

**Рабочая ветка.** Перед проверкой SSH-серверов можно [рассчитать месячную стоимость](ssh-port.md#estimate-monthly-vps-costs) по своим тарифам командой `ssh-port estimate --quote ФАЙЛ`. Для автономной выгрузки правил или DNS доступен [подписанный список доменов](asset-catalog.md#select-a-signed-domain-blocklist).

**Рабочая ветка.** Для сверки [личных ссылок SOCKS5](telegram-profile.md#import-your-own-socks5-links) используйте `telegram-profile --socks-links FILE` с сохранёнными проверками. Для [комплекта нескольких клиентов](device-bundle.md#require-every-client-to-pass-in-offline-ci) параметр `--require-client-matrix` блокирует выдачу при ошибке или пропуске обязательной проверки.

В «Результатах» задайте фильтры и посмотрите итоговое количество. Для списка адресов по одному на строку выберите TXT, для таблицы — CSV, для передачи другой программе — JSON. Файл фиксирует состояние на момент выгрузки. Перед повторным использованием проверьте свежесть данных. Не публикуйте личные списки, пароли и отчёты диагностики.

Для повторной выгрузки без сетевых запросов укажите ту же папку данных.

```sh
proxy-workbench export --data ./my-run --top 20 --sort quality
```

**Рабочая ветка.** Для [пула Android](personal-vpn-android.md#export-from-workbench) выберите проверенные строки Trojan, сверьте их порядок и подтвердите повторную проверку. В `pool.txt` пароли хранятся открыто, ограничения сайтов из Desktop не переносятся. Передайте файл по защищённому каналу и удалите открытые копии после импорта.

**Рабочая ветка.** На этом компьютере можно [согласовать одну проверенную ревизию DNS для нескольких подписок](vpn-subscription.md#approve-one-dns-revision-for-several-local-subscriptions). Для выгрузки частного снимка по расписанию на локальном сервере доступны [Gitea Actions](export-events.md#schedule-a-private-snapshot-with-local-gitea-actions).

**Рабочая ветка.** В Linux после проверки подписки выберите [«Открыть в Clash»](vpn-share-tls.md#open-a-subscription-on-the-recipient-device). Обновите профиль в клиенте. Отзыв адреса не удаляет сохранённый профиль. Для [обновления регионального DNS в sing-box](vpn-subscription.md#deliver-a-measured-regional-dns-revision-to-local-sing-box) нужны повторный замер и согласие.

**Рабочая ветка.** Если ответ на [отчёт с телефона](vpn-share-tls.md#проверка-нескольких-портов-с-телефона) потерялся, нажмите «Отправить отчёт ещё раз» в той же вкладке в течение 12 секунд от начала проверки. Исходный срок на сервере сохраняется. Для каждого неподтверждённого порта Desktop показывает, успел ли сервер принять корректный запрос до получения отчёта.

**Рабочая ветка.** После [восстановления резервной копии ZeroOmega](omega-profile.md#restore-your-previous-route) повторно выберите прежний профиль. После возврата настроек браузер может использовать системный прокси.

**Рабочая ветка.** Для проверенного личного узла [выгрузите профиль локального порта с паролем](personal-nodes.md#export-a-local-port-for-mihomo-or-sing-box) для Mihomo или sing-box. Храните файлы в закрытой папке. Проверьте подключение к выбранному разрешённому сервису.

**Рабочая ветка.** Откройте **Ротирующий шлюз → Порты групп** и [сохраните локальные HTTP-порты в CSV](group-csv.md). Задайте порядок столбцов и разделитель под свой клиент. Файл не содержит паролей.

**Рабочая ветка.** Перед [обновлением регионального профиля sing-box](dns-lab.md#update-a-regional-sing-box-profile) сохраните предыдущую ревизию и хеши. Сверьте новый вариант перед заменой локального файла.

**Рабочая ветка.** Для [выгрузки в закрытый GitHub по расписанию](export-events.md#schedule-a-private-github-snapshot) укажите в `export-events github-workflow` список своих разрешённых адресов. Создание задания работает офлайн. Для запуска нужна отдельная установка на доверенном исполнителе закрытого репозитория. Адреса останутся в истории после истечения срока.

**Рабочая ветка.** Для разовой передачи [сохраните файл Git bundle](export-events.md#transfer-one-private-snapshot-offline) с выбранными локальными портами групп. Файл не зашифрован. Храните его в закрытой папке и сверяйте срок действия.

**Рабочая ветка.** В **Результатах** после успешной проверки личного узла можно [скачать профиль раздельного TUN](personal-nodes.md#download-from-desktop). Для переноса своих настроек SOCKS5 на телефон [создайте страницу Telegram из зашифрованного файла](telegram-profile.md#export-from-the-encrypted-file). Храните оба файла в закрытой папке. В странице и её QR-кодах реквизиты открыты.

**Рабочая ветка.** [Выгрузите личные прокси для IPv6](personal-history.md#export-ipv6-matches-for-your-program) из закрытого зашифрованного хранилища после проверки выхода и адреса назначения. Если вы включили логины и пароли, они попадут в текстовый файл. Для локальных портов можно [продолжить историю Git](export-events.md#continue-the-same-history) после сверки последнего коммита.

**Рабочая ветка.** Для работающего личного шлюза откройте **Шлюз → Инструменты разработчика → ZeroOmega** и [скачайте файл настроек](omega-profile.md#download-from-desktop). Сначала сохраните прежние настройки расширения. Восстановление из файла заменит их. Для периодических снимков локальных портов можно [создать отдельный частный репозиторий Git](export-events.md#private-git-repository-of-running-group-ports).

**Рабочая ветка.** Для активированной ссылки Clash [сверьте установленный Mihomo](vpn-subscription.md#check-the-installed-mihomo-core-from-desktop) перед закреплением профиля. Смена выбранных выходов приостановит выдачу до повторной проверки. Версия приложения на телефоне не проверяется.

**Рабочая ветка.** Добавьте локальный порт в [копию настроек ZeroOmega](omega-profile.md#add-a-gateway-to-your-existing-settings). В [профиле TUN для одного адреса](personal-nodes.md#export-a-split-tunnel) есть секрет узла. Храните каталог в закрытом месте.

**Рабочая ветка.** Для [передачи обезличенных отчётов](export-events.md#publish-reports-to-a-local-git-reader) используйте отдельный локальный репозиторий Git. Для [установки и обновления профиля сообщества](profile-gallery.md#local-sync) получите идентификатор одобренного коммита у модератора.

**Рабочая ветка.** Для [выдачи профиля одному роутеру](router-profile.md#serve-one-router-over-https) выберите частный адрес HTTPS и подтвердите IP роутера. Храните ссылку в закрытой папке и обновляйте замеры на компьютере. В Windows проверьте [права на сертификат и ключ](vpn-share-tls.md#windows-setup).

**Рабочая ветка.** [Подготовьте новый комплект](device-bundle.md#reissue-a-checked-bundle) для совместимых установленных клиентов. Прежние файлы сохранятся.

**Рабочая ветка.** В Windows с Python 3.13 и новее можно [периодически сохранять снимки работающих портов групп](export-events.md#periodic-private-snapshots-of-running-ports) в закрытой папке локального диска. После перезапуска порта подтвердите новый сеанс.

**Рабочая ветка.** Для [серии разрешённых замеров в одном HAR](owner-fetch.md#save-several-checks-in-one-har) используйте `owner-har --timeline`. Передайте прежний файл через `--before` и укажите новый путь для результата.

**Рабочая ветка.** Для [выгрузки одной очереди](proxybroker.md#save-a-queue-to-a-new-file) укажите источник и параметры `proxybroker find -f txt -o addresses.txt`. Перед [обновлением региональных настроек DNS](dns-lab.md#refresh-a-saved-regional-pair) остановите оба клиента и подтвердите новую ревизию.

**Рабочая ветка.** [Обновляйте файл роутера](router-profile.md#follow-my-proxies-without-re-exporting-checks) по истории проверок. По одному сохранённому снимку сервера можно [сверить профили нескольких клиентов](device-bundle.md#check-several-saved-profiles-with-a-server-snapshot).

**Рабочая ветка.** В настройках VPN [сохраните выход Podkop](router-profile.md#save-a-podkop-outbound-directly-from-vpn-setup). Перед записью профиля с зашифрованным DNS [проверьте его установленным sing-box](dns-lab.md#check-the-dns-profile-with-an-installed-sing-box).

**Рабочая ветка.** Отдельно [подтвердите имена DIRECT для локальной подписки](vpn-subscription.md#allow-exact-direct-exceptions-on-a-local-subscription). После активации [проверьте выдачу профиля](device-invite.md#как-читать-проверку-подключения). Для роутера можно [подготовить один выход Podkop](router-profile.md#prepare-a-podkop-outbound-from-the-cli).

**Рабочая ветка.** В настройках VPN [укажите два личных HTTPS-прокси в нужном порядке](vpn-devices.md#use-two-personal-https-proxies-in-order). Профиль Mihomo разрешает только один проверенный домен на порту TCP 443. Храните файл в закрытой папке.

**Рабочая ветка.** После обновления клиента [сверьте ранее сохранённый комплект](device-bundle.md#recheck-a-saved-bundle). В macOS и Linux можно [периодически сохранять снимки работающих портов групп](export-events.md#periodic-private-snapshots-of-running-ports).

**Рабочая ветка.** В настройках VPN [сохраните ссылки Passwall2 и измерения](router-profile.md#save-passwall2-links-directly-from-vpn-setup) для одного и того же набора.

**Рабочая ветка.** Для роутера OpenWrt [просмотрите ссылки Passwall2](router-profile.md#prepare-passwall2-links-from-the-cli) и подтвердите сохранение файла. Для обновления из локальных файлов нужно отдельное согласие.

**Рабочая ветка.** Для [экспорта из тома Compose](workspace-plan.md#экспорт-из-тома-compose) штатно остановите API и сохраните том. Принудительное завершение может оставить незаписанные изменения SQLite. Скачанные файлы 3.1.0 можно [сверить по списку](download-warnings.md#локальная-сверка-sha-256).

**Рабочая ветка.** Для [выдачи образов раннерам](oci-cache.md#serve-private-ci-runners-over-mutual-tls) настройте взаимный TLS и укажите IP и отпечаток сертификата каждого клиента.

**Рабочая ветка.** Чтобы после сбоя сохранить [сводки выдачи](export-events.md#collect-summaries-on-disk) без повторов, используйте `export-events --collect`. Сводки не содержат самих адресов. [Постраничное чтение](proxybroker.md#resume-a-saved-queue) продолжает работу с тем же файлом по курсору.

**Рабочая ветка.** Чтобы сохранить сводки по одной коллекции в [отдельную локальную папку](export-events.md#archive-reports-for-one-collection), используйте `export-events --archive DIR --collection ID --once`.

**Рабочая ветка.** В настройках VPN выберите HomeProxy и [сохраните checks.json вместе со ссылками](router-profile.md#choose-the-best-measured-nodes) для отбора лучших узлов в CLI. Храните оба файла вместе без правок. Для [обновления с диска](router-profile.md#refresh-homeproxy-from-local-files) проверьте исходные данные и отдельно подтвердите целевой файл.

**Рабочая ветка.** Для [активированной подписки устройства](vpn-subscription.md#require-a-compatible-core-on-an-activated-device) можно задать минимальную и установленную версии ядра. При несовместимой или неизвестной версии обновление блокируется, в том числе по условному запросу. Для локальных программ [сохраните только выбранные порты групп](export-events.md#private-archive-of-local-group-ports) в закрытой папке.

**Рабочая ветка.** Используйте [telegram-profile --batch](telegram-profile.md#choose-a-saved-address), чтобы получить локальную страницу для 1–32 своих проверенных адресов SOCKS5 без паролей. Храните её в закрытой папке. Истечение срока актуальности не отзывает скопированные ссылки.

**Рабочая ветка.** Для [выгрузки своих настроек MTProto](telegram-profile.md#export-your-own-mtproto-addresses) начните с `telegram-profile --mtproto FILE`. Подтвердите выбранные строки перед сохранением. Секреты в HTML и QR-кодах не зашифрованы. Подключение к Telegram не проверяется.

**После 3.2.0, в исходниках.** Откройте «Результаты → Сравнение редиректов по регионам (HAR) → Сравнить два HAR из Workbench». Выберите [две однотипные записи](redirect-report.md#compare-two-workbench-hars-in-desktop) и [сравните задержки и отказы](redirect-report.md#finding-slowdowns-and-failures). При работе с [резервной копией ZeroOmega](omega-profile.md#download-from-desktop) сохраните оригинал. Перед восстановлением изменённой копии проверьте имя нового профиля и порт.

<a id="faq"></a>

## Частые вопросы

### Как отбирать адреса по странам без внешних запросов?

В настройках базы стран укажите локальный CSV DB-IP Country Lite либо его gzip-файл. В терминале используйте `--geoip-db`. Каждая строка задаёт первый IP, последний IP и код страны. Неизвестная страна не проходит фильтр. Страна адреса подключения может отличаться от страны IP, который видит сайт. [Задача №5](https://github.com/DavidVoitenko/proxy-workbench/issues/5)

### Можно ли запустить приложение на NAS без графического интерфейса?

Да. В [инструкции Docker](docker.md) описана рабочая ветка. Задайте разные пароли для API и шлюза, сохраняйте том с данными. Для уже готовой выгрузки достаточно запустить службы `api` и `gateway`. В новом пустом томе до первой проверки и выгрузки адресов нет. [Задача №4](https://github.com/DavidVoitenko/proxy-workbench/issues/4)

### Как предложить источник?

В рабочей ветке откройте **Источники → Предложить источник**. Сначала поищите совпадение в каталоге. Просмотрите счётчики и отправляйте только разрешённую к публикации ссылку. Если источник уже есть, его можно включить для следующего сбора. [Подготовка заявки](source-proposal.md) · [Задача №6](https://github.com/DavidVoitenko/proxy-workbench/issues/6)

Оставьте поле репозитория пустым для GitHub проекта или [выберите репозиторий на GitHub либо Gitea](source-proposal.md#send-a-proposal-to-a-different-repository). При открытии формы сервер получит черновик. Отправьте его сами после проверки.

### Какие изменения есть в моей версии?

Сравните свою версию со [списком выпусков](https://github.com/DavidVoitenko/proxy-workbench/releases). [Матрица разработки](implementation.ru.md) описывает рабочую ветку. Оставить предложение можно в [обсуждении плана №17](https://github.com/DavidVoitenko/proxy-workbench/issues/17).

**Рабочая ветка.** Для повторной проверки [локального DoT или DoH](dns-lab.md#reuse-a-dot-or-doh-selection-in-dns-lab) используйте `dns-lab run-profile` с сохранённым выбором, исходным профилем и тем же сертификатом CA. Настройки DNS компьютера не меняются.

**Рабочая ветка.** Перед обновлением остановите работу с базой. [Зашифрованную копию](update-preflight.md#create-an-encrypted-recovery-point) можно проверить и восстановить в новую папку. Для диагностики доступны [сравнение TCP и UDP](network-lab.md#compare-tcp-and-udp-with-one-group-profile), [анализ HAR](redirect-report.md#before-and-after-a-network-change) и [проверка PAC](corporate-pac.md). Если восстановление прервалось, остановите прежний процесс и [повторите команду](update-preflight.md#check-the-saved-point-and-rehearse-a-restore) с `--resume-restore` для того же архива и папки.

**Рабочая ветка.** На Mac, если модель Apple ещё не готова, можно [явно выбрать запущенную локальную модель Ollama](local-explanation.md#in-the-desktop-app). Для сравнения нескольких сбоев используйте [историю наблюдений](target-health.md#review-incidents-and-recovery). Перед обновлением [проверьте открытие базы](update-preflight.md#rehearse-database-opening) на временной копии.

**Рабочая ветка.** После входа в Wi-Fi [панель восстановления](vpn-wake.md#recovering-an-interrupted-setup-after-wake) обновит статус сама. Для нового выпуска ссылки потребуется подтверждение. Чтобы [сравнить снимки](vpn-leaks.md#combine-observer-and-webrtc-files-offline), добавьте в панели настройки VPN необязательные файлы WebRTC к наблюдениям до и после подключения. Для двух замеров на своём сервисе выберите [парную проверку](vpn-leaks.md#measure-twice-with-one-approval) и не закрывайте вкладку. Подключение профиля VPN подтвердите отдельно. Адреса можно вывести на экран на 60 секунд, в выгрузку они не попадут.

**Рабочая ветка.** [Desktop отслеживает потерю маршрута](vpn-wake.md#events-and-limits) и без открытой вкладки. После возврата сети заново подтвердите выдачу ссылки.

**Рабочая ветка.** В Linux с NetworkManager можно включить [временный WireGuard](wireguard-profile.md#временный-wireguard-в-desktop-linux) в разделе «Шлюз». Задайте `PROXY_WORKBENCH_HOST_VPN=1` до запуска. Подтверждение подключения может изменить маршруты и DNS всего компьютера.

**Рабочая ветка.** В разделе «Источники» откройте настройку VPN и создайте приглашение по HTTPS. Чтобы [показать свои снимки на телефоне](device-invite.md#invitation-pictures), приложите их до передачи ссылки. Их увидит первый получатель, активировавший приглашение.

**Рабочая ветка.** Перед сохранением файла можно [сверить версии с установленным ядром](device-bundle.md#create-a-snapshot-from-the-installed-server-core). Выбирая [прямые исключения для своих сайтов](country-routes.ru.md#как-подключаться-к-своим-сайтам-напрямую), подтвердите показ IP вашей сети. [Отдельная выгрузка UDP](vpn-devices.md#separate-measured-exports) использует измеренный адрес.

**Рабочая ветка.** В настройке VPN [проверьте до трёх портов с телефона](vpn-share-tls.md#check-up-to-three-ports-on-the-same-server) по одной ссылке. Понадобятся частный HTTPS-адрес, настроенные порты и согласие получателя. Для WhatsApp доступен [отдельный запуск на своём сервере Linux](whatsapp-proxy.md#review-and-start).

**Рабочая ветка.** [Сверьте требования сервера и клиентов](device-bundle.md#apply-the-servers-client-requirements) до выгрузки. Для [защищённого DNS в Mihomo](dns-lab.md#export-dot-or-doh-to-mihomo) проверьте, что клиент доверяет издателю сертификата. Для [обновления OpenClash](router-profile.md#refresh-openclash-from-a-local-subscription) выберите локальный файл подписки.

<a id="help"></a>

## Решение проблем

**Рабочая ветка.** Если Webshare перестал отвечать, [повторите сверку в Desktop](provider-allowlist.md#retry-verification-on-an-unstable-connection). Дополнительное чтение не повторяет изменение. На телефоне [восстановите прерванную отправку отчёта](vpn-share-tls.md#repeat-a-check-after-an-interruption) в прежней вкладке до истечения срока.

**Рабочая ветка.** В разделе «Настройка VPN → Доступ устройств» [сверьте и назначьте проверенную редакцию DNS](vpn-subscription.md#use-the-desktop-panel) для локальных подписок. Обновите каждый клиент и проверьте отправку до закрытия панели. Импорт файла проверьте в самом клиенте.

**Рабочая ветка.** После паузы [Proxy-Cheap и Proxy-Seller](provider-adapters.md#retrying-proxy-cheap-and-proxy-seller-after-a-pause) сверяют аккаунт и записи перед повторным запросом из зашифрованного файла. После обновления [проверьте сохранённые профили и состав коллекций](update-preflight.md#check-the-running-app-after-an-update) перед удалением резервной копии.

**Рабочая ветка.** После обрыва откройте прежний зашифрованный файл для [продолжения обновления Decodo](provider-adapters.md#recovering-a-decodo-refresh). Для [Proxy-Seller](provider-adapters.md#proxy-seller) подтвердите замену реквизитов перед применением. Число записей при такой замене может не измениться. В [сводке](provider-adapters.md#review-a-provider-list-before-applying-it) видны смена паролей, адресов и логинов, правки страны и конфликты. Чтобы узнать остаток серии SSH, укажите исходные профили и [`--status ИМЯ`](ssh-port.md#inspect-saved-progress-offline).

**Рабочая ветка.** В Linux до переподключения запустите [`vpn-policy linux-status --wait-recovered 90`](vpn-linux-status.md#wait-for-recovery-after-a-wi-fi-interruption). После восстановления администратору нужно заново снять состояние сетевого экрана. Прошлое восстановление не засчитывается.

**Рабочая ветка.** Перед применением [перенесённых параметров DNS](dns-lab.md#apply-a-transferred-release) проверьте издателя и хеш. Если [откат LXC](proxmox.md#если-обновление-прервалось) прервался, проверьте сохранённую версию.

**Рабочая ветка.** Если изменение Webshare прервалось, [сверьте сохранённое добавление](provider-allowlist.md#recover-an-interrupted-home-addition) перед повторной отправкой. [Предложения замены](provider-replacement.md#rank-webshare-proposals-in-desktop) не расходуют квоту. Прерванную загрузку можно [продолжить с тем же подписанным манифестом](update-mirrors.md#resume-an-interrupted-fetch).

**Рабочая ветка.** Для управляемых установок доступны [Kerberos для корпоративного прокси Windows](corporate-pac.md#windows-kerberos), [команда администратора на Mac](vpn-macos-service.md#control-an-installed-job), [комплекты Home Assistant](home-assistant.md#комплект-локального-приложения) и [автономная проверка выпуска](signing.md#repeat-the-check-offline).

**Рабочая ветка.** После обрыва [загрузки подписанного набора](asset-catalog.md#resume-an-interrupted-pair-download) повторите команду с тем же подтверждением. В [Proxmox](proxmox.md#если-обновление-прервалось) проверьте незавершённое обновление перед восстановлением или откатом.

**Рабочая ветка.** Если пропала связь, проверьте [доверенную сеть и выход](trusted-networks.md#choose-a-private-exit-for-each-trusted-network). Перед включением [DIRECT в PAC](corporate-pac.md#запуск-из-desktop) подтвердите каждое имя. Сервис сможет увидеть ваш прямой адрес.

**Рабочая ветка.** Перед выпуском можно [составить приватный отчёт о предупреждении Windows](download-warnings.md#приватный-пакет-для-разбора-предупреждения-windows) и [проверить результат установки через WinGet](package-managers.md#check-the-catalog-trees-from-actions). Файлы вендорам не отправляются.

**Рабочая ветка.** Если несколько сервисов отказали одновременно, [сопоставьте прямые проверки и восстановление связи](target-health.md#check-for-a-shared-internet-connection-failure) перед удалением прокси.

**Рабочая ветка.** При смене Wi-Fi в Windows [сверьте текущее подключение](vpn-wake.md#events-and-limits) перед возобновлением личного шлюза. Если панель задач перезапустилась, см. [восстановление значка в трее](platform-tray.md#windows-explorer-restarts).

**Рабочая ветка.** Остановите личный порт перед [сверкой и обновлением корпоративного PAC](corporate-pac.md#personal-pac-update). На Mac [проверьте состояние службы](vpn-macos-status.md) от обычной учётной записи.

**Рабочая ветка.** Для замеров до и после подключения можно [запустить свой HTTPS-наблюдатель](vpn-leaks.md#prepare-the-measurement-service). Для автономной проверки ядра доступен [локальный помощник на Rust](vpn-helper.md#check-the-installed-core).

**Рабочая ветка.** После полной синхронизации Webshare [сверьте предложенную замену](provider-replacement.md#find-a-single-webshare-change) и проверьте её перед приёмкой. Для SSH [проверьте HTTPS своего сервиса](ssh-port.md#checking-https-with-my-proxies) через открытый порт.

**Рабочая ветка.** Откройте [Недавние ошибки](error-messages.md), чтобы скопировать один переведённый отчёт. В **Результатах** команда [Разобрать проверку](check-explanation.md) работает с сохранёнными данными без повторного запроса. Нажмите Esc, чтобы закрыть карточку и перейти к другому результату. Для проверки локального обновления перед установкой используйте [update-preflight](update-preflight.md) с доверенным открытым ключом издателя.

**После 3.2.0, в исходниках.** В разделе «Результаты → Ошибки локальных проверок» выберите последнее задание и нажмите [«Диагностика за период»](target-health.md#diagnose-a-period-in-desktop). Укажите первое задание и сервис, затем нажмите «Сопоставить сохранённые данные». Если менялся набор адресов или нет независимых контрольных замеров, вывод о повторном отказе одного прокси может остаться неопределённым. При [противоречивой проверке IP](connection-review.md#check-my-ip-or-a-measured-exit) действует прежний срок паузы.

### Прогресс останавливается при замере скорости

Для первого прохода оставьте поле URL замера скорости пустым. Затем выберите несколько адресов и свой файл для измерения. В рабочей ветке ограничьте объём и общую длительность загрузки, например `--speedtest-bytes 5000000 --speedtest-timeout 12`. Общий таймер охватывает весь файл, в том числе медленную непрерывную передачу. [Лимиты замера](speed-test.md) · [Задача №33](https://github.com/DavidVoitenko/proxy-workbench/issues/33)

### Как изменить язык терминала?

До запуска задайте `PROXY_WORKBENCH_LANG=ru` или `PROXY_WORKBENCH_LANG=en`. В PowerShell используйте `$env:PROXY_WORKBENCH_LANG = 'ru'`. В оболочке POSIX используйте `export PROXY_WORKBENCH_LANG=ru`. Язык графического интерфейса выбирается отдельно. [Задача №2](https://github.com/DavidVoitenko/proxy-workbench/issues/2)

### В «Свежих» нет результатов

Проверьте адрес сайта, ожидаемый ответ, время последнего замера и профиль. Если сервис вернул 429 или 503, дождитесь окончания паузы. Если не работает один логин, проверьте его и срок оплаты в личном хранилище. [Сообщения об ошибках](error-messages.md) · [Подробное руководство](guide.ru.md)
