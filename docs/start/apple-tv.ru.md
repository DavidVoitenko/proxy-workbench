---
layout: guide
lang: ru
title: "Apple TV через VPN"
description: "Как настроить VPN на Apple TV (tvOS 17 и новее): бесплатное приложение из App Store для своего сервера или домашний шлюз на Linux."
entrance: open
order: 20.8
---

# Apple TV через VPN

[English](apple-tv.md)

Наше приложение на Apple TV не ставится. Есть два основных пути: поставить бесплатное приложение из App Store (tvOS 17 и новее) и добавить свой сервер или наш открытый список, либо запустить [домашний шлюз](home-gateway.ru.md) на компьютере с Linux по кабелю, не ставя ничего на Apple TV.

## 1. Бесплатное приложение из App Store (tvOS 17 и новее)

С версии [tvOS 17](https://developer.apple.com/documentation/tvos-release-notes/tvos-17-release-notes) Apple TV HD и Apple TV 4K поддерживают приложения VPN. Эти клиенты бесплатны в App Store и не требуют покупок внутри (проверено в американском App Store; их делают сторонние авторы, доступность зависит от страны вашего аккаунта Apple):

- **Karing** ([App Store](https://apps.apple.com/app/id6472431552), разработчик Supernova Nebula LLC, tvOS 17.0 и новее).
- **Happ - Proxy Utility for TV** ([App Store](https://apps.apple.com/app/id6748297274), разработчик Flyfrog LLC, tvOS 17.6 и новее).

Шаги:

1. Откройте App Store на Apple TV и установите **Karing** или **Happ - Proxy Utility for TV**. Сверьте имя разработчика, чтобы не поставить подделку.
2. Подготовьте ссылку [своего сервера](i-have-a-key.ru.md) или скопируйте ссылку нужной страны со [страницы серверов](https://proxyworkbench.com/servers.ru.html).
3. Передайте ссылку в приложение на Apple TV способом, который оно предлагает (с телефона или по веб-адресу).
4. Запустите подключение и подтвердите системный запрос VPN в tvOS.

Бесплатные серверы из открытого списка держат незнакомые люди, они видят открытые сайты: не входите через них в важные аккаунты и банк ([Насколько это безопасно?](is-it-safe.ru.md)).

## 2. Домашний шлюз на Linux (без приложений на Apple TV)

Подходит для любой модели Apple TV, включая старые, и не меняет настройки роутера. Нужен постоянно включённый компьютер с Linux, подключённый к роутеру кабелем Ethernet, и Docker. Сначала проверьте, [подойдёт ли этот способ](home-gateway.ru.md#подойдёт-ли-мне-этот-способ).

1. Запустите контейнер и выполните команду `steps` по инструкции [VPN на весь дом](home-gateway.ru.md#настройка).
2. На Apple TV откройте **Settings → Network** и выберите **Wi-Fi** или **Ethernet**.
3. В **Configure IP** выберите **Manual** и впишите IP-адрес устройства, маску подсети и маршрутизатор (адрес контейнера) из вывода `steps`.
4. В **Configure DNS** выберите **Manual** и впишите адрес контейнера.
5. Выключите IPv6 в настройках роутера, чтобы трафик не шёл мимо шлюза ([проверка IPv6](home-gateway.ru.md#проверьте-ipv6)).

Чтобы вернуть обычный интернет, переключите **Configure IP** и **Configure DNS** обратно на **Automatic**.

## Другие способы

- **Повтор всего экрана по AirPlay:** включите VPN на Mac, iPhone или iPad и повторите весь экран на Apple TV ([Apple AirPlay](https://support.apple.com/ru-ru/102661)). Кнопка AirPlay внутри видеоплеера не поможет: поток Apple TV загружает сам, мимо VPN.
- **Кабель HDMI или роутер:** подключите компьютер кабелем HDMI либо настройте [роутер со своим сервером](tv-console-router.ru.md#для-опытных-роутер).

На обычных моделях Apple TV нет ручного прокси в настройках Wi-Fi: прокси на tvOS задаётся только через профили MDM.

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
