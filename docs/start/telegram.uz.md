---
layout: guide
lang: uz
title: "Telegram’ni qaytarish"
description: "Dastur ishlab turgan paytda Telegram xabarlarini serversiz va hisobsiz yoqing."
entrance: open
order: 7
---

# Telegram’ni qaytarish

[English](telegram.md)

Kompyuterda sizga server kerak emas. Dastur `127.0.0.1` da mahalliy veb-proksi (MTProto/SOCKS5) ishga tushiradi va begonalar serverisiz Telegram’ni TLS WebSocket ichida rasmiy veb-kirishga (`web.telegram.org`, [Telegram MTProto transportlari](https://core.telegram.org/mtproto/mtproto-transports)) olib boradi. Serversiz chetlab o‘tish faol bo‘lsa, veb-kirish u orqali yuboriladi, agar VPN ulangan paytda veb-manzillar ishlamasa, ishlab turgan VPNga o‘tadi. Provayderingiz o‘sha manzilni ko‘rishi mumkin. Telegram xabarlaringizni har doimgidek o‘zi shifrlaydi. Bu usul xabarlar uchun. Qo‘ng‘iroqlar uchun [bitta tugma bilan ulaning](connect.uz.md) va [**Entire computer** (Butun kompyuter)](whole-computer.uz.md)ni yoqing. O‘rniga tekshirilgan SOCKS5 proksi kerakmi? [Telegram uchun ishlaydigan bepul proksilar](free-telegram-proxy.uz.md)ga qarang.

**Kerakli tugma: Turn on for Telegram (Telegram uchun yoqish)**

## Kompyuterda

Kompyuterdagi dastur hozircha o‘zbek tilida emas va inglizcha ko‘rsatiladi. Shuning uchun uning tugmalari nomi bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

1. Proxy Workbench’ni oching va chap tomondan **Internet**ni tanlang. Ilova hali yo‘qmi? [Yuklab oling](https://proxyworkbench.com/download.uz.html) va [xavfsiz oching](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **All ways and settings** (Barcha usullar va sozlamalar), keyin **Free ways: without a server, Telegram** (Bepul usullar: serversiz, Telegram) va **Telegram**ni bosing.
3. **Turn on for Telegram** (Telegram uchun yoqish)ni bosing. Tugma **Open in Telegram** (Telegram’da ochish)ga o‘zgarganda, uni yana bosing.
4. Telegram `127.0.0.1` manzilli proksi server haqida kichik oyna ko‘rsatadi. Bu o‘zingizning kompyuteringiz. **Connect Proxy** tugmasini bosing.
5. Bir necha soniyadan keyin chatlaringiz yangilana boshlaydi.

<img src="../assets/screenshots/open/telegram-on.webp" alt="Telegram yoqilgan, Open in Telegram tugmasi ko‘rinmoqda" width="440">

**Bilish kerak.** Proxy Workbench hech qachon Telegram hisobingiz kodi yoki parolini so‘ramaydi.

Telegram’dan foydalanayotganda dasturni ishlab turgan holda qoldiring. Uning brauzerdagi sahifasini yopishingiz mumkin: dasturni yopmaguningizcha ishlayveradi (Mac’da soat yonidagi menyudan, Windows’da Start menyusidagi **Quit Proxy Workbench** orqali). Dastur har safar qayta ishga tushganda, bu yerda yana bir marta yoqing. Bu faqat shu kompyuterdagi Telegram uchun.

## Android telefonda

1. [Workbench VPN](phone-android.uz.md)ni oching va **Ulanish**ni bosing.
2. **Ulangan** yozuvini kuting va pastdagi qatorga qarang. U yerda mamlakat nomi yozilganmi? Unda Telegram server orqali ishlaydi. Uni oching.
3. U yerda **Serversiz** yozilganmi? Boshqa saytlar ochilishi mumkin, lekin Telegram yopiq qolishi mumkin. **Mamlakatlar**ni bosing, mamlakatni tanlang va qayta ulaning: endi ilova faqat serverlarni oladi.

iPhone’da [shu uchta usuldan](phone-iphone.uz.md) birini tanlang.

## Endi kerak bo‘lmaganda

Telegram’da **Settings → Advanced → Connection type** bo‘limini oching va **Disable proxy**ni tanlang. Agar Proxy Workbench’ni o‘chirib, bu qadamni unutsangiz, Telegram uni qidirishda davom etadi va ulanmaydi.

## Ishlamasa

- **Telegram doim ulanmoqda.** Dasturda **Turn off** (O‘chirish), keyin yana **Turn on for Telegram** (Telegram uchun yoqish) va **Open in Telegram** (Telegram’da ochish)ni bosing.
- **Dasturni yopganingizdan yoki kompyuterni qayta yoqqaningizdan keyin Telegram to‘xtab qoldi.** Dasturni ishga tushiring, o‘sha joyni oching va **Turn on for Telegram** (Telegram uchun yoqish)ni yana bosing. Telegram o‘zi qayta ulanadi. Yoki yuqorida aytilganidek proksini o‘chiring.
- **Hech narsa yordam bermayapti.** Tarmog‘ingiz Telegram saytini ham bloklayotgan bo‘lishi mumkin. Unda [bitta tugma bilan ulaning](connect.uz.md).

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
