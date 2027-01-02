---
layout: guide
lang: uz
title: "iPhone’da serverni o‘zi almashtiradigan VPN"
description: "Bepul ilovaga bir marta profil qo‘shing. Keyin serverlar ro‘yxati o‘zi yangilanadi va ilova ishlayotgan serverga o‘zi o‘tadi."
entrance: open
order: 14.05
---

# iPhone’da serverni o‘zi almashtiradigan VPN

[English](iphone-auto-switch.md)

Bepul server istalgan payt javob bermay qolishi mumkin. Profilimizni qo‘shsangiz, ilova oldindan tekshirilgan 48 tagacha server orasidan tanlay oladi. Ilova ularni tekshiradi va ishlayotganiga o‘tadi. Profil ham avtomatik yangilanadi.

## [QR · Telefon va boshqa qurilmalar](phone-iphone.uz.md)

**Telefon va boshqa qurilmalar → iPhone va Apple TV → Serverni avtomatik almashtiruvchi VPN**

iPhone yoki iPad’ga bepul sing-box ilovasini o‘rnating. Ilovada “Yangi profil” → “QR-kodni skanerlash” bandini tanlang. Profilni saqlang va VPN’ga ruxsat bering. Mac’da sing-box ilovasida Remote turidagi yangi profil yarating va havolani joylang.

## Qanday sozlanadi?

Safari’da [iPhone uchun VPN sahifasini](https://proxyworkbench.com/iphone.uz.html) oching.

1. “**App Store’dan sing-box ilovasini o‘rnatish**” tugmasini bosing. Ilova o‘rnatilgan bo‘lsa, keyingi qadamga o‘ting.
2. “**Barcha mamlakatlar**”ni qoldiring yoki “**Mamlakatni tanlash**”ni bosing. “**sing-box ilovasiga qo‘shish**”ni, keyin **Open** tugmasini bosing va profil qo‘shishni tasdiqlang. sing-box’da **Import**, keyin **Create** tugmasini bosing.
3. Birinchi marta sing-box’da **Install Network Extension**, keyin **Allow** tugmasini bosing va iPhone kirish kodini kiriting. Yangi profilni tanlang va ▶︎ tugmasini bosing. Sozlash sahifasida “**VPN’ni tekshirish**”ni bosing.

Ayrim saytlar uchun alohida mamlakat tanlamoqchimisiz yoki reklamani bloklamoqchimisiz? 2-qadamda “**Barcha mamlakatlar**”ni qoldiring va “**Sozlamali profil**” katagiga belgi qo‘ying. Dastlab bu katak bo‘sh bo‘ladi. Sahifa GitHub’dagi ro‘yxatni tekshiradi. Profil topilmasa, oddiy profil tanlanganicha qoladi. Oddiy profilni qayta tanlash uchun belgini olib tashlang.

Karing, Hiddify yoki Clash Mi’ni ham tanlashingiz mumkin. Tugmada tanlangan ilova nomi chiqadi. “**Sozlamali profil**” sing-box va Clash Mi’da mavjud.

## Bitta profilda sozlamalarni o‘zgartirish

sing-box 1.14 versiyasida **Groups** bo‘limini, Clash Mi’da esa proksi guruhlarini oching. Eski manzildagi oddiy profil o‘zgarmaydi. “**Sozlamali profil**” qo‘shimcha serverlarni tekshiradi va GitHub’dan VPN orqali reklama ro‘yxatini yuklab oladi. Ro‘yxatni olib bo‘lmasa, profil birinchi marta ishga tushmasligi mumkin.

- “**Mamlakat**” guruhida avval “**Eng tez**” tanlangan bo‘ladi. Har bir bayroq shu mamlakatdagi kamida ikkita serverni bildiradi. Ilova ular orasidan tanlaydi. Endi mamlakat nomlari profil tilida chiqadi. Yangilashdan keyin eski mamlakat kodi o‘rniga “**Eng tez**” chiqsa, mamlakatni nomi bo‘yicha qayta tanlang. Sayt guruhlari ham “**Hamma kabi**” holatiga qaytishi mumkin.
- **Saytlar** uchun alohida guruhlar bor: YouTube, Instagram va Facebook, TikTok, X, Telegram, “**ChatGPT va boshqa sunʼiy intellekt**”, “**Filmlar va video**”, “**Musiqa**”, “**Oʻyinlar**”. Mamlakatni tanlang yoki “**Hamma kabi**” holatiga qaytaring.
- “**Reklama va kuzatuv**” guruhida avval “**Koʻrsatish**” tanlangan bo‘ladi. Ro‘yxatdagi manzillarga ulanishni to‘xtatish uchun “**Bloklash**”ni tanlang. Video ichidagi reklamalar hali ham chiqishi mumkin.
- “**Banklar va doʻkonlar**” guruhida avval “**VPN orqali**” tanlangan bo‘ladi. Shu yerda yoki sayt guruhida “**Bevosita**”ni tanlasangiz, o‘sha saytlar IP manzilingizni ko‘radi. Ro‘yxatlarda faqat ma’lum domen nomlari bor. Boshqa manzillar va IP orqali ulanadigan ilovalar VPN orqali ishlashda davom etadi.
- “**Ikki karra himoya**” dastlab o‘chiq. sing-box bosh ekranida **Mode** bo‘limini yoki Clash Mi’da “**Ikki karra himoya**” guruhini oching. Yoqilganda yangi ulanishlar turli mamlakatlardagi ikkita server orqali o‘tadi. Shu paytda mamlakat tanlovi va bevosita ulanish istisnolari vaqtincha amal qilmaydi. sing-box’da reklamani bloklash ham to‘xtab turadi. Mos serverlar jufti topilmaguncha saytlar ochilmaydi. Serverlar bir kishiga tegishli ekanini ko‘rsatuvchi belgilarni tekshiramiz, ammo har bir serverning egasini aniq tasdiqlay olmaymiz.

Rejimni almashtirgach, mavjud ulanishlarni yoping va saytni qayta oching. Dastlabki sozlamalarga qaytish uchun ikki karra himoyani o‘chiring va har bir guruhda birinchi bandni tanlang. Qo‘shimcha tekshiruvlar va ro‘yxat yuklanishini to‘xtatish uchun oddiy profilga qayting.

## VPN o‘zi yoqilishi uchun

sing-box’da **Settings** → **On Demand Rules** bo‘limini oching va **Always On** variantini tanlang. Shunda iPhone uyqu rejimidan chiqqanda yoki tarmoq almashganda VPN’ga qayta ulanadi. [VPN’ni avtomatik yoqish](iphone-auto-vpn.uz.md) yo‘riqnomasini ko‘ring.

## Nimalarni bilish kerak?

- VPN yoqilgan paytda server javob bermay qolsa, saytlar ishlaydigan server topilguncha ochilmaydi. O‘zingiz “**Bevosita**” deb belgilagan saytlar bundan mustasno.
- Telefoningiz bilan bir Wi-Fi tarmog‘iga ulangan printer va televizordan foydalanishda davom etasiz.
- Serverlarni siz tanimaydigan odamlar boshqaradi. Ular qaysi saytlarni ochganingizni ko‘radi. Bu serverlar orqali parol kiritmang va bank xizmatlaridan foydalanmang. Ilovalarni boshqa dasturchilar yaratgan.

## Ishlamasa

- **Mamlakat o‘zgarmadimi?** Server o‘z mamlakatingizda bo‘lishi mumkin. sing-box’da profilni va VPN yoqilganini tekshiring. Boshqa mamlakatni tanlab, “**VPN’ni tekshirish**”ni yana bosing.
- **Internet yo‘qmi?** Wi-Fi’ga ulaning yoki mobil internetni yoqing, keyin “**VPN’ni tekshirish**”ni bosing.
- **Ro‘yxat yangilanganiga bir kundan oshdimi?** “**Ro‘yxatni yangilash**”ni bosing va sing-box’dagi profilni yangilang.
- **Tugmani bosganda hech narsa ochilmadi.** Avval ilovani o‘rnating, so‘ng yana bosing.
- **Sahifada ro‘yxat yuklanmayapti.** Sahifaning pastidagi “**Tugma ishlamadimi?**” bo‘limini oching. Profil manzilini nusxalab, ilovaga o‘zingiz joylang.
- **Ilovada eski serverlar qolib ketdi.** sing-box’da profilni ochib, **Auto Update**ni yoqing.

Bu manzillar faqat barcha mamlakatlar uchun oddiy profilga mos. Bitta mamlakat yoki boshqaruv tugmali profil kerak bo‘lsa, avval uni tanlang, keyin sozlash sahifasidan havolani nusxalang.

sing-box, Karing va Hiddify uchun profil manzili `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/iphone.json`, Clash Mi uchun esa `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/iphone.yaml`.

Yana qarang: [iPhone’da kompyutersiz VPN ishlatish](iphone-without-computer.uz.md) · [iPhone uchun bepul ilovalar](iphone-apps.uz.md).

O‘chirish uchun sing-box’da VPN’ni o‘chiring. U qayta ulansa, VPN sozlamalarida talab bo‘yicha ulanishni o‘chiring.

[Proxy Workbench’ni bosh ekranga qo‘shish](iphone-home-screen.uz.md) · [Ilovasiz va App Store’siz](iphone-built-in-vpn.uz.md) · [Telegram](iphone-telegram.uz.md)

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
