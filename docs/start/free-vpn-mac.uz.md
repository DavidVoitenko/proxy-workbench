---
layout: guide
lang: uz
title: "Mac uchun ro‘yxatdan o‘tishsiz bepul VPN"
description: "macOS’da (Apple Silicon va Intel) hisobsiz va reklamasiz Proxy Workbench’dan foydalaning: Safari va butun Mac rejimi bilan."
entrance: open
order: 62
---

# Mac uchun ro‘yxatdan o‘tishsiz bepul VPN

[English](free-vpn-mac.md)

Proxy Workbench macOS (Apple Silicon va Intel) uchun hisobsiz, reklamasiz va ro‘yxatdan o‘tishsiz bepul, ochiq kodli VPN. Standart holatda u macOS tizim proksisini sozlaydi, shuning uchun Safari va boshqa brauzerlar darhol ishlaydi, uzganingizda esa sozlamalar tiklanadi.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.uz.html">Proxy Workbench’ni yuklab olish</a></p>

## Mac’da qanday ulanish mumkin

1. [Yuklab olish sahifasidan](https://proxyworkbench.com/download.uz.html) Mac’ingiz uchun `.dmg` faylini yuklab oling (yoki Terminal orqali o‘rnating: `curl -fsSL https://proxyworkbench.com/install.sh | sh`) va avval SHA-256 nazorat yig‘indisini tekshiring.
2. Disk tasvirini oching va Proxy Workbench’ni **Applications** papkasiga sudrab tashlang.
3. Ilovani ishga tushiring. Agar macOS ilovani tekshirib bo‘lmadi desa, **Done** tugmasini bosing, **System Settings → Privacy & Security → Security** bo‘limini oching va **Open Anyway** tugmasini bosing ([batafsil](../program/download-warnings.md#if-your-system-warns-about-a-download)).
4. Chap tomondan **Internet**ni tanlang va **Ulanish** tugmasini bosing. Tizim proksi sozlamalarini o‘zgartirishni so‘rasa, macOS administrator parolingizni tasdiqlang.
5. **Ulandingiz** yoki **Yoqilgan, serversiz** yozuvini kuting. Ilovadan yoki soat yonidagi menyu satridagi belgidan ulanishni uzing.

Bepul serverlarni begonalar yuritadi: ular orqali onlayn bank, parollar yoki ish hujjatlarini ochmang ([Bu qanchalik xavfsiz?](is-it-safe.uz.md)). Tizim proksisiga e’tibor bermaydigan dasturlar uchun [**Butun kompyuter**](whole-computer.uz.md)ni yoqing.

## Nima uchun macOS ilovani tekshirib bo‘lmadi deydi?

Mac yig‘ilmasida hali pulli Apple Developer imzosi yo‘q, shuning uchun Gatekeeper haqiqiy fayllarda ham ogohlantiradi. Bu xabar zararli dastur topilganini bildirmaydi. **Open Anyway** tugmasini ishlatishdan oldin yuklab olish sahifasidagi SHA-256 nazorat yig‘indisini tekshiring.

## Safari bilan ishlaydimi?

Ha. Standart **Brauzer va ko‘pchilik dasturlar** rejimida Proxy Workbench macOS’ning HTTP va HTTPS proksi sozlamalarini yangilaydi, shuning uchun Safari hech qanday kengaytmasiz shu ulanishdan foydalanadi ([Mac’da Safari qo‘llanmasi](safari-mac.uz.md)).

## Mac’da VPN orqali o‘tadigan alohida ilovalarni tanlash mumkinmi?

Yo‘q. macOS ulanishni qaysi dastur ochganini ilovaga ishonchli tarzda bildirmaydi, shuning uchun Mac’da ilovalar ro‘yxati yashirilgan. O‘rniga **Qaysi saytlar ulanish orqali o‘tishini tanlash** bo‘limida **Barchasi, bundan tashqari** yoki **Faqat ro‘yxatimdagi saytlar**dan foydalaning ([batafsil](whole-computer.uz.md#faqat-bazi-saytlar)).

## Ishlamasa

- **Safari hali ham eski mamlakatni ko‘rsatyapti.** macOS sozlamalarida iCloud Private Relay’ni vaqtincha to‘xtating yoki [**Butun kompyuter**](whole-computer.uz.md)ni yoqing ([Safari qo‘llanmasi](safari-mac.uz.md)).
- **Open Anyway tugmasi ko‘rinmayapti.** Avval ilovani bir marta ishga tushiring, shunda macOS urinishni qayd etadi; tugma taxminan bir soat ko‘rinib turadi.
- **Done tugmasi yo‘q.** Sizda macOS 14 yoki undan eski versiya. **Cancel** tugmasini bosing, **Applications** papkasida Control tugmasini bosib turib ilovani bosing, **Open** va yana **Open**ni tanlang.
- **Boshqa VPN ishlamoqda.** Avval boshqa VPN’ni uzing yoki [Ulandi, lekin hech narsa ochilmayapti](connected-but-nothing-opens.uz.md) sahifasiga qarang.
- **Nosozlikdan keyin internet yo‘q.** Proksi sozlamalarini tiklash uchun Proxy Workbench’ni qayta oching yoki [VPN’dan keyin internetni tiklash](fix-internet.uz.md) ko‘rsatmalariga amal qiling.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
