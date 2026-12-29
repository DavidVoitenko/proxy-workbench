---
layout: guide
lang: uz
title: "Bitta tugma bilan bloklangan saytlarni ochish"
description: "Ulanish tugmasini bosing. Ilova bepul va hisobsiz ishlaydigan yo‘lni o‘zi qidiradi."
entrance: open
order: 1
---

# Bitta tugma bilan bloklangan saytlarni ochish

[English](connect.md)

Bu kompyuteringiz uchun bepul VPN. Bitta tugmani bosasiz, ilova ishlaydigan yo‘lni o‘zi topadi. Hisob ham, sozlamalar ham kerak emas.

**Kerakli tugma: Ulanish**

## Nima qilish kerak

1. Proxy Workbench’ni oching va chap tomondan **Internet**ni tanlang. Ilova hali yo‘qmi? [Yuklab oling](https://proxyworkbench.com/download.uz.html) va [xavfsiz oching](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **Ulanish** tugmasini bosing. Birinchi marta ilova bepul serverlar haqida so‘raydi. Ularni begona odamlar yuritadi va qaysi saytlarni ochganingizni ko‘radi: saytlar va videolar uchun yaxshi, parollar va bank uchun emas. **Tushundim, ulash** tugmasini bosing yoki ularsiz ishlash uchun **Faqat begona serverlarsiz**ni tanlang.
3. Kuting, odatda bir daqiqadan kamroq vaqt ketadi.
4. **Ulandingiz** yoki **Yoqilgan, serversiz** degan yozuv chiqqanda, avval ochilmagan saytni oching.
5. Ishingiz tugadimi? **Uzish** tugmasini bosing.

![Ilova ulangan: katta dumaloq tugma, mamlakat va tezlik](../assets/screenshots/open/connected.webp)

> **Bilish kerak.** Ilova bepul proksi yoki serversiz usul orqali ulanganda internet provayderingiz qaysi saytlarni ochganingizni baribir ko‘radi.

## Ishlamasa

[Uchta savol, bitta qadam](it-does-not-work.uz.md#tree)

- **“Hozircha o‘xshamadi”.** Internet ishlayapti, lekin bu tarmoq ilova topgan hamma yo‘lni yopgan. **Qayta urinib ko‘rish** tugmasini bosing.
- **Yordam bermadi.** Ilovani ochiq qoldiring va boshqa Wi-Fi yoki telefon ulanish nuqtasiga ulaning. Bir yarim soat davomida ilova yangi tarmoqni sezib, o‘zi qayta qidiradi. Hech narsa bo‘lmasa, **Qayta urinib ko‘rish** tugmasini bosing.
- **“Bu tarmoq avval kirish yoki to‘lovni so‘raydi”.** Brauzerda istalgan saytni ochib shuni bajaring. Qidiruv o‘zi davom etadi.
- **Hech narsa yordam bermayapti.** Keyinroq yoki boshqa tarmoqda qayta urinib ko‘ring: bepul serverlar kelib-ketadi. Proksi sotib olgan bo‘lsangiz, [u orqali ulaning](own-proxy.uz.md).
- **Bitta sayt hali ham ochilmayapti.** **Barcha usullar va sozlamalar**, keyin **Sayt nima uchun ochilmayotganini aniqlash**ni bosing va [manzilini kiriting](site-does-not-open.uz.md).
- **Bitta dastur VPN orqali o‘tmayapti.** [**Butun kompyuter**](whole-computer.uz.md)ni yoqing.
- **Bank ishlashdan bosh tortyapti.** Bankdan foydalanganda **Uzish** tugmasini bosing yoki [bankni VPN’dan tashqarida qoldiring](whole-computer.uz.md#faqat-bazi-saytlar).
- **Xatodan keyin internet yo‘qoldi.** Ilovani qayta ishga tushiring. [Bu haqda batafsil](it-does-not-work.uz.md#internet-butunlay-uzildi)

## Bu yerda yana nimalar qilishingiz mumkin

- **Mamlakatni tanlang.** **Mamlakat** tugmasini bosing. Dastlab u **Eng tez** bo‘ladi. Ulangan paytda mamlakat nomi yozilgan kartani bosing.
- **Server o‘chganda hech narsa qilmang.** Ilova keyingi serverga o‘zi o‘tadi. O‘z serverlaringiz yoki proksilaringizning hech biri javob bermasa, begona serverga o‘tishdan oldin sizdan so‘raydi. Javob bermaguningizcha birorta sayt ochilmaydi.
- **Sahifani yoping.** Ulanish saqlanadi. Uzilish uchun Proxy Workbench’ni yana oching. Mac’da soat yonidagi menyudan ham uzish mumkin.
- **Kompyuterni qayta ishga tushiring.** **Barcha usullar va sozlamalar → Qaysi saytlar ulanish orqali o‘tishini tanlash** (Ulanish orqali qaysi saytlar o‘tishini tanlash) bo‘limida **Kompyuter yoqilganda ulanish**ni belgilang, shunda ilova o‘zi ochilib ulanadi. **Butun kompyuter** yoqilgan bo‘lsa, **Ulanish** tugmasini o‘zingiz bosing: tizim har safar ruxsat so‘raydi.
- **Ochilishi shart bo‘lgan saytlarni ko‘rsating.** **Barcha usullar va sozlamalar**, keyin **Qaysi saytlar ochilishi kerakligini belgilash** va **Qaysi saytlar ochilishi kerak?** tugmasini bosing. Sakkiztagacha sayt yozib, **Saqlash**ni bosing. Ilova faqat ularning barchasini ochadigan yo‘l orqali ulanadi.
- **Manzilingizni har doim yashiring.** <a id="always-hide"></a>Ba’zi usullar saytni serversiz ochadi va shunda sayt haqiqiy manzilingizni ko‘radi. **Barcha usullar va sozlamalar**, keyin **Qaysi saytlar ulanish orqali o‘tishini tanlash**ni bosing, **Manzilimni doim yashirish**ni belgilab, **Saqlash**ni bosing. Shunda ilova bunday usullarni o‘tkazib yuboradi. Brauzerdagi qo‘ng‘iroqlar va ayrim dasturlar baribir VPN’ni chetlab o‘tishi mumkin: [**Butun kompyuter**](whole-computer.uz.md)ni ham yoqing.

<a id="one-command"></a>

## Bitta buyruq bilan o‘rnatish

Avval Proxy Workbench’dan chiqing. Skriptni ishga tushirishdan oldin ko‘rib chiqish uchun faqat `|` dan oldingi qismini bajaring.

**macOS va Linux**

```sh
curl -fsSL https://proxyworkbench.com/install.sh | sh
```

**Windows PowerShell 5.1 yoki undan yangi**

```powershell
irm https://proxyworkbench.com/install.ps1 | iex
```

Skript kompyuteringiz uchun eng so‘nggi versiyani tanlaydi va uning SHA-256 nazorat summasini GitHub bilan solishtiradi. Bu nashr etuvchini tasdiqlamaydi. Mac’da `~/Applications` papkasiga qarang va [birinchi ishga tushirish haqidagi ogohlantirishni o‘qing](../program/download-warnings.md). Linux’da menyu yorlig‘i va `~/.local/bin/proxy-workbench` yaratiladi. Windows’da hisobingiz uchun o‘rnatuvchi ishga tushadi.

- **Oldindan ko‘rish:** `| sh` o‘rniga `| PW_DRY_RUN=1 sh` yozing. PowerShell’da avval `$env:PW_DRY_RUN='1'` buyrug‘ini bajaring.
- **Versiyani tanlash:** xuddi shu tarzda `PW_DRY_RUN` o‘rniga `PW_VERSION` va `1` o‘rniga `4.2.0` kabi raqam yozing.
- **Ilovani o‘chirish va ma’lumotlarni saqlab qolish:** `| sh` o‘rniga `| sh -s -- --uninstall` yozing. Yangi PowerShell oynasida avval `$env:PW_UNINSTALL='1'` va keyin yuqoridagi Windows buyrug‘ini bajaring. Sozlamani tozalash uchun o‘sha oynani yoping. Ilova avval tizim sozlamalarini qaytaradi. Bu ishlamasa, ilova qoladi va skript [nima qilish kerakligini](remove-the-app.uz.md) aytadi.

Linux va macOS’da skript muvaffaqiyat haqida xabar berishdan oldin yangi ilovani bir marta ishga tushiradi. Tizimingiz uni ishlata olmasa, skript sababini va nima yordam berishini aytadi. Ilova [o‘zini yangilagandan](../program/auto-update.md) keyin ham bu buyruq ishlayveradi. Bu skriptdan ham, bizning versiyalarimizdan ham kelmagan fayl o‘z joyida qoladi.

## Tajribali foydalanuvchilar uchun

- **Tor.** **Barcha usullar va sozlamalar**, keyin **Tajribali foydalanuvchilar uchun** va **Tor**ni bosing. Ilova taklif qilsa **Tor’ni yuklab olish**ni bosing, keyin **Yoqish**ni bosing, birinchi sahifaga qaytib **Ulanish**ni bosing. Tor sekin ishlaydi va provayderingiz undan foydalanayotganingizni ko‘rishi mumkin, lekin qaysi saytlarni ochayotganingizni ko‘rmaydi.
- **Cloudflare WARP.** Cloudflare kompaniyasi orqali yana bir bepul yo‘l. **Barcha usullar va sozlamalar**, keyin **Tajribali foydalanuvchilar uchun** va **Cloudflare WARP**ni bosing. **Cloudflare shartlarini qabul qilaman** katakchasini belgilab, **Kalit olish**ni bosing. Keyin yana **Ulanish**ni bosing.
- **Batafsil.** [O‘z serveringizni ulang](i-have-a-key.uz.md) yoki [internetingizni ulashing](help-relatives.uz.md).

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
