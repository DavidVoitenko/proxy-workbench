---
layout: guide
lang: uz
title: "Nintendo Switch va Switch 2’ni VPN orqali ulash"
description: "Switch tarmoq sozlamalariga Android telefon yoki kompyuterning manzili va portini kiriting."
entrance: open
order: 18
---

# Nintendo Switch va Switch 2’ni VPN orqali ulash

[English](nintendo-switch.md)

Nintendo Switch yoki Switch 2’ga VPN ilovasini o‘rnatib bo‘lmaydi, lekin tarmoq sozlamalarida qo‘lda proksi kiritish imkoniyati bor. Proksi bu konsolning veb-trafigini VPN orqali yuboradigan telefon yoki kompyuteringiz manzili.

**Sizga kerak:** Nintendo Switch yoki Switch 2, shuningdek xuddi shu uy Wi-Fi tarmog‘i yoki telefon ulanish nuqtasidagi (yoxud xuddi shu routerga kabel bilan ulangan) Android telefon yoki kompyuter. Mehmon Wi-Fi qurilmalarni bir-biridan ajratadi va ishlamaydi.

**Kerakli tugma: VPNni ulashish** (Android)

## Android telefondan

1. Telefonda **Workbench VPN** ilovasini server orqali ulang. Serverni chetlab o‘tish rejimida ulashib bo‘lmaydi. Ilovani qanday o‘rnatish: [Android](phone-android.uz.md).
2. Asosiy sahifada **VPNni televizorga ulashish** tugmasini bosing (yoki **Yana → VPNni ulashish**ni oching) va **Ulashishni yoqish**ni bosing. Bu sahifani ochiq qoldiring: **Manzil** va **Port** qadamlardan darhol pastda ko‘rinadi (port odatda `8899`).
3. Switch yoki Switch 2’ni xuddi shu Wi-Fi’ga, telefon ulanish nuqtasiga yoki LAN kabeli bilan xuddi shu routerga ulang.
4. Proksi sozlamalarini oching ([Nintendo qo‘llanmasi](https://en-americas-support.nintendo.com/app/answers/detail/a_id/22411)): HOME Menu → System Settings → Internet → Internet Settings. Wi-Fi uchun Registered Networks bo‘limidan tarmog‘ingizni tanlang; Switch 2’da dok-stansiya orqali LAN bilan ulangan bo‘lsa, Saved Networks bo‘limidan Wired Connection’ni tanlang. Change Settings → Proxy Settings → On ni tanlang.
5. Server maydoniga telefon manzilini, Port maydoniga esa portni kiriting. Auto-Authentication’ni Off holatida qoldiring (login va parolni bo‘sh qoldiring). Save, keyin **OK** ni tanlang.
6. Tarmoqqa ulaning yoki Test Connection’ni ishga tushiring. Telefon qurilma siznikimi deb so‘raydi: **Ha, ruxsat berish**ni bosing. Konsolda Test Connection’ni yana bir marta ishga tushiring.

**Ishlayotganini qanday bilish mumkin:** Test Connection muvaffaqiyatli o‘tadi, konsol manzili telefonda **Ruxsat berilgan qurilmalar** ostida chiqadi va Nintendo eShop yoki video VPN mamlakatida ochiladi.

## Kompyuterdan

1. Kompyuterda Proxy Workbench’ni oching va chap tomondan **Internet**ni tanlang. Ilova hali yo‘qmi? [Yuklab oling](https://proxyworkbench.com/download.uz.html) va [xavfsiz oching](../program/download-warnings.md#if-your-system-warns-about-a-download). **Ulanish**ni bosing.
2. **Barcha usullar va sozlamalar** → **Telefon, televizor, pristavka yoki routerni ulash**, keyin **Televizor va pristavka**, **Pristavka yoki proksi sozlamasi bor televizor** va **Manzil va portni ko‘rsatish**ni bosing. **Manzil** va **Port** o‘sha sahifada ko‘rinadi (odatda port `8888`, `8080` yoki `3128`). Parolsiz ommaviy Wi-Fi’da begona odamlar ham shu tarmoqda bo‘lgani uchun ilova avval so‘raydi.
3. Switch yoki Switch 2’dagi Proxy Settings bo‘limiga o‘sha manzil va portni kiriting, Auto-Authentication’ni Off holatida qoldiring va Save, keyin **OK** ni tanlang.
4. Konsolda Test Connection’ni ishga tushiring. Kompyuterda **Ha, ruxsat berish**ni bosing, keyin Test Connection’ni takrorlang.

**Ishlayotganini qanday bilish mumkin:** kompyuter konsol manzili yonida **Bu kompyuter orqali ishlayapti.** yozuvini ko‘rsatadi va Test Connection o‘tadi.

## Nimalar o‘tadi va qanday qaytariladi

- Nintendo eShop, yangilanishlar, yuklamalar va video VPN orqali o‘tadi (faqat TCP).
- Onlayn o‘yinlar ko‘pincha UDP’dan foydalanadi va proksini chetlab o‘tadi. Onlayn o‘yinlar uchun [o‘z serveringiz](i-have-a-key.uz.md) ulangan router kerak. [Televizor, konsol yoki router](tv-console-router.uz.md)ga qarang.
- Android telefonda ruxsat faqat shu seans uchun amal qiladi. VPN yoki Wi-Fi uzilsa, ulashish avtomatik to‘xtaydi. Uni tugatish uchun qurilma yonidagi **Uzish** yoki **Ulashishni o‘chirish**ni bosing.
- Kompyuterda ruxsat qayta ishga tushirilgandan keyin ham xuddi shu uy tarmog‘ida saqlanib qoladi (bir vaqtda 8 tagacha qurilma). Uni tugatish uchun qurilma yonidagi **Olib tashlash** yoki **Barchasi uchun o‘chirish**ni bosing.
- Ulashish to‘xtaganda yoki kompyuter o‘chiq bo‘lganda konsolda internet bo‘lmaydi. Proxy Settings’ni yana Off holatiga o‘tkazing va Save’ni tanlang.

## Ishlamasa

- **Telefon yoki kompyuter so‘ramayapti.** Konsol mehmon Wi-Fi tarmog‘ida emas, xuddi shu uy tarmog‘ida bo‘lishi kerak. Kompyuter firewall’i so‘rasa, kiruvchi ulanishlarga ruxsat bering.
- **Ishladi va to‘xtadi.** Router telefon yoki kompyuterga yangi manzil bergan yoki telefondagi ulashish to‘xtagan bo‘lishi mumkin. Ekranni yana tekshiring va joriy manzil hamda portni kiriting.
- **eShop ochiladi, onlayn o‘yin esa yo‘q.** UDP orqali o‘yin trafigi proksini chetlab o‘tadi. Onlayn o‘yin uchun o‘z serveringiz ulangan router kerak.
- **Ulashishni o‘chirgandan keyin internet yo‘q.** Switch yoki Switch 2’da Proxy Settings’ni yana Off holatiga qaytaring va saqlang.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
