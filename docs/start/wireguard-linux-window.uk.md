---
layout: guide
lang: uk
title: "WireGuard на Linux із вікном"
description: "Підключіть свій файл WireGuard або AmneziaWG .conf у вікні Proxy Workbench на Linux."
entrance: expert
order: 37
---

# WireGuard на Linux із вікном

[English](wireguard-linux-window.md)

У вас є файл WireGuard `.conf` на Linux, і ви хочете підключатися через вікно Proxy Workbench, а не запускати `wg-quick` вручну.

Proxy Workbench уже підтримує два способи використання файлу `.conf` на Linux: вставити його у вікні **Інтернет** (підтримуються і WireGuard, і AmneziaWG) або зареєструвати тимчасовий профіль у NetworkManager.

1. Відкрийте Proxy Workbench на Linux і ліворуч виберіть **Інтернет**. Ще не маєте застосунку? [Завантажте його](https://proxyworkbench.com/download.uk.html) і [відкрийте безпечно](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Відкрийте ваш файл `.conf` у текстовому редакторі й скопіюйте весь його вміст (секції `[Interface]` і `[Peer]`). Якщо бажаєте один раз прочитати файл із термінала, виконайте `proxy-workbench unblock add --file tunnel.conf` і пропустіть крок 3.
3. Натисніть **Маю власний проксі**, вставте вміст у поле й натисніть **Перевірити й підключити**.
4. Дочекайтеся напису **Ви підключені**. Щоб спрямувати через WireGuard і програми поза браузером, відкрийте **Усі способи й налаштування** й увімкніть **Увесь комп’ютер** (дивіться [Оберіть, що йде через VPN](whole-computer.uk.md)).
5. Натисніть **Відключити**, коли захочете повернути звичайний інтернет.

## Вбудований режим NetworkManager (без вставлення ключів)

Якщо ви хочете, щоб тунелем керував NetworkManager на Linux без вставлення ключів у текстове поле, запустіть Desktop зі змінною `PROXY_WORKBENCH_HOST_VPN=1` (потрібні NetworkManager, `nmcli`, `busctl` із JSON і PyGObject). Вимкніть доступ до шлюзу з локальної мережі, відкрийте **Шлюз → Тимчасовий WireGuard**, введіть повний шлях до вашого файлу `.conf` (права доступу `0400` або `0600`), потім натисніть **Перевірити реєстрацію → Зареєструвати профіль** і **Переглянути підключення → Підключити VPN**. Повні вимоги: [посібник із профілю WireGuard](../vpn/wireguard-profile.md) (російською).

## Якщо не вийшло

- **Текст не розпізнається.** Переконайтеся, що ви повністю скопіювали обидві секції: `[Interface]` (`PrivateKey`, `Address`) і `[Peer]` (`PublicKey`, `Endpoint`).
- **Перемикач «Увесь комп’ютер» прихований на Linux.** Установіть `polkit` (`pkexec`) і перезапустіть Proxy Workbench.
- **«Тимчасовий WireGuard» відхиляє файл.** Виконайте `chmod 600 file.conf`, вимкніть доступ до шлюзу з локальної мережі та приберіть команди `PreUp`/`PostUp` або поля AmneziaWG. Для AmneziaWG скористайтеся кроками для вкладки **Інтернет** вище.
- **Потрібно зберегти ключі в таємниці.** Ніколи не надсилайте файл `.conf` або його ключі в чати чи публічні звіти.

Щось не працює? Запитайте ШІ або напишіть проєкту в [Telegram](https://t.me/david1799) чи на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
