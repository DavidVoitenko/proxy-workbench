---
layout: guide
lang: uz
title: "VPN orqali Apple TV"
description: "Apple TV (tvOS 17 yoki yangisi) da o‘z serveringiz uchun bepul App Store ilovasi bilan VPN sozlang yoki ilova o‘rnatmasdan Linux uy shlyuzidan foydalaning."
entrance: open
order: 20.8
---

# VPN orqali Apple TV

[English](apple-tv.md)

Bizning ilovamiz Apple TV da ishlamaydi. Sizda ikkita asosiy yo‘l bor: Apple TV ga (tvOS 17 yoki yangisi) bepul uchinchi tomon VPN ilovasini o‘rnatib, unga o‘z serveringizni yoki ochiq ro‘yxatimizni qo‘shish, yoxud Apple TV ga hech narsa o‘rnatmasdan simli Linux kompyuterda [uy shlyuzi](home-gateway.uz.md)ni ishga tushirish.

## 1. Apple TV dagi bepul App Store ilovasi (tvOS 17 yoki yangisi)

[tvOS 17](https://developer.apple.com/documentation/tvos-release-notes/tvos-17-release-notes) dan boshlab Apple TV HD va Apple TV 4K mahalliy VPN ilovalarini qo‘llab-quvvatlaydi. Bu mijoz ilovalari App Store’da bepul va ichki xaridlar yo‘q (AQSh do‘konida tekshirilgan; ular ushbu loyihadan tashqarida yaratilgan va mavjudligi Apple hisobingiz mamlakatiga bog‘liq):

- **Karing** ([App Store](https://apps.apple.com/app/id6472431552), dasturchi Supernova Nebula LLC, tvOS 17.0 yoki yangisi).
- **Happ - Proxy Utility for TV** ([App Store](https://apps.apple.com/app/id6748297274), dasturchi Flyfrog LLC, tvOS 17.6 yoki yangisi).

Bosqichlar:

1. Apple TV da App Store’ni oching va **Karing** yoki **Happ - Proxy Utility for TV** ilovasini o‘rnating. Soxtasini o‘rnatmaslik uchun dasturchi nomini tekshiring.
2. [O‘z serveringiz](i-have-a-key.uz.md) uchun havola tayyorlang yoki [serverlar sahifasi](https://proxyworkbench.com/servers.uz.html)dan mamlakat ro‘yxati havolasini nusxalang.
3. Havolani Apple TV ga qo‘shish uchun ilovaning import ekraniga (telefon yoki veb-manzil orqali) amal qiling.
4. Ulanishni boshlang va tvOS VPN so‘roviga ruxsat bering.

Ochiq ro‘yxatdagi bepul serverlar begonalarga tegishli bo‘lib, ular qaysi saytlar ochilganini ko‘radi: ular orqali muhim hisoblarga yoki bankka kirmang ([Bu qanchalik xavfsiz?](is-it-safe.uz.md)).

## 2. Linuxda uy shlyuzi (Apple TV ga ilova o‘rnatmasdan)

Marshrutizatorni o‘zgartirmasdan har qanday Apple TV modelida, jumladan eskilarida ham ishlaydi. Marshrutizatorga Ethernet kabel bilan ulangan va Docker ishlaydigan, doim yoqilgan Linux kompyuteringiz bo‘lishi kerak. Avval [menga mos keladimi](home-gateway.uz.md#menga-mos-keladimi) bo‘limini tekshiring.

1. Konteynerni ishga tushiring va [Butun uy uchun VPN](home-gateway.uz.md#sozlash) qo‘llanmasidagi `steps` buyrug‘ini bajaring.
2. Apple TV da **Settings → Network** bo‘limini oching va **Wi-Fi** yoki **Ethernet** ulanishingizni tanlang.
3. **Configure IP** ni oching, **Manual** ni tanlang va `steps` ko‘rsatgan qurilma IP manzili, tarmoq maskasi va marshrutizator (konteyner manzili)ni kiriting.
4. **Configure DNS** ni oching, **Manual** ni tanlang va konteyner manzilini kiriting.
5. Trafik faqat IPv4 ishlaydigan shlyuzni chetlab o‘tmasligi uchun marshrutizator sozlamalarida IPv6 ni o‘chiring ([IPv6 ni tekshirish](home-gateway.uz.md#ipv6ni-tekshiring)).

Apple TV ni oddiy internetga qaytarish uchun **Configure IP** va **Configure DNS** ni yana **Automatic** ga o‘tkazing.

## Boshqa usullar

- **AirPlay orqali butun ekranni aks ettirish:** Mac, iPhone yoki iPad da VPNni yoqing va butun ekranni Apple TV ga aks ettiring ([Apple AirPlay](https://support.apple.com/en-us/102661)). Video pleyer ichidagi AirPlay tugmasi VPNni chetlab o‘tadi, chunki Apple TV videoni o‘zi yuklaydi.
- **HDMI kabel yoki marshrutizator:** kompyuterni HDMI bilan ulang yoki [o‘z serveringiz bilan marshrutizator](tv-console-router.uz.md#tajribali-foydalanuvchilar-uchun-router) sozlang.

Oddiy Apple TV modellarida Wi-Fi sozlamalarida qo‘lda proksi menyusi yo‘q; tvOS da qo‘lda proksi uchun MDM konfiguratsiya profillari kerak.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
