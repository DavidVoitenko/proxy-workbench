---
layout: guide
lang: uz
title: "Ishlaydigan bepul proksilarni topish"
description: "Ochiq ro‘yxatlardan bepul proksilarni yig‘ing va faqat kerakli saytni ochadiganlarini qoldiring."
entrance: proxies
order: 20
---

# Ishlaydigan bepul proksilarni topish

[English](find-free-proxies.md)

Proksi bu so‘rovlaringizni uzatib beradigan begona kompyuter. Shunda sayt siznikining o‘rniga uning manzilini ko‘radi. Ochiq ro‘yxatlarda minglab bepul proksi bor va ularning ko‘pi ishlamaydi. Ilova yetarli miqdorda ishlaydiganini topguncha ularni sinaydi.

Ilova bir necha soat oldin tekshirilgan ro‘yxatdan boshlaydi, u bo‘lmasa boshqa ochiq ro‘yxatlarni oladi. Qanday bo‘lmasin, u har bir proksini qurilmangizda yana bir marta sinaydi.

> **Faqat bloklangan saytlar ochilishini istaysizmi?** Unda buning o‘rniga [bitta tugmani bosing](connect.uz.md): bu osonroq va tezroq.

Bu kompyuterda va [Android telefonda](#android-telefonda) ishlaydi.

**Kerakli tugma: Find (Topish)**

## Nima qilish kerak

Kompyuterdagi dastur hozircha o‘zbek tilida mavjud emas va inglizcha ko‘rsatiladi. Shuning uchun uning tugmalari nomi bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

1. Proxy Workbench’ni oching va chap tomondan **Check** (Tekshirish) bo‘limini tanlang. Ilova hali yo‘qmi? [Yuklab oling](https://proxyworkbench.com/download.uz.html) va [xavfsiz oching](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Proksilar ochishi kerak bo‘lgan saytni yozing yoki maydonni bo‘sh qoldiring. Faqat tekshirishga ruxsatingiz bor saytlarni tekshiring.
3. **Find** (Topish) tugmasini bosing. Pastdagi qator sanab boradi: **Found 7 / 20** (Topildi: 7 / 20). Qidiruv uch daqiqagacha davom etadi.
4. **Copy** (Nusxalash) tugmasini bosing. Ishlaydigan manzillar endi vaqtinchalik xotirada, har qatorda bittadan.
5. Manzillardan birini yoki dasturingiz ro‘yxat qabul qilsa butun ro‘yxatni uning proksi sozlamalariga joylang. Yoki ularni ilovaning o‘zi almashtirsin: [Dasturim uchun bitta manzil](one-address.uz.md).

![Ilova ishlaydigan proksilarni topdi](../assets/screenshots/open/quick-start-found.webp)

## Android telefonda

1. [Workbench VPN](phone-android.uz.md) ilovasida **Yana**, keyin **Bepul proksilar**ni bosing.
2. **Proksi topish** tugmasini bosing. Birinchilari odatda o‘n soniya ichida chiqadi. Qidiruv 30 ta proksida, to‘rt daqiqadan keyin yoki sahifadan chiqqaningizda tugaydi.
3. Ma’lum bir mamlakat yoki faqat **HTTP** yoxud **SOCKS5** kerakmi? Uni ro‘yxat ustidan tanlang.
4. Manzilini nusxalash yoki u orqali ulanish uchun proksiga bosing. **Hammasini nusxalash** butun ro‘yxatni oladi.

**Bilish kerak.** Bepul proksilarni begona odamlar yuritadi: ular orqali hech qachon parol kiritmang va bankingizni ochmang.

## Ishlamasa

- **Kam yoki umuman topilmadi.** **More settings** (Qo‘shimcha sozlamalar)ni oching, **Countries** (Mamlakatlar) maydonini tozalang, **All enabled sources** (Barcha yoqilgan manbalar)ni belgilang va **Find** (Topish) tugmasini yana bosing.
- **Telegram yoki YouTube’ni ochmayapti.** **More settings**ni oching, **What do you need?** (Sizga nima kerak?) ostida shuni tanlab, qayta qidiring.
- **Sekin ishlayapti yoki saytlar sizni robot deb o‘ylayapti.** **Find** ostida **Only fast** (Faqat tezlari) yoki **Only clean** (Faqat tozalari)ni belgilab, qayta qidiring. Shunda qidiruv uzoqroq davom etadi.
- **“Service unavailable” (Xizmat mavjud emas).** Saytning o‘zi javob bermayapti yoki kutishni so‘rayapti. Manzilini tekshirib, keyinroq urinib ko‘ring.
- **Bir soat oldin ishlagan, endi ishlamayapti.** Bepul proksilar uchun bu odatiy hol. Ishlatishdan oldin yana tekshiring.
- **Proksi nega ishlamaganini bilmoqchisiz.** Chap tomondan **Proxies** (Proksilar)ni tanlang, **More settings**ni oching va **Failed** (Xato)ni tanlang.
- **Qidiruv paytida uy interneti sekinlashdi.** Bir vaqtning o‘zida ko‘p ulanish kichik routerni yuklaydi. Router ularni rad etganda ilova sekinlashadi. Qidiruv tugashini kuting.
- **Chap tomondagi nomlar boshqacha.** **Advanced mode** (Kengaytirilgan rejim) yoqilgan. Ushbu sahifa tasvirlagan oddiy ko‘rinishga qaytish uchun tepada uni bosing.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
