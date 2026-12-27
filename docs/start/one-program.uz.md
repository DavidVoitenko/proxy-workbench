---
layout: guide
lang: uz
title: "VPN orqali bitta dastur"
description: "Bitta dasturni VPN’dan chetda qoldiring yoki faqat bitta dasturni u orqali o‘tkazing."
entrance: open
order: 9
---

# VPN orqali bitta dastur

[English](one-program.md)

O‘yin yoki bank dasturi VPN bilan ishlamayaptimi? Uni internetga to‘g‘ridan-to‘g‘ri chiqaring. Yoki aksincha: VPN faqat bitta dasturga kerak bo‘lsa.

## Kompyuterda bitta dasturni VPN’siz ishlatish

Kompyuterdagi dastur hozircha o‘zbek tilida mavjud emas va inglizcha ko‘rsatiladi. Shuning uchun uning tugmalari nomi bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

1. Proxy Workbench’ni oching va chap tomondan **Internet**ni tanlang. Ilova hali yo‘qmi? [Yuklab oling](https://proxyworkbench.com/download.uz.html) va [xavfsiz oching](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **All ways and settings** (Barcha usullar va sozlamalar), keyin **Choose which sites go through the connection** (Ulanish orqali qaysi saytlar o‘tishini tanlash) tugmasini bosing.
3. **Programs without the VPN** (VPN’siz dasturlar) ostida **Choose a program** (Dastur tanlash)ni bosing va uning faylini tanlang. U darhol saqlanadi.
4. Dastur boshqa dasturni, masalan launcher orqali o‘yinni ishga tushiradimi? Uni ham qo‘shing.

Bu dasturlarda saytlar sizning haqiqiy manzilingizni ko‘radi. **Always hide my address** (Manzilimni doim yashirish) yoqilgan paytda bu ro‘yxat kutib turadi. macOS 27 o‘rnatilgan Mac’da bu tugma yo‘q: bu Mac dasturlarni bir-biridan ajratmaydi. Buning o‘rniga **Everything except** (Quyidagilardan tashqari hammasi)ni tanlab, saytlarni yozing.

## Kompyuterda faqat bitta dasturni VPN orqali ishlatish

1. Xuddi shu joyda **Only programs that I set up myself** (Faqat o‘zim sozlagan dasturlar)ni tanlang va **Save** (Saqlash)ni bosing.
2. **Connect** (Ulanish) tugmasini bosing va **Details** (Batafsil)ni oching. **Local address** (Mahalliy manzil)ni nusxalang.
3. Dasturingiz sozlamalarida proksi bo‘limini toping va shu manzilni kiriting.

Shunda brauzer va boshqa barcha dasturlar avvalgidek internetga chiqadi.

## Android telefonda

1. [Workbench VPN](phone-android.uz.md) ilovasida **Yana**, keyin **VPN’dan foydalanadigan ilovalar**ni bosing.
2. Tashqarida qolishi kerak bo‘lgan ilovalarni o‘chiring. 50 tagacha ilova qo‘shish mumkin.

## Ishlamasa

- **Dastur hamon VPN orqali ishlamoqda.** Uni yoping va qayta oching. Linux’da dasturning o‘z faylini tanlang, u odatda `/usr/lib` yoki `/opt` ichida bo‘ladi. Snap, Flatpak va AppImage bu usulda ishlamaydi.
- **Qatorda “not found” (topilmadi) deb yozilgan.** Yangilanish dasturni boshqa joyga ko‘chirgan. Qatorni olib tashlang va dasturni qayta tanlang.
- **Dasturda proksi maydoni yo‘q.** Unda tashqarida qoladigan dasturlar ro‘yxati bilan [**Entire computer** (Butun kompyuter)](whole-computer.uz.md) usuli osonroq.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)da yozing.
