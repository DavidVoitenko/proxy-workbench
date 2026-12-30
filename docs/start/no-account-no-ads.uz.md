---
layout: guide
lang: uz
title: "Ro‘yxatdan o‘tish, reklama va hujjatlarsiz VPN"
description: "Proxy Workbench hisob talab qilmaydi, reklama ko‘rsatmaydi va pasport, pochta yoki telefon so‘ramaydi. Qadamlar va nimalarni tekshirish kerak."
entrance: open
order: 4.2
---

# Ro‘yxatdan o‘tish, reklama va hujjatlarsiz VPN

[English](no-account-no-ads.md)

Proxy Workbench va **Workbench VPN** ro‘yxatdan o‘tishni talab qilmaydi, reklama ko‘rsatmaydi hamda hujjat, elektron pochta, telefon raqami, bank kartasi yoki yoshni tasdiqlashni so‘ramaydi. Ilovani yuklab oling, oching va **Connect** (Ulanish) tugmasini bosing.

Kompyuterdagi dastur hozircha o‘zbek tilida emas va inglizcha ko‘rsatiladi. Shuning uchun uning tugmalari nomi bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.uz.html">Proxy Workbench’ni yuklab olish</a></p>

## Ro‘yxatdan o‘tmasdan qanday ulanish mumkin

1. [Yuklab olish sahifasidan](https://proxyworkbench.com/download.uz.html) kompyuter uchun Proxy Workbench’ni yoki Android uchun **Workbench VPN**ni yuklab oling. Windows va Mac’da avval SHA-256 nazorat yig‘indisini tekshiring ([yuklab olish haqidagi ogohlantirishlar](../program/download-warnings.md#if-your-system-warns-about-a-download)).
2. Ilovani to‘g‘ridan-to‘g‘ri oching: unda ro‘yxatdan o‘tish oynasi, pochta formasi yoki to‘lov bosqichi yo‘q.
3. **Connect** (Ulanish) tugmasini bosing. Bepul serverlar haqidagi birinchi xabarni o‘qing, keyin **Got it, connect** (Tushundim, ulanish) tugmasini bosing (yoki ularni o‘tkazib yuborish uchun **Only without other people’s servers** (Faqat begonalar serverlarisiz)ni tanlang).
4. **You are connected** (Ulandingiz) yozuvini kuting (Android’da **Ulangan**). Ishingiz tugagach, **Disconnect** (Uzish) tugmasini bosing.

iPhone yoki iPad uchun [iPhone’da kompyutersiz bepul VPN](iphone-without-computer.uz.md) sahifasiga qarang. Kompyuter dasturini o‘rnatmasdan faqat brauzerda ishlash uchun [brauzer kengaytmasi](extension.uz.md)ga qarang.

## Bizda bu qanday ishlaydi

- **Hisob yo‘q.** Bizda foydalanuvchi profillari, loginlar va o‘z serverlarimiz yo‘q.
- **Reklama va kuzatuv yo‘q.** Bannerlar, reklama tarmoqlari, foydalanish statistikasi va avtomatik xato hisobotlari yo‘q. Ilova murojaat qiladigan barcha manzillar [Maxfiylik](../privacy.md) bo‘limida ko‘rsatilgan.
- **Hujjatlar kerak emas.** Pasport, ID karta, telefon raqami, elektron pochta yoki to‘lov usuli hech qachon so‘ralmaydi.
- **Ochiq kod va tekshirilgan fayllar.** Manba kodi ochiq (kompyuterda [AGPL-3.0-only](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE), Android’da [GPL-3.0](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE)) va relizlarda SHA-256 nazorat yig‘indisi bor.

## Har qanday bepul VPN’da nimalarni tekshirish kerak

- **Nima uchun bepul?** Server pul turadi. Ilova reklama, ko‘rish ma’lumotlarini sotish yoki pulli tariflardan daromad olish-olmasligini tekshiring. Proxy Workbench pulli serverlar yuritish o‘rniga begona serverlarning ochiq ro‘yxatlarini o‘qiydi.
- **Ilova ruxsatlari.** Android’da **Workbench VPN** faqat VPN ruxsatini, QR-kod uchun kamerani va o‘z yangilanishlarini so‘raydi ([ruxsatlar qo‘llanmasi](android-permissions.uz.md)).
- **Toza chiqish va nazorat.** VPN’ni osongina [o‘chirish yoki olib tashlash](turn-off-vpn.uz.md) hamda ishonch kerak bo‘lganda [o‘z serveringizga](own-server.uz.md) o‘tish imkonini beradigan ochiq kodli vositalarni tanlang.

## Nima uchun reklama va hisobsiz bepul?

Proxy Workbench ochiq kodli dastur bo‘lib, sizni begona serverlar va proksilarning ochiq ro‘yxatlari yoki o‘z kalitingiz orqali ulaydi. Unda obuna, reklama tarmog‘i va foydalanuvchi hisoblari yo‘q.

## Ro‘yxatdan o‘tmaslik meni ko‘rinmas qiladimi?

Yo‘q. Bepul serverni kim yuritayotgan bo‘lsa, u sizning IP-manzilingiz va ochgan saytlaringiz nomini baribir ko‘radi. Begonalarning serverlari orqali hech qachon parol kiritmang, onlayn bankka kirmang va hujjat yubormang ([Bu qanchalik xavfsiz?](is-it-safe.uz.md)).

## Telefonda ham hisobsiz ishlatsa bo‘ladimi?

Ha. Android 10 yoki undan yangisida yuklab olish sahifasidan **Workbench VPN**ni o‘rnating va profil ochmasdan bitta bosish bilan ulaning ([Android qo‘llanmasi](phone-android.uz.md)).

## Ishlamasa

- **Tizim imzosiz yuklama haqida ogohlantiradi.** Ochishdan oldin yuklab olish sahifasidagi SHA-256 ni solishtiring ([batafsil](../program/download-warnings.md#if-your-system-warns-about-a-download)).
- **Hech bir bepul server javob bermadi.** **Try again** (Qayta urinib ko‘rish) tugmasini bosing, boshqa mamlakatni sinang yoki [Ishlamayapti](it-does-not-work.uz.md) sahifasini o‘qing.
- **Bank yoki hisobga kirish kerak.** Bepul serverlar begonalarga tegishli; uning o‘rniga [o‘z serveringizdan](own-server.uz.md) foydalaning.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
