---
layout: guide
lang: uz
title: "Mac’da Safari’ni Proxy Workbench orqali ishlatish"
description: "Brauzer kengaytmasisiz, macOS tizim proksi sozlamalari orqali Safari’ni Proxy Workbench’dan o‘tkazing."
entrance: open
order: 41
---

# Mac’da Safari’ni Proxy Workbench orqali ishlatish

[English](safari-mac.md)

Siz Mac’da Safari’dan foydalanasiz va uni Proxy Workbench orqali ishlatmoqchisiz, chunki kengaytmamiz Safari’da emas, Chrome va Firefox’da ishlaydi.

Kompyuterdagi dastur hozircha o‘zbek tilida emas va inglizcha ko‘rsatiladi. Shuning uchun uning tugmalari nomi bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

1. Mac’ingizda Proxy Workbench’ni oching, chap tomondan **Internet**ni tanlang va **Connect** (Ulanish) tugmasini bosing.
2. **You are connected** (Ulandingiz) yoki **On, without a server** (Yoqilgan, serversiz) yozuvini kuting. Odatiy **Browser and most programs** (Brauzer va ko‘pchilik dasturlar) rejimida Proxy Workbench faol tarmoqingizda macOS HTTP va HTTPS proksisini yoqadi, Safari esa undan o‘zi foydalanadi ([Apple proksi sozlamalari](https://support.apple.com/guide/mac-help/mchlp2591/mac)).
3. Agar macOS tarmoq proksi sozlamalarini o‘zgartirish uchun administrator parolini so‘rasa, tizim oynasida tasdiqlang.
4. Safari’ni oching va saytlar qaysi manzilni ko‘rayotganini tekshiring ([Tezlik va manzilni tekshirish](check-connection.uz.md)). Ilova **On, without a server** (Yoqilgan, serversiz) deb ko‘rsatsa, saytlar hali ham o‘z manzilingizni ko‘radi.
5. Tugatgach, ilovada yoki Mac menyu satrida soat yonidan **Disconnect** (Uzish) tugmasini bosing. Proxy Workbench avvalgi macOS proksi sozlamalarini qaytaradi.

Begonalarning bepul serverlari orqali parol kiritmang va bank sahifalarini ochmang ([Bu xavfsizmi?](is-it-safe.uz.md)).

## Ishlamasa

- **Safari proksini e’tiborsiz qoldiradi yoki eski mamlakatni ko‘rsatadi.** **System Settings → Apple Account → iCloud → Private Relay** bo‘limida [iCloud Private Relay](https://support.apple.com/en-us/102602)ni tekshiring va Proxy Workbench’dan foydalanganda uni vaqtincha to‘xtating yoki [**Entire computer** (Butun kompyuter)](whole-computer.uz.md)ni yoqing.
- **macOS nima qo‘llaganini tekshirmoqchisiz.** Safari’da **Safari → Settings → Advanced → Proxies → Change Settings** bo‘limini oching ([Apple](https://support.apple.com/guide/mac-help/mchlp2591/mac)).
- **Boshqa VPN allaqachon yoqilgan.** Uni uzing yoki [Keep another VPN on while browsing](../vpn/connection-control.md#keep-another-vpn-on-while-browsing) yo‘riqnomasiga amal qiling.
- **Xatodan keyin internet yo‘q.** Sozlamalarni qaytarishi uchun Proxy Workbench’ni qayta oching yoki [VPN’dan keyin internetni tuzatish](fix-internet.uz.md)ga qarang.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
