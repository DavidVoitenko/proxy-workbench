---
layout: guide
lang: uz
title: "Video va striming xizmatlari"
description: "Video uchun tez server tanlang, u nimalarni ochishini tekshiring va striming ilovalari nega VPN’ni bloklashini bilib oling."
entrance: open
order: 29
---

# Video va striming xizmatlari

[English](video-services.md)

Video sayt yoki striming ilovasi qotib qoladi, kontent mavjud emas deydi yoki VPN yo proksini o‘chirishni so‘raydi.

Yirik striming platformalari hududiy litsenziyalar sababli ma’lum VPN va ma’lumot markazi manzillarini faol bloklaydi. Masalan, [Netflix Help](https://help.netflix.com/en/node/277) VPN va proksilar nega proksi xatolarini keltirib chiqarishini tushuntiradi hamda reklamali tariflar va jonli efirlarda VPN qo‘llab-quvvatlanmasligini qayd etadi. Hech qaysi VPN barcha video kataloglarga kirishni kafolatlay olmaydi.

## Kompyuterda

Kompyuterdagi dastur hozircha o‘zbek tilida mavjud emas va inglizcha ko‘rsatiladi. Shuning uchun uning tugmalari nomi bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

1. Proxy Workbench’ni oching va chap tomondan **Internet**ni tanlang. Ilova hali yo‘qmi? [Yuklab oling](https://proxyworkbench.com/download.uz.html) va [xavfsiz oching](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **Country** (Mamlakat) tugmasini bosing va kerakli mamlakatni tanlang ([Mamlakatni tanlang](choose-country.uz.md)).
3. **All ways and settings** (Barcha usullar va sozlamalar) → **Set which sites must open** (Qaysi saytlar ochilishi kerakligini belgilash) → **Which sites must open?** (Qaysi saytlar ochilishi kerak?) bo‘limini oching, sayt manzilini kiriting (masalan `youtube.com`), **Save** (Saqlash)ni bosing va **Connect** (Ulanish)ni bosing.
4. Tezlikni va server manzili proksi deb belgilanganmi-yo‘qmi tekshirish uchun **Speed and cleanliness** (Tezlik va tozalik)ni bosing ([Tezlik va manzilni tekshirish](check-connection.uz.md)).
5. Agar brauzer o‘rniga kompyuterdagi alohida video ilovasidan foydalansangiz, **Entire computer** (Butun kompyuter)ni yoqing ([VPN orqali nima o‘tishini tanlang](whole-computer.uz.md)).

## Android telefonda

1. [Workbench VPN](phone-android.uz.md)ni oching, **Nima uchun: hammasi**ga teging va ilova tezroq hamda barqarorroq serverlarni afzal ko‘rishi uchun **Video**ni tanlang.
2. Kerak bo‘lsa **Mamlakatlar** ostidan mamlakat tanlang va **Ulanish**ni bosing. Ommabop saytlarni sinash uchun **Yana** → **Ochilgan saytlar**ni tekshiring.

## Ishlamasa

- Xizmat VPN yoki proksidan foydalanayotganingizni aytyapti. Bepul ommaviy serverlar ko‘pincha tanilib qoladi. **Another server** (Boshqa server)ni sinab ko‘ring, [o‘z proksingiz](own-proxy.uz.md)dan foydalaning yoki IP manzilingizni sayt va uning subdomenlari bilan bo‘lishishga rozi bo‘lsangizgina **Everything except** (Quyidagilardan tashqari hammasi)ni ishlating.
- Video to‘xtovsiz qotmoqda. Kompyuterda joriy server orqali [video ulanishini sinang](../vpn/network-modes.md). Bu tezlik va pauzalarni o‘lchaydi. Muayyan filmga kirish imkoningizni tekshira olmaydi.
- Televizor yoki pristavkada ko‘ryapsiz. [Televizor, pristavka yoki router](tv-console-router.uz.md)ga qarang.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
