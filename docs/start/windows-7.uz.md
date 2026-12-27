---
layout: guide
lang: uz
title: "Windows 7: yangiroq kompyuterdan VPN ulashish"
description: "Windows 7 kompyuteridagi brauzer trafikini uydagi yangiroq kompyuterda ishlayotgan Proxy Workbench orqali yuboring."
entrance: open
order: 40
---

# Windows 7: yangiroq kompyuterdan VPN ulashish

[English](windows-7.md)

Proxy Workbench Windows 7’da ishlamaydi, shuning uchun eskiroq Windows 7 kompyuteri bitta uy tarmog‘idagi yangiroq kompyuter VPN’idan foydalanishi mumkin.

Kompyuterdagi dastur hozircha o‘zbek tilida emas va inglizcha ko‘rsatiladi. Shuning uchun uning tugmalari nomi bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

1. Shu uy tarmog‘idagi yangiroq Windows, macOS yoki Linux kompyuterida Proxy Workbench’ni oching, **Internet** bo‘limiga o‘ting va **Connect** (Ulanish) tugmasini bosing.
2. **All ways and settings → Connect a phone, a TV, a console or a router → TV and console → Console, or a TV with a proxy setting** (Barcha usullar va sozlamalar → Telefon, televizor, konsol yoki routerni ulash → Televizor va konsol → Konsol yoki proksi sozlamasi bor televizor) bo‘limini oching, so‘ng **Show the address and the port** (Manzil va portni ko‘rsatish) tugmasini bosing. **Address** (Manzil) va **Port** (odatda `8888`, `8080` yoki `3128`)ni yozib oling.
3. Windows 7 kompyuterini shu uy routeriga ulang (Wi-Fi yoki kabel orqali, mehmon tarmog‘iga emas).
4. Windows 7’da **Control Panel → Network and Internet → Internet Options → Connections → LAN settings** bo‘limini oching.
5. **Use a proxy server for your LAN** katakchasini belgilang, yangiroq kompyuterdagi **Address** (Manzil) va **Port**ni yozing, **Bypass proxy server for local addresses** katakchasini belgilang va **OK** tugmasini ikki marta bosing.
6. Windows 7’da biror veb-sahifani oching (birinchi marta ochilmasligi mumkin), yangiroq kompyuterda **Yes, allow** (Ha, ruxsat berish) tugmasini bosing va sahifani yangilang.

[Microsoft Windows 7 uchun xavfsizlik yangilanishlarini 2020-yil yanvarida to‘xtatgan](https://learn.microsoft.com/en-us/lifecycle/products/windows-7). Windows 7’dan onlayn banking, pochta parollari yoki muhim hisoblar uchun foydalanmang va begonalarning bepul serverlari orqali login yubormang ([Bu xavfsizmi?](is-it-safe.uz.md)).

Ayrim dasturlar Windows LAN proksi sozlamalarini e’tiborsiz qoldiradi. Firefox’da **Use system proxy settings**ni tanlang yoki o‘sha manzil va portni kiriting. Yangiroq kompyuter o‘chirilganda yoki ulashish to‘xtatilganda, Windows 7 yana internetga chiqishi uchun **Use a proxy server for your LAN** belgisini olib tashlang.

## Ishlamasa

- **Yangiroq kompyuter ruxsat so‘ramaydi.** Ikkala kompyuter ham bitta oddiy (mehmon bo‘lmagan) tarmoqda ekanini tekshiring. Agar yangiroq kompyuterning xavfsizlik devori kiruvchi ulanishlar haqida so‘rasa, ruxsat bering.
- **Avval ishladi, qayta yoqqandan keyin to‘xtadi.** Router yangiroq kompyuterga yangi manzil bergan bo‘lishi mumkin. Sahifani tekshirib, Windows 7’da manzilni yangilang.
- **To‘xtatgandan keyin internet yo‘q.** Windows 7’dagi **LAN settings** oynasida **Use a proxy server for your LAN** belgisini olib tashlang.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
