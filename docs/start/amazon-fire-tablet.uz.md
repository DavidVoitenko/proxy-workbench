---
layout: guide
lang: uz
title: "Amazon Fire planshetida VPN"
description: "Fire planshetingiz Fire OS 7 yoki undan yangi versiyada ishlashini tekshiring, keyin Workbench VPN o‘rnating yoki Wi-Fi proksidan foydalaning."
entrance: open
order: 3.7
---

# Amazon Fire planshetida VPN

[English](amazon-fire-tablet.md)

Amazon Fire planshetlarida Google Play yo‘q, eski Fire OS versiyalari esa Workbench VPN (Android ilovasi) uchun eskirgan.

## Fire OS versiyasini tekshiring

Fire OS versiyasini ko‘rish uchun **Settings → Device Options → System Updates** bo‘limini oching ([Amazon planshet modellari ro‘yxati](https://developer.amazon.com/docs/device-specs/ft-identify-tablet-devices)ga qarang):

- [Fire OS 8](https://developer.amazon.com/docs/fire-tablets/fire-os-8) (Android 11, API 30 asosida) Android versiya talabiga javob beradi. Masalan: Fire 7 (12-avlod, 2022), Fire HD 8 (12-avlod, 2022 va 2024), Fire HD 10 (13-avlod, 2023) va Fire Max 11 (13-avlod, 2023).
- [Fire OS 7](https://developer.amazon.com/docs/fire-tablets/fire-os-7) (Android 9 asosida) ham mos keladi.
- Fire OS 6 (Android 7.1 asosida) yoki undan eski: Workbench VPN Android 8 yoki undan yangisini talab qiladi va o‘rnatilmaydi. [Telefon](share-from-phone.uz.md) yoki [kompyuter](tv-console-router.uz.md#old-phone)dan Wi-Fi proksi yoxud [marshrutizator](home-router.uz.md)dan foydalaning.

## Fire OS 7+ ga Android ilovasini o‘rnating

1. Planshetda Silk Browser’ni oching, [yuklab olish sahifasiga](https://proxyworkbench.com/download.uz.html#android) o‘ting va `ARM64` `.apk` faylini yuklab oling. O‘rnatishni rad etsa, `ARMv7` ni sinab ko‘ring.
2. **Settings → Security & Privacy → Apps from Unknown Sources** (yoki Install unknown apps) bo‘limini oching.
3. Silk Browser’ga (yoki `.apk` faylini ochadigan Files ilovasiga) ilovalar o‘rnatishga ruxsat bering.
4. Yuklab olingan `.apk` faylini oching va **Install**ni bosing.
5. 2-bosqichdagi sozlamaga qayting va ruxsatni yana o‘chirib qo‘ying.
6. Workbench VPN’ni oching, **Boshlash**, keyin **Ulanish**ni bosing va VPN ruxsatini tasdiqlang.

Bepul serverlar begonalarga tegishli bo‘lib, ular qaysi saytlarni ochganingizni ko‘rishi mumkin. Ularda bank ilovalari va parollardan foydalanmang ([Bu qanchalik xavfsiz?](is-it-safe.uz.md)).

## Ishlamasa

- **“Paketni tahlil qilishda muammo yuz berdi.”** Ko‘pincha planshetda Fire OS 6 yoki undan eski (Android 7.1 yoki eski) versiya o‘rnatilgan, yoxud yuklash tugallanmagan. Faylni o‘chiring va avval Fire OS versiyasini tekshiring.
- Arxitektura xatosi. Xuddi shu yuklab olish sahifasidan `ARMv7` `.apk` faylini sinab ko‘ring.
- Noma’lum dasturchi haqida ogohlantirish. Amazon Appstore tashqarisida bu odatiy hol. Agar ogohlantirishda zararli dastur yoki virus tilga olinsa, to‘xtang va xavfsizlik tekshiruvlarini o‘chirmang.
- Boshqa variant kerak. VPNni [kompyuter](tv-console-router.uz.md#old-phone) yoki [Android telefon](share-from-phone.uz.md)dan Wi-Fi proksi orqali ulashing.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
