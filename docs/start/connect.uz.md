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

**Kerakli tugma: Connect (Ulanish)**

## Nima qilish kerak

Kompyuterdagi dastur hozircha o‘zbek tilida mavjud emas va inglizcha ko‘rsatiladi. Shuning uchun uning tugmalari nomi bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

1. Proxy Workbench’ni oching va chap tomondan **Internet**ni tanlang. Ilova hali yo‘qmi? [Yuklab oling](https://proxyworkbench.com/download.uz.html) va [xavfsiz oching](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **Connect** (Ulanish) tugmasini bosing. Birinchi marta ilova bepul serverlar haqida so‘raydi. Ularni begona odamlar yuritadi va qaysi saytlarni ochganingizni ko‘radi: saytlar va videolar uchun yaxshi, parollar va bank uchun emas. **Got it, connect** (Tushundim, ulanish) tugmasini bosing yoki ularsiz ishlash uchun **Only without other people’s servers** (Faqat begonalar serverlarisiz)ni tanlang.
3. Kuting, odatda bir daqiqadan kamroq vaqt ketadi.
4. **You are connected** (Ulandingiz) yoki **On, without a server** (Yoqilgan, serversiz) degan yozuv chiqqanda, avval ochilmagan saytni oching.
5. Ishingiz tugadimi? **Disconnect** (Uzish) tugmasini bosing.

![Ilova ulangan: katta dumaloq tugma, mamlakat va tezlik](../assets/screenshots/open/connected.webp)

> **Bilish kerak.** Ilova bepul proksi yoki serversiz usul orqali ulanganda internet provayderingiz qaysi saytlarni ochganingizni baribir ko‘radi.

## Ishlamasa

- **“Not yet” (Hali emas).** Internet ishlayapti, lekin bu tarmoq ilova topgan hamma yo‘lni yopgan. **Try again** (Qayta urinib ko‘rish) tugmasini bosing.
- **Yordam bermadi.** Ilovani ochiq qoldiring va boshqa Wi-Fi yoki telefon ulanish nuqtasiga ulaning. Bir yarim soat davomida ilova yangi tarmoqni sezib, o‘zi qayta qidiradi. Hech narsa bo‘lmasa, **Try again** tugmasini bosing.
- **“This network wants a sign-in or a payment first” (Bu tarmoq avval kirish yoki to‘lovni so‘rayapti).** Brauzerda istalgan saytni ochib shuni bajaring. Qidiruv o‘zi davom etadi.
- **Hech narsa yordam bermayapti.** Keyinroq yoki boshqa tarmoqda qayta urinib ko‘ring: bepul serverlar kelib-ketadi. Proksi sotib olgan bo‘lsangiz, [u orqali ulaning](own-proxy.uz.md).
- **Bitta sayt hali ham ochilmayapti.** **All ways and settings** (Barcha usullar va sozlamalar), keyin **Find out why a site does not open** (Sayt nega ochilmayotganini aniqlash)ni bosing va [manzilini kiriting](site-does-not-open.uz.md).
- **Bitta dastur VPN orqali o‘tmayapti.** [**Entire computer** (Butun kompyuter)](whole-computer.uz.md)ni yoqing.
- **Bank ishlashdan bosh tortyapti.** Bankdan foydalanganda **Disconnect** tugmasini bosing yoki [bankni VPN’dan tashqarida qoldiring](whole-computer.uz.md#faqat-bazi-saytlar).
- **Xatodan keyin internet yo‘qoldi.** Ilovani qayta ishga tushiring. [Bu haqda batafsil](it-does-not-work.uz.md#internet-butunlay-uzildi)

## Bu yerda yana nimalar qilishingiz mumkin

- **Mamlakatni tanlang.** **Country** (Mamlakat) tugmasini bosing. Dastlab u **The fastest one** (Eng tezi) bo‘ladi. Ulangan paytda mamlakat nomi yozilgan kartani bosing.
- **Server o‘chganda hech narsa qilmang.** Ilova keyingi serverga o‘zi o‘tadi. O‘z serverlaringiz yoki proksilaringizning hech biri javob bermasa, begona serverga o‘tishdan oldin sizdan so‘raydi. Javob bermaguningizcha birorta sayt ochilmaydi.
- **Sahifani yoping.** Ulanish saqlanadi. Uzilish uchun Proxy Workbench’ni yana oching. Mac’da soat yonidagi menyudan ham uzish mumkin.
- **Kompyuterni qayta ishga tushiring.** **All ways and settings → Choose which sites go through the connection** (Ulanish orqali qaysi saytlar o‘tishini tanlash) bo‘limida **Connect when the computer starts** (Kompyuter yoqilganda ulanish)ni belgilang, shunda ilova o‘zi ochilib ulanadi. **Entire computer** (Butun kompyuter) yoqilgan bo‘lsa, **Connect** tugmasini o‘zingiz bosing: tizim har safar ruxsat so‘raydi.
- **Ochilishi shart bo‘lgan saytlarni ko‘rsating.** **All ways and settings**, keyin **Set which sites must open** (Qaysi saytlar ochilishi kerakligini belgilash) va **Which sites must open?** (Qaysi saytlar ochilishi kerak?)ni bosing. Sakkiztagacha sayt yozib, **Save** (Saqlash)ni bosing. Ilova faqat ularning barchasini ochadigan yo‘l orqali ulanadi.
- **Manzilingizni har doim yashiring.** <a id="always-hide"></a>Ba’zi usullar saytni serversiz ochadi va shunda sayt haqiqiy manzilingizni ko‘radi. **All ways and settings**, keyin **Choose which sites go through the connection**ni bosing, **Always hide my address** (Manzilimni doim yashirish)ni belgilab, **Save** (Saqlash)ni bosing. Shunda ilova bunday usullarni o‘tkazib yuboradi. Brauzerdagi qo‘ng‘iroqlar va ayrim dasturlar baribir VPN’ni chetlab o‘tishi mumkin: [**Entire computer** (Butun kompyuter)](whole-computer.uz.md)ni ham yoqing.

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

- **Tor.** **All ways and settings**, keyin **For experienced people** (Tajribali foydalanuvchilar uchun) va **Tor**ni bosing. Ilova taklif qilsa **Download Tor** (Tor’ni yuklab olish)ni bosing, keyin **Turn on** (Yoqish)ni bosing, birinchi sahifaga qaytib **Connect**ni bosing. Tor sekin ishlaydi va provayderingiz undan foydalanayotganingizni ko‘rishi mumkin, lekin qaysi saytlarni ochayotganingizni ko‘rmaydi.
- **Cloudflare WARP.** Cloudflare kompaniyasi orqali yana bir bepul yo‘l. **All ways and settings**, keyin **For experienced people** va **Cloudflare WARP**ni bosing. **I accept the Cloudflare terms** (Cloudflare shartlariga roziman) katakchasini belgilab, **Get a key** (Kalit olish)ni bosing. Keyin yana **Connect**ni bosing.
- **Batafsil.** [O‘z serveringizni ulang](i-have-a-key.uz.md) yoki [internetingizni ulashing](help-relatives.uz.md).

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
