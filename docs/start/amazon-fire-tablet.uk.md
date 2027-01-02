---
layout: guide
lang: uk
title: "VPN на планшеті Amazon Fire"
description: "Перевірте, чи на вашому планшеті Fire стоїть Fire OS 7 або старіша версія, а потім установіть Workbench VPN або використайте проксі Wi-Fi."
entrance: open
order: 3.7
---

# VPN на планшеті Amazon Fire

[English](amazon-fire-tablet.md)

На планшетах Amazon Fire немає Google Play, а старіші версії Fire OS надто старі для Workbench VPN (застосунок Android).

## Перевірте версію Fire OS

Відкрийте **Settings → Device Options → System Updates**, щоб побачити версію Fire OS (дивіться [список моделей планшетів Amazon](https://developer.amazon.com/docs/device-specs/ft-identify-tablet-devices)):

- [Fire OS 8](https://developer.amazon.com/docs/fire-tablets/fire-os-8) (на базі Android 11, API 30) відповідає вимогам до версії Android. Наприклад, Fire 7 (12-те покоління, 2022), Fire HD 8 (12-те покоління, 2022 і 2024), Fire HD 10 (13-те покоління, 2023) і Fire Max 11 (13-те покоління, 2023).
- [Fire OS 7](https://developer.amazon.com/docs/fire-tablets/fire-os-7) (на базі Android 9) теж підходить.
- Fire OS 6 (на базі Android 7.1) або старіша версія: Workbench VPN потребує Android 8 чи новішої й не встановиться. Скористайтеся проксі Wi-Fi із [телефона](share-from-phone.uk.md) або [комп’ютера](tv-console-router.uk.md#old-phone), чи [маршрутизатором](home-router.uk.md).

## Установіть застосунок Android на Fire OS 7+

1. Відкрийте Silk Browser на планшеті, перейдіть на [сторінку завантаження](https://proxyworkbench.com/download.uk.html#android) і завантажте файл `ARM64` `.apk`. Якщо він не встановлюється, спробуйте `ARMv7`.
2. Відкрийте **Settings → Security & Privacy → Apps from Unknown Sources** (або Install unknown apps).
3. Дозвольте Silk Browser (або застосунку Files, через який ви відкриваєте `.apk`) установлювати застосунки.
4. Відкрийте завантажений `.apk` і натисніть **Install**.
5. Поверніться до того самого налаштування з кроку 2 і знову вимкніть цей дозвіл.
6. Відкрийте Workbench VPN, натисніть **Почати**, потім **Підключити** і підтвердьте запит VPN.

Безкоштовні сервери належать незнайомцям, і вони бачать, які сайти ви відвідуєте. Не заходьте через них у банки й не вводьте паролі ([Наскільки це безпечно?](is-it-safe.uk.md)).

## Якщо не вийшло

- **“There was a problem parsing the package.”** Найчастіше на планшеті стоїть Fire OS 6 або старіша версія (Android 7.1 чи старіша), або файл завантажився не повністю. Видаліть файл і спершу перевірте версію Fire OS.
- Помилка невідповідної архітектури. Спробуйте `ARMv7` `.apk` з тієї самої сторінки завантаження.
- Попередження про невідомого розробника. Це нормально поза межами Amazon Appstore. Якщо в попередженні йдеться про шкідливе програмне забезпечення або вірус, зупиніться й не вимикайте перевірки безпеки.
- Потрібен інший варіант. Роздайте VPN через проксі Wi-Fi із [комп’ютера](tv-console-router.uk.md#old-phone) або [телефона Android](share-from-phone.uk.md).

Щось не працює? Запитайте ШІ або напишіть проєкту в [Telegram](https://t.me/david1799) чи на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
