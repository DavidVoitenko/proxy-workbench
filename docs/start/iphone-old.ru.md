---
layout: guide
lang: ru
title: "Старый iPhone: какая программа ставится на вашу версию iOS"
description: "Таблица бесплатных программ из App Store по версиям iOS и что делать на iPhone с iOS 12, 13 или 14."
entrance: open
order: 14.2
---

# Старый iPhone: какая программа ставится на вашу версию iOS

[English](iphone-old.md)

Проверьте версию iOS в разделе **Настройки → Основные → Об этом устройстве** ([Apple](https://support.apple.com/ru-ru/109065)). На iOS 15.0 и новее ставятся [sing-box](iphone-auto-switch.ru.md) и четыре приложения из [таблицы пяти приложений](iphone-apps.ru.md), а для Hiddify нужна iOS 15.5 или новее. На iOS 12–14 используйте [Fair VPN](https://apps.apple.com/app/id1533873488), [OneClick](https://apps.apple.com/app/id1545555197) или подключите iPhone через компьютер в домашнем Wi-Fi без установки приложений.

| Версия iOS | Бесплатная программа (разработчик) | Что важно знать |
| --- | --- | --- |
| iOS 15.5 и новее | [Hiddify Proxy & VPN](https://apps.apple.com/app/id6596777532) (Holistic Resilience) и все программы для iOS 15.0 | На [странице серверов](https://proxyworkbench.com/servers.ru.html) есть кнопка **Hiddify** для добавления списка в одно нажатие |
| iOS 15.0 и новее | [Karing](https://apps.apple.com/app/id6472431552) (SUPERNOVA NEBULA LLC), [Happ - Proxy Utility](https://apps.apple.com/app/id6504287215) (Flyfrog LLC), [Streisand](https://apps.apple.com/app/id6450534064) (ARCADIA ODYSSEY INC.), [V2Box - V2ray Client](https://apps.apple.com/app/id6446814690) (techlaim) | Список добавляется ссылкой со [страницы серверов](https://proxyworkbench.com/servers.ru.html), подробнее в [таблице пяти приложений](iphone-apps.ru.md) |
| iOS 14.0–14.8 | [OneClick](https://apps.apple.com/app/id1545555197) (WE MUM PTY LTD), [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.) | OneClick поддерживает Shadowsocks, Trojan и VMess; также работает [профиль защищённого DNS](iphone-dns-proxy.ru.md) ([Apple](https://support.apple.com/ru-ru/102400)) |
| iOS 13.0–13.7 | [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.), [1.1.1.1](https://apps.apple.com/app/id1423538627) (Cloudflare Inc.) | 1.1.1.1 даёт защищённый DNS и WARP, но в строгих сетях может быть заблокирован |
| iOS 12.0–12.5 | [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.) | Поддерживает VLESS, VMess, Trojan и Shadowsocks |

Версии iOS и бесплатность проверены по данным App Store (`itunes.apple.com/lookup`).

## Что делать на iOS 12–14

1. Установите [Fair VPN](https://apps.apple.com/app/id1533873488) (с iOS 12) или [OneClick](https://apps.apple.com/app/id1545555197) (с iOS 14). Набор программ в App Store зависит от страны вашей учётной записи Apple.
2. Откройте [страницу серверов](https://proxyworkbench.com/servers.ru.html), прокрутите до таблицы **Страны** и нажмите **Копировать** в строке любой страны, кроме своей (или вставьте свой ключ сервера). Старые приложения могут не понимать новые протоколы (например, REALITY или Hysteria2), поэтому выбирайте обычные строки VLESS, VMess, Trojan или Shadowsocks либо собственный сервер.
3. Если ни одно приложение не ставится, подключите iPhone через компьютер способом **Без приложений, через этот Wi-Fi** ([инструкция](phone-iphone.ru.md#2-без-приложений-через-этот-wi-fi)) или через [домашний шлюз](home-gateway.ru.md) на Linux. Эти два способа работают на любой версии iOS с Wi-Fi.

Эти приложения делают другие люди, и проект за них не отвечает. Проверяйте имя разработчика в App Store, чтобы не установить платный двойник.

Бесплатные серверы держат незнакомые люди, и им видно, какие сайты вы открываете. Не вводите через них пароли и не открывайте банк.

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
