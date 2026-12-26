---
layout: guide
lang: uk
title: "Safari на Mac через Proxy Workbench"
description: "Спрямуйте Safari через Proxy Workbench за допомогою системного проксі macOS, без розширення для браузера."
entrance: open
order: 41
---

# Safari на Mac через Proxy Workbench

[English](safari-mac.md)

Ви користуєтеся Safari на Mac і хочете пустити його через Proxy Workbench, бо наше розширення працює в Chrome і Firefox, а не в Safari.

1. Відкрийте Proxy Workbench на Mac, ліворуч виберіть **Інтернет** і натисніть **Підключити**.
2. Дочекайтеся напису **Ви підключені** або **Увімкнено, без сервера**. У стандартному режимі **Браузер і більшість програм** Proxy Workbench задає проксі HTTP і HTTPS для активної мережі macOS, і Safari використовує його автоматично ([налаштування проксі Apple](https://support.apple.com/guide/mac-help/mchlp2591/mac)).
3. Якщо macOS попросить пароль адміністратора для зміни мережевих налаштувань проксі, підтвердьте запит у системному вікні.
4. Відкрийте Safari й перевірте, яку адресу бачать сайти ([Перевірити швидкість та адресу](check-connection.uk.md)). Коли застосунок показує **Увімкнено, без сервера**, сайти все одно бачать вашу власну адресу.
5. Коли закінчите, натисніть **Відключити** в застосунку або в рядку меню Mac біля годинника. Proxy Workbench поверне попередні налаштування проксі macOS.

Не вводьте паролі й не відкривайте банк через чужі безкоштовні сервери ([Наскільки це безпечно?](is-it-safe.uk.md)).

## Якщо не вийшло

- **Safari ігнорує проксі або показує стару країну.** Перевірте [Приватне реле iCloud](https://support.apple.com/en-us/102602) у **Системні параметри → Обліковий запис Apple → iCloud → Приватне реле** й призупиніть його на час роботи з Proxy Workbench або ввімкніть [**Увесь комп’ютер**](whole-computer.uk.md).
- **Хочете перевірити, що застосувала macOS.** У Safari відкрийте **Safari → Settings → Advanced → Proxies → Change Settings** ([Apple](https://support.apple.com/guide/mac-help/mchlp2591/mac)).
- **Уже ввімкнено інший VPN.** Вимкніть його або виконайте кроки з розділу [Залишити інший VPN увімкненим під час перегляду сайтів](../vpn/connection-control.md#keep-another-vpn-on-while-browsing).
- **Немає інтернету після збою.** Відкрийте Proxy Workbench знову, щоб він відновив налаштування, або перегляньте [Як повернути інтернет після VPN](fix-internet.uk.md).

Щось не працює? Запитайте ШІ або напишіть проєкту в [Telegram](https://t.me/david1799) чи на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
