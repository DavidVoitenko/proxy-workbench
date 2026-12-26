---
layout: guide
lang: uz
title: "Proxy Workbench’dan ishda foydalanish mumkinmi?"
description: "AGPL-3.0 va GPL-3.0 litsenziyalari tijorat va ichki foydalanishga ruxsat beradi. Litsenziya oddiy tilda nimani anglatishi va IT administratoringizdan nima so‘rash kerakligi."
entrance: open
order: 4.8
---

# Proxy Workbench’dan ishda foydalanish mumkinmi?

[English](use-at-work.md)

Ha. Proxy Workbench’ning ochiq kodli litsenziyalari kompaniyada, jumladan tijorat va ichki ishlar uchun bepul foydalanishga ruxsat beradi. Uni ish kompyuteriga o‘rnatishdan yoki kompaniya tarmog‘ida ishga tushirishdan oldin IT administratoringizdan so‘rang. Bu sahifa yuridik maslahat emas.

## AGPL-3.0 va GPL-3.0 oddiy tilda

- **Kompyuter dasturi, Python paketi va konteyner:** [AGPL-3.0-only](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE).
- **Android ilovasi:** [GPL-3.0](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE) (uning ichiga Mihomo dvigateli o‘rnatilgan).
- **Ichki va tijorat maqsadida foydalanish:** bepul ruxsat etiladi. Nusxalarni bitta tashkilot ichida ishlatish tarqatish hisoblanmaydi ([GNU GPL FAQ](https://www.gnu.org/licenses/gpl-faq.html#InternalDistribution)).
- **Kompaniya ichida qoladigan o‘zgartirishlar:** tashkilotingizdan tashqarida hech kim o‘zgartirilgan nusxani olmasa yoki undan tarmoq orqali foydalanmasa, ularni e’lon qilishingiz shart emas.
- **Tashqariga yoki tarmoq orqali ulashilgan o‘zgartirishlar:** o‘zgartirilgan nusxani boshqalarga bersangiz yoki AGPL-3.0 bo‘yicha tashqi foydalanuvchilarga o‘zgartirilgan versiyadan tarmoq orqali foydalanish imkonini bersangiz, ularga o‘zgartirilgan manba kodini xuddi shu litsenziya ostida berishingiz kerak ([AGPL-3.0](https://www.gnu.org/licenses/agpl-3.0.html)).
- **Hech qanday kafolat yo‘q.** Batafsil: [Litsenziyalar](../program/licences.md).

## Ish kompyuteri va kompaniya ma’lumotlari

Kompyuterdagi dastur hozircha o‘zbek tilida mavjud emas va inglizcha ko‘rsatiladi. Shuning uchun uning tugmalari nomi bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

1. **Avval IT administratoringizdan so‘rang.** Kompaniya qoidalari ko‘pincha ilova o‘rnatishni, proksi/DNS sozlamalarini o‘zgartirishni yoki korporativ brandmauerni chetlab o‘tishni taqiqlaydi.
2. **Ish ma’lumotlarini hech qachon begonalar serverlari orqali yubormang.** Bepul ommaviy server va proksilar notanish odamlarga tegishli bo‘lib, ular sayt nomlari va shifrlanmagan trafikni ko‘radi ([Bu qanchalik xavfsiz?](is-it-safe.uz.md)). Ish vazifalari uchun faqat kompaniya tasdiqlagan proksilardan yoki [o‘z serveringiz](own-server.uz.md)dan foydalaning.
3. **Xavfsizlik tekshiruvi uchun.** Har bir manzil xosti va mahalliy fayl [Texnik maxfiylik ma’lumotnomasi](../privacy-technical.md)da hujjatlashtirilgan. Avtomatik yangilanish tekshiruvlarini `PROXY_WORKBENCH_UPDATES=off` bilan o‘chirish mumkin.
4. **Litsenziyalarni ilova ichida o‘qing.** Kompyuterda **How it works → Licenses** (Qanday ishlaydi → Litsenziyalar) bo‘limini oching. Android’da **Yana → Yordam → Litsenziyalar**ni oching.

Mahalliy qoidalarni ham tekshiring: [Siz yashaydigan joyda VPN qonuniymi?](is-vpn-legal.uz.md).

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
