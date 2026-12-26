---
layout: guide
lang: uz
title: "Butun uy uchun VPN: konsol, televizor, iPhone"
description: "PlayStation, Xbox, Switch, Apple TV, televizor yoki telefonni faqat Shlyuz va DNS’ni o‘zgartirib, bitta Linux Docker konteyneri orqali ulang."
entrance: open
order: 34
---

# Butun uy uchun VPN: konsol, televizor, iPhone

[English](home-gateway.md)

## Menga mos keladimi?

**Sizga kerak bo‘ladigan narsalar:**

- Doim yoniq turadigan va routerga **Ethernet kabeli** bilan ulangan Linux kompyuter (64-bitli OS o‘rnatilgan Raspberry Pi, mini-kompyuter yoki `macvlan` bilan Docker ishlatadigan NAS).
- Linux yadrosi **4.11 yoki undan yangi**, `/dev/net/tun` va `nf_tables` (standart yopiq rejim uchun kerak). Ko‘pchilik eski NAS modellari, jumladan ko‘plab Synology modellarida qayta yuklashdan keyin `/dev/net/tun` bo‘lmaydi yoki yadro 4.4 versiyada ishlaydi va bu talablarga javob bermaydi. Avval Linux kompyuterda tekshiring:

  ```sh
  uname -r; ls /dev/net/tun /proc/sys/net/ipv4/ip_unprivileged_port_start
  ```

  Yadro versiyasi `4.11` yoki undan yuqori bo‘lishi va ikkala yo‘l ham mavjud bo‘lishi kerak.
- Bu rejimda Linux kompyuterdagi Wi-Fi ishlamaydi (`macvlan` simli tarmoq kartasini talab qiladi), Windows va Mac’dagi Docker esa konteynerga uy tarmog‘ida o‘z manzilini bera olmaydi.

**Qachon boshqa yo‘l yaxshiroq:**

Doim yoniq turadigan simli Linux kompyuteringiz bo‘lmasa, bu qo‘llanma sizga mos kelmaydi. Xbox, Apple TV hamda ko‘pchilik Samsung yoki LG televizorlarida proksi maydoni yo‘q, shuning uchun shlyuz orqali ularning trafigi routerni o‘zgartirmasdan VPN orqali o‘tadi. Linux serversiz ham boshqa yo‘llar bor:

- [Xbox](xbox.uz.md): Windows mobil ulanish nuqtasi, Windows kompyuterdan Ethernet kabeli yoki router.
- [PlayStation](playstation.uz.md) va [Nintendo Switch](nintendo-switch.uz.md): Android telefon yoki kompyuterdan proksi.
- [Android TV va Google TV](android-tv.uz.md): Workbench VPN’ni to‘g‘ridan-to‘g‘ri televizorga o‘rnating.
- Samsung, LG va Apple TV: HDMI kabeli, butun ekranni uzatish yoki router ([televizor, konsol yoki router](tv-console-router.uz.md)).

Siz o‘sha Linux kompyuterda bitta konteynerni ishga tushirasiz va qurilmada faqat **IP**, **Gateway** (Shlyuz) hamda **DNS** qiymatlarini o‘zgartirasiz. Konsol yoki televizorga hech narsa o‘rnatilmaydi, router ham o‘zgarishsiz qoladi.

> **Ochiq cheklovlar:** bepul serverlar begona odamlarga tegishli va ularning egalari uyingiz qaysi saytlarni ochishini ko‘radi (banklar, to‘lov xizmatlari, sotuvchi kabinetlari va davlat xizmatlari [bizning ro‘yxatimizdan](../vpn/finance-domain-sources.md) manzilni yashirishni yoqmaguningizcha to‘g‘ridan-to‘g‘ri ochiladi). Bepul serverlar do‘kon, video va yuklab olish uchun mos, lekin do‘stlar bilan onlayn o‘yinlar uchun **emas**: ular onlayn o‘yin uchun sekin va ko‘pincha UDP o‘tkazmaydi. Onlayn o‘yin yoki kundalik uy foydalanishi uchun [o‘z serveringiz](i-have-a-key.uz.md) yaxshiroq.

### Agar faqat DNS’ni o‘zgartirish mumkin bo‘lsa

DNS qurilmaga sayt manzilini aytadi. Yo‘lni esa shlyuz belgilaydi. DNS konteyner manzilini qaytarsa ham, ulanish boshidagi sayt nomi (SNI) yashirilgan bo‘lishi mumkin. Brauzer umumiy serverga bitta ulanish orqali bir nechta saytni so‘rashi mumkin. Shlyuz shifrlangan so‘rovlar ichidagi nomlarni o‘qiy olmaydi. O‘z DNS’i bor ilova to‘g‘ridan-to‘g‘ri ketishi mumkin.

Bu yerda faqat DNS rejimi yo‘q. DNS’ni allaqachon o‘zgartirgan bo‘lsangiz, avvalgi qiymatini qaytaring. [O‘z serveringiz bilan routerdan foydalanishingiz](home-router.uz.md) mumkin. Proksi, foydalanuvchi nomi va parol maydonlari bor ilovalar uchun [Home Assistant](home-assistant-vpn.uz.md)ga qarang.

### Agar Starlink ishlatsangiz

Routerda Ethernet porti yoki mos adapter kerak bo‘ladi. Kompyuterni kabel bilan ulang. Televizor uni o‘sha uy tarmog‘ida ko‘ra olishi kerak. Ajratilgan mehmon tarmog‘i televizorga tekshiruv sahifasini ochishga xalaqit berishi mumkin. Quyida ko‘rsatilganidek o‘z tarmoq manzillaringizni ishlating. Routerni oddiy rejimida qoldiring. Bypass’ni yoqish yoki internetga port ochish kerak emas.

## Sozlash

1. [compose.gateway.yml](../../compose.gateway.yml) faylini simli Linux kompyuteringizdagi (Raspberry Pi, mini-kompyuter yoki mos NAS) papkaga yuklab oling.
2. Uning yonida simli tarmoq kartangiz, uy tarmog‘i (subnet), router manzili va konteyner uchun bo‘sh manzil bilan `.env` faylini yarating (qiymatlarni yakka tirnoq ichida yozing):

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   Bu kompyuterdagi `ip route` buyrug‘i shu raqamlarni ko‘rsatadi. `default via 192.168.1.1 dev eth0` satrida router `via` dan keyin, karta esa `dev` dan keyin turadi. `PW_NET_CARD` Wi-Fi emas, routerga kabel bilan ulangan simli Ethernet interfeysi bo‘lishi kerak. Konteyner uchun hech kim ishlatmayotgan manzilni, yaxshisi tarmoqning oxiridan tanlang.

   Kalit yoki obunangiz bormi? Uni `PW_VPN_KEY='...'` qilib yozing va `PW_VPN_STRANGERS` qatorini olib tashlang.
3. Konteynerni ishga tushiring: `docker compose -f compose.gateway.yml up -d`.
4. `docker compose -f compose.gateway.yml ps` buyrug‘i `healthy` ko‘rsatguncha kuting.
5. Har bir qurilma uchun aniq raqamlar va qadamlarni hamda ishlatilayotgan server mamlakati va kechikishini chiqarish:

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

6. PlayStation, Xbox, Switch, Apple TV, televizor (Android TV, Google TV, Samsung yoki LG), iPhone, Android yoki Windows qurilmangizda tarmoq sozlamalarini oching, **Manual** (Qo‘lda) yoki **Static** (Statik) IP va DNS’ni tanlang hamda yuqoridagi buyruq ko‘rsatgan barcha to‘rtta qiymatni kiriting: qurilma IP manzili, tarmoq niqobi (yoki prefiks uzunligi), shlyuz (router) va DNS. iPhone’da avval **Configure IP** bo‘limida **Save** (Saqlash)ni bosing, keyin **Configure DNS** bo‘limini oching, eski yozuvlarni o‘chiring, DNS manzilini qo‘shing va **Save** (Saqlash)ni bosing.

## Televizor uchun qadamlar

Menyu nomlari model va yiliga qarab biroz farq qilishi mumkin. `steps` buyrug‘i chiqargan to‘rtta raqamni (qurilma IP, tarmoq niqobi yoki prefiks uzunligi, shlyuz va DNS) kiriting. **Gateway** (Shlyuz) ham, **DNS** ham konteyner manzilini oladi.

- **Android TV / Google TV:** televizor APK fayllarini o‘rnatishga ruxsat bersa, [Workbench VPN’ni to‘g‘ridan-to‘g‘ri televizorga o‘rnatish](android-tv.uz.md) osonroq va Linux kompyuter kerak emas. Buning o‘rniga uy shlyuzidan foydalanish uchun **Settings → Network & Internet → Wi-Fi yoki Ethernet tarmog‘ingiz → IP settings → Static** bo‘limini oching. Qurilma IP, shlyuz, prefiks uzunligi (masalan `24`) va DNS 1 qiymatlarini kiriting.
- **Samsung (Tizen):** **Settings → General (yoki Connection) → Network → Network Status → IP Settings** bo‘limini oching. **IP setting** bandini **Enter manually** (va alohida ko‘rsatilsa **DNS setting** bandini **Enter manually**) ga o‘tkazing, keyin IP Address, Subnet Mask, Gateway va DNS Server maydonlarini to‘ldiring.
- **LG (webOS):** **Settings (tishli g‘ildirak belgisi) → All Settings → General → Network** (eski webOS’da: **All Settings → Network**) bo‘limini oching. **Wired Connection (Ethernet)** yoki **Wi-Fi Connection → Other Wi-Fi Settings → Advanced Wi-Fi Settings → Edit** bandini tanlang. **Set Automatically** ni o‘chiring, IP Address, Subnet Mask, Gateway va DNS Server maydonlarini to‘ldiring, keyin **Connect** ni tanlang.
- **Roku:** bu yerda shlyuzdan foydalanib bo‘lmaydi. [Roku tarmoq sozlamasi](https://support.roku.com/en-us/article/connect-to-wifi) faqat simli yoki Wi-Fi, tarmoq nomi va parolni so‘raydi, shlyuz yoki DNS uchun maydonlari yo‘q. O‘z serveringiz bor router yoki [Windows ulanish nuqtasi](tv-samsung-lg.uz.md#through-a-windows-computer)dan foydalaning.

## Konsolim haqiqatan ham VPN orqali chiqyaptimi?

**Brauzeri bor qurilmada** (televizor, telefon, kompyuter) `http://` va konteyner manzilini, masalan `http://192.168.1.250` ni oching. Bir necha soniyadan keyin sahifa quyidagilardan birini aytadi:

- *This device goes through the VPN* (Bu qurilma VPN orqali ishlamoqda), mamlakat va kechikish bilan.
- *This device does not go through the VPN* (Bu qurilma VPN orqali ishlamayapti) va nima kiritish kerakligi.
- *No server works now* (Hozir hech bir server ishlamayapti) va qurilma yopiqmi yoki to‘g‘ridan-to‘g‘ri chiqyaptimi.

Sahifa faqat ko‘rsatadi. Unda bosadigan hech narsa yo‘q va u faqat konteynerdan foydalanishi mumkin bo‘lgan qurilmalarda ochiladi.

Yashil “VPN is working” belgisi brauzer shlyuzning ichki sahifasiga manzil bo‘yicha ham, nom bo‘yicha ham yetib borganida va shlyuz VPN’ga ulanganida chiqadi. Bu brauzer sozlamasini tekshiradi. U barcha ilovalar yoki IPv6’ni tekshira olmaydi. Natijani ulashish uchun skrinshotda faqat belgi va uch qadamli katakchani qirqib oling. Qurilma manzili tashqarida qoladi.

**Brauzeri yo‘q konsol uchun** konteynerdan oxirgi o‘n daqiqada har bir qurilma qaysi yo‘ldan chiqqanini so‘rang:

```sh
docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container devices
```

```text
Now: the VPN works, delay 48 ms.

Devices of the last 10 minutes:

  Device         Through the VPN   Directly    Refused
  192.168.1.50   5 s ago           -           -
  192.168.1.70   -                 1 min ago   -   (always directly)
  192.168.1.99   -                 -           2 min ago
```

Konsol manzili uning tarmoq sozlamalarida ko‘rsatiladi. Unda do‘konni oching va yana qarang: **Through the VPN** ostidagi vaqt yangilangan bo‘lishi kerak. **Refused** shifrlashsiz ulanishni ham anglatishi mumkin: bepul serverlarda konteyner uni to‘xtatadi, chunki server egasi uni o‘qiy olishi mumkin edi. Ro‘yxat konteyner xotirasida o‘n daqiqa turadi va hech qanday saytlarni saqlamaydi.

## Turli qurilmalar uchun turli qoidalar

Barcha sozlamalar `.env` fayliga yoziladi. Qurilma o‘z manzili bilan ko‘rsatiladi, bir nechtasi vergul bilan ajratiladi. Shuning uchun bunday qurilmaga **doimiy manzil** bering: uni qurilmada qo‘lda kiriting yoki routerda zaxiralang. O‘zgartirishdan keyin `docker compose -f compose.gateway.yml up -d` buyrug‘ini bajaring.

### VPN uzilganda televizor ishlab turadi

```sh
PW_VPN_DIRECT_WHEN_DOWN='192.168.1.70'
```

Server ishlab turganda televizor hamma kabi VPN orqali chiqadi. Hech bir server ishlamaganda u to‘g‘ridan-to‘g‘ri internetga chiqadi, boshqa barcha qurilmalar esa yopiq qoladi. O‘zgarish taxminan bir daqiqagacha vaqt oladi, server qaytishi bilanoq televizor yana u orqali chiqadi. To‘g‘ridan-to‘g‘ri chiqayotganda saytlar haqiqiy manzilingizni ko‘radi va sizda bloklangan narsalar ochilmaydi.

`PW_VPN_DEVICES` ro‘yxatida ham turgan qurilma yopiq qoladi: bu ro‘yxat "faqat VPN orqali" degan ma’noni bildiradi. Konteynerning o‘zi o‘chirilganda, undan foydalanadigan hech bir qurilmada internet bo‘lmaydi.

### Bolalar rejimi

```sh
PW_VPN_KIDS='192.168.1.60, 192.168.1.61'
```

Bu qurilmalar uchun konteyner kattalar saytlarini rad etadi: ochiq [Stiven Blek ro‘yxati](https://github.com/StevenBlack/hosts)dagi taxminan 48 000 ta nom va ularning ostidagi hamma narsa. U ro‘yxatni VPN orqali yuklab oladi va haftada bir marta yangilaydi. Yangilash ishlamasa, eski ro‘yxat kuchda qoladi. Ro‘yxat umuman bo‘lmasa, masalan birinchi ishga tushirishda, bu qurilmalar u kelguncha **internetsiz** qoladi.

**Bu yordam, kafolat emas.** U faqat ro‘yxatdagi nomlarni biladi, shuning uchun yangi sayt o‘tib ketadi, qidiruv tizimi, messenjerlar va ijtimoiy tarmoqlardagi rasmlar ham shunday. Bola uni mobil internet, qurilmadagi boshqa VPN yoki proksi, tarmoq sozlamalaridagi boshqa manzil yoki shlyuz, routerda yoqilgan holda qolgan IPv6 yoki sayt nomlarini yashiradigan brauzer bilan aylanib o‘tadi. Konteyner bitta qurilma uchun DNS xizmatining oilaviy filtrini ham yoqa olmaydi, chunki unda hamma uchun bitta DNS bor. Telefon, konsol yoki televizorning ota-ona nazoratini ham alohida sozlang.

### Kamroq reklama

```sh
PW_VPN_BLOCK_ADS='yes'
```

Barcha qurilmalar uchun konteyner reklama va kuzatuvchilar nomlarini rad etadi, kompyuter dasturidagi **Block ads and trackers** (Reklama va kuzatuvchilarni bloklash) tugmasi bilan bir xil ro‘yxatdan foydalanadi. Bu reklama bloklagich o‘rnatib bo‘lmaydigan televizorlarda yordam beradi. YouTube’dagidek video bilan bitta manzildan keladigan reklamalar qoladi. Biror ilova ishlamay qolsa, bu qatorni olib tashlang.

### O‘yinlar

```sh
PW_VPN_UDP='yes'
```

O‘yinlar va ovozga UDP kerak, ko‘pchilik bepul serverlar esa uni o‘tkazmaydi. Bu sozlama bilan konteyner ulangandan keyin sakkiztagacha ishlaydigan serverni sinab ko‘radi va eng kam kechikish bilan UDP o‘tkazadiganini qoldiradi. Bunga taxminan yarim daqiqa ketadi va bu paytda yuklab olishlar uzilishi mumkin. Kimdir o‘ynayotgan paytda u serverni almashtirmaydi. `devices` va `steps` kechikishni ko‘rsatadi.

## IPv6’ni tekshiring

Konteyner faqat IPv4 bilan ishlaydi. Routeringiz IPv6 tarqatsa, qurilmalar routerning IPv6 manzili va IPv6 DNS’ini saqlab qoladi, shuning uchun trafikning bir qismi hech bir VPN serveri ishlamaganda ham VPN’ni chetlab router orqali to‘g‘ridan-to‘g‘ri ketadi.

- **Qanday payqash mumkin:** qurilmaning tarmoq tafsilotlarida IPv6 manzili yoki IPv6 DNS’i (ikki nuqta `:` bilan uzun manzillar) ko‘rinadi, IP tekshirish sayti VPN mamlakati o‘rniga oddiy manzil yoki mamlakatingizni ko‘rsatadi, yoki hech bir VPN serveri javob bermayotganda ham saytlar ochilaveradi.
- **Qanday tuzatish mumkin:** avval router sozlamalarida IPv6’ni o‘chiring (ko‘pchilik televizor, konsol va telefonlarda o‘zining IPv6 tugmasi yo‘q). Windows’da tarmoq adapteri xususiyatlaridan **Internet Protocol Version 6 (TCP/IPv6)** ni ham o‘chirishingiz mumkin.

## Server to‘xtaganda va qanday qilib orqaga qaytish

Qurilmalar undan foydalanayotgan butun vaqt davomida konteyner ishlab turishi kerak. Standart yopiq rejimda bloklash konteyner ishga tushgan birinchi lahzadan amal qiladi (konteyner yuklanayotgan qisqa bir-ikki soniyadan tashqari): hech bir VPN serveri javob bermaganda, o‘sha qurilmalarning **IPv4** trafigi to‘g‘ridan-to‘g‘ri chiqib ketish o‘rniga to‘xtaydi. Router yoki qurilmada IPv6 o‘chirilgan bo‘lsa, hech narsa to‘g‘ridan-to‘g‘ri chiqmaydi.

Qurilmani oddiy internetga qaytarish uchun uning IP va DNS sozlamalarini yana **Automatic** (Avtomatik) holatiga qaytaring (LG’da: **Set Automatically** ni qayta yoqing).

Faqat televizor davom etsinmi yoki hammami? [VPN uzilganda televizor ishlab turadi](#vpn-uzilganda-televizor-ishlab-turadi) bo‘limiga qarang. `PW_VPN_WHEN_DOWN='direct'` barcha qurilmalarga to‘g‘ridan-to‘g‘ri chiqishga ruxsat beradi.

Barcha sozlamalar va ichki ishlashi: [Docker orqali o‘rnatish](../automation/docker.md#home-gateway).

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
