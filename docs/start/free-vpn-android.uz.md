---
layout: guide
lang: uz
title: "Android uchun ro‘yxatdan o‘tishsiz bepul VPN"
description: "Android 8 yoki yangisida hisobsiz, reklamasiz va minimal ruxsatlar bilan Workbench VPN’ni APK fayldan to‘g‘ridan-to‘g‘ri o‘rnating."
entrance: open
order: 63
---

# Android uchun ro‘yxatdan o‘tishsiz bepul VPN

[English](free-vpn-android.md)

**Workbench VPN** Android 8 yoki undan yangi telefon va planshetlar uchun bepul, ochiq kodli (GPL-3.0) ilova. U hisob so‘ramaydi, reklama ko‘rsatmaydi, kompyuter talab qilmaydi va bitta bosish bilan ulanish imkonini beradi.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.uz.html">Proxy Workbench’ni yuklab olish</a></p>

## Android’da qanday o‘rnatish va ulanish mumkin

1. Telefonda [yuklab olish sahifasini](https://proxyworkbench.com/download.uz.html#android) oching va `.apk` faylini yuklab oling. `ARM64` deyarli barcha zamonaviy telefonlarga tushadi; eski qurilmalar va ayrim TV-pristavkalarga `ARMv7` kerak.
2. Faylni oching. Android so‘raganda brauzerga ilovalarni o‘rnatishga ruxsat bering, keyin **O‘rnatish**ni bosing.
3. **Workbench VPN** ilovasini ishga tushiring, **Boshlash**, keyin **Ulanish**ni bosing. Bepul serverlar haqidagi eslatmani o‘qing va **Tushundim, ulanish** yoki **Begonalar serverlarisiz**ni tanlang.
4. Android’ning VPN so‘rovini tasdiqlang. **Ulangan** yozuvini ko‘rgach, kerakli sayt yoki ilovani oching.
5. Shundan keyin Android sozlamalarini oching, “noma’lum ilovalar” deb qidiring va brauzeringiz uchun o‘rnatish ruxsatini o‘chirib qo‘ying.

**Mamlakatlar**, **Nima uchun** (Video, Qo‘ng‘iroqlar, O‘yinlar, Sun’iy intellekt), **Yopiq** va **Ikki karra** himoya hamda **VPNni ulashish** bilan to‘liq qo‘llanma: [Android telefon qo‘llanmasi](phone-android.uz.md). Bepul serverlar begonalarga tegishli: ular orqali bank amallari bajarishdan va parol kiritishdan saqlaning ([Bu qanchalik xavfsiz?](is-it-safe.uz.md)).

## Nima uchun ilova Google Play’da emas, APK ko‘rinishida?

Ilova GitHub Releases’da do‘kon hisobisiz va reklamasiz, SHA-256 nazorat yig‘indisi bo‘lgan imzolangan APK sifatida joylashtiriladi. Uni doim faqat loyihaning yuklab olish sahifasidan oling, hech qachon chatlardan emas. Agar Android tasdiqlanmagan ilovalar uchun dasturchi tasdig‘ini talab qilsa, [USB kabel orqali o‘rnatish](phone-android.uz.md#by-cable) ham mumkin.

## Qaysi Android versiyasi va ruxsatlar kerak?

Android 8 yoki undan yangisi kerak. U faqat VPN ruxsatini, QR-kod skanerlaganingizdagina kamera ruxsatini va o‘z yangilanishlarini o‘rnatish ruxsatini so‘raydi. Kontaktlar, joylashuv, fayllar yoki xabarlarni hech qachon so‘ramaydi ([ruxsatlar izohi](android-permissions.uz.md)).

## Bank ilovamni VPN’dan tashqarida qanday qoldiraman?

**Yana → VPN’dan foydalanadigan ilovalar** bo‘limini oching va ro‘yxatda bank ilovangizni o‘chirib qo‘ying. Ilovalarni nomi bo‘yicha qidirish hamda Android Auto, SMS/RCS yoki Wi-Fi qo‘ng‘iroqlarni VPN’dan tashqarida qoldirish ham mumkin.

## Ishlamasa

- **Samsung o‘rnatishni bloklayapti.** O‘rnatish paytida **Settings → Security and privacy** bo‘limida **Auto Blocker**ni o‘chiring, keyin yana yoqib qo‘ying.
- **“There was a problem parsing the package.”** **Settings → About phone** bo‘limini tekshiring: Android 8 yoki undan yangisi kerak. Eski telefonlar kompyuterdan ulashilgan VPN’dan foydalanishi mumkin ([batafsil](tv-console-router.uz.md)).
- **“App isn’t compatible.”** Yuklab olish sahifasidan `ARMv7` APK’ni sinab ko‘ring (yoki Chromebook va emulyator uchun `x86-64`).
- **Boshqa VPN ishlamoqda.** Android bir vaqtning o‘zida faqat bitta VPN’ga ruxsat beradi. Avval boshqa ilovani uzing.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
