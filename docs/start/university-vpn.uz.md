---
layout: guide
lang: uz
title: "Universitet VPN’i va Proxy Workbench birga"
description: "O‘quv saytlari uchun kampus VPN’ini yoqilgan holda qoldiring, boshqa saytlarni esa brauzerda Proxy Workbench orqali oching."
entrance: open
order: 38
---

# Universitet VPN’i va Proxy Workbench birga

[English](university-vpn.md)

Sizga kampus portallari va kutubxona jurnallari uchun universitet VPN’i kerak, shu bilan birga ikkita VPN bir-biriga xalaqit bermasdan boshqa saytlarni Proxy Workbench orqali ochishni xohlaysiz.

Kompyuterdagi dastur hozircha o‘zbek tilida emas va inglizcha ko‘rsatiladi. Shuning uchun uning tugmalari nomi bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

1. Avval universitetingizning tarmoq qoidalarini tekshiring ([Proxy Workbench’ni ishda ishlatish mumkinmi?](use-at-work.uz.md)). Universitet VPN’ini odatdagidek ulang.
2. Proxy Workbench’ni oching va **Internet → All ways and settings → Choose which sites go through the connection** (Internet → Barcha usullar va sozlamalar → Ulanish orqali qaysi saytlar o‘tishini tanlash) bo‘limiga o‘ting.
3. **Browser and most programs** (Brauzer va ko‘pchilik dasturlar)ni tanlang va **Entire computer** (Butun kompyuter)ni o‘chiq qoldiring. Shunda Proxy Workbench tizim proksisidan foydalanadi va universitet tunneliga tegmaydi.
4. **Everything except** (Quyidagilardan tashqari hammasi)ni tanlang, universitet domenlarini har bir qatorga bittadan kiriting (portal, pochta, kutubxona) va **Save** (Saqlash)ni bosing. Bu saytlar to‘g‘ridan-to‘g‘ri universitet VPN’i orqali o‘tadi.
5. **Internet** bo‘limiga qayting va **Connect** (Ulanish) tugmasini bosing. Agar **Entire computer** (Butun kompyuter)ni sinab ko‘rib to‘qnashuv chiqqan bo‘lsa, **Connect the browser only** (Faqat brauzerni ulash)ni bosing. Boshqa VPN haqida ogohlantirish chiqsa, ro‘yxatingizni tekshirish uchun **Name the work sites** (Ish saytlarini ko‘rsatish)ni bosing.

Sayt istisnolaridan foydalanayotganingizda **Always hide my address** (Manzilimni doim yashirish)ni o‘chiq qoldiring: u yoqilganida istisnolar inobatga olinmaydi.

Universitet hisoblarini, imtihonlarni yoki ichki resurslarni hech qachon begonalarning bepul serverlari orqali yubormang ([Bu xavfsizmi?](is-it-safe.uz.md)). Windows va Linux’da kompyuter dasturini **Programs without the VPN** (VPN’siz dasturlar) ostida ham istisno qilishingiz mumkin ([VPN orqali bitta dastur](one-program.uz.md)); macOS’da esa yuqoridagi saytlar ro‘yxatidan foydalaning.

## Ishlamasa

- **Kampus portali qayta kirishni so‘raydi yoki manzilni rad etadi.** Universitetning barcha subdomenlarini **Everything except** (Quyidagilardan tashqari hammasi) ro‘yxatiga qo‘shing, saqlang va sahifani yangilang.
- **Universitet VPN’i mahalliy proksi o‘zgarishini bloklaydi.** Kampus IT yordam xizmatiga murojaat qiling. Boshqariladigan tarmoq siyosatlarini chetlab o‘tishga urinmang.
- **To‘qnashuv hali ham bor.** [Keep another VPN on while browsing](../vpn/connection-control.md#keep-another-vpn-on-while-browsing) yo‘riqnomasiga amal qiling yoki [Ulandi, lekin hech narsa ochilmayapti](connected-but-nothing-opens.uz.md) sahifasini tekshiring.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
