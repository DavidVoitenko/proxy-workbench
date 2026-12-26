---
layout: guide
lang: uz
title: "Chromebook’da VPN: proksi yoki Android ilovasi"
description: "Chromebook’ni telefon yoki kompyuter proksisi orqali ulang yoki boshqarilmaydigan qurilmada Linux va ADB orqali Workbench VPN o‘rnating."
entrance: open
order: 3.6
---

# Chromebook’da VPN: proksi yoki Android ilovasi

[English](chromebook.md)

Chromebook’da VPN kerak, lekin ChromeOS `.apk` fayllarni Android telefon kabi oddiy bosish bilan o‘rnatmaydi.

## Eng oddiy yo‘l: telefon yoki kompyuterdan proksi

Linux yoki dasturchi tugmalari kerak emas ([ChromeOS Wi-Fi sozlamalari](https://support.google.com/chromebook/answer/1047420)):

1. Xuddi shu Wi-Fi tarmog‘ida (mehmon tarmog‘i emas) [Android telefon](share-from-phone.uz.md) yoki [kompyuter](tv-console-router.uz.md)dan ulashishni yoqing.
2. Chromebook’da o‘ng pastdagi soatga bosing → Settings → Network → Wi-Fi → tarmog‘ingiz nomi.
3. Proxy bo‘limini oching, Manual proxy configuration ni tanlang va Use the same proxy for all protocols ni yoqing (yoki taklif qilinsa `/proxy.pac` havolasini joylang).
4. Android telefon yoki kompyuterda ko‘rsatilgan **Manzil** va **Port**ni kiriting, login va parolni bo‘sh qoldiring.
5. Biror saytni oching va Android telefon yoki kompyuterda **Ha, ruxsat berish**ni bosing.

Ishingiz tugagach, Proxy ni yana Direct internet connection ga qaytaring, aks holda Chromebook’da internet yo‘qoladi. Faqat proksidan foydalanadigan ilovalar trafikni u orqali yuboradi.

## Android ilovasini Linux va ADB orqali o‘rnatish

[Android ilovalari](https://support.google.com/chromebook/answer/7021273) va [Linux](https://support.google.com/chromebook/answer/9145439)ni qo‘llab-quvvatlaydigan shaxsiy (boshqarilmaydigan) Chromebook’da Workbench VPN’ni [ADB orqali sozlash](https://chromeos.dev/en/android-environment/deploying-apps) yordamida o‘rnatishingiz mumkin:

ADB’ni yoqishdan oldin mahalliy fayllarning zaxira nusxasini oling. Uni keyin o‘chirish zavod sozlamalariga qaytarishni (Powerwash) talab qilishi mumkin.

1. Settings → Developers → Linux development environment ni oching va Turn on ni tanlang.
2. Linux development environment ostida Develop Android apps ni oching va ADB debugging ni yoqing. Chromebook qayta ishga tushadi.
3. [Yuklab olish sahifasi](https://proxyworkbench.com/download.uz.html#android)dan `.apk` faylni yuklab oling: Intel/AMD Chromebook uchun `x86-64`, ARM Chromebook uchun `ARM64` ni tanlang. Uni Linux files papkasiga saqlang.
4. Linux terminalida kerak bo‘lsa `adb` paketini o‘rnating. `adb connect arc` buyrug‘ini bajaring, so‘rovni tasdiqlang va `adb install filename.apk` buyrug‘ini ishga tushiring.
5. Ilovalar menyusidan Workbench VPN’ni oching, **Boshlash** va **Ulanish**ni bosing.

Maktab yoki ish Chromebook’lari ko‘pincha proksi o‘zgartirishni ham, ADB’ni ham bloklaydi.

## Ishlamasa

- ADB bandi yo‘q yoki faol emas. Boshqariladigan maktab yoki ish Chromebook’lari mahalliy ADB’ni o‘chiradi; ruxsat berilgan bo‘lsa proksi yo‘lini yoki [o‘z serveringiz bor routerni](home-router.uz.md) ishlating.
- Ilova o‘rnatilmayapti. Fayl protsessorga mosligiga ishonch hosil qiling (`x86-64` yoki `ARM64`).
- Maxfiylik haqida eslatma. Begonalarning bepul serverlari orqali parol kiritmang va bankingizni ochmang ([Bu qanchalik xavfsiz?](is-it-safe.uz.md)).

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
