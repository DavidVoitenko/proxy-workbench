---
layout: guide
lang: uz
title: "Proxy Workbench orqali Spotify"
description: "Kompyuterdagi Spotify’ga mahalliy proksi manzilini kiriting yoki Spotify’ni Android’da ulang."
entrance: open
order: 25
---

# Proxy Workbench orqali Spotify

[English](spotify.md)

Tarmog‘ingizda Spotify ochilmayapti yoki Proxy Workbench’dan faqat kompyuterdagi Spotify dasturi foydalanishini xohlaysiz.

## Kompyuterda

Kompyuterdagi dastur hozircha o‘zbek tilida emas va inglizcha ko‘rsatiladi. Shuning uchun uning tugmalari nomi bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

1. Proxy Workbench’ni oching va chap tomondan **Internet**ni tanlang. Ilova hali yo‘qmi? [Yuklab oling](https://proxyworkbench.com/download.uz.html) va [xavfsiz oching](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **All ways and settings** (Barcha usullar va sozlamalar), keyin **Choose which sites go through the connection** (Ulanish orqali qaysi saytlar o‘tishini tanlash)ni bosing.
3. **Only programs that I set up myself** (Faqat o‘zim sozlaydigan dasturlar)ni tanlang va **Save** (Saqlash)ni bosing (boshqa ilovalarga ham VPN kerak bo‘lsa, oddiy rejimni qoldiring; [Bitta dastur VPN orqali](one-program.uz.md)ga qarang).
4. Kerak bo‘lsa **Country** (Mamlakat)ni tanlang. **Connect** (Ulanish)ni bosing. Boshqa dasturlar odatdagi ulanishini saqlab qoladi va manzilingizni ko‘rsatishi mumkin.
5. **Details** (Batafsil)ni oching va **Local address** (Mahalliy manzil)ni (`127.0.0.1` va port raqamini) nusxalang.
6. Kompyuterdagi Spotify dasturida profil menyusi → Settings bo‘limini oching, Proxy settings qismigacha tushing, HTTP yoki SOCKS5 ni tanlang, `127.0.0.1` va o‘sha portni kiriting, keyin Spotify’ni qayta ishga tushiring.

## Android telefonda

Android’dagi Spotify’da proksi maydoni yo‘q. [Workbench VPN](phone-android.uz.md)ni oching, **Mamlakatlar** bo‘limidan qo‘llab-quvvatlanadigan mamlakatni tanlang va **Ulanish**ni bosing.

## Spotify qoidalarida nima deyilgan

[Spotify Abuse Detection](https://support.spotify.com/us/article/abuse-detection/) sahifasida VPN yoki proksi himoya xatosini keltirib chiqarishi mumkinligi va ularni o‘chirish so‘ralishi yozilgan. Hisobingiz mamlakati ro‘yxatdan o‘tgan joyingiz va to‘lov usulingizga bog‘langan ([Spotify mamlakat yoki hudud sozlamalari](https://support.spotify.com/us/article/country-region-settings/)). Bepul ommaviy serverlar orqali Spotify parolingiz yoki to‘lov kartangiz ma’lumotlarini kiritmang ([Bu qanchalik xavfsiz?](is-it-safe.uz.md)).

## Ishlamasa

- Spotify so‘rovni bajara olmasligini aytyapti. **Another server** (Boshqa server)ni bosing yoki umumiy manzil belgilangan bo‘lsa, [o‘z proksingiz](own-proxy.uz.md)ni sinab ko‘ring.
- Proksi bo‘limi yo‘q yoki ishlamayapti. Spotify proksisini No Proxy yoki Auto-detect holatiga qaytaring, keyin Proxy Workbench’da **Everything** (Hammasi)ni tanlab, **Entire computer** (Butun kompyuter)ni yoqing ([VPN orqali nimalar o‘tishini tanlang](whole-computer.uz.md)).
- Proxy Workbench’ni yopganingizdan keyin Spotify ishlamay qoldi. Dastur ishlamayotganda Spotify proksi sozlamalarini Auto-detect yoki No Proxy holatiga qaytaring.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
