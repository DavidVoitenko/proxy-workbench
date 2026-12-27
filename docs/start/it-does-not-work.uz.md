---
layout: guide
lang: uz
title: "Ishlamayapti: endi nima qilaman"
description: "Ilova ko‘rsatgan xabarni toping va qaysi tugmani bosishni bilib oling."
entrance: both
order: 1
---

# Ishlamayapti: endi nima qilaman

[English](it-does-not-work.md)

**iPhone / iPad**. sing-box’da tanlangan profilni va VPN yoqilganini tekshiring. Tezkor buyruq ishlamasa, VPN’ni o‘sha yerda yoqing. Serverlar ro‘yxatini yangilang, boshqa mamlakatni tanlang va qayta tekshiring. [Sozlamalar qanday ishlaydi?](iphone-auto-switch.uz.md) · [Ilovasiz va App Store’siz](iphone-built-in-vpn.uz.md)

Kompyuterda chap tomondan **Internet**ni tanlang va katta yozuvga qarang: unda nima bo‘layotgani aytiladi. Android telefonda [Hammasi joyidami](#hammasi-joyidami) bo‘limidan boshlang. Chap tomonda **Internet** yo‘qmi? [Yuklab olish sahifasidan](https://proxyworkbench.com/download.uz.html) 4.0.0 yoki undan keyingi versiyani yuklab oling.

Kompyuter dasturida hali o‘zbek tili yo‘q, u ingliz tilini ko‘rsatadi. Ushbu qo‘llanmadagi nomlar unda quyidagicha ko‘rinadi:

Katta satr: **Not connected** (Ulanmagan), **Looking for a server** (Server qidirilmoqda), **You are connected** (Ulandingiz), **On, without a server** (Yoqilgan, serversiz), **Weak connection** (Ulanish sust, qayta ulanmoqda), **Not yet** (Hali emas), **No internet** (Internet yo‘q).

Tugmalar va boshqa so‘zlar: **Try again** (Qayta urinib ko‘ring), **All ways and settings** (Barcha usullar va sozlamalar), **Find out why a site does not open** (Sayt nima uchun ochilmayotganini aniqlash), **For experienced people** (Tajribali foydalanuvchilar uchun), **My servers** (Serverlarim), **Check all** (Hammasini tekshirish), **Does not work** (Ishlamayapti), **Connect** (Ulanish), **Disconnect** (Uzish), **Details** (Batafsil), **Restore the settings** (Sozlamalarni tiklash), **How it works** (Qanday ishlaydi), **It did not work? Write to us** (Ishlamadimi? Bizga yozing), **Copy and open Telegram** (Nusxalab Telegram’ni ochish), **Copy and open GitHub** (Nusxalab GitHub’ni ochish), **Only copy** (Faqat nusxa), **Copy report** (Hisobotni nusxalash).

**Sizga kerakli tugma: Qayta urinib ko‘ring**

## Yozuvda nima deyilgan

| Nima ko‘ryapsiz | Nima qilish kerak |
| --- | --- |
| **Ulanmagan** | Katta dumaloq tugmani bosing. |
| **Server qidirilmoqda** degan yozuv uch daqiqadan ko‘p turibdi | To‘xtatish tugmasini, keyin yana ishga tushirish uchun o‘sha tugmani bosing. |
| **Ulandingiz** yoki **Yoqilgan, serversiz**, ammo sayt ochilmayapti | Sahifani yangilang. Hali ham ochilmayaptimi? **Barcha usullar va sozlamalar**, keyin **Sayt nima uchun ochilmayotganini aniqlash** tugmasini bosing va [manzilini kiriting](site-does-not-open.uz.md). |
| **Ulanish sust, qayta ulanmoqda** | Bir daqiqa kuting. Ilova boshqa serverni tanlayapti. |
| **Hali emas** | **Qayta urinib ko‘ring** tugmasini bosing, keyin boshqa Wi-Fi yoki telefonning ulanish nuqtasini sinab ko‘ring. |
| **Internet yo‘q** | Wi-Fi yoki kabelni tekshiring. Internet bo‘lmasa, ilova yordam bera olmaydi. |

## O‘z proksingiz javob bermayapti

1. **Barcha usullar va sozlamalar**, keyin **Tajribali foydalanuvchilar uchun** va **Serverlarim** tugmalarini bosing.
2. **Hammasini tekshirish** tugmasini bosing. Ishlayotgan proksi yoki server yonida, masalan, **84 ms** ko‘rsatiladi.
3. Hammasida **Ishlamayapti** deb turibdimi? Sotuvchidan boshqa proksi so‘rang. Yoki ularni olib tashlab, **Internet**ga qayting va **Ulanish** tugmasini bosing: ilova bepul serverlarni qidiradi.

<!-- screenshot: ../assets/screenshots/open/keys-checked.png | alt: Tekshiruvdan keyingi serverlar ro‘yxati, javob vaqtlari va Ishlamayapti belgisi -->

## Internet butunlay uzildi

Hozir shu qismni suratga oling: internet bo‘lmasa, bu sahifani qayta ocholmaysiz.

1. Proxy Workbench’ni ishga tushiring va **Internet** bo‘limini tanlang. Kompyuterning tarmoq sozlamalari tiklanmagan deb turibdimi? **Batafsil**, keyin **Sozlamalarni tiklash** tugmasini bosing. Katta tugmada **Uzish** deb yozilgan bo‘lsa, uni bosing.
2. Ilova ishga tushmayaptimi? Proksini qo‘lda o‘chiring.
   - **Windows:** **Sozlamalar → Tarmoq va internet → Proksi** bo‘limini ochib, **Proksini qo‘lda sozlash**ni toping. Windows 11’da **Proksi-serverdan foydalanish** yonidagi tugmani bosib, kalitni o‘chiring va **Saqlash**ni bosing. Windows 10’da **Proksi-serverdan foydalanish**ni o‘chiring.
   - **Mac:** **Tizim sozlamalari → Tarmoq** bo‘limini oching, ulanishni tanlang va **Batafsil → Proksilar** bo‘limiga o‘ting. **Veb-proksi (HTTP)** va <strong>Xavfsiz veb-proksi (HTTPS)</strong>ni o‘chirib, **OK**ni bosing.

## Hammasi joyidami

Android ilovasida **Yana**, keyin **Yordam** bo‘limini oching va birinchi qatordagi **Hammasi joyidami**ni bosing. Ulanish amalga oshmagandan keyin shu qator **Boshqa yo‘llar** ostida ham chiqadi.

1. **Tekshirish**ni bosing.
2. Bir necha soniya kuting. Ilova internetni, telefon sozlamalarini, serverlar ro‘yxatini va VPNni tekshiradi, avval nimani tuzatish kerakligini aytadi.
3. Har bir qatorda holat va ilova yordam bera oladigan joylarda bitta tugma ko‘rsatiladi. Eng pastda avval nima qilish kerakligini aytadigan qisqa yozuv bor.
4. Loyiha jamoasiga yozmoqchi bo‘lsangiz, **Hisobotni nusxalash**ni bosing. Matnda manzillar, tarmoq, sayt yoki ilova nomlari bo‘lmaydi.

Manzilingizni yashirganingizda yoki ikki karra himoyadan foydalanganingizda, rozilik bermasangiz, tarmoq bevosita tekshirilmaydi.

## Boshqalardan so‘rang

1. Kompyuterda xato kartasida, ulanishni tekshirish bo‘limida yoki **Qanday ishlaydi** bo‘limida **Ishlamadimi? Bizga yozing** tugmasini bosing. Android telefonda **Hozircha ulana olmadik** kartasida yoki **Yana** bo‘limida **Ishlamadimi? Bizga yozing**ni bosing.
2. Nimani ochmoqchi bo‘lganingizni va nima yuz berganini yozing. Parollar, kalitlar va shaxsiy manzillarni qoldirib keting. Yozganingiz ostidagi tayyor matnni o‘qing.
3. **Nusxalab Telegram’ni ochish** (GitHub hisobi kerak emas) yoki **Nusxalab GitHub’ni ochish**ni tanlang, keyin matnni chatga yoki yangi muhokamaga joylashtiring. Ikkalasi ham hozir bloklangan bo‘lsa, **Faqat nusxa**ni tanlab, keyinroq yuboring. Ilova o‘zi hech narsa yubormaydi.

## Ish bermasa

- **Tizim ilovani ochishga ruxsat bermayapti.** [Ilovani xavfsiz ochish yo‘li](../program/download-warnings.md#if-your-system-warns-about-a-download) bilan tanishing.
- **Ulangan, lekin hech narsa ochilmayapti.** [Tartib bo‘yicha beshta sabab](connected-but-nothing-opens.uz.md).
- **Boshqa VPN xalaqit bermoqda.** [Uni o‘chiring yoki olib tashlang](turn-off-vpn.uz.md).
- **VPN uchun pul yechib olindimi?** [Qanday bekor qilish kerak](cancel-vpn-subscription.uz.md).
- **Proksilar juda kam.** [Ishlaydigan bepul proksilarni topish](find-free-proxies.uz.md) qo‘llanmasini ko‘ring.
- **Telefondagi ilova ishlamayapti.** [Android](phone-android.uz.md#ishlamasa) yoki [iPhone](phone-iphone.uz.md#ishlamasa) qo‘llanmasini ko‘ring.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
