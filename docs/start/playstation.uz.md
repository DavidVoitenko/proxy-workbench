---
layout: guide
lang: uz
title: "PlayStation: PS5 va PS4 VPN orqali"
description: "PlayStation tarmoq sozlamalariga Android telefon yoki kompyuterdan olingan manzil va portni kiriting."
entrance: open
order: 17
---

# PlayStation: PS5 va PS4 VPN orqali

[English](playstation.md)

PlayStation’ga VPN ilovasini o‘rnatib bo‘lmaydi, lekin proksi kiritish mumkin ([Sony qo‘llanmasi](https://www.playstation.com/en-us/support/connectivity/internet-connect-playstation/)). PlayStation faqat IPv6 bo‘lgan tarmoqlarni qo‘llab-quvvatlamaydi.

**Nima kerak:** PS5 yoki PS4 hamda xuddi shu uy tarmog‘idagi (mehmon Wi-Fi emas) Android telefon yoki kompyuter.

**Kerakli tugma: VPNni ulashish** (Android)

## Android telefondan

1. Telefonda **Workbench VPN** ilovasini server orqali ulang (to‘g‘ridan-to‘g‘ri chetlab o‘tish rejimida ulashish ishlamaydi; [o‘rnatish qo‘llanmasi](phone-android.uz.md)).
2. **Yana → VPNni ulashish** bo‘limini oching va **Ulashishni yoqish** tugmasini bosing. **Manzil** va **Port** (odatda `8899`) ko‘rinadi.
3. PlayStation’ni o‘sha Wi-Fi’ga, telefonning ulanish nuqtasiga yoki LAN kabeli bilan uy routeriga ulang.
4. Proksi maydonlarini oching:
   - PS5: Settings → Network → Settings → Set Up Internet Connection. Tarmog‘ingizni belgilang, kontrollerda Options tugmasini bosing, Advanced Settings, keyin Proxy Server’ni tanlang.
   - PS4: Settings → Network → Set Up Internet Connection → Custom (Proxy Server chiqquncha IP, DHCP, DNS va MTU’ni Automatic holatida qoldiring).
5. Proxy Server’ni Use holatiga o‘tkazing va aniq maydonlarni to‘ldiring: Address (telefon yoki kompyuterdagi **Manzil**dan) va Port Number (**Port**dan). Login maydonlari yo‘q. Done tugmasini bosing.
6. Test Internet Connection’ni ishga tushiring. Telefonda **Ha, ruxsat berish** tugmasini bosing, keyin PlayStation’da tekshiruvni yana ishga tushiring.

**Ishlayotganini qanday bilish mumkin:** tekshiruv o‘tadi, konsol **Ruxsat berilgan qurilmalar** ostida chiqadi va do‘kon VPN mamlakatida ochiladi.

## Kompyuterdan

Kompyuterdagi dastur hozircha o‘zbek tilida mavjud emas va inglizcha ko‘rsatiladi. Shuning uchun uning tugmalari nomi bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

1. Kompyuterda Proxy Workbench’ni oching va chap tomondan **Internet**ni tanlang. Ilova hali yo‘qmi? [Yuklab oling](https://proxyworkbench.com/download.uz.html) va [xavfsiz oching](../program/download-warnings.md#if-your-system-warns-about-a-download). **Connect** (Ulanish) tugmasini bosing.
2. **All ways and settings → Connect a phone, a TV, a console or a router** (Barcha usullar va sozlamalar → Telefon, televizor, konsol yoki routerni ulash), keyin **TV and console** (Televizor va konsol), **Console, or a TV with a proxy setting** (Konsol yoki proksi sozlamasi bor televizor) va **Show the address and the port** (Manzil va portni ko‘rsatish) tugmasini bosing. O‘sha sahifada **Address** (Manzil) va **Port** (odatda `8888`, `8080` yoki `3128` porti) chiqadi. Parolsiz ochiq Wi-Fi’da ilova avval so‘raydi, chunki bu tarmoqda begonalar ham bo‘ladi.
3. PS5 yoki PS4’da o‘sha Proxy Server menyusiga shu manzil va portni kiriting hamda Use’ni tanlang.
4. PlayStation’da Test Internet Connection’ni ishga tushiring. Kompyuterda **Yes, allow** (Ha, ruxsat berish) tugmasini bosing, keyin konsolda Test Internet Connection’ni takrorlang.

**Ishlayotganini qanday bilish mumkin:** kompyuter konsol manzili yonida **It works through this computer.** (Bu kompyuter orqali ishlaydi.) yozuvini ko‘rsatadi va PlayStation tekshiruvi o‘tadi.

## Nima o‘tadi va qanday qaytariladi

- PlayStation Store, video ilovalar va o‘yin yuklab olish VPN orqali o‘tadi (faqat TCP).
- Onlayn o‘yinlar ko‘pincha UDP’dan foydalanadi va proksidan chetlab o‘tadi. Onlayn o‘yinlar uchun routerdagi [o‘z serveringiz](i-have-a-key.uz.md) yoki o‘z serveringiz bilan simli Linux kompyuterdagi [butun uy uchun VPN](home-gateway.uz.md) kerak (bepul serverlar do‘kon, video va yuklab olishga mos, do‘stlar bilan onlayn o‘yinga emas). Qarang: [televizor, konsol yoki router](tv-console-router.uz.md).
- Android telefonda ruxsat faqat shu seans uchun amal qiladi. VPN yoki Wi-Fi uzilsa, ulashish avtomatik to‘xtaydi. Tugatish uchun qurilma yonidagi **Uzish** yoki **Ulashishni o‘chirish** tugmasini bosing.
- Kompyuterda ruxsat qayta ishga tushirgandan keyin ham shu uy tarmog‘ida saqlanadi (bir vaqtda 8 tagacha qurilma). Tugatish uchun qurilma yonidagi **Remove** (Olib tashlash) yoki **Turn off for all** (Hamma uchun o‘chirish) tugmasini bosing.
- Ulashish to‘xtaganda yoki kompyuter o‘chirilganda PlayStation’da internet bo‘lmaydi. O‘sha Proxy Server menyusini oching va Do Not Use’ga qaytaring.

## Ishlamasa

- **Telefon yoki kompyuter so‘ramayapti.** Konsol mehmon Wi-Fi’da emas, xuddi shu uy tarmog‘ida bo‘lishi kerak. Kompyuter brandmaueri so‘rasa, kiruvchi ulanishlarga ruxsat bering.
- **Ishlab turib to‘xtab qoldi.** Router telefon yoki kompyuterga yangi manzil bergan yoki telefonda ulashish to‘xtagan bo‘lishi mumkin. Ekranni qayta tekshiring va konsolga joriy manzil hamda portni kiriting.
- **Do‘kon ochiladi, onlayn o‘yin esa yo‘q.** UDP bo‘yicha o‘yin trafigi proksidan chetlab o‘tadi. Onlayn o‘yin uchun o‘z serveringiz bilan router kerak.
- **Ulashishni o‘chirgandan keyin internet yo‘q.** PlayStation’da Proxy Server’ni Do Not Use holatiga qaytaring.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)da yozing.
