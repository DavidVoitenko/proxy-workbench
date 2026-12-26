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

**Kerakli tugma: Share the app (Ilovani ulashish)**

## Bir xonadasiz: Wi-Fi orqali

Kompyuterdagi dastur hozircha o‘zbek tilida mavjud emas va inglizcha ko‘rsatiladi. Shuning uchun uning tugmalari nomi bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

1. Proxy Workbench’ni oching va chap tomondan **Internet**ni tanlang. Ilova hali yo‘qmi? [Yuklab oling](https://proxyworkbench.com/download.uz.html) va [xavfsiz oching](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **All ways and settings** (Barcha usullar va sozlamalar)ni, keyin **Share the app** (Ilovani ulashish)ni bosing. **GitHub does not open?** (GitHub ochilmayaptimi?) bo‘limini ochib, **Give it without internet** (Internetsiz berish)ni bosing.
3. **Add the app for** (Quyidagi uchun ilovani qo‘shish)da boshqa qurilma tizimini tanlang.
4. **Share over Wi-Fi** (Wi-Fi orqali ulashish)ni bosing. QR-kod va raqam ko‘rinadi.
5. Boshqa odam shu Wi-Fi tarmog‘iga ulanadi, kamerani QR-kodga qaratadi va sahifani ochadi. Brauzer sertifikat haqida ogohlantirishi mumkin: bu kutilgan holat, sahifa sizning kompyuteringizda. Keyin u raqamni kiritadi.
6. U ilovani o‘sha sahifadan yuklab olib ochadi.

<img src="../assets/screenshots/open/handoff-page.webp" alt="Boshqa qurilma uchun kod va raqam" width="440">

Android telefondan qisqaroq: **Yana**, keyin **Ilovani ulashish**, **GitHub ochilmayaptimi?** va **Wi-Fi orqali ulashish**ni bosing. Wi-Fi’da internet bo‘lishi shart emas, telefonning ulanish nuqtasi ham yetarli.

## Fleshkada olib yurasiz

1. Boshqa kompyuter uchun ilovani [yuklab olish sahifasi](https://proxyworkbench.com/download.uz.html)dan yuklab oling. [Nazorat yig‘indisini solishtiring](../program/download-warnings.md#step-2-compare-the-checksum) va faylni fleshkaga nusxalang.
2. Proxy Workbench’ni oching, **Internet**ni, keyin **All ways and settings** va **Share the app**ni tanlang. <strong>GitHub does not open?</strong>ni oching, **Give it without internet**ni bosing va **Which servers to give** (Qaysi serverlarni berish)da serverlarni tanlang.
3. **Make a file** (Fayl yaratish)ni bosing. Nomi `.pwopen` bilan tugaydigan fayl va parol ko‘rinadi.
4. O‘sha faylni fleshkaga nusxalang. Parolni qog‘ozga yozib, alohida saqlang.
5. Boshqa kompyuterda ikkala faylni fleshkadan nusxalang va [ilovani xavfsiz oching](../program/download-warnings.md#step-3-open-the-file).
6. U yerdagi ilovada xuddi shu joyni oching: **Share the app → GitHub does not open? → Give it without internet**. **I was given a file** (Menga fayl berildi)ni bosing, `.pwopen` bilan tugaydigan faylni tanlang va parolni kiriting.
7. **Check the file** (Faylni tekshirish), keyin **Add the servers and save the files** (Serverlarni qo‘shish va fayllarni saqlash)ni bosing. Endi **Connect** (Ulanish)ni bosing.

<!-- screenshot: ../assets/screenshots/open/handoff-saved.png | alt: The file is saved and the app shows its password -->

**Bilish kerak.** Serverlaringizni olgan kishi ulardan siz kabi foydalanadi. Ularni faqat ishonchli odamlarga bering.

## Ishlamasa

- **Saqlangan faylni topa olmayapsiz.** Uning yo‘li yonidagi **Copy** (Nusxalash)ni bosing. Mac’da Finder’da Cmd+Shift+G tugmalarini bosing va qo‘ying. Windows’da papkaning manzil satriga qo‘ying, oxiridagi fayl nomini o‘chiring va Enter’ni bosing.
- **Boshqa kompyuter ilovaning bir qismi yo‘q deyapti.** Uni antivirus o‘chirib tashlagan bo‘lishi mumkin: [nima qilish kerak](../program/download-warnings.md#the-antivirus-removes-only-the-network-component). Yoki **Take it from a file** (Fayldan olish)ni bosib, agar unga shu tizim uchun ilovani joylagan bo‘lsangiz, `.pwopen` faylini tanlang.
- **Parol mos kelmayapti.** Uni qog‘ozdagisi bilan guruhma-guruh solishtiring. Unda hech qachon I, L, O yoki U harflari bo‘lmaydi.
- **Brauzer sahifa sertifikati haqida ogohlantiryapti.** Bu kutilgan holat: sahifa sizning kompyuteringizda. Raqamni solishtiring.
- **Boshqa odamda iPhone bor.** [iPhone’ni ulash](phone-iphone.uz.md)ga qarang.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
