---
layout: guide
lang: uz
title: "Telefon VPNini boshqa telefon yoki kompyuterga ulashish"
description: "Android VPNini ikkinchi telefonga, USB kabel yoki proksi orqali yuboring, shuningdek iPhone bilan ishlaydigan uchta usulni ko‘ring."
entrance: open
order: 2.25
---

# Telefon VPNini boshqa telefon yoki kompyuterga ulashish

[English](share-from-phone.md)

Telefoningizda VPN ishlab turibdi va uni ikkinchi telefon yoki kompyuterga ulashmoqchisiz, yoxud iPhone’dan ulashishga urinidingiz, lekin ishlamadi.

**VPNni ulashish** (Android’da)

## Android’dan ikkinchi telefonga

1. Birinchi Android telefonda Workbench VPNni server orqali ulang. Serverni chetlab o‘tish rejimida ulashib bo‘lmaydi.
2. Telefon ulanish nuqtasini yoqing yoki ikkala telefonni bitta Wi-Fi tarmog‘iga ulang (mehmon Wi-Fi bo‘lmasin).
3. **Yana → VPNni ulashish** bo‘limini oching va **Ulashishni yoqish**ni bosing. QR-kod, **Manzil** va **Port** (odatda `8899`) ko‘rsatiladi.
4. Ikkinchi telefonda QR-kodni skanerlang:
   - Workbench VPN o‘rnatilgan Android: **Shu telefon orqali ulanish**ni bosing. Barcha ilovalar birinchi telefon orqali o‘tadi, jumladan server UDPni qo‘llab-quvvatlasa, UDP orqali qo‘ng‘iroqlar va o‘yinlar ham.
   - iPhone: sozlash sahifasini oching, `/proxy.pac` manzilini nusxalang, keyin Settings → Wi-Fi → i → Configure Proxy → Automatic bo‘limiga o‘ting va uni URL maydoniga joylang (yoki **Manzil** va **Port**ni qo‘lda kiriting).
   - Ilovasiz Android: shu Wi-Fi tarmog‘i sozlamalarini oching, qo‘lda proksini tanlang hamda **Manzil** va **Port**ni kiriting.
5. Ikkinchi telefon proksi orqali biror saytni ochganda, birinchi Android telefonda **Ha, ruxsat berish**ni bosing.

## Android’dan kompyuterga USB kabel yoki proksi orqali

Oddiy [Android ulanish nuqtasi va USB modem](https://support.google.com/android/answer/9059108) VPN ilovalarini chetlab o‘tadi ([VpnService](https://developer.android.com/reference/android/net/VpnService)). Buning o‘rniga **VPNni ulashish**dan foydalaning:

1. Android telefonda Workbench VPNni server orqali ulang.
2. USB kabel uchun (Windows, Linux yoki USB Ethernet qo‘llab-quvvatlansa macOS) avval ma’lumot uzatuvchi kabelni ulang va Android tarmoq sozlamalarida USB modemni yoqing. Simsiz ulanish uchun ulanish nuqtasini yoqing yoki bitta Wi-Fi’dan foydalaning.
3. **Yana → VPNni ulashish** bo‘limini oching va **Ulashishni yoqish**ni bosing. Ilova mahalliy **Manzil**, **Port** (odatda `8899`) va `/proxy.pac` havolasini ko‘rsatadi.
4. Kompyuterda o‘sha `/proxy.pac` havolasini yoki qo‘lda HTTP/HTTPS **Manzil** va **Port**ni kiriting (login va parol bo‘sh qoladi): Windows (Settings → Network & internet → Proxy), macOS (System Settings → Network → Details → Proxies), Linux tarmoq sozlamalari yoki alohida dastur.
5. Kompyuterda istalgan saytni oching va Android telefonda **Ha, ruxsat berish**ni bosing.

Faqat proksidan foydalanadigan ilovalar TCP trafigini telefon orqali yuboradi. UDP orqali ishlaydigan o‘yinlar va proksini e’tiborsiz qoldiradigan ilovalar manzilingizni ochib qo‘yishi mumkin. Ishingiz tugagach, oldingi proksi sozlamasini qaytaring. Ulashish to‘xtab qolsa, VPN qaytganda telefon uni tiklashga urinadi. Ulanish nuqtasining yangi manzili uchun qayta ruxsat berish kerak bo‘lishi mumkin.

## iPhone’ingiz bo‘lsa, uchta usul

iOS’dagi [Personal Hotspot](https://support.apple.com/en-us/111785) mobil internetni to‘g‘ridan-to‘g‘ri ulashadi va uchinchi tomon VPN ilovalarini boshqa qurilmalarga uzatmaydi. Buning o‘rniga quyidagi uchta usuldan birini ishlating:

1. iPhone’da Personal Hotspot’ni faqat internet uchun yoqing va [kompyuterda Proxy Workbench](connect.uz.md) yoki [Android’da Workbench VPN](phone-android.uz.md)ni ishga tushiring.
2. Shu Wi-Fi tarmog‘idagi [kompyuterda Proxy Workbench](phone-iphone.uz.md)ni ishga tushiring va VPNni iPhone hamda boshqa qurilmalarga ulashing (yoki [Linux’dagi uy shlyuzi](home-gateway.uz.md)dan foydalaning).
3. [Marshrutizator](home-router.uz.md)da [o‘z serveringiz](i-have-a-key.uz.md)ga ulanishni sozlang va har bir qurilmada ulanishni tekshiring.

## Ishlamasa

- Android telefon ruxsat so‘ramayapti. **Ulashishni yoqish**ni bosishdan oldin USB modem yoki ulanish nuqtasini yoqing hamda qurilmalarni ajratib qo‘yadigan mehmon Wi-Fi tarmoqlaridan foydalanmang.
- To‘xtatgandan keyin internet yo‘qoldi. Ikkinchi telefon yoki kompyuterda proksini qayta o‘chiring.
- Maxfiylik eslatmasi. Begonalarning bepul serverlari orqali parol kiritmang va bankingizni ochmang ([Bu qanchalik xavfsiz?](is-it-safe.uz.md)).

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
