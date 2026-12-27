---
layout: guide
lang: uz
title: "Mehmonxona, kafe yoki aeroport Wi-Fi tarmog‘i"
description: "Avval Wi-Fi kirish sahifasidan o‘ting, keyin Proxy Workbench o‘zi ulanishiga qo‘yib bering."
entrance: open
order: 36
---

# Mehmonxona, kafe yoki aeroport Wi-Fi tarmog‘i

[English](hotel-wifi.md)

Mehmonxona, kafe yoki aeroport Wi-Fi tarmog‘i avval o‘z sahifasida kirishingizni so‘raydi, VPN esa o‘sha sahifani bloklashi yoki ulanish paytida to‘xtab qolishi mumkin.

Kompyuterdagi dastur hozircha o‘zbek tilida emas va inglizcha ko‘rsatiladi. Shuning uchun uning tugmalari nomi bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

1. Mehmonxona yoki kafe Wi-Fi tarmog‘iga ulaning, keyin Proxy Workbench’ni oching. Kompyuterda **Internet → Connect** (Ulanish) tugmasiga o‘ting; Android’da **Ulanish** tugmasini bosing.
2. Ilova tarmoq avval kirishni so‘rayotganini aytganda: kompyuterda Wi-Fi kirish sahifasi chiqishi uchun brauzerda istalgan oddiy saytni oching. Android’da **Kirish sahifasini ochish** (yoki **Kirish**) tugmasini bosing: VPN’ni faqat o‘sha kirish sahifasi chetlab o‘tadi, boshqa ilovalaringiz esa himoyada qoladi.
3. Kirishni tugating (xona raqami, kirish kodi yoki rozilik tugmasi) va kirish sahifasini yoping.
4. Bir necha soniya kuting. Kompyuterda qidiruv o‘zi davom etadi (ilova 30 daqiqagacha kutadi). Android’da ham kirganingizdan keyin qidiruv o‘zi boshlanadi.
5. Keyingi safarlar uchun kompyuterda **All ways and settings → Unfamiliar networks** (Barcha usullar va sozlamalar → Notanish tarmoqlar) bo‘limini oching, uydagi Wi-Fi tarmog‘ini **This network is mine** (Bu tarmoq meniki) deb belgilang va **Turn the VPN on in networks I have not marked as mine** (Men o‘zimniki deb belgilamagan tarmoqlarda VPN’ni yoqish) bandini yoqing. Yangi tarmoqdagi dastlabki soniyalar baribir VPN’siz o‘tadi.

Agar **Always hide my address** (Manzilimni doim yashirish), **Double** (Ikki karra) himoya yoki Tor yoqilgan bo‘lsa, internet ulanmaguncha yopiq turadi. Avval **Disconnect** (Uzish) tugmasini bosing, Wi-Fi sahifasida kiring, keyin yana **Connect** (Ulanish) tugmasini bosing ([Ulanish haqida hamma narsa](../vpn/connection-control.md)).

Ommaviy Wi-Fi tarmog‘ida begonalarning bepul serverlari orqali hech qachon parol kiritmang va bankingizni ochmang ([Bu qanchalik xavfsiz?](is-it-safe.uz.md)).

## Ishlamasa

- **Kirish sahifasi ochilmayapti.** **Disconnect** (Uzish) tugmasini bosing, kirish oynasi chiqishi uchun brauzerda oddiy saytni oching, kirishni tugating va yana **Connect** (Ulanish) tugmasini bosing.
- **Kirganingizdan keyin ham ulanish yo‘q.** Biroz kutib **Try again** (Qayta urinib ko‘ring) tugmasini bosing yoki mehmonxona Wi-Fi tarmog‘i VPN portlarini bloklayaptimi, tekshiring ([Ulangan, lekin hech narsa ochilmayapti](connected-but-nothing-opens.uz.md)).
- **Ilova davom ettirishni so‘ramayapti.** Kirayotgan paytda Proxy Workbench’ni ochiq qoldiring. Agar u baribir harakatsiz tursa, **Connect** (Ulanish) tugmasini qo‘lda bosing.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
