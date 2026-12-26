---
layout: guide
lang: uz
title: "Safardan oldin tayyorgarlik"
description: "Odatiy internetingiz hali ishlab turganda ilova, serverlar zaxirasi va oflayn fayllarni saqlab qo‘ying."
entrance: open
order: 35
---

# Safardan oldin tayyorgarlik

[English](before-a-trip.md)

Siz yuklab olish sahifasi yoki odatiy serverlar bloklanishi mumkin bo‘lgan safarga ketyapsiz, shuning uchun yo‘lga chiqishdan oldin ilova va ishlaydigan serverlarni tayyorlab qo‘yish kerak.

Kompyuterdagi dastur hozircha o‘zbek tilida emas va inglizcha ko‘rsatiladi. Shuning uchun uning tugmalari nomi bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

1. Oddiy internet hali ishlab turganda kompyuter va Android telefondagi Proxy Workbench ilovasini yangilang. [Yuklab olish sahifasidan](https://proxyworkbench.com/download.uz.html) o‘rnatuvchini fleshka yoki telefonga saqlang va [nazorat yig‘indisini solishtiring](../program/download-warnings.md).
2. **Internet → Country** (Mamlakat) bo‘limini oching (Android’da: **Mamlakatlar**), kerak bo‘lishi mumkin bo‘lgan bir nechta mamlakatni tekshiring va ilova avval ularni sinab ko‘rishi uchun ishlaydigan serverlarga yulduzcha qo‘ying ([Mamlakatni tanlash](choose-country.uz.md)).
3. Oddiy Wi-Fi tarmog‘ida zaxira yig‘ing: **All ways and settings → Find out why a site does not open** (Barcha usullar va sozlamalar → Sayt nega ochilmayotganini aniqlash) bo‘limini oching va **Prepare** (Tayyorlash) tugmasini bosing (Android’da: **Yopiq tarmoqlar** bo‘limida **Tayyorlash** tugmasini bosing). Ilova ishlaydigan serverlarni oldindan saqlab qo‘yadi ([Faqat ruxsat berilgan saytlar ochiladi](allowed-sites-only.uz.md)).
4. Agar o‘z serveringiz bo‘lsa, uni **I have my own proxy** (Menda o‘z proksim bor) bo‘limida qo‘shing va ulanishini tekshiring ([O‘z serveringizni ulang](i-have-a-key.uz.md)). Bepul serverlar paydo bo‘lib, yo‘qolib turadi, parollar va bank uchun xavfsiz emas.
5. **All ways and settings → Share the app → GitHub does not open? → Give it without internet → Make a file** (Barcha usullar va sozlamalar → Ilovani ulashish → GitHub ochilmayaptimi? → Internetsiz berish → Fayl yaratish) yo‘li bilan oflayn `.pwopen` zaxira faylini yarating va parolni qog‘ozga alohida yozib oling ([Ilovani internetsiz uzating](without-internet.uz.md)).
6. Kafe va mehmonxona Wi-Fi tarmoqlarida avtomatik himoya kerak bo‘lsa, **All ways and settings → Unfamiliar networks** (Barcha usullar va sozlamalar → Notanish tarmoqlar) bo‘limini ochib, **Turn the VPN on in networks I have not marked as mine** (Men o‘zimniki deb belgilamagan tarmoqlarda VPN’ni yoqish) bandini yoqing. Safardan oldin mahalliy qoidalarni tekshiring ([Siz yashaydigan joyda VPN qonuniymi?](is-vpn-legal.uz.md)).

Proxy Workbench hozircha tanlangan mamlakat uchun bir bosishda safar to‘plamini yaratmaydi, shuning uchun bu qadamlar o‘sha qismlarni qo‘lda yig‘adi.

## Ishlamasa

- **Zaxira bo‘sh yoki eskirgan.** Yo‘lga chiqishdan oldin oddiy Wi-Fi’da **Prepare** (Tayyorlash) tugmasini yana bosing va bepul serverlardan foydalanmoqchi bo‘lsangiz, ularga bir marta ruxsat bering.
- **Yetib borganingizdan keyin yuklab olish sahifasi ochilmayapti.** Ilovani fleshka yoki `.pwopen` faylidan o‘rnating yoxud uni ikkinchi qurilmadan Wi-Fi orqali ulashing ([Ilovani internetsiz uzating](without-internet.uz.md)).
- **Safar manzilida VPN cheklangan.** Avval mahalliy qonunlarni tekshiring va talab qilingan joyda ilovani o‘chirib qo‘ying ([Siz yashaydigan joyda VPN qonuniymi?](is-vpn-legal.uz.md)).

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
