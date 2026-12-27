---
layout: guide
lang: uk
title: "Телевізори Samsung і LG через VPN"
description: "Наш застосунок VPN не встановлюється на Tizen чи webOS. Скористайтеся домашнім шлюзом або комп’ютером чи телефоном поруч."
entrance: open
order: 20.3
---

# Телевізори Samsung і LG через VPN

[English](tv-samsung-lg.md)

Телевізори Samsung працюють на Tizen, а LG — на webOS. Наш застосунок на них встановити не можна. У їхніх налаштуваннях мережі можна ввести адресу, маску, шлюз і DNS ([Samsung](https://www.samsung.com/us/support/troubleshoot/TSG10002209/), [LG](https://www.lg.com/us/support/help-library/lg-tv-how-to-manually-change-the-dns-server-settings--20150576570174)), але меню для HTTP-проксі немає, тож адресу й порт із нашої програми ввести нікуди.

## Через домашній шлюз

**Що потрібно:** комп’ютер із Linux, який завжди ввімкнений і підключений до маршрутизатора кабелем. Спершу [налаштуйте шлюз](home-gateway.uk.md): він покаже чотири числа для телевізора.

1. Samsung: відкрийте Settings → General (або Connection) → Network → Network Status → IP Settings. Для IP setting і DNS setting виберіть Enter manually.
2. LG із webOS 6 або новішою: відкрийте All Settings → General → Network, виберіть дротове або Wi-Fi підключення, потім Edit (для Wi-Fi: Advanced Wi-Fi Settings). Вимкніть Set Automatically. На старіших моделях починайте з All Settings → Network або Connection.
3. Введіть IP-адресу, маску підмережі, шлюз і DNS, які показав шлюз, і підключіться.
4. Щоб повернути все як було, знову виберіть автоматичні налаштування.

Також [перевірте IPv6](home-gateway.uk.md#перевірте-ipv6) у маршрутизаторі, інакше частина трафіку піде повз VPN.

<a id="through-a-windows-computer"></a>

## Через комп’ютер із Windows

Телевізор підключається до власної мережі Wi-Fi комп’ютера.

1. У Proxy Workbench виберіть **Інтернет**, натисніть **Підключити**, відкрийте **Усі способи й налаштування** й увімкніть **Увесь комп’ютер**. Натисніть **Так**, коли Windows запитає.
2. У Windows відкрийте Параметри → Мережа й Інтернет → Мобільна точка доступу і ввімкніть її.
3. На телевізорі підключіться до цієї мережі Wi-Fi.

Деякі версії Windows роздають звичайне з’єднання повз VPN. Якщо телевізор усе одно показує вашу звичайну країну, скористайтеся шлюзом або [кабелем від комп’ютера](xbox.uk.md#кабель-ethernet-від-компютера-windows).

## Покажіть екран комп’ютера або телефона

Тоді відео відтворюється на вашому пристрої через його VPN, а телевізор лише показує картинку.

- Найпростіше підключити кабель HDMI від комп’ютера.
- Без кабелю: у Windows натисніть [Win+K](https://support.microsoft.com/en-us/windows/hardware/display-graphics/screen-mirroring-and-projecting-to-your-pc-or-wireless-display), на Mac використайте [дублювання екрана](https://support.apple.com/guide/mac-help/stream-video-and-audio-with-airplay-mchld7e543a0/mac), з телефона [дублювання Samsung](https://www.samsung.com/us/support/answer/ANS10001896/) або [дублювання LG](https://www.lg.com/us/support/help-library/mirror-your-smartphone-to-your-lg-tv-wirelessly--20155311499809). Не кожна модель підтримує кожен зі способів.
- Дублюйте весь екран. Кнопка трансляції всередині відео змушує телевізор самому завантажувати відео, повз VPN.
- Samsung радить вимкнути VPN, якщо під час дублювання виникає помилка налаштувань VPN. У такому разі скористайтеся кабелем. Деякі платні сервіси забороняють дублювання.

Точка доступу телефона не допоможе: наш телефонний застосунок роздає VPN за адресою й портом, а на цих телевізорах їх нікуди ввести.

Щось не працює? Запитайте ШІ або напишіть проєкту в [Telegram](https://t.me/david1799) чи на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
