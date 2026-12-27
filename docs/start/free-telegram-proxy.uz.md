---
layout: guide
lang: uz
title: "Telegram uchun ishlaydigan bepul proksi"
description: "Begona serverlarsiz mahalliy ko‘prik, har 3 soatda tekshiriladigan bepul SOCKS5 proksilari yoki bitta tugmali VPN bilan Telegramni ishga tushiring."
entrance: open
order: 7.5
---

# Telegram uchun ishlaydigan bepul proksi

[English](free-telegram-proxy.md)

Proxy Workbench’da uchta yo‘l bor: kompyuterda begona serversiz mahalliy ko‘prik, [serverlar sahifasi](https://proxyworkbench.com/servers.uz.html#links-proxies) yoki ilovadan olingan tekshirilgan bepul SOCKS5 proksilari, yoxud bitta tugmali to‘liq VPN.

**Kerakli tugma: Turn on for Telegram (Telegram uchun yoqish)**

## 1. Kompyuterdagi mahalliy ko‘prik (begona serversiz)

Kompyuterda xabar almashish uchun eng qulay yo‘l, trafik begonalarning serverlari orqali o‘tmaydi:

Kompyuterdagi dastur hozircha o‘zbek tilida mavjud emas va inglizcha ko‘rsatiladi. Shuning uchun uning tugmalari nomi bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

1. Proxy Workbench’ni oching va **Internet**ni tanlang.
2. **All ways and settings → Free ways: without a server, Telegram → Telegram** (Barcha usullar va sozlamalar → Bepul usullar: serversiz, Telegram → Telegram) bo‘limini oching.
3. **Turn on for Telegram** (Telegram uchun yoqish), keyin **Open in Telegram** (Telegram’da ochish)ni bosing.
4. Telegram’da **Connect Proxy** (`127.0.0.1`) tugmasini bosing. Yozishayotganingizda Proxy Workbench’ni yopmang.

To‘liq qadamlar va keyinroq o‘chirish yo‘li: [Telegramni qaytarish](telegram.uz.md).

## 2. Tekshirilgan bepul SOCKS5 proksilari

- **Jonli sahifadan:** [servers.uz.html](https://proxyworkbench.com/servers.uz.html#links-proxies) sahifasini oching va `proxies/socks5.txt` faylini nusxalang (GitHub tekshiruvlari uni har 3 soatda yangilaydi; GitHub ochilmasa, **oyna** havolasidan foydalaning). Manzilni Telegram proksi sozlamalariga joylang.
- **Kompyuter ilovasida:** **Check → More settings** (Tekshirish → Ko‘proq sozlamalar)ni tanlang, **What do you need?** (Sizga nima kerak?) ostidan **Telegram web page** (Telegram veb-sahifasi)ni belgilang va **Find** (Topish) tugmasini bosing. Ishlaydigan manzillar ro‘yxatini olish uchun **Copy** (Nusxalash)ni bosing yoki **Gateway** (Shlyuz, `127.0.0.1:8899`)ni yoqib, **Open in Telegram Desktop** (Telegram Desktop’da ochish)ni bosing. Qarang: [Bepul proksilarni topish](find-free-proxies.uz.md) va [Dasturim uchun bitta manzil](one-address.uz.md).
- **Android telefonda:** **Workbench VPN** ilovasida **Yana → Bepul proksilar → Proksi topish** bo‘limini oching, **SOCKS5** bo‘yicha saralang, manzilni nusxalang va Telegram proksi sozlamalariga joylang.

## Telegram uchun bepul proksilar haqida ochiqchasiga

- **Ovozli va video qo‘ng‘iroqlar:** **Telegram web page** tekshiruvi qo‘ng‘iroqlarni emas, faqat ochiq veb-sahifani tekshiradi. Ko‘pchilik bepul SOCKS5 proksilari va mahalliy shlyuz UDP o‘tkazmaydi. Qo‘ng‘iroqlar uchun bitta tugma bilan ulaning va [**Entire computer** (Butun kompyuter)](whole-computer.uz.md) rejimini yoqing (yoki Android’da UDP o‘tkazadigan server bilan **Workbench VPN**dan foydalaning).
- **Qisqa muddat ishlashi:** bepul proksilar tez ishlamay qoladi. Foydalanishdan oldin ularni qayta tekshiring.
- **Xavfsizlik:** bepul proksilarni begona odamlar yuritadi. Proxy Workbench hech qachon Telegram kirish kodingiz yoki parolingizni so‘ramaydi ([Telegram FAQ](https://telegram.org/faq)). Xabarlaringizni Telegram odatdagidek o‘zi shifrlaydi.
- **O‘z proksilaringiz:** o‘zingizning SOCKS5 yoki MTProto ro‘yxatingiz bo‘lsa, [shaxsiy SOCKS5 va MTProto sozlamalarini ko‘chirish](../gateway/telegram-profile.md) qo‘llanmasiga qarang.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
