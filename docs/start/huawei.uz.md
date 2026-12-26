---
layout: guide
lang: uz
title: "Huawei telefon yoki planshetda VPN"
description: "Workbench VPN o‘rnatish yoki proksidan foydalanish uchun Huawei qurilmangizda EMUI/HarmonyOS 2-4 yoki HarmonyOS NEXT (5+) ekanini tekshiring."
entrance: open
order: 2.3
---

# Huawei telefon yoki planshetda VPN

[English](huawei.md)

Siz Huawei qurilmangizga Workbench VPN o‘rnatmoqchisiz, lekin `.apk` fayli o‘rnatiladimi yoki kompyuter proksisi kerak bo‘ladimi, noaniq.

## Android mosligini tekshiring

Settings → About phone bo‘limini tekshiring ([Huawei yordam](https://consumer.huawei.com/en/support/) va [Huawei Developers](https://developer.huawei.com/consumer/en/) ga qarang):

| Tizim versiyasi | Workbench VPN ishlaydimi? | Nima qilish kerak |
| --- | --- | --- |
| EMUI 10 dan 14 gacha | Agar qurilma Android 10 yoki undan yangisini qo‘llab-quvvatlasa | Quyida Workbench VPN’ni to‘g‘ridan-to‘g‘ri o‘rnating |
| Android ilovalarini qo‘llaydigan HarmonyOS 2 dan 4 gacha | Agar qurilma Android 10 yoki undan yangisini qo‘llab-quvvatlasa | Quyida Workbench VPN’ni to‘g‘ridan-to‘g‘ri o‘rnating |
| EMUI 9 yoki eskiroq (Android 9 yoki eskiroq) | Yo‘q | [Kompyuter](tv-console-router.uz.md#old-phone) yoki [boshqa telefon](share-from-phone.uz.md)dan Wi-Fi proksisidan foydalaning |
| HarmonyOS NEXT / HarmonyOS 5+ | Yo‘q | Android `.apk` fayllarini ishga tushirmaydi; [kompyuter](tv-console-router.uz.md), [boshqa telefon](share-from-phone.uz.md) yoki [router](home-router.uz.md)dan proksi ishlating |

## EMUI 10+ yoki HarmonyOS 2-4 (Android) ga o‘rnatish

1. [Yuklab olish sahifasini](https://proxyworkbench.com/download.uz.html#android) oching va `ARM64` `.apk` faylini yuklab oling.
2. Settings → Security (yoki Security & privacy) → More settings → Install apps from external sources bo‘limini oching va brauzeringizga ruxsat bering.
3. Yuklab olingan `.apk` faylini oching. Agar HarmonyOS App Guard ilova AppGallery’dan emasligi haqida ogohlantirsa, faqat uni bizning rasmiy sahifamizdan yuklab olgan va SHA-256’ni tekshirgan bo‘lsangiz davom eting.
4. Workbench VPN’ni oching, **Boshlash**, keyin **Ulanish** tugmasini bosing va VPN so‘roviga rozilik bering.
5. 2-qadamdagi tashqi manbalardan o‘rnatish ruxsatini o‘chirib qo‘ying. Ixtiyoriy ravishda Settings → Battery → App launch bo‘limini oching, Workbench VPN’ni toping, Manage automatically’ni o‘chiring va telefon VPN’ni yopib qo‘ymasligi uchun Run in background’ni yoqiq qoldiring.

Bepul serverlar begona odamlarga tegishli va ular qaysi saytlarni ochganingizni ko‘ra oladi. Ular orqali bank ishlari va parollardan saqlaning ([Bu qanchalik xavfsiz?](is-it-safe.uz.md)).

## Ishlamasa

- Fayl ochilmayapti yoki mos emas deyapti. Qurilmangizda HarmonyOS NEXT (5+) yoki EMUI 9 va eskiroq versiya bo‘lishi mumkin. [Kompyuter](tv-console-router.uz.md) yoki [Android telefon](share-from-phone.uz.md)dan Wi-Fi proksi yoki [o‘z serveringiz bilan router](home-router.uz.md)dan foydalaning.
- Tizim zararli dastur yoki virus haqida xabar berdi. Darhol to‘xtang va ogohlantirishni chetlab o‘tmang; yuklab olish sahifasida faylning SHA-256 qiymatini tekshiring.
- Ekran o‘chganda VPN uzilib qolyapti. 5-qadamdagi batareya App launch sozlamasini tekshiring.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
