---
layout: guide
lang: uz
title: "Xbox VPN orqali: ulanish nuqtasi, kabel yoki router"
description: "Xbox’da proksi sozlamasi yo‘q. Ishlaydigan usullar: Windows ulanish nuqtasi, kompyuterdan kabel yoki router."
entrance: open
order: 19
---

# Xbox VPN orqali: ulanish nuqtasi, kabel yoki router

[English](xbox.md)

Xbox Series X|S va Xbox One’ning tarmoq menyusida proksi sozlamasi yo‘q. Settings → General → Network settings → Advanced settings bo‘limida faqat IP, DNS, muqobil MAC manzil, muqobil port va QoS teglari bor. Telefon yoki kompyuterdan olingan manzil va portni kiritib bo‘lmaydi. Butun kompyuter uchun VPN yoqilgan Windows kompyuter yoki routerdan foydalaning.

**Nima kerak:** Xbox Series X|S yoki Xbox One, hamda Proxy Workbench ishlayotgan Windows kompyuter yoki o‘z serveringiz bor router.

**Kerakli tugma: Entire computer (Butun kompyuter)**

## Windows kompyuterda mobil ulanish nuqtasi

Kompyuterdagi dastur hozircha o‘zbek tilida mavjud emas va inglizcha ko‘rsatiladi. Shuning uchun uning tugmalari nomi bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

1. Windows’da Proxy Workbench’ni oching va chap tomondan **Internet**ni tanlang. Ilova hali yo‘qmi? [Yuklab oling](https://proxyworkbench.com/download.uz.html) va [xavfsiz oching](../program/download-warnings.md#if-your-system-warns-about-a-download). **Connect** (Ulanish) tugmasini bosing.
2. **All ways and settings** (Barcha usullar va sozlamalar)ni oching va **Entire computer** (Butun kompyuter)ni yoqing. Windows ruxsat so‘raganda **Yes** (Ha)ni bosing va **All browsers and apps** (Barcha brauzerlar va ilovalar) yozuvini kuting. [VPN orqali nima o‘tishini tanlang](whole-computer.uz.md)ga qarang.
3. Windows’da Settings → Network & internet → Mobile hotspot bo‘limini oching. Ulashiladigan internet ulanishini tanlang, Wi-Fi’ni belgilang, tarmoq nomi va parolini yozib oling hamda Mobile hotspot’ni yoqing.
4. Xbox’da Xbox tugmasini bosing, Profile & system → Settings → General → Network settings bo‘limini oching va shu Windows Wi-Fi tarmog‘iga ulaning.

Ayrim Windows versiyalarida Mobile hotspot VPN tunneli o‘rniga to‘g‘ridan-to‘g‘ri jismoniy Wi-Fi yoki Ethernet adapterini ulashadi. Xbox do‘koni yoki ilovalari VPN mamlakatini ko‘ryaptimi-yo‘qmi tekshiring; agar Xbox hamon odatiy manzilingiz yoki hududingizni ko‘rsatsa, quyidagi Ethernet kabeli usuli yoki routerdan foydalaning.

## Windows kompyuterdan Ethernet kabeli

1. Xbox’ni Windows kompyuterga Ethernet kabeli bilan ulang. Proxy Workbench’da **Entire computer** yoqilgan holda qolsin.
2. Windows’da Win+R tugmalarini bosing, `ncpa.cpl` deb yozing va Enter’ni bosing. Faol VPN tarmoq adapterining Properties bo‘limini oching, Sharing yorlig‘iga o‘ting, boshqa tarmoq foydalanuvchilariga shu kompyuterning internet ulanishi orqali ulanishga ruxsat bering va Xbox ulangan Ethernet adapterini tanlang.
3. Xbox’da Profile & system → Settings → General → Network settings → Advanced settings bo‘limini oching. IP settings va DNS settings’ni Automatic holatida qoldiring.

## Router

Bu Xbox uchun eng ishonchli usul va kompyuter o‘chiq qolishi mumkin. Sizga [o‘z serveringiz](i-have-a-key.uz.md) kerak. Proxy Workbench’da **All ways and settings → Connect a phone, a TV, a console or a router** (Barcha usullar va sozlamalar → Telefon, televizor, pristavka yoki routerni ulash) → **Router** bo‘limini oching va WireGuard yoki OpenClash uchun faylni saqlang. [Televizor, pristavka yoki router](tv-console-router.uz.md) va [router sozlash](../phone/other-devices.md#router)ga qarang.

Agar sizda routerga Ethernet kabeli bilan ulangan va Docker ishlaydigan doim yoqiq Linux kompyuter bo‘lsa, [butun uy uchun VPN](home-gateway.uz.md)dan ham foydalanishingiz mumkin: routerni o‘zgartirmasdan Xbox’ning IP, Gateway va DNS manzillarini o‘sha konteynerga yo‘naltiring. UDP orqali onlayn o‘yinlar va ovozli chat uchun baribir bepul serverdan ko‘ra o‘z serveringiz yaxshiroq.

## Xbox Cloud Gaming

[Microsoft talablari](https://support.xbox.com/en-US/help/games-apps/cloud-gaming/getting-started-cloud-gaming)ga ko‘ra, bulutli o‘yinlar uchun Ethernet yoki 5 GHz Wi-Fi orqali kamida 20 Mbps yuklab olish tezligi (1080p uchun 18 Mbps gacha va 1440p uchun 30 Mbps gacha), past kechikish va kam paket yo‘qotilishi kerak. Kompyuterda [Tezlik va manzil](check-connection.uz.md)ni tekshiring; Android’da **Yana → O‘yinlar va qo‘ng‘iroqlar** hamda **Yana → Tezlik va manzil**ni oching ([Android](phone-android.uz.md)). Bepul serverlar barqaror oqimni kamdan-kam ushlab turadi; [o‘z serveringiz](i-have-a-key.uz.md)dan foydalaning.

## Ishlayotganini qanday bilish mumkin

Xbox’da Test network connection’ni ishga tushiring va do‘kon yoki video ilovani oching: u VPN mamlakatini ko‘rishi kerak.

## Nima o‘tadi va qanday qilib orqaga qaytariladi

- Windows tunneli yoki router orqali do‘kon, video va yuklamalar VPN’dan foydalanadi; UDP orqali onlayn o‘yinlar va ovoz routeringizdagi o‘z serveringiz bilan eng yaxshi ishlaydi.
- Tugatganingizda Windows’da Mobile hotspot yoki internet ulashishni o‘chiring va Xbox’ni uy Wi-Fi tarmog‘ingizga qayta ulang.

## Ishlamasa

- **Xbox odatiy manzilingizni ko‘ryapti.** Windows Mobile hotspot VPN’ni chetlab o‘tgan: Ethernet kabeli orqali ulashish yoki routerdan foydalaning.
- **Onlayn o‘yin yoki ovozli chat ishlamayapti.** Ko‘pincha bepul serverdagi UDP yoki NAT sabab bo‘ladi: boshqa serverni yoki routerdagi o‘z serveringizni sinab ko‘ring.
- **Kabelni uzgandan keyin internet yo‘q.** Xbox’ni avtomatik IP va DNS bilan uy Wi-Fi tarmog‘iga qayta ulang.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
