---
layout: guide
lang: uz
title: "Home Assistant VPN proksi sifatida"
description: "Mahalliy Home Assistant ilovasini yarating va HTTP yoki SOCKS5 proksi sozlamalari bor qurilmani o‘z VLESS serveringizga ulang."
entrance: open
order: 34.2
---

# Home Assistant VPN proksi sifatida

[English](home-assistant-vpn.md)

Buni 64-bitli Intel, AMD yoki ARM kompyuterdagi Supervisor’li Home Assistant OS’da ishlating. Qurilma yoki ilovada proksi, foydalanuvchi nomi va parol uchun maydonlar bo‘lishi kerak. Faqat shu proksiga yuborilgan so‘rovlar u orqali o‘tadi. Boshqa ilovalar, DNS va UDP hamon to‘g‘ridan-to‘g‘ri ketishi mumkin. Televizoringizda faqat shlyuz va DNS maydonlari bo‘lsa, [simli Linux shlyuzi](home-gateway.uz.md)dan foydalaning.

Bu mahalliy ilova shlyuz bilan bir xil konteyner obrazidan foydalanadi. Supervisor unga ichki tarmoq beradi. U Home Assistant’ning marshrutlari va DNS’iga tegmaydi. [Monitoring paneli](../automation/home-assistant.md) alohida ilova hisoblanadi.

## Mahalliy o‘rnatish

1. Proxy Workbench o‘rnatilgan kompyuterda yozish ruxsati bor papkada quyidagi buyruqni bajaring. Yangi papka nomini tanlang.

   ```sh
   python -m proxy_workbench.vpn.home_assistant pw_home
   ```

2. `.dockerignore` faylini ham qo‘shib butun papkani Home Assistant’dagi `/addons/pw_home` manziliga nusxalang, masalan mahalliy Samba umumiy papkasi orqali. Kalitlarni bu papkaga solmang.
3. **Settings → Apps → App store** (avval **Add-ons**) bo‘limini oching. Menyudan yangilanishlarni tekshiring, mahalliy ilovalar ostidan **Proxy Workbench Home**ni toping va **Install** (O‘rnatish)ni tanlang. Yig‘ish uchun versiyangizga mos nashr etilgan obraz kerak. [Supervisor yo‘riqnomasiga](https://developers.home-assistant.io/docs/apps/tutorial/) qarang.
4. **Configuration** (Konfiguratsiya)ni oching. `server` maydoniga TLS yoki Reality’li bitta shaxsiy VLESS havolasini joylang. `password` maydoniga probelsiz 12 dan 255 tagacha chop etiladigan ASCII belgilardan iborat yangi tasodifiy parol yozing. Sozlamalar va zaxira nusxalariga kirishni himoyalang. Ularda ikkala sir ham saqlanadi.
5. Faqat ishonchli uy tarmog‘ida `7890/tcp` uchun xost portini bo‘sh bo‘lsa `7890` qilib belgilang. `enabled` ni true qiling, saqlang va **Start** (Ishga tushirish)ni bosing. Ilova qo‘lda ishga tushiriladi. Har safar ishga tushganda VPN komponenti yangi vaqtinchalik papkaga yuklab olinadi.

## Bitta ilovani ulash va tekshirish

Mijoz dasturda HTTP proksi yoki SOCKS5’ni tanlang. Home Assistant’ning mahalliy manzilini, tanlagan portingizni, foydalanuvchi nomi `workbench` va yangi parolingizni kiriting. SOCKS5 bilan imkoni bo‘lsa masofaviy DNS’ni tanlang. Parol mahalliy tarmoq bo‘ylab shifrlashsiz uzatiladi. Portni internetdan yopiq tuting. Mijozda to‘g‘ridan-to‘g‘ri ulanishga avtomatik o‘tishni o‘chirib qo‘ying.

O‘sha ilovada [manzilni tekshiring](check-connection.uz.md). Home Assistant ilovasini to‘xtating va yangi sahifani oching. Agar u ochilsa, mijozingiz to‘g‘ridan-to‘g‘ri ulanishga o‘tib ketmayotganini tekshiring.

## Bekor qilish

Mijozning avvalgi proksi sozlamalarini qaytaring. Ilovani to‘xtating, `enabled` ni o‘chiring, xost portini tozalang va saqlang. Ilova endi kerak bo‘lmasa, sirli ma’lumotlarni olib tashlang yoki ilovani o‘chirib yuboring.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
