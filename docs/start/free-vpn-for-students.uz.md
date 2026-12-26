---
layout: guide
lang: uz
title: "Talabalar uchun shaxsiy qurilmalarda bepul VPN"
description: "O‘z noutbuk yoki telefoningizda hisob va bank kartasisiz ochiq o‘quv resurslarini oching, kampus tarmog‘i qoidalarini buzmang."
entrance: open
order: 68
---

# Talabalar uchun shaxsiy qurilmalarda bepul VPN

[English](free-vpn-for-students.md)

Proxy Workbench bepul, ochiq kodli hamda hisob va bank kartasini so‘ramaydi, shuning uchun talabalar undan mahalliy qoidalar ruxsat bergan joylarda shaxsiy noutbuk va telefonlarida foydalanishi mumkin. Maktab yoki universitetga tegishli kompyuterlarda kampus qoidalariga amal qiling va filtrlarni chetlab o‘tish o‘rniga bloklangan o‘quv saytlarini IT xizmatiga tekshirish uchun yuboring.

Kompyuterdagi dastur hozircha o‘zbek tilida emas va inglizcha ko‘rsatiladi. Shuning uchun uning tugmalari nomi bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.uz.html">Proxy Workbench’ni yuklab olish</a></p>

## O‘qish uchun xavfsiz foydalanish

1. Avval maktab yoki universitet tarmog‘i qoidalarini tekshiring ([Ishda foydalanish](use-at-work.uz.md), [O‘qituvchilar va kutubxonachilar](teachers-and-libraries.uz.md)).
2. Jurnallar va ilmiy maqolalar uchun avval rasmiy kirishni sinab ko‘ring: kutubxona proksisi, [eduroam](https://eduroam.org/), [OpenAthens](https://www.openathens.net/) yoki [Unpaywall](https://unpaywall.org/) orqali qonuniy ochiq nusxalar.
3. O‘z shaxsiy qurilmangizda [yuklab olish sahifasidan](https://proxyworkbench.com/download.uz.html) Proxy Workbench’ni yuklab oling (yoki faqat brauzer kerak bo‘lsa [brauzer kengaytmasini](extension.uz.md) ishlating).
4. Agar universitet VPN’idan ham foydalansangiz, **Entire computer** (Butun kompyuter)ni o‘chiq qoldiring hamda kampus portallari va kutubxona domenlarini **Everything except** (Quyidagilardan tashqari hammasi) ro‘yxatiga kiriting ([Universitet VPN’i qo‘llanmasi](university-vpn.uz.md)).
5. Ochiq ma’lumot sahifalari uchun **Connect** (Ulanish) tugmasini bosing, imtihonlar, kampus portallari, pochta yoki bankka kirishdan oldin esa **Disconnect** (Uzish) tugmasini bosing.

Begonalarning bepul serverlari orqali hech qachon parol, imtihon loginlari yoki shaxsiy hujjatlarni kiritmang ([Bu qanchalik xavfsiz?](is-it-safe.uz.md)). Hisoblar va kundalik dars ishlari uchun [o‘z serveringiz](own-server.uz.md) barqarorroq va faqat sizga tegishli.

## Universitet VPN’i bilan birga ishlatsa bo‘ladimi?

Ha, faqat brauzer rejimida. **Entire computer** (Butun kompyuter)ni o‘chiq qoldiring, barcha universitet domenlarini **All ways and settings → Choose which sites go through the connection → Everything except** (Barcha usullar va sozlamalar → Ulanish orqali qaysi saytlar o‘tishini tanlash → Quyidagilardan tashqari hammasi) ro‘yxatiga qo‘shing, **Save** (Saqlash)ni bosing va **Always hide my address** (Manzilimni doim yashirish)ni o‘chiq qoldiring ([bosqichma-bosqich qo‘llanma](university-vpn.uz.md)).

## Universitet kompyuterida o‘quv sayti bloklangan bo‘lsa-chi?

Maktab yoki universitetga tegishli qurilmada filtrlarni chetlab o‘tmang. Aniq havola va fan nomini IT yordam xizmatiga yoki kutubxonachiga [Maktab yoki universitet tarmog‘ida sayt bloklangan](school-or-university-block.uz.md) sahifasidagi tayyor so‘rov shabloni bilan yuboring.

## Bepul serverlar orqali imtihon topshirish yoki kampus portaliga kirish xavfsizmi?

Yo‘q. Bepul serverlar begonalarga tegishli bo‘lib, ular sizning IP-manzilingiz va kirgan saytlaringiz nomini ko‘ra oladi. Tizimga kirishdan oldin doim ulanishni uzing yoki kampus domenlarini **Everything except** (Quyidagilardan tashqari hammasi) ro‘yxatiga qo‘shing.

## Ishlamasa

- **Kampus portali ulanishni rad etmoqda.** Universitetning barcha subdomenlarini **Everything except** (Quyidagilardan tashqari hammasi) ro‘yxatiga qo‘shing, saqlang va sahifani yangilang.
- **Boshqariladigan noutbuk o‘rnatishni yoki proksi sozlamalarini bloklaydi.** Qurilma qoidalarini chetlab o‘tish o‘rniga kampus IT xizmatiga murojaat qiling.
- **Kampus Wi-Fi tarmog‘i tizimga kirishni so‘raydi.** Avval brauzerda oddiy sahifani ochib tizimga kiring; ilova shundan keyin qidirishni davom ettiradi.
- **Tarmoq faqat ruxsat berilgan saytlarga ochiq.** Nima ishlashini [Faqat ruxsat berilgan saytlar ochiladi](allowed-sites-only.uz.md) sahifasida tekshiring.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
