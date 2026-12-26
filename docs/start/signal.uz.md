---
layout: guide
lang: uz
title: "Signal: xabarlar, qo‘ng‘iroqlar va TLS proksi"
description: "Signal xabarlari va qo‘ng‘iroqlarini VPN orqali ulang yoki Signal TLS proksi havolasini kiriting."
entrance: open
order: 31
---

# Signal: xabarlar, qo‘ng‘iroqlar va TLS proksi

[English](signal.md)

Tarmog‘ingizda Signal xabar yubormayapti yoki ovozli va video qo‘ng‘iroqlarni ulay olmayapti.

## Nima qilish kerak

Kompyuterdagi dastur hozircha o‘zbek tilida emas va inglizcha ko‘rsatiladi. Shuning uchun uning tugmalari nomi bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

1. Qurilmangizda mavjud bo‘lsa, avval Signal’ning ichki cheklovlarni aylanib o‘tish imkoniyatini sinab ko‘ring (Signal Settings → Privacy → Advanced → Censorship circumvention).
2. Kompyuterda Proxy Workbench’ni oching, **Internet**ni tanlang, **Connect** (Ulanish)ni bosing va Signal Desktop hamda UDP qo‘ng‘iroqlari VPN orqali o‘tishi uchun **Entire computer** (Butun kompyuter)ni yoqing ([VPN orqali nimalar o‘tishini tanlang](whole-computer.uz.md)).
3. Telefonda ishonchli odam bergan Signal proksi havolasini (`https://signal.tube/#...`) oching va Signal ichida tasdiqlang ([Signal proksi qo‘llanmasi](https://support.signal.org/hc/articles/360056058012-Proxy-Support)).
4. Serverda o‘z TLS proksingizni ishga tushirish uchun rasmiy [Signal-TLS-Proxy](https://github.com/signalapp/Signal-TLS-Proxy) ko‘rsatmasiga amal qiling. Proxy Workbench Signal TLS proksisini avtomatik sozlamaydi.

## Android telefonda

1. [Workbench VPN](phone-android.uz.md)ni oching, **Nima uchun: hammasi** tugmasini bosing va **Qo‘ng‘iroqlar**ni tanlang.
2. **Ulanish**ni bosing, ovoz sifati beqaror bo‘lsa, **Yana** → **O‘yinlar va qo‘ng‘iroqlar** bo‘limini tekshiring.

Signal xabarlar va qo‘ng‘iroqlarni boshdan-oyoq shifrlaydi, shuning uchun proksi yoki VPN server xabar mazmunini o‘qiy olmaydi, biroq proksi IP manzilingizni ko‘radi. Signal qo‘ng‘iroqlari uchun TCP 443 kerak va UDP (guruh qo‘ng‘iroqlari uchun 3478 va 10000 portlari bilan) ruxsat etilganda eng yaxshi ishlaydi ([Signal yordam markazi](https://support.signal.org/hc/articles/360056058012-Proxy-Support)).

## Ishlamasa

- Xabarlar ketadi, qo‘ng‘iroqlar ishlamaydi. Server UDPni bloklayotgan bo‘lishi mumkin. Kompyuterda **Another server** (Boshqa server)ni bosing yoki Android’da **O‘yinlar va qo‘ng‘iroqlar** bo‘limidan foydalaning.
- Signal Desktop oflayn qolmoqda. **Entire computer** (Butun kompyuter) yoqilganini tekshiring.
- TLS proksi havolasi ulanmayapti. Uni yuritadigan odamdan so‘rang yoki o‘rniga VPNga o‘ting.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
