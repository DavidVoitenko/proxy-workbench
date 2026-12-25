---
layout: guide
lang: ru
title: "Fire TV Stick: как поставить наше VPN-приложение"
description: "Как поставить Workbench VPN на Fire TV с Fire OS 8 или новее, управлять им с пульта и удалить."
entrance: open
order: 20.6
---

# Fire TV Stick: как поставить наше VPN-приложение

[English](fire-tv.md)

**Нужная кнопка: Подключить**

## Подойдёт ли мой Fire TV

Откройте Settings → My Fire TV (или Device & Software) → About и найдите версию системы.

- **Fire OS 8 или новее:** приложение поставить можно. По [списку Amazon](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html) это, например, Fire TV Stick 4K (2023), 4K Max (2023) и 4K Plus (2025).
- **Fire OS 7 или старее:** оно не установится, потому что приложению нужен Android 10, а [Fire OS 7 построена на Android 9](https://developer.amazon.com/docs/fire-tv/fire-os-overview.html). Это, в частности, Stick 3-го поколения, Stick Lite и первый 4K Max.
- **Vega OS:** наш файл для Android туда не устанавливается. Это, например, 4K Select и стики 2026 года, смотрите [список](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html).

Если не подходит, используйте кабель HDMI от компьютера или [роутер со своим сервером](tv-console-router.ru.md#для-опытных-роутер).

## Как поставить приложение для Android

1. Откройте Settings → My Fire TV → About, выделите название устройства и 7 раз нажмите среднюю кнопку. Появится Developer Options.
2. В Amazon Appstore установите приложение, которое скачивает файлы по адресу, например Downloader.
3. В Developer Options [разрешите этому приложению установку из неизвестных источников](https://developer.amazon.com/docs/fire-tv/connecting-adb-to-device.html) (Apps from Unknown Sources или Install unknown apps).
4. В нём откройте [страницу загрузки](https://proxyworkbench.com/download.ru.html) и возьмите файл `android-armv7.apk` ([какой файл выбрать](../phone/personal-vpn-android.md#which-file-to-take), на английском). Если Fire TV его не примет, возьмите `android-arm64.apk`.
5. Установите, откройте **Workbench VPN** и снова выключите разрешение из шага 3.
6. Нажмите **Подключить**, выберите **Понятно, подключить** (в том числе чужие серверы) или **Без чужих серверов** и согласитесь на запрос VPN.

Не вводите пароли и не открывайте банк через чужие серверы.

## Пульт в приложении для Android

- Стрелки двигают яркую рамку, средняя кнопка нажимает, Back возвращает на прошлую страницу.
- Нажмите вниз под последней строкой, чтобы попасть на **Главная**, **Страны** и **Ещё**.
- Камеры у телевизора нет: QR-код своего сервера там отсканировать нельзя.
- Если приложение пишет, что Android не показал окно с разрешением, VPN не запустится. Отключите другой VPN, включённый как постоянный; если не помогло, используйте кабель или роутер.

## Как удалить

Нажмите **Отключить**, затем на Fire TV откройте Settings → Applications → Manage Installed Applications → Workbench VPN → [Uninstall](https://www.amazon.com/gp/help/customer/display.html?nodeId=G45H7PUWXUSTAY48).

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
