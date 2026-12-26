---
layout: guide
lang: uz
title: "VPN Gate va bepul ommaviy serverlar"
description: "Proxy Workbench’da VPN Gate serverlari yo‘q: buning o‘rniga o‘z bepul serverlar ro‘yxatimizga qanday ulanish mumkin."
entrance: open
order: 42
---

# VPN Gate va bepul ommaviy serverlar

[English](vpn-gate.md)

Siz [VPN Gate](https://www.vpngate.net/) (Sukuba universiteti loyihasi) kabi bepul ko‘ngilli serverlarni qidiryapsiz yoki Proxy Workbench’da VPN Gate’ning `.ovpn` faylini ochishga urinyapsiz.

Proxy Workbench’da VPN Gate serverlari **yo‘q** va u `.ovpn`, SoftEther, L2TP/IPsec yoki MS-SSTP profillarini ocha olmaydi. Buning o‘rniga u har 3 soatda [jonli serverlar sahifasida](https://proxyworkbench.com/servers.uz.html) yangilanadigan o‘z bepul ommaviy serverlar katalogidan (VLESS, VMess, Shadowsocks, Trojan, Hysteria2 va boshqalar) foydalanadi.

Kompyuterdagi dastur hozircha o‘zbek tilida emas va inglizcha ko‘rsatiladi. Shuning uchun uning tugmalari nomi bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

1. Proxy Workbench’ni oching, **Internet** bo‘limiga o‘ting va **Connect** (Ulanish) tugmasini bosing. Bepul serverlarga bir marta **Got it, connect** (Tushundim, ulanish) tugmasi bilan ruxsat bering.
2. Yaponiya yoki boshqa mamlakat kerakmi? **Country** (Mamlakat) tugmasini (Android’da: **Mamlakatlar**) bosing, mamlakat nomini yoki `JP` deb yozing va tanlang ([Mamlakatni tanlang](choose-country.uz.md)).
3. Hozir qaysi mamlakatlar javob berayotganini ko‘rish uchun [serverlar sahifasini](https://proxyworkbench.com/servers.uz.html) tekshiring.
4. Agar sizga aynan VPN Gate’ning SoftEther, OpenVPN yoki L2TP/IPsec serverlari kerak bo‘lsa, ularni to‘g‘ridan-to‘g‘ri [vpngate.net](https://www.vpngate.net/) saytidan yuklab oling va shu protokollarni qo‘llab-quvvatlaydigan dasturda ishlating.

VPN Gate ko‘ngilli serverlari ham, bizning bepul ommaviy serverlarimiz ham qaysi saytlarni ochayotganingizni ko‘ra oladigan begonalar tomonidan yuritiladi. Ularni parollar yoki onlayn banking uchun hech qachon ishlatmang ([Bu xavfsizmi?](is-it-safe.uz.md)).

## Ishlamasa

- **`.ovpn` fayli rad etildi.** Proxy Workbench OpenVPN yoki SoftEther’ni qo‘llamaydi. O‘rnatilgan bepul serverlarimizdan foydalaning yoki VPN Gate fayllarini u tavsiya etgan dasturda oching.
- **Kerakli mamlakatda ishlaydigan server yo‘q.** **Search for more** (Yana qidirish; Android’da: **Qidirishni davom ettirish**) tugmasini bosing yoki hozir javob berayotgan yaqinroq mamlakatni tanlang.
- **Har kuni barqaror server kerak.** Bepul ommaviy serverlar paydo bo‘lib yo‘qolib turadi; [o‘z serveringiz](own-server.uz.md)ni ko‘rib chiqing.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
