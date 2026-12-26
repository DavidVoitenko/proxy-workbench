---
layout: guide
lang: uz
title: "Bu qanchalik xavfsiz?"
description: "Qaysi saytlarni ochganingizni kim ko‘radi, begona server orqali nima qilish mumkin va nima mumkin emas, shuningdek parol kiritib qo‘ygan bo‘lsangiz nima qilish kerak."
entrance: open
order: 4
---

# Bu qanchalik xavfsiz?

[English](is-it-safe.md)

Begona odamning serveri saytlar va videolar uchun yaroqli. Parollar, bankingiz, ish yoki hujjatlar uchun undan foydalanmang.

Bepul serverlar va proksilarni begona odamlar yuritadi. Biz ularni tanimaymiz va ular uchun kafil bo‘la olmaymiz. Ilova ularning manzillarini internetdagi ochiq ro‘yxatlardan oladi. Nima uchun biror kishi serverni hamma uchun ochib qo‘yganini hech kim bilmaydi: proksi hatto xato bilan ham ochiq bo‘lishi mumkin.

## Kim nimani ko‘radi

<!-- who-sees -->

| Usul | Qaysi saytlarni ochganingizni kim ko‘radi | Nimalarga mos | Nimalarga mos emas |
| --- | --- | --- | --- |
| **Bepul server** | Uning egasi, begona odam. Egasi manzilingizni ham ko‘radi. | Hisobga kirmasdan saytlar va videolar | Parollar, bankingiz, ish, hujjatlar, torrentlar |
| **Bepul proksi** | Uning egasi, begona odam, u manzilingizni ham ko‘radi. Provayderingiz ham: proksiga ulanish odatda shifrlanmaydi. | Ommaviy sahifalar va sayt boshqa mamlakatdan qanday ko‘rinishini ko‘rish | Parollar, bankingiz, ish, hujjatlar, torrentlar |
| **Pulli proksi yoki VPN** | Sotuvchi, u manzilingizni ham ko‘radi va odatda kim to‘laganini biladi. Shifrlanmagan proksida provayderingiz ham. | Sotuvchiga ishonib topshiradigan hamma narsa | Sotuvchiga ishonchingiz komil bo‘lmasa, bankingiz va hujjatlaringiz |
| [**O‘z serveringiz**](own-server.uz.md) | Xosting kompaniyasi server trafigi qayerga ketayotganini ko‘radi va odatda kim to‘laganini biladi. Begona odamlar yo‘q. | Hisoblar, pochta va kundalik ishlar. Bank server manzilini rad etishi mumkin. | Uni begonalarga berish: ular qilgan hamma ish siz qilgandek ko‘rinadi |
| **Serversiz** | Odatdagidek provayderingiz. | Oddiy internetda qiladigan hamma ish, bankingiz ham | Manzilingizni yashirish: saytlar uni ko‘radi |

Kimdir chat yoki kanalda hamma uchun joylagan kalit ham bepul server: uni begona odam yuritadi. Ilova bunday kalitni o‘zingiznikidan ajrata olmaydi va uni sizniki deb hisoblaydi.

Bepul WARP kaliti boshqacha: u yerda egasi o‘rnida Cloudflare kompaniyasi turadi va u ham manzilingizni ko‘radi.

Nega torrentlar emas: ayni faylni ulashayotgan hamma server manzilini ko‘radi va shikoyatlar uning egasiga boradi. Torrent dasturi ulanishni chetlab o‘tib, haqiqiy manzilingizni ham ko‘rsatishi mumkin.

## Sizni nima himoya qiladi

- **Saytlarni shifrlash: `https://`.** U bilan server egasi sayt nomini ko‘radi, lekin nima o‘qiyotganingiz va yozayotganingizni ko‘rmaydi. Brauzer “Not secure” (“Xavfsiz emas”) deb belgilagan sahifani o‘qish va o‘zgartirish mumkin. Brauzer sertifikat haqida ogohlantirsa, sahifani yoping.
- **Sertifikatlarni tekshirish.** Ulanishdan oldin ilova server orqali haqiqiy saytni ochadi va uning sertifikatini tekshiradi. Uni almashtiradigan server ishlatilmaydi.
- **Shifrlanmagan sahifalar.** Ilova o‘zi topgan bepul serverlar va proksilar orqali oddiy `http://` sahifalarini o‘tkazmaydi: egasi ularni o‘qishi va o‘zgartirishi mumkin. Telefonda ularga ulanishni uzmaguningizcha ruxsat berishingiz mumkin: **Yana → Tajribali foydalanuvchilar uchun → Hozir nimalar himoyalangan**. O‘zingiz qo‘shgan kalit orqali ular ochiladi.
- **Ikki server.** Ulanish ketma-ket ikki server orqali o‘tishi mumkin. Birinchisi manzilingizni ko‘radi, saytlarni emas; ikkinchisi saytlarni ko‘radi, manzilingizni emas. Bu sekinroq. Ikkalasi bir kishiniki bo‘lsa yoki ikkinchisi shifrlanmagan proksi bo‘lsa, yordam bermaydi. **Yopiq** himoya ham bor: kompyuterda **All ways and settings → Protection: usual, sealed or double** (Barcha usullar va sozlamalar → Himoya: oddiy, yopiq yoki ikki karra), Android’da **Yana → Himoya**. Bu ortida Cloudflare WARP turgan server, shuning uchun server egasi saytlaringizni, Cloudflare esa manzilingizni ko‘rmaydi. [Bu haqda batafsil](../vpn/double-protection.md)

## Ilova nimalarni qila olmaydi

- Bepul serverni kim yuritishini va nimalarni yozib olishini aytish. Tekshiruv server ishlashini ko‘rsatadi, unga ishonish mumkinligini emas.
- Har bir saytni tekshirish. Server tekshirilmagan saytni soxtalashtirishi mumkin, shunda faqat brauzer ogohlantiradi.
- Boshqa dasturga nusxalagan proksingizni nazorat qilish. Bu tekshiruvlar u yerda ishlamaydi.
- Kirgan saytingizdan sizni yashirish.
- Fayldagi virusdan yoki soxta saytdan himoya qilish.
- Provayderingizdan VPN ishlatayotganingizni yashirish.

## Begona server orqali biror narsa kiritib qo‘ygan bo‘lsangiz

1. Ulanishni uzing. Qolgan ishlarni oddiy internetingiz orqali bajaring. Sayt u yerda ochilmasa, o‘z serveringizdan yoki ishonadigan VPN’dan foydalaning.
2. O‘sha saytdagi parolni va shu parol ishlatiladigan hamma joydagi parollarni o‘zgartiring.
3. Ikki bosqichli kirishni yoqing: parol va kod.
4. Hisob sozlamalarida boshqa barcha qurilmalardan chiqing.
5. Karta ma’lumotlarini kiritganmisiz? Kartadagi raqam orqali bankka qo‘ng‘iroq qiling.

Sayt manzili to‘g‘ri bo‘lsa va brauzer “Not secure” deb belgilamagan hamda ogohlantirmagan bo‘lsa, parolni katta ehtimol bilan hech kim ko‘rmagan. Baribir uni o‘zgartirgan ma’qul.

## Sizga bog‘liq narsalar

- **Qonun.** VPN va proksilar haqidagi qonunlar mamlakatga qarab farq qiladi. O‘z mamlakatingiz qonunlarini bilib oling: ilovadan qanday foydalanishingizga o‘zingiz javobgarsiz ([Siz yashayotgan joyda VPN qonuniymi?](is-vpn-legal.uz.md)).
- **Ishda.** Litsenziyalarimiz bo‘yicha tijorat va ichki foydalanishga ruxsat berilgan; avval IT administratoringizdan so‘rang ([Ishda foydalansam bo‘ladimi?](use-at-work.uz.md)).
- **Hisob va reklama yo‘q.** Ilova ro‘yxatdan o‘tish, reklama yoki hujjat talab qilmaydi ([Ro‘yxatdan o‘tish, reklama va hujjatsiz VPN](no-account-no-ads.uz.md)).
- **Boshqalarning serverlari.** Ular orqali hujum, spam, buzib kirish va juda katta yuklab olishlar qilmang. Boshqalar ham ulardan foydalanadi.
- **Kafolat yo‘q.** Litsenziyalarida yozilganidek, ilova bepul va kafolatsiz taqdim etiladi: [kompyuter uchun](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE) va [Android uchun](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE). Bu sahifa yuridik maslahat emas. [Foydalanish shartlari](../terms.md)

## Ilovada buni qayerdan topish mumkin

- **Kompyuterda** (dastur hozircha inglizcha): **Internet → All ways and settings → How safe is it?** (Barcha usullar va sozlamalar → Bu qanchalik xavfsiz?). Shu havola bepul serverlardan oldingi savolda va proksilar ro‘yxati ostida ham bor.
- **Android telefonda:** **Yana → Yordam → Bu qanchalik xavfsiz?**

## Telefonda VPN bo‘lishi xavf tug‘dirsa

Android’da **Yana → Ko‘zga tashlanmaydigan ilova** bo‘limini oching:

- **Boshqa belgi va nom.** Bosh ekran va Android TV uchun Kalkulyator, Eslatmalar, Ob-havo yoki Soatni tanlang. Bildirishnomalar betaraf bo‘lib qoladi va qulflangan ekranda yashiriladi. Tezkor sozlamalar tugmasi va bosh ekran vidjeti ham betaraf qoladi, ularni olib tashlashingiz ham mumkin. Android haqiqiy nomni Android sozlamalarida, ulanganda holat satrida VPN belgisini va tizim talab qiladigan xabarni baribir ko‘rsatadi.
- **Ilovani qulflash.** Ilovani ochganda darhol yoki fonda 1 yoxud 5 daqiqa turgandan keyin barmoq izi, yuz, PIN yoki chizmani so‘raydi. Sahifalar yaqinda ishlatilgan ilovalar ro‘yxatida hech qachon ko‘rinmaydi. Ulanish, tezkor sozlamalar tugmasi va bildirishnoma tugmalari ishlashda davom etadi, shuning uchun ulanishni o‘chirishdan qulflanib qolmaysiz.
- **Hammasini o‘chirish.** Bitta tasdiqdan keyin telefondan barcha saqlangan ulanishlar, sozlamalar, ro‘yxatlar va hisobotlarni o‘chiradi va ilovani o‘rnatilgandagi holatidek yopadi.

Nima kerakligiga ishonchingiz komil emasmi? [Proksi, VPN, Tor yoki DNS](vpn-proxy-tor-dns.uz.md). VPN’dan xalos bo‘lmoqchimisiz? [Uni o‘chiring yoki olib tashlang](turn-off-vpn.uz.md) va [to‘lovni bekor qiling](cancel-vpn-subscription.uz.md).

Begona odamlar umuman bo‘lmasligini xohlaysizmi? [Ishonadigan odamingizdan proksi yoki VPN](i-have-a-key.uz.md) oling yoki [o‘z serveringizni](own-server.uz.md) sozlang. Ilovaning o‘zi qaysi manzillarga so‘rov yuborishi [Maxfiylik](../privacy.md) sahifasida yozilgan.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
