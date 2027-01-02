---
layout: guide
lang: uz
title: "Fire TV Stick: VPN ilovamizni o‘rnatish"
description: "Workbench VPN’ni Fire OS 7 yoki undan yangi Fire TV’ga o‘rnating, pult bilan ishlating va o‘chiring."
entrance: open
order: 20.6
---

# Fire TV Stick: VPN ilovamizni o‘rnatish

[English](fire-tv.md)

**Kerakli tugma: Ulanish**

## Fire TV’imga tushadimi

Settings → My Fire TV (yoki Device & Software) → About bo‘limini oching va tizim versiyasini toping.

- **Fire OS 7 yoki undan yangi:** ilovani o‘rnatish mumkin. [Amazon ro‘yxatiga](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html) ko‘ra bular qatoriga Fire TV Stick 4K (2023), 4K Max (2023) va 4K Plus (2025) kiradi. Bunga 3-avlod Stick, Stick Lite va birinchi 4K Max kiradi.
- **Fire OS 6 yoki eskiroq:** o‘rnatilmaydi, chunki ilovamizga Android 8 kerak, [Fire OS 6 esa Android 7.1 asosida](https://developer.amazon.com/docs/fire-tv/fire-os-overview.html).
- **Vega OS:** Android faylimiz u yerga o‘rnatilmaydi. Bunday qurilmalar, masalan, 4K Select va 2026-yilgi stiklar, [ro‘yxatga](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html) qarang.

Tushmasa, kompyuterdan HDMI kabeli yoki [o‘z serveringiz bor routerdan](tv-console-router.uz.md#tajribali-foydalanuvchilar-uchun-router) foydalaning.

## Android ilovamizni o‘rnatish

1. Settings → My Fire TV → About bo‘limini oching, qurilma nomini tanlang va o‘rtadagi tugmani 7 marta bosing. Developer Options paydo bo‘ladi.
2. Amazon Appstore’da manzil bo‘yicha fayl yuklab oladigan ilovani, masalan Downloader’ni o‘rnating.
3. Developer Options’da shu ilova uchun [noma’lum manbalardan ilova o‘rnatishga ruxsat bering](https://developer.amazon.com/docs/fire-tv/connecting-adb-to-device.html) (Apps from Unknown Sources yoki Install unknown apps).
4. Unda [yuklab olish sahifasini](https://proxyworkbench.com/download.uz.html) oching va `android-armv7.apk` faylini oling ([qaysi fayl](../phone/personal-vpn-android.md#which-file-to-take)). Fire TV uni rad etsa, `android-arm64.apk` ni oling.
5. Uni o‘rnating, **Workbench VPN**ni oching va 3-qadamdagi ruxsatni yana o‘chirib qo‘ying.
6. **Ulanish** tugmasini bosing, **Tushundim, ulanish** (begonalar serverlari ham) yoki **Begonalar serverlarisiz**ni tanlang va VPN so‘roviga rozi bo‘ling.

Begonalar serverlari orqali parol kiritmang va bankingizni ochmang.

## Android ilovamizda pult

- Strelkalar yorqin ramkani suradi, o‘rtadagi tugma bosadi, Back oldingi sahifaga qaytaradi.
- **Bosh sahifa**, **Mamlakatlar** va **Yana** bo‘limlariga o‘tish uchun oxirgi qator ostidan pastga bosing.
- Televizorda kamera yo‘q: u yerda o‘z serveringizning QR-kodini skanerlab bo‘lmaydi.
- Ilova Android ruxsat oynasini ko‘rsatmaganini aytsa, VPN ishga tusha olmaydi. Doimiy yoqilgan boshqa VPN’ni o‘chiring; yordam bermasa, kabel yoki routerdan foydalaning.

## Ilovani o‘chirish

**Uzish** tugmasini bosing, keyin Fire TV’da Settings → Applications → Manage Installed Applications → Workbench VPN → [Uninstall](https://www.amazon.com/gp/help/customer/display.html?nodeId=G45H7PUWXUSTAY48) ni oching.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
