---
layout: guide
lang: uk
title: "VPN на Chromebook: проксі або застосунок Android"
description: "Підключіть Chromebook через проксі з телефона чи комп’ютера або встановіть Workbench VPN через Linux і ADB на некерованому пристрої."
entrance: open
order: 3.6
---

# VPN на Chromebook: проксі або застосунок Android

[English](chromebook.md)

Вам потрібен VPN на Chromebook, але ChromeOS не встановлює файли `.apk` простим натисканням, як телефон Android.

## Найпростіший спосіб: проксі з телефона або комп’ютера

Linux і перемикачі для розробників не потрібні ([налаштування Wi-Fi ChromeOS](https://support.google.com/chromebook/answer/1047420)):

1. Запустіть роздавання з [телефона Android](share-from-phone.uk.md) або [комп’ютера](tv-console-router.uk.md) у тій самій мережі Wi-Fi (не гостьовій).
2. На Chromebook натисніть час праворуч унизу → **Налаштування** → **Мережа** → **Wi-Fi** → назва вашої мережі.
3. Розгорніть розділ **Proxy**, виберіть **Manual proxy configuration** і ввімкніть **Use the same proxy for all protocols** (або вставте посилання `/proxy.pac`, якщо воно пропонується).
4. Введіть **Адреса** і **Порт**, показані на телефоні Android або комп’ютері, а логін і пароль залиште порожніми.
5. Відкрийте будь-який сайт і натисніть **Так** на телефоні Android або **Так, дозволити** на комп’ютері.

Коли закінчите, поверніть **Proxy** у положення **Direct internet connection**, інакше Chromebook втратить інтернет. Через проксі йде трафік лише тих застосунків, які його використовують.

## Установіть застосунок Android через Linux і ADB

На особистому (некерованому) Chromebook із підтримкою [застосунків Android](https://support.google.com/chromebook/answer/7021273) і [Linux](https://support.google.com/chromebook/answer/9145439) можна встановити Workbench VPN через [налагодження ADB](https://chromeos.dev/en/android-environment/deploying-apps):

Перш ніж вмикати ADB, зробіть резервну копію локальних файлів. Щоб потім вимкнути ADB, може знадобитися скидання до заводських налаштувань (Powerwash).

1. Відкрийте **Налаштування** → **Developers** → **Linux development environment** і виберіть **Turn on**.
2. У розділі **Linux development environment** відкрийте **Develop Android apps** і ввімкніть **ADB debugging**. Chromebook перезавантажиться.
3. Завантажте `.apk` зі [сторінки завантаження](https://proxyworkbench.com/download.uk.html#android): виберіть `x86-64` для Chromebook на Intel/AMD або `ARM64` для ARM. Збережіть його в **Linux files**.
4. У терміналі Linux за потреби встановіть пакет `adb`. Виконайте `adb connect arc`, підтвердьте запит і виконайте `adb install filename.apk`.
5. Відкрийте Workbench VPN зі списку програм, натисніть **Почати** і **Підключити**.

Шкільні або робочі Chromebook часто блокують і зміну проксі, і ADB.

## Якщо не вийшло

- Пункт ADB відсутній або неактивний. Керовані шкільні чи робочі Chromebook вимикають локальний ADB; скористайтеся проксі, якщо це дозволено, або [маршрутизатором із власним сервером](home-router.uk.md).
- Застосунок не встановлюється. Переконайтеся, що файл відповідає процесору (`x86-64` або `ARM64`).
- Примітка про приватність. Не вводьте паролі й не відкривайте банки через безкоштовні сервери незнайомців ([Наскільки це безпечно?](is-it-safe.uk.md)).

Щось не працює? Запитайте ШІ або напишіть проєкту в [Telegram](https://t.me/david1799) чи на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
