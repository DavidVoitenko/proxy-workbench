---
layout: guide
lang: ru
title: "VPN на планшете Amazon Fire"
description: "Как проверить версию Fire OS на планшете Amazon Fire, поставить Workbench VPN или подключиться через прокси."
entrance: open
order: 3.7
---

# VPN на планшете Amazon Fire

[English](amazon-fire-tablet.md)

На планшетах Amazon Fire нет Google Play, а старые версии Fire OS не подходят для Workbench VPN (приложение Android).

## Проверьте версию Fire OS

Откройте **Settings → Device Options → System Updates** (сверьте модель по [списку Amazon](https://developer.amazon.com/docs/device-specs/ft-identify-tablet-devices)):

- [Fire OS 8](https://developer.amazon.com/docs/fire-tablets/fire-os-8) (на базе Android 11, API 30) подходит по версии Android. Например, Fire 7 (12-е поколение, 2022), Fire HD 8 (12-е поколение, 2022 и 2024), Fire HD 10 (13-е поколение, 2023) и Fire Max 11 (13-е поколение, 2023).
- [Fire OS 7](https://developer.amazon.com/docs/fire-tablets/fire-os-7) (на базе Android 9) тоже подходит.
- Fire OS 6 (на базе Android 7.1) и старее: Workbench VPN требует Android 8 или новее и не установится. Используйте прокси по Wi-Fi с [телефона](share-from-phone.ru.md) или [компьютера](tv-console-router.ru.md#old-phone) либо [роутер](home-router.ru.md).

## Как поставить приложение Android на Fire OS 7+

1. Откройте Silk Browser на планшете, перейдите на [страницу загрузки](https://proxyworkbench.com/download.ru.html#android) и скачайте файл `ARM64` `.apk`. Если планшет его не примет, возьмите `ARMv7`.
2. Откройте **Settings → Security & Privacy → Apps from Unknown Sources** (или Install unknown apps).
3. Разрешите установку для Silk Browser (или файлового менеджера, через который открываете файл).
4. Откройте скачанный `.apk` и нажмите **Установить**.
5. Вернитесь в настройку из шага 2 и снова выключите это разрешение.
6. Откройте Workbench VPN, нажмите **Начать**, затем **Подключить**. На экране **Бесплатные серверы** нажмите **Понятно, подключить** (или **Без чужих серверов**), потом подтвердите запрос VPN.

Бесплатные серверы принадлежат незнакомцам, они видят адреса сайтов. Не вводите через них пароли и не открывайте банк ([Насколько это безопасно?](is-it-safe.ru.md)).

## Если не получилось

- «Не удалось обработать пакет». Проверьте версию Fire OS. Если у вас Fire OS 7+, попробуйте скачать файл заново.
- Ошибка несовместимости. Возьмите файл `ARMv7` на той же странице загрузки.
- Предупреждение о неизвестном разработчике. Для установки вне Amazon Appstore это обычное сообщение. Если система пишет о вирусе, остановитесь и не отключайте защиту.
- Нужен запасной способ. Раздайте VPN через прокси с [компьютера](tv-console-router.ru.md#old-phone) или [телефона Android](share-from-phone.ru.md).

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
