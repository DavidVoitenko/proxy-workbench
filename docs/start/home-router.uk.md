---
layout: guide
lang: uk
title: "Підготувати файл для маршрутизатора під власний сервер VPN"
description: "Створіть профіль WireGuard для шести сімейств маршрутизаторів або VLESS для OpenClash. Перевірте файл офлайн і збережіть шлях назад."
entrance: open
order: 34.1
---

# Підготувати файл для маршрутизатора під власний сервер VPN

[English](home-router.md)

Вам потрібен [власний сервер](own-server.uk.md) та окремий профіль клієнта для маршрутизатора. Не використовуйте той самий профіль клієнта WireGuard одночасно на телефоні. Не завантажуйте на маршрутизатор безкоштовні публічні списки. Команда приймає один локальний файл і не може перевірити, кому належить сервер.

## Підготовка файлу

1. **Спершу збережіть резервну копію на комп’ютер.** Запишіть поточні DNS, маршрути, правила для пристроїв і налаштування VPN. Під час перевірки тримайте дротове з’єднання з маршрутизатором. Використовуйте нову назву профілю.
2. На Linux або macOS з установленим Proxy Workbench збережіть особистий профіль як `input.conf` у приватній локальній папці. Обмеження становить 16 КіБ. Використовуйте звичайний файл і не вставляйте ключ у командний рядок.
3. Виберіть назву з першого стовпця нижче. Наприклад, для Keenetic виконайте

   ```sh
   chmod 600 input.conf
   python -m proxy_workbench.vpn.home_router --own-server keenetic input.conf router-kit
   ```

4. Перед імпортом відкрийте `router-kit/steps.txt`. Програма перевіряє профіль офлайн, записує файл для імпорту з правами `0600` і не змінює маршрутизатор. Щоразу вибирайте нову папку. Зберігайте папку й резервну копію у приватному місці.

Для WireGuard потрібен стандартний клієнтський файл з одним інтерфейсом, одним вузлом Peer, однією адресою IPv4 і `AllowedIPs = 0.0.0.0/0`. Якщо додаєте адресу IPv6, додайте до неї `::/0`. У профілі лише з IPv4 також можна вказати `::/0`, щоб трафік IPv6 не оминав тунель. Скрипти, домени пошуку, AmneziaWG і маршрути, що перетинаються, відхиляються. Програма створює чистий `home.conf` і перечитує його для повторної перевірки. Перед імпортом перевірте, чи підтримує ваша модель IPv6, DNS і додаткові поля.

VLESS призначений для `openwrt` з [OpenClash](https://github.com/vernesong/OpenClash) і сумісним ядром Mihomo. Збережіть у вхідному файлі одне посилання VLESS із перевіркою сертифіката TLS або Reality. Команда створить `home.yaml`. В OpenClash виберіть **Config Manage → Upload**. Перед увімкненням перевірте його налаштування маршрутизації та DNS. Це окремий пакет для OpenWrt. Жоден інший варіант у таблиці не приймає VLESS у цій команді.

## Куди імпортувати WireGuard

Користуйтеся інструкцією виробника для вашої моделі. Якщо вказаного клієнта або пункту імпорту немає, зупиніться на цьому кроці.

| Назва | Імпорт і маршрутизація |
| --- | --- |
| `openwrt` | [OpenWrt](https://openwrt.org/docs/guide-user/services/vpn/wireguard/client) із [LuCI WireGuard](https://github.com/openwrt/luci/blob/master/protocols/luci-proto-wireguard/htdocs/luci-static/resources/protocol/wireguard.js). У Network → Interfaces додайте інтерфейс WireGuard VPN із назвою `pwhome`. Використайте Load configuration. Перевірте зону брандмауера, переадресацію та Route Allowed IPs. Маршрут за замовчуванням може вплинути на весь дім. |
| `keenetic` | [KeeneticOS](https://support.keenetic.com/peak/kn-2710/en/16937-wireguard-vpn.html) із WireGuard. У Other connections → WireGuard виберіть Import from a file. Перевірте [доступ до інтернету через тунель](https://support.keenetic.com/peak/kn-2710/en/21424-internet-access-through-a-wireguard-vpn-tunnel.html) і пріоритети підключень. |
| `mikrotik` | [RouterOS](https://manual.mikrotik.com/docs/virtual-private-networks/wireguard/) із `wg-import config-file`. Завантажте `home.conf` у Files, потім виконайте команду імпорту зі `steps.txt`. Видаліть завантажений файл після імпорту. Перевірте адресу інтерфейсу, маршрути, брандмауер і source NAT. Сам імпорт ще не спрямовує телевізор через VPN. |
| `asus-merlin` | [Asuswrt-Merlin](https://www.asuswrt-merlin.net/changelog) із WireGuard Client. У VPN → VPN Client виберіть WireGuard, імпортуйте файл і задайте правило для пристрою в VPN Director. |
| `gl-inet` | [GL.iNet прошивка 4](https://docs.gl-inet.com/router/en/4/interface_guide/wireguard_client/). У VPN → WireGuard Client додайте профіль вручну та завантажте файл. Виберіть профіль і пристрої в VPN Dashboard. |
| `fritzbox` | [FRITZ!OS з імпортом WireGuard провайдера](https://fritz.com/en/apps/knowledge-base/FRITZ-Box-7590/3688_Setting-up-a-WireGuard-connection-to-a-VPN-provider-in-the-FRITZ-Box/). У Internet → Permit Access → VPN (WireGuard) додайте мережеве підключення. Виберіть наявну конфігурацію для віддаленої сторони й імпортуйте файл. Перевірте, які пристрої його використовуватимуть. |

## Перевірка та скасування

Перед увімкненням перевірте DNS, IPv6 і опцію блокування трафіку в разі обриву тунелю. Інакше маршрутизатор може надсилати трафік напряму. За можливості почніть з одного пристрою. [Перевірте його адресу](check-connection.uk.md) і переконайтеся, що нова сторінка перестає завантажуватися, коли ви вимикаєте сервер VPN.

Щоб скасувати зміни, видаліть нове правило для пристрою, вимкніть і видаліть новий профіль, а потім поверніть початкові маршрути, брандмауер і DNS. В OpenWrt команда `ifdown pwhome` зупиняє лише інтерфейс, який ви створили з цією назвою. Якщо користуєтеся OpenClash, зупиніть його й поверніть попередній файл і режим. На MikroTik перед вимкненням перевірте назву інтерфейсу. Відновлення повної резервної копії також скасує пізніші зміни й перезавантажить маршрутизатор. Спершу прочитайте окремі кроки в `steps.txt`.

Щось не працює? Запитайте ШІ або напишіть проєкту в [Telegram](https://t.me/david1799) чи на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
