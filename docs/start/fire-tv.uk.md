---
layout: guide
lang: uk
title: "Fire TV Stick: установіть наш застосунок VPN"
description: "Установіть Workbench VPN на Fire TV із Fire OS 7 або новішою, керуйте пультом і видаліть його за потреби."
entrance: open
order: 20.6
---

# Fire TV Stick: установіть наш застосунок VPN

[English](fire-tv.md)

**Потрібна кнопка: Підключити**

## Чи підійде для мого Fire TV

Відкрийте Settings → My Fire TV (або Device & Software) → About і знайдіть версію системи.

- **Fire OS 7 або новіша:** застосунок можна встановити. За [списком Amazon](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html) це, зокрема, Fire TV Stick 4K (2023), 4K Max (2023) і 4K Plus (2025). Сюди належать Stick 3-го покоління, Stick Lite і перший 4K Max.
- **Fire OS 6 або старіша:** не встановиться, бо нашому застосунку потрібен Android 8, а [Fire OS 6 базується на Android 7.1](https://developer.amazon.com/docs/fire-tv/fire-os-overview.html).
- **Vega OS:** наш файл для Android туди не встановлюється. Це, наприклад, 4K Select і приставки 2026 року, дивіться [список](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html).

Якщо не підходить, скористайтеся кабелем HDMI від комп’ютера або [маршрутизатором із власним сервером](tv-console-router.uk.md#для-досвідчених-маршрутизатор).

## Установіть наш застосунок Android

1. Відкрийте Settings → My Fire TV → About, виберіть назву пристрою й натисніть середню кнопку 7 разів. З’явиться розділ Developer Options.
2. В Amazon Appstore установіть застосунок, який завантажує файли за адресою, наприклад Downloader.
3. У Developer Options [дозвольте встановлення з невідомих джерел](https://developer.amazon.com/docs/fire-tv/connecting-adb-to-device.html) (або Install unknown apps) для цього застосунку.
4. У ньому відкрийте [сторінку завантаження](https://proxyworkbench.com/download.uk.html) й візьміть файл `android-armv7.apk` ([який файл вибрати](../phone/personal-vpn-android.md#which-file-to-take)). Якщо Fire TV його відхилить, візьміть `android-arm64.apk`.
5. Установіть його, відкрийте **Workbench VPN** і знову вимкніть дозвіл із кроку 3.
6. Натисніть **Підключити**, виберіть **Зрозуміло, підключити** (також сервери незнайомців) або **Без серверів інших людей** і погодьтеся на запит VPN.

Не вводьте паролі й не відкривайте банк через сервери незнайомців.

## Пульт у нашому застосунку Android

- Стрілки переміщують яскраву рамку, середня кнопка натискає, Back повертає на попередню сторінку.
- Натисніть униз під останнім рядком, щоб перейти до **Головна**, **Країни** та **Ще**.
- У телевізора немає камери: відсканувати QR-код власного сервера тут не вийде.
- Якщо застосунок каже, що Android не показав вікно дозволу, VPN не зможе запуститися. Вимкніть інший VPN, якщо він увімкнений як постійний; якщо це не допоможе, скористайтеся кабелем або маршрутизатором.

## Видаліть застосунок

Натисніть **Відключити**, а потім на Fire TV відкрийте Settings → Applications → Manage Installed Applications → Workbench VPN → [Uninstall](https://www.amazon.com/gp/help/customer/display.html?nodeId=G45H7PUWXUSTAY48).

Щось не працює? Запитайте ШІ або напишіть проєкту в [Telegram](https://t.me/david1799) чи на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
