---
layout: guide
lang: uz
title: "Ilovani internetsiz uzating"
description: "Ilova va serverlaringizni yoningizdagi kishiga bering: Wi-Fi orqali, kodlar bilan yoki fleshkada."
entrance: open
order: 15
---

# Ilovani internetsiz uzating

[English](without-internet.md)

Boshqa odam yuklab olish sahifasini ocha olmayapti. Ilova va ishlaydigan serverlarni unga o‘zingiz bering.

> **Sizga ilovani kimdir beryaptimi?** Uni faqat taniydigan odamingizdan oling. Begonaning dasturi qurilmangizda istalgan narsani qila oladi.

**Kerakli tugma: Ilovani ulashish**


## `.pwpack` fayli va zaxira yangilanish manzillari

4.8.0 dan keyingi yangilanishdan boshlab loyiha imzolangan bosh qismini (`one/head`) va serverlar ro‘yxatini (`one/fresh.txt`) `spare` tarmog‘ida e’lon qiladi. GitHub ochiladigan har kim to‘liq `.pwpack` faylini `python -m proxy_workbench.delivery.offline_pack make --output proxy-workbench.pwpack --allow-network` buyrug‘i bilan yig‘ishi mumkin (kompyuterda **Internet**, Android’da **Yana → Yordam → Menga fayl berildi** bo‘limida ochiladi).

**Zaxira yuklab olish manzillari** yoqilganda va GitHub javob bermaganda ilova loyihaning alohida yangilanish imzosi bilan tasdiqlangan yangi versiyani `raw.githubusercontent.com`, `cdn.jsdelivr.net` va o‘zingizning HTTPS manzilingizdan qidiradi. Eski yoki qaytarib olingan versiyalar rad etiladi.

## Bir xonadasiz: Wi-Fi orqali

1. Proxy Workbench’ni oching va chap tomondan **Internet**ni tanlang. Ilova hali yo‘qmi? [Yuklab oling](https://proxyworkbench.com/download.uz.html) va [xavfsiz oching](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **Barcha usullar va sozlamalar**ni, keyin **Ilovani ulashish**ni bosing. **GitHub ochilmayaptimi?** bo‘limini ochib, **Internetsiz ulashish**ni bosing.
3. **Quyidagilar uchun ilovani qo‘shish**da boshqa qurilma tizimini tanlang.
4. **Wi-Fi orqali ulashish**ni bosing. QR-kod va raqam ko‘rinadi.
5. Boshqa odam shu Wi-Fi tarmog‘iga ulanadi, kamerani QR-kodga qaratadi va sahifani ochadi. Brauzer sertifikat haqida ogohlantirishi mumkin: bu odatiy holat, sahifa sizning kompyuteringizda. Keyin u raqamni kiritadi.
6. U ilovani o‘sha sahifadan yuklab olib ochadi.

<img src="../assets/screenshots/open/handoff-page.webp" alt="Boshqa qurilma uchun kod va raqam" width="440">

Android telefondan qisqaroq: **Yana**, keyin **Ilovani ulashish**, **GitHub ochilmayaptimi?** va **Wi-Fi orqali ulashish**ni bosing. Wi-Fi’da internet bo‘lishi shart emas, telefonning ulanish nuqtasi ham yetarli.

## Fleshkada olib yurasiz

1. Boshqa kompyuter uchun ilovani [yuklab olish sahifasi](https://proxyworkbench.com/download.uz.html)dan yuklab oling. [Nazorat yig‘indisini solishtiring](../program/download-warnings.md#step-2-compare-the-checksum) va faylni fleshkaga nusxalang.
2. Proxy Workbench’ni oching, **Internet**ni, keyin **Barcha usullar va sozlamalar** va **Ilovani ulashish**ni tanlang. **GitHub ochilmayaptimi?** bo‘limini oching, **Internetsiz ulashish**ni bosing va **Qaysi serverlarni berish**da serverlarni tanlang.
3. **Fayl yaratish**ni bosing. Nomi `.pwopen` bilan tugaydigan fayl va parol ko‘rinadi.
4. O‘sha faylni fleshkaga nusxalang. Parolni qog‘ozga yozib, alohida saqlang.
5. Boshqa kompyuterda ikkala faylni fleshkadan nusxalang va [ilovani xavfsiz oching](../program/download-warnings.md#step-3-open-the-file).
6. U yerdagi ilovada xuddi shu joyni oching: **Ilovani ulashish → GitHub ochilmayaptimi? → Internetsiz ulashish**. **Menga fayl berishdi** tugmasini bosing, `.pwopen` bilan tugaydigan faylni tanlang va parolni kiriting.
7. **Faylni tekshirish**, keyin **Serverlarni qo‘shish va fayllarni saqlash**ni bosing. Endi **Ulanish**ni bosing.

<!-- screenshot: ../assets/screenshots/open/handoff-saved.png | alt: The file is saved and the app shows its password -->

**Bilish kerak.** Serverlaringizni olgan kishi ulardan siz kabi foydalanadi. Ularni faqat ishonchli odamlarga bering.

## Ishlamasa

- **Saqlangan faylni topa olmayapsiz.** Uning yo‘li yonidagi **Nusxalash**ni bosing. Mac’da Finder’da Cmd+Shift+G tugmalarini bosing va qo‘ying. Windows’da papkaning manzil satriga qo‘ying, oxiridagi fayl nomini o‘chiring va Enter’ni bosing.
- **Boshqa kompyuter ilovaning bir qismi yo‘q deyapti.** Uni antivirus o‘chirib tashlagan bo‘lishi mumkin: [nima qilish kerak](../program/download-warnings.md#the-antivirus-removes-only-the-network-component). Yoki **Fayldan olish**ni bosib, agar unga shu tizim uchun ilovani joylagan bo‘lsangiz, `.pwopen` faylini tanlang.
- **Parol mos kelmayapti.** Uni qog‘ozdagisi bilan guruhma-guruh solishtiring. Unda hech qachon I, L, O yoki U harflari bo‘lmaydi.
- **Brauzer sahifa sertifikati haqida ogohlantiryapti.** Bu odatiy holat: sahifa sizning kompyuteringizda. Raqamni solishtiring.
- **Boshqa odamda iPhone bor.** [iPhone’ni ulash](phone-iphone.uz.md)ga qarang.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
