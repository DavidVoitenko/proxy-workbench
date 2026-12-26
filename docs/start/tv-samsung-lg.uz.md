---
layout: guide
lang: uz
title: "Samsung va LG televizorlari VPN orqali"
description: "Tizen yoki webOS’ga bizning VPN ilovamiz o‘rnatilmaydi. Uy shlyuzidan yoki televizor yonidagi kompyuter yo telefondan foydalaning."
entrance: open
order: 20.3
---

# Samsung va LG televizorlari VPN orqali

[English](tv-samsung-lg.md)

Samsung televizorlari Tizen’da, LG televizorlari esa webOS’da ishlaydi. Ilovamizni ularga o‘rnatib bo‘lmaydi. Ularning tarmoq sozlamalarida manzil, maska, shlyuz va DNS kiritish mumkin ([Samsung](https://www.samsung.com/us/support/troubleshoot/TSG10002209/), [LG](https://www.lg.com/us/support/help-library/lg-tv-how-to-manually-change-the-dns-server-settings--20150576570174)), ammo HTTP proksi menyusi yo‘q, shuning uchun dasturimizdagi manzil va portni kiritib bo‘lmaydi.

## Uy shlyuzi orqali

**Nima kerak:** doim yoqiq turadigan va routerga kabel bilan ulangan Linux kompyuter. Avval [shlyuzni sozlang](home-gateway.uz.md); u televizor uchun to‘rtta raqamni ko‘rsatadi.

1. Samsung: Settings → General (yoki Connection) → Network → Network Status → IP Settings bo‘limini oching. IP setting va DNS setting uchun Enter manually bandini tanlang.
2. webOS 6 yoki undan yangi LG: All Settings → General → Network bo‘limini oching, simli yoki Wi-Fi ulanishni tanlang, keyin Edit (Wi-Fi uchun: Advanced Wi-Fi Settings)ni bosing. Set Automatically bandini o‘chiring. Eski modellarda All Settings → Network yoki Connection’dan boshlang.
3. Shlyuzdan olingan IP manzil, tarmoq osti maskasi, shlyuz va DNS’ni kiriting va ulaning.
4. Orqaga qaytish uchun hammasini yana avtomatik holatga qaytaring.

Routerda [IPv6’ni ham tekshiring](home-gateway.uz.md#ipv6ni-tekshiring), aks holda trafikning bir qismi VPN’ni chetlab o‘tadi.

<a id="through-a-windows-computer"></a>

## Windows kompyuter orqali

Televizor kompyuterning o‘z Wi-Fi tarmog‘iga ulanadi.

Kompyuterdagi dastur hozircha o‘zbek tilida mavjud emas va inglizcha ko‘rsatiladi. Shuning uchun uning tugmalari nomi bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

1. Proxy Workbench’da **Internet**ni tanlang, **Connect** (Ulanish)ni bosing, **All ways and settings** (Barcha usullar va sozlamalar)ni oching va **Entire computer** (Butun kompyuter)ni yoqing. Windows so‘raganda **Yes** (Ha)ni bosing.
2. Windows’da Settings → Network & internet → Mobile hotspot bo‘limini oching va uni yoqing.
3. Televizorda shu Wi-Fi tarmog‘iga ulaning.

Ba’zi Windows versiyalari oddiy ulanishni VPN’dan chetda ulashadi. Agar televizor hamon odatdagi mamlakatingizni ko‘rsatsa, shlyuzdan yoki [kompyuterdan kabel](xbox.uz.md#windows-kompyuterdan-ethernet-kabeli) usulidan foydalaning.

## Kompyuter yoki telefon ekranini ko‘rsatish

Shunda video qurilmangizda, uning VPN’i orqali o‘ynaydi, televizor esa faqat tasvirni ko‘rsatadi.

- Kompyuterdan HDMI kabeli eng oddiy usul.
- Kabelsiz: Windows’dan [Win+K](https://support.microsoft.com/en-us/windows/hardware/display-graphics/screen-mirroring-and-projecting-to-your-pc-or-wireless-display) tugmalarini bosing, Mac’dan [ekranni ko‘rsatish](https://support.apple.com/guide/mac-help/stream-video-and-audio-with-airplay-mchld7e543a0/mac)dan foydalaning, telefondan esa [Samsung ekranni ko‘rsatish](https://www.samsung.com/us/support/answer/ANS10001896/) yoki [LG ekranni ko‘rsatish](https://www.lg.com/us/support/help-library/mirror-your-smartphone-to-your-lg-tv-wirelessly--20155311499809) qo‘llanmasidan foydalaning. Har bir model ularning hammasini ham qo‘llab-quvvatlamaydi.
- Butun ekranni ko‘rsating. Video ichidagi translatsiya tugmasi televizorni videoni o‘zi, VPN’dan chetda yuklashga majbur qiladi.
- Samsung ekranni ko‘rsatishda VPN sozlamasi xatosi chiqsa, VPN’ni o‘chirishni maslahat beradi. Bunday holatda kabeldan foydalaning. Ayrim pullik xizmatlar ekranni ko‘rsatishga ruxsat bermaydi.

Telefon ulanish nuqtasi yordam bermaydi: telefon ilovamiz VPN’ni manzil va port orqali ulashadi, bu televizorlarda esa ularni kiritish uchun joy yo‘q.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
