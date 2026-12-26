---
layout: guide
lang: uz
title: "Telegram Mini App orqali iPhone’da bepul VPN"
description: "Bir bosishda iPhone sahifamiz Safari va Telegram ichida qanday ishlaydi, nega VPN ilovasidan oldin Safari ochiladi va Telegram bloklangan bo‘lsa nima qilish kerak."
entrance: open
order: 14.8
---

# Telegram Mini App orqali iPhone’da bepul VPN

[English](iphone-telegram.md)

Telegram iPhone’da VPN’ni o‘zi yoqa olmaydi: Apple bunga faqat o‘rnatilgan ilovalarga ruxsat beradi. Telegram Mini App esa boshqa ilovani to‘g‘ridan-to‘g‘ri ham ocha olmaydi, chunki Telegram faqat oddiy `http` va `https` havolalarni ochishga ruxsat beradi.

Bizning [iPhone VPN sahifamiz](https://proxyworkbench.com/iphone.uz.html) server yoki bot backend’isiz ham bevosita Safari’da, ham Telegram Mini App sifatida ishlaydi.

## Qanday ulanish kerak

1. [iPhone VPN sahifasini](https://proxyworkbench.com/iphone.uz.html) oching (yoki nashr qilingach, uni Telegram ichidagi loyiha botidan oching).
2. **Karing**, **Hiddify** yoki **Happ** ilovasini tanlang va hali bo‘lmasa, App Store’dan o‘rnating.
3. Mamlakatni tanlang (o‘z mamlakatingizni tanlamang) yoki **All countries** (Barcha mamlakatlar) holatida qoldiring.
4. **Add to Karing** (Karing’ga qo‘shish) yoki tanlagan ilovangiz tugmasini bosing.
   - **Safari**’da brauzer ilovani darhol ochishni so‘raydi.
   - **Telegram**’da avval bitta tugmali Safari ochiladi. U yerda **Open** (Ochish) tugmasini bosing, keyin so‘rovda tasdiqlang.
5. Ilovada obuna qo‘shilishini tasdiqlang va ulanish tugmasini bosing. Birinchi marta iPhone VPN konfiguratsiyasiga ruxsat so‘raydi: **Allow** tugmasini bosing va parol kodingizni kiriting.

Har bir ilova uchun batafsil qadamma-qadam skrinshotlar va muammolarni hal qilish usullari [iPhone’da kompyutersiz bepul VPN](iphone-without-computer.uz.md), [beshta bepul ilova jadvali](iphone-apps.uz.md) va [iPhone usulini tanlash](iphone.uz.md) sahifalarida berilgan.

## Xavfsizlik va maxfiylik

- Bepul serverlarni begona odamlar yuritadi va qaysi saytlarni ochganingizni ko‘radi. Ular orqali parol kiritmang va bankingizni ochmang.
- **Ilovalarni boshqa odamlar yaratadi.** App Store’da ishlab chiquvchi nomini tekshiring (Karing uchun Supernova Nebula LLC, Hiddify uchun Holistic Resilience, Happ uchun Flyfrog LLC).
- **Telegram’dan hech narsa o‘qilmaydi.** Sahifamiz `telegram.org` saytidan hech qanday tashqi skript yuklamaydi. Telegram ichida ochilganda, u ishga tushirish ma’lumotlarini (ism, hisob ID raqami va til) sahifa manzilidan darhol o‘chiradi, ularni hech qachon o‘qimaydi va loyihaga hech narsa yubormaydi. GitHub esa har qanday veb-sayt kabi sahifa va serverlar ro‘yxatini yuklaganda IP manzilingizni ko‘radi.

## Telegram ochilmayaptimi?

Telegram’ning o‘zi bloklangan bo‘lsa, Mini App yuklana olmaydi. [iPhone VPN sahifasini](https://proxyworkbench.com/iphone.uz.html) bevosita Safari’da oching yoki bepul SOCKS5 proksilar va kompyuterdagi mahalliy ko‘prik uchun [Telegram uchun ishlaydigan bepul proksi](free-telegram-proxy.uz.md) sahifasiga qarang.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
