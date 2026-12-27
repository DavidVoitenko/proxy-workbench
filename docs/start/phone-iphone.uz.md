---
layout: guide
lang: uz
title: "iPhone ulash: uchta usul"
description: "Kompyuteringizdan bepul serverlar bilan, bir xil Wi-Fi orqali ilovalarsiz yoki o‘z proksingiz bilan."
entrance: open
order: 3
---

# iPhone ulash: uchta usul

[English](phone-iphone.md)

**Telefon va boshqa qurilmalar → iPhone va Apple TV → Serverni avtomatik almashtiruvchi VPN**

iPhone yoki iPad’ga bepul sing-box ilovasini o‘rnating. Ilovada “Yangi profil” → “QR-kodni skanerlash” bandini tanlang. Profilni saqlang va VPN’ga ruxsat bering. Bu kompyutersiz ishlaydi. Ro‘yxat avtomatik yangilanadi. Ommaviy server egalari qaysi saytlarga kirganingizni ko‘rishi mumkin.

[sing-box · Sozlamali profil](iphone-auto-switch.uz.md) · [Ilovasiz va App Store’siz](iphone-built-in-vpn.uz.md) · [Proxy Workbench’ni bosh ekranga qo‘shish](iphone-home-screen.uz.md)

Kompyuter yo‘qmi? [iPhone’da kompyutersiz bepul VPN sozlang](iphone-without-computer.uz.md). Qaysi usul mos kelishini bilmayapsizmi? [Uchta qisqa savolga javob bering](iphone.uz.md).

Kompyuterdagi dastur hozircha o‘zbek tilida mavjud emas va inglizcha ko‘rsatiladi. Shuning uchun uning tugmalari nomi bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

**Avval kompyuterda:** Proxy Workbench’ni oching, **Internet**ni tanlang, **All ways and settings** (Barcha usullar va sozlamalar), keyin **Connect a phone, a TV, a console or a router** (Telefon, televizor, konsol yoki routerni ulash) va **iPhone va Apple TV** tugmasini bosing. Ilova hali yo‘qmi? [Yuklab oling](https://proxyworkbench.com/download.uz.html) va [xavfsiz oching](../program/download-warnings.md#if-your-system-warns-about-a-download).

| | Nima kerak | Uydan tashqarida ishlaydimi |
| --- | --- | --- |
| [1. Bepul serverlar bilan](#1-bepul-serverlar-bilan) | O‘zingizning hech narsangiz kerak emas | Ha, ro‘yxatdagi serverlar ishlab turguncha |
| [2. Ilovalarsiz](#2-ilovalarsiz-shu-wi-fi-orqali) | Yoniq turadigan kompyuter | Yo‘q |
| [3. Shaxsiy proksi bilan](#3-shaxsiy-proksi-bilan) | O‘zingiz sotib olgan proksi | Ha |

## 1. Bepul serverlar bilan

1. Kompyuterda **With free servers** (Bepul serverlar bilan)ni tanlang va **Find servers and show the code** (Serverlarni topish va kodni ko‘rsatish) tugmasini bosing. Kompyuter bepul serverlarni topadi, tekshiradi va kodni ko‘rsatadi.
2. iPhone kamerasini kodga qarating va sahifani oching. Safari ulanish himoyalanmagani haqida ogohlantiradi. Bu normal holat, chunki sahifa o‘z kompyuteringizda joylashgan: **Show Details**, keyin **visit this website** tugmasini bosing.
3. Sahifa o‘zi to‘ldiriladi. Faqat kod so‘ragandagina kompyuter ko‘rsatgan kodni kiriting va **Receive** (Qabul qilish) tugmasini bosing.
4. Ilova nomi yozilgan **Install** (O‘rnatish) tugmasini bosing va uni App Store’dan yuklab oling.
5. Sahifaga qayting va o‘sha nomli **Add to** (Qo‘shish) tugmasini bosing.
6. O‘sha ilovada ulanishni yoqing. iPhone VPN konfiguratsiyasi haqida so‘raydi: **Allow** tugmasini bosing.
7. Avval ochilmagan saytni oching.

<img src="../assets/screenshots/open/phone-qr.webp" alt="Kompyuter iPhone uchun kod ko‘rsatmoqda" width="440">

Kompyuter yoniq turganda va ikkalasi bir xil Wi-Fi’da bo‘lganda telefondagi ro‘yxat o‘zi yangilanadi. Uydan tashqarida telefon oxirgi ro‘yxatni saqlab qoladi, bepul serverlar esa tez ishdan chiqadi.

Bu serverlarni begona odamlar yuritadi va qaysi saytlarni ochganingizni ko‘radi. Ular orqali parol kiritmang va bankingizni ochmang.

## 2. Ilovalarsiz, shu Wi-Fi orqali

**Uydagi Wi-Fi**

Bu tarmoqdagi iPhone va iPad uchun. Bu kompyuterni yoqilgan holda qoldiring va barcha saytlar uchun server orqali ulang. Profil Wi-Fi va proksini sozlaydi. Parol qurilmadagi profilda qoladi. Bu kompyuter ishlamasa, Safari’da sahifa yuklanmay turadi yoki xato chiqadi. Proksidan foydalanmaydigan ilovalar bevosita ulanishi mumkin. Ulashish o‘zingiz o‘chirguningizcha davom etadi.

**QR-kodni ko‘rsatish** · Uy tarmog‘ida 5 daqiqa ichida bir marta yuklab olish. Kodni boshqalarga ko‘rsatmang. Shu tarmoqda uni Safari’da oching. Ogohlantirish chiqsa, manzil va sertifikatning barmoq izini solishtiring. Yuklab olishga ruxsat bering. 8 daqiqa ichida “Sozlamalar” → “Profil yuklab olindi” → “O‘rnatish” bandini oching.

**Barcha qurilmalar bilan ulashishni to‘xtatish** · Ulashish to‘xtatildi. Oldingi ulanishni tiklash uchun qurilma sozlamalaridan Wi-Fi profilini olib tashlang.

### Bu kompyuter orqali ulanishning boshqa usullari

1. Kompyuterda **Connect** (Ulanish) tugmasini bosing va **You are connected** (Ulandingiz) yozuvini kuting.
2. **Without apps, over this Wi-Fi** (Ilovalarsiz, shu Wi-Fi orqali)ni tanlang. Kod chiqadi.
3. Uni iPhone bilan skanerlang va sahifada **Copy the address** (Manzilni nusxalash) tugmasini bosing.
4. iPhone’da **Settings → Wi-Fi** bo‘limini oching va tarmog‘ingiz yonidagi “i” belgisini bosing.
5. Eng pastda **Configure Proxy** bo‘limini oching, **Automatic**ni tanlang, **URL** maydoniga manzilni joylang va **Save** tugmasini bosing.
6. Sahifaga qayting va **Check** (Tekshirish) tugmasini bosing.

Bu Safari va aksariyat ilovalarda ishlaydi. Qo‘ng‘iroqlar, o‘yinlar, pochta va ba’zi messenjerlar kompyuterdan chetlab o‘tadi. Telegram uchun o‘sha sahifada alohida tugma bor. Bu kompyuterda o‘chirmaguningizcha bir vaqtda sakkiztagacha qurilmada ishlaydi: keyingi telefon uchun **One more phone** (Yana bir telefon) tugmasini bosing. Kompyuter o‘chirilgan bo‘lsa yoki taxminan bir yarim daqiqa ulanishsiz qolsa, iPhone bu haqda aytmaydi: u to‘g‘ridan-to‘g‘ri internetga chiqadi va saytlar haqiqiy manzilingizni ko‘radi. Ulanish qaytganda o‘sha manzil yana ishlaydi. Yangi kod va yangi manzil faqat router kompyuterga boshqa manzil bergandagina kerak bo‘ladi.

**Ishni tugatganingizda** o‘sha joyda **Off**ni tanlang. Aks holda kompyuter o‘chirilganida saytlar sekin ochiladi, umuman ochilmaydi yoki to‘g‘ridan-to‘g‘ri ochilib, haqiqiy manzilingizni ko‘rsatadi.

## 3. Shaxsiy proksi bilan

1. Kompyuterda [proksingizni qo‘shing](own-proxy.uz.md) va ulaning.
2. **All ways and settings** (Barcha usullar va sozlamalar), keyin **Connect a phone, a TV, a console or a router** (Telefon, televizor, konsol yoki routerni ulash), **iPhone va Apple TV** va **With my server** (Mening serverim bilan)ni bosing. Kod chiqadi.
3. iPhone’da birinchi usulning 2 dan 7 gacha bo‘lgan qadamlarini bajaring.

Shundan keyin telefon kompyutersiz ishlaydi. Kod proksingizga kirish imkonini beradi, shuning uchun uni begonalarga ko‘rsatmang. [O‘z serveringiz](i-have-a-key.uz.md) havolasi ham telefonga xuddi shunday o‘tkaziladi.

## Ishlamasa

- **Sahifa telefonda ochilmayapti.** Telefon o‘sha Wi-Fi tarmog‘ida ekanini tekshiring. Mehmon tarmog‘i ko‘pincha qurilmalarni bir-biridan ajratib qo‘yadi.
- **App Store’da bu ilova yo‘q.** Tanlov hisobingiz mamlakatiga bog‘liq. Kompyuterda **Choose another app** (Boshqa ilova tanlash) tugmasini bosing.
- **Ilova darhol pul so‘rayapti.** Ishlab chiquvchi nomini sahifadagi nom bilan solishtiring: o‘xshash soxta ilovalar bor. Ba’zi halol ilovalar ham pulli, shuning uchun boshqasini tanlang.
- **Telefon ulangan, lekin saytlar ochilmayapti.** Kodni qayta ko‘rsatib, yangi ro‘yxatni o‘tkazing yoki ikkinchi usulni tanlang.
- **O‘z proksingiz mos kelmayapti.** Kompyuter buni aytadi va sababini ko‘rsatadi. **Choose another app** (Boshqa ilova tanlash) tugmasini bosing.
- **Kompyuteringiz yo‘q.** [Kompyutersiz bepul VPN qo‘llanmasidan](iphone-without-computer.uz.md) foydalaning. O‘z proksingiz bilan uchinchi usul uchun yaqiningizdagi odamning kompyuteri bir marta yetarli.

Bu ilovalarni boshqa odamlar yaratadi va bu loyiha ularni nazorat qilmaydi.

Shuningdek qarang: [bitta faylda shifrlangan DNS va Wi-Fi proksi](iphone-dns-proxy.uz.md) · [kompyutersiz beshta bepul ilova](iphone-apps.uz.md).

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)da yozing.
