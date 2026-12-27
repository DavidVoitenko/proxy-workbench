---
layout: guide
lang: uz
title: "Televizor, pristavka yoki router"
description: "Televizor, PlayStation, Switch, Xbox, Apple TV yoki butun uy uchun VPN."
entrance: open
order: 16
---

# Televizor, pristavka yoki router

[English](tv-console-router.md)

Pristavka yoki televizorga har doim ham VPN o‘rnatib bo‘lmaydi. Proksi bu telefon yoki kompyuteringizning manzili bo‘lib, u veb-trafikni VPN orqali o‘tkazadi. Kompyuteringiz, Android telefoningiz yoki routeringiz yordam berishi mumkin. Qurilmangizni toping.

| Qurilma | Nima yordam beradi | Kompyuter yoqiq turishi kerakmi? |
| --- | --- | --- |
| [PlayStation (PS5, PS4)](playstation.uz.md), [Nintendo Switch va Switch 2](nintendo-switch.uz.md), proksi sozlamasi bor televizor | Android telefon yoki kompyuterdan olingan manzil va port | Ha (yoki telefon) |
| [10 dan eski Android telefon](#old-phone) | Kompyuterdan olingan manzil va port | Ha |
| [Android TV, Google TV, pristavkalar, Fire TV](android-tv.uz.md) | To‘g‘ridan-to‘g‘ri televizordagi ilovamiz | Yo‘q |
| [Xbox (Series X, Series S, One)](xbox.uz.md) | Windows ulanish nuqtasi, Windows’dan Ethernet kabeli, router yoki [simli Linux shlyuz](home-gateway.uz.md) | Ha, yoki router / Linux |
| [Apple TV (tvOS)](apple-tv.uz.md) | App Store’dagi bepul ilova (tvOS 17+), [simli Linux shlyuz](home-gateway.uz.md), router, AirPlay ekranni ko‘rsatish yoki HDMI | Yo‘q (ilova/router) / Linux |
| [Android’siz televizorlar (Samsung, LG)](tv-samsung-lg.uz.md) | HDMI kabel, butun ekranni ko‘rsatish, router yoki [simli Linux shlyuz](home-gateway.uz.md) (proksi faqat kamyob modellarda bor) | Ha, yoki router / Linux |
| Uydagi hamma narsa | Router va o‘z serveringiz yoki [simli Linux shlyuz](home-gateway.uz.md) | Yo‘q (router) / Linux |

Qurilmalar bo‘yicha qisqa qo‘llanmalar: [PlayStation](playstation.uz.md) · [Nintendo Switch](nintendo-switch.uz.md) · [Xbox](xbox.uz.md) · [Apple TV](apple-tv.uz.md) · [Android TV, Fire TV, Apple TV, Samsung va LG](android-tv.uz.md) · [Butun uy uchun VPN](home-gateway.uz.md) · [Televizorimga qaysi usul mos keladi](tv-brands.uz.md) · [Fire TV Stick](fire-tv.uz.md) · [Samsung va LG](tv-samsung-lg.uz.md).

## PlayStation, Nintendo Switch, proksi sozlamasi bor televizor (kompyuterdan)

Kompyuterdagi dastur hozircha o‘zbek tilida mavjud emas va inglizcha ko‘rsatiladi. Shuning uchun uning tugmalari nomi bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

1. Proxy Workbench’ni oching va chap tomondan **Internet**ni tanlang. Ilova hali yo‘qmi? [Yuklab oling](https://proxyworkbench.com/download.uz.html) va [xavfsiz oching](../program/download-warnings.md#if-your-system-warns-about-a-download). **Connect** (Ulanish) tugmasini bosing.
2. **All ways and settings → Connect a phone, a TV, a console or a router** (Barcha usullar va sozlamalar → Telefon, televizor, pristavka yoki routerni ulash), keyin **TV and console** (Televizor va pristavka) va **Console, or a TV with a proxy setting** (Pristavka yoki proksi sozlamasi bor televizor)ni bosing.
3. **Show the address and the port** (Manzil va portni ko‘rsatish)ni bosing. **Address** (Manzil) va **Port** (Port) shu sahifada chiqadi (odatda port `8888`, `8080` yoki `3128`). Parolsiz ochiq Wi-Fi tarmog‘ida dastur avval so‘raydi, chunki bu tarmoqdan begonalar ham foydalanadi.
4. Pristavka yoki televizorda tarmoq sozlamalarini oching, uy tarmog‘ingizni tanlang, proksi-serverni yoqing va shu manzil hamda portni kiriting. Login va parolni bo‘sh qoldiring.
5. Pristavkada internetni tekshirishni ishga tushiring. Birinchi marta u o‘tmasligi mumkin. Kompyuter qurilma siznikimi deb so‘raydi: **Yes, allow** (Ha, ruxsat berish)ni bosing.
6. Pristavkada tekshiruvni yana bir marta ishga tushiring.

Kompyuter qurilma yonida **It works through this computer.** (Bu kompyuter orqali ishlayapti.) deb ko‘rsatadi. Bir vaqtda 8 tagacha qurilma ishlashi mumkin, qayta ishga tushirilgandan keyin ham shu uy tarmog‘ida ruxsat saqlanib qoladi. To‘xtatish uchun qurilma yonidagi **Remove** (Olib tashlash) yoki **Turn off for all** (Barchasi uchun o‘chirish)ni bosing. Qurilmalar faqat internetga chiqadi, kompyuterning o‘ziga yoki uy tarmog‘ingizning qolgan qismiga kira olmaydi.

Do‘kon, video va yuklamalar kompyuter orqali o‘tadi. Onlayn o‘yinlar esa ko‘pincha proksini chetlab o‘tadi: buning uchun router kerak. Kompyuter o‘chiq bo‘lganda pristavkada ham proksini o‘chiring, aks holda unda internet bo‘lmaydi.

<a id="old-phone"></a>

## 10 dan eski Android telefon

1. **Address** (Manzil) va **Port** (Port)ni olish uchun yuqoridagi 1 dan 3 gacha bo‘lgan qadamlarni kompyuterda bajaring.
2. Telefonda **Settings → Wi-Fi** (yoki **Network & internet → Wi-Fi**) bo‘limini oching. Uy Wi-Fi tarmog‘ingizni bosib turing yoki sozlamalar belgisiga tegib, **Modify network** bandini tanlang.
3. **Advanced options** bandini oching, **Proxy** uchun **Manual**ni tanlang, kompyuterdagi **Address** va **Port**ni kiriting va **Save** tugmasini bosing.
4. Telefon brauzerida biror sahifa oching. Birinchi marta u ochilmasligi mumkin. Kompyuterda **Yes, allow** (Ha, ruxsat berish)ni bosing, keyin telefonda sahifani yangilang.

Ba’zi ilovalar Wi-Fi proksisini e’tiborsiz qoldiradi va kompyuterni chetlab o‘tadi. Kompyuter o‘chiq bo‘lganda yoki uydan chiqqanda xuddi shu Wi-Fi sozlamalarida **Proxy**ni yana **None**ga qaytaring, aks holda telefonda bu tarmoqda internet bo‘lmaydi.

## Android telefondan

Android TV, Google TV yoki TV pristavkaga Workbench VPN’ni bevosita televizorga o‘rnating. PlayStation, Switch, proksi menyusi bor boshqa televizor yoki shu Wi-Fi yo telefon ulanish nuqtasidagi planshet uchun telefon o‘z VPN’ini ulasha oladi ([oddiy ulanish nuqtasi nega VPN’ni chetlab o‘tadi](android-hotspot-vpn.uz.md)):

1. Telefonda Workbench VPN’ni server orqali ulang. Serverni chetlab o‘tish rejimida ulashib bo‘lmaydi.
2. Asosiy sahifada **VPNni televizorga ulashish** (yoki **Yana → VPNni ulashish**)ni bosing va **Ulashishni yoqish**ni bosing. Sahifada **Manzil** va **Port** paydo bo‘ladi (odatda port `8899`).
3. Televizor, pristavka yoki planshetda tarmoq sozlamalarini oching, shu Wi-Fi yoki ulanish nuqtasiga ulaning, qo‘lda proksini tanlang va shu manzil hamda portni kiriting. Login va parolni bo‘sh qoldiring.
4. Qurilma ulanganda telefon u siznikimi deb so‘raydi. **Ha, ruxsat berish**ni bosing. Qurilma **Ruxsat berilgan qurilmalar** ostida chiqadi va faqat shu seans uchun ruxsat oladi.

Televizor yoki pristavkada proksi sozlamasi orqali do‘kon, video va yuklamalar telefon orqali o‘tadi (faqat TCP), onlayn o‘yinlar va qurilma proksisini e’tiborsiz qoldiradigan ilovalar esa uni chetlab o‘tadi. VPN yoki Wi-Fi uzilganda ulashish avtomatik to‘xtaydi, shuningdek istalgan vaqtda ruxsat berilgan qurilma yonidagi **Uzish** yoki **Ulashishni o‘chirish**ni bosishingiz mumkin. Keyin internet yana ishlashi uchun televizor yoki pristavkada proksini o‘chiring.

## VPN’ni istalgan qurilmaga QR-kod orqali ulashish

1. Server orqali VPN ulangan Android telefonda **VPNni ulashish**ni oching va ulashishni yoqing. Telefon QR-kodni hamda mahalliy manzil va portni ko‘rsatadi.
2. Boshqa qurilmani shu Wi-Fi yoki telefon ulanish nuqtasiga ulang.
3. Telefon yoki planshetda kamerani QR-kodga qarating. Shu qurilma uchun qadamlar va manzil hamda portni nusxalash tugmalari bor sahifa ochiladi. Kompyuter, televizor yoki pristavkada kamera yo‘q: telefon ekranidagi manzil va portni qo‘lda kiriting.
   - **iPhone va iPad:** sahifada ko‘rsatilgan `/proxy.pac` manzili bilan **Settings → Wi-Fi → i → Configure Proxy → Automatic** qadamlarini bajaring yoki proksini qo‘lda sozlang.
   - **Boshqa Android telefon:** kerak bo‘lsa Workbench VPN’ni bevosita birinchi telefondan yuklab oling, keyin shu telefonni server sifatida qo‘shib ulanish uchun **Shu telefon orqali ulanish**ni bosing. Birinchi telefonning joriy serveri UDP’ni o‘tkazsa, qo‘ng‘iroqlar va onlayn o‘yinlar ham u orqali ishlaydi. Wi-Fi proksisini qo‘lda sozlash qadamlari ham ko‘rsatilgan.
   - **Windows, macOS va Linux:** tizim proksi sozlamalarida avtomatik sozlash skripti manzilini (`/proxy.pac`) ishlating yoki proksini qo‘lda sozlang.
   - **ChromeOS, televizor va pristavka brauzerlari:** manzil va portni qo‘lda kiriting, login va parolni bo‘sh qoldiring.
4. Boshqa qurilma haqiqatan ham proksidan foydalanganda birinchi telefon u siznikimi deb so‘raydi. Sozlash sahifasi yoki `/proxy.pac`ni ochish bu savolni chiqarmaydi. Shu seans uchun bir marta **Ha, ruxsat berish**ni bosing.

`/proxy.pac` fayli ommaviy saytlarni to‘g‘ridan-to‘g‘ri ulanishga o‘tmasdan telefon orqali yuboradi va faqat uy tarmog‘i manzillarini to‘g‘ridan-to‘g‘ri qoldiradi. Proksi orqali brauzerlar, video va yuklamalar telefon orqali o‘tadi, aksariyat onlayn o‘yinlar va ayrim ilovalar esa proksini e’tiborsiz qoldirib, uni chetlab o‘tadi. Workbench VPN o‘rnatilgan boshqa Android telefon barcha ilovalarni, server UDP’ni qo‘llab-quvvatlasa, UDP qo‘ng‘iroqlar va o‘yinlar bilan birga birinchi telefon orqali yuboradi. Ulashish tugagach, internet yana ishlashi uchun boshqa qurilmada proksini o‘chiring.

## Apple TV, Samsung, LG yoki Xbox

- **Xbox (Series X|S, One):** proksi sozlamasi yo‘q. **Entire computer** (Butun kompyuter) yoqilgan Windows mobil ulanish nuqtasi, Windows internetni ulashish bilan Ethernet kabeli yoki routerdan foydalaning. Qarang: [Xbox](xbox.uz.md).
- **Apple TV (tvOS):** oddiy modellarda Wi-Fi sozlamalarida qo‘lda proksi menyusi yo‘q (faqat MDM orqali konfiguratsiya profillari bor). App Store’dagi bepul ilovalar (tvOS 17+), Linux uy shlyuzi, AirPlay ekranni ko‘rsatish, HDMI yoki router uchun [VPN orqali Apple TV](apple-tv.uz.md) sahifasiga qarang.
- **Samsung (Tizen) va LG (webOS):** oddiy modellarda odatda proksi menyusi yo‘q (faqat IP va DNS). Kompyuterni HDMI kabeli bilan ulang va butun ekranni ko‘rsating.
- Video pleyer ichidagi translatsiya yoki AirPlay tugmasi yordam bermaydi: televizor videoni o‘zi, VPN’dan chetda yuklaydi. Buning o‘rniga butun ekranni ko‘rsating (ayrim pulli xizmatlar ekranni ko‘rsatishni taqiqlaydi).

## Tajribali foydalanuvchilar uchun: router

Routerga [o‘z serveringiz](i-have-a-key.uz.md) kerak. Bepul serverlar tez-tez to‘xtab qoladi, shunda butun uy internetsiz qoladi. **All ways and settings → Connect a phone, a TV, a console or a router → Router** (Barcha usullar va sozlamalar → Telefon, televizor, pristavka yoki routerni ulash → Router) bo‘limida dastur WireGuard yoki OpenClash uchun fayl tayyorlaydi va uni nima qilish kerakligini tushuntiradi.

## Ishlamasa

- **Telefon yoki kompyuter so‘ramayapti.** Pristavka xuddi shu uy tarmog‘ida bo‘lishi kerak. Mehmon tarmog‘i qurilmalarni bir-biridan ajratadi. Kompyuter firewall’i kiruvchi ulanishlar haqida so‘rasa, ruxsat bering.
- **Ishladi va to‘xtab qoldi.** Router kompyuter yoki telefonga boshqa manzil bergan bo‘lishi yoki telefondagi ulashish to‘xtagan bo‘lishi mumkin. Sahifada joriy manzil ko‘rsatiladi: uni pristavkaga qayta kiriting.
- **To‘xtatgandan keyin internet yo‘q.** Pristavka yoki televizorning tarmoq sozlamalarida proksini o‘chiring.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
