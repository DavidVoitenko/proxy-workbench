---
layout: guide
lang: uz
title: "Jurnalistlar uchun eslatma"
description: "VPN nimani himoya qiladi, nimani yashirmaydi va qachon buning o‘rniga Tor Browser ishlatish kerak."
entrance: open
order: 4.3
---

# Jurnalistlar uchun eslatma

[English](for-journalists.md)

Siz maxfiy manbalar yoki bloklangan saytlar bilan ishlaysiz hamda VPN nimani himoya qilishini, nimani ochiq qoldirishini va qachon Tor kerakligini bilishingiz zarur.

1. Istalgan VPN cheklovlarini biling. VPN ishonchni internet provayderingizdan server egasiga ko‘chiradi. Manbalar, qoralamalar, hisoblar yoki parollar uchun hech qachon begonalarning bepul serverlarini ishlatmang ([Bu qanchalik xavfsiz?](is-it-safe.uz.md)). Provayderingiz VPN’ni baribir sezishi mumkin, tizimga kirgan har qanday saytingiz esa hisobingizni biladi.
2. Kundalik ish uchun o‘z serveringiz yoki ikkita bosqichdan foydalaning. [O‘z serveringiz](own-server.uz.md) afzalroq. Hech bir server ham manzilingizni, ham saytlaringizni ko‘rmasligi kerak bo‘lsa, **Ikki karra** yoki **Yopiq** himoyani tanlang (kompyuterda **Internet → All ways and settings → Protection: usual, sealed, double or Tor**; Android’da **Yana → Himoya**; [Ikki karra himoya](../vpn/double-protection.md)ga qarang) va uzilishdan himoya bilan **Entire computer** (Butun kompyuter)ni yoqing ([VPN orqali nima o‘tishini tanlash](whole-computer.uz.md)).
3. Shaxsiyat yoki manbani himoya qilish uchun Tor Browser’dan foydalaning. Oddiy brauzer VPN yoki ilovaning **Through Tor** (Tor orqali) yo‘nalishi orqali ham cookie va brauzer izlarini ochib beradi. Rasmiy [Tor Browser](https://www.torproject.org/download/)ni yuklab oling va [Tor Browser qo‘llanmasini](https://tb-manual.torproject.org/) o‘qing. Proxy Workbench tezroq usullar ishlamaganda ko‘priklar bilan **Through Tor** yo‘lini ham ishlata oladi ([Tor va WARP](../vpn/tor-and-warp.md)), biroq tarmoq Tor’ni baribir sezishi mumkin.
4. VPN belgisi xavf tug‘dirganda telefondagi ko‘rinishni kamaytiring. Android’da neytral belgi va nom (Kalkulyator, Eslatmalar, Ob-havo yoki Soat), ilova qulfi yoki **Hammasini o‘chirish** uchun **Yana → Ko‘zga tashlanmaydigan ilova**ni oching. Android tizim sozlamalarida haqiqiy nomni, ulangan paytda esa holat satrida VPN belgisini baribir ko‘rsatadi.
5. Yuklab olish bloklanganda ilovani internetsiz ulashing. Mahalliy Wi-Fi yoki fleshkadagi shifrlangan `.pwopen` fayl qadamlariga amal qiling ([Ilovani internetsiz uzatish](without-internet.uz.md)).

## Biror narsa noto‘g‘ri ketsa

Maxfiy ma’lumot yuborishni to‘xtating. GitHub’da maxfiy tafsilotlarni ochiq joylashtirmang, chunki xabarlar va yulduzchalar hisob nomingiz yonida ko‘rinadi. Begona serverda kirish ma’lumotlarini kiritgan bo‘lsangiz yoki [sertifikat ogohlantirishini](certificate-error.uz.md) ko‘rgan bo‘lsangiz, [Bu qanchalik xavfsiz?](is-it-safe.uz.md) sahifasidagi tiklash qadamlarini bajaring.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
