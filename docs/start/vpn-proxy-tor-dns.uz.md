---
layout: guide
lang: uz
title: "Nimani tanlash kerak: proksi, VPN, Tor yoki DNS"
description: "VPN nima, provayderingiz nimani ko‘radi va har bir usul provayder, sayt hamda server egasidan nimani yashiradi."
entrance: open
order: 4.5
---

# Nimani tanlash kerak: proksi, VPN, Tor yoki DNS

[English](vpn-proxy-tor-dns.md)

## VPN nima va provayder nimani ko‘radi

VPN bu qurilmangizdan boshqa kompyuterga, ya’ni serverga boradigan shifrlangan yo‘l. Saytlar o‘sha yerdan ochiladi. Internet provayderingiz serverga qachon ulanganingizni va qancha ma’lumot o‘tganini ko‘radi, lekin qaysi saytlarni ochganingizni ko‘rmaydi. Buning o‘rniga buni server egasi ko‘radi. Demak, VPN sizni ko‘rinmas qilib qo‘ymaydi: u ishonchingizni provayderdan server egasiga ko‘chiradi.

<!-- who-sees -->

## Kimdan nima yashiriladi

| Usul | Provayderdan: qaysi saytlarni ochasiz | Saytdan: sizning manzilingiz | Server egasidan |
| --- | --- | --- | --- |
| Proksi | Odatda yashirilmaydi | Undan foydalanayotgan dasturda yashiriladi | Manzilingiz va saytlarni ko‘radi |
| VPN | Yashiriladi | Yashiriladi | Manzilingiz va saytlarni ko‘radi |
| Tor | Yashiriladi | Yashiriladi | Hech bir ega ikkalasini birdan ko‘rmaydi |
| Shifrlangan DNS | Faqat so‘rovlar: provayder ko‘pincha saytni baribir bilishi mumkin | Yashirilmaydi | DNS xizmati manzilingizni va siz so‘ragan nomlarni ko‘radi |

**Proksi.** Bu bitta dastur, masalan brauzer uchun vositachi. Ko‘pchilik bepul proksilar shifrlashdan foydalanmaydi, shuning uchun saytlarni provayderingiz ham ko‘radi.

**VPN.** U brauzerni yoki butun kompyuterni server orqali o‘tkazadi. [Butun kompyuter](whole-computer.uz.md) qamrab olinmasa, brauzerdagi qo‘ng‘iroqlar va ayrim dasturlar uni chetlab o‘tishi mumkin.

**Tor.** U ulanishni turli odamlarning bir nechta serveri orqali o‘tkazadi. U sekin. Provayderingiz Tor’dan foydalanayotganingizni ko‘rishi mumkin va ko‘p saytlar uning manzillariga shubha bilan qaraydi. Oxirgi server saytni ko‘radi, lekin manzilingizni ko‘rmaydi. [Ilovadagi Tor](../vpn/tor-and-warp.md).

**Shifrlangan DNS.** U faqat “bu saytning manzili nima” degan savolni yashiradi va javob almashtirilishining oldini oladi. U oddiy bloklashlarga qarshi yordam beradi, lekin u VPN emas.

Har qanday usulda ham hisobingizga kirsangiz, sayt sizni taniydi. `https://` bilan server egasi sayt nomini ko‘radi, lekin nima o‘qib yozganingizni ko‘rmaydi. Bepul serverlar begona odamlarga tegishli: ular orqali bankka kirmang va parol kiritmang. Batafsil: [Bu qanchalik xavfsiz?](is-it-safe.uz.md)

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
