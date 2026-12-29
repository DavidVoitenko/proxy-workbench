---
layout: guide
lang: uk
title: "VPN на iPhone через Telegram"
description: "Залиште «Усі країни» або виберіть одну. Підтвердьте імпорт у sing-box. Виберіть новий профіль у sing-box, увімкніть VPN і натисніть «Дозволити». Натисніть «Перевірити VPN» на цій сторінці, щоб дізнатися, яку країну бачать сайти."
entrance: open
order: 14.8
---

# VPN на iPhone через Telegram

[Telegram · @ProxyWorkbenchBot](https://t.me/ProxyWorkbenchBot)

[English](iphone-telegram.md)

Відкрийте [Mini App](https://t.me/ProxyWorkbenchBot?startapp) або надішліть `/start` у приватному чаті боту **@ProxyWorkbenchBot**. Якщо Telegram недоступний, скористайтеся Safari.

[Безкоштовний VPN для iPhone](https://proxyworkbench.com/iphone.uk.html) · [VPN на iPhone, який сам змінює сервери](iphone-auto-switch.uk.md) · [Безкоштовний проксі для Telegram, який працює](free-telegram-proxy.uk.md)

## VPN на iPhone

[Mini App · Налаштувати VPN](https://t.me/ProxyWorkbenchBot?startapp) · `/start` → iPhone · `/iphone`

1. **Установити застосунок** · [Установити sing-box з App Store](https://apps.apple.com/app/id6785326793)
2. **Виберіть країну** (`/country`) → **Додати в sing-box** → Safari.
3. Залиште **Усі країни** або натисніть **Вибрати країну**. Натисніть **Додати в sing-box**, потім **Відкрити** й підтвердьте імпорт. У sing-box натисніть **Import**, потім **Create**.
4. Першого разу натисніть у sing-box **Install Network Extension**, потім **Дозволити** і введіть код-пароль iPhone. Виберіть новий профіль і натисніть ▶︎. На сторінці налаштування натисніть **Перевірити VPN**.

Вимкніть VPN у sing-box. Якщо він знову підключиться, вимкніть підключення на вимогу в налаштуваннях VPN.

QR. На іншому телефоні відскануйте код у застосунку VPN. Бот показує, скільки серверів відповіли в усьому списку. До профілю входить лише частина.

- Усі країни · `iphone.json`
- Виберіть країну · `servers/CC.json`
- Перевірено · Список не оновлювався понад добу. Натисніть «Оновити список», потім оновіть профіль у sing-box.

**Не працює?** Оновіть список серверів, виберіть іншу країну й повторіть перевірку. [Не працює: що робити](it-does-not-work.uk.md) · [Безкоштовний VPN на iPhone без комп’ютера](iphone-without-computer.uk.md)

`/iphone` · `/android` · `/desktop` · `/country` · `/proxy` · `/check` · `/help` · `/share`

## Telegram · `/start …` · `/stop`

Особистому боту надішліть `/start`, пробіл і одноразовий код запрошення. Посилання проходить через Telegram і містить ключ. Не пересилайте його. Бот працює до 8 годин, поки комп’ютер власника ввімкнено. Команда `/stop` припиняє видачу нових посилань. Відкликати отриманий ключ може лише власник.

[Proxy Workbench · Telegram (EN/RU)](../../packaging/community/telegram-bot.md)

Цими безкоштовними серверами керують сторонні люди. Вони бачать, які сайти ви відкриваєте. Не вводьте паролів і не заходьте в інтернет-банкінг через ці сервери. Ми не керуємо цими застосунками. Бот працює на серверах Telegram і не веде журнал переписки; для відповіді він використовує номер чату й мову та на хвилину рахує запити. Mini App завантажує скрипт Telegram (`telegram.org`) і списки серверів з GitHub; Cloudflare бачить вашу IP-адресу лише після натискання **Перевірити VPN**.

Щось не працює? Запитайте ШІ або напишіть проєкту в [Telegram](https://t.me/david1799) чи на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
