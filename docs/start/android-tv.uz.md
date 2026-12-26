---
layout: guide
lang: uz
title: "Android TV, Google TV, TV pristavkalar, Apple TV, Samsung va LG"
description: "Ilovani Android TV, Google TV va Fire TV ga o‘rnating, Apple TV, Samsung va LG da nima ishlashini ko‘ring."
entrance: open
order: 20
---

# Android TV, Google TV, TV pristavkalar, Apple TV, Samsung va LG

[English](android-tv.md)

Android TV, Google TV, TV pristavkalar va Fire TV da (APK fayl o‘rnatish mumkin bo‘lgan joyda) ilova bevosita televizorga o‘rnatiladi. Androidsiz televizorlar va Apple TV uchun marshrutizator, butun ekranni aks ettirish, HDMI kabel yoki mavjud bo‘lsa proksi sozlamasidan foydalaning.

Televizoringizda qaysi tizim borligini bilmaysizmi? [Mening televizorimga qaysi usul mos](tv-brands.uz.md). Fire TV Stick uchun [Fire TV](fire-tv.uz.md)ga qarang (Fire OS 8 yoki undan yangisi kerak). Tizen va webOS uchun [Samsung va LG](tv-samsung-lg.uz.md)ga qarang.

**Kerakli tugma: Ulanish**

## Android TV, Google TV, pristavka yoki Fire TV da

Android 10 yoki undan yangisi kerak. `android-arm64.apk` faylini oling. Televizor uni rad etsa, `android-armv7.apk` ni oling. [Qaysi faylni tanlash kerak](../phone/personal-vpn-android.md#which-file-to-take).

### APK faylni televizorga qanday o‘tkazish kerak

- **Televizordagi brauzer yoki Downloader orqali.** Televizorda brauzer yoki Downloader ilovasini oching, [yuklab olish sahifasiga](https://proxyworkbench.com/download.uz.html) o‘ting va Android APK faylini yuklab oling.
- **USB fleshka orqali.** APK faylini kompyuterda yuklab oling, fleshkaga nusxalang, fleshkani televizorga ulang va fayl menejeri bilan oching.
- **Wi-Fi orqali ulashish bilan Android telefondan.** Telefonda **Workbench VPN**ni oching, **Yana → Ilovani ulashish → GitHub ochilmayaptimi? → Wi-Fi orqali ulashish**ni bosing. Shu Wi-Fi’dagi televizor brauzeri yoki Downloader’da telefonda ko‘rsatilgan manzilni oching, kod raqamini kiriting va APK faylini internetsiz ham yuklab oling.

### O‘rnatishga ruxsat bering va pult bilan ulaning

Menyu nomlari tizim versiyasiga qarab biroz farq qilishi mumkin.

- Android TV va Google TV da Settings → System → About (eski Android TV da: Settings → Device Preferences → About) bo‘limini oching, Android TV OS build (yoki Build) bandini tanlab, Developer options’ni ochish uchun OK tugmasini 7 marta bosing. Keyin Settings → Apps → Security & restrictions (yoki Special app access → Install unknown apps) bo‘limini oching va brauzer, Downloader yoki fayl menejeriga ruxsat bering.
- Fire TV da Settings → My Fire TV (yoki Device & Software) → About bo‘limini oching, Developer Options’ni ochish uchun qurilma nomida Select tugmasini 7 marta bosing, Back tugmasini bosib Developer Options’ni oching va Downloader yoki brauzer uchun Install Unknown Apps (yoki Apps from Unknown Sources)ni yoqing.

1. APK faylini o‘rnating va televizor ilovalari ro‘yxatidan **Workbench VPN**ni oching.
2. Tanlangan band yorqin hoshiya bilan ajratiladi. Avval katta **Ulanish** tugmasi tanlanadi: **OK** tugmasini bosing.
3. Strelka tugmalari bilan **Tushundim, ulanish** yoki **Begonalar serverlarisiz**ni tanlang, keyin Android VPN ruxsat so‘rovini tasdiqlang. Back tugmasi oldingi ekranga qaytaradi; oxirgi qatordan pastga bossangiz, pastki yorliqlarga o‘tasiz.
4. O‘rnatishdan keyin brauzer yoki Downloader uchun noma’lum ilovalarni o‘rnatish ruxsatini o‘chiring.
5. Televizor qayta yoqilganda ilova o‘zi ishga tushishi uchun **Yana → Avtomatik yoqish**ni oching va Android sozlamalarida Always-on VPN’ni yoqing.

Ilova to‘g‘ridan-to‘g‘ri televizorda ishlaganda do‘kon, videolar, yuklamalar va ilovalar VPN orqali o‘tadi. **Yana → VPN’dan foydalanadigan ilovalar**da o‘chirilgan ilovalar to‘g‘ridan-to‘g‘ri ulanadi. Tanlangan server UDPni o‘tkazsa, UDP orqali onlayn o‘yinlar ham ishlaydi.

Ilovani o‘rnatishni istamasangiz, Android TV va Google TV da Settings → Network & Internet → Wi-Fi tarmog‘ingiz → Proxy settings → Manual bo‘limida qo‘lda proksi ham bor. [Televizor, konsol yoki marshrutizator](tv-console-router.uz.md)da yozilganidek telefon yoki kompyuterdan ulashing, biroq ilovani to‘g‘ridan-to‘g‘ri o‘rnatish yaxshiroq.

## Androidsiz televizorlar: Samsung, LG va boshqalar

Aksariyat uy Samsung (Tizen) va LG (webOS) televizorlarining tarmoq menyusida proksi sozlamasi yo‘q: faqat IP va DNS mavjud. Qo‘lda proksi faqat ayrim eski yoki tijorat modellarida uchraydi.

- **Apple TV (tvOS).** Oddiy Apple TV modellarida Wi-Fi yoki Network sozlamalarida qo‘lda proksi menyusi yo‘q (tvOS’da proksi faqat MDM yoki Apple Configurator konfiguratsiya profillari bilan o‘rnatiladi). App Store’dagi bepul VPN ilovasidan (tvOS 17 yoki yangisi), uy shlyuzidan, marshrutizatordan, AirPlay orqali butun ekranni aks ettirishdan yoki HDMI kabeldan foydalaning. [VPN orqali Apple TV](apple-tv.uz.md)ga qarang.
- **Agar televizorda proksi sozlamasi bo‘lsa.** VPNni Android telefondan (**Yana → VPNni ulashish**) yoki kompyuterdan (**All ways and settings → Connect a phone, a TV, a console or a router → TV and console**; kompyuterdagi dastur hozircha inglizcha) ulashing. Televizor proksi menyusiga manzil va portni kiriting, login va parolni bo‘sh qoldiring va **Ha, ruxsat berish**ni bosing. Proksi orqali do‘kon, videolar va yuklamalar VPNdan o‘tadi (faqat TCP); UDP orqali onlayn o‘yinlar va proksini e’tiborsiz qoldiradigan ilovalar uni chetlab o‘tadi. Ulashish to‘xtaganda televizorda yana internet ishlashi uchun proksini o‘chiring.
- **HDMI kabel yoki butun ekranni aks ettirish.** Proxy Workbench ishlayotgan kompyuterni televizorga HDMI kabel bilan ulang va videoni kompyuterda oching. Video pleyer ichidagi cast yoki AirPlay tugmasi yordam bermaydi, chunki televizor videoni o‘zi, VPNni chetlab o‘tib yuklaydi. O‘rniga butun ekranni aks ettiring (ayrim pullik xizmatlar buni taqiqlaydi).
- **Linuxda uy shlyuzi.** Agar marshrutizatorga Ethernet kabel bilan ulangan, Docker ishlaydigan va doim yoqilgan Linux kompyuteringiz bo‘lsa, marshrutizatorga tegmasdan [butun uy uchun VPN](home-gateway.uz.md)ni ishga tushirishingiz va Samsung, LG yoki Apple TV da faqat IP, Gateway va DNS kiritishingiz mumkin.
- **Marshrutizator.** WireGuard yoki OpenClash hamda [o‘z serveringiz](i-have-a-key.uz.md) o‘rnatilgan marshrutizator kompyuter o‘chiq paytda ham ishlaydi. [Televizor, konsol yoki marshrutizator](tv-console-router.uz.md)ga qarang.

## Ishlamasa

- **APK o‘rnatilmayapti.** `android-armv7.apk` faylini sinab ko‘ring va qurilmada Android 10 yoki undan yangisi ekanini tekshiring.
- **Pristavka Android VPN ruxsat so‘rovini ko‘rsatmayapti.** Ayrim TV pristavkalarda bu oyna olib tashlangan va ilova bu haqda xabar beradi. O‘rniga HDMI kabel yoki marshrutizatordan foydalaning.
- **Samsung, LG yoki Apple TV da proksi menyusi yo‘q.** Oddiy Tizen, webOS va tvOS modellarida bu normal hol. Marshrutizator, butun ekranni aks ettirish yoki HDMI kabeldan foydalaning.
- **Ulashish to‘xtagandan keyin televizorda internet yo‘qoldi.** Televizor tarmoq sozlamalarida qo‘lda proksini o‘chiring.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
