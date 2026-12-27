---
layout: guide
lang: uz
title: "O‘z proksim orqali ulanish"
description: "Sotuvchi yuborgan matnni joylang. Ilova proksini saytlaringizda tekshirib, ulanadi."
entrance: open
order: 10
---

# O‘z proksim orqali ulanish

[English](own-proxy.md)

Proksi sotib oldingiz va kompyuter yoki telefon u orqali VPN kabi internetga chiqishini xohlaysiz. Hech narsani qayta yozish shart emas: ilova bir qatorli yozuvni, jadvalni, “Login: … Password: …” ko‘rinishidagi xatni va Telegram havolasini o‘zi tushunadi.

Kompyuterdagi dastur hozircha o‘zbek tilida mavjud emas va inglizcha ko‘rsatiladi. Shuning uchun uning tugmalari nomi bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

**Kerakli tugma: Check and connect (Tekshirib ulanish)**

## Kompyuterda

1. Sotuvchi yuborgan hamma narsani nusxalang.
2. Proxy Workbench’ni oching va chap tomondan **Internet**ni tanlang. Ilova hali yo‘qmi? [Yuklab oling](https://proxyworkbench.com/download.uz.html) va [xavfsiz oching](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. **I have my own proxy** (O‘z proksim bor) tugmasini bosing va nusxalagan matnni maydonga joylang.
4. **Check and connect** (Tekshirib ulanish) tugmasini bosing. Ilova proksi turini aniqlaydi, u orqali saytlar ochilishini tekshiradi va ulanadi.
5. **You are connected** (Ulandingiz) yozuvi chiqqanda mamlakatga qarang. Sotuvchi xabarida bir mamlakat yozilib, saytlar boshqasini ko‘rsa, ilova bu haqda aytadi.

<img src="../assets/screenshots/open/own-proxy-checked.webp" alt="Maydonda sotuvchi yuborgan xabar, uning ostida Tekshirib ulanish tugmasi" width="440">

## Telefonda

- **Android:** [Workbench VPN](phone-android.uz.md) ilovasida **Yana**, keyin **O‘z serveringiz yoki proksi**ni bosing. Qatorni joylang va **Tekshirib ulanish**ni bosing.
- **iPhone:** proksini kompyuterda qo‘shing, keyin [kod orqali o‘tkazing](phone-iphone.uz.md#3-shaxsiy-proksi-bilan).

## Bitta manzil yoki ko‘p manzil

- **Bir nechta proksi.** Hammasini har bir qatorga bittadan joylang. Ilova eng tezini ishlatadi va biri ishlamay qolsa keyingisiga o‘tadi. Sizning proksilaringizdan birortasi javob bermasa, bepul server olishdan oldin sizdan so‘raydi.
- **Har doim bir xil manzil.** **All ways and settings → For experienced people → My servers** (Barcha usullar va sozlamalar → Tajribali foydalanuvchilar uchun → Serverlarim) bo‘limini oching va bitta proksi yonidagi **Use** (Ishlatish) tugmasini bosing. Ilova o‘shanda qoladi.
- **Har bir ulanish uchun yangi manzil.** Bu brauzer uchun emas, dasturlar uchun: [Dasturim uchun bitta manzil](one-address.uz.md).
- **Uzun ro‘yxatni o‘z saytingizda tekshirish.** Qarang: [O‘z ro‘yxatimni tekshirish](check-my-list.uz.md).

**Bilish kerak.** Qaysi saytlarni ochganingizni sotuvchi ko‘radi. Oddiy proksi shifrlamaydi, shuning uchun internet provayderingiz va Wi-Fi egasi ham ularni ko‘radi.

## Ishlamasa

- **“Wrong login or password” (Login yoki parol noto‘g‘ri).** Ularni qaytadan nusxalang. Ba’zi sotuvchilar faqat saytdagi hisobingizga kiritilgan internet manzilidan kirishga ruxsat beradi.
- **Proksi javob bermayapti.** Hisobingizda u to‘langanini va yoqilganini tekshiring.
- **Ilova proksi turini so‘rayapti.** Sotuvchi xabaridan HTTP, HTTPS yoki SOCKS5 ni toping va shuni tanlang.
- **SOCKS4.** VPN bu eski turdan foydalana olmaydi. Sotuvchidan SOCKS5 so‘rang.
- **Sayt manzilni rad etyapti.** Bitta proksidan ko‘p odam foydalanmoqda. Boshqa manzil so‘rang.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)da yozing.
