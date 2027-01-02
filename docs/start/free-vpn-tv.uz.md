---
layout: guide
lang: uz
title: "Smart TV va TV-pristavkalar uchun bepul VPN"
description: "Workbench VPN’ni Android TV, Google TV va Fire TV’ga (Fire OS 7+) to‘g‘ridan-to‘g‘ri o‘rnating yoki Samsung, LG va Apple TV uchun halol yechimlarni ko‘ring."
entrance: open
order: 65
---

# Smart TV va TV-pristavkalar uchun bepul VPN

[English](free-vpn-tv.md)

Android TV, Google TV (Android 8+) va Fire TV’da (Fire OS 7+) **Workbench VPN**ni televizorga bepul va hisobsiz to‘g‘ridan-to‘g‘ri o‘rnatishingiz mumkin. Samsung (Tizen), LG (webOS), Apple TV (tvOS) va Roku’ga ilovamiz o‘rnatilmaydi, shuning uchun quyidagi HDMI ekranni aks ettirish, marshrutizator yoki boshqa usullardan foydalaning.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.uz.html">Proxy Workbench’ni yuklab olish</a></p>

## Android TV, Google TV yoki Fire TV’ga qanday o‘rnatish mumkin

1. Televizor tizimini **Settings → About** bo‘limida tekshiring ([brendlar qo‘llanmasi](tv-brands.uz.md)). Android 8 yoki undan yangisi, yoxud Fire OS 7 yoki undan yangisi kerak ([Fire TV qo‘llanmasi](fire-tv.uz.md)).
2. APK faylini (`android-arm64.apk`, rad etsa `android-armv7.apk`) [yuklab olish sahifasidan](https://proxyworkbench.com/download.uz.html) televizor brauzeri yoki Downloader orqali, USB fleshka yordamida yoki Android telefondan **Wi-Fi orqali ulashish** orqali televizorga o‘tkazing ([batafsil](android-tv.uz.md)).
3. Dasturchi parametrlarini oching (Build/device name ustida OK ni 7 marta bosing) va brauzer, Downloader yoki fayl menejeriga noma’lum ilovalarni o‘rnatishga ruxsat bering.
4. **Workbench VPN**ni o‘rnating va oching. Fokus **Ulanish** tugmasida turadi: **OK** tugmasini bosing, **Tushundim, ulanish** yoki **Begonalar serverlarisiz**ni tanlang va Android’ning VPN so‘rovini tasdiqlang.
5. Shundan keyin noma’lum ilovalar ruxsatini o‘chiring. Televizor qayta yoqilganda VPN avtomatik ishlashini istasangiz **Yana → Avtomatik yoqish**dan foydalaning.

Bepul serverlarni begonalar yuritadi va ular video paytida uzilib qolishi mumkin: ular orqali muhim hisoblarga kirmang ([Bu qanchalik xavfsiz?](is-it-safe.uz.md)). Har kungi barqaror tomosha uchun [o‘z serveringiz](own-server.uz.md) yaxshiroq ishlaydi.

## Ilovani Samsung, LG yoki Apple TV’ga o‘rnatish mumkinmi?

Yo‘q. Oddiy Samsung (Tizen), LG (webOS), Apple TV (tvOS), Roku, VIDAA va Titan OS modellari Android APK fayllarini ishga tushira olmaydi. Kompyuterdan HDMI kabeli yoki butun ekranni aks ettirish, [o‘z serveringiz](tv-console-router.uz.md) bilan marshrutizator, Linux [uy shlyuzi](home-gateway.uz.md) yoki tvOS 17+ uchun App Store’dagi bepul VPN’dan foydalaning ([Samsung va LG](tv-samsung-lg.uz.md), [Apple TV](apple-tv.uz.md)).

## TV-pristavkamga qaysi APK fayl tushadi?

Avval `android-arm64.apk`ni sinab ko‘ring. Agar televizor yoki pristavka uni mos emas deb rad etsa, o‘sha [yuklab olish sahifasidan](https://proxyworkbench.com/download.uz.html#android) `android-armv7.apk`ni o‘rnating.

## Telefondagi video pleyerdan translatsiya qilish telefon VPN’idan foydalanadimi?

Odatda yo‘q. Video pleyer ichidagi translatsiya yoki AirPlay tugmasi televizorga videoni telefon VPN’ini chetlab o‘tib to‘g‘ridan-to‘g‘ri yuklashni buyuradi. Buning o‘rniga butun ekranni aks ettiring yoki kompyuterni HDMI orqali ulang (ayrim pulli xizmatlar ekranni aks ettirishni bloklaydi).

## Ishlamasa

- **APK o‘rnatilmayapti.** Android 8 yoki undan yangi ekanini tekshiring va `android-armv7.apk`ni sinab ko‘ring.
- **Android VPN so‘rovi chiqmayapti.** Ayrim TV-pristavkalarda tizim VPN oynasi olib tashlangan. Buning o‘rniga HDMI kabeli yoki marshrutizatordan foydalaning.
- **Qo‘lda proksi ulashish to‘xtagandan keyin televizorda internet yo‘qoldi.** Televizor tarmoq sozlamalarida qo‘lda kiritilgan proksini o‘chiring.
- **Bepul serverlarda video qotadi yoki to‘xtaydi.** Boshqa mamlakatga o‘ting yoki [o‘z serveringizdan](own-server.uz.md) foydalaning.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
