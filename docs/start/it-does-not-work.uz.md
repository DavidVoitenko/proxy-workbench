---
layout: guide
lang: uz
title: "Ishlamayapti: endi nima qilaman"
description: "Ilova ko‘rsatgan xabarni toping va qaysi tugmani bosishni bilib oling."
entrance: both
order: 30
---

# Ishlamayapti: endi nima qilaman

[English](it-does-not-work.md)

Kompyuterda chap tomondan **Internet**ni tanlang va katta yozuvga qarang: unda nima bo‘layotgani aytiladi. Android telefonda [Hammasi joyidami](#hammasi-joyidami) bo‘limidan boshlang. Chap tomonda **Internet** yo‘qmi? [Yuklab olish sahifasidan](https://davidvoitenko.github.io/proxy-workbench/download.uz.html) 4.0.0 yoki undan keyingi versiyani yuklab oling.

Kompyuter dasturida hali o‘zbek tili yo‘q, u ingliz tilini ko‘rsatadi. Ushbu qo‘llanmadagi nomlar unda quyidagicha ko‘rinadi:

- Katta satr: **Not connected** (Ulanmagan), **Looking for a server** (Server qidirilmoqda), **You are connected** (Ulandingiz), **On, without a server** (Yoqilgan, serversiz), **Weak connection** (Ulanish sust, qayta ulanmoqda), **Not yet** (Hali emas), **No internet** (Internet yo‘q)
- Tugmalar va boshqa so‘zlar: **Try again** (Qayta urinib ko‘ring), **All ways and settings** (Barcha usullar va sozlamalar), **Find out why a site does not open** (Sayt nima uchun ochilmayotganini aniqlash), **For experienced people** (Tajribali foydalanuvchilar uchun), **My servers** (Serverlarim), **Check all** (Hammasini tekshirish), **Does not work** (Ishlamayapti), **Connect** (Ulanish), **Disconnect** (Uzish), **Details** (Batafsil), **Restore the settings** (Sozlamalarni tiklash), **Advanced mode** (Kengaytirilgan rejim), **How it works** (Qanday ishlaydi), **Report a problem** (Muammo haqida xabar berish), **Copy report** (Hisobotni nusxalash)

**Sizga kerakli tugma: Qayta urinib ko‘ring**

## Yozuvda nima deyilgan

| Nima ko‘ryapsiz | Nima qilish kerak |
| --- | --- |
| **Ulanmagan** | Katta dumaloq tugmani bosing. |
| **Server qidirilmoqda** degan yozuv uch daqiqadan ko‘p turibdi | To‘xtatish tugmasini, keyin yana ishga tushirish uchun o‘sha tugmani bosing. |
| **Ulandingiz** yoki **Yoqilgan, serversiz**, ammo sayt ochilmayapti | Sahifani yangilang. Hali ham ochilmayaptimi? **Barcha usullar va sozlamalar**, keyin **Sayt nima uchun ochilmayotganini aniqlash** tugmasini bosing va [manzilini kiriting](site-does-not-open.md). |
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
   - **Mac:** **Tizim sozlamalari → Tarmoq** bo‘limini oching, ulanishni tanlang va **Batafsil → Proksilar** bo‘limiga o‘ting. **Veb-proksi (HTTP)** va <b>Xavfsiz veb-proksi (HTTPS)</b>ni o‘chirib, **Tasdiqlash**ni bosing.

## Hammasi joyidami

Android ilovasida **Yana**, keyin **Yordam** bo‘limini oching va birinchi qatordagi **Hammasi joyidami**ni bosing. Ulanish amalga oshmagandan keyin shu qator **Boshqa yo‘llar** ostida ham chiqadi.

1. **Tekshirish**ni bosing.
2. Bir necha soniya kuting. Ilova internetni, telefon sozlamalarini, serverlar ro‘yxatini va VPNni tekshiradi, avval nimani tuzatish kerakligini aytadi.
3. Har bir qatorda holat va ilova yordam bera oladigan joylarda bitta tugma ko‘rsatiladi. Eng pastda avval nima qilish kerakligini aytadigan qisqa yozuv bor.
4. Loyiha jamoasiga yozmoqchi bo‘lsangiz, **Hisobotni nusxalash**ni bosing. Matnda manzillar, tarmoq, sayt yoki ilova nomlari bo‘lmaydi.

Manzilingizni yashirganingizda yoki ikki karra himoyadan foydalanganingizda, rozilik bermasangiz, tarmoq bevosita tekshirilmaydi.

## Boshqalardan so‘rang

1. Kompyuterda **Kengaytirilgan rejim**ni yoqing, **Qanday ishlaydi** bo‘limini oching va **Muammo haqida xabar berish** tugmasini bosing. Android telefonda yuqorida aytilganidek hisobotni nusxalab, 3-bosqichga o‘ting.
2. Nima qilganingizni yozing va **Hisobotni nusxalash** tugmasini bosing. Yozganlaringizni hamma o‘qiy oladi, shuning uchun havolalar, parollar va server manzillarini kiritmang.
3. Uni [loyiha muhokamalariga](https://github.com/DavidVoitenko/proxy-workbench/discussions) joylang. Istalgan tilda yozishingiz mumkin. Bepul GitHub hisobi kerak bo‘ladi, sayt esa ingliz tilida.

## Ish bermasa

- **Tizim ilovani ochishga ruxsat bermayapti.** [Ilovani xavfsiz ochish yo‘li](../program/download-warnings.md#if-your-system-warns-about-a-download) bilan tanishing.
- **Proksilar juda kam.** [Ishlaydigan bepul proksilarni topish](find-free-proxies.md) qo‘llanmasini ko‘ring.
- **Telefondagi ilova ishlamayapti.** [Android](phone-android.uz.md) yoki [iPhone](phone-iphone.md#if-it-did-not-work) qo‘llanmasini ko‘ring.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki [loyiha jamoasiga yozing](https://github.com/DavidVoitenko/proxy-workbench/discussions).
