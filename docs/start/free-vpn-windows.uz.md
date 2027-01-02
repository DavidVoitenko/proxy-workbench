---
layout: guide
lang: uz
title: "Windows uchun ro‘yxatdan o‘tishsiz bepul VPN"
description: "Windows 10 yoki 11 da Proxy Workbench’ni hisobsiz va reklamasiz o‘rnating, faylni tekshiring va bitta tugma bilan ulaning."
entrance: open
order: 61
---

# Windows uchun ro‘yxatdan o‘tishsiz bepul VPN

[English](free-vpn-windows.md)

Proxy Workbench Windows 10 va 11 (64-bit) uchun hisobsiz, reklamasiz va hujjatlarsiz bepul, ochiq kodli VPN. **Ulanish** tugmasini bosing, ilova ishlaydigan server yoki proksi qidiradi va brauzer sozlamalaringizni oson tiklanadigan holatda saqlaydi.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.uz.html">Proxy Workbench’ni yuklab olish</a></p>

## Windows’da qanday ulanish mumkin

1. [Yuklab olish sahifasidan](https://proxyworkbench.com/download.uz.html) Windows o‘rnatgichini (yoki portativ arxivini) yuklab oling va ochishdan oldin SHA-256 nazorat yig‘indisini solishtiring. PowerShell’dan ham foydalanishingiz mumkin: `irm https://proxyworkbench.com/install.ps1 | iex` ([bitta buyruq haqida batafsil](connect.uz.md#one-command)).
2. Faylni ishga tushiring. Agar Windows “Windows protected your PC” oynasini ko‘rsatsa, **More info** (Batafsil) va **Run anyway** (Baribir ishga tushirish)ni bosing ([nega ogohlantiradi](../program/download-warnings.md#if-your-system-warns-about-a-download)).
3. Proxy Workbench’ni oching, chap tomondan **Internet**ni tanlang va **Ulanish** tugmasini bosing.
4. Bepul serverlar haqidagi birinchi xabarni o‘qing: ularni begonalar yuritadi va qaysi saytlarni ochganingizni ko‘radi. **Tushundim, ulash** tugmasini bosing yoki ularni o‘tkazib yuborish uchun **Faqat begona serverlarsiz**ni tanlang.
5. **Ulandingiz** yoki **Yoqilgan, serversiz** yozuvini kuting. Brauzerdan tashqaridagi dasturlar uchun [**Butun kompyuter**](whole-computer.uz.md)ni yoqing. Tugatgach **Uzish** tugmasini bosing.

Bepul serverlar begonalarga tegishli: ochiq sahifalar va video uchun yaxshi, parollar, bank yoki ish hujjatlari uchun emas ([Bu qanchalik xavfsiz?](is-it-safe.uz.md)). Manba kodi AGPL-3.0-only litsenziyasi ostida ochiq.

## Nima uchun Windows SmartScreen o‘rnatgich haqida ogohlantiradi?

Windows yig‘ilmasida hali pulli noshir imzosi yo‘q, shuning uchun SmartScreen haqiqiy fayl uchun ham “Unknown publisher” yozuvini ko‘rsatadi. Avval yuklab olish sahifasidagi SHA-256 nazorat yig‘indisini tekshiring va Smart App Control yoki antivirus ogohlantirishlarini hech qachon o‘chirmang.

## Windows 7 da yoki Smart App Control bilan ishlaydimi?

Proxy Workbench Windows 7 da ishlamaydi; eski kompyuter buning o‘rniga uy tarmog‘idagi yangiroq kompyuterdan ulanish olishi mumkin ([Windows 7 qo‘llanmasi](windows-7.uz.md)). Smart App Control imzosiz ilovalarni bloklaydi, shuning uchun uni yoqilgan holda qoldiring va boshqa kompyuter yoki [Android telefondan](phone-android.uz.md) foydalaning.

## Faqat bitta Windows dasturini VPN orqali yuborish mumkinmi?

Ha. **Barcha usullar va sozlamalar → Qaysi saytlar ulanish orqali o‘tishini tanlash → Dasturlar** bo‘limida **Faqat bu dasturlar VPN orqali**ni tanlang, dasturni qo‘shing va <b>Butun kompyuter, barcha dasturlar (VPN)</b>ni yoqing ([batafsil](one-program.uz.md)).

## Ishlamasa

- **Antivirus `mihomo-` faylini o‘chirmoqda.** Bu ilova bilan birga keladigan ochiq kodli tarmoq yordamchisidir. Antivirusni o‘chirish o‘rniga [aniq qadamlarga](../program/download-warnings.md#the-antivirus-removes-only-the-network-component) amal qiling.
- **Faqat brauzer VPN’dan foydalanyapti.** [**Butun kompyuter**](whole-computer.uz.md)ni yoqing va Windows ruxsat oynasini tasdiqlang.
- **Nosozlikdan keyin internet yo‘q.** Proksi sozlamalarini tiklashi uchun Proxy Workbench’ni qayta oching yoki [VPN’dan keyin internetni tiklash](fix-internet.uz.md) sahifasini o‘qing.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
