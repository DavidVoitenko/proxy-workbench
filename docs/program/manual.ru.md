---
layout: manual
lang: ru
title: Первые шаги в Proxy Workbench
description: Установка, первая проверка личного списка, подключение к шлюзу, API, выгрузка и решение частых проблем.
---

# Первые шаги в Proxy Workbench

[Версия 4.7.0](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v4.7.0) · [Что изменилось](https://github.com/DavidVoitenko/proxy-workbench/blob/main/CHANGELOG.md) · [Планы](../development/next.md#ru)

В конце каждого раздела можно раскрыть дополнительные инструкции.

[Карта возможностей](https://proxyworkbench.com/roadmap.html) · [Настройка VPN](../development/vpn-preview.ru.md) · [Статус функций VPN](https://proxyworkbench.com/roadmap.html?list=tunnel)

<a id="install"></a>

## Установка Proxy Workbench

Проще всего выбрать файл на [странице загрузки для вашего устройства](https://proxyworkbench.com/download.ru.html).

Предпочитаете терминал? В Windows, macOS и Linux можно [установить программу одной командой](../start/connect.ru.md#one-command), заранее посмотреть план или выбрать версию.

> **Установщики не подписаны издателем.** Сравните SHA-256 с доверенным значением для того же файла. Если оно отсутствует или не совпадает, не открывайте файл. [Предупреждения при загрузке](download-warnings.ru.md). Сверка суммы не подтверждает издателя.

- **Android 8+ (телефоны, планшеты, Android TV)** · [APK (ARM64, большинство телефонов)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/workbench-vpn-4.7.0-android-arm64.apk) · [ARMv7](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/workbench-vpn-4.7.0-android-armv7.apk) · [x86-64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/workbench-vpn-4.7.0-android-x86_64.apk) · [Инструкция по шагам](../start/phone-android.ru.md)
- **Mac с чипом M (Apple Silicon)** · [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy-workbench-4.7.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy-workbench-4.7.0-macos-arm64.zip)
- **Mac · Intel** · [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy-workbench-4.7.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy-workbench-4.7.0-macos-x86_64.zip)
- **Windows x64** · [Установщик](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy-workbench-4.7.0-windows-x64-setup.exe) · [Переносимый ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy-workbench-4.7.0-windows-x64-portable.zip)
- **Linux** · [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy-workbench-4.7.0-linux-x86_64.AppImage) · [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy-workbench-4.7.0-linux-arm64.AppImage). Разрешите запуск файла в его свойствах или командой `chmod u+x ФАЙЛ`, затем откройте его. Начиная с версии 4.8.0 на [странице загрузки](https://proxyworkbench.com/download.ru.html) есть файл **.deb** для Ubuntu, Debian, Mint, Kali и Zorin OS и файл **.rpm** для Fedora и openSUSE. [Они ставятся двойным щелчком](../start/free-vpn-linux.ru.md#package).
- [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy_workbench-4.7.0-py3-none-any.whl) · [Полный архив исходников](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy-workbench-v4.7.0.tar.gz) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/SHA256SUMS)

Перед установкой сохраните резервную копию данных. С версии 4.8.0 для ноутбуков Windows с процессором ARM есть [свои файлы](../start/free-vpn-windows.ru.md), а установщик говорит на языке вашей Windows. В Windows 11 ARM64 значок в трее может не появиться. Нажмите **Alt+Tab** и выберите окно Proxy Workbench или запустите приложение ещё раз.

**Установка wheel.** После проверки SHA-256 активируйте отдельное окружение с Python 3.11 или новее. Выполните команды в папке загрузки.

```sh
python -m pip install ./proxy_workbench-4.7.0-py3-none-any.whl
proxy-workbench
```

На компьютере с Python 3.11+, Git и pipx можно также установить версию из тега и запустить приложение.

```sh
pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@v4.7.0
proxy-workbench
```

Если команда недоступна после установки, выполните `pipx ensurepath` и откройте новый терминал. В папке с исходниками используйте `Start.bat`, `Start.command` или `./run.sh`.

**Новый компьютер или приложение больше не нужно?** Один файл с паролем заберёт серверы, подписки и настройки. Другая страница вернёт компьютер в прежнее состояние и поставит галочку после каждого проверенного шага. [Перенести на другой компьютер или удалить приложение](uninstall.ru.md).

**После подключения страницу можно закрыть.** Если подключение пропадёт, компьютер покажет сообщение и скажет, видят ли сайты ваш адрес. [Настройки подключения к интернету](../vpn/internet-connection.ru.md). Там же написано, как [выпустить некоторые программы без VPN](../vpn/internet-connection.ru.md#выпустить-некоторые-программы-без-vpn), [блокировать рекламу и слежку](../vpn/internet-connection.ru.md#блокировать-рекламу-и-слежку) и [не подключаться через некоторые страны](../vpn/internet-connection.ru.md#не-подключаться-через-некоторые-страны).

**Обновления ставятся сами.** Установленная программа раз в сутки спрашивает GitHub о новой версии, скачивает и проверяет её, а ставит, когда вы выходите. Кнопка **Обновить сейчас** в разделе **Как это работает → Обновления** делает это сразу, подключение потом вернётся. На Mac новую программу нужно самому перетащить в папку **Программы**. На Mac и Linux можно [не прерывать связь при обновлении](auto-update.ru.md#без-обрыва-связи). Для pip и pipx показывается команда. [Как работают обновления и как их выключить](auto-update.ru.md). Без GitHub новую версию можно поставить и [из файла с флешки](auto-update.ru.md#из-файла). Скачали новую версию сами? Откройте её, и она займёт место старой. [Обновиться вручную или вернуться на прошлую версию](old-versions.ru.md). Там же, в **Обновлениях**, есть **Запасные места для скачивания**. Начиная со следующего обновления после 4.8.0, они находят подписанные обновления на `raw.githubusercontent.com`, `cdn.jsdelivr.net` и по вашему адресу HTTPS, когда GitHub не отвечает, с проверкой отдельным ключом проекта ([подробнее](../start/without-internet.ru.md#запасные-места-на-компьютере-и-android)). Откуда взяты последний список и обновление, видно в **Диагностике**.

<details markdown="1">
<summary>Обновление, резервные копии и восстановление</summary>

**При наличии подписанного каталога.** В «Подписанных пакетах данных» можно [вместе подготовить Desktop, ядро и данные](../development/asset-catalog.md#prepare-updates-in-desktop). Предпросмотр не начинает загрузку. Перед сменой зеркал [сравните списки для своей страны](../proxies/region-presets.md#compare-and-replace-mirrors-in-desktop). После перезапуска сверяйте список проверенных файлов и подтвердите загрузку недостающих. Если загрузка установщика прервалась, [повторите исходный запрос](../development/update-preflight.md#continue-after-an-interrupted-mirror-download). Программа проверит подписанный каталог и использует полностью полученный файл.

[Сборка с закреплёнными ключами](update-mirrors.md#build-with-separate-asset-and-desktop-keys) предназначена для распространителей с независимо проверенными открытыми ключами.

[Проверить все копии базы](storage.md#verify-every-local-database-backup) можно командой `backup verify --all --data ./work --json`. Для [проверки части файлов выпуска](../development/signing.md#repeat-the-check-offline) укажите `--subset`, доверенное подтверждение происхождения и полный исходный `SHA256SUMS`.

Если база не открывается, [проверьте план восстановления](storage.md#recover-the-last-good-database-backup) и свободное место на целевом диске. Подойдёт копия рабочей папки только для чтения. Для [дозагрузки установщика](update-mirrors.md#resume-an-interrupted-fetch) используйте прежний план. Чтобы [вернуться к копии до ошибочной правки](storage.md#recover-the-last-good-database-backup), добавьте `--before YYYY-MM-DDTHH:MM:SSZ` при просмотре и восстановлении. Для [одновременной загрузки Desktop и подписанных файлов](../development/asset-catalog.md#prepare-desktop-mihomo-and-data-in-one-run) укажите `--parallel` при просмотре и подтверждении плана.

Команда [`asset-catalog prepare`](../development/asset-catalog.md#prepare-desktop-mihomo-and-data-in-one-run) за одно подтверждение загружает в кеш подписанные данные, ядро Mihomo и установщик Desktop. Если свежая копия базы повреждена, [найдите последнюю исправную](storage.md#recover-the-last-good-database-backup) и сверьте план восстановления в новую папку.

Для [проверки происхождения файла](../development/signing.md#repeat-the-check-offline) с отдельным списком `SHA256SUMS` укажите `verify-release check --checksums ПУТЬ`. Чтобы продолжить [загрузку Mihomo](../development/asset-catalog.md#install-the-mihomo-core-from-signed-mirrors), сохраните вместе оба файла прогресса.

Если [файл восстановления пропал](../development/update-preflight.md#retry-after-losing-the-encrypted-backup), сверьте путь и контрольную сумму новой копии текущих данных перед подтверждением. При обновлении [подписанного набора](../development/asset-catalog.md#include-the-signed-domain-filter) Workbench сверяет местные файлы с новым каталогом и загружает недостающие или изменившиеся компоненты.

Если обновление прервалось до записи квитанции, [сохраните зашифрованную копию и папку установки](../development/update-preflight.md#check-the-running-app-after-an-update). Повторите проверку с прежней фразой. Перед переносом каталогов [проверьте сохранённое подтверждение выпуска](../development/package-managers.md#update-local-checkouts-from-a-validated-artifact).

В разделе «Источники» [проверьте подписанный набор данных](../development/asset-catalog.md#apply-a-signed-data-set-in-desktop) перед загрузкой, применением или откатом. Сохраните первый `set_sha256` вне каталога данных. Для больших баз [храните файл отпечатков](../development/update-preflight.md#check-the-running-app-after-an-update) вместе с квитанцией обновления.

Для общего обновления источников, профилей проверок, GeoIP и фильтра доменов используйте [`asset-catalog update-set --with-filter`](../development/asset-catalog.md#include-the-signed-domain-filter). Сверьте все четыре компонента перед подтверждением.

Перед обновлением [подписанной переносимой сборки Windows](portable.md#recover-a-signed-windows-kit-after-a-failed-upgrade) сохраните пакет и профиль командой `backup`. Для восстановления в новую папку укажите сохранённый хеш и идентификатор копии в `restore`.

Для проверки нескольких [файлов одного выпуска](../development/signing.md#repeat-the-check-offline) повторите `--file ПУТЬ` в автономной команде. Держите файлы и `SHA256SUMS` в одной папке. После перезапуска [проверьте состояние базы](../development/update-preflight.md#check-the-running-app-after-an-update). Сравнение количества записей не исключает замену данных. Для проверки папки укажите `--platform` для каждой ожидаемой платформы.

Для [возврата предыдущего подписанного набора](../development/asset-catalog.md#restore-the-previous-complete-set) остановите другие процессы чтения, вызовите `asset-catalog restore-set` с `--preview` и подтвердите новый хеш. Нужны оба выпуска. Workbench не загружает базу стран, пока восстановление не завершено.

Чтобы [повторить проверку релиза без сети](../development/signing.md#repeat-the-check-offline), выполните `proxy-workbench verify-release save` на доверенном компьютере с интернетом. Сохраните хеш доказательств и коммит отдельно. Для автономной проверки передайте их и полный комплект загрузок команде `proxy-workbench verify-release check`. Для обеих команд нужен `gh`.

Для одного файла из полного набора доказательств примените `verify-release check vVERSION --file FILE` с прежними доказательствами, хешем и коммитом. Положите рядом `SHA256SUMS`. Результат относится только к этим двум файлам.

Перед установкой TUN в Windows [сверьте комплект и состояние системы](../development/vpn-windows-service.md#offline-preflight) с помощью `Test-WindowsTunnel.ps1` в обычном 64-разрядном PowerShell. При отказе или неполном результате остановите установку. Скрипт ничего не устанавливает и не запускает службу.

[Workbench VPN для Android](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.6.0/workbench-vpn-4.6.0-android-arm64.apk) работает на устройствах с Android 8 и новее ([версии 4.6.1 нужен Android 10](../phone/old-android.ru.md)): телефонах, планшетах, Android TV и Chromebook. По ссылке файл почти для любого телефона. [Для ТВ-приставок, старых телефонов и Chromebook нужен другой](../development/vpn-preview.ru.md#какой-файл-скачать). [Перенесите зашифрованный пул из Desktop](../development/vpn-preview.ru.md#личный-пул-для-android) и подключитесь к своим серверам Trojan/TLS. Чтобы подключиться через определённую страну, откройте **Страны** и [нажмите на любую страну списка](../phone/personal-vpn-android.md#choose-a-country): приложение проверит её серверы и подключится, только если сайты действительно видят эту страну. При включённом VPN страница [**Скорость и чистота**](../phone/personal-vpn-android.md#check-speed-address-and-leaks) показывает скорость, каким сайты видят адрес и не идёт ли что-то мимо VPN. **Ещё → Бесплатные прокси** [находит работающие HTTP и SOCKS5](../phone/personal-vpn-android.md#коротко-по-русски). Чтобы передать приложение другому, откройте **Ещё → Поделиться приложением**: там код и ссылка на GitHub, а [**GitHub не открывается?**](../phone/personal-vpn-android.md#коротко-по-русски) передаёт само приложение. Как поучаствовать, показывает страница [**О проекте**](../phone/personal-vpn-android.md#коротко-по-русски): с неё открываются сайт, бот и канал в Telegram, YouTube, TikTok, Instagram и GitHub. Владельцев iPhone **Поделиться приложением** и **Раздать VPN** ведут к боту и на страницу для iPhone, а о новой версии есть ссылка на канал. Чтобы перенести настройки на новый телефон, откройте **Ещё → Перенести на другой телефон** ([подробнее](../start/phone-android.ru.md#перенести-на-другой-телефон)).

Для [загрузки на другой компьютер](update-mirrors.md#fetch-for-another-computer) укажите `--fetch-target` и отдельный кеш. Установка не запускается. Перед выдачей профиля [проверьте, что именно импортировал Hiddify Core](../phone/device-bundle.md#check-a-hiddify-core-import).

Для [подписанных файлов и ядра](../development/asset-catalog.md#mirror-behavior) можно согласовать собственное зеркало HTTPS с публичным DNS-именем. Отдельно сверьте адрес и ключ издателя.

Для [загрузки подписанных данных и ядра через jsDelivr](../development/asset-catalog.md#use-a-pinned-github-tree-through-jsdelivr) укажите репозиторий и полный хеш коммита в `--mirror jsdelivr:OWNER/REPO@COMMIT`. Ключ издателя и хеш каталога остаются обязательными.

Для [подписанных обновлений Desktop](update-mirrors.md#use-a-pinned-github-tree-through-jsdelivr) также доступно зеркало `jsdelivr:OWNER/REPO@COMMIT`. Укажите полный хеш коммита. Перед загрузкой проверьте закреплённый каталог и версию.

Для [AppImage на FAT32](portable.md#fat32-usb-drives-on-linux) в Linux нужен доверенный том с разрешением на запуск и закрытыми для других пользователей файлами и каталогами. Перед извлечением накопителя выполните `--quit` и дождитесь завершения приложения.

На Linux [проверьте трей при входе](platform-tray.md#x11-sign-in-check). Меню теперь обновляется сразу после появления адреса локального интерфейса.

[Установите службу в LXC или восстановите её](../gateway/proxmox.md#развернуть-одной-командой-с-автозапуском). Для просмотра последнего снимка очереди [включите административную панель](../automation/home-assistant.ru.md#снимок-из-lxc) в Home Assistant Supervisor.

Для выпуска Windows через [SignPath](../development/signing.md#signpath-foundation-for-windows) нужны принятый проект и отдельные подтверждения подписи. Старые загрузки остаются без изменений.

В Desktop откройте раздел подписанных данных и [проверьте зеркала для установки Mihomo](../development/asset-catalog.md#install-mihomo-in-desktop). Сверьте версию и хеши, затем отдельно подтвердите установку. Ядро не запускается.

В поддерживаемой установленной сборке Mac или Windows x64 выберите [«Обновить до…»](../development/update-preflight.md#update-from-a-live-signed-release-notice) после получения подписанного каталога. Подтвердите загрузку и сверку подписей. Оставьте вкладку открытой для перехода к резервному копированию. Сохраните парольную фразу отдельно. Неподписанные сборки 3.1.0, 3.2.0 и 3.3.3 не поддерживают этот путь.

Для [докачки Mihomo](../development/asset-catalog.md#install-the-mihomo-core-from-signed-mirrors) используйте `asset-catalog update-core --preview --resume` с подписанным каталогом и согласованными зеркалами. После сверки версии и хешей подтвердите установку офлайн.

Перед обновлением переносимой версии Linux [сохраните AppImage и профиль](portable.md#recover-a-linux-appimage-after-a-failed-upgrade), а идентификатор копии держите отдельно. При [потере ответа Proxmox](../gateway/proxmox.md#если-обновление-прервалось) повторите восстановление с прежними хешем и идентификатором.

Чтобы [восстановить выбор подписанных наборов](../development/asset-catalog.md#recover-lost-bundle-history), укажите исходный хеш при новом предпросмотре. При [обновлении из галереи](../proxies/profile-gallery.md#local-sync) параметр `--keep-local-as` сохраняет изменённый профиль под отдельным именем.

В Windows x64 для [обновления переносимой копии](portable.md#upgrade-a-signed-windows-kit-and-keep-the-previous-copy) сохраните оба подписанных ZIP. Для установленной копии [подтвердите перезапуск](../development/update-preflight.md#what-permits-the-restart) после успешной установки и сверки. Оба способа требуют подписи, которой у загрузок 3.1.0, 3.2.0 и 3.3.3 нет.

Чтобы [обновить источники, проверки и GeoIP](../development/asset-catalog.md#update-sources-checks-and-geoip-together) с одобренных зеркал, сверьте оба выбора перед применением. После обрыва повторите предпросмотр.

В Linux [обновите переносимый AppImage](portable.md#upgrade-a-linux-appimage-and-keep-the-previous-copy) в отдельной приватной папке. Остановите прежнюю копию и сверьте хеши обоих образов. Сохраните прежнюю программу и профиль для возврата.

Проверьте [установку pipx в Chrome](../development/python-package.md#test-the-installed-interface-in-chrome) через локальный индекс. Если на Mac прервался возврат резервной копии, [сверьте данные и продолжите восстановление](../development/update-preflight.md#retry-a-macos-desktop-restore-after-a-forced-exit).

В Desktop можно [проверить параметры и продолжить загрузку с зеркал](update-mirrors.md#download-in-desktop). Предварительно сверьте ключ издателя, выпуск и контрольную сумму. Установка выполняется отдельно.

[Перенесите настройки переносимой сборки](portable.md#transfer-settings-between-windows-and-linux) между Windows и Linux AppImage. JSON не зашифрован. Выберите новую копию и проверьте контрольную сумму.

После прерывания установки в Windows [проверьте сохранённую программу](../development/update-preflight.md#recover-the-previous-windows-app-after-an-interrupted-installation) перед запуском. Если [восстановление системного прокси](../gateway/system-proxy.md#if-the-session-was-interrupted) обнаружило посторонние изменения, сохраните журнал и проверьте настройки.

В [уведомлениях о версии](../development/update-preflight.md#check-the-platform-signature-before-saving-a-download) можно подтвердить загрузку с проверкой системной подписи. Открытие установщика требует отдельного разрешения.

Для [совместного обновления источников и проверок](../development/asset-catalog.md#update-both-bundles-together) изучите состав подписанной пары и подтвердите её отпечаток без повторной загрузки.

В Windows в разделе «Помощь» можно одновременно настроить [фоновый запуск при входе и значок в трее](windows-login.md). Desktop откроет выбранный профиль. Перед установкой проверьте [совместимость с x64 и ARM64](portable.md#windows-architecture-and-core-selection). Если погаснет свет при включённом VPN, [прежний прокси вернётся при следующем входе в Windows](../start/fix-internet.ru.md#after-a-power-cut). Если обновление прервалось, [возобновите восстановление](../development/update-preflight.md#retry-a-windows-desktop-restore-after-a-forced-exit).

В подписанной версии Mac можно [однократно сверить подготовленный выпуск](update-mirrors.md#check-github-once-on-macos) без включения ежедневного опроса GitHub. Для резервного копирования и открытия DMG нужно отдельное подтверждение.

[Зашифрованный перенос](workspace-transfer.md#scope) со схемы 20 восстанавливает коллекции в новой папке со схемой 21. Сохраните исходные файлы до сравнения коллекций.

[Сохраните копию, созданную перед переходом на схему 21](storage.md#workbench-database-backups). С заранее проверенным ключом можно [установить или восстановить базу стран в Desktop](../development/asset-catalog.md#install-or-restore-geoip-in-desktop).

Перед подготовкой обновления [проверьте кеш зеркал в Desktop](update-mirrors.md#check-the-cache-in-desktop). Через CLI можно [установить и восстановить подписанную базу стран](../development/asset-catalog.md#install-or-update-the-offline-country-database).

После проверенной загрузки с зеркала закройте приложение и [подготовьте пакет для Desktop](update-mirrors.md#stage-the-release-for-desktop). При обрыве повторите ту же команду. Перед установкой проверьте локальный пакет.

После возврата к подтверждённой предыдущей версии [восстановите копию в отдельную закрытую папку](../development/update-preflight.md#restore-a-separate-copy-in-desktop). Текущие данные останутся на месте.

После подтверждения обновления [проверьте версию и издателя приложения](../development/update-preflight.md#check-the-running-app-after-an-update) при следующем запуске. При расхождении изучите сохранённую точку восстановления.

На Mac в подписанной сборке [создайте копию и откройте DMG](../development/update-preflight.md#open-a-dmg-from-macos-desktop) после проверки каталога GitHub в текущем сеансе. Сохраните пароль копии и подтвердите открытие образа после остановки Desktop. Установка выполняется вручную.

Для [значка в Wayland](platform-tray.md#wayland-graphical-acceptance) нужны AppIndicator и панель с поддержкой StatusNotifier. Если панель не подтвердит регистрацию за 15 секунд, статус укажет на недоступность трея. После перезапуска панели значок восстанавливается автоматически.

Для компьютера без интернета подготовьте [локальный индекс Python](../development/python-package.md#install-by-name-without-internet-access). Для установки по имени выберите каталог с зависимостями для вашей ОС, архитектуры и версии Python.

В «Как это работает → Уведомления о версиях» можно включить [проверку локального подписанного каталога](../development/update-preflight.md#signed-catalog-notifications) раз в сутки. После проверки локального каталога можно нажать **Скачать и проверить**. Сверьте версию, размер и имя файла. Для проверки происхождения нужен настроенный GitHub CLI (`gh`). Установщик сохраняется в `updates/`, запускать его надо отдельно. В подписанной версии для Mac выберите [Проверить подпись macOS](../development/update-preflight.md#verify-a-macos-disk-image) для файла DMG. Может потребоваться связь с Apple.

Вместо локальной проверки можно [проверять подписанный каталог на GitHub](../development/update-preflight.md#daily-github-checks). Сначала укажите доверенный открытый ключ. После каждой попытки, даже неудачной, следующая проверка запускается через 24 часа. Загрузку установщика подтверждают отдельно.

В установленной подписанной сборке Windows проверьте [Authenticode](../development/update-preflight.md#verify-a-windows-installer) и [подготовьте обновление](../development/update-preflight.md#open-setup-from-windows-desktop). Закройте другие программы, записывающие данные, и сохраните пароль восстановления. Desktop завершит работу, проверит зашифрованную копию и отдельно запросит согласие на открытие установщика. В переносимой версии этот путь недоступен. Команда [загрузки с зеркала](update-mirrors.md#fetch-and-check-a-release) только сохраняет файлы.

Для автономного компьютера с Windows x64 можно [подготовить ZIP со встроенным Python](../development/windows-embedded.md). При предупреждении антивируса остановитесь и [проверьте загрузку](download-warnings.ru.md). Оставьте защиту включённой.

Для [проверки восстановленного сейфа](workspace-transfer.md#check-the-restored-personal-vault) добавьте `--check-vault` к `python -m proxy_workbench.workspace_transfer verify`. Закройте Desktop. Введите фразы архива и сейфа по отдельности в терминале. Проверьте `vault_verified: true`, прежде чем полагаться на копию.

Перед первым запуском [сверьте перенесённые данные](workspace-transfer.md#verify-a-restored-workspace) командой `python -m proxy_workbench.workspace_transfer verify` с архивом, папкой назначения и сохранённой суммой. Храните исходную папку, пока не сверите записи и закрытое хранилище.

Чтобы [скопировать рабочие данные](storage.md#copy-a-workspace-in-desktop), выберите пустую папку в разделе «Как это работает → Перенести папку данных». Проверьте число подготовленных TXT, а после переноса — путь резервной копии и SHA‑256. Desktop останется в исходной папке. Личные хранилища сохраните отдельно. Ссылки на VPN, свои серверы и сохранённые прокси в эту копию не входят: для переезда [скопируйте всю папку сами](storage.md#move-to-another-computer).

Для выпусков 3.2.0 и 3.1.0 команда `verify-release inventory` [сверяет идентификаторы вложений](../development/signing.md#detect-a-replaced-release-attachment). Выберите сохранённый JSON или один запрос к GitHub. Добавьте `--all DIR` для сверки самих файлов. Аттестация сборки проверяется отдельно.

Для [обновления нескольких компьютеров](update-mirrors.md#fetch-for-several-computers-in-one-pass) укажите `--fetch-target` по разу для каждой из двух или трёх платформ в `update-preflight --fetch-version`. Используйте отдельный кеш. После обрыва повторите команду. На каждом компьютере для установки выбирается только свой файл.

Чтобы [потребовать подтверждение происхождения сборки с зеркала](update-mirrors.md#require-offline-build-origin-before-staging), добавьте к `update-preflight --stage-version VERSION` параметры `--proof FILE --proof-sha256 HASH --commit COMMIT`. Сверьте значения независимо. Отдельно проверьте подпись для своей ОС.

Если рабочих данных много, оставьте [квитанцию обновления и файл со списком записей](../development/update-preflight.md#check-the-running-app-after-an-update) вместе до завершения фоновой сверки в Desktop. Ранее выданные квитанции по-прежнему действуют.

Если обновление прервалось, перед восстановлением [сравните личные данные](../development/update-preflight.md#check-what-happened-to-private-data) с проверенной копией. В `user_data` видно, сколько исходных записей изменилось или отсутствует. При `unknown` подтвердить количество не удалось.

При [одновременном запуске нескольких процессов](storage.md#workbench-database-backups) один процесс создаёт или обновляет базу. Остальные ждут до 60 секунд. Если время вышло, дождитесь завершения первого запуска и повторите попытку. После сбоя сохраните резервную копию.

После сбоя обновления [сравните сохранённые расписания](../development/update-preflight.md#check-saved-schedules) командой `update-preflight --compare-recovery`. Поле `schedules.status` показывает изменения настроек, а `runtime_changed` учитывает изменения времени запуска и счётчиков.

В разделе «Как это работает → Локальные резервные копии базы» нажмите [«Проверить и сравнить»](storage.md#compare-backups-after-an-accidental-deletion). Сверьте число личных списков, записей, профилей и расписаний. Выберите копию и просмотрите план восстановления в новую папку. Исходная база останется активной.

Если сообщение о завершении потерялось, нажмите [«Сверить восстановленную базу»](storage.md#verify-an-existing-restore) или используйте `backup verify-restore`. Контрольные суммы исходной и восстановленной баз проверяются отдельно. При пересборке SQLite может сохранить те же записи в другом расположении.

Если последние данные уже удалены и это попало в резервную копию, [сравните состав копий](storage.md#compare-backups-after-an-accidental-deletion) командой `backup verify --all --counts`. Выберите копию по SHA-256 файла. Для восстановления в новую папку подтвердите отдельную контрольную сумму плана из предпросмотра.

Перед обновлением закрытой базы посмотрите [план изменений](doctor.md#plan-an-upgrade-of-a-stopped-database) через `doctor --migration-plan --data ./work`. Добавьте `--rehearse-in ./private` для пробы на временной незашифрованной копии. Укажите заранее созданную личную папку вне профиля.

В разделе «Как это работает → Уведомления о версиях» выберите [«Проверить загрузки офлайн»](../development/signing.md#check-downloads-offline-in-desktop). Укажите версию 3.2.0 или 3.1.0 и выберите файлы. Для всех вложений отметьте «Весь выпуск». Совпадение SHA-256 не подтверждает издателя и происхождение сборки.

После обновления исходников [заново создайте подсказки для терминала](../automation/completion.md) для новых параметров `doctor`, `watch-jobs`, `vpn-compat` и `vpn-policy`. В [автономную копию галереи](../proxies/profile-gallery.md#создать-отдельный-репозиторий-сообщества) при создании включается модуль запуска SQLite.

После обновления исходников [проверьте запуск](guide.ru.md#start-from-source-after-an-update) командой `./Start.command --version` на Mac, `./run.sh --version` в Linux или `Start.bat --version` в Windows. Ланчер сначала проверит импорты и версии локально. При обычном первом запуске [схема базы может обновиться](storage.md#workbench-database-backups). Сохраните резервную копию.

Для [выхода из Desktop](guide.ru.md#stop-a-running-desktop-on-macos-and-linux) на Mac или Linux запустите `./run.sh --quit` с той же папкой данных. В активном сеансе обычный `SIGTERM` также запускает штатное завершение. Дождитесь выхода процесса, прежде чем открывать профиль снова.

Для [проверки частной сборки](../development/asset-catalog.md#verify-the-publishers-in-a-desktop-build) запустите `asset-catalog publishers` с `--expect-assets` и `--expect-desktop`. Оба отпечатка заранее получите у издателя по независимому каналу. При отсутствии ожидаемого ключа проверка завершится ошибкой.

Если ответ о восстановлении потерялся, до первого запуска сверьте закрытую [папку Windows](portable.md#check-a-restored-windows-folder-before-first-launch) или [AppImage и профиль Linux](portable.md#check-a-restored-appimage-before-first-launch) с сохранённым идентификатором резервной копии и данными выпуска.

Для подписанного переносимого комплекта Windows x64 используйте [отдельный доверенный CLI](../development/windows-kit-recovery.md). Начните с `proxy-workbench-cli.exe portable-kit --help`. Для операций нужны исходный ZIP, сведения об издателе и средства Windows для проверки подписи. Команды работают до открытия профиля.

Для [резервирования и восстановления без системного Python](portable.md#manage-a-linux-appimage-without-a-python-installation) используйте команды `appimage backup`, `upgrade`, `restore` и `verify-restored`. Держите отдельно доверенную рабочую копию программы, исходную сумму SHA-256 и идентификатор резервной копии.

В Linux [соберите переносимую версию](portable.md#build-a-private-linux-copy-with-two-publisher-keys) с этими двумя открытыми ключами. Сверьте отпечатки через программу, которую собираетесь запускать.

Для подписанного обновления можно [выбрать до пяти зеркал](../development/asset-catalog.md#use-a-direct-github-tree). Укажите `github:OWNER/REPO@COMMIT` для загрузки напрямую или `jsdelivr:OWNER/REPO@COMMIT` для CDN. До подтверждения сверьте полный идентификатор коммита и порядок зеркал.

Для загрузки подписанных обновлений через [действующий личный VPN](../development/asset-catalog.md#require-an-existing-personal-tunnel-for-the-last-mirror) оставьте единственное зеркало `tun+https://HOST/PATH`. Если допускаете обычные запросы, перечислите такие зеркала перед туннелем. Если маршрут не подтверждён, проверьте VPN до нового запуска.

После прерывания [загрузки подписанных данных](../development/asset-catalog.md#resume-an-interrupted-pair-download) используйте то же одобренное зеркало, выпуск и кеш. При смене зеркала загрузка текущего файла начнётся заново.

После отмены [загрузки с нескольких зеркал](../development/asset-catalog.md#prepare-updates-in-desktop) сохраните кеши. Заново проверьте порядок зеркал, издателя и выпуск. Перед продолжением загрузки установщика и Mihomo приложение сверит сохранённые байты. Установка требует отдельного согласия.

Если приложение остановилось при [первом запуске после обновления](../development/update-preflight.md#first-launch-after-an-interrupted-installation), сохраните папку установки и [сравните данные с зашифрованной копией](../development/update-preflight.md#compare-data-after-an-interrupted-update). [Переносимую версию Windows](portable.md#after-an-interrupted-windows-install) с прерванной установкой можно открыть только после восстановления. [Список 12 файлов](../development/signing.md#release-320) охватывает и сам файл контрольных сумм выпуска 3.2.0.

</details>

<a id="open"></a>

## Открыть заблокированные сайты

1. Слева выберите **Интернет** и нажмите **Подключить**.
2. В первый раз ответьте о бесплатных серверах: **Понятно, подключить** или **Только без чужих серверов**.
3. Дождитесь надписи **Вы подключены** или **Включено, без сервера** и откройте сайт. Когда закончите, нажмите **Отключить**.

[То же, но каждый шаг подробно](../start/connect.ru.md) · [Не знаете, с чего начать?](../start/choose.ru.md)

Банк или магазин не принимает VPN? Нажмите **Пауза** и выберите 5, 15 или 60 минут: сайты увидят ваш адрес, а потом VPN [включится сам](../start/connect.ru.md#pause). [Значок у часов](../start/connect.ru.md#clock-icon) показывает VPN и без открытой страницы: там есть пауза, страна и прежний сервер. В Windows и Linux программа предложит его после подключения.

Закрыли программу, а вкладка осталась? Она скажет об этом и [вернётся сама](everyday-help.ru.md#closed), когда вы снова откроете Proxy Workbench. Не помните, что переключали? Откройте **Все способы и настройки → Что вы меняли** ([инструкция](everyday-help.ru.md#changed)) и верните обычные настройки.

В разделе «Интернет» нажмите **Простой вид**, чтобы оставить одну большую кнопку, предупреждения о защите и ссылку **Все способы и настройки**. **Полный вид** вернёт остальные настройки.

С версии 4.8.0 программа ещё и запоминает, какие хостинги проходят в каждой вашей сети, и раньше спрашивает их серверы. Подсчёт остаётся только на вашем устройстве. [Как это устроено](../vpn/server-lists.ru.md#hosting)

Программа пробует способы в таком порядке: ваши серверы, публичные серверы, если вы их разрешили, способ без сервера, Cloudflare WARP, если вы приняли его условия, проверенные бесплатные прокси, сохранённый запас и Tor. Подключается только через тот, который открывает ваши сайты. Если способ перестал работать, она переходит к следующему.

> Бесплатные серверы принадлежат незнакомым людям. Владелец видит, какие сайты вы открываете. Не вводите через них пароли и не открывайте банк. С бесплатным прокси или без сервера ваш интернет-провайдер по-прежнему видит, какие сайты вы открываете.

В [открытом отчёте](https://proxyworkbench.com/report.ru.html) можно посмотреть, сколько серверов ответили и сколько прокси робот исключил за подмену сайта. [Как это проверяют](../vpn/server-lists.ru.md#report). Проверить браузер без установки можно на странице [«Включён ли VPN?»](https://proxyworkbench.com/vpn-check.ru.html) (включая блок «Проверить глубже» для утечки DNS и WebRTC на RU и EN), а добровольные отчёты по операторам собраны на странице [«Что работает у операторов»](https://proxyworkbench.com/networks.ru.html). Там же видно, что программа открывает за шестью фильтрами нашей лаборатории.

| Что вы хотите | Где это |
| --- | --- |
| Другую страну | **Страна**. Сначала там стоит **Самая быстрая** |
| Откуда известна страна | В списке серверов указаны источник и время проверки. Страна из названия может отличаться от той, которую [видят сайты](../start/check-connection.ru.md). |
| Сервер с картинки | **Добавить сервер → Прочитать QR-код сервера**. В поддерживаемом браузере выберите, вставьте или перетащите картинку либо разрешите камеру. [Как добавить ссылку](../start/i-have-a-key.ru.md) |
| Проверить видео | Откройте **Скорость и чистота** и нажмите «Проверить видео». В подробностях [теста через текущий сервер](../vpn/network-modes.ru.md) видны скорость и самая долгая пауза. |
| Проверить любой VPN | Откройте **Скорость и чистота**, нажмите «Проверить любой VPN» и подтвердите запросы. [Что означают адреса, DNS и сертификаты](../vpn/trust-and-checks.ru.md) |
| Все программы, а не только браузер | **Все способы и настройки → Весь компьютер**, можно включить и до подключения. На первой странице написано, что сейчас идёт через VPN. [Инструкция](../start/whole-computer.ru.md) |
| VPN для всех программ без пароля каждый раз | После первого использования: **Все способы и настройки → Больше не спрашивать → Разрешить**. Вернуть вопрос: **Вопросов больше нет → Снова спрашивать каждый раз**. [Инструкция](../start/whole-computer.ru.md#подключаться-без-вопроса-каждый-раз) |
| Только браузер, без установки | Расширение для браузера с одной кнопкой: один сайт или вкладка, быстрые группы, перенос правил из SwitchyOmega и проверка того, что видят сайты. [Инструкция](../start/extension.ru.md) |
| Вернуть интернет после другого VPN | Карточка **Вернуть интернет после VPN** (или `diagnose vpn-error КОД` для ошибок Windows): осмотр, обратимые правки, WSL 2 и Docker. [Инструкция](../start/fix-internet.ru.md) |
| Только некоторые сайты или все, кроме банка | **Все способы и настройки → Выбрать, какие сайты идут через подключение** |
| Только некоторые программы через VPN (Windows и Linux) | **Все способы и настройки → Выбрать, какие сайты идут через подключение → Программы → Только эти программы через VPN**. Нужен режим **Весь компьютер, все программы (VPN)** (`unblock up --device --only-app ПУТЬ`). [Инструкция](../start/whole-computer.ru.md#только-некоторые-программы) |
| Чтобы при обрыве VPN сайты в браузере ждали | **Все способы и настройки → Выбрать, какие сайты идут через подключение**, затем **Не выходить в интернет, если связь пропала** и **Сохранить**. Программам, которые не замечают VPN, нужен ещё и **Весь компьютер** |
| Сайты, которые должны открываться | **Все способы и настройки → Указать сайты, которые должны открываться**. До восьми. Программа начинает с серверов, через которые они недавно открывались |
| Всегда скрывать свой адрес | **Все способы и настройки → Выбрать, какие сайты идут через подключение**, затем **Всегда скрывать мой адрес** и **Сохранить** |
| Чтобы подключение возвращалось после перезагрузки | **Все способы и настройки → Выбрать, какие сайты идут через подключение**, затем **Подключаться при включении компьютера**. Если включён **Весь компьютер**, нажмите **Подключить** сами или разрешите **Больше не спрашивать** |
| VPN сам включается в кафе и гостинице | **Все способы и настройки → Выбрать, какие сайты идут через подключение → Чужие сети**. Там же отметьте свои сети. [Инструкция](../vpn/internet-connection.ru.md#включать-vpn-в-чужих-сетях) |
| Свой прокси | **У меня есть свой прокси**: вставьте строку от продавца и нажмите **Проверить и подключить**. [Инструкция](../start/own-proxy.ru.md) |
| Файл WireGuard `.conf` или OpenVPN `.ovpn` | **Есть файл .conf или .ovpn**: выберите или перетащите файл, проверьте страну и адрес сервера без ключей, введите имя и пароль, если VPN их просит, и нажмите **Подключить**. Инструкции: [WireGuard](../start/wireguard-linux-window.ru.md), [OpenVPN](../start/i-have-a-key.ru.md#openvpn) |
| Ссылки на серверы нажатием | Сначала выключено. **Все способы и настройки → Открывать ссылки на серверы в этой программе**: тогда нажатие на `vless://`, `ss://` или `tt://` открывает программу, она показывает сервер и спрашивает. [Инструкция](../start/i-have-a-key.ru.md#links) |
| ChatGPT и другие нейросети | **Все способы и настройки → Для ИИ-сервисов: ChatGPT, Claude, Gemini**. [Инструкция](../start/ai-services.ru.md) |
| Причину, почему сайт не открывается | **Все способы и настройки → Узнать, почему не открывается сайт**. [Инструкция](../start/site-does-not-open.ru.md) |
| Проверить компьютер и сеть одним нажатием (v4.8.0) | **Интернет → Все способы и настройки → Всё ли в порядке?**, **Пока не получилось** или **Как это работает**. Там же вход в Wi-Fi отеля, проверка обрыва связи и программы мимо VPN. [Инструкция](../start/it-does-not-work.ru.md#health) |
| Сайт не пускает сервер или тормозит | **Интернет → Все способы и настройки → Что открывается и что не так с сайтом**. Здесь видно, какие сайты открываются сейчас и кто виноват: сайт, сервер или ваш интернет. Отсюда же можно найти другой сервер для сайта или закрепить за ним один. [Подробнее](../vpn/site-fit.ru.md) |
| Telegram | **Все способы и настройки → Бесплатные способы: без сервера, Telegram → Telegram**. После каждого запуска программы включите ещё раз. [Инструкция](../start/telegram.ru.md) |

<a id="phone-settings"></a>

### На телефоне

- Для **Android** есть своё приложение, Workbench VPN, с той же кнопкой. Его также можно [установить с компьютера по кабелю USB](../start/phone-android.ru.md#by-cable) в разделе **Все способы и настройки → Подключить телефон, телевизор, приставку или роутер → Телефон Android → Установить на телефон по кабелю**. Оно раздаёт VPN [телевизору, приставке, компьютеру или другому телефону](../start/tv-console-router.ru.md): второй телефон сканирует QR-код, остальным нужны адрес и порт. С вашего согласия оно пускает мимо VPN [Android Auto, сообщения, звонки по Wi-Fi и платежи](../phone/phone-extras.ru.md#android-auto-сообщения-и-звонки-по-wi-fi): через VPN они часто ломаются. Оно само включается в чужом Wi-Fi, прячется за другим значком и переезжает на новый телефон. При смене сети или сервера старый туннель держится до запуска нового, а после сна просроченная проверка запускается сразу и мягко повторяется на медленной сети при закрытом туннеле. [О сетях и уведомлениях](../phone/phone-networks.ru.md) · [Инструкция](../start/phone-android.ru.md)
- На Android можно [поделиться с приложением сайтом, который не открылся](../start/phone-android.ru.md#share-a-site), прямо из браузера, [исключить страны](../start/phone-android.ru.md#leave-countries-out), в течение двух минут после смены вернуть прежний сервер и посмотреть, [что происходило](../start/phone-android.ru.md#what-happened) и [сколько трафика прошло за день](../start/phone-android.ru.md#traffic).
- На Android при сбое подключения большая кнопка выполняет именно то действие, которое устраняет причину (например, **Настройки**, **Выбрать другую сеть** или **Удалить и начать заново**), а выбор **ИИ** в разделе **Для чего** сначала спрашивает, какие сервисы вам нужны. Откройте **Ещё → Телефон → Настройки телефона**. Здесь можно выбрать простой вид, запоминать сервер для каждой сети и включить экономию трафика, чтобы списки и приложение сами обновлялись только по Wi-Fi. [Разрешения Android](../start/android-permissions.ru.md)
- В разделе «В дороге» проверьте список приложений карт и музыки, прежде чем разрешить им выходить без VPN и видеть ваш адрес. Усиленная защита важнее этого выбора.
- Для Tasker подтвердите VPN на Android, разрешите управление в настройках телефона и перенесите код в Tasker до закрытия экрана. При усиленной защите Tasker не сможет отключить VPN.
- При [раздаче с телефона](../start/share-from-phone.ru.md) приложение попробует восстановить доступ после сбоя. При смене адреса точки доступа гостей нужно разрешить заново.
- Своего приложения в App Store у нас нет. В Safari откройте [страницу настройки](https://proxyworkbench.com/iphone.ru.html), установите бесплатное приложение sing-box, выберите страну или оставьте **Все страны**. Нажмите **Добавить в sing-box**, затем в приложении **Импорт** и **Создать**. В первый раз нажмите **Установить сетевое расширение**, затем **Разрешить** и введите код-пароль iPhone. Выберите профиль и нажмите ▶︎. Выключить VPN можно там же. За чужие серверы мы не отвечаем. Их владельцы могут видеть адреса сайтов.
- В программе для компьютера раздел **Телефон и другие устройства → iPhone и Apple TV** сразу показывает **sing-box**, **Встроенный VPN** и **Домашний Wi-Fi**, а прежние способы через этот компьютер свёрнуты под пунктом **Другие способы через этот компьютер**. Обычный профиль выбирает из 48 серверов или меньше. Для отдельных групп сайтов выберите [профиль с переключателями](../start/iphone-auto-switch.ru.md) до импорта. Если выбрать прямой путь, сайт увидит ваш IP. Вернуться можно к обычному профилю. [Значок на экране «Домой»](../start/iphone-home-screen.ru.md) открывает настройку или запускает вашу команду. Если сайты перестали открываться, обновите список на странице и сам профиль в приложении. Проверьте VPN и попробуйте другую страну.
- Без App Store установите в Safari [неподписанный профиль VPN Gate](../start/iphone-built-in-vpn.ru.md). Выбор и обновление серверов ручные. Удалите профиль в настройках, чтобы убрать добавленные подключения. Для [своего сервера IKEv2](../start/iphone-own-server.ru.md) сначала изучите план установки. Профиль можно передать с компьютера по QR-коду и отозвать доступ одного устройства.
- В [чате с ботом](../start/iphone-telegram.ru.md), который поддерживает открытый список, отправьте `/start`. Выберите страну и откройте ссылку или покажите QR-код другому телефону. Ещё можно написать вопрос своими словами (или поискать на [странице инструкций](https://proxyworkbench.com/guides.ru.html)): бот пришлёт подходящие инструкции или шаги помощи, а на личное фото или голосовое ответит, что пока понимает только текст. Для личного бота нужен одноразовый код от владельца. Команда `/stop` прекращает выдачу, уже полученный ключ отзывает владелец. Если нужен только Telegram, [откройте прокси](../start/free-telegram-proxy.ru.md), подтвердите адрес в Telegram и при необходимости выберите следующий. Отключается в настройках прокси Telegram.
- **Приставки и телевизоры через Docker (Linux по кабелю):** [VPN на весь дом: приставка, телевизор, iPhone](../start/home-gateway.ru.md) запускает один контейнер (`compose.gateway.yml`, `PW_VPN_MODE=gateway`) на постоянно включённом компьютере с Linux, подключённом к роутеру кабелем. На устройстве меняются только IP, Шлюз и DNS (если роутер раздаёт IPv6, выключите его на роутере или устройстве). Страница на адресе контейнера показывает карточку «VPN работает» со знаком телевизора и тремя шагами и говорит, идёт ли устройство через VPN. [Правила для отдельных устройств](../start/home-gateway.ru.md#разные-правила-для-разных-устройств): телевизор работает и без VPN, детский режим, меньше рекламы. Для своего сервера можно подготовить [офлайн-файлы для роутера](../start/home-router.ru.md) или собрать [локальное приложение Home Assistant](../start/home-assistant-vpn.ru.md). [Справка по Docker](../automation/docker.ru.md#home-gateway).

### С другими людьми

В разделе **Все способы и настройки → С другими людьми** находятся два способа помочь другим выйти в сеть:

- **Поделиться интернетом с близким.** Даёт доступ через ваш компьютер на ограниченный срок. [Инструкция](../start/help-relatives.ru.md). Кнопка также есть в окне **Поделиться программой** и в разделе **Близкие**.
- **Помочь незнакомым людям.** Запускает `snowflake-proxy` для помощи сети Tor с лимитом трафика и расписанием. Выключено, пока вы сами не включите. Если программы ещё нет, в разделе есть кнопка **Открыть сайт Snowflake**. [Инструкция](../start/help-others-connect.ru.md).

[Передать программу](../start/without-internet.ru.md) без интернета: **Все способы и настройки → Поделиться программой → GitHub не открывается? → Передать без интернета**. Вам передали файл? Перетащите его на страницу **Интернет**: программа скажет, от разработчиков ли файл `.pwpack`, насколько свежи серверы и для каких систем он подходит. Там же открываются [набор для поездки](../start/before-a-trip.ru.md#открыть-набор-на-другом-устройстве) и файл `.pwopen`.

[Набор перед поездкой](../start/before-a-trip.ru.md): **Инструменты → Набор перед поездкой** (или `proxy-workbench unblock tripkit`). Выберите страну, формат (папка или ZIP), нужные установщики и профили для iPhone: программа покажет размер до скачивания, проверит подписи и суммы и положит памятку на вашем языке.

Для [небольшой команды](../start/small-team.ru.md) выдавайте отдельные приглашения. Есть памятки для [учителей и библиотекарей](../start/teachers-and-libraries.ru.md) и [журналистов](../start/for-journalists.ru.md).

<a id="site-rules"></a>

### Другие способы и настройки

Всё это в разделе **Все способы и настройки**.

- В [правилах сайтов](../start/whole-computer.ru.md) откройте **Готовые правила для сайтов**. Перед сохранением проверьте, кто увидит ваш адрес, и подтвердите прямой доступ. Запись включает поддомены. Свои правила важнее набора, а если снять все отметки, они останутся.
- В правиле сайта выберите страну или снимите выбор, чтобы вернуть обычный порядок. Если нет сервера выбранной страны, программа не откроет сайт напрямую или через другую страну. [Открывать сайт из страны](../vpn/site-country.ru.md)
- Можно выбрать до четырёх стран для 20 сайтов. Если для этого же сайта закреплён сервер, оба правила должны выбрать один и тот же выход. Иначе сайт не откроется. Tor и усиленная защита сохраняют приоритет.
- В разделе **Какие сайты идут через подключение → Ещё настройки** выберите [режим сети](../vpn/network-modes.ru.md) и подключитесь заново. «Слабая связь» сокращает фоновые проверки, «Строгая сеть» ищет серверы на портах 443 и 80, а «Два пути» сравнивает два сервера для нужных сайтов.
- Сначала все три режима выключены. Если программа предложит изменить режим, можно отказаться, и она запомнит ваш выбор.
- С версии 4.7.0 программа может при первом открытии сайта сравнить прямой путь и VPN и помнить лучший 6 часов. Сначала это выключено, а то, что отправляете вы, уходит один раз. [Лучший путь для каждого нового сайта](../vpn/network-modes.ru.md#лучший-путь-для-каждого-нового-сайта)
- **Защищённый DNS.** Раздел **Защитить адреса сайтов (шифрованный DNS)**. Узнаёт адреса сайтов по защищённому каналу. Действует на весь компьютер и требует прав администратора. Кнопка **Вернуть прежние настройки** всё отменяет.
- **Сменить IP-адрес.** Раздел **Получить другой IP-адрес**. Программа возьмёт другой сервер, вызовет ссылку вашего мобильного прокси, переподключит ваш модем или телефон или попросит новый адрес у провайдера вашего облачного сервера. Провайдер может взять за это плату.

### Для опытных

Чтобы начать, ничего из этого не нужно. Почти всё лежит в **Все способы и настройки → Для опытных**.

- **Свой сервер.** Поле **У меня есть свой прокси** принимает и ссылки вида `vless://…`. [Подключить его](../start/i-have-a-key.ru.md) · [Настроить новый](../start/own-server.ru.md)
- **Интернет от близкого.** Вставьте приглашение в разделе **Интернет от близкого**. Поделиться своим интернетом можно в группе **С другими людьми → Поделиться интернетом с близким** ([инструкция](../start/help-relatives.ru.md)).
- **Выход через свой дом в поездке.** Телефон или ноутбук выходит в интернет через ваш домашний компьютер. Программа проверит, доступен ли дом снаружи, откроет порт после вашего согласия и даст QR-код каждому устройству. Если порт открыть нельзя, дом и устройство найдут друг друга [через точку встречи](../start/home-exit.ru.md#meeting), и при смене адреса дома новый код не понадобится. [Как это сделать](../start/home-exit.ru.md)
- **Здесь открываются только некоторые сайты.** В разделе **Узнать, почему не открывается сайт**. Запас и свой сервер входа. Запас программа пробует в любой сети с ограничениями. Проверка знает разрешённые сайты трёх стран, а сервер входа работает пока только в одной стране. [Инструкция](../start/allowed-sites-only.ru.md)
- **Tor.** Программа сама скачает Tor: нажмите **Скачать Tor**. Если у вас есть свой Tor, она возьмёт его. Там, где Tor закрыт, откройте **Tor здесь тоже заблокирован** и получите мосты.
- **Cloudflare WARP.** Бесплатно, нужно принять условия Cloudflare. Сети, которые блокируют VPN, часто блокируют и его.
- **Psiphon.** Раздел **Бесплатные способы: без сервера, Telegram**. Бесплатная сеть для обхода блокировок. В программу она не входит: нужны консольный клиент Psiphon и файл его настроек.
- **Туннели для сильно закрытых сетей.** Два медленных способа: туннель через запросы имён сайтов (DNS), для него нужны сервер, домен и программа `dnstt`, и сервер для звонков (TURN).
- **Помочь незнакомым людям** (группа **С другими людьми**). Ваш компьютер станет небольшим мостом в Tor (выключено, пока вы сами не включите; нужна программа `snowflake-proxy`; трафик зашифрован, прочитать его вы не сможете).
- **Рассказать, что работает у моего оператора.** Программа составит короткий текст без адресов, имён и ссылок. Прочитайте его и решите, публиковать ли. Сам по себе он никуда не отправляется. Принятые публичные отчёты попадают на страницу [«Что работает у операторов»](https://proxyworkbench.com/networks.ru.html).

В терминале всё это есть в `proxy-workbench unblock --help`, например `proxy-workbench unblock up --auto`. Инструкции: [управление из терминала](../start/terminal-control.ru.md), [весь Linux](../start/linux-whole-system.ru.md) и [WireGuard на Linux с окном](../start/wireguard-linux-window.ru.md).

Если что-то не получается, откройте **Как это работает → Три вопроса и один шаг**: выберите устройство, слова, которые видите, и сеть. В ответ будет один шаг и кнопка, которая открывает нужное место. **Все сообщения программы** находят сообщение по словам, даже без интернета. Те же вопросы есть на странице [Не работает](../start/it-does-not-work.ru.md), а сообщения программы и приложения для Android собраны на странице [Все сообщения программы](../start/messages.ru.md). Те же вопросы есть в приложении для Android, на телевизоре и без интернета: **Ещё → Помощь → Помощь за три вопроса** ([как это работает на телевизоре](../start/android-tv.ru.md#help)). Проверить, отвечали ли бесплатные серверы при последних запусках роботов на GitHub, можно на странице [Работает ли сейчас?](https://proxyworkbench.com/status.ru.html) или командой `/status` в боте Telegram.

### Проверенное соединение

В [проверке браузера](https://proxyworkbench.com/vpn-check.ru.html) сравните страну и адрес до и после подключения, если готовы показать службам проверки свой обычный адрес. Кнопка **Проверить глубже** отдельно проверяет DNS и WebRTC. [Проверка на компьютере](../start/check-connection.ru.md) показывает и источник страны. Результат относится к моменту проверки. На [карте сетей](https://proxyworkbench.com/networks.ru.html) видны только сводные данные.

В разделе **Интернет** можно [выбрать защищённый DNS для VPN](../vpn/protected-dns.ru.md). При проверке без VPN служба увидит ваш IP. Чтобы отменить выбор, восстановите исходные настройки и подключитесь заново. Системный DNS включается отдельно. Если сеть мешает соединению, [проверьте способы подключения](../vpn/network-modes.ru.md). Прямые пробы могут показать ваш адрес. Выбранный способ можно применить один раз или забыть.

[Режим «Игра»](../vpn/game-mode.ru.md) удерживает сервер. Проверьте UDP, NAT, задержку и потери. Прямое сравнение и исключение Minecraft требуют отдельного согласия. В этом же блоке можно выдать другу приглашение в Minecraft Java или Bedrock ссылкой и QR-кодом WireGuard. Остальные порты закройте в сетевом экране. Выключите режим для обычного выбора сервера. Звонки проверяет команда `proxy-workbench unblock calls all`, сам звонок она не делает. [Видео и сервер для одного сайта](../vpn/site-fit.ru.md) есть в окне **Что открывается и что не так с сайтом**. Строка [**Для чего**](../vpn/test-call.ru.md) под страной подбирает сервер под видео, звонки, игры или ИИ. Пробный звонок в разделе **Скорость и чистота** за десять секунд говорит, пройдёт ли голос. При медленной загрузке программа предлагает сервер быстрее.

### Свои серверы и доступ

Для запаса выберите [три входа на одном сервере](../start/own-server.ru.md) и проверьте план до установки. При смене ключей испытайте новые входы, затем выберите `finish` или `rollback`. Обновления включаются отдельно. [Проверьте шифрование ключа](../vpn/encryption.ru.md) до подключения. [Замок для ключей](all-tools.ru.md) шифрует сохранённые данные средствами системы только по вашему выбору.

Когда вы передаёте ключ приложению на телефоне, в окне написано, какая его версия открыла страницу с таким ключом в нашей проверке. [Что проверено (на английском)](../phone/device-bundle.md#applications)

[Третий выход](../vpn/double-protection.ru.md) после двух серверов действует только для программ на отдельном местном порту TCP. Уберите порт из настроек программы, чтобы вернуться. Для одной [подписки](../vpn/vpn-subscription.md#subscription-device) можно разрешить случайный номер устройства, заменить или забыть его.

В разделе [Близкие](../start/family.ru.md) проверьте ссылку до добавления, задайте гостям сроки или попросите помощи без ключей. Если адрес общего сервера сменился, хватит одного сообщения для всех. Лимиты гостей можно открыть на телефоне. Обмен находками между компьютером и телефоном идёт по Wi-Fi напрямую и только с разрешения. У [команды на Linux](../start/small-team.ru.md) до десяти участников и до трёх устройств у каждого. Можно отозвать связанные доступы вместе. Вход с рабочей учётной записью настраивается отдельно для API.

### Дома и в поездке

Для [умного дома](../vpn/nearby-devices.ru.md) проверьте, видны ли телевизор, камера и принтер. Поиск идёт в местной сети вне VPN. Доступ можно открыть до конца подключения или закрыть. [Домашний шлюз](../start/home-gateway.ru.md) позволяет выбрать устройства, указать телевизору только DNS или включить ночной счётчик. На Mac и Windows карточка **Любой телевизор или приставка через этот компьютер** показывает четыре числа, и [устройство идёт через VPN компьютера](../start/tv-through-computer.ru.md) вместе с играми и голосом. Чтобы вернуться, нажмите **Вернуть всё как было** и восстановите автоматические настройки сети на устройстве.

Установите приложение на [Android TV, Google TV или Fire TV](../start/android-tv.ru.md) с компьютера только после подтверждения на экране телевизора. Затем выключите отладку. Свой сервер там можно [вставить с телефона](../start/android-tv.ru.md#разрешить-установку-и-подключиться-с-пульта), не набирая его пультом. Компьютера нет? Телефон с Workbench VPN [сам скачает подходящий файл для приставки и передаст его](../start/android-tv.ru.md#from-a-phone) по вашему Wi-Fi. Для [приставки](../start/xbox.ru.md) на Windows 11 24H2 и новее нужны VPN всего компьютера и защита при обрыве. Остановите раздачу той же кнопкой восстановления. Для [OpenWrt](../start/openwrt-vpn.ru.md) есть отдельный пакет LuCI.

Раздел **Интернет → Все способы и настройки → Домашний компьютер из другого города** открывает один порт вашего компьютера одному человеку по приглашению: [экран, файлы](../start/home-pc-remote.ru.md) или [игру в Minecraft](../start/minecraft-with-friend.ru.md). На другом компьютере тоже нужен Proxy Workbench: сообщение открывают там в части **У меня есть приглашение**. Программа сама откроет порт на роутере, закроет его в выбранный час и покажет, кто подключён. Всё остальное остаётся закрытым. Дом должен быть доступен снаружи, и гость увидит его адрес. В терминале это `unblock door`. Команда `peers` и часть **Другой способ: файлы WireGuard** на той же странице готовят профили для тех, кто уже пользуется WireGuard, в том числе для [выхода через дом](../start/home-exit.ru.md). Применяйте их на обеих сторонах сами и разрешите в сетевом экране только выбранные порты: сам WireGuard их не ограничивает. После отзыва и окончания срока выключите туннель.

[Установка на Mac](../start/mac.ru.md) включает проверку архива, шаги для каждой версии macOS и [вопросы, которые может задать Mac](../start/mac.ru.md#о-чём-может-спросить-mac). Закрытую страницу возвращает нажатие на программу в Dock. Для передачи без интернета [откройте файл .pwpack в окне](../start/without-internet.ru.md#один-файл-для-четырёх-систем): он проверяется до того, как из него что-то берётся. Запасной источник и проверка серверов требуют разрешения. После сна [проверьте подключение](../vpn/internet-connection.ru.md). [Обновления программы](auto-update.ru.md) можно отключить.

<a id="check"></a>

## Первая проверка

Начиная с 4.0.0 приложение открывается в простом виде. При первом запуске оно спрашивает, что вы хотите: **Открыть заблокированные сайты** или **Найти прокси**, и сразу напоминает, что оба раздела есть в меню и стартовую страницу можно сменить внизу окна. В пустых списках и сообщениях об ошибках рядом показывается одна понятная кнопка следующего шага.

- **Открыть заблокированные сайты**: одна кнопка, которая ищет способ для вашей сети. Если способа нет, оставьте приложение открытым и подключитесь к другой сети: оно начнёт искать снова само. Если сеть сначала просит войти или оплатить доступ, приложение так и скажет. Где закрыто всё быстрое, оно может подключиться через [Tor или Cloudflare WARP](../vpn/tor-and-warp.ru.md), на каждый нужно ваше согласие. [Кто при этом видит ваш адрес](../privacy.ru.md#открытый-интернет). Под кнопкой выбирается страна. Видны все страны из бесплатных списков, и сервер проверяется именно в той, которую вы выбрали. [Как выбрать страну](../vpn/vpn-countries.ru.md).
- **Проверка**: поле для сайта, страна (заполнять их необязательно), выбор количества (**20**, **50**, **100**) и одна кнопка **Найти**. Во время работы кнопка превращается в **Остановить**, а карточка считает рабочие прокси.
- **Прокси**: список найденного. Кнопка **Сохранить файл** открывает **Фильтры и экспорт**, и статус сборки файла виден прямо в этом окне. Кнопка в конце строки копирует адрес. Нажмите на строку, чтобы увидеть страну, скорость, скрывает ли прокси ваш адрес, для каких сайтов он работает и когда проверен.
- **Скорость и чистота**: эта кнопка есть на странице **Интернет**, а **Проверить скорость и чистоту** стоит над списком прокси. Программа измерит скорость, найдёт адрес в чёрных списках и проверит, не видно ли вас. [Как читать ответ](../vpn/speed-and-cleanliness.ru.md). Хороший результат можно показать другим картинкой: [что на ней видно](../vpn/speed-and-cleanliness.ru.md#поделиться-результатом).
- **Шлюз**: один переключатель и один адрес для ваших программ. **Источники** включают и выключают списки группами.
- **Инструменты**: всё, что умеет приложение, по тому, что вы хотите: проверить, подключить, найти, поручить. Впишите слово или нажмите плитку, и она [приведёт в нужное место и обратно](all-tools.ru.md).
- В полном виде на странице **Интернет** есть кнопка подключения, выбор страны, **Скорость и чистота**, **У меня есть свой прокси** и **Есть файл .conf или .ovpn**. Нейросети, телефон и другие устройства, **Весь компьютер** и сайт, который не открывается, стоят под ссылкой **Все способы и настройки**.
- Остальное на шаг дальше: **Ещё настройки**, у прокси **Подробнее**, а также **Найти инструмент**. **Расширенный режим** вверху показывает всё сразу. На телефоне он в **Настройки → Режим** за шестерёнкой.

![Страница «Прокси»: у каждого адреса видно, как быстро он отвечает, вид и страна](../assets/screenshots/open/proxies.ru.webp)

В **Проверка → Каталог сервисов** есть готовые проверки **WhatsApp** и **LinkedIn**. Открытая страница не доказывает работу звонков. Если сеть отвечает даже за несуществующие адреса, программа выключает быструю предпроверку на этот раз и говорит, что может помочь. [Проверки сервисов и такая сеть](../proxies/check-services.ru.md#сеть-которая-отвечает-за-любой-адрес).

В разделе **Прокси** над списком откройте **[Одна страница из разных стран](../proxies/page-from-countries.ru.md)**, вставьте общедоступную ссылку и нажмите **Сравнить**. Отметьте **Следить за страницей**, чтобы узнавать об изменениях цены и доступности, пока программа работает.

Инструменты стоят группами с названиями. В **Прокси** это **Найти в списке**, **Фильтры**, **Сохранить или использовать список** и **Отчёты и сравнения**. В **Шлюзе**: **Подключить программу**, **Смена адреса и порты**, **Что идёт через шлюз** и **Для администраторов и разработчиков**. В **Источниках**: **Списки адресов**, **Ваши прокси и провайдеры**, **Каталог публичных списков** и **Базы и другие инструменты**.

Если шлюз включён, а рабочих прокси сейчас нет, страница так и говорит и предлагает **Найти рабочие прокси**. Переключатель **Все публичные списки** в Источниках сохраняется сразу.

Дальше в руководстве стоят названия расширенного режима: **Результаты** вместо **Прокси** и **Ротирующий шлюз** вместо **Шлюз**. Если приложением уже пользовались, оно открывается в этом режиме само.

1. Возьмите собственный список. В «Источниках» добавьте адрес без пароля. Для записей с логином и паролем используйте [«Мои прокси»](../proxies/personal.ru.md) на той же странице.
2. Во вкладке проверки выберите свой HTTPS-сайт или страницу, которую вам разрешено проверять. Укажите ожидаемый код. Если сайт отвечает кодом 200 даже при ошибке, добавьте короткий фрагмент текста, характерный для успешного ответа.
3. Запустите проверку. Откройте **Результаты → Свежие** и разверните одну строку. Убедитесь, что получен нужный ответ сайта. Самого факта соединения недостаточно.
4. Скопируйте подходящий адрес или выгрузите список. Бесплатные прокси часто живут минуты: ищите заново прямо перед работой. Если результатов мало, сначала посмотрите причины отказов и фильтр стран.

У прокси из общей коллекции (включая свой список, вставленный в **Источниках**), прошедших HTTPS-цель, программа ещё проверяет TLS-сертификаты двух случайных сайтов из Википедии, Mozilla, GitHub и Steam (только рукопожатие, страницы не открываются) и отбрасывает те, что показывают поддельный сертификат. В терминале отдельная сохранённая коллекция по умолчанию не проверяется, пока не передан флаг `--check-certificates`. В **Проверке** веб-интерфейса настройка **Проверять сертификаты других сайтов** действует для выбранной коллекции (включена по умолчанию; выключите для платных списков) и тоже отбрасывает подменяющие прокси. В **Моих прокси** она работает, только если отметить **Заодно узнать, не подменяет ли прокси сайты**. Там и в команде `test` подменяющий прокси остаётся в списке с предупреждением, потому что может работать корпоративный фильтр. Отключить проверку можно в настройках **Проверки** или флагом `--no-check-certificates`.

Для локального списка без паролей можно использовать терминал. Замените имя файла и URL на свои. Команда создаст отдельную папку данных.

```sh
proxy-workbench run --no-sources --input ./my-proxies.txt --url https://example.org/health --data ./my-run
```

В версии 4.0.0 и новее вместо `--url` можно указать готовую проверку нейросети: `run --service chatgpt --service claude` или `--service ai` для всех девяти. Страница «недоступно в вашей стране» проверку не проходит. Как подключиться через такой адрес: [нейросети](../start/ai-services.ru.md).

Свой список прокси можно проверить одной командой на живые адреса, страну, скорость и подмену сайтов с помощью [proxy-checker](../proxies/proxy-checker.ru.md). Для бережной работы со списками предусмотрены [спокойный режим сбора](../proxies/polite-collection.ru.md) с учётом `robots.txt` и `Retry-After` и [оценка новых открытых списков](../proxies/source-discovery.ru.md) без автовключения.

<details markdown="1">
<summary>Поиск, личные списки и диагностика</summary>

В CLI при создании `quick-find --plan` для своей очереди до 500 записей добавьте [`--pause-on-interruption`](../proxies/quick-find.md#пауза-при-сбое-связи-в-cli). Продолжайте через `quick-find --data DIR --resume FILE --json`. При восстановлении нельзя менять очередь, пропускать ограничение частоты или включать защиту задним числом.

В окне «Разобрать очередь HTTPS» откройте [«Те же маршруты после паузы»](../vpn/target-health.md#compare-the-same-path-after-a-pause). Раскройте сервис, чтобы сопоставить прошлые отказы и следующие попытки для каждой исходной позиции. Пропущенный интервал ограничивает сравнение.

После прерванной частной проверки [сравните результаты для каждого сервиса и записи очереди](../vpn/target-health.md#compare-the-same-path-after-a-pause) командой `service-evidence --digest --job-id ID`. В отчёте отдельно видны восстановившиеся соединения, повторные отказы и записи без достаточных данных. Новых запросов нет.

Для [сохранённого поиска](../vpn/target-health.md#explain-a-saved-https-queue) выберите исходную очередь или конкретное продолжение в «Заданиях и их прогрессе». В сводке раздельно видны новые попытки и повторно использованные результаты. Тот же ID принимает `service-evidence --digest --job-id ID`.

В Desktop откройте «Пулы и расписания → Задания и их прогресс» и в строке задания нажмите [«Разобрать очередь HTTPS»](../vpn/target-health.md#explain-a-saved-https-queue). Сводка строится по сохранённым данным. Для обновления отчёта выберите задание ещё раз.

После запуска [обновления каталога источников](guide.ru.md#review-a-service-before-checking-it) можно вернуться в «Источники» на той же вкладке. Приложение запросит статус без повторного скачивания. До появления результата оставьте Desktop открытым.

В [каталоге сервисов](guide.ru.md#review-a-service-before-checking-it) нажмите «Сервис» у одной записи. Проверьте запрос и условия успеха без отправки. Отметьте несколько записей, чтобы увидеть количество запросов за проход, наибольший лимит байтов и суммарный вес.

В выводе `service-evidence --digest --job-id ID` откройте `services[].history.recurrence`. [Сравнение с предыдущим сбоем](../vpn/target-health.md#did-the-same-failure-return) покажет, где после успешной проверки всех путей к сервису повторился тот же отказ.

При [тайм-ауте одного сервиса](../vpn/target-health.md#compare-private-checks-of-the-same-paths) сверяйте число успешных проверок по каждому сервису. В `queue.confirmed` запись попадает после успеха на всех сервисах.

В окне «Разобрать очередь HTTPS» для личного задания откройте [«Сбои после восстановления»](../vpn/target-health.md#did-the-same-failure-return). Сравните результаты по сервисам и позициям очереди. Кнопка «Обновить» повторно читает историю без запуска новых проверок.

Чтобы [сопоставить проверки личной очереди](../vpn/target-health.md#compare-private-checks-of-the-same-paths), нажмите «Разобрать очередь HTTPS». В сводке видны повторные отказы одного пути или сервиса и последующее восстановление. Для сравнения используются сохранённые результаты. При пропуске измерений вывод может остаться неподтверждённым.

При тайм-ауте в личном задании сравните `path_stage` и `direct_stage` в «Разобрать очередь HTTPS» или `service-evidence`. [Прямая проверка](../vpn/target-health.md#compare-one-private-service-directly) различает DNS, TCP, TLS, отправку запроса и ожидание заголовков. В старых записях этап может быть неизвестен. Совпадения этапов недостаточно для определения причины.

Если [проверка сертификата не прошла](../vpn/target-health.md#compare-one-private-service-directly), сравните `path_result` и `direct_result`. Одинаковая категория сбоя на двух путях не позволяет установить, совпали ли сертификаты и причина ошибки. Оставьте проверку сертификатов включённой.

В личном задании откройте «Разобрать очередь HTTPS» и [сравните один сервис напрямую](../vpn/target-health.md#compare-one-private-service-directly). Введите точный адрес тестовой страницы и в той же вкладке подтвердите раскрытие прямого IP. Если ответ потерялся, нажмите «Обновить» для чтения сохранённого состояния.

Через [`service-evidence --private-control`](../vpn/target-health.md#compare-one-private-service-directly) можно разобрать повторный отказ одного сервиса в личной очереди. Для отдельного прямого GET нужны точный URL, явное согласие владельца и контрольная сумма сравнения. Сервис увидит ваш прямой IP. Записанный результат доступен офлайн в отчёте CLI.

Чтобы [разобрать результат проверки HTTPS](../vpn/target-health.md#explain-a-saved-https-queue), запустите `service-evidence --data DIR --digest --job-id ID`. Для личной очереди сводка отдельно показывает записи, попытки и незавершённую работу. Запросы в сеть не отправляются.

Чтобы [посмотреть сохранённый план без сетевых запросов](../proxies/quick-find.md#inspect-plan), выполните `quick-find --data DIR --inspect-plan FILE`. Проверьте остаток лимитов и `next_action` перед `--resume`. Отчёт не содержит адресов и секретов.

Для [подписанных ограничений в Desktop](../proxies/quick-find.md#подписанные-ограничения-в-desktop) сохраните доверенный открытый ключ как `region-publisher.pub` в папке данных. В «Найти в моей коллекции» откройте «Посмотреть пресет» и подтвердите ревизию и лимиты перед запуском или продолжением.

В «Недавних поисках в личных коллекциях» выберите [«Найти общие адреса нескольких поисков»](../proxies/quick-find.md#общие-адреса-нескольких-поисков). Отметьте 2–8 поисков одной коллекции. Перед копированием и выгрузкой TXT или JSON программа перепроверит набор и покажет изменения.

Чтобы узнать, какие адреса прошли несколько проверок в одной личной коллекции, запросите [общие результаты](../automation/api.md#read-addresses-shared-by-private-jobs). Передайте от двух до восьми ID заданий и `matches=true&intersection_want=2`. При недоборе придут счётчики и пустой список. Новые проверки не запускаются.

При [повторном запросе общих адресов](../development/api-results-performance.md#polling-for-addresses-shared-by-private-jobs) передайте прежний `ETag` в `If-None-Match` с теми же параметрами `intersection_want`. Пока база не менялась, API может использовать уже проверенную очередь. [После записи](../development/api-results-performance.md#first-intersection-after-a-write) он заново проверяет состав очереди, обычно за один проход. Менять настройки клиента не нужно.

Из терминала запустите [`watch-jobs --snapshot-matches --intersection-want 2`](../automation/watch-jobs.md#find-addresses-that-passed-every-selected-service) с отдельным `--job` для каждого сервиса. В Python используйте `read_match_intersection`.

На компьютере с API команда [`signed-find`](../proxies/signed-find.md) позволяет согласовать план поиска с подписанными лимитами и продолжить его после обрыва. Сохраните локальный файл состояния. После потери ответа получите квитанцию через `replay` и проверьте текущее состояние в `watch-jobs`.

Если [поиск с подписанными лимитами через API](../automation/api.md#resume-an-interrupted-signed-search) прервался, с исходным ключом откройте `/v1/jobs/{id}/resume-plan`. Проверьте оставшиеся позиции, резерв и остаток бюджета. Подтвердите продолжение через `resume-region` и сохраните новый ключ идемпотентности на случай потери ответа.

Для [одного поиска через API с подписанными лимитами](../automation/api.md#apply-signed-limits-to-one-private-search) укажите страну и ревизию набора в поле `region` при вызове `/v1/checks/plan`. Сверьте предупреждение и лимиты. В `/v1/checks/run` подтвердите план и набор настроек с тем же ключом и полученным `plan_id`.

При [короткой очереди в базе с несколькими коллекциями](../proxies/quick-find.md#короткая-очередь-в-базе-с-несколькими-коллекциями) оставьте прежний `--max-items` или `budget.max_items`. Чтение ограничивает просмотр посторонних адресов и при необходимости продолжает отбор по выбранной коллекции.

При [повторных вызовах из терминала](../proxies/quick-find.md#повторные-вызовы-из-терминала) `quick-find --cached-only` запускается без анализа источников и планировщика. Каждый вызов заново открывает локальную базу и проверяет пригодность записей.

Используйте обычные `quick-find --protocol` и `--country`. Для больших личных коллекций [ускорен отбор по протоколу и редкой стране](../proxies/quick-find.md#быстрее-выбрать-протокол-и-редкую-страну). Ограничение `--max-items` по-прежнему действует после фильтров и проверки прав.

Для [поиска с региональными ограничениями](../proxies/quick-find.md#региональные-ограничения-для-защищённого-плана) подтвердите один и тот же подписанный набор и его версию при создании плана и при каждом `quick-find --resume`. Если срок истёк или версия изменилась, новые запросы остановятся. Набор может только уменьшить лимиты.

Чтобы [сохранить поиск при обрыве связи](../vpn/target-health.md#continue-a-private-search), до запуска включите паузу в «Результатах» в разделе повтора после сбоя сервиса. Используйте профиль HTTPS и до 500 записей своей коллекции. Когда причина устранена и продолжение доступно, возобновите то же задание. Сохранятся состав очереди, цель и остаток лимита.

В «Результатах» откройте повтор после сбоя сервиса и [проследите за каждой целью HTTPS](../vpn/target-health.md#follow-one-service-across-continuations). Успех одной цели не подтверждает восстановление других сервисов и непроверенных путей.

В [поиске Desktop](../proxies/quick-find.md#стабильность-по-сохранённой-истории) выберите «Только готовые проверки, сначала самые быстрые → Только стабильные». Перед копированием просмотрите причины недобора. Локальные геобазы можно проверить через [`geo status --json --data ПАПКА`](guide.ru.md#фильтр-сети-и-разбор-проверки).

В «Источники → Проверка моих провайдеров → Подготовить сравнение» выберите по порядку [2–4 сохранённых HTTPS-профиля](../proxies/provider-trial-ui.md#test-the-same-accesses-on-two-to-four-services) и 2–5 провайдеров. Каждый этап на одной и той же выборке подтверждается отдельно. На всю серию доступно до 200 запросов и 50 МиБ тел ответов. Обезличенный JSON можно сохранить и после досрочной остановки.

После любого завершённого этапа в последнем сравнении откройте [«Сравнение провайдеров по сервисам»](../proxies/provider-trial-ui.md#save-the-series-and-compare-costs). Укажите цену в долларах за ГБ для каждого провайдера. В HTML попадут тарифы и расчёт по измеренным телам ответов. У обезличенного JSON сохранён прежний формат.

В «Источники → Готовность аккаунтов и предупреждения о лимитах» откройте [«Расчёт на один сеанс шлюза»](../proxies/provider-budget.md#plan-one-gateway-session). Введите общий объём в обе стороны в ГБ. Программа покажет, какой лимит закончится первым. Остаток провайдера общий для всех строк. После передачи данных обновите отчёт.

В «Источники → Мои прокси» откройте [«Общая квота нескольких хранилищ»](../proxies/provider-budget.md#estimate-one-quota-across-stores). Выберите подключения одного тарифа, задайте период по UTC и укажите остаток либо расход вне выбранных подключений. Разовый прогноз не меняет лимиты.

Если обе записи Webshare относятся к одному аккаунту и тарифу, [сопоставьте копию с System](../proxies/provider-replacement.md#check-a-webshare-copy-against-system) с помощью `--system-quota DIR --confirm-same-account`. Сначала закройте Workbench. В правилах учёта укажите только расход вне System. Отчёт не проверяет фактические списания у провайдера.

При потере ответа после [импорта в зашифрованный файл](../proxies/personal.ru.md#зашифрованный-файл) снова откройте тот же файл и проверьте записи. Вся партия сохраняется до отправки списка. У существующей пары адреса и логина сохранится прежний пароль.

После сопоставления замены [сравните результаты по каждому сервису](../proxies/provider-replacement.md#read-checks-after-matching) в истории заявок, `--archive` или `--follow-up`. В квитанции остаётся результат на момент сопоставления. Последующие проверки показывают, вернулась ли ошибка.

Чтобы [продолжить проверку заявок Webshare](../proxies/provider-replacement.md#resume-an-interrupted-desktop-check), откройте историю за тот же период и нажмите «Выбрать незавершённые задания». Проверьте строки и подтвердите запрос статуса. Сам выбор строк работает локально.

Если прервалась [загрузка Webshare Dedicated](../proxies/webshare-dedicated.md#resume-an-interrupted-dedicated-list), разблокируйте исходный файл и выберите продолжение со страницы. Перед показом изменений приложение сверит тариф и предыдущие страницы. Для [оценки замены без сети](../proxies/provider-replacement.md#review-an-encrypted-copy) укажите копию закрытого файла в `provider-replacement --file-copy`. Команда не заказывает замену.

Чтобы подключить отдельный [тариф Webshare Dedicated](../proxies/webshare-dedicated.md#connect-a-plan), откройте «Источники → Провайдеры». Сверьте изменения перед подтверждением. Для [сравнения показаний](../proxies/provider-invoice.md#compare-saved-counter-csvs-from-the-cli) в `provider-invoice readings` перечислите файлы по времени, повторяя `--snapshot`.

После разблокировки файла откройте **Мои прокси → Расписания → Сохранённые расписания**. [Верните выборку или возобновите один таймер](../proxies/personal.ru.md#как-продолжить-проверку-по-расписанию). Если нужно, заново подтвердите доверенную сеть. Для [дозагрузки списка Oxylabs](../proxies/oxylabs.md#resume-an-interrupted-oxylabs-list) обновите тот же аккаунт при открытом файле.

Откройте **Источники → Мои прокси** и [сохраните выборку](../proxies/personal.ru.md#повторное-использование-выборки) до 1000 записей одного хранилища. Верните её, выберите профиль, укажите новые либо устаревшие проверки и откройте предпросмотр. Сверьте причины пропусков и подтвердите запуск. Если предпросмотр устарел, повторите его.

Для обычной частной очереди HTTPS в результатах можно [включить паузу при перебоях](../vpn/target-health.md#pause-a-private-check-when-connectivity-changes). При подтверждённом продолжении сохраняются номер задания и остаток бюджета. В незавершённой строке возможны повторные запросы к части сервисов. [Предложения Webshare по расписанию](../proxies/provider-replacement.md#schedule-offline-reviews-in-desktop) формируются локально. Каждую замену нужно подтвердить отдельно.

По расписанию [списки разных провайдеров](../proxies/provider-adapters.md#when-several-schedules-are-due) читаются параллельно. В «Источниках» [сверьте два показания трафика для каждого доступа](../proxies/provider-invoice.md#compare-two-provider-counters) с журналом шлюза. [Подключите один список Oxylabs Enterprise](../proxies/oxylabs.md) по UUID с отдельными парами логина и пароля для API и прокси. Здесь же можно [импортировать свою HTML-страницу для Telegram](../gateway/telegram-profile.md#import-your-own-page-in-desktop).

В «Провайдерах» [подключите IPRoyal Residential](../proxies/personal.ru.md#подключение-провайдера) по API-токену. Для Datacenter по-прежнему нужен локальный файл. Для сохранённого задания откройте «Результаты» и [сравните DNS и HTTPS](../vpn/target-health.md#compare-a-job-with-saved-dns-replies) по двум локальным файлам. В терминале доступна та же сверка через `service-evidence --batch`. Чтобы узнать время ближайших запусков до сохранения расписания, используйте [`schedule preview`](../automation/schedule-cli.md).

Если проверка прервалась, можно [сверить обрывы передачи с DNS](../vpn/target-health.md#compare-saved-transfers-with-dns). Для [IPRoyal Residential](../proxies/iproyal.md#if-a-residential-download-stops) предусмотрен один повтор чтения оборванной страницы в том же сеансе. В группе SSH [выберите тайм-ауты подключения](../gateway/ssh-port.md#retry-selected-connection-timeouts-in-desktop) для повтора. После восстановления сервиса [сверьте список незавершённых проверок](../vpn/target-health.md#find-checks-still-missing-after-recovery) перед повторным запуском. Чтобы [вернуться к незавершённым проверкам](../proxies/personal.ru.md#как-продолжить-после-перезапуска-desktop), нажмите «Сохранить остаток проверки перед выходом». Все записи должны быть из одного постоянного хранилища.

[Proxy-Cheap и Proxy-Seller](../proxies/provider-adapters.md#resume-an-interrupted-proxy-cheap-or-proxy-seller-list) могут продолжить загрузку списка после обрыва, если открыт зашифрованный файл с аккаунтом и сервер поддерживает диапазоны байтов. В «Результатах» можно [сравнить два сохранённых обмена](../proxies/owner-fetch.md#inspect-saved-exchanges-in-desktop) без повторных запросов.

В «Моих прокси» можно [проверить разрешённый HTTP-прокси через личный HTTPS-прокси](../proxies/personal.ru.md#проверить-через-личный-https-прокси) для одного сервиса. Выбор действует только в этой панели. В Desktop также доступны [сравнение подписанных настроек стран](../proxies/region-presets.md#import-a-signed-regional-update-in-desktop) и [сверка нескольких заявок Webshare](../proxies/provider-replacement.md#check-selected-webshare-jobs-in-desktop).

Для своей тестовой страницы [запишите один согласованный GET](../proxies/owner-fetch.md#record-and-review-one-exchange) и откройте его без сети. Файл содержит согласованное тело ответа. Если изменился сертификат или содержимое, перед повторной проверкой [посмотрите срок карантина](../vpn/vpn-policy.md#read-the-quarantine-deadline). При сравнении задания целиком [посмотрите, какие проверки требуют разбора](../vpn/target-health.md#decide-which-checks-need-attention). Команда `region-presets update --preview` показывает [изменения региональных настроек](../proxies/region-presets.md#preview-a-regional-update) до установки.

В [отчёте сервиса](../vpn/target-health.md#read-a-service-pause-with-unfinished-checks) видны причина остановки и число незавершённых проверок. В «Результатах» можно [повторить согласованный GET](../proxies/owner-fetch.md#recheck-one-get-through-the-second-group) через вторую группу. После синхронизации аккаунта доступна [сверка нескольких замен Webshare](../proxies/provider-replacement.md#check-several-recorded-webshare-jobs).

[Выберите две выгрузки Scrapoxy](../automation/migration-from-scrapoxy.md#личный-и-бесплатный-списки-в-одной-группе) и зашифрованное хранилище. После проверки назначьте клиентам свои и разрешённые бесплатные доступы на одном защищённом порту. В [парной проверке IPv6](../proxies/personal-history.md#check-a-site-and-a-separate-ipv6-echo) можно отдельно повторить только неудачные измерения сайта или эхо-сервиса.

В «Результатах» [сравните ответы HTTPS-сервисов](../vpn/target-health.md#confirm-a-service-recovery) в нескольких заданиях. После восстановления всех проверенных путей можно разрешить один прямой запрос к своему сервису. Сервис увидит ваш IP. При обрыве синхронизации [продолжите загрузку списка Decodo](../proxies/provider-adapters.md#resume-an-interrupted-decodo-user-list) с тем же зашифрованным файлом и настройками, если сервер поддерживает диапазоны байтов.

В [отчёте по сервису](../vpn/target-health.md#did-the-service-recover-or-did-one-proxy-path-fail) можно отличить отказ одного прокси от общей ошибки HTTP. При `paths_recovered` можно [подтвердить восстановление](../vpn/target-health.md#confirm-a-service-recovery) прямым запросом. Ваш сервис увидит ваш IP. Для [парной проверки IPv6](../proxies/personal-history.md#recheck-selected-site-or-echo-results) откройте список неудачных измерений и повторите только выбранные.

В разделе «Шлюз → Мои узлы» [сверьте до четырёх личных HTTPS-подписок](../proxies/personal-nodes.md#check-private-https-subscriptions-in-desktop). У каждой свой файл, имя сервера и контрольная сумма. Для локального разбора замеров откройте [«Проверить доверие к выходам»](../vpn/vpn-policy.md#check-the-same-files-in-desktop).

Можно объединить до четырёх [своих HTTPS-подписок](../proxies/personal-nodes.md#combine-private-https-subscriptions-in-the-cli). Для каждого дополнительного файла укажите `--add-subscription ФАЙЛ ХОСТ SHA256`. Перед подтверждением сверьте издателей и контрольные суммы. Для личных серверов MTProto можно [повторно проверить ответившие адреса](../gateway/telegram-profile.md#check-responders-a-second-time-before-exporting) перед созданием QR-кодов.

В разделе **Результаты** откройте историю неудачной проверки и [выберите сервис](../vpn/target-health.md#check-one-selected-service). Перед прямым запросом сверьте точный адрес. Сервис увидит ваш IP. В разделе **Мои SSH-серверы** можно добавить в предпросмотр [расчёт расходов за месяц](../gateway/ssh-port.md#from-desktop). Программа ничего не покупает.

Для проверки своих узлов из нескольких файлов укажите [`node-port --conf ФАЙЛ --add-conf ФАЙЛ`](../proxies/personal-nodes.md#combine-several-private-files-in-the-cli). Совпадающие подключения проверяются один раз. В **Результатах** для завершённого задания с прямой проверкой можно сравнить [ошибки сертификатов, соединения TLS и ответы HTTP](../vpn/target-health.md#locate-an-https-failure-in-a-saved-job). В [Desktop](../proxies/personal-nodes.md#combine-several-private-files-in-desktop) введите каждый дополнительный путь с новой строки. [Сравнение HTTPS](../vpn/target-health.md#compare-https-paths-for-each-service) показывает результаты по каждому сервису и номер записи при сбое на одном пути.

После прерывания повторите [тот же поиск](../automation/run-stream-recovery.md#поведение-после-возобновления). Если свежие замеры по-прежнему подтверждают цель `--want`, Workbench пропустит оставшиеся загрузки. При устаревших результатах сбор может продолжиться в исходных пределах. Для проверки сайта и эхо по IPv6 с сохранением прогресса [`--workers 2`](../proxies/personal-history.md#resume-a-site-and-echo-check) запускает две строки параллельно.

Для [сверки двух последовательных проверок IPv6](../proxies/personal-history.md#confirm-the-same-lines-in-two-checkpoints) без сети укажите `ipv6-pair export --checkpoint SECOND --previous FIRST`. Передайте исходные данные и просмотрите позиции, прошедшие обе проверки. Нужны два последних запуска из одной папки данных.

Чтобы [продолжить проверку сайта и эхо](../proxies/personal-history.md#resume-a-site-and-echo-check), начните `ipv6-pair site` с `--checkpoint morning`. В течение часа укажите `--resume morning` с прежними параметрами и новым подтверждением. Выполненные измерения сохраняются. С теми же исходными данными [`ipv6-pair export --checkpoint morning`](../proxies/personal-history.md#export-completed-site-and-echo-matches) выгружает готовые совпадения без сети.

Для [проверки своих серверов MTProto](../gateway/telegram-profile.md#check-your-own-mtproto-servers) выполните предпросмотр `telegram-profile --mtproto ФАЙЛ` и добавьте `--select TOKEN --check-mtproto --confirm --confirm-network`. Сервер увидит ваш IP. Проверяется только первый ответ. Для [личных ссылок](../gateway/telegram-profile.md#import-your-own-mtproto-links) вместо параметра JSON используйте `--mtproto-links FILE`.

В «Моих прокси» выберите до 20 строк, нажмите [«Проверить сайт и выход по IPv6»](../proxies/personal-history.md#check-a-site-and-a-separate-ipv6-echo) и подтвердите оба адреса. Успешный ответ эхо-сервиса не доказывает доступность сайта. При [ошибке сертификата](../proxies/error-messages.md) проверьте имя, часы и цепочку доверия.

Для [сохранённых результатов](../automation/api.md#read-saved-private-matches) добавьте к `quick-find --cached-only` параметры `--sort latency --max-latency-ms 150`. В API им соответствуют `sort=latency` и `max_latency_ms=150`. Порог исключает записи без замера. Новых проверок нет. [Параллельные запросы](../automation/api.md#concurrent-latency-searches) с одинаковым ключом и параметрами могут использовать один проход при любом порядке выдачи, если `max_items` не меньше 400. Каждый запрос расходует квоту. Перед выдачей адресов API повторно проверяет доступ.

В [поиске по коллекции](../proxies/quick-find.md#только-готовые-проверки) выберите **«Только готовые проверки, сначала самые быстрые»**. Поиск работает без фонового обработчика. Перед копированием и выгрузкой приложение заново читает результаты. Если выборка изменилась, просмотрите её ещё раз. Укажите 120 в поле «Остаток срока действия больше (секунд)», чтобы видеть адреса с остатком больше двух минут. Панель убирает просроченные строки без сетевых запросов. Для замены запросите список заново.

Для [поиска по стране в сохранённых результатах](../proxies/quick-find.md#получить-только-готовые-результаты) API и CLI могут использовать дополнительный индекс без изменения результатов. [Отдельная проверка IPv6 через эхо-сервис](../proxies/personal-history.md#check-a-site-and-a-separate-ipv6-echo) отличает семейство адресов выхода от результата запроса к сайту.

Для своей страницы [сравните длину прямого ответа](../vpn/target-health.md#measure-a-direct-response-body-once) с обрывом на проверяемом пути. После согласия выполняется один прямой GET вне прокси. Сохраняются счётчики и состояние чтения.

В [Desktop](../vpn/target-health.md#check-your-own-endpoint-once-in-desktop) откройте **Результаты → Ошибки локальных проверок → Проверить восстановление → Посмотреть условия измерения ответа**. Проверьте лимит в байтах и предупреждение о раскрытии прямого IP перед нажатием «Измерить напрямую один раз».

В [истории проверок сервиса](../vpn/target-health.md#compare-a-service-with-its-controls-and-follow-recovery) признак `path_interruption` отслеживает один выход даже после перестановки в очереди. Восстановление подтверждается, когда каждый путь получил больше байтов, чем при любом обрыве серии. Прямой HTTP 200 подтверждает только получение заголовков.

Если передача обрывается на одинаковом объёме данных, [сопоставьте обрывы с лимитом клиента и контрольными запросами](../vpn/target-health.md#interpret-failed-transfers). По одному размеру нельзя установить, кто закрыл соединение.

В разделе «Источники → Галерея профилей проверки» выберите [профиль из одобренной main](../proxies/gallery-bundle.md#community-desktop). Перед импортом сверьте хеш файла и параметры. При изменении ветки обновите список. Одобренное обновление сохраняет ID и историю.

В разделе «Шлюз → Проверить настройку» можно [сверить измеренные выходы с локальным файлом PX10](../vpn/connection-review.md#add-a-local-ip2proxy-snapshot). Нужна независимо полученная сумма SHA-256. Одна отметка из файла не приостанавливает подключение.

При [проверке IP](../vpn/connection-review.md#what-the-offline-check-covers) истёкшие или изменённые правилами отметки не подтверждают текущий риск. Даже сочетание двух признаков не доказывает использование вашего устройства посторонними.

Для своего домена [сверьте адрес IPv6](../proxies/personal-history.md#check-one-ipv6-destination-by-domain) перед проверкой списка. Системный DNS увидит имя цели. [Сравните сервис с контрольными запросами](../vpn/target-health.md#compare-a-service-with-its-controls-and-follow-recovery), чтобы увидеть восстановившиеся подключения.

Откройте [личный список Clash в JSON](../proxies/personal-nodes.md#import-a-clash-or-mihomo-json-list) в разделе **Шлюз → Мои узлы**. Нужен только массив `proxies` с 1–8 согласованными записями. Неподдерживаемые параметры отклоняют весь список.

Для [HTTPS-подписки с закреплённой суммой](../proxies/personal-nodes.md#check-and-resume-a-pinned-subscription-in-memory) запустите `node-port --resumable`. Подтвердите просмотр и проверки отдельно. После прерывания используйте последнюю квитанцию в пределах исходных пяти минут.

Для своего HTTPS-сервиса [выберите 2–8 личных узлов в нужном порядке](../proxies/personal-nodes.md#choose-an-available-node-before-opening-one-port). Первый доступный узел должен пройти HTTPS-проверку до открытия порта. Из CLI можно [открыть порт из подписки в памяти](../proxies/personal-nodes.md#open-a-local-port-from-a-subscription-without-saving-the-list), отдельно подтвердив две загрузки. Со свежей квитанцией [`--from-check RECEIPT --serve N`](../proxies/personal-nodes.md#open-one-passed-row-from-a-fresh-cli-check) повторно проверяет все согласованные сервисы только для выбранного узла. Можно также [открыть список Clash YAML](../proxies/personal-nodes.md#import-a-clash-or-mihomo-yaml-list), содержащий только согласованные узлы.

В полной форме **Найти и проверить** теперь [проверяет адреса во время загрузки списков](../automation/run-stream-recovery.md#обычный-поиск-из-desktop). Чтобы продолжить сбор после остановки, снова нажмите **Найти и проверить** с теми же настройками. **Продолжить** проверяет только базу. Если выбран свой список, а источники выключены, **Найти и проверить** проверяет этот список. Адреса с ошибками и причины смотрите в **Результаты → Ошибки**.

Добавьте `--checkpoint morning` в предварительную и подтверждённую команды [проверки SSH](../gateway/ssh-port.md#resume-an-interrupted-cli-batch). Для продолжения выберите `--resume morning` и подтвердите новый план. Прежние успехи сохраняют исходное время и не проверяются повторно. Укажите [`--exact`](../gateway/ssh-port.md#keep-completed-failures-when-resuming-from-the-cli) с первого запуска, чтобы не повторять и завершённые ошибки. Выберите один или два потока через `--workers`.

В [разделе «Мои серверы SSH»](../gateway/ssh-port.md#save-and-resume-in-desktop) выберите «Сохранить ход проверки» и задайте имя. После перезапуска выберите «Продолжить проверку», укажите то же имя и порядок профилей. Подтвердите оставшиеся проверки.

В разделе **Мои прокси → Мои серверы SSH** [выберите 2–8 сервисов](../gateway/ssh-port.md#from-desktop) и подтвердите одну проверку HTTPS для каждого. Для своих узлов TLS в CLI начните с `node-port --resumable`, а после прерывания используйте [последнюю квитанцию](../proxies/personal-nodes.md#continue-a-cli-check).

После обрыва [обновления Decodo](../proxies/provider-adapters.md#recovering-a-decodo-refresh) оставьте тот же сеанс разблокированным до следующей синхронизации. Чтобы повторно открыть список после импорта, [сохраните группу Scrapoxy](../automation/migration-from-scrapoxy.md#открытие-группы-после-перезапуска-desktop) в зашифрованном файле.

В Desktop можно [сравнить оба семейства IP прокси](../vpn/target-health.md#compare-ipv4-and-ipv6-proxy-paths) по нескольким заданиям. Чтобы проверить [несколько сохранённых SSH-профилей](../gateway/ssh-port.md#check-several-saved-ssh-profiles), сначала просмотрите список сервисов в `ssh-port check-saved` и подтвердите выбор.

Если ответ Webshare потерян, обновите список того же аккаунта и [сверьте последнюю замену в Desktop](../proxies/provider-replacement.md#recover-a-lost-reply-in-desktop) по идентификатору завершённого задания. Эта операция только читает данные.

Если ответ о замене Webshare потерян, обновите список того же аккаунта и [сверьте задание](../proxies/provider-replacement.md#recover-a-lost-queue-reply). При обрыве сверки домашнего адреса можно [повторить только чтение](../proxies/provider-allowlist.md#retry-verification-on-an-unstable-connection).

Для [обслуживания Webshare в терминале](../proxies/provider-allowlist.md#resume-matching-checks-in-the-terminal) укажите `--resume-polls` и `--stable-polls N` уже при первом запуске. После перезапуска проверьте сохранённый счётчик и подтвердите план заново. В [Desktop](../proxies/provider-allowlist.md#resume-matching-checks-in-desktop) перед первым запуском включите «Сохранять совпадения при паузе или перезапуске». После перезапуска просмотрите и подтвердите счётчик и точный план заново. Автоматического переноса при открытии нет.

Если сервис запросил паузу, позже [продолжите незавершённые проверки](../development/personal-check-performance.md). Программа перестаёт ждать DNS и TCP. Системный запрос DNS может ещё выполняться. В **Моих прокси** [выберите строки по истории выходов](../proxies/personal-history.md#select-rows-by-exit-history-for-another-check) для нужного профиля и периода. Проверьте выделение перед запуском.

Сравните [пути к IPv4- и IPv6-прокси](../vpn/target-health.md#compare-ipv4-and-ipv6-proxy-paths) по завершённым заданиям. Для локальной оценки VPN [добавьте прежние измерения](../vpn/vpn-policy.md#include-earlier-measurements-in-a-review) в той же сети.

Если к первому адресу [личного прокси](../proxies/personal.ru.md#если-нет-маршрута-по-ipv4-или-ipv6) нет маршрута, программа может один раз попробовать другое семейство IP. Оба адреса должны пройти проверку по вашим правилам. При ошибке авторизации или таймауте повтора нет.

При одинаковом ответе **HTTP 502, 503 или 504** [сравнение заданий](../vpn/target-health.md#identify-a-gateway-error-when-the-direct-check-covered-another-service) показывает номер сервиса. Если прямой запрос проверял другой сервис, причина остаётся неизвестной. Проверьте работу нужного сервиса перед удалением адресов.

Для домашнего плана Webshare можно [потребовать 3–10 одинаковых наблюдений](../proxies/provider-allowlist.md#wait-for-a-stable-home-connection) перед переносом доступа. Незнакомый IP останавливает выполнение. До подтверждения уточните права и стоимость.

В Desktop можно [просмотреть и импортировать несколько подписанных профилей](../development/asset-catalog.md#import-selected-profiles-in-desktop) одной операцией. Для замены адресов [сохраните очередь Webshare](../proxies/provider-replacement.md#work-through-a-webshare-queue-in-desktop). Самостоятельно проверьте стоимость и подтвердите каждую необратимую замену отдельно. При потере ответа сначала уточните состояние заявки.

В **Результатах** сравните задания, чтобы [отличить сбой DNS от потери связи](../vpn/target-health.md#distinguish-dns-failures-from-connection-loss). Нужны две независимые прямые проверки в течение минуты. Перед изменениями повторите устаревшие замеры.

При переносе из Scrapoxy можно [приостановить отсутствующую запись или вернуть прежний срок](../automation/migration-from-scrapoxy.md#приостановка-отсутствующей-записи-и-возврат-срока). Для Webshare [составьте очередь замен](../proxies/provider-replacement.md#work-through-a-webshare-queue) и подтвердите каждую отдельно. При перебоях [дождитесь стабильного домашнего IP](../proxies/provider-allowlist.md#wait-for-a-stable-home-connection).

В CLI можно [установить сразу несколько подписанных профилей](../development/asset-catalog.md#install-selected-profiles-offline). Если проверки завершились ошибкой, [сравните результаты DNS и соединения](../vpn/target-health.md#distinguish-dns-failures-from-connection-loss) и уточните давность последнего замера.

[Временный сервер IPv4 и IPv6](../proxies/personal-history.md#run-the-temporary-family-echo-on-your-server) возвращает семейство адреса, которое видит в TCP-соединении. [Проверка Browser Use](../automation/mcp-status.md#browser-use) открывает одну свою страницу через одобренный личный порт.

В **Результатах** [включите последние проверки личных узлов](../proxies/personal-nodes.md#see-live-results-and-continue-a-stopped-check). Если проверка прервалась, сверьте незавершённые строки в шлюзе. Для длинного задания [посмотрите охват прямого контроля](../proxies/control-intervals.md). Для повторной проверки списка [сверьте все совпавшие записи Scrapoxy](../automation/migration-from-scrapoxy.md#повторная-проверка-совпавших-записей).

При долгой проверке можно [сохранить один прямой контроль](../vpn/target-health.md#capture-a-control-during-a-long-check) своего сервиса. Запрос раскрывает ваш прямой IP. Отдельный результат относится только к подходящему интервалу очереди.

В окне «Сравнить всё задание» выберите [«Сравнить подключение в сохранённых заданиях»](../vpn/target-health.md#check-whether-connectivity-returned), чтобы узнать, восстановилась ли связь. Если ваш HTTPS-сервис возвращает IP клиента, в «Моих прокси» [сравните семейства выхода и цели](../proxies/personal-history.md#compare-exit-and-target-families-in-one-run) и отфильтруйте результаты по обоим.

В разделе «Результаты → Ошибки локальных проверок» выберите [«Сравнить всё задание»](../vpn/target-health.md#read-the-overall-diagnosis). Если отказал один путь, откройте его историю из сводки. При [переносе из Scrapoxy](../automation/migration-from-scrapoxy.md#сверка-и-повторный-перенос) сверьте новые записи и выбранные изменения паролей вместе.

[Сравните IPv4 и IPv6 в Desktop](../proxies/personal-history.md#check-both-families-in-desktop) для одного HTTPS-домена. Для проверки VPN выберите [файл независимых замеров WebRTC](../vpn/vpn-leaks.md#use-an-updating-webrtc-file). При нехватке данных отчёт останется неполным.

[Обновляйте записи из файла IPRoyal](../proxies/personal.ru.md) или [сравнивайте показания Decodo](../proxies/provider-invoice.md#compare-two-saved-decodo-readings). Команда [ipv6-pair](../proxies/personal-history.md#run-both-checks-now-from-the-cli) проверяет один HTTPS-сайт по двум принадлежащим вам адресам IPv4 и IPv6.

В «Источниках» [подключите Decodo Residential](../proxies/provider-adapters.md#decodo-residential) или [замените выбранные пароли из списка Scrapoxy](../automation/migration-from-scrapoxy.md#сверка-и-повторный-перенос). При [нехватке ресурсов устройства](../proxies/personal-history.md#when-a-manual-check-stops-on-this-device) незавершённые проверки останутся в очереди. Если прервалась [потоковая проверка из CLI](../automation/run-stream-recovery.md#очередь-cli-и-повторный-запуск-pipeline), повторите прежнюю команду.

При [повторном переносе из Scrapoxy](../automation/migration-from-scrapoxy.md#сверка-и-повторный-перенос) можно выбрать одну запись и подтвердить замену пароля. Результат проверки сбрасывается. Отдельная [команда замены Webshare](../proxies/provider-replacement.md#submit-one-included-webshare-replacement) необратимо меняет адрес у провайдера и расходует одну замену. Перед применением сверьте условия и остаток квоты.

[Проверки по расписанию](../proxies/personal-schedule.md#continuing-a-scheduled-check) сохраняют очередь до отправки запросов. Таймаут без достаточных данных и [ответ сайта внутри TLS](../proxies/personal-history.md) не считаются ошибкой пароля прокси. При потере ответа Webshare [сверьте результат на следующем опросе](../proxies/provider-allowlist.md#verify-a-lost-reply-on-the-next-poll).

[Выберите подписанные источники и правила](../development/asset-catalog.md#select-signed-sources-and-checks) для `run --source-bundle @signed --check-bundle @signed`. После паузы [возобновите то же задание](../automation/run-stream-recovery.md#поведение-после-возобновления), чтобы использовать уже полученные адреса. Для [сравнения отказов](../vpn/target-health.md#compare-recovery-with-other-addresses) укажите номер записи и параметры `service-evidence --recovery --peers`.

[Закрепите IPv6-адрес цели](../proxies/personal-history.md#use-a-fixed-ipv6-address-for-your-https-domain), сохранив имя HTTPS-сервиса. Для своих записей доступны [продолжение загрузки Webshare по расписанию](../proxies/provider-adapters.md#resume-an-interrupted-webshare-list) и [импорт Scrapoxy Proxy List](../automation/migration-from-scrapoxy.md#scrapoxy-proxy-list).

Если ограниченная очередь не дала нужного числа адресов, [продолжите со следующего адреса](../proxies/quick-find.md#продолжить-со-следующего-адреса-в-desktop). Лимиты остаются общими. При неполных ответах [сопоставьте объёмы загрузки до обрыва](../vpn/target-health.md#compare-interrupted-downloads).

Если найдено меньше нужного, [продолжите ограниченный план](../proxies/quick-find.md#продолжить-после-недобора) с `--advance JOB_ID`. [Ручная проверка](../proxies/provider-limits.md#remember-a-limit) распределяет места между провайдерами. В Desktop можно [сравнить всё задание](../vpn/target-health.md#compare-the-whole-saved-job), [сопоставить замену с заявкой](../proxies/provider-replacement.md#match-a-completed-replacement-in-desktop) и [сверить прерванный перенос домашнего адреса](../proxies/provider-allowlist.md#verify-an-interrupted-home-move).

Для [подписанного запроса](../proxies/owner-fetch.md#identify-the-proxy-for-one-delivery) параметр `PROXY_WORKBENCH_FETCH_UPSTREAM=1` разрешает получить точный адрес прокси по сессии и ID доставки в течение 120 секунд. Храните сессию в секрете. В POSIX добавьте `--include-upstream` к `owner-har --session-file FILE` с обычными параметрами порта и файла заголовка. Программа покажет адрес прокси в терминале без нового обращения к сайту.

После синхронизации [сопоставьте замену](../proxies/provider-replacement.md#match-a-completed-replacement-in-the-cli) с прежней заявкой. Отметка остаётся локальной. При жалобе на обрыв [запросите диагностику](../proxies/owner-fetch.md#check-the-reported-route), чтобы отличить обращения по разным запускам порта.

[Продолжите загрузку Webshare](../proxies/provider-adapters.md#resume-an-interrupted-webshare-list) с сохранённой страницы или [сверьте перенос домашнего IP](../proxies/provider-allowlist.md#verify-an-interrupted-home-move) после потери ответа. После [импорта Scrapoxy](../automation/migration-from-scrapoxy.md#проверка-новых-записей) выберите новые записи перед запуском. Команда [service-evidence --batch](../vpn/target-health.md#compare-the-whole-saved-job) сопоставляет сбои по всей очереди без повторных запросов.

В «Моих прокси» отметьте нужные строки и [сравните IPv4 и IPv6](../proxies/personal-history.md#compare-ipv4-and-ipv6) по двум сопоставимым профилям HTTPS. Для удалённой записи откройте [«Историю заявок»](../proxies/provider-replacement.md#follow-up-in-desktop). Выберите исходного провайдера и период. По исчезновению записи нельзя подтвердить замену.

В настройках Webshare [создайте план домашних IP](../proxies/provider-allowlist.md#create-a-home-plan-in-desktop). Сверьте привязку, свои 2–8 адресов, срок и число переносов. Сохранение плана не запускает его.

При недавней ошибке [посмотрите условия прямой проверки](../vpn/target-health.md#check-your-own-endpoint-once-in-desktop). Сверьте адрес и подтвердите владение. Это действие раскрывает прямой IP и включает запросы DNS и отдельную проверку TCP. Замер должен завершиться в течение 60 секунд после исходной проверки.

Для [отдельной прямой проверки](../vpn/target-health.md#pair-a-saved-direct-control) вскоре после завершения задания запустите `diagnose control` с теми же настройками профиля и цели. Запросы пойдут напрямую. Сохранённое сравнение поможет отличить отказ сервиса от сбоя на выбранном пути. При нехватке или противоречии данных причина останется неизвестной.

В [настройках Webshare](../proxies/provider-allowlist.md#run-a-home-plan-in-desktop) сверьте свой план домашних адресов и запись системного хранилища. Перед запуском подтвердите адреса и срок сопровождения. Пауза завершает текущий запуск. Отзыв также запрещает повторно использовать этот план.

В разделе **Результаты → Ошибки локальных проверок** выберите завершённое задание и нажмите [«Проверить восстановление»](../vpn/target-health.md#local-job-failures) в нужной строке. Видны и последующие проверки того же пути. Промежуток между проверками не доказывает длительность или причину сбоя.

Для [продолжения проверки по расписанию](../proxies/personal-schedule.md#continuing-a-scheduled-check) откройте зашифрованный файл, выберите те же записи, профиль и интервал. Повторно подтвердите план и при необходимости требование доверенной сети. Срок ожидания сервиса сохраняется.

Для [импорта подписанного профиля в Desktop](../development/asset-catalog.md#import-one-profile-in-desktop) проверьте пакет, откройте предпросмотр и подтвердите импорт в течение двух минут. Перед запуском проверки выберите добавленный профиль.

В «Моих прокси» [отберите IPv6](../proxies/personal-history.md#ipv6-for-a-selected-target) отдельно для выхода и для цели. Можно потребовать два недавних подтверждения. В [панели замен](../proxies/provider-replacement.md#estimate-one-replacement-in-desktop) выберите тариф и подтвердите расчёт для одной подходящей записи. Для поданных заявок доступна [повторная сверка](../proxies/provider-replacement.md#follow-up-in-desktop). Расчёт не отправляет заявку на замену.

Для [проверки IPv6 конкретной цели](../proxies/personal-history.md#ipv6-for-a-selected-target) выберите профиль. Отметка требует успешной проверки HTTPS с явным IPv6-адресом. Семейство IP выхода показано отдельно.

В разделе «Источники и свои списки» откройте [Подписанные пакеты данных](../development/asset-catalog.md#review-a-local-release-in-desktop). Укажите доверенный открытый ключ, версию и SHA-256 манифеста. Проверка не запускает импорт.

Для [установки одного подписанного профиля проверки](../development/asset-catalog.md#install-one-verified-profile-offline) просмотрите каталог и целевую базу в CLI. Подтвердите полученный хеш установки. Новый профиль останется неактивным до явного выбора.


[Быстрый поиск](../proxies/quick-find.md) учитывает свежие результаты личной коллекции. Если сохранить план, после обрыва можно продолжить прежнюю очередь.

Для своего сайта [сверьте сохранённые текст и JavaScript](../proxies/integrity.md#check-both-saved-files-in-one-run) через `proxy-workbench integrity-pair`. В выборку `--matched-only` попадут строки с двумя совпадениями. Если загрузка Webshare прервалась, [возобновите обновление](../proxies/provider-adapters.md) перед сверкой числа доступов.

Для регулярной проверки [сохраните два файла в личном профиле](../proxies/integrity.md#check-a-saved-pair-with-a-personal-profile) и подтвердите имя своего сервера. Для каждого адреса профиль может выполнить до двух дополнительных запросов GET. При недоступности эталона результат сравнения останется неподтверждённым.

В [результатах](../proxies/integrity.md#filter-saved-checks) фильтр «Только честные» показывает свежие совпадения с эталоном. Чтобы увидеть отклонённую строку, выберите расхождения или незавершённые сравнения и откройте «Ошибки локальных проверок». Расхождение возможно и при обновлении файла на самом сайте.

Если проверка своего источника прервалась, [продолжите прежнюю выборку](../development/source-proposal.md#continue-or-reuse-a-saved-sample). При повторном импорте [сверьте файл с записями Scrapoxy](../automation/migration-from-scrapoxy.md#сверка-и-повторный-перенос) и добавьте только новые. Для [мониторинга Webshare](../proxies/provider-allowlist.md#resume-after-a-restart) после перезапуска укажите прежний файл `--watch-state`.

В «Мои прокси → Проверки и профили» можно [сделать пару эталонов основной](../proxies/integrity.md#default-pair-for-new-personal-checks). Для новых проверок того же сервиса появятся оба адреса. Отключите пару для одной проверки или сбросьте выбор в профиле. Действующие расписания не меняются.

Если проверка должна идти только в одной сети, [ограничьте личное расписание на час](../gateway/trusted-networks.md#limit-an-existing-personal-schedule-to-one-network). При потере доверия планировщик остановит его проверку. Ручной запуск и другие расписания останутся доступны. Для [порта одного устройства](../gateway/trusted-networks.md#pause-a-personal-gateway-when-the-network-changes) можно отдельно разрешить паузу при смене сети и возобновление после возврата. Пауза с телефона остаётся в силе. В Linux при смене интерфейса Ethernet или IP шлюза проверка приостанавливается даже при прежнем MAC.

Большой зашифрованный список [можно проверять с места остановки](../proxies/personal.ru.md#как-продолжить-прерванную-проверку). Workbench теперь один раз разбирает повторяющиеся поля профиля в каждой истории и записывает события вместе. Готовые записи по-прежнему учитываются после успешного сохранения зашифрованного файла.

После перезапуска разблокируйте файл, если в нём сохранён план или профиль. Рядом с [незавершённой проверкой](../proxies/personal.ru.md#как-продолжить-после-перезапуска-desktop) нажмите «Открыть профиль» у подходящего варианта. Проверьте форму и отдельно подтвердите продолжение. Если совпадений нет, введите прежние настройки вручную.

Если несколько личных прокси подряд перестали отвечать, проверьте сеть и [продолжите незавершённые проверки](../proxies/personal.ru.md#как-продолжить-прерванную-проверку). Чтобы оценить устойчивые отказы, запустите [предпросмотр возможных замен](../proxies/provider-replacement.md#run-the-preview) без обращения к поставщику.

Если HTTPS-сервис за минуту трижды вернул один и тот же код 502 или 504 через разные хосты, ручная проверка приостановится и сохранит очередь. Проверьте сервис и [продолжите вручную](../proxies/personal.ru.md#как-продолжить-прерванную-проверку). По этим ответам нельзя точно установить причину.

После обрыва [возобновите Webshare](../proxies/provider-adapters.md#resume-an-interrupted-webshare-list), когда провайдер разрешит следующий запрос. В «Моих прокси» [просмотрите кандидатов на замену](../proxies/provider-replacement.md#review-in-desktop) и [сверьте уже поданную заявку](../proxies/provider-replacement.md#follow-up-on-submitted-requests). Просмотр не отправляет заявку провайдеру. Из [сверки Scrapoxy](../automation/migration-from-scrapoxy.md#сверка-и-повторный-перенос) можно выбрать сохранённый доступ для ручной смены пароля.

Для одной IP-привязки Webshare [укажите свои разрешённые домашние адреса](../proxies/provider-allowlist.md#maintain-approved-home-addresses) в закрытом файле. Проверьте план до включения. Неизвестный адрес останется без допуска. Локальный отзыв не отменяет уже отправленный запрос.

Если один статический адрес Webshare отказал в подключении по TCP, после проверки записи можно [запросить предварительный расчёт замены](../proxies/provider-replacement.md#check-one-address-with-webshare). Команда отправит только пробный запрос. При потере ответа сверьте состояние в кабинете провайдера.

Для порта устройства теперь можно выбрать несколько [доверенных сетей](../gateway/trusted-networks.md#pause-a-personal-gateway-when-the-network-changes). Автоматический возврат разрешите только в нужных сетях. Ручная остановка остаётся в силе.

При [продолжении проверки](../automation/run-stream-recovery.md#очередь-cli-и-повторный-запуск-pipeline) сохраняйте прежние параметры. Полностью обработанные источники пропускаются. Для [переноса одной привязки Webshare](../proxies/provider-allowlist.md#schedule-one-approved-move) проверьте снимок и подтвердите конкретный адрес.

Разберите [обрывы и восстановление](../vpn/target-health.md#follow-one-address-through-earlier-jobs) командой `service-evidence --data ./data --item 1 --recovery`. Укажите номер нужной строки. Наблюдений на одном пути недостаточно для подтверждения сбоя сервиса.

В [`ipv6-pair compare`](../proxies/personal-history.md#compare-two-site-and-echo-checkpoints) укажите имена двух последних проверок и их исходные параметры. Отчёт без запросов к сервисам показывает смену семейства IP на выходе отдельно от сбоев и восстановления HTTPS-страницы.

В «Мои прокси → Проверить сайт и выход по IPv6 → История парных проверок» выберите [«Сравнить два последних запуска»](../proxies/personal-history.md#compare-the-last-two-site-and-echo-runs-in-desktop). Изменения доступности HTTPS и семейства адресов выхода видны отдельно. Прерванный запуск может оставить строку без сравнения.

Если прервалась проверка сайта и IPv6-эха, в течение часа откройте «Мои прокси» и выберите [«Восстановить строки сайта и эха»](../proxies/personal-history.md#resume-an-unfinished-site-and-echo-check). Подтвердите недостающие запросы. Для повтора запроса с неизвестным результатом нужно отдельное решение.

В разделе «Мои прокси» отметьте строки и откройте [«История IPv6 для сайта и выхода»](../proxies/personal-history.md#compare-saved-site-and-exit-checks). Выберите сайт, при необходимости профиль эхо-сервиса и период в 24 часа или семь дней. Отсутствие замера показано отдельно от неудачной проверки. Совпадение замеров двух профилей в пределах часа не доказывает, что они прошли по одному маршруту.

В [календаре провайдеров](../proxies/provider-adapters.md#retry-failed-accounts) можно повторить неудачные чтения до закрытия сеанса. Если Webshare не вернул ответ, [проверьте очередь](../proxies/provider-replacement.md#recover-a-lost-reply-in-desktop) перед новой заменой. При смене сети сначала [сверьте уже начатый перенос](../proxies/provider-allowlist.md#verify-after-a-home-network-switch). Чтобы снова открыть [завершённый отчёт о личных узлах](../proxies/personal-nodes.md#resume-a-named-cli-check), укажите `node-port --resume NAME` с прежними параметрами. Для сверки содержимого подписки всё ещё нужно согласие.

</details>

### Прокси и данные

Сравните [списки прокси](https://proxyworkbench.com/proxies-lists.ru.html) или выберите [адреса по странам](https://proxyworkbench.com/proxies-country.ru.html). В таблице стран на вкладке **Интернет** можно сразу перейти к прокси нужной страны: откроется раздел **Прокси** с выбранной страной, а если список пуст, программа предложит начать поиск. На странице [прокси по странам](https://proxyworkbench.com/proxies-country.ru.html) кнопка на карточке копирует готовые адреса страны одним нажатием. Для [своих прокси](../proxies/own-proxies.ru.md) можно сохранить отчёт HTML без адресов. [Проверка сайта из разных стран](../proxies/page-from-countries.ru.md) показывает время ответа, позволяет повторять замер и проверять IP в DNSBL. Прямое сравнение выбираете вы.

На Linux можно проверить план, запустить и остановить [свой прокси для WhatsApp или Signal](../gateway/whatsapp-proxy.ru.md). Для сбора данных начните с [поиска API, RSS и карты сайта](../automation/polite-data.ru.md). Есть [выгрузка из OpenStreetMap](../automation/osm-places.ru.md), [пять примеров для шлюза](../automation/data-collection-tools.ru.md) и [схема для n8n](../automation/n8n-proxy-workflow.ru.md) (три шага, `pageUrl` и `gatewayPort` в одном узле **Settings**). Сначала проверьте настройки и адреса в своей версии n8n.

<a id="gateway"></a>

## Подключить приложение к шлюзу

Откройте «Шлюз», включите локальный порт и скопируйте адрес. Укажите его в настройках прокси нужной программы. Обычно это `http://127.0.0.1:8899` или `socks5h://127.0.0.1:8899`. Используйте порт, который показывает приложение. В скопированном адресе уже есть логин `workbench` и пароль. Если в программе для них отдельные поля, скопируйте логин и пароль рядом с адресом на этой странице: без них шлюз отвечает HTTP 407. После перезапуска пароль остаётся прежним, поэтому указать его нужно один раз. Он хранится в папке данных в файле `gateway-password.json`, который может прочитать только ваша учётная запись. Если пароль узнал кто-то ещё, нажмите рядом с ним **Новый пароль** или выполните `proxy-workbench --new-gateway-password`. Старый сразу перестанет действовать. Чтобы задать свой, запускайте приложение с `--gateway-token` или задайте `PROXY_WORKBENCH_GATEWAY_TOKEN`. Пока включён доступ из локальной сети, действует другой пароль. Оставьте доступ из локальной сети выключенным, если вам не нужно подключать другие устройства.

Откройте свою страницу из подключённой программы. Если браузер не подключается, убедитесь, что шлюз запущен и есть хотя бы один свежий адрес. При остановке верните прежние настройки браузера. Для конфиденциальных данных используйте только доверенные выходы.

В разделе **Ротирующий шлюз → Менять выход автоматически** шлюз может [переходить на другой прокси](../gateway/exit-rotation.ru.md), когда сайт отказывает или соединение обрывается. Пока у вас есть свои рабочие прокси и вы не сохранили другой выбор, шлюз берёт только их: каждое новое соединение идёт через следующий. Если своих прокси нет, смена по умолчанию выключена. В HTTPS он не видит страницу, поэтому при отказе сайта нажмите **Сменить сейчас**. В CLI добавьте к `gateway` параметр `--auto-change`.

Если у вас [много своих прокси](../proxies/own-proxies.ru.md), приложение может менять адрес подключения каждые несколько минут, выделить каждому профилю браузера постоянный адрес без подмены на другой и проверять прокси по часам с сообщением на экране. Первые две настройки находятся в **Интернет → Все способы и настройки**, проверка есть и в разделе **Пулы и расписания**. Всё это работает, пока приложение запущено.

Если у арендованного сервера Linux есть свой IPv6-префикс, [подготовьте личный прокси с множеством адресов](../gateway/ipv6-prefix.ru.md) в разделе **Источники → Свой прокси с множеством адресов IPv6** или командой `ipv6-prefix`. Workbench только сохраняет файлы. Чтобы проверить своё приложение, [подключите Burp Suite, ZAP или mitmproxy](../proxies/appsec-tools.ru.md) командой `appsec-tools`.

<details markdown="1">
<summary>Профили, сети и подключение устройств</summary>

Для [разбора сеанса USB-модемов офлайн](../phone/usb-modems.md#save-and-read-one-group-journal-offline) передайте строки JSON одной группы на вход `trusted-networks modems --read-journal`. В POSIX ключ `--save-journal ФАЙЛ` также сохраняет закрытую копию. При обрыве итоговый расход может остаться неизвестным.

В [Windows](../phone/personal-vpn-android.md#check-with-a-temporary-usb-forward-in-desktop) выдайте одноразовое разрешение от обычного пользователя с Python 3.13 или новее. Кроме контрольной суммы `adb.exe` укажите `--adb-winapi-sha256` и `--adb-winusbapi-sha256` для двух библиотек platform-tools.

На macOS и Linux можно [проверить свой HTTPS-сервис через временную привязку USB-порта Android](../phone/personal-vpn-android.md#check-with-a-temporary-usb-forward-in-desktop). В CLI разрешите одно устройство и укажите контрольную сумму локального adb. В течение пяти минут введите одноразовый код в Desktop и подтвердите проверку.

В разделе **Пул для Android** по умолчанию включён флажок [**Зашифровать пул для Android (pool.pwb)**](../proxies/personal-nodes.md#send-approved-rows-to-workbench-vpn-for-android). Дважды введите парольную фразу при подтверждении; открытый `pool.txt` доступен после его явного отключения. Для [проверки клиентских комплектов в Linux](../phone/device-bundle.md#recheck-several-bundles-through-one-running-server) параметр `--confirm-running-protocols` добавляет SOCKS5 к обязательному HTTP CONNECT в изолированной среде.

На Android нажмите [«Проверить пул без VPN»](../phone/personal-vpn-android.md#check-the-pool-before-connecting). Приложение проверяет до двух серверов одновременно. Дождитесь всех результатов, отметьте любую успешную строку и нажмите «Выбрать №…». VPN запускается отдельно.

Для [переноса зашифрованного пула на Android в CLI](../phone/personal-vpn-android.md#export-an-encrypted-pool) укажите `--encrypt-android-pool` при просмотре и подтверждении. Передайте `pool.pwb` и парольную фразу отдельно. Для активной подписки [временный таймер на десять минут](../vpn/vpn-personal.md#recheck-only-during-this-links-lifetime) помогает перепроверять исходные выходы до истечения срока.

Чтобы [показать панель установленного туннеля](../development/vpn-preview.ru.md#как-показать-установленный-туннель), откройте «Источники → Настройка VPN» и подтвердите выбор в браузере и системном окне. Панель доступна всем локальным вкладкам до выхода из Desktop. Служба при этом не запускается.

Чтобы [направить TCP по IPv6 через проверенный личный HTTPS-прокси](../development/vpn-preview.ru.md#когда-можно-включить-tcp-по-ipv6), сначала проверьте свой IPv6-сервис с определением IP выхода. В профиле маршрута по умолчанию выберите «Разрешить TCP по IPv6 через этот HTTPS-прокси». При подготовке этого файла для администратора добавьте `--confirm-ipv6`. По умолчанию IPv6 заблокирован.

В подписанной сборке для Mac откройте настройки VPN и [проверьте состояние туннеля после команды администратора](../development/vpn-macos-status.md#follow-an-administrator-command-in-desktop). Оставьте панель открытой до 30 секунд. Desktop только читает локальное состояние.

После подтверждения [команды туннеля Windows](../development/vpn-windows-service.md#follow-a-confirmed-service-command) оставьте панель открытой до 30 секунд. Desktop дважды сверяет состояние службы и маршруты IPv4 и IPv6. Эта проверка не подтверждает защиту DNS и трафика приложений.

В «Настройка VPN → Доступ устройств» выберите «Проверить активацию → [Сверить сохранённый профиль](../vpn/vpn-subscription.md#compare-a-saved-profile-with-the-last-full-file)». Выберите исходный файл размером до 1 МиБ. Совпадение подтверждает, что содержимое соответствует последнему полностью отправленному профилю для этих настроек. Импорт и подключение проверяйте на самом устройстве.

В настройках VPN кнопка [«Проверить активацию»](../vpn/vpn-share-tls.md#check-the-connection-after-activation) сохраняет введённые имя и число минут в форме для этой ссылки. До закрытия панели отдельно нажмите «Сохранить имя» или «Изменить срок».

В настройках VPN откройте [«Следить за сроками проверок»](../vpn/vpn-personal.md#track-check-deadlines) для устройства. Перейдите к подходящему расписанию в «Моих прокси». Даже запланированная проверка может закончиться после истечения срока. Если связь с временным сервером SSH прервалась, проверьте завершение с [`--check-closure`](../gateway/ssh-port.md#verify-one-host-session-after-a-disconnect) по квитанции запуска. Во время изменения расписания слежение за сроками можно оставить открытым. После удаления работающего таймера дождитесь завершения текущей проверки и обновления списка.

В «Шлюз → Мои узлы» можно проверить [личный список SIP008](../proxies/personal-nodes.md#import-a-shadowsocks-sip008-list) из файла или своей закреплённой HTTPS-подписки. В списке может быть до восьми записей. Счётчики из файла не меняют локальные лимиты.

В разделах «Шлюз», «Результаты» и в CLI [посмотрите, на чём остановилась проверка](../proxies/personal-nodes.md#read-the-check-stage), прежде чем отключать свой узел. Видно, что произошло с сертификатом, закрылось ли соединение и ответил ли сервис. При продолжении сохраняются детали. В старых контрольных точках может быть только итог.

Чтобы [импортировать личный список Xray или V2Ray](../proxies/personal-nodes.md#import-an-xray-or-v2ray-json-list), оставьте в верхнем объекте JSON только массив `outbounds`. Перед подтверждением сверьте параметры TCP и TLS для каждой записи VLESS, VMess или Trojan. В этот же список можно добавить Shadowsocks. Укажите один сервер прямо в `settings` или в массиве `settings.servers` из одного элемента. Опустите `streamSettings`.

Для [раздельного туннеля из проверенной личной подписки](../proxies/personal-nodes.md#export-a-checked-subscription-or-mixed-list-from-the-cli) выберите **Split TUN** у прошедшей проверку строки. Проверьте каждый маршрут и подтвердите повторную проверку и сохранение реквизитов. В CLI используйте `--from-check` с `--tun`. Профиль запускается в отдельном клиенте.

Для [повторной сверки личного профиля](../vpn/vpn-policy.md#recheck-an-existing-personal-profile) приложите сохранённый `personal-destination.yaml` в разделе проверки доверия и укажите свежие измерения. Если при выдаче вы сохранили отпечаток для файлового или системного хранилища, после перезапуска откройте то же хранилище и заново проверьте доступ. Сохранённые отпечатки можно удалить. Старую копию отключите в клиенте.

До применения [правила для приложения](../vpn/vpn-policy.md#apply-a-reviewed-profile-in-an-isolated-https-application) сверьте хеш файла и согласованную цель. В изолированной Linux проверено одно имя процесса, одно имя сервера HTTPS и один порт. Изменение доступа требует повторной проверки.

В разделе подписанных региональных настроек выберите подписки и сверьте [допустимые протоколы выходов](../proxies/region-presets.md#limit-exit-protocols) для каждого устройства. Один несовместимый выход приостанавливает выдачу всего профиля. После прерывания заново выпустите и подтвердите локальную ссылку.

В группе с [подписанными правилами](../vpn/vpn-subscription.md#check-downloads-with-signed-rules) нажмите «Проверить скачивания профилей с подписанными правилами». Сравните запросы и завершённые отправки текущей редакции. По отправке нельзя узнать, применил ли клиент настройки.

В подписках с подписанными правилами [список разрешённых TCP-портов назначения](../proxies/region-presets.md#limit-tcp-destination-ports) виден при просмотре подписанного файла в Desktop и в `region-presets update --preview`. Пустой список запрещает все TCP-соединения. Следующее обновление может только сократить список портов.

После установки подписанного регионального файла [сравните одобренные подписки](../vpn/vpn-subscription.md#compare-and-apply-an-installed-revision). Сверьте ограничения и DNS для каждого устройства. Если ссылка приостановлена, устраните причину до применения ко всей группе. Закрытие окна сохраняет выданное ранее согласие на автообновление.

Для [подписанных региональных настроек](../proxies/region-presets.md#automatic-remote-updates) можно указать собственную публичную папку HTTPS или `github:OWNER/REPO@COMMIT`. Укажите до трёх источников через `--mirror`. Сначала просмотрите план. Для нового коммита перезапустите наблюдение с другим идентификатором.

Перед установкой [регионального пакета](../proxies/region-presets.md#import-a-signed-regional-update-in-desktop) проверьте, для каких подписок обновление приостановится или потребуется новое измерение DNS. В Windows [`app-routes run-windows`](../gateway/app-routes-windows.ru.md#один-https-запрос-из-дочернего-python) предназначена для одного согласованного HTTPS-запроса из дочернего Python.

Если на старом x86‑64 ядро требует поддержку v3, [выберите совместимый архив](../development/vpn-distribution.md#older-intel-or-amd-computers) командой `vpn --cpu compatible --archive ФАЙЛ`. Для возврата укажите `--cpu standard`. При обновлении выбор сохраняется.

В [офлайн-комплект](../proxies/offline-kit.md#carry-a-compatible-build-for-an-older-intel-or-amd-computer) можно включить оба варианта для x86‑64. Для базового варианта укажите `offline-kit install --cpu compatible`. Подпись отправителя проверьте отдельно через `delivery-signature verify`.

Чтобы [определить вариант ядра](../vpn/vpn-subscription.md#compare-core-versions-for-all-active-subscriptions-offline), укажите одобренный локальный файл в `vpn-compat --client-file`. У одной версии могут быть разные требования к процессору. У базовой сборки есть суффикс `amd64-compatible`.

На [Windows x64](../development/vpn-windows-service.md#choose-the-windows-core) выберите `--arch amd64-compatible` при одобрении, подготовке и проверке комплекта службы. В PowerShell укажите `-Arch amd64-compatible`. Для смены варианта нужно новое одобрение.

На [старой машине Linux x86‑64](../development/vpn-linux-tun.md#older-x86-64-linux-hosts) добавьте `--arch amd64-compatible` при подготовке комплекта через `vpn-policy linux-guard`. Для сверки установленного файла укажите ту же архитектуру в `vpn-policy linux-status`.

[Помощник macOS и Linux](../development/vpn-helper.md#check-the-installed-core) сверяет размер и хеш файла для этой платформы. Передайте файл, выбранный при установке. При замене системного ядра повторите привязку к Desktop, если она использовалась.

Откройте [«Подписанное ядро Mihomo»](../development/asset-catalog.md#keep-the-selected-mihomo-cpu-build). После проверки выпуска на x86-64 выберите `standard` или `compatible`. При первой установке предложена `standard`, при обновлении сохраняется выбранная сборка. Скачивание выпуска, загрузка архива и установка требуют отдельных подтверждений. При смене сборки откат к прошлой версии станет недоступен.

В «Настройке VPN» нажмите [«Проверить файлы ядра»](../development/vpn-distribution.md#check-for-avx2-before-installing). На Intel и AMD вы увидите, сообщает ли система о поддержке AVX2. Команда `vpn --inventory --cpu-info` показывает ту же подсказку. Сборка остаётся прежней.

На Mac с чипом M используйте ядро ARM64 даже под Rosetta. [Помощник проверяет ту же архитектуру](../development/vpn-helper.md#check-the-installed-core). Если `vpn --inventory` сообщает о прежнем выборе Intel, [перейдите на родное ядро](../development/vpn-distribution.md#move-a-previous-intel-selection-to-apple-silicon) командой `vpn --data DIR --move-from-intel ARCHIVE`. Перед запуском Desktop проверьте статус.

Для действующей подписки sing-box в macOS 26 и новее или Linux (ARM64 и x86-64) [установите утверждённое ядро локально](../vpn/vpn-subscription.md#check-the-installed-sing-box-core-from-desktop). Выберите «Сверить установленный sing-box». Перед закреплением версии подтвердите офлайн-проверку всего профиля. Если устройство только что получило профиль, Desktop на каждом этапе ждёт освобождения журнала до 100 мс. Если приложение всё ещё занято, обновите список устройств и повторите сверку.

При [сверке активных подписок](../vpn/vpn-subscription.md#compare-core-versions-for-all-active-subscriptions-offline) выберите исполняемый файл или официальный архив ядра для каждого устройства либо укажите `vpn-compat --client-file GRANT_ID FILE`. Программа проверяет известные файлы по SHA-256 без распаковки и запуска. Совпадение не подтверждает установку. Неизвестный файл нужно проверить отдельно.

Чтобы [ограничить память при офлайн-проверке](../phone/device-bundle.md#limit-memory-for-offline-checks), добавьте к `device-bundle` параметр `--client-cache-mib 64`. Значение `0` включает потоковую сверку каждого файла. Лимит относится к байтам исполняемых файлов в памяти одной команды.

Во время [офлайн-проверки комплекта для устройств](../phone/device-bundle.md#require-every-client-to-pass-in-offline-ci) оставьте программы на месте. В рамках одной команды Workbench может повторно использовать проверенную копию после побайтовой сверки обоих файлов. Версия клиента проверяется каждый раз.

При [сверке мобильного комплекта](../phone/device-bundle.md#compare-selected-bundles-in-desktop) сначала выберите распакованный исполняемый файл. Если выпуск определён по SHA-256, программа, версия и хеш заполнятся автоматически. Сверьте платформу и укажите согласованный минимум. Для незнакомого файла нужны независимо подтверждённые значения. Файл остаётся в браузере.

Включите «Расширенный режим» и в «Мобильных клиентах» выберите [«Проверить комплекты до или после копирования»](../phone/device-bundle.md#compare-selected-bundles-in-desktop). Укажите полученные независимо хеши и актуальные требования сервера. Отчёт проверяет целостность файлов и границы версий. Импорт проверьте отдельно на самом клиенте.

При [переносе профиля между Clash и sing-box](../phone/device-bundle.md#keep-tcp-destination-limits) проверьте `allowed_tcp_port_count`. Ноль означает полный запрет. Локальная копия сохраняет ограничения и не получает последующие обновления.

Перед выдачей [нескольких профилей](../phone/device-bundle.md#test-each-protocol-across-several-bundles) добавьте `--confirm-loopback-check` при проверке с локальным снимком сервера. Ошибка одного протокола остановит перевыпуск всей партии. Для [подписанных региональных обновлений](../vpn/vpn-subscription.md#follow-signed-regional-updates) выберите и подтвердите каждую группу ссылок. Смена локального DNS требует нового измерения с одобренным центром сертификации.

Для одного локального файла в «Моих узлах» выберите «Проверить все узлы» и [заранее подготовьте следующий узел](../proxies/personal-nodes.md#prepare-the-next-node-early). В CLI добавьте `--prepare-next` при просмотре и подтверждении. Одновременно могут работать два локальных ядра, поэтому потребуется больше памяти. Запросы к сервису остаются последовательными.

Для [импорта CSV групп](../gateway/group-csv.md#импорт-в-браузер-и-jmeter) в расширение сохраните строку заголовков и поля `host` и `port`. Сначала отключите соединение и снимите назначения сайтов. Для сохранения исходных идентификаторов групп используйте JSON.

В «Шлюзе» [проверьте выбранный порт приложения](../proxies/personal-nodes.md#choose-a-passed-node-and-verify-the-application-port) через первый разрешённый HTTPS-сервис. В панели [«Проверить доверие к выходам»](../vpn/vpn-policy.md#test-a-destination-and-save-a-restricted-profile) можно ограничить профиль Clash одним приложением и сайтом. Для своего сервера [сохраните ссылку и QR WhatsApp](../gateway/whatsapp-proxy.md#review-and-start) после готовности сервиса. В **Источники → Telegram из файлов** [выберите личные записи и сохранённые замеры](../gateway/telegram-profile.md#telegram-from-files).

В Linux сначала сохраните домашнюю сеть, затем включите [автовозврат на незнакомом Wi-Fi](../gateway/trusted-networks.md#return-on-unfamiliar-wi-fi-on-linux) для нужного порта. При [наблюдении за USB-модемом](../phone/usb-modems.md) укажите `--watch-profile` при предварительной проверке и запуске. Для [приглашённого устройства](../phone/device-invite.md#если-профиль-давно-не-обновлялся) можно узнать, когда клиент в последний раз запрашивал профиль. Одно сканирование QR не доказывает импорт.

Для [Hiddify на Android](../phone/hiddify-android.md) выдайте ссылки в Base64. На странице приглашения выберите **Hiddify · Android**, проверьте подписку и нажмите **Открыть в Hiddify**. Перед подтверждением сверьте адрес сервера. Чтобы получить изменения, нажмите **Update profile** в приложении. Для [FlClash](../phone/flclash-android.md) выберите Clash. Оба приложения сохраняют последнюю копию профиля после отзыва ссылки. [Сверьте активацию и получение](../phone/device-invite.md#как-читать-проверку-подключения) по отдельности. На Mac [проверьте маршруты приложений](../gateway/app-routes.md#проверка-на-своём-mac) командой `app-routes check-mac --data ./data`.

[Сверьте план восстановления системного прокси](../gateway/system-proxy.md#review-recovery-on-macos-and-windows), затем подтвердите его. Когда вы выходите из учётной записи Windows, перезагружаете или выключаете компьютер, программа сама возвращает прежний прокси. При ошибке службы Windows 1067 можно [повторно запустить установленный туннель](../development/vpn-windows-service.md#restart-after-an-unexpected-service-exit), сохранив защиту сети. Перед обновлением прежней службы прочитайте предупреждение о переходе.

Для [восстановления именованной проверки в Desktop](../proxies/personal-nodes.md#resume-a-named-check-in-desktop) укажите прежние файлы и цели, затем подтвердите доступ. В настройках VPN нажмите «Обновить» и [«Сверить исходные выходы»](../vpn/vpn-personal.md#review-a-subscriptions-original-exits) у подписки. Проверьте выбранные записи в «Моих прокси». В [sing-box для Android](../vpn/vpn-subscription.md#refresh-a-remote-profile-in-sing-box-for-android) задайте интервал в приложении. Отзыв ссылки не удаляет прежнюю загрузку. В Linux можно [приостановить один порт модема](../gateway/trusted-networks.md#resume-a-reviewed-port-after-a-brief-interruption) при кратковременном обрыве.

При [продолжении проверки узла](../proxies/personal-nodes.md#resume-at-the-next-service) работа начинается с первого неподтверждённого сервиса. Можно [проверять до восьми своих сервисов по файлам и подпискам вместе](../proxies/personal-nodes.md#mix-files-and-subscriptions-in-desktop). Перед открытием порта все цели проверяются заново. Чтобы использовать [один профиль из проверенной группы SSH](../gateway/ssh-port.md#open-one-port-from-a-finished-group), просмотрите параметры и подтвердите подключение. В отдельном Android-клиенте можно [выбрать приложения на один сеанс](../phone/personal-vpn-android.md#choose-apps-for-one-session). Остальные приложения используют обычную сеть. После восстановления связи [отложенные запросы DNS](../phone/personal-vpn-android.md) могут дойти через одобренный сервер даже после тайм-аута. Если Android сообщает, что сетью по умолчанию стал сам VPN, Workbench [проверяет доступную сеть](../phone/personal-vpn-android.md#on-the-phone) перед подключением. В терминале [сохраните ход работы](../proxies/personal-nodes.md#resume-a-named-cli-check) через `--checkpoint morning` и продолжите через `--resume morning` в пределах исходных пяти минут.

В «Личных узлах» доступен импорт [списка выходов sing-box](../proxies/personal-nodes.md#import-a-sing-box-json-list). На [Android](../phone/personal-vpn-android.md#switch-servers-without-disconnecting) выберите сервер и подтвердите переход. При неудачной проверке трафик блокируется до ручного повтора или отключения.

На Android после отключения можно [сделать сервер первым или исключить его](../phone/personal-vpn-android.md#edit-the-saved-pool). На Mac [сохраните подключения IKEv2 под разными именами](../vpn/personal-vpn-macos.md#switching-connections) и примените выбранное в macOS перед подключением.

В Android перед подключением можно выбрать [«Только на мобильной сети»](../phone/personal-vpn-android.md#pause-on-wi-fi). На **любом** Wi-Fi трафик защищаемых приложений блокируется. Для приглашённого устройства [сравните две проверки тех же портов](../vpn/vpn-share-tls.md#check-up-to-three-ports-on-the-same-server), чтобы увидеть изменения связи. В Android нажмите [«Проверить пул без VPN»](../phone/personal-vpn-android.md#check-the-pool-before-connecting), затем «Проверить все». Можно выбрать первый сервер с подтверждённым ответом DNS. Для запуска VPN нажмите «Подключить» отдельно.

В разделе «Шлюз → Личные узлы» [проверьте файлы и подписки вместе](../proxies/personal-nodes.md#mix-files-and-subscriptions-in-desktop). В «Источниках» откройте настройку VPN и [сравните версии клиентов](../vpn/vpn-subscription.md#in-desktop) с `server.json`. В Linux можно [вместе запустить проверенные порты USB-модемов](../gateway/trusted-networks.md#start-reviewed-ports-together).

[Запустите свой сервис по сохранённому профилю SSH](../gateway/ssh-port.md#use-one-saved-ssh-profile-for-hosting) или [проверьте локальные файлы вместе с личной подпиской](../proxies/personal-nodes.md#mix-files-and-subscriptions-in-the-cli). Для одной проверки по USB можно [временно пробросить порт Android](../phone/personal-vpn-android.md#check-with-a-temporary-usb-forward) на разрешённом устройстве.

После потери связи [VPN на Android](../phone/personal-vpn-android.md#on-the-phone) сохраняет маршруты до повторной проверки сети. [Приложение для Mac](../vpn/personal-vpn-macos.md#retry-once-after-sleep-or-network-loss) может один раз повторить подключение с вашего согласия. В перерыве на Mac возможен обычный выход в сеть. В Linux [сверьте USB-модемы](../gateway/trusted-networks.md#check-several-usb-slots-before-starting-ports) перед запуском отдельных портов.

При нестабильной связи укажите [число попыток SSH](../gateway/ssh-port.md#retry-a-failed-tcp-connection) до подтверждения профилей. Повторяется только начальное подключение по TCP. В [квитанции DNS](../vpn/vpn-subscription.md#follow-up-on-partial-delivery) посмотрите, каким устройствам ещё нужно обновить подписку.

Для двух временных входов к одному сервису на своём сервере Linux [откройте предпросмотр `ssh-port host`](../gateway/ssh-port.md#start-a-temporary-private-server). Перед передачей сверяйте ключ хоста и порты. Подписка HTTPS и QR-код дают доступ. Оставьте команду открытой на время работы.

Чтобы проверить свой HTTPS-сервис через мобильную сеть телефона, откройте [**Мобильный прокси по USB**](../phone/personal-vpn-android.md#mobile-proxy-over-usb) в тестовом клиенте Android. Сверьте домен, IPv4 и условия тарификации. Команда [`trusted-networks android-usb`](../phone/personal-vpn-android.md#verify-a-forward-from-the-computer) проверяет существующий проброс и отправляет один HTTPS-запрос HEAD. После работы остановите сеанс на телефоне и снимите проброс ADB.

В Linux можно открыть [отдельный локальный порт HTTPS для каждого активного USB-модема](../gateway/trusted-networks.md#run-a-private-https-port-per-usb-modem). Сверьте номер модема, имя и IPv4 своего сервиса. Порт требует пароль. Для него задаются срок и общий лимит байтов. Оператор может тарифицировать трафик.

После замены паролей из импортированного списка [восстановите привязки клиентов](../automation/migration-from-scrapoxy.md#восстановление-привязок-после-замены-паролей) и заново проверьте клиентов перед открытием порта. Для локальных подписок [проверка доставки настроек DNS](../vpn/vpn-subscription.md#check-delivery-of-the-approved-dns-revision) показывает, какие профили сервер отправил целиком с одобренной редакцией.

В настройках VPN можно [проверить сразу несколько профилей устройств](../vpn/vpn-subscription.md#watch-several-device-refreshes-together). Выберите от 2 до 32 активированных ссылок и обновите подписки на устройствах. Владелец увидит, какие файлы отправлены целиком. Импорт проверьте на самом устройстве. Для проверки нескольких комплектов перед передачей повторите [`--recheck-bundle КАТАЛОГ SHA256`](../phone/device-bundle.md#recheck-several-saved-bundles-offline) с утверждённой контрольной суммой каждого каталога.

Чтобы заново открыть [сохранённый порт Scrapoxy](../automation/migration-from-scrapoxy.md#возобновление-работы-клиентов-после-перезапуска), выберите сохранённый профиль HTTPS с определением страны. Нажмите **Перепроверить сохранённых клиентов**. Подтвердите порт и выдачу новых паролей отдельно после успешной проверки всех назначенных записей и стран.

Для подписанного GET к своей странице [разрешите две группы без общих адресов](../proxies/owner-fetch.md#allow-a-second-listener-before-connect). При наличии `failover_group` и разрешённого повтора второй порт используется только при сбое подключения TCP до CONNECT. При отказе сервиса запрос завершается. Для отдельно сохранённой сессии можно [посмотреть IP по данным сайта](../proxies/owner-fetch.md#read-the-service-ip-alongside-the-proxy) или [сообщить об отказе](../proxies/owner-fetch.md#pause-a-reported-proxy-for-your-own-service) без нового GET. Чтобы Playwright или Scrapy могли [сообщить о совпадении с образцом отказа](../automation/clients.md#report-a-signed-service-refusal), запросите заголовки маршрута и не передавайте квитанцию посторонним.

В разделе [«Мои узлы»](../proxies/personal-nodes.md#open-a-subscription-port-in-desktop) выберите «Открыть порт по HTTPS-подписке». Подтвердите первую загрузку, сверьте строки, подтвердите повторную загрузку и открытие порта. Для семейной подписки [проверяйте время полной отправки](../vpn/vpn-subscription.md#check-which-file-was-sent) отдельно от импорта на самом устройстве.

Для [возобновления работы клиентов](../automation/migration-from-scrapoxy.md#возобновление-работы-клиентов-после-перезапуска) подтвердите порт, привязки и страны заново. Передайте клиентам новые пароли. Для разбора перезапуска туннеля Linux используйте [`vpn-policy linux-status`](../development/vpn-linux-status.md#read-the-recovery-timeline).


На Mac с проверенным ядром откройте «Настройку VPN» и нажмите [«Проверить правила приложений на этом Mac»](../gateway/app-routes.md#проверка-на-своём-mac). Подтвердите локальную проверку с `curl` и `nc`. Неопознанные приложения останутся заблокированными.

В [`app-routes run-mac-plan`](../gateway/app-routes.md#несколько-https-запросов-на-mac) выберите по имени согласованные запросы HTTPS. Каждый из них выполняет отдельный проверенный процесс. При первом отказе серия останавливается.

На Mac команда [app-routes run-mac](../gateway/app-routes.md#запуск-из-командной-строки-на-mac) проверяет профиль с системным curl или nc. В Linux заново создайте и установите комплект служб, чтобы [обнаруживать смену адресов без переподключения](../development/vpn-linux-tun.md#address-changes-without-a-new-activation).

В разделе «Мои узлы» можно [проверить несколько HTTPS-сервисов](../proxies/personal-nodes.md#check-several-services-on-the-same-node). Введите до восьми имён через запятую без пробелов. Порт откроется после успеха всех проверок. Для раздельного TUN укажите IPv4 в том же порядке.

На общем порту после переноса выберите [«Перепроверить этот выход»](../automation/migration-from-scrapoxy.md#разные-клиенты-на-одном-защищённом-порту), чтобы подтвердить исходную страну перед новыми подключениями. В Linux можно [сверить модем с активным портом](../gateway/trusted-networks.md#check-an-active-usb-modem-on-linux) без переподключения.

Для [личных узлов QUIC](../proxies/personal-nodes.md#use-a-private-quic-server) нужен UDP до сервера. Для приложений остаётся TCP 443. Если в Linux используется Wi-Fi с DHCP, [заново сформируйте и установите комплект служб](../development/vpn-linux-tun.md#dhcp-sleep-and-portal-sign-in-in-one-session), чтобы учитывать смену адреса при прежнем шлюзе.

При [сопровождении списка IP провайдера](../proxies/provider-allowlist.md#retry-verification-on-an-unstable-connection) параметр `--retry-reads` позволяет повторить прерванное чтение. Изменение плана останавливает проверку без новой записи.

Для [корпоративного прокси с Kerberos в Linux](../gateway/corporate-pac.md#pac-gateway) подтвердите сумму PAC. Перед разрешением всех подходящих имён HTTPS проверьте маршрут и прямые исключения. При ошибке входа запрос блокируется.

В Linux с NetworkManager можно [ограничить порт с лимитом трафика текущим мобильным подключением](../gateway/trusted-networks.md#return-on-mobile-data-and-pause-at-home-on-linux). Автовозврат требует отдельного согласия. Если включено [восстановление туннеля Linux](../development/vpn-linux-tun.md#recover-after-a-network-change), служба также замечает пробуждение по счётчику сна ядра, когда он доступен. Для [роуминга в одной сети](../development/vpn-linux-tun.md#wi-fi-roaming-with-an-active-linux-tunnel) нужен заново сформированный и установленный комплект с `--pause-on-portal`.

На Mac [профиль для дочерних программ](../gateway/app-routes.md#файл-desktop-на-mac) использует проверку процесса и сокета. Встроенное правило Mihomo по имени процесса на испытанном Mac не сработало.

После [обновления подписки Hiddify](../vpn/vpn-subscription.md#check-an-import-in-hiddify) сверьте список внутри клиента. Даже успешная команда может вернуть прежний профиль из кеша. Перед включением системного туннеля изучите [ограничения восстановления в Linux](../development/vpn-linux-tun.md#five-consecutive-core-crashes-on-a-protected-gateway).

Для своего сервера IKEv2 на Mac [проверьте отдельное приложение Personal VPN](../vpn/personal-vpn-macos.md#use-a-signed-app) командой `host-vpn personal --app PATH --team-id TEAM`. Нужна сборка с разрешением Apple. Чтобы остановить туннель, нажмите **Отключить** до закрытия окна.

Откройте сохранённую группу Scrapoxy из зашифрованного файла и [назначьте клиентам разные доступы](../automation/migration-from-scrapoxy.md#разные-клиенты-на-одном-защищённом-порту). Номер порта общий, у каждого клиента свои временные логин и пароль. При отказе доступ не переключается.

Можно [проверить работающий сервер Mihomo в изолированной Linux](../phone/device-bundle.md#send-a-test-through-the-running-server) и [передать проверенный региональный DNS в локальную подписку](../vpn/vpn-subscription.md#deliver-a-measured-regional-dns-revision-to-local-mihomo). При изменении выбора DNS повторите замер и подтверждение.

В [настройках Kerberos для Windows](../gateway/corporate-pac.md#windows-kerberos-в-desktop) включите взаимную проверку до сверки корпоративного прокси. Для нового [сеанса SOCKS5 UDP](../proxies/personal.ru.md#socks5-udp-для-одного-сервиса) нужен свежий замер, даже если на экране остался предыдущий результат.

При обрыве во время подтверждённой передачи профиля [страница приглашения](../vpn/vpn-subscription.md#automatic-recovery-on-the-invitation-page) может один раз повторить выдачу в течение 30 секунд. Оставьте исходную вкладку открытой.

Для Kerberos в Windows можно [потребовать взаимную проверку](../gateway/corporate-pac.md#взаимная-проверка-службы-и-многошаговый-обмен) флагом `--require-kerberos-mutual` в CLI. В Linux укажите PID собственного процесса и закрытый файл конфигурации для [сверки запущенной версии Mihomo](../phone/device-bundle.md#verify-the-running-mihomo-version-on-linux).

Для Linux без домашней раздачи можно [приостановить туннель при обнаружении страницы входа в сеть](../development/vpn-linux-tun.md#pause-on-a-captive-portal). Требуется NetworkManager. Автоматического входа нет.

Если активация зависла, [остановите ожидание и повторите в той же вкладке](../phone/device-invite.md#если-связь-прервалась-во-время-активации). Клиент с поддержкой повтора может один раз [восстановить потерянный ответ подписки](../vpn/vpn-subscription.md#retry-a-lost-https-refresh) в течение 30 секунд.

В [профиле SSH](../gateway/ssh-port.md#desktop-gateway) можно выбрать проверку HTTPS до подтверждения подключения. В [Linux с NetworkManager](../gateway/trusted-networks.md#returning-after-sleep-or-a-lost-route) для возврата к доверенному выходу Wi-Fi обычно нужны два совпадающих показания. При повторной попытке за десять секунд нужны три совпадения с интервалом не менее секунды.

Проверьте правило для своего локального приложения на [Mac](../gateway/app-routes.md#автоматический-выбор-на-mac) или в [Windows](../gateway/app-routes-windows.ru.md). Эти проверки не включают системную маршрутизацию.

После сверки импорта из Scrapoxy [откройте личную группу на постоянном порту](../automation/migration-from-scrapoxy.md#личная-группа-на-постоянном-порту-с-паролем). До остановки используется один проверенный доступ. При каждом запуске копируйте новый пароль.

В Linux можно [проверить два клиента с одним сервером](../phone/device-bundle.md#test-a-local-server-and-client-together) на локальном интерфейсе. В Windows после сна [проверьте состояние установленной службы](../development/vpn-windows-service.md#sleep-wake-and-network-changes) перед продолжением работы.

Откройте **Шлюз → Проверка по базам прокси**. После подтверждения [«Проверить мой IP»](../vpn/connection-review.md#check-my-ip-or-a-measured-exit) обращается напрямую к ipify и proxycheck.io. «Показать измеренные выходы» работает без сети. При проверке выбранного выхода его IP передаётся proxycheck.io. Если сервис одновременно отметил прокси и возможную компрометацию, новые соединения через этот выход в общем шлюзе и на портах групп приостанавливаются на час во всех процессах с этой папкой данных. Другие процессы применяют паузу при обновлении. Хеш адреса с солью и отметки времени сохраняются после перезапуска. По одному отчёту нельзя установить заражение устройства.

Перед [сменой корпоративного прокси или возвратом PAC из копии](../gateway/corporate-pac.md#смена-и-возврат-в-desktop) остановите личный порт. При [проверке клиентов на Mac](../phone/device-bundle.md#test-a-local-server-and-client-together) локальная проба HTTPS сверяет сертификат самого прокси.

В Linux администратор может [разрешить восстановление домашней раздачи](../development/vpn-linux-tun.md#restore-active-home-sharing) после краткого обрыва на том же подключении. Если раздачу остановили вручную, она останется выключенной. На Windows [применяйте региональные настройки DNS](../vpn/dns-lab.md#regional-dns-pairs-on-windows) только после остановки обоих клиентов.

После активации приглашения [проверьте подписку целиком](../phone/device-invite.md#profile-check), чтобы скопировать ссылку или открыть приложение. Ограничение размера составляет 1 МиБ. При изменении профиля нужно новое приглашение. Импорт проверьте в самом приложении. Для автономного комплекта можно [проверить каждый клиент и протокол](../phone/device-bundle.md#test-a-local-server-and-client-together) перед записью.

Если получение доступа прервалось, [повторите активацию в той же вкладке](../phone/device-invite.md#claim-retry) в течение 30 секунд с первого нажатия. IP должен остаться прежним. В Desktop можно [измерить ответы DNS для подписанной ревизии](../vpn/dns-lab.md#apply-a-signed-revision-in-desktop) перед обновлением двух остановленных клиентов.

В Windows [сверьте маршруты с экспортированным файлом](../development/vpn-windows-status.md#compare-your-windows-export). На Mac с подписанным системным помощником заранее подготовьте команды для [включения и снятия фильтра PF](../development/vpn-macos-service.md#optional-pf-filter) из локальной консоли. После остановки туннеля новые соединения могут остаться заблокированными. Действующие соединения могут сохраниться.

Для экспериментального [установленного туннеля Windows](../development/vpn-preview.ru.md#установленная-служба-windows) нужна отдельная установка службы администратором. Изменения затрагивают всех пользователей. Правила могут оставить компьютер без сети после сбоя или перезагрузки. Заранее подготовьте [комплект](../vpn/windows-tunnel-kit.md) и сохраните [инструкцию восстановления](../development/vpn-windows-service.md#local-recovery). Не полагайтесь в Windows только на эту фильтрацию.

Администратор может [разрешить восстановление туннеля Linux после смены сети](../development/vpn-preview.ru.md#восстановление-после-потери-сети). Служба может подключиться повторно через другую сеть. В Windows [проверьте точное имя службы Kerberos](../gateway/corporate-pac.md#windows-kerberos-в-desktop) перед открытием порта PAC.

В разделе [«Мои узлы»](../development/vpn-preview.ru.md#мои-узлы-tls) проверьте свои VLESS, VMess, Trojan, Shadowsocks AEAD, Hysteria 2 или TUIC v5. Порт открывается только после успешной проверки. В «Моих прокси» можно [сохранить профиль SSH](../gateway/ssh-port.md#my-ssh-servers-in-my-proxies).

На выделенном шлюзе Linux [остановите раздачу с сохранением туннеля](../development/vpn-linux-tun.md#control-home-sharing-in-desktop). При перезапуске туннеля раздача может возобновиться. Для [автоматического возврата](../vpn/vpn-wake.md#events-and-limits) личного порта после входа в Wi-Fi нужны предварительное разрешение и свежая проверка.

Для совместимого клиента Android проверьте приглашение Clash и [скачайте секретный файл YAML](../phone/device-invite.md#mihomo). Новое приглашение можно открыть в той же вкладке и активировать отдельно. Отзыв остановит обновления. Удалите также профиль и кеш выходов на устройстве. На Mac можно [проверить связку клиента и сервера](../phone/device-bundle.md#test-a-local-server-and-client-together) с временными локальными реквизитами.

При [замене личного порта на вход VPN с паролем](../vpn/vpn-devices.md#open-a-password-protected-personal-port) проверьте, какие соединения закроются. Для [домашнего шлюза Linux](../development/vpn-linux-tun.md#use-a-dedicated-home-gateway) нужны изолированная проводная сеть, локальная консоль администратора и отдельный компьютер. Защита может отключить сеть у всех пользователей.

После сна [Windows может возобновить работу того же порта](../vpn/vpn-wake.md#events-and-limits) в согласованной сети. При обнаружении страницы входа нужно подтверждение. В Linux [защита при загрузке](../development/vpn-linux-tun.md#enable-the-guard-at-boot) может отключить сеть у всех пользователей. Включайте её только при доступе к локальной консоли.

Для [личного порта с PAC](../gateway/corporate-pac.md#personal-pac-direct) подтвердите каждое прямое назначение отдельно. При прямом подключении локальный DNS видит имя, а сервис видит ваш исходящий IP. [OpenClash](../gateway/router-profile.md#follow-personal-checks-with-openclash) может обновлять согласованный профиль по свежим личным проверкам.

Для [личного туннеля Windows](../development/vpn-preview.ru.md#профиль-для-windows) выберите Windows в настройках VPN. Сохраните профиль для маршрута по умолчанию или списка адресов. Запустите совместимый клиент отдельно и [проверьте маршруты](../development/vpn-windows-status.md#check-selected-ipv4-routes). Для одного разрешённого TCP-сервиса есть команды [WireGuard](../gateway/wireguard-port.md#open-one-port-on-windows) и [OpenSSH](../gateway/ssh-port.md#windows-command-line).

В настройках VPN можно [открыть порт с паролем](../development/vpn-preview.ru.md#локальный-порт-с-паролем) для одного проверенного личного прокси. Для Mac [выберите macOS при выгрузке](../development/vpn-preview.ru.md#профиль-для-macos). Для установки службы нужен подписанный помощник. В Linux [сверьте свежий снимок правил](../development/vpn-linux-status.md#verify-a-recent-firewall-snapshot) через `vpn-policy linux-status --verify-firewall`.

Для Linux [подготовьте профиль личного HTTPS-прокси и службы](../development/vpn-preview.ru.md#личный-tun-для-маршрута-по-умолчанию). Используйте локальную консоль. В настройках VPN откройте «Установленный туннель Linux» и [проверьте оба маршрута](../development/vpn-linux-status.md). Остановка туннеля сохраняет блокировку трафика до отдельного подтверждения. В доверенной сети можно [приостановить автовозврат личного шлюза](../gateway/trusted-networks.md#temporarily-pause-the-port-and-automatic-return).

В **Источниках** выберите [Показать настройки VPN в этом сеансе](../development/vpn-preview.ru.md#профиль-tun-для-выбранных-адресов). Подтвердите перезагрузку страницы и выберите один проверенный личный прокси для профиля TUN. Запросы DNS пойдут напрямую к вашему серверу по TLS. Остальные назначения останутся вне туннеля. После [смены сети](../vpn/vpn-wake.md#events-and-limits) личный шлюз дожидается повторной проверки маршрута.

[Проверьте UDP-клиент локально](../development/network-lab.md#test-a-local-udp-client). При обычном опросе состояния приём пакета продолжается. Изменение группы или завершение сеанса останавливает ответы.

В «Шлюзе» [проверьте корпоративный PAC и запустите личный порт](../gateway/corporate-pac.md#запуск-из-desktop). В изолированной Linux можно проверить [отдельные маршруты TUN с DNS поверх TLS](../development/vm-lab.md#personal-split-tun-with-dns-over-tls).

Включите [паузу для домашней сети](../gateway/trusted-networks.md#pause-at-home-and-resume-away), [управляйте VPN Windows](../gateway/host-vpn.md#windows-desktop) или [ограничьте личный порт корпоративным PAC](../gateway/corporate-pac.md#personal-pac-port). Для приложения без SOCKS можно [добавить локальный UDP-порт](../vpn/vpn-devices.md#send-udp-from-an-application-without-socks-support) в проверенный профиль.

В командной строке можно [подключить сохранённый личный VPN в Windows](../gateway/host-vpn.md#windows-cli), [сравнить правила для трёх классов доверия](../vpn/vpn-policy.md#compare-the-three-trust-classes) и [подготовить DNS для двух клиентов](../vpn/dns-lab.md#save-a-regional-choice-for-desktop-and-mihomo) после нового замера. Для личного шлюза проверьте [условия возврата после сна](../vpn/vpn-wake.md#events-and-limits).

[Профиль UDP](../vpn/vpn-devices.md#limit-a-udp-profile-to-one-application-port) можно ограничить одним портом своего сервера после замера. В Windows доступна [локальная проверка владельца портов ядра](../gateway/vpn-port-windows.md). [Помощник](../development/vpn-helper.md#use-a-reviewed-local-profile) проверяет содержимое файла профиля по утверждённому отпечатку.

В «Шлюзе» [откройте личный порт SSH](../gateway/ssh-port.md#desktop-gateway), [перенесите назначения из PAC](../gateway/corporate-pac.md#импорт-и-откат-в-desktop) в остановленную группу или [сравните наблюдения браузера](../vpn/vpn-leaks.md#browser-evidence). Можно [выбрать общий зашифрованный DNS](../vpn/dns-lab.md#prepare-desktop-and-mihomo-together) для личного шлюза и локального Mihomo. Запуск каждого клиента подтверждается отдельно.

В разделе [«Шлюз → DNS Lab»](../vpn/dns-lab.md#start-the-personal-gateway-in-desktop) выберите личную запись и сверьте отпечаток сохранённого DNS-сервера. Подтвердите выбор на этот сеанс. Для изолированной гостевой Linux можно отдельно [разрешить один автоматический перезапуск](../development/vpn-lab-desktop.md#allow-one-automatic-restart). Маршруты основной ОС сохраняются.

Для [подключения через свой SSH-сервер](../gateway/ssh-port.md#review-and-connect) сверьте отпечаток сервера и точное назначение TCP командой `ssh-port`. Подтвердите владение и задайте отдельный пароль локального SOCKS5. Проверьте доставку в клиенте.

Linux AppImage очищает унаследованные настройки Workbench. Для [одного сеанса UDP](portable.md#pass-an-echo-key-to-one-appimage-session) передайте адрес и ключ эхо-сервера через закрытый канал с `--udp-echo-stdin`. Сам запуск приложения не начинает проверку UDP.

Для [выгрузки DNS в sing-box](../vpn/dns-lab.md#export-a-saved-selection-to-sing-box) укажите сохранённый отпечаток и версию клиента. Перед записью нового файла подтвердите хеш предпросмотра, затем проверьте результат в целевом клиенте.

Для [продления UDP-сеанса](../proxies/personal.ru.md#socks5-udp-для-одного-сервиса) подтвердите новый замер до истечения срока. Сохраняются клиент, порт, IP выхода и счётчики трафика. Неудачный или запоздалый замер времени не добавляет.

Для HTTPS-клиента без PAC [откройте временный порт CONNECT](../gateway/route-policy.md#use-one-connect-port-without-pac) в редакторе групп. Сверьте назначения и подтвердите порты запущенных групп. Для прямого маршрута укажите точные IPv4 и порт. Работайте только на личном доверенном компьютере. Подключиться к порту могут и другие локальные процессы.

В [«Обновлениях подписок устройств»](../vpn/vpn-subscription.md#diagnose-a-failed-update-on-android-or-iphone) по номеру последнего запроса проверьте, повторило ли устройство попытку. Уточните версию на самом устройстве до исправления. Можно отозвать одну ссылку. На Linux при [требовании войти в Wi-Fi](../vpn/vpn-wake.md#events-and-limits) выдача ждёт восстановления связи и вашего повторного согласия.

В [редакторе группы](../gateway/route-policy.md#export-from-desktop) проверьте маршруты клиента, выбранную группу и каждое прямое назначение. Импортируйте PAC в совместимую программу. Работа PAC зависит от клиента и действующего порта группы. Файл не заменяет межсетевой экран.

В разделе [«Мои прокси → SOCKS5 UDP для одного сервиса»](../proxies/personal.ru.md#socks5-udp-для-одного-сервиса) выберите одобренную запись в зашифрованном файле. Подтвердите адрес приложения и срок до измерения. Этот порт обслуживает только UDP. Перед сменой записи остановите его.

Для [UDP к своему сервису](../automation/proxybroker.md#relay-udp-to-one-application-on-your-own-server) используйте отдельный личный порт SOCKS5 и проверочный сервер на том же IPv4. Клиент должен указать свой реальный исходный порт UDP. У остальных приложений UDP автоматически не включится.

Чтобы [выбрать сохранённые ответы проверочного сервиса](../automation/proxybroker.md#select-a-saved-judge), укажите `proxybroker find --judge URL` для личной коллекции. Адрес должен точно совпасть с адресом в выбранной ревизии профиля. Новых запросов нет.

Фильтр [`proxybroker find --dnsbl`](../automation/proxybroker.md#filter-by-saved-dnsbl-answers) требует сохранённых ответов `clear` для зон выбранного профиля. Новых DNS-запросов нет.

В Linux кнопка **Подключить** сама направляет браузер через VPN на всех обычных рабочих столах. В XFCE и LXQt это действует только для Firefox, а для других браузеров первая страница предложит [два пути](../start/free-vpn-linux.ru.md#подключение-и-возврат-настроек). Если погас свет, прежние настройки вернутся [при следующем входе](../start/free-vpn-linux.ru.md#power-cut).

Чтобы раздел **Шлюз** работал с [настройками рабочего стола Linux](../gateway/system-proxy-gnome.md#linux-desktop), запустите личный шлюз при выключенном системном прокси. Проверьте параметры перед подтверждением. Некоторые приложения могут их игнорировать. Не изменяйте настройки прокси во время сеанса.

В [панели личного порта WireGuard](../gateway/wireguard-port.md#schedule-profiles-in-desktop) выберите расписание на сутки, укажите от двух до восьми файлов и время начала в UTC. Подтвердите каждую пару. В панели меняется номер профиля, порт остаётся прежним. При необходимости переподключите клиентов с долгоживущими соединениями.

[Проверьте соединение](../vpn/connection-review.md) через собственный HTTPS-сервис. [Системный прокси](../gateway/system-proxy.md) изначально выключен и действует на приложения, которые учитывают настройки ОС. Чтобы APT и Docker CLI подхватывали настройки в новых терминалах, [выберите файл запуска оболочки](../gateway/dev-clients.md#activate-apt-and-docker-in-new-shells). Для активированного устройства [измените подписку](../vpn/vpn-subscription.md#refresh-an-activated-device) и обновите её в клиенте.

Чтобы git, npm, pip, Docker, VS Code или ИИ-программы шли через ваш VPN или шлюз, выполните `proxy-workbench tools on`; `tools off` возвращает всё как было. [Прокси для инструментов разработчика](../automation/developer-tools.ru.md). Также доступны `tools docker` ([Docker](../automation/docker.ru.md)), `tools scope` и `tools winhttp` ([PowerShell, WinHTTP и Excel](../automation/shells-winhttp-excel.ru.md)), `tools check-proxy` ([проверка 407 NTLM/Negotiate](../automation/windows-proxy-407.ru.md)), `tools emulator` ([эмулятор Android](../automation/android-emulator.ru.md)) и `tools run --watch` ([куда обращается программа](../automation/watch-ai-traffic.ru.md)). Готовые примеры есть для [Playwright, Selenium и Scrapy](../automation/browsers-and-scrapers.ru.md) и [бесплатного списка без ключа](../automation/free-proxy-list-api.ru.md).

В ротирующем шлюзе можно включить повтор безопасных запросов (включая `407`), смотреть счётчик сбережённого платного трафика ([ротация шлюза](../gateway/gateway-rotation.ru.md)) и не отправлять картинки, видео и шрифты на платный уровень ([экономия на медиа](../gateway/media-budget.ru.md)). Для подключения программ добавлены [примеры на Java, C#, PHP и Puppeteer](../gateway/gateway-clients.ru.md), они работают и с портом под паролем.

Владелец может [разрешить телефону выбрать страну](../phone/phone-control.md#choose-a-country) из разрешённых для устройства выходов. Изменение вступает в силу при обновлении подписки. Перед импортом файла можно [проверить его установленным клиентом](../phone/device-bundle.md#check-with-installed-clients).

В [расширении браузера](../automation/browser-extension.md#optional-manual-ip-measurement) запросите проверку IP после выбора группы. При отключении результат очищается. Для [доступа из локальной сети](../gateway/gateway-lan.ru.md) используйте отдельный пароль. После сна или смены адреса проверьте сеть ещё раз.

Для [одной доверенной команды CI](../proxies/allowlist-from-usage.md#run-one-trusted-ci-command) выберите остановленную группу. Укажите разрешённые имена, лимит байтов и время работы. Команда `allowlist-from-usage run` применяет эти ограничения к трафику через временный порт. По умолчанию правила не охватывают прямые подключения. В Linux для доверенного задания с HTTPS включите [изоляцию процессов](../proxies/allowlist-from-usage.md#require-private-networking-on-linux) и [проверку адресов](../proxies/allowlist-from-usage.md#require-a-public-dns-answer-for-each-tunnel) флагами `--strict-linux --public-dns`. В этом режиме обычный HTTP отклоняется.

Для одной программы в Linux или macOS откройте [отдельный порт WireGuard](../gateway/wireguard-port.md#use-several-profiles-or-existing-group-ports) через CLI приложения или пакета Python. Подтвердите точные назначения и подключитесь к 127.0.0.1 с временным паролем. Для [смены профилей на одном порту](../gateway/wireguard-port.md#switch-profiles-on-one-port) укажите время начала в UTC для каждого файла. После смены переподключите клиентов с долгоживущими соединениями. Системные маршруты сохраняются.

Для одного сервиса откройте в Desktop [«Шлюз → Личный порт WireGuard»](../gateway/wireguard-port.md#open-one-port-in-desktop). Проверьте файл, адрес и время работы, затем подтвердите открытие порта. Пароль доступен только в этой вкладке до перезагрузки. Когда закончите, закройте порт отдельной кнопкой.

Для одного клиента с поддержкой PAC [проверьте назначение](../gateway/route-policy.md#export-client-routes-to-a-local-pac) и подтвердите каждый прямой маршрут, включая [локальные устройства](../gateway/route-policy.md#create-and-move-a-local-device-list). Блокировка зависит от настроек клиента и свободного 127.0.0.1:9. Перед остановкой группы отключите PAC.

Чтобы [назначить свой выход каждой доверенной сети](../gateway/trusted-networks.md#choose-a-private-exit-for-each-trusted-network), запомните согласованные выходы и подтвердите автоматический возврат для выбранных сетей. При смене сети соединения обрываются, номер порта сохраняется. В неизвестной сети порт остаётся на паузе.

Для [регионального выбора в DNS Lab](../vpn/dns-lab.md#run-a-regional-dns-selection) подтвердите ревизию и отпечаток проверенного локального профиля. Системные параметры DNS сохраняются.

В [DNS Lab](../vpn/dns-lab.md#save-one-selection-for-the-gateway-and-mihomo) один замер выбирает сервер DoT или DoH для профиля Mihomo и [личного порта](../automation/proxybroker.md#resolve-the-personal-proxy-over-dot-or-doh). Для каждой программы подтвердите использование выбранного сервера отдельно.

Для отдельного [порта личной записи](../automation/proxybroker.md#start-a-personal-port-from-the-cli) закройте Desktop. Команда `proxybroker serve --data DATA --list-accounts` выводит адреса и ревизии локально. Для запуска укажите выбранную запись, ревизию и `--confirm-owner`. Порт доступен другим процессам этого компьютера.

**Linux.** Если выбрали [свой узел Tailscale](../gateway/tailnet-exit.md#linux-desktop), обновите статус после перезапуска службы. Если поставили соединение на паузу или возобновили его вне Workbench, управляйте им в самом Tailscale.

Для телефона можно [разрешить остановку и запуск одного порта](../phone/phone-control.md#stop-and-start-one-limited-personal-port) на пять минут. После остановки клиентам придётся подключиться заново. Исходные сроки и расход трафика сохраняются.

Для одного разрешённого сервиса HTTPS можно [подготовить профиль Mihomo](../gateway/ssh-port.md#import-a-temporary-profile-in-mihomo) командой `ssh-port host --mihomo`. Импортируйте `mihomo.json` целиком и выберите один из двух вариантов. Параметр `--check-subscription installed REQUIREMENTS` проверит файл установленным клиентом до подключения к серверу.

При использовании `ssh-port host --sing-box` в macOS и Linux можно [проверить файл подписки до подключения к серверу](../gateway/ssh-port.md#verify-the-subscription-before-sending-it-to-the-server). Добавьте `--check-subscription SING_BOX REQUIREMENTS`, сверьте версии и суммы и отдельно подтвердите локальную проверку с `--confirm-client-check`. Чтобы выдавать подписку только после успешной проверки обоих путей, перед просмотром также задайте [`--check-nodes --require-all-nodes`](../gateway/ssh-port.md#review-start-and-stop).

Для сохранённого сервера SSH добавьте `--journal morning` при просмотре и подтверждении запуска. В Windows для запуска нужен Python 3.13 или новее и доступная только владельцу папка данных на встроенном локальном диске. После обрыва [найдите квитанции](../gateway/ssh-port.md#recover-host-receipts-from-a-local-journal) через `--check-journal morning`. Подтвердите проверку оставшихся сеансов в режиме чтения.

Для [сверки закрытия нескольких временных сеансов](../gateway/ssh-port.md#verify-several-host-sessions-after-a-disconnect) укажите `ssh-port host --saved ИМЯ --check-closures ФАЙЛ` для одного сохранённого сервера. При потере ответа добавьте `--retry-unconfirmed` со значением из последнего отчёта и подтвердите оставшиеся сеансы заново.

Для временного сервера под вашим управлением добавьте `--sing-box` при просмотре и подтверждении `ssh-port host`. [Откройте QR в sing-box для Android](../gateway/ssh-port.md#import-a-temporary-profile-in-sing-box-for-android), отключите автообновление и подтвердите импорт. Профиль предназначен для одного согласованного сервиса. После выключения сервера удалите копию с телефона.

Если несколько USB-модемов в Linux используют один тариф, задайте [`group_max_bytes`](../gateway/trusted-networks.md#share-one-data-allowance-across-reviewed-ports) в закрытом JSON для `--start-ports`. После исчерпания общего лимита все порты останавливаются. При паузе предыдущий расход сохраняется.

В Linux откройте «Доверенные сети → USB-модемы в Linux», чтобы [наблюдать за четырьмя активными подключениями](../phone/usb-modems.md#observe-in-desktop). Локальная проверка не отправляет данные сервису. При смене SIM, маршрута или активации повторите выбор.

После ручного проброса порта телефона откройте [«Проверка Android по USB»](../phone/personal-vpn-android.md#verify-a-manual-forward-in-desktop) в «Источники → Настройки VPN». Сверьте сервис с экраном телефона и подтвердите одну проверку. После работы удалите проброс вручную.

В [«Мобильном прокси по USB»](../phone/personal-vpn-android.md#mobile-proxy-over-usb) уменьшите «Лимит, КиБ» или «Время, с». При обрыве и новом подтверждении пароль сменится, а общий остаток и первоначальный срок сохранятся. Счётчик учитывает пересылаемые байты TLS в обе стороны.

После [восстановления мобильной сети Android](../phone/personal-vpn-android.md#after-a-mobile-interruption) закройте старый проброс USB. Подтвердите новый сеанс на телефоне и используйте указанные заново порт и пароль. В macOS администратор может [связать подписанный помощник с подписанным Desktop](../development/vpn-macos-service.md#pair-the-helper-with-signed-desktop).

Чтобы добавить несколько [пар доменов DIRECT](../gateway/country-routes.ru.md), введите свои домены через запятую в поле «Ваш домен без www». Просмотрите каждый адрес. При прямом соединении сайт видит ваш IP. Перед экспортом [сверьте изменения допуска](../vpn/vpn-policy.md#understand-a-change-on-replay). Если другая программа изменила [системный прокси](../gateway/system-proxy.md), устраните конфликт и снова проверьте план восстановления.

На [Android](../phone/personal-vpn-android.md#mobile-proxy-over-usb) дождитесь подтверждения мобильной сети в течение десяти секунд. Потеря сети завершает сеанс USB. Если [загрузка профиля](../phone/device-invite.md) оборвалась, вернитесь в исходную вкладку и нажмите «Запросить тот же файл». Доступен один повтор в течение 30 секунд от начала загрузки до истечения срока активации.

</details>

<a id="api"></a>

## Получить результаты через локальный API

В «Ключах API» создайте ключ с правом чтения нужной коллекции. Передайте его через переменную окружения. Порты API и шлюза различаются. В этом примере для оболочки POSIX используется стандартный порт. Ключ не попадает в URL или аргументы программы.

```sh
printf 'Authorization: Bearer %s\n' "${PROXY_WORKBENCH_KEY:?}" |
  curl -qfsS --noproxy '*' -H @- http://127.0.0.1:8765/v1/results
```

При HTTP 403 проверьте права ключа и выбранную коллекцию. Если потерялся ответ на запуск задания, повторите тот же запрос с исходным ключом идемпотентности. [Описание API и примеры](../automation/api.md)

<details markdown="1">
<summary>Задания API, фильтры и автоматизация</summary>

Для сравнения до восьми наборов фильтров [за одно чтение](../automation/api.md#compare-saved-matches-from-one-collection) отправьте `POST /v1/collections/{id}/matches/batch`. Сохраните тот же запрос в JSON и выполните `quick-find --data DIR --collection ID --cached-batch filters.json` для чтения из файла. Обе команды возвращают группы в заданном порядке без обращений к адресам. После обрыва импорта [повторите исходную команду CLI](../automation/resume-collection.md). Она сверит записанное начало и продолжит со следующей строки. Для [подготовки списка в Windows](windows-run-inputs.md) нужен локальный несъёмный диск с поддержкой списков доступа. В Desktop нажмите [«Добавить фильтр»](../proxies/quick-find.md#сравнение-фильтров), чтобы сравнить до восьми выборок в одном снимке и выбрать одну для выгрузки.

Через локальный API на POSIX [загрузите личный список по частям](../automation/api.md#check-a-large-local-list), сверьте счётчики и отправьте подтверждённые идентификаторы в `/v1/checks/run`. Файлы останутся в папке данных. В Python [продолжайте ожидание группы](../automation/watch-jobs.md#resume-a-typed-union-watch-in-python) с параметром `resume_matches`.

Запрос [`GET /v1/results?stable_only=true`](../automation/api.md#list-stable-proxies) отбирает адреса по истории успешных проверок. Нужны оба разрешения на чтение результатов. В скриптах ProxyBroker [найдите запись последней выдачи по адресу](../automation/proxybroker.md#look-up-a-queued-result-by-address). Тот же фильтр работает в `/v1/results/top` и `/v1/results/random` до ограничения числа адресов.

Для получения общих результатов нескольких поисков из Python используйте [`read_match_union`](../automation/watch-jobs.md#read-a-typed-union-in-python). Если [сбор и проверка](../automation/run-stream-recovery.md) прервались при закрытии полностью сохранённого списка, повторная загрузка ему не нужна. [Фильтр сохранённых HTTP-измерений](../automation/proxybroker.md#filter-by-saved-http-level) в ProxyBroker принимает `--lvl` для личной коллекции. В выгрузке Fresh JSON нет записей эталонного сервиса. Уровень относится к предыдущей проверке на вашем эхо-сервисе. Чтобы отслеживать выдачу до выполнения квот или завершения заданий, используйте [`watch_match_union`](../automation/watch-jobs.md#watch-a-typed-union-in-python). Из [отчёта ProxyBroker](../automation/proxybroker.md#reuse-a-saved-text-report) можно взять адреса без старых оценок.

Команда `region-presets asset-mirrors` показывает [зеркала для выбранной страны](../proxies/region-presets.md#choose-asset-mirrors-by-country). Применение подписанной рекомендации нужно подтвердить отдельно. Затем сверьте новый план загрузки.

В `find` и `grab` можно отбирать локальные результаты по [JSON-отчёту ProxyBroker](../automation/proxybroker.md#reuse-a-saved-json-report). Отчёт задаёт адреса и порты, актуальные замеры берутся из Workbench.

Для [общего списка по нескольким заданиям](../automation/watch-jobs.md#wait-for-distinct-addresses-across-jobs) используйте `watch-jobs --snapshot-matches --until-unique N`. Команда обычно запрашивает только N разных адресов. Добавьте [`--min-per-job M`](../automation/watch-jobs.md#require-a-minimum-contribution-from-each-job), чтобы получить хотя бы M адресов от каждого задания. С `--sort latency` приоритет получают меньшие задержки с учётом этих минимумов.

Для двух заданий добавьте `matches=true&until_unique=5&min_per_job=2` к [запросу прогресса API](../automation/api.md#read-one-set-of-distinct-private-addresses). Берите результаты только при `union.ready=true`. Для [сортировки по задержке](../automation/api.md#require-time-left-before-selecting-a-job-result) добавьте `sort=latency`. При [продолжении поиска](../automation/run-stream-recovery.md#поведение-после-возобновления) программа сохраняет все прежние позиции очереди, включая незавершённые, и заполняет только свободные места.

Команда [`watch-jobs --inspect-matches FILE`](../automation/watch-jobs.md#inspect-a-saved-wait-offline) показывает, сколько времени и запросов осталось после прерывания. Подлинность файла проверяется при продолжении с исходным ключом.

Чтобы продолжить групповое ожидание после перезапуска, добавьте [`--match-checkpoint ФАЙЛ`](../automation/watch-jobs.md#resume-a-group-wait) к `--snapshot-matches --until-matches N`. При продолжении укажите `--resume-matches ФАЙЛ` в прежней рабочей области. Сохраните порядок заданий, ключ и лимиты.

Чтобы дождаться одновременной готовности нескольких заданий, передайте их ID в [`watch-jobs --snapshot-matches --until-matches 5`](../automation/watch-jobs.md#wait-for-every-selected-job). Команда выдаст по пять актуальных личных адресов из одного снимка. Сначала проверьте код завершения.

Для сравнения личных заданий на один момент времени используйте [`GET /v1/jobs/progress?ids=A,B&matches=true`](../automation/api.md#read-private-matches-for-several-jobs-together). В терминале подставьте свои ID в [`watch-jobs --job A --job B --snapshot-matches --match-limit 20`](../automation/watch-jobs.md#take-one-private-snapshot). Команда выводит личные адреса и завершается. Для непрерывного наблюдения есть `--batch-matches`.

Чтобы получить свежие результаты во время поиска, добавьте [`min_valid_seconds=60`](../automation/api.md#require-time-left-before-selecting-a-job-result) к `matches=true`. Сначала сервер исключит адреса, действующие не дольше минуты, затем выберет первые результаты. В [watch-jobs](../automation/watch-jobs.md#select-by-remaining-lifetime) вместе с `--matches` можно указать `--min-valid-seconds 60`, в том числе для непрерывного вывода. Для 2–50 личных заданий повторите `--job ID` с [`--batch-matches`](../automation/watch-jobs.md#follow-several-private-searches). Обновляйте каждый список отдельно по ID задания. В выводе есть личные адреса.

В [`wait-profile`](../vpn/vpn-subscription.md#watch-one-refresh-after-a-core-or-profile-change) передайте ревизию подписки и прежнее значение счётчика. Поле `full` показывает новую полную запись. Ни 304, ни успешная отправка не подтверждают импорт файла на телефоне.

Чтобы [продолжить ожидание свежих результатов](../automation/watch-jobs.md#continue-an-interrupted-wait-for-matches), укажите `--match-checkpoint FILE` вместе с `--until-matches`. После прерывания замените его на `--resume-matches FILE`. Сохраните ключ, фильтры и лимиты. Клиент заново запросит результаты в пределах исходного срока.

Во время частного поиска укажите [`watch-jobs --matches --sort latency --max-latency-ms 150`](../automation/watch-jobs.md#select-by-measured-latency). Те же параметры доступны в [API](../automation/api.md#poll-the-results-of-a-private-job). Меняется выдача, задание продолжает работать с исходной целью.

Для своих подписанных запросов добавьте `--diagnostics` при записи. Затем вызовите [`owner-har --review-failures first.har second.har`](../proxies/owner-fetch.md#review-http-failures-offline) без сети, чтобы отличить отказ прокси от ответа сервиса и определить самый поздний срок ожидания.


Для отбора измерений с проверенным сертификатом сервиса используйте [ProxyBroker --verify-ssl](../automation/proxybroker.md#require-verified-service-certificates). Старые записи без такого подтверждения нужно перепроверить. При потере ответа Webshare [сверьте заявку из истории в Desktop](../proxies/provider-replacement.md#recover-a-standalone-request-in-desktop), чтобы не отправлять её повторно.

При потере ответа Webshare [сверьте уже созданную заявку](../proxies/provider-replacement.md#recover-a-lost-queue-reply) со свежим списком. Не отправляйте запрос замены повторно. В [отчёте HAR](../proxies/owner-fetch.md#record-one-private-har) заголовки ответа, весь объём передачи и тело учитываются отдельно.

[Открывайте карточку результата по ID](../automation/api.md#open-a-result-card-while-a-list-is-loading) с правом `read.results.detail`. В [ProxyBroker](../automation/proxybroker.md#match-any-verified-protocol-in-an-existing-script) ключ `--verified-types` с `find` или `grab` отбирает строки по проверенным протоколам.

Для сравнения двух согласованных портов [откройте тестовый ответ на подписанный запрос в Chrome DevTools](../proxies/owner-fetch.md#inspect-a-signed-text-response-in-chrome-devtools). Для записи требуются совпадающий хеш и отдельное согласие.

Для [серверного скрипта ProxyBroker](../automation/proxybroker.md#require-response-codes-and-stop-on-errors) перед запуском укажите такие же пороги на личном порту. Видны только коды незашифрованного HTTP. Отклонённый запрос повторно не отправляется.

Для [локальных серверов Firecrawl и Crawl4AI](../automation/change-monitor.md#run-the-self-hosted-http-servers-with-compose) проверьте список образов и добавьте `--compose-server` к согласованной проверке страницы через Desktop. Workbench получает страницу через один личный порт и передаёт серверу проверенный HTML. Для changedetection.io [подготовьте файл прокси](../automation/change-monitor.md#native-changedetectionio).

Для старого скрипта Python [сохраните формат вывода ProxyBroker 0.3.2](../automation/proxybroker.md#keep-proxybroker-032-output) флагом `--legacy-output`. Адаптер читает разрешённые результаты личной коллекции.

Для личного задания [watch-jobs --matches --wait-s 12](../automation/watch-jobs.md#see-partial-results-of-one-private-search) может ждать изменения выдачи. Для журнала запросов к собственной тестовой странице используйте [owner-har](../proxies/owner-fetch.md#keep-and-repeat-several-verified-checks-in-one-har) с отдельным согласием на каждый запрос. Чтобы [дождаться первых двух подходящих адресов](../automation/watch-jobs.md#stop-after-the-first-n-current-matches), добавьте `--until-matches 2 --min-valid-seconds 120` к команде `watch-jobs --matches` для одного задания. Используйте частный вывод только при коде 0. Код 4 означает недобор по окончании задания. Само задание и позиция чтения измерений не меняются.

Чтобы видеть адреса ещё до завершения личного поиска, запустите [watch-jobs --job ID --matches](../automation/watch-jobs.md#see-partial-results-of-one-private-search) в закрытом терминале. Файл продолжения хранит только позиции. Не записывайте выведенные адреса в общие журналы.

При [опросе личного задания](../automation/api.md#poll-the-results-of-a-private-job) с `matches=true` отправьте последнюю метку `ETag` без изменений в `If-None-Match`. При `304` используйте прежнюю выборку с исходной отметкой времени. Сверяйте срок действия каждого результата.

На своей тестовой странице [проверьте диагностический User-Agent](../proxies/owner-fetch.md#check-the-headers-on-your-test-service). Для [отбора по подтверждённым протоколам](../automation/proxybroker.md#match-any-verified-protocol-in-an-existing-script) в локальном скрипте используйте `proxybroker run --verified-types`.

После [сбоя записи во время подписанного запроса](../proxies/owner-fetch.md#recover-from-a-storage-error) пауза может сохраниться при перезапуске. Соблюдайте `Retry-After`. Если срок потерян, уточните его у владельца сервиса до продолжения.

При переносе скрипта ProxyBroker [сохраните общие параметры перед find или grab](../automation/proxybroker.md#keep-a-shared-command-prefix). Используйте локальные файлы и разрешённые результаты.

Для наблюдения за страницей можно [сохранить один порт в двух доверенных сетях](../automation/change-monitor.md#keep-one-port-across-two-trusted-networks). Меняйте сеть между командами и передавайте новый идентификатор доступа с прежней папкой состояния.

В Linux можно [ограничить число проверок своей страницы](../automation/change-monitor.md#run-a-bounded-series) и сохранить версии текста в changedetection.io. Для тестового сервиса [сравните разрешённые поля JSON из двух HAR](../proxies/owner-fetch.md#compare-verified-json-fields) без сети. Нужны одна и та же подписанная страница, группа и настройки.

При [одновременном сборе и проверке](../automation/api.md#start-a-run) лимит очереди действует сразу для всех источников. В разных доверенных сетях можно [сохранить один порт для браузера](../automation/mcp-status.md#keep-one-browser-port-across-trusted-networks). Используйте идентификатор активного доступа. [Инструкция для Windows](../automation/mcp-windows.md) охватывает Playwright MCP и Browser Use.

Перед запуском `proxybroker serve` для согласованного личного порта можно [задать размер очереди TCP и режим подключения HTTP](../automation/proxybroker.md#choose-the-tcp-queue-and-http-request-mode).

После закрытия прежнего соединения [подключите сохранённый SSH-профиль снова](../gateway/ssh-port.md#reconnect-after-a-dropped-ssh-connection). Если прервалась серия проверок личных узлов TLS, подтвердите продолжение оставшихся строк в Desktop. При отказе сервиса серия прекращается. Для локального разбора ошибок в разрешённой сессии используйте [сохранённые квитанции](../proxies/owner-fetch.md#review-a-session-offline).

В ProxyBroker можно [прочитать прежние поля очереди](../automation/proxybroker.md#read-a-legacy-queue-report) и [подключить старый скрипт к личному порту](../automation/proxybroker.md#serve-an-existing-personal-port) из процесса Desktop, которому принадлежит порт.

Можно [передавать результаты нескольким читателям](../automation/proxybroker.md#stream-a-collection-to-several-consumers) или [получить итог последней доставки](../proxies/owner-fetch.md#look-up-the-latest-delivery-in-a-private-session) через закрытый файл сеанса.

[Сравните сохранённые ответы DNS](../vpn/target-health.md#compare-saved-dns-answers) со своим эталоном или [проверьте установленный Playwright MCP](../automation/mcp-status.md#run-the-export-through-installed-playwright-mcp) на одной разрешённой странице. Через Python-интерфейс владельца можно [проверить обновление клиента для фиксированной подписки](../vpn/vpn-subscription.md#verify-a-core-upgrade-on-the-same-https-link).

Перед согласованием маршрута [сопоставьте сохранённые данные о доверии](../vpn/vpn-policy.md#screen-a-batch-of-saved-measurements). Отчёт не выдаёт доступ. Для своего тестового сайта можно [записать согласованный диагностический ответ в HAR](../proxies/owner-fetch.md#record-a-verified-test-response).

[Проверьте настройки Playwright MCP в Chrome](../automation/mcp-status.md#test-the-playwright-mcp-export-in-local-chrome) перед передачей локальному клиенту. Можно [передать ProxyBroker несколько списков](../automation/proxybroker.md#select-from-several-local-provider-lists) или [посмотреть предложения по замене](../proxies/provider-replacement.md#prepare-a-batch-of-proposals) без изменений в аккаунте.

Для своих страниц можно [сравнить два маршрута](../proxies/owner-fetch.md#compare-two-approved-groups) или [подготовить до пяти наблюдений на паузе](../automation/change-monitor.md#prepare-paused-watches). Перед включением расписания сверьте маршруты, лимиты и интервал.

При [поиске через MCP](../automation/mcp-status.md#let-an-agent-check-its-own-collection) заранее выберите личную коллекцию, профиль, разрешённые страны и лимиты. Для [Crawlee](../automation/crawlee.md#verify-live-desktop-accounting-on-loopback) назначьте категории своим портам и проверьте лимиты устройств.

[Установите пакеты Crawlee для Python и JavaScript](../automation/crawlee.md#install-the-local-packages). Для [выбора бесплатного, собственного или платного подключения](../automation/crawlee.md#use-a-native-crawlee-configuration) подтвердите каждый порт и задайте верхнюю границу платного лимита в байтах. Для наблюдения за своим сайтом доступен [Docker Compose](../automation/change-monitor.md#run-the-converters-with-docker-compose).

[Продолжайте поиск в своей коллекции](../automation/api.md#continue-a-private-search-after-a-short-queue) с остатком исходного лимита. Можно [повторить один разрешённый GET](../proxies/owner-fetch.md#repeat-one-recorded-get), [сравнить несколько страниц одного сайта](../automation/change-monitor.md#check-several-pages-on-one-host) или [посмотреть статистику локальной выборки ProxyBroker](../automation/proxybroker.md#inspect-a-local-selection).

Чтобы разрешить доверенным клиентам CI [загрузку отсутствующего образа через личный шлюз](../development/oci-cache.md#allow-private-runners-to-fill-the-cache), закрепите хеш, сертификаты клиентов и общий лимит. По умолчанию раздача остаётся автономной.

При повторном [поиске в личной коллекции](../proxies/quick-find.md#поиск-через-локальный-api) используйте тот же запрос и ключ. Для проверки своей страницы [выберите подтверждённый порт Desktop](../automation/change-monitor.md#select-the-approved-port-through-desktop) или [уровень Crawlee до начала сеанса](../automation/crawlee.md#choose-an-approved-tier-before-a-session).

Для [получения прогресса](../automation/api.md#read-progress-and-decide-what-to-do-next) добавьте `?progress=true`. MCP может [сохранить заданное число адресов](../automation/mcp-status.md#export-an-exact-count-without-showing-addresses-to-the-client) из разрешённой личной очереди. В LXC [проверьте, какая версия запустилась](../gateway/proxmox.md#как-проверить-результат-обновления).

[Установите четыре узла для собственной копии n8n](../automation/n8n.md#install-the-community-nodes) через npm или из локального архива. [Узел Private Find в n8n](../automation/n8n.md#find-approved-endpoints-by-country) учитывает разную точность часов приложения и API. Просроченные результаты по-прежнему отклоняются.

[Посмотрите страну выхода на момент проверки](../automation/api.md#recorded-exit-geography). Доступны [совместное чтение очередей поиска](../automation/api.md#continue-a-private-search-after-a-short-queue) и [отдельные правила для каждого HTTPS-сервиса в задании MCP](../automation/mcp-status.md#require-the-owners-local-robotstxt-rules).

[Подготовьте следующую очередь](../automation/api.md#continue-a-private-search-after-a-short-queue) с помощью `advance_from`. При подписанном GET [временная метка в квитанции](../proxies/owner-fetch.md#match-an-exit-to-a-receipt) позволяет сопоставить адреса, о которых сообщил ваш сервис.

[Запросите счётчики нескольких заданий](../automation/api.md#poll-several-jobs-in-one-snapshot) одним обращением. В ProxyBroker для личной коллекции используйте `--strict`, чтобы [потребовать подтверждение всех выбранных протоколов](../automation/proxybroker.md#require-verified-protocols).

[Передайте работающий личный порт старому скрипту](../automation/proxybroker.md#serve-an-existing-personal-port) или [повторно используйте сеанс Crawlee](../automation/crawlee.md#reuse-one-desktop-session). Перед сборкой проверьте [манифест OCI](../development/oci-cache.md#check-one-approved-manifest-from-the-runner). В [Home Assistant](../automation/home-assistant.ru.md#проверка-установки) ошибки настройки показаны отдельно от сбоев API.

[Ограничьте результаты ProxyBroker](../automation/proxybroker.md#filter-by-an-existing-address-list) своим списком, [сравните два согласованных GET](../proxies/owner-fetch.md#record-and-compare-with-the-local-client) или [сверьте страницу с последней удачной проверкой](../automation/change-monitor.md#compare-with-the-last-successful-check). MCP учитывает [локальные правила robots.txt](../automation/mcp-status.md#require-the-owners-local-robotstxt-rules) при продолжении. На Mac [curl_get](../gateway/app-routes.md#запуск-системного-curl-на-mac) связывает один запрос с проверенным клиентом.

В [ProxyBroker](../automation/proxybroker.md#read-a-private-collection-directly) используйте `--max-latency-ms` и `--sort latency` для отбора свежих замеров. Для одной своей страницы [Crawlee может получить одобренный порт](../automation/crawlee.md#read-the-approved-port-from-desktop). [Конвертер Firecrawl](../automation/change-monitor.md#firecrawl) обрабатывает содержимое без сети после согласованного запроса.

Через [proxybroker scopes](../automation/proxybroker.md#read-a-private-collection-directly) выберите коллекцию и профиль. Укажите их ревизии для чтения свежих результатов без промежуточного JSON. После изменения ревизии повторите выбор.

Скрипт может [сообщить о неполном ответе](../proxies/owner-fetch.md#report-an-incomplete-response) в API подписанного GET. Разрешите обратную связь при запуске, запросите квитанцию и верните её в течение двух минут. Это приостановит запросы к сервису минимум на пять минут без повторного GET.

Для подписанного GET к своему сервису [выберите именованный набор параметров](../proxies/owner-fetch.md#named-request-presets). Сравнивайте HAR одной страницы с одинаковыми настройками запроса. Для [переноса скрипта ProxyBroker](../automation/proxybroker.md#run-an-existing-script) выберите доверенный локальный скрипт и свежую выгрузку своих результатов. Скрипт запускается с обычными правами Python.

Пауза [подписанного GET](../proxies/owner-fetch.md#read-the-response) сохраняется после перезапуска Desktop. Соблюдайте срок Retry-After для всех страниц этого сервиса. При [чтении результатов](../automation/api.md#page-through-a-filtered-result-list) сохраняйте фильтры, чтобы повторно использовать индекс.

[Поиск в личной коллекции](../proxies/quick-find.md) использует имеющийся индекс адресов и пропускает посторонние записи при обновлении выдачи. Если провайдер ограничил частоту запросов, проверьте срок ожидания. Когда счётчик работающего устройства нельзя прочитать, приложение отмечает его как недоступный.

Чтобы прочитать свежие результаты без новой проверки, используйте [запрос к сохранённым данным](../automation/api.md#read-saved-private-matches) или добавьте `--cached-only` к `quick-find`. Параметр `--min-valid-seconds 120` оставит результаты со сроком действия больше двух минут. Недобор адресов не запускает повторную проверку.

При повторном запросе той же выборки передайте прежний `ETag` в `If-None-Match`. При ответе 304 сохраните данные первого ответа. Для своего сервиса можно [разрешить повторное подключение к локальному шлюзу](../proxies/owner-fetch.md#optional-connection-retries) до отправки запроса.

При [чтении результатов по страницам](../automation/api.md#page-through-a-filtered-result-list) сохраняйте фильтры между запросами. Для своего сервиса можно [получить обезличенный HAR](../proxies/owner-fetch.md#record-one-private-har) с отдельным согласием при запуске и в самом запросе.

Для [поиска по сохранённым измерениям](../proxies/quick-find.md#получить-только-готовые-результаты) можно указать нужное число результатов без новых сетевых запросов. Если задание прервалось с исчерпанным лимитом, [возобновите то же задание](../automation/run-stream-recovery.md#поведение-после-возобновления), чтобы завершить обработку очереди без увеличения лимита.

Чтобы несколько процессов одного агента расходовали [общий лимит MCP](../automation/mcp-status.md#share-one-agent-budget-across-restarts), создайте файл один раз через `--init-budget` и передавайте тот же путь в `--budget-file`. Перезапуск не восстанавливает запас байтов.

Для проверки остатка без запуска сервера используйте `proxy-workbench mcp-status --budget-status FILE` с абсолютным путём к файлу.

Для фиксированного задания MCP добавьте `--run-robots` к `--allow-run` и [сохраните локальные правила](../automation/mcp-status.md#require-the-owners-local-robotstxt-rules) своего сервиса. При возобновлении программа перечитает их. Действия стороннего браузера остаются вне этого режима.

Чтобы [отменить согласованное задание MCP](../automation/mcp-status.md#cancel-the-approved-run), запустите сервер с `--allow-run` и `--allow-cancel`. Клиент вызывает `cancel_run()` без номера задания. У того же ключа должны быть права чтения и управления заданием.

Для [наблюдения за своей страницей с Crawl4AI](../automation/change-monitor.md#crawl4ai) подтвердите хост и метку владельца. Личный шлюз загрузит страницу, а локальный контейнер обработает проверенный ответ без доступа к сети.

Если доступ ограничен конкретными пулами, [список заданий](../automation/api.md#list-jobs-for-a-status-dashboard), карточки, поток результатов и управление заданиями учитывают одни и те же ограничения. Для локального отбора можно сузить текущий список по [сохранённому отчёту JSON или странице](../automation/proxybroker.md#reuse-a-saved-json-report).

Для [локальной сверки загрузки](../development/stage-inputs.md#check-progress-offline) повторите подтверждённую команду `stage-inputs` с `--status`. Для прогноза по нескольким заданиям используйте [`watch-jobs --eta`](../automation/watch-jobs.md#follow-run-forecasts). Если проверка остановилась, сначала [посмотрите состояние каждого сервиса](../automation/api.md#inspect-a-private-interruption).

При `matches=true` у одного задания или группы укажите `stable_only=true`, чтобы [оставить стабильные результаты](../automation/watch-jobs.md#select-stable-addresses-from-saved-checks). В `watch-jobs` используйте `--stable-only`. История может устареть раньше измерения. Обновите ответ к `history_until`, даже если список пуст.

Для своего доверенного серверного скрипта укажите [`--script` и аргументы](../automation/proxybroker.md#launch-a-server-script-from-the-cli) при предварительной сверке и при подтверждённом запуске `serve`. Проверьте импортируемый код отдельно. Скрипт выполняется с вашими правами и доступом к открытому хранилищу.

В доверенном скрипте `proxybroker run` [добавьте готовые группы параметров](../automation/proxybroker.md#reuse-argument-groups-in-your-own-parser) в свои команды `argparse`. Можно отфильтровать сохранённые записи и записать отчёт в новый файл. Разбор настроек `serve` не запускает порт.

Чтобы [сверить один свой аккаунт с локальными списками](../automation/proxybroker.md#check-and-pin-local-filters), используйте `proxybroker preflight --check-files`. Передайте полученную сумму в `serve --confirm-preflight`. При обнаружении изменений файла порт остановится.

Для [личного порта с проверкой POST](../automation/proxybroker.md#require-a-personal-post-check) сначала выполните проверенный GET в «Моих прокси». Только на собственном безопасном тестовом URL просмотрите `proxybroker post-check` и отдельно подтвердите один пустой POST. Даже пустой POST может изменить данные на сервере. `serve --post` использует сохранённый результат без повтора.

После проверки своего сервиса в разделе «Мои прокси» используйте [`proxybroker --verify-ssl serve`](../automation/proxybroker.md#require-a-verified-https-check-before-serving). Для выбранной записи файлового хранилища нужен последний GET с ответом 200, подтверждённым сертификатом и именем сервера. Повторного запроса при запуске порта нет.

В своём локальном скрипте можно [открыть `ProxyPool` через `async with`](../automation/proxybroker.md#use-the-first-result-before-the-queue-is-complete) и получить первую подходящую запись, пока остальная выборка ещё готовится. Оставьте задачу чтения и всех потребителей внутри блока и дождитесь завершения, чтобы не пропустить позднюю ошибку.

Чтобы [сверить параметры ProxyBroker](../automation/proxybroker.md#check-a-serve-command-before-migration) без запуска порта, выполните `proxybroker preflight -- proxybroker serve --types HTTP --port 8181`. Устраните несовместимости до запуска.

Для [ранее выполненного HTTPS POST](../automation/proxybroker.md#read-a-verified-https-post) в личном профиле используйте `proxybroker --verify-ssl find --post`. Метод и проверка сертификата должны совпадать с сохранённым измерением. Команда не отправляет запросов.

[`proxybroker find --post`](../automation/proxybroker.md#filter-by-a-saved-post) применяйте только к личной коллекции с сохранённой проверкой HTTP POST из своего профиля Python. Адаптер читает результаты локально, не отправляет запрос и не принимает тело или реквизиты.

Для большой личной коллекции передайте [пересекающиеся фильтры по странам и протоколам](../proxies/quick-find.md#пересекающиеся-фильтры-по-протоколам-и-странам) одним пакетом. При чтении сохранённых проверок общая группа и группы HTTP или SOCKS5 могут использовать один проход. У каждой группы сохраняется свой лимит.

Для нескольких фильтров одной личной коллекции используйте [`quick-find --cached-batch`](../proxies/quick-find.md#сравнить-несколько-фильтров-из-файла). При одинаковых условиях отбора и сортировки группы используют общий список в пределах одного снимка. У каждой остаются свои `max_items`, `want`, пороги и `stable_only`.

Для длинной истории используйте прежний [фильтр стабильности](../proxies/quick-find.md#выбрать-только-стабильные-адреса). CLI и API могут прекратить чтение прошлых вердиктов после определяющего отказа. Проверка совпадающих времён, прав и лимитов истории сохраняется.

Чтобы [отобрать стабильные адреса](../proxies/quick-find.md#выбрать-только-стабильные-адреса), добавьте `--stable-only` к `quick-find --cached-only` или `--cached-batch`. В API передайте `stable_only=true` или включите отбор в отдельных группах. При неполной истории список может оказаться короче.

Если подготовлено [несколько TXT](../automation/run-stream-recovery.md#несколько-подготовленных-txt), продолжайте исходную загрузку или задание. Перед пропуском готового файла служба повторно проверяет доступ и всё содержимое. Большие завершённые файлы сверяются блоками по 256 КиБ, в том числе со старыми контрольными точками. Для разбора остальных нужна полная проверенная копия.

Если [подготовленные TXT пересекаются](../automation/run-stream-recovery.md#если-списки-пересекаются), продолжайте исходное задание. Служба сохраняет в памяти только разные адреса из записанных партий. Если прервалась сама транзакция базы, перед продолжением проверьте остаток лимита байтов.

Для подготовленных TXT [предусмотрите повторное чтение](../development/stage-inputs.md#allow-for-a-rolled-back-batch) с `--retry-parts 1` до создания задания. Если работа прервалась, команда `stage-inputs --collection ID --run-budget JOB` покажет остаток и возможный дефицит. Утверждённый лимит сохраняется.

В [API повторных сбоев](../automation/api.md#trace-recurring-private-https-failures) укажите `digest=true&recurrence=true` для одного или нескольких личных заданий, до 20 за запрос. В `watch-jobs` добавьте `--recurrence` к `--snapshot-digest` или `--digest`.

После сбоя своего сервиса [проверьте возможность повтора через локальный API](../proxies/outage-retry.md#retry-from-the-local-api). Запрос `outage-retry-plan` показывает конкретные позиции и остаток лимитов. Подтвердите повтор через `outage-retry` и сохраните ключ идемпотентности на случай потери ответа.

Если проверка приостановлена с `E_DATA_WRITE`, перед продолжением сверьте [сохранённые результаты и остаток лимита](../proxies/outage-retry.md#confirm-once-and-follow-the-result). Уже отправленные запросы остаются в расходе.

В «Моих прокси» после остановки ручной проверки во время запроса DNS можно [продолжить незавершённые позиции](../development/personal-check-performance.md#continue-while-an-earlier-dns-lookup-is-still-running), когда истечёт пауза сервиса. Запоздалый ответ DNS не изменит результаты и не откроет соединение.

При повторных отказах выберите «Разобрать очередь HTTPS» у личного задания или выполните `service-evidence --digest --job-id JOB_ID --data ./data`. [Сохранённые прямые проверки](../vpn/target-health.md#compare-saved-direct-results-for-the-same-failure) показывают, как тогда отвечал тот же сервис. Новых запросов при просмотре нет.

Для [личной проверки с точным лимитом запросов](../proxies/outage-retry.md#confirm-once-and-follow-the-result) смотрите `passed` и `progress.unfinished` вместе с состоянием задания. Очередь может завершиться на последнем разрешённом запросе и не дать ни одного пригодного адреса.

В [`stage-inputs`](../automation/api.md#stage-files-from-the-terminal) перечислите файлы по порядку, повторяя `--input ФАЙЛ`. Сверьте локальный предпросмотр и добавьте `--confirm SHA256 --resume ФАЙЛ`. После обрыва повторите ту же команду с тем же файлом состояния. Полученные ID передайте при отдельном запуске проверки.

Чтобы [сопоставить ход заданий](../automation/run-stream-recovery.md#проверка-прогресса-в-desktop), откройте «Пулы и расписания → Задания и их прогресс». Отметьте «Сравнить» у 2–8 запусков на одной странице и нажмите «Сравнить прогнозы». Для обновления нажмите ещё раз. В «Прогрессе» одного запуска видны позиция в TXT и нехватка байтов.

Время до конца чтения TXT показывает [`eta.staged.eta_read_s`](../automation/api.md#estimate-remaining-work). Перед продолжением посмотрите `budget_shortfall_bytes`. Обработка списка и проверка адресов могут идти одновременно.

При [частичном обновлении результатов API](../development/api-results-performance.md#when-only-some-measurements-change) публикуйте полный набор. Неизменившиеся части могут загрузиться быстрее. Если проверка дополнительного файла не прошла, восстановите его оригинал и повторите чтение.

Чтобы [получить сводки HTTPS из терминала](../automation/watch-jobs.md#read-saved-private-https-digests), выполните `watch-jobs --job ID --snapshot-digest`. Повторите `--job` для каждого из 20 заданий. Для наблюдения укажите `--digest`, для остановки нажмите Ctrl+C.

Для одного сервиса в прерванном личном задании [запросите исходные позиции](../automation/api.md#read-interrupted-paths-for-one-service) через `GET /v1/jobs/{id}?digest=true&path_service=2`. Чтобы [получить весь список](../automation/watch-jobs.md#read-interrupted-paths-for-one-service), выполните `watch-jobs --job ID --snapshot-paths 2`. Сервисы пронумерованы с единицы.

После смены рейтинга продолжайте использовать [прежний запрос к API](../development/api-results-performance.md#different-measurements-on-each-row). Выдача для записей с разными временем и задержкой сохраняет прежние поля и правила свежести.

При [обновлении всего рейтинга](../development/api-results-performance.md#when-every-address-changes) API повторно использует одинаковые поля измерений внутри нового файла. Продолжайте публиковать полные списки, параметры запросов остались прежними.

При [повторном опросе очередей HTTPS](../development/api-results-performance.md#polling-private-https-digests) сохраняйте набор идентификаторов и ключ. API повторно использует часть измерений и при каждом запросе сверяет доступ и сроки. В небольших очередях API также использует уже прочитанные записи при пересчёте. Сравнение всех очередей по-прежнему требует времени.

Чтобы [разобрать до 20 личных очередей HTTPS](../automation/api.md#explain-saved-private-https-checks) одним запросом, используйте `GET /v1/jobs/progress?ids=ID1,ID2&digest=true`. Ключу нужны права чтения заданий и подробных результатов. У строк с кодом 404 диагностика недоступна.

Для нескольких приостановленных заданий запустите [`watch-jobs --snapshot-recovery`](../automation/watch-jobs.md#inspect-recovery-for-several-jobs) с отдельным `--job` на каждый ID. Для наблюдения используйте `--recovery`. Общая пауза может длиться дольше видимого срока. Обе команды только читают данные.

В [прогрессе заданий](../automation/api.md#poll-several-jobs-in-one-snapshot) или [`watch-jobs`](../automation/watch-jobs.md) поле `staged.bytes_remaining` показывает, сколько байтов TXT осталось прочитать. `candidates_remaining` считает оставшиеся строки с учётом удаления дублей внутри каждого файла. Для старых списков поле может отсутствовать. Число завершённых проверок смотрите в очереди.

При продолжении [проверки подготовленных TXT](../automation/api.md#check-a-large-local-list) с `check_as_collected` приложение снова сверяет файл и пропускает сохранённое начало. Бюджет на эти байты второй раз не расходуется. При [чтении стабильных результатов по страницам](../development/api-results-performance.md) оставляйте фильтры прежними. В Python [подтвердите обработку результата](../automation/watch-jobs.md#acknowledge-processed-updates-in-python), вернув `True` из асинхронного обработчика после сохранения. Если процесс остановится до записи подтверждения, результат может прийти повторно.

</details>

<a id="export"></a>

## Выгрузить результаты

В «Результатах» задайте фильтры и посмотрите итоговое количество. Для списка адресов по одному на строку выберите TXT, для таблицы — CSV, для передачи другой программе — JSON. Файл фиксирует состояние на момент выгрузки. Перед повторным использованием проверьте свежесть данных. Не публикуйте личные списки, пароли и отчёты диагностики.

Для повторной выгрузки без сетевых запросов укажите ту же папку данных.

```sh
proxy-workbench export --data ./my-run --top 20 --sort quality
```

Кнопка **В антидетект-браузер** [готовит прокси для AdsPower, Dolphin{anty}, Octo Browser и других](../gateway/antidetect.ru.md): файлом или через API браузера. В CLI для этого есть команда `antidetect`.

Найденные прокси можно сохранить файлом для 3proxy, Squid, nginx, Glider, Xray, ProxyChains, Surge, Quantumult X, Playwright, Prometheus, ZeroOmega, curl, Telegram или Markdown. Выберите программу в списке **Для другой программы** рядом с кнопками **TXT**, **CSV** и **JSON**, и окно покажет, какие прокси вошли в файл и почему не вошли остальные. Тот же файл даёт команда `proxy-workbench get --format squid`. [Файл для своей программы](../proxies/export-formats.ru.md), а ещё [таблица по расписанию и команда после выгрузки](../proxies/scheduled-export.ru.md).

<details markdown="1">
<summary>Другие форматы и передача настроек</summary>

Для выгрузки локальных портов можно [задать порядок столбцов по заголовку CSV](../gateway/group-csv.md#настройка-по-заголовку-csv-из-клиента). Для экспорта [передайте пул на Android](../proxies/personal-nodes.md#export-a-checked-mix-of-files-and-subscriptions-in-desktop) после проверки до восьми своих HTTPS-сервисов. Каждый выбранный узел должен повторно пройти все цели. В сохранённой [серии HAR](../proxies/owner-fetch.md#replay-one-entry-from-a-series) можно воспроизвести один ответ без сети. Команда [`region-presets prepare`](../proxies/region-presets.md#prepare-a-country-for-checks-assets-and-dns-lab) сверяет параметры региона и DNS перед заменой зеркал.

Есть [автономный повтор проверенного обмена HAR](../proxies/owner-fetch.md#replay-one-exchange-offline) с записью в новый файл. В истории парных проверок можно [выбрать доступы с двумя подтверждениями IPv6](../proxies/personal-history.md#download-rows-confirmed-in-the-last-two-runs). Нужны сопоставимые результаты текущего сеанса. Для одного сайта можно [выгрузить адреса с двумя успешными проверками по IPv4 и IPv6](../proxies/personal-history.md#download-proxies-that-reached-the-same-site-twice-over-both-families). В Desktop [скачайте проверенный ответ HAR](../proxies/owner-fetch.md#replay-and-download-in-desktop) в закрытую папку. Перед выдачей комплектов можно [сверить отдельную версию клиента у каждого получателя](../phone/device-bundle.md#check-different-upgrades-of-the-same-client). Из зашифрованного файла [выгрузите две парные проверки через CLI или Python](../proxies/personal-history.md#export-two-dual-family-runs-from-the-cli-or-python). Для [сверки сохранённого решения о доверии](../vpn/vpn-policy.md#save-and-verify-a-batch-decision) нужны исходные данные и отдельно полученная контрольная сумма эталона.

Добавьте [проверенные записи MTProto на страницу SOCKS5](../gateway/telegram-profile.md#add-mtproto-to-the-desktop-page). В загруженном HTML есть открытые пароли. При [переиздании комплектов](../phone/device-bundle.md#reissue-different-selections-after-an-update) подтверждайте новые пропуски отдельно для каждого получателя.

В Desktop можно [выгрузить пул Android из файлов и подписок](../proxies/personal-nodes.md#export-a-checked-mix-of-files-and-subscriptions-in-desktop). По умолчанию включён флажок **Зашифровать пул для Android (pool.pwb)**; открытый `pool.txt` доступен после его явного отключения. Храните файл в закрытой папке. Для [разных наборов по клиентам](../phone/device-bundle.md#keep-a-different-selection-for-each-client) используйте `device-bundle --require-client-matrix --per-client-subsets` и подтвердите каждый пропуск отдельно.

Для страницы приглашения можно подключить [подписанные инструкции по установке](../phone/device-invite.md#signed-install-guides). В версии 3.2.0 они проверяются заново перед печатью или сохранением PDF. С телефона можно [проверить порты по IPv4](../vpn/vpn-share-tls.md#проверка-нескольких-портов-с-телефона) до трёх раз по одной ссылке. При выдаче ссылок [подтверждайте пропуск каждой несовместимой строки `socks5h`](../phone/device-bundle.md#approve-individual-uri-omissions) отдельно. Оставшиеся записи должны пройти проверку всеми выбранными клиентами. Для Android можно [собрать один пул из проверенных записей Trojan в файлах и подписках](../proxies/personal-nodes.md#export-a-checked-mix-of-files-and-subscriptions-from-the-cli). В CLI для `pool.pwb` нужен `--encrypt-android-pool`; без него сохраняется открытый `pool.txt`. Храните файл в закрытой папке; он содержит пароли без ограничений по адресам назначения.

В «Источниках» откройте «Мои прокси», отметьте проверенные личные SOCKS5 и выберите [QR для Telegram](../gateway/telegram-profile.md#desktop). HTML содержит логины и пароли в открытом виде. Храните его в закрытой папке. При [обновлении региональных настроек](../proxies/region-presets.md#update-several-countries-together) повторите `--country` для каждой нужной страны.

[Выгрузите требования активных подписок](../vpn/vpn-subscription.md#compare-core-versions-for-all-active-subscriptions-offline) и сверьте версии клиентов без сети командой `vpn-compat`. Для Telegram можно [собрать проверенные ссылки SOCKS5 и MTProto](../gateway/telegram-profile.md#combine-checked-socks5-and-mtproto) на одной приватной странице. QR-коды содержат реквизиты.

[Переиздайте несколько комплектов](../phone/device-bundle.md#reissue-several-bundles-together) в новую папку за одно подтверждение. В «Результатах» можно [сравнить проверенные поля JSON](../proxies/owner-fetch.md#compare-verified-json-fields-in-desktop) в двух локальных HAR без повторения запросов.

Перед передачей [проверьте комплекты](../phone/device-bundle.md#verify-the-files-before-handoff) без сети с `--verify-files` и исходными хешами манифестов. Для отбора адресов из текущих результатов подходит [старый текстовый отчёт ProxyBroker](../automation/proxybroker.md#reuse-a-saved-text-report).

В разделе «Результаты → Журналы owner-har» [просмотрите сохранённую серию или сравните две](../proxies/owner-fetch.md#review-saved-journals-in-desktop). После назначения локального DNS [откройте квитанцию отправки](../vpn/vpn-subscription.md#reopen-a-dns-delivery-receipt) в том же сеансе сервера.

В [парной проверке IPv6](../proxies/personal-history.md#check-a-site-and-a-separate-ipv6-echo) отберите результаты по сайту, выходу или обоим признакам. Отметьте нужные строки. Выгрузка открытых паролей требует отдельного подтверждения. В [журнал проверенного JSON](../proxies/owner-fetch.md#keep-verified-json-in-desktop) записывайте только тестовые ответы с известной контрольной суммой.

Для [выгрузки выбранных личных узлов](../proxies/personal-nodes.md#export-selected-rows-from-several-files) сохраните те же файлы и их порядок. Выгрузка может содержать реквизиты доступа. Для собственных подписанных запросов можно включить [журнал HAR в Desktop](../proxies/owner-fetch.md#keep-a-diagnostic-journal-in-desktop). Он хранит в памяти до 100 отдельно одобренных измерений. Сохраните их перед выходом.

Для сохранённой [проверки IPv6](../proxies/personal-history.md#export-completed-site-and-echo-matches) задайте `--require exit` для адреса выхода или `--require site` для сайта. По умолчанию нужны оба подтверждения. В [`owner-har`](../proxies/owner-fetch.md#compare-stability-and-speed-offline) можно сравнить доли успеха и медианы времени для двух серий без новых запросов.

Перед проверкой SSH-серверов можно [рассчитать месячную стоимость](../gateway/ssh-port.md#estimate-monthly-vps-costs) по своим тарифам командой `ssh-port estimate --quote ФАЙЛ`. Для автономной выгрузки правил или DNS доступен [подписанный список доменов](../development/asset-catalog.md#select-a-signed-domain-blocklist).

Для сверки [личных ссылок SOCKS5](../gateway/telegram-profile.md#import-your-own-socks5-links) используйте `telegram-profile --socks-links FILE` с сохранёнными проверками. Для [комплекта нескольких клиентов](../phone/device-bundle.md#require-every-client-to-pass-in-offline-ci) параметр `--require-client-matrix` блокирует выдачу при ошибке или пропуске обязательной проверки.


Для [пула Android](../phone/personal-vpn-android.md#export-from-workbench) выберите проверенные строки Trojan, сверьте порядок, подтвердите согласия и повторную проверку. В Desktop по умолчанию включён флажок **Зашифровать пул для Android (pool.pwb)**; открытый `pool.txt` доступен после его явного отключения. В CLI для `pool.pwb` нужен `--encrypt-android-pool`, иначе сохраняется `pool.txt`. Ограничения сайтов из Desktop не переносятся; передайте файл по защищённому каналу и удалите копии после импорта.

На этом компьютере можно [согласовать одну проверенную ревизию DNS для нескольких подписок](../vpn/vpn-subscription.md#approve-one-dns-revision-for-several-local-subscriptions). Для выгрузки частного снимка по расписанию на локальном сервере доступны [Gitea Actions](../automation/export-events.md#schedule-a-private-snapshot-with-local-gitea-actions).

В Linux после проверки подписки выберите [«Открыть в Clash»](../vpn/vpn-share-tls.md#open-a-subscription-on-the-recipient-device). Обновите профиль в клиенте. Отзыв адреса не удаляет сохранённый профиль. Для [обновления регионального DNS в sing-box](../vpn/vpn-subscription.md#deliver-a-measured-regional-dns-revision-to-local-sing-box) нужны повторный замер и согласие.

Если ответ на [отчёт с телефона](../vpn/vpn-share-tls.md#проверка-нескольких-портов-с-телефона) потерялся, нажмите «Отправить отчёт ещё раз» в той же вкладке в течение 12 секунд от начала проверки. Исходный срок на сервере сохраняется. Для каждого неподтверждённого порта Desktop показывает, успел ли сервер принять корректный запрос до получения отчёта.

После [восстановления резервной копии ZeroOmega](../gateway/omega-profile.md#restore-your-previous-route) повторно выберите прежний профиль. После возврата настроек браузер может использовать системный прокси.

Для проверенного личного узла [выгрузите профиль локального порта с паролем](../proxies/personal-nodes.md#export-a-local-port-for-mihomo-or-sing-box) для Mihomo или sing-box. Храните файлы в закрытой папке. Проверьте подключение к выбранному разрешённому сервису.

Откройте **Ротирующий шлюз → Порты групп** и [сохраните локальные HTTP-порты в CSV](../gateway/group-csv.md). Задайте порядок столбцов и разделитель под свой клиент. Файл не содержит паролей.

Перед [обновлением регионального профиля sing-box](../vpn/dns-lab.md#update-a-regional-sing-box-profile) сохраните предыдущую ревизию и хеши. Сверьте новый вариант перед заменой локального файла.

Для [выгрузки в закрытый GitHub по расписанию](../automation/export-events.md#schedule-a-private-github-snapshot) укажите в `export-events github-workflow` список своих разрешённых адресов. Создание задания работает офлайн. Для запуска нужна отдельная установка на доверенном исполнителе закрытого репозитория. Адреса останутся в истории после истечения срока.

Для разовой передачи [сохраните файл Git bundle](../automation/export-events.md#transfer-one-private-snapshot-offline) с выбранными локальными портами групп. Файл не зашифрован. Храните его в закрытой папке и сверяйте срок действия.

В **Результатах** после успешной проверки личного узла можно [скачать профиль раздельного TUN](../proxies/personal-nodes.md#download-from-desktop). Для переноса своих настроек SOCKS5 на телефон [создайте страницу Telegram из зашифрованного файла](../gateway/telegram-profile.md#export-from-the-encrypted-file). Храните оба файла в закрытой папке. В странице и её QR-кодах реквизиты открыты.

[Выгрузите личные прокси для IPv6](../proxies/personal-history.md#export-ipv6-matches-for-your-program) из закрытого зашифрованного хранилища после проверки выхода и адреса назначения. Если вы включили логины и пароли, они попадут в текстовый файл. Для локальных портов можно [продолжить историю Git](../automation/export-events.md#continue-the-same-history) после сверки последнего коммита.

Для работающего личного шлюза откройте **Шлюз → Инструменты разработчика → ZeroOmega** и [скачайте файл настроек](../gateway/omega-profile.md#download-from-desktop). Сначала сохраните прежние настройки расширения. Восстановление из файла заменит их. Для периодических снимков локальных портов можно [создать отдельный частный репозиторий Git](../automation/export-events.md#private-git-repository-of-running-group-ports).

Для активированной ссылки Clash [сверьте установленный Mihomo](../vpn/vpn-subscription.md#check-the-installed-mihomo-core-from-desktop) перед закреплением профиля. Смена выбранных выходов приостановит выдачу до повторной проверки. Версия приложения на телефоне не проверяется.

Добавьте локальный порт в [копию настроек ZeroOmega](../gateway/omega-profile.md#add-a-gateway-to-your-existing-settings). В [профиле TUN для одного адреса](../proxies/personal-nodes.md#export-a-split-tunnel) есть секрет узла. Храните каталог в закрытом месте.

Для [передачи обезличенных отчётов](../automation/export-events.md#publish-reports-to-a-local-git-reader) используйте отдельный локальный репозиторий Git. Для [установки и обновления профиля сообщества](../proxies/profile-gallery.md#local-sync) получите идентификатор одобренного коммита у модератора.

Для [выдачи профиля одному роутеру](../gateway/router-profile.md#serve-one-router-over-https) выберите частный адрес HTTPS и подтвердите IP роутера. Храните ссылку в закрытой папке и обновляйте замеры на компьютере. В Windows проверьте [права на сертификат и ключ](../vpn/vpn-share-tls.md#windows-setup).

[Подготовьте новый комплект](../phone/device-bundle.md#reissue-a-checked-bundle) для совместимых установленных клиентов. Прежние файлы сохранятся.

В Windows с Python 3.13 и новее можно [периодически сохранять снимки работающих портов групп](../automation/export-events.md#periodic-private-snapshots-of-running-ports) в закрытой папке локального диска. После перезапуска порта подтвердите новый сеанс.

Для [серии разрешённых замеров в одном HAR](../proxies/owner-fetch.md#save-several-checks-in-one-har) используйте `owner-har --timeline`. Передайте прежний файл через `--before` и укажите новый путь для результата.

Для [выгрузки одной очереди](../automation/proxybroker.md#save-a-queue-to-a-new-file) укажите источник и параметры `proxybroker find -f txt -o addresses.txt`. Перед [обновлением региональных настроек DNS](../vpn/dns-lab.md#refresh-a-saved-regional-pair) остановите оба клиента и подтвердите новую ревизию.

[Обновляйте файл роутера](../gateway/router-profile.md#follow-my-proxies-without-re-exporting-checks) по истории проверок. По одному сохранённому снимку сервера можно [сверить профили нескольких клиентов](../phone/device-bundle.md#check-several-saved-profiles-with-a-server-snapshot).

В настройках VPN [сохраните выход Podkop](../gateway/router-profile.md#save-a-podkop-outbound-directly-from-vpn-setup). Перед записью профиля с зашифрованным DNS [проверьте его установленным sing-box](../vpn/dns-lab.md#check-the-dns-profile-with-an-installed-sing-box).

Отдельно [подтвердите имена DIRECT для локальной подписки](../vpn/vpn-subscription.md#allow-exact-direct-exceptions-on-a-local-subscription). После активации [проверьте выдачу профиля](../phone/device-invite.md#как-читать-проверку-подключения). Для роутера можно [подготовить один выход Podkop](../gateway/router-profile.md#prepare-a-podkop-outbound-from-the-cli).

В настройках VPN [укажите два личных HTTPS-прокси в нужном порядке](../vpn/vpn-devices.md#use-two-personal-https-proxies-in-order). Профиль Mihomo разрешает только один проверенный домен на порту TCP 443. Храните файл в закрытой папке.

После обновления клиента [сверьте ранее сохранённый комплект](../phone/device-bundle.md#recheck-a-saved-bundle). В macOS и Linux можно [периодически сохранять снимки работающих портов групп](../automation/export-events.md#periodic-private-snapshots-of-running-ports).

В настройках VPN [сохраните ссылки Passwall2 и измерения](../gateway/router-profile.md#save-passwall2-links-directly-from-vpn-setup) для одного и того же набора.

Для роутера OpenWrt [просмотрите ссылки Passwall2](../gateway/router-profile.md#prepare-passwall2-links-from-the-cli) и подтвердите сохранение файла. Для обновления из локальных файлов нужно отдельное согласие.

Для [экспорта из тома Compose](../automation/workspace-plan.md#экспорт-из-тома-compose) штатно остановите API и сохраните том. Принудительное завершение может оставить незаписанные изменения SQLite. Скачанные файлы 3.1.0 можно [сверить по списку](download-warnings.ru.md#локальная-сверка-sha-256).

Для [выдачи образов раннерам](../development/oci-cache.md#serve-private-ci-runners-over-mutual-tls) настройте взаимный TLS и укажите IP и отпечаток сертификата каждого клиента.

Чтобы после сбоя сохранить [сводки выдачи](../automation/export-events.md#collect-summaries-on-disk) без повторов, используйте `export-events --collect`. Сводки не содержат самих адресов. [Постраничное чтение](../automation/proxybroker.md#resume-a-saved-queue) продолжает работу с тем же файлом по курсору.

Команда `export-events --send --allow-remote` позволяет [отправить четыре счётчика выгрузки по HTTPS](../automation/export-events.md#enable-webhook-delivery-explicitly). Укажите адрес доверенного получателя в переменной `PROXY_WORKBENCH_EXPORT_WEBHOOK`. Программа не использует настройки прокси. С одним ключом `--send` разрешена только локальная отправка по HTTP на `127.0.0.1`.

Чтобы сохранить сводки по одной коллекции в [отдельную локальную папку](../automation/export-events.md#archive-reports-for-one-collection), используйте `export-events --archive DIR --collection ID --once`.

В настройках VPN выберите HomeProxy и [сохраните checks.json вместе со ссылками](../gateway/router-profile.md#choose-the-best-measured-nodes) для отбора лучших узлов в CLI. Храните оба файла вместе без правок. Для [обновления с диска](../gateway/router-profile.md#refresh-homeproxy-from-local-files) проверьте исходные данные и отдельно подтвердите целевой файл.

Для [активированной подписки устройства](../vpn/vpn-subscription.md#require-a-compatible-core-on-an-activated-device) можно задать минимальную и установленную версии ядра. При несовместимой или неизвестной версии обновление блокируется, в том числе по условному запросу. Для локальных программ [сохраните только выбранные порты групп](../automation/export-events.md#private-archive-of-local-group-ports) в закрытой папке.

В разделе «Источники → Обновить HTML для Telegram» [сверьте изменения личной страницы](../gateway/telegram-profile.md#refresh-your-page-in-desktop) и нажмите «Скачать HTML для Telegram». Сохраните новую копию в закрытой папке. В файле могут быть реквизиты доступа.

Для [обновления личной страницы Telegram](../gateway/telegram-profile.md#refresh-a-saved-page) укажите `telegram-profile --refresh-page OLD.html` и текущие источники. Проверьте изменения, подтвердите состав и новое имя файла. Старые ссылки действуют до отзыва доступа на сервере.

Используйте [telegram-profile --batch](../gateway/telegram-profile.md#choose-a-saved-address), чтобы получить локальную страницу для 1–32 своих проверенных адресов SOCKS5 без паролей. Храните её в закрытой папке. Истечение срока актуальности не отзывает скопированные ссылки.

Для [выгрузки своих настроек MTProto](../gateway/telegram-profile.md#export-your-own-mtproto-addresses) начните с `telegram-profile --mtproto FILE`. Подтвердите выбранные строки перед сохранением. Секреты в HTML и QR-кодах не зашифрованы. Подключение к Telegram не проверяется.

Если при записи снимка в закрытый GitHub пропал последний ответ, [проверьте итог сверки](../automation/export-events.md#recover-a-lost-github-branch-reply). При `reconciled: true` приложение повторным чтением подтвердило нужный коммит и все пять файлов.

В меню «Результаты → Просмотр сохранённых обменов» [сохраните манифест](../proxies/owner-fetch.md#desktop-manifests) и отдельно запишите его SHA-256. Чтобы открыть серию снова, введите контрольную сумму и выберите манифест вместе со всеми 2–32 файлами HAR в любом порядке. Сверьте состав серии перед подтверждением повтора офлайн.

В «Результатах» выберите [«Повторить всю серию офлайн»](../proxies/owner-fetch.md#replay-a-whole-series-offline). Добавьте по порядку от 2 до 32 своих HAR, проверьте контрольные суммы и подтвердите выбор. Можно сравнить соседние результаты и сохранить проверенный текстовый ответ или JSON. Запросы к сервису не отправляются.

Чтобы [сохранить состав и порядок серии HAR](../proxies/owner-fetch.md#save-and-replay-a-private-manifest), добавьте `--save-manifest scenario.json` к проверенному списку файлов. Храните SHA-256 отдельно. Имена HAR должны остаться прежними. В Windows выберите закрытую папку на фиксированном локальном диске. У папки и каждого файла отключите наследование прав и оставьте доступ только владельцу. Для записи через CLI по-прежнему требуется POSIX.

Для [повтора своей серии HAR без сети](../proxies/owner-fetch.md#replay-a-whole-series-offline) передайте в `owner-har` от 2 до 32 аргументов `--replay-series` в нужном порядке и добавьте `--replay-all --confirm-replay`. Сначала проверяются все файлы. Диагностическая запись воспроизводит отказ без тела ответа.

Откройте «Результаты → Сравнение редиректов по регионам (HAR) → Сравнить два HAR из Workbench». Выберите [две однотипные записи](../proxies/redirect-report.md#compare-two-workbench-hars-in-desktop) и [сравните задержки и отказы](../proxies/redirect-report.md#finding-slowdowns-and-failures). При работе с [резервной копией ZeroOmega](../gateway/omega-profile.md#download-from-desktop) сохраните оригинал. Перед восстановлением изменённой копии проверьте имя нового профиля и порт.

</details>

<a id="faq"></a>

## Частые вопросы

### Насколько безопасны бесплатные серверы и прокси?

Их держат незнакомые люди. Владелец видит, какие сайты вы открываете, а страницы без HTTPS может прочитать и изменить. Сайты и видео смотреть можно, а пароли, банк, работу и документы открывайте без чужого сервера. В таблице [«Насколько это безопасно?»](../start/is-it-safe.ru.md) сравнены бесплатный сервер, бесплатный и платный прокси, свой сервер и способ без сервера. Там же написано, что делать, если пароль уже введён. Эта страница есть и в приложении: **Интернет → Все способы и настройки → Насколько это безопасно?** Посмотреть, к каким именам программа обращалась сама с момента запуска, можно в **Интернет → Все способы и настройки → Куда программа ходила сама** ([подробнее](what-it-asks.ru.md)).

### Как отбирать адреса по странам без внешних запросов?

В настройках базы стран укажите локальный CSV DB-IP Country Lite либо его gzip-файл. В терминале используйте `--geoip-db`. Каждая строка задаёт первый IP, последний IP и код страны. Неизвестная страна не проходит фильтр. Страна адреса подключения может отличаться от страны IP, который видит сайт.

### Можно ли запустить приложение на NAS без графического интерфейса?

Да. Нужен адрес VPN для устройств дома? Возьмите [compose.vpn.yml](../automation/docker.ru.md#vpn-для-дома): пароль, ваш ключ и адрес NAS. Нужны проверенные прокси? Возьмите [compose.yml](../automation/docker.ru.md#проверенные-прокси-для-программ). Задайте разные пароли для API и шлюза, сохраняйте том с данными. Для уже готовой выгрузки достаточно запустить службы `api` и `gateway`. В новом пустом томе до первой проверки и выгрузки адресов нет.

Для сервера Linux, на который вы заходите по SSH, есть [инструкция для сервера без экрана](../vpn/linux-server.ru.md): защита от обрыва не закрывает ваш вход, а `proxy-workbench unblock service` печатает службу systemd.

### Как подключить телевизор, приставку, несколько iPhone или роутер?

Откройте **Интернет → Все способы и настройки → Подключить телефон, телевизор, приставку или роутер** и выберите устройство. Приставке нужны адрес и порт со страницы, и вы разрешаете её одним нажатием. Каждый iPhone получает свой код. Для роутера приложение сохраняет готовый файл с вашим сервером. На роутер с OpenWrt 24.10 или 25.12 можно поставить [свою страницу с одной кнопкой](../start/openwrt-vpn.ru.md): она принимает [ссылку на свой сервер](../start/openwrt-vpn.ru.md#own-server) и даёт [выбрать, какие устройства идут напрямую](../start/openwrt-vpn.ru.md#devices). [Пошагово и что не работает](../phone/other-devices.ru.md)

### Где купить сервер и сделать свой VPN?

Нужен самый маленький сервер с Ubuntu или Debian и своим адресом IPv4, примерно 2–7 долларов или евро в месяц. Откройте **Интернет → Все способы и настройки → Свой безопасный VPN**: там ключ для заказа, поле для адреса и кнопка **Настроить**. [Продавцы, цены, оплата и чем это отличается от бесплатного](../start/buy-own-vpn.ru.md)

### Можно ли пользоваться программой на работе, копировать и менять её?

Да, бесплатно. Программа под лицензией AGPL-3.0-only, приложение для Android под GPL-3.0. **Как это работает → Лицензии** показывает, чьи части есть в вашей копии. [Что разрешает каждая лицензия](licences.ru.md)

### Как скрыть сайты от владельца сервера?

На странице **Интернет** выберите **Все способы и настройки → Защита: обычная, закрытая или двойная**.

- **Закрытая**: трафик идёт через сервер с UDP (бесплатный или свой), а за ним через Cloudflare WARP. Владелец сервера видит только зашифрованный поток до Cloudflare, а не открываемые сайты. Cloudflare видит сайты и адрес сервера, а не ваш адрес. Сначала примите условия Cloudflare на странице WARP: галочка никогда не ставится сама. Когда вы скрываете адрес или выбираете закрытую защиту без ключа, ключ устройства регистрируется через сервер. Если прежний ключ был зарегистрирован напрямую с этого компьютера, приложение предупредит об этом и предложит удалить его и зарегистрировать новый через сервер. Если закрытый путь прерывается, трафик останавливается без автоматического перехода на один сервер. Ограничения: Cloudflare это одна компания, и она видит открываемые сайты, некоторые сайты не пускают адреса WARP или задают больше проверок, провайдер всё равно видит использование VPN, и скорость ниже, чем через один сервер.
- **Двойная**: первый сервер знает вас, но не сайты, а второй знает сайты, но не вас. [Двойная защита и её пределы](../vpn/double-protection.ru.md).

В блоке **Что защищено сейчас** и на странице подключения показано, зашифрован ли путь до сервера и проверяется ли его подлинность, или путь зашифрован без проверки подлинности. Автовыбор предпочитает проверенные серверы, даже если непроверенный отвечает на 300 мс быстрее. Включите **Только с проверкой сервера** в настройках защиты, чтобы пропускать непроверенные серверы (серверов может быть меньше).

В приложении для Android выбор тот же: **Ещё → Защита**.

### Как предложить источник?

Новая установка читает 93 списка из 118, которые программа умеет читать. Ещё 25 выключены, потому что их файлы давно не меняются; [любой из них можно включить](../proxies/proxy-sources.ru.md#почему-часть-списков-выключена). В 18 из включённых при проверке не нашлось своих рабочих прокси, или список читается до минуты. Они читаются последними и не задерживают первые результаты. Если какой-то список перестал обновляться, в **Каталоге источников** видно, сколько дней он не менялся, и такие списки [можно выключить одной кнопкой](../proxies/proxy-sources.ru.md#списки-которые-перестали-обновляться). [В каком порядке проверяются адреса](guide.ru.md#быстрый-поиск-n-прокси-и-нужные-страны).

Откройте **Источники → Предложить источник**. Сначала поищите совпадение в каталоге. Просмотрите счётчики и отправляйте только разрешённую к публикации ссылку. Если источник уже есть, его можно включить для следующего сбора. [Подготовка заявки](../development/source-proposal.md)

Оставьте поле репозитория пустым для GitHub проекта или [выберите репозиторий на GitHub либо Gitea](../development/source-proposal.md#send-a-proposal-to-a-different-repository). При открытии формы сервер получит черновик. Отправьте его сами после проверки.

### Как помочь проекту?

Откройте **О проекте** внизу боковой панели, а в узком окне — в настройках. Можно поставить звезду, рассказать другу, сообщить, что у вас работает, предложить идею, исправить перевод или прислать список. Всё, что вы публикуете на GitHub, видно всем. Ничего в программе от этого не зависит. [Что делает каждая кнопка](about-page.ru.md)

Если что-то не получилось, в проверке подключения и в разделе помощи кнопка **Не получилось? Напишите нам** покажет пустое поле для ваших слов и короткий текст без адресов, сайтов, ключей и имён. Когда задана почта проекта, первой стоит кнопка **Написать на почту**: она копирует текст и открывает черновик `mailto:` в почтовой программе. Также можно скопировать и открыть Telegram (аккаунт GitHub не нужен), скопировать и открыть обсуждения на GitHub или только скопировать на потом. Сама программа ничего не отправляет.

### Какие изменения есть в моей версии?

Откройте страницу **Что нового** внутри программы из строки после обновления или через **О проекте → Что нового**. Там собраны до двенадцати главных изменений с кнопкой **Показать**, которая открывает нужное место без включения настроек, а также ссылки на полный список на GitHub и **Рассказать другу**.

Сравните свою версию со [списком выпусков](https://github.com/DavidVoitenko/proxy-workbench/releases) и [историей изменений](https://github.com/DavidVoitenko/proxy-workbench/blob/main/CHANGELOG.md). Оставить предложение можно в [обсуждении планов](https://github.com/DavidVoitenko/proxy-workbench/issues/17).

При [поэтапном обновлении](auto-update.ru.md) на компьютере выпуск сначала доступен небольшой группе, а через 48 часов всем. В разделе «Обновления» кнопка «Проверить сейчас» позволяет получить его раньше, если выдача не остановлена. Узнав об остановке выпуска, программа скрывает его и в сохранённом подписанном каталоге и не запускает ранее подтверждённую установку (`update-preflight` и `pipx-update` проверяют ту же папку данных).

<details markdown="1">
<summary>Дополнительные настройки</summary>

Для повторной проверки [локального DoT или DoH](../vpn/dns-lab.md#reuse-a-dot-or-doh-selection-in-dns-lab) используйте `dns-lab run-profile` с сохранённым выбором, исходным профилем и тем же сертификатом CA. Настройки DNS компьютера не меняются.

Перед обновлением остановите работу с базой. [Зашифрованную копию](../development/update-preflight.md#create-an-encrypted-recovery-point) можно проверить и восстановить в новую папку. Для диагностики доступны [сравнение TCP и UDP](../development/network-lab.md#compare-tcp-and-udp-with-one-group-profile), [анализ HAR](../proxies/redirect-report.md#before-and-after-a-network-change) и [проверка PAC](../gateway/corporate-pac.md). Если восстановление прервалось, остановите прежний процесс и [повторите команду](../development/update-preflight.md#check-the-saved-point-and-rehearse-a-restore) с `--resume-restore` для того же архива и папки.

На Mac, если модель Apple ещё не готова, можно [явно выбрать запущенную локальную модель Ollama](../development/local-explanation.md#in-the-desktop-app). Для сравнения нескольких сбоев используйте [историю наблюдений](../vpn/target-health.md#review-incidents-and-recovery). Перед обновлением [проверьте открытие базы](../development/update-preflight.md#rehearse-database-opening) на временной копии.

После входа в Wi-Fi [панель восстановления](../vpn/vpn-wake.md#recovering-an-interrupted-setup-after-wake) обновит статус сама. Для нового выпуска ссылки потребуется подтверждение. Чтобы [сравнить снимки](../vpn/vpn-leaks.md#combine-observer-and-webrtc-files-offline), добавьте в панели настройки VPN необязательные файлы WebRTC к наблюдениям до и после подключения. Для двух замеров на своём сервисе выберите [парную проверку](../vpn/vpn-leaks.md#measure-twice-with-one-approval) и не закрывайте вкладку. Подключение профиля VPN подтвердите отдельно. Адреса можно вывести на экран на 60 секунд, в выгрузку они не попадут.

[Desktop отслеживает потерю маршрута](../vpn/vpn-wake.md#events-and-limits) и без открытой вкладки. После возврата сети заново подтвердите выдачу ссылки.

В Linux с NetworkManager можно включить [временный WireGuard](../vpn/wireguard-profile.md#временный-wireguard-в-desktop-linux) в разделе «Шлюз». Задайте `PROXY_WORKBENCH_HOST_VPN=1` до запуска. Подтверждение подключения может изменить маршруты и DNS всего компьютера.

В разделе «Источники» откройте настройку VPN и создайте приглашение по HTTPS. Чтобы [показать свои снимки на телефоне](../phone/device-invite.md#invitation-pictures), приложите их до передачи ссылки. Их увидит первый получатель, активировавший приглашение.

Перед сохранением файла можно [сверить версии с установленным ядром](../phone/device-bundle.md#create-a-snapshot-from-the-installed-server-core). Выбирая [прямые исключения для своих сайтов](../gateway/country-routes.ru.md#как-подключаться-к-своим-сайтам-напрямую), подтвердите показ IP вашей сети. [Отдельная выгрузка UDP](../vpn/vpn-devices.md#separate-measured-exports) использует измеренный адрес.

В настройке VPN [проверьте до трёх портов с телефона](../vpn/vpn-share-tls.md#check-up-to-three-ports-on-the-same-server) по одной ссылке. Понадобятся частный HTTPS-адрес, настроенные порты и согласие получателя. Для WhatsApp доступен [отдельный запуск на своём сервере Linux](../gateway/whatsapp-proxy.md#review-and-start).

[Сверьте требования сервера и клиентов](../phone/device-bundle.md#apply-the-servers-client-requirements) до выгрузки. Для [защищённого DNS в Mihomo](../vpn/dns-lab.md#export-dot-or-doh-to-mihomo) проверьте, что клиент доверяет издателю сертификата. Для [обновления OpenClash](../gateway/router-profile.md#refresh-openclash-from-a-local-subscription) выберите локальный файл подписки.

</details>

<a id="help"></a>

## Решение проблем

С версии 4.8.0 главные инструкции лежат внутри программы и работают без интернета: откройте **Как это работает → Инструкции без интернета** (если раздел скрыт, нажмите сверху **Расширенный режим**) или адрес `/guide/`. Поиск идёт по названиям и заголовкам, ссылки между встроенными инструкциями остаются внутри, а картинки остаются на сайте. [Читать инструкции без интернета](../start/without-internet.ru.md#читать-инструкции-без-интернета)

С версии 4.8.0 на компьютере есть **Всё ли в порядке?**: **Интернет → Все способы и настройки**, экран **Пока не получилось** или раздел **Как это работает**. Одно нажатие проверяет компьютер и сеть и называет то, с чего начать, с одной кнопкой к нему. Там же три отдельные страницы. **Войти в Wi-Fi отеля или кафе** открывает страницу входа сети в отдельном окне и больше ничего. **Проверить, что будет при обрыве связи** на десять секунд прерывает связь и говорит, ушло ли что-нибудь мимо VPN и какая настройка это закрывает. **Программы мимо VPN** называет программы, у которых сейчас есть соединение мимо него. Без нажатия ничего не начинается. [Wi-Fi в отеле](../start/hotel-wifi.ru.md) · [Всё ли в порядке](../start/it-does-not-work.ru.md#health)

Перед подключением программа может заметить другой VPN или прокси. [Проверьте настройки](../vpn/network-modes.ru.md), прежде чем что-либо отключать.

При [ошибке сертификата](../start/certificate-error.ru.md) не вводите пароли. В ответе о недоступном сайте можно [свериться с OONI](../vpn/certificate-errors.ru.md). Этот сервис узнает домен, только если открыть ссылку.

Команда [`proxy-workbench where`](../vpn/trust-and-checks.ru.md) без сети перечисляет встроенные адреса и объясняет, зачем они нужны. Если мешает антивирус, в карточке «Вернуть интернет после VPN» нажмите «Осмотреть» и сверьте файл, оставив защиту включённой. Про работу с клавиатуры, пропуск к основному содержимому, подписи для экранного диктора, уменьшение движения и высокую контрастность читайте в [Внешний вид и чтение](look-and-reading.ru.md).

<details markdown="1">
<summary>Диагностика и восстановление</summary>

Используйте [сохранённые измерения групп](../gateway/group-metrics.md#working-address-stability) для поиска сбоев и восстановлений. Для [прогноза расхода трафика](../proxies/provider-invoice.md#forecast-a-shared-balance-from-csv-readings) укажите общий остаток на момент последнего замера и дату сброса. При пропуске интервала прогноза может не быть.

Выберите «Сохранить с локальной квитанцией (JSON)», чтобы [проверить порядок выдачи отчётов HTTPS](../vpn/vpn-share-tls.md#сравнение-сохранённых-проверок-https). После перезапуска нужны тот же владелец и папка данных. Квитанция не устанавливает личность телефона.

В «Источниках → Настройка VPN» [сравните сохранённые проверки HTTPS](../vpn/vpn-share-tls.md#compare-saved-https-checks). Выберите до двенадцати JSON от старых к новым. Сравнение использует ваш порядок. Определить устройство по этим файлам нельзя.

Если служба Windows остановилась после нескольких попыток запуска, [проверьте код службы](../development/vpn-windows-service.md#restart-after-an-unexpected-service-exit) и устраните причину. Подтвердите повторный запуск с включённой защитой и проверьте маршруты IPv4 и IPv6. После [восстановления системного прокси](platform-tray.md#system-proxy-indicator-on-all-three-platforms) управление шлюзом в трее вернётся, когда прежние настройки восстановлены.

В разделе «Шлюз → Проверка по базам прокси» проверьте [группу отмеченных выходов](../vpn/connection-review.md#pause-marked-exits-on-one-page) на текущей странице. Одно подтверждение приостановит их на час. Совпадающие IP учитываются один раз. После ошибки записи обновите список перед повторной попыткой.

Проверьте происхождение и дату [локального файла IP2Proxy](../vpn/connection-review.md#pause-a-measured-exit-offline) перед паузой на час. Две метки из одной исторической выгрузки принадлежат одному издателю и не доказывают заражение устройства. Пауза требует подтверждения и сохраняет открытые соединения.

Если Webshare перестал отвечать, [повторите сверку в Desktop](../proxies/provider-allowlist.md#retry-verification-on-an-unstable-connection). Дополнительное чтение не повторяет изменение. На телефоне [восстановите прерванную отправку отчёта](../vpn/vpn-share-tls.md#repeat-a-check-after-an-interruption) в прежней вкладке до истечения срока.

В разделе «Настройка VPN → Доступ устройств» [сверьте и назначьте проверенную редакцию DNS](../vpn/vpn-subscription.md#use-the-desktop-panel) для локальных подписок. Обновите каждый клиент и проверьте отправку до закрытия панели. Импорт файла проверьте в самом клиенте.

После паузы [Proxy-Cheap и Proxy-Seller](../proxies/provider-adapters.md#retrying-proxy-cheap-and-proxy-seller-after-a-pause) сверяют аккаунт и записи перед повторным запросом из зашифрованного файла. После обновления [проверьте сохранённые профили и состав коллекций](../development/update-preflight.md#check-the-running-app-after-an-update) перед удалением резервной копии.

После обрыва откройте прежний зашифрованный файл для [продолжения обновления Decodo](../proxies/provider-adapters.md#recovering-a-decodo-refresh). Для [Proxy-Seller](../proxies/provider-adapters.md#proxy-seller) подтвердите замену реквизитов перед применением. Число записей при такой замене может не измениться. В [сводке](../proxies/provider-adapters.md#review-a-provider-list-before-applying-it) видны смена паролей, адресов и логинов, правки страны и конфликты. Чтобы узнать остаток серии SSH, укажите исходные профили и [`--status ИМЯ`](../gateway/ssh-port.md#inspect-saved-progress-offline).

В Linux до переподключения запустите [`vpn-policy linux-status --wait-recovered 90`](../development/vpn-linux-status.md#wait-for-recovery-after-a-wi-fi-interruption). После восстановления администратору нужно заново снять состояние сетевого экрана. Прошлое восстановление не засчитывается.

Перед применением [перенесённых параметров DNS](../vpn/dns-lab.md#apply-a-transferred-release) проверьте издателя и хеш. Если [откат LXC](../gateway/proxmox.md#если-обновление-прервалось) прервался, проверьте сохранённую версию.

Если изменение Webshare прервалось, [сверьте сохранённое добавление](../proxies/provider-allowlist.md#recover-an-interrupted-home-addition) перед повторной отправкой. [Предложения замены](../proxies/provider-replacement.md#rank-webshare-proposals-in-desktop) не расходуют квоту. Прерванную загрузку можно [продолжить с тем же подписанным манифестом](update-mirrors.md#resume-an-interrupted-fetch).

Для управляемых установок доступны [Kerberos для корпоративного прокси Windows](../gateway/corporate-pac.md#windows-kerberos), [команда администратора на Mac](../development/vpn-macos-service.md#control-an-installed-job), [комплекты Home Assistant](../automation/home-assistant.ru.md#комплект-локального-приложения) и [автономная проверка выпуска](../development/signing.md#repeat-the-check-offline).

После обрыва [загрузки подписанного набора](../development/asset-catalog.md#resume-an-interrupted-pair-download) повторите команду с тем же подтверждением. В [Proxmox](../gateway/proxmox.md#если-обновление-прервалось) проверьте незавершённое обновление перед восстановлением или откатом.

Если пропала связь, проверьте [доверенную сеть и выход](../gateway/trusted-networks.md#choose-a-private-exit-for-each-trusted-network). Перед включением [DIRECT в PAC](../gateway/corporate-pac.md#запуск-из-desktop) подтвердите каждое имя. Сервис сможет увидеть ваш прямой адрес.

Перед выпуском можно [составить приватный отчёт о предупреждении Windows](download-warnings.ru.md#приватный-пакет-для-разбора-предупреждения-windows) и [проверить результат установки через WinGet](../development/package-managers.md#check-the-catalog-trees-from-actions). Файлы вендорам не отправляются.

Если несколько сервисов отказали одновременно, [сопоставьте прямые проверки и восстановление связи](../vpn/target-health.md#check-for-a-shared-internet-connection-failure) перед удалением прокси.

При смене Wi-Fi в Windows [сверьте текущее подключение](../vpn/vpn-wake.md#events-and-limits) перед возобновлением личного шлюза. Если панель задач перезапустилась, см. [восстановление значка в трее](platform-tray.md#windows-explorer-restarts).

Остановите личный порт перед [сверкой и обновлением корпоративного PAC](../gateway/corporate-pac.md#personal-pac-update). На Mac [проверьте состояние службы](../development/vpn-macos-status.md) от обычной учётной записи.

Для замеров до и после подключения можно [запустить свой HTTPS-наблюдатель](../vpn/vpn-leaks.md#prepare-the-measurement-service). Для автономной проверки ядра доступен [локальный помощник на Rust](../development/vpn-helper.md#check-the-installed-core).

После полной синхронизации Webshare [сверьте предложенную замену](../proxies/provider-replacement.md#find-a-single-webshare-change) и проверьте её перед приёмкой. Для SSH [проверьте HTTPS своего сервиса](../gateway/ssh-port.md#checking-https-with-my-proxies) через открытый порт.

Откройте [Недавние ошибки](../proxies/error-messages.md), чтобы скопировать один переведённый отчёт. В **Результатах** команда [Разобрать проверку](../proxies/check-explanation.md) работает с сохранёнными данными без повторного запроса. Нажмите Esc, чтобы закрыть карточку и перейти к другому результату. Для проверки локального обновления перед установкой используйте [update-preflight](../development/update-preflight.md) с доверенным открытым ключом издателя.

В разделе «Результаты → Ошибки локальных проверок» выберите последнее задание и нажмите [«Диагностика за период»](../vpn/target-health.md#diagnose-a-period-in-desktop). Укажите первое задание и сервис, затем нажмите «Сопоставить сохранённые данные». Если менялся набор адресов или нет независимых контрольных замеров, вывод о повторном отказе одного прокси может остаться неопределённым. При [противоречивой проверке IP](../vpn/connection-review.md#check-my-ip-or-a-measured-exit) действует прежний срок паузы.

</details>

### После отключения питания пропали ключи, результаты или настройки

Файл был повреждён, поэтому приложение отложило его и начало новый. Все ключи, которые удалось прочитать, снова в списке. Прежние файлы остались в папке данных: `gui-settings.damaged-…json`, `proxies.damaged-…sqlite3` и `unblock/nodes.damaged-….json`. В них могут быть ключи и пароли, никому их не отправляйте. Если ничего не пропало, удалите их.

### Первая загрузка прервалась

В установщике и ZIP для Windows, в приложении для Mac и в AppImage сетевой компонент уже внутри, поэтому первое подключение ничего не скачивает. Копия из pip, Docker или папки с исходниками сначала скачает его, около 25 МБ. То же сделает программа, у которой компонент пропал. Если вы отменили загрузку, пропал интернет или программа закрылась, нажмите кнопку ещё раз: загрузка продолжится с того же места. Когда всё скачано, программа сверяет контрольную сумму. Если она не совпала, загрузка сама начнётся ещё раз.

### Антивирус удалил сетевой компонент

Компонент — это открытая программа Mihomo. Приложение запускает её, чтобы подключить вас. Некоторые антивирусы не доверяют всем программам такого рода и убирают её. Приложение это заметит и предложит поставить компонент снова. Если он опять исчезнет, [верните его и проверьте, откуда он](download-warnings.ru.md#антивирус-удаляет-только-сетевой-компонент). Антивирус не выключайте.

### Для компонента не хватает места

Ему нужно около 100 МБ в папке данных, даже если он пришёл вместе с приложением. Если диск заполнен, приложение так и скажет и ничего не изменит. Освободите место и нажмите кнопку ещё раз.

### Купленный прокси не подключается

Вставьте строки продавца как есть и выполните `proxy-workbench unblock proxies check`. Программа спросит каждый прокси и назовёт причину: не отвечает, неверный логин, вашего адреса нет в списке продавца, закончился срок или трафик, открывает только страницы без HTTPS. Ту же причину назовёт и неудачное подключение. В списке видна страна, которую на самом деле видят сайты, и отмечено, если продавец обещал другую.

Ошиблись в логине? Вставьте исправленную строку. Она займёт место той, что ни разу не заработала, вместе с её названием и вашим выбором. Прокси, который раньше работал, всегда остаётся.

При автоматическом выборе ваши серверы и прокси всегда первые. Чужие серверы помогают только с вашего согласия и только пока не отвечает ни один ваш. Если ваш сервер пропал во время подключения или не отвечает после перезапуска, приложение спросит, прежде чем заменить его чужим: [защита от чужих серверов](../vpn/strangers-servers.ru.md). Если выбрать чужой сервер без этого согласия, приложение спросит. Постоянный сервер проверяется до надписи «Подключено», и другой сервер его не подменяет.

### Прогресс останавливается при замере скорости

Для первого прохода оставьте поле URL замера скорости пустым. Затем выберите несколько адресов и свой файл для измерения. Можно ограничить объём и общую длительность загрузки, например `--speedtest-bytes 5000000 --speedtest-timeout 12`. Общий таймер охватывает весь файл, в том числе медленную непрерывную передачу. [Лимиты замера](../proxies/speed-test.md)

### Что за строка с адресом GitHub в моих файлах?

Страницы для телефона, отчёты и файлы с комментариями могут заканчиваться строкой о том, чем они сделаны. О вас в ней ничего нет. Чтобы выключить её везде, откройте страницу **Интернет**, затем **Все способы и настройки** → **Подключить телефон, телевизор, приставку или роутер**, нажмите стрелку слева вверху и снимите отметку **Показывать адрес проекта на страницах и в файлах для других**. Или задайте `PROXY_WORKBENCH_SIGN=off`. В простых списках прокси её не бывает. [Где она появляется](../development/project-sign.ru.md)

### Как изменить язык терминала?

До запуска задайте `PROXY_WORKBENCH_LANG=ru` или `PROXY_WORKBENCH_LANG=en`. В PowerShell используйте `$env:PROXY_WORKBENCH_LANG = 'ru'`. В оболочке POSIX используйте `export PROXY_WORKBENCH_LANG=ru`. Язык графического интерфейса выбирается отдельно, и меню приложения в строке меню или в трее следует за ним.

### В «Свежих» нет результатов

Проверьте адрес сайта, ожидаемый ответ, время последнего замера и профиль. Если сервис вернул 429 или 503, дождитесь окончания паузы. Если не работает один логин, проверьте его и срок оплаты в личном хранилище. [Сообщения об ошибках](../proxies/error-messages.md) · [Подробное руководство](guide.ru.md)

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
