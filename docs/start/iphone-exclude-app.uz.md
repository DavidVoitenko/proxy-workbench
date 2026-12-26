---
layout: guide
lang: uz
title: "iPhone’da bitta ilova uchun VPN’ni o‘chirish"
description: "iOS odatda nima uchun bitta ilovani VPN’dan chiqarishga ruxsat bermaydi va iPhone’da qanday amaliy yechimlar bor."
entrance: open
order: 14.4
---

# iPhone’da bitta ilova uchun VPN’ni o‘chirish

[English](iphone-exclude-app.md)

iOS odatda oddiy VPN ilovasiga boshqa ilovani nomi bo‘yicha istisno qilishga ruxsat bermaydi. Apple Per-App VPN qoidalarini faqat tashkilot MDM orqali boshqaradigan qurilmalarga cheklaydi ([Apple](https://support.apple.com/guide/deployment/depae3d361d0/web)). Shu sababli [Hiddify](https://apps.apple.com/app/id6596777532) ham, [Karing](https://apps.apple.com/app/id6472431552) ham Android’dagidek ilovalarni chiqarib tashlash ro‘yxatiga ega emas.

## Buning o‘rniga nimadan foydalanish kerak

### 1. Sayt nomi (domen) bo‘yicha qoida

Agar bitta xizmat VPN’ni rad etsa, uning domenini (masalan, bankingiz domenini) [Karing](https://apps.apple.com/app/id6472431552) yoki [Streisand](https://apps.apple.com/app/id6450534064) ilovasidagi to‘g‘ridan-to‘g‘ri yo‘naltirish qoidalariga qo‘shing. Shu domenga so‘rovlar to‘g‘ridan-to‘g‘ri ketadi, qolgan trafik esa VPN ichida qoladi.

### 2. O‘sha ilova ochiqligida VPN’ni o‘chirish

Apple’ning **Shortcuts** ilovasi ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)) va **Karing** yordamida ikkita avtomatlashtirish yarating:

1. **Automation → + → App**: ilovani tanlang, **Is Opened** ni belgilang, **Run Immediately** ni tanlang va VPN’ni o‘chirish uchun **Karing** amalini qo‘shing.
2. **Is Closed** bilan **Karing** ni qayta yoqadigan ikkinchi avtomatlashtirish yarating.

To‘liq qadamlarni [iPhone’da VPN’ni avtomatik yoqish](iphone-auto-vpn.uz.md) sahifasida ko‘ring. O‘sha ilova ochiq paytda barcha iPhone trafigi VPN’siz to‘g‘ridan-to‘g‘ri o‘tishini unutmang.

### 3. Ilova ichidagi mintaqaviy qoidalar

Sozlash paytida hozirgi mamlakatingizni tanlang: [Hiddify](https://apps.apple.com/app/id6596777532) ilovasida **Region** yoki [Karing](https://apps.apple.com/app/id6472431552) ilovasida **Country Or Region**. Bu o‘z ro‘yxatingizni tuzmasdan ko‘plab mahalliy saytlarni avtomatik ravishda to‘g‘ridan-to‘g‘ri yo‘naltiradi.

### 4. Uydagi kompyuter orqali

iPhone’ingiz Proxy Workbench orqali **Without apps, over this Wi-Fi** (Ilovalarsiz, shu Wi-Fi orqali) usulida ulanganda ([qo‘llanma](phone-iphone.uz.md#2-ilovalarsiz-shu-wi-fi-orqali)), kompyuterda (dastur hozircha inglizcha) **All ways and settings** (Barcha usullar va sozlamalar) → **Choose which sites go through the connection** (Ulanish orqali qaysi saytlar o‘tishini tanlash) → **All except** (Quyidagilardan tashqari hammasi) bo‘limini oching, domenlarni qo‘shing va **Save** (Saqlash) tugmasini bosing.

Android va kompyuterlarda bitta ilovani nomi bo‘yicha chiqarib tashlash to‘g‘ridan-to‘g‘ri ishlaydi ([VPN orqali bitta dastur](one-program.uz.md)).

## Yodda tuting

To‘g‘ridan-to‘g‘ri ochiladigan har qanday sayt yoki ilova haqiqiy IP-manzilingizni ko‘radi, internet provayderingiz esa uni ochganingizni ko‘radi. Bank, parollar va to‘lovlar uchun begona odamlar yuritadigan bepul serverlardan ko‘ra to‘g‘ridan-to‘g‘ri ulanish odatda xavfsizroq.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
