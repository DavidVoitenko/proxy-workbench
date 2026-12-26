---
layout: guide
lang: uz
title: "Chrome, Edge va Firefox uchun bepul VPN kengaytmasi"
description: "Kompyuter dasturini o‘rnatmasdan va administrator huquqisiz Chrome, Edge, Brave, Opera yoki Firefox’da ochiq kodli brauzer kengaytmasini ishlating."
entrance: open
order: 66
---

# Chrome, Edge va Firefox uchun bepul VPN kengaytmasi

[English](free-vpn-browser.md)

Proxy Workbench brauzer kengaytmasi faqat shu brauzerni tekshirilgan bepul proksilar, o‘z proksingiz yoki mahalliy shlyuz orqali o‘tkazadi. U bepul, ochiq kodli, hisob talab qilmaydi va kompyuter dasturini o‘rnatmasdan hamda administrator huquqlarisiz ishlaydi.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.uz.html">Proxy Workbench’ni yuklab olish</a></p>

## Brauzer kengaytmasini qanday yuklash mumkin

1. [Kengaytma qo‘llanmasidan](extension.uz.md#arxivni-yuklab-olish) brauzeringizga mos ZIP arxivini yuklab oling (Chrome/Edge/Brave/Opera/Vivaldi/Yandex yoki Firefox 109+) va doimiy saqlanadigan papkaga oching.
2. **Chrome, Edge, Brave, Opera:** `chrome://extensions` (yoki `edge://extensions`, `brave://extensions`, `opera://extensions`) sahifasini oching, **Developer mode** (Dasturchi rejimi)ni yoqing, **Load unpacked** (Arxivdan ochilganini yuklash)ni bosing va `manifest.json` joylashgan papkani tanlang.
3. **Firefox:** `about:debugging#/runtime/this-firefox` sahifasini oching, **Load Temporary Add-on** (Vaqtinchalik qo‘shimchani yuklash)ni bosing va `manifest.json`ni tanlang (Firefox yopilganda vaqtinchalik qo‘shimchalarni o‘chiradi, shuning uchun qayta ochganda yana yuklang).
4. Kengaytma belgisini bosing, **Tekshirilgan bepul** (yoki **O‘z serverim** / **Shlyuz**)ni tanlang, **Mamlakat**ni ko‘rsating va **Ulanish**ni bosing.
5. Bepul proksi haqidagi ogohlantirishni bir marta o‘qing, nishonda **ON** chiqishini kuting, ishingiz tugagach esa **Uzish**ni bosing.

Bepul proksilar begonalarga tegishli bo‘lib, faqat `https://` va `wss://` ni o‘tkazadi (tanlangan saytlarda oddiy `http://` bloklanadi). Ular orqali hech qachon parol kiritmang va bankka kirmang ([Bu qanchalik xavfsiz?](is-it-safe.uz.md)). Shuningdek **Faqat shu sayt**, **Faqat shu varaq** (Firefox), **Faqat ruxsat berilgan saytlar**, **Serverni chetlab o‘tish** va **Ulanish vaqtida WebRTC ni cheklash** imkoniyatlarini tanlashingiz mumkin ([to‘liq qo‘llanma](extension.uz.md)).

## Brauzer kengaytmasi kompyuterdagi boshqa dasturlarni himoya qiladimi?

Yo‘q. Brauzer kengaytmasi butun qurilma uchun VPN emas, faqat shu bitta brauzer uchun proksidir. Boshqa brauzerlar va kompyuter dasturlari to‘g‘ridan-to‘g‘ri ishlaydi. Butun kompyuter uchun kompyuter dasturini o‘rnating ([Ulash qo‘llanmasi](connect.uz.md), [Butun kompyuter](whole-computer.uz.md)).

## Nima uchun u hali Chrome Web Store yoki Firefox Add-ons’da yo‘q?

Kengaytma hali brauzer do‘konlariga joylanmagan, shuning uchun uni rasmiy ZIP arxivdan qo‘lda yuklaysiz. Yangilanishlar avtomatik kelmaydi: yangi arxivni yuklab oling, o‘sha papkadagi fayllarni almashtiring va kengaytma kartasini qayta yuklang.

## Mac’dagi Safari haqida nima desa bo‘ladi?

Bu arxivlarning hech biri Safari’da ishlamaydi, chunki Safari alohida tizim kengaytmasini va Apple imzosini talab qiladi. O‘rniga Mac uchun kompyuter dasturini o‘rnating; Safari uning tizim proksisidan avtomatik foydalanadi ([Mac’da Safari qo‘llanmasi](safari-mac.uz.md)).

## Ishlamasa

- **Dasturchi rejimini yoqib bo‘lmayapti.** Bu brauzerda kompaniya yoki maktab qoidasi qo‘lda yuklanadigan kengaytmalarni bloklaydi.
- **12 urinishdan keyin ishlaydigan proksi topilmadi.** Boshqa mamlakatni tanlang, **Ro‘yxatni yangilash**ni bosing yoki keyinroq yana urinib ko‘ring.
- **Bankingiz yoki mahalliy sayt ochilmayapti.** Uning domenini **Serverni chetlab o‘tish** ro‘yxatiga qo‘shing va **Saqlash**ni bosing.
- **GitHub va ko‘zgular bloklangan.** O‘rniga **O‘z serverim** yoki mahalliy **Shlyuz** rejimidan foydalaning.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
