---
layout: guide
lang: uz
title: "Proxy Workbench’ni iPhone bosh ekraniga qo‘shish"
description: "Safari’da belgi qo‘shing, mamlakat profilini yuklab, tezkor buyruq bilan ulaning. Saytlar ko‘radigan mamlakatni tekshirib, oxirgi natijani oflayn ko‘rish uchun saqlang."
entrance: open
order: 14.06
---

# Proxy Workbench’ni iPhone bosh ekraniga qo‘shish

[English](iphone-home-screen.md)

iPhone yoki iPad’da Safari orqali [Proxy Workbench](https://proxyworkbench.com/my.uz.html) sahifasini oching. **Share → Add to Home Screen**ni bosing. **Open as Web App** ko‘rinsa, yoqilganicha qoldiring. **Add** tugmasini bosing, keyin internetga ulangan holda yangi belgini bosing.

Serverlarni biz topamiz, tekshiramiz va yangilaymiz. VPN’ni [SagerNet va loyihaga hissa qo‘shgan dasturchilar yaratgan sing-box ilovasi](https://github.com/SagerNet/sing-box-for-apple) yoqadi. Ilova [GPL 3 yoki undan keyingi versiya litsenziyasi](https://github.com/SagerNet/sing-box-for-apple/blob/main/LICENSE) asosida tarqatiladi. Bepul serverlarni siz tanimaydigan odamlar boshqaradi. Ular qaysi saytlarga kirganingizni ko‘rishi mumkin. Parol kiritmagan va bank xizmatlaridan foydalanmagan ma’qul.

## Birinchi ulanish

1. “**Sozlash**”ni, so‘ng “[**App Store’dan sing-box ilovasini o‘rnatish**](https://apps.apple.com/app/id6785326793)”ni bosing. Ilova allaqachon o‘rnatilgan bo‘lsa, o‘rnatish bosqichini o‘tkazib yuboring.
2. “**Barcha mamlakatlar**”ni qoldiring yoki “**Mamlakatni tanlash**”ni bosing. “**sing-box ilovasiga qo‘shish**”ni, keyin **Open** tugmasini bosing va profil qo‘shishni tasdiqlang. sing-box’da **Import**, keyin **Create** tugmasini bosing.
3. Birinchi marta sing-box’da **Install Network Extension**, keyin **Allow** tugmasini bosing va iPhone passcode kodini kiriting. Yangi profilni tanlang va ▶︎ tugmasini bosing. Sozlash sahifasida “**VPN’ni tekshirish**”ni bosing.

Ayrim saytlar uchun alohida mamlakat tanlamoqchimisiz yoki reklamani bloklamoqchimisiz? 2-qadamda “**Barcha mamlakatlar**”ni qoldiring va “**Sozlamali profil**” katagiga belgi qo‘ying. Dastlab bu katak bo‘sh bo‘ladi. Sahifa GitHub’dagi ro‘yxatni tekshiradi. Profil topilmasa, oddiy profil tanlanganicha qoladi. Oddiy profilni qayta tanlash uchun belgini olib tashlang. sing-box’da [Groups](iphone-auto-switch.uz.md) bo‘limini oching. Ikkala profilni ham qo‘shgan bo‘lsangiz, oddiy profilga qaytish uchun uni sing-box’da tanlang.

## Katta tugma bilan ulanish

1. **Shortcuts** ilovasida **+** tugmasini bosib, **sing-box**ni qidiring. **Start sing-box** amalini qo‘shing va hozirgina ishlatgan Proxy Workbench profilingizni tanlang.
2. Tezkor buyruqqa **Proxy Workbench** deb nom bering. Uni Shortcuts’da ishga tushiring va sing-box’da ulanishni tekshiring.
3. Veb-ilovamizda “**Bir bosishda ulanish**” bo‘limini ochib, “**Proxy Workbench tezkor buyrug‘imdan foydalanish**”ni yoqing. Endi “**Ulanish**” tugmasi [shu buyruqni ishga tushiradi](https://support.apple.com/en-us/guide/shortcuts/apd624386f42/ios). iOS tasdiqlashni so‘rashi mumkin. Sozlamani o‘chirsangiz, “**Sozlash**” tugmasi qaytadi. VPN’ni sing-box’da o‘chiring.

[Start sing-box](https://github.com/SagerNet/sing-box-for-apple/blob/main/IntentsExtension/ServiceIntents.swift) iOS 16 va undan keyingi versiyalar uchun mo‘ljallangan. Ko‘rinadigan amallar ilova va iOS versiyasiga bog‘liq. Kerakli amal bo‘lmasa, iOS 16.4 yoki yangiroq versiyada Apple’ning [Set VPN](https://support.apple.com/en-us/101583) amalini sinab ko‘ring. **Connect** va **sing-box** VPN konfiguratsiyasini tanlang. U ro‘yxatda bo‘lmasa, sing-box’da ulaning. Havola orqali faqat profil qo‘shiladi. VPN’ni alohida yoqasiz.

Mamlakatni almashtirish uchun yangi profil qo‘shib, uni sing-box’da tanlang. Tezkor buyruqda profil ko‘rsatilgan bo‘lsa, o‘sha yerda ham yangisini tanlang.

## Tekshiruv natijasi nimani anglatadi?

“**VPN’ni tekshirish**”ni bossangiz, sahifa Cloudflare’dan IP manzilingiz qaysi mamlakatga tegishli bo‘lib ko‘rinishini so‘raydi. Natijani o‘z mamlakatingiz bilan solishtiring. Sahifani yopmay turib yana tekshirsangiz, ikkala manzil ham solishtiriladi. Natija faqat taxmin qilishga yordam beradi. VPN o‘z mamlakatingizdagi serverni ishlatishi mumkin, proksi ham manzilni o‘zgartira oladi. VPN yoqilganini faqat iOS va sing-box’da aniq bilish mumkin. Batafsil ma’lumot uchun [ulanishni tekshiring](https://proxyworkbench.com/vpn-check.uz.html).

Bosh ekrandagi belgi orqali kirib, “**Bosh ekranga qo‘shish**” bo‘limida “**Oflayn nusxani saqlash**”ni yoqing. “**Internetsiz ishlatish mumkin**” yozuvi chiqishini kuting. Qurilmada shu sahifa, tanlangan profil nomi, oxirgi tekshiruvdagi mamlakat va vaqt hamda ochiq serverlar soni saqlanadi. IP manzilingiz saqlanmaydi. Sozlamani o‘chirsangiz, nusxa o‘chiriladi. Safari va belgi orqali ochilgan sahifa sozlamalarni alohida saqlashi mumkin. Internetsiz faqat oxirgi tekshiruv natijasini ko‘rasiz.

## Ishlamayaptimi?

- **Mamlakat o‘zgarmadimi?** Server o‘z mamlakatingizda bo‘lishi mumkin. sing-box’da profilni va VPN yoqilganini tekshiring. Boshqa mamlakatni tanlab, “**VPN’ni tekshirish**”ni yana bosing.
- **Internet yo‘qmi?** Wi-Fi’ga ulaning yoki mobil internetni yoqing, keyin “**VPN’ni tekshirish**”ni bosing.
- **Ro‘yxat yangilanganiga bir kundan oshdimi?** “**Ro‘yxatni yangilash**”ni bosing va sing-box’dagi profilni yangilang.

1. Profil qo‘shilmasa, “**Ishlamayaptimi?**” bo‘limini oching va manzilni nusxalab, sing-box’da yangi masofaviy profilga joylang. Unga **Proxy Workbench** deb nom bering.
2. Tezkor buyruq ishlamasa, uning nomi va profilini tekshiring. VPN’ni sing-box’da yoqib ko‘ring.
3. Mamlakatlar ro‘yxatini yangilang va boshqa profilni sinab ko‘ring. [iPhone’da kompyutersiz VPN ishlatish](iphone-without-computer.uz.md) yo‘riqnomasini ko‘ring.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
