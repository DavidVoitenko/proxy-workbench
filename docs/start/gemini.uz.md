---
layout: guide
lang: uz
title: "Gemini VPN bilan ham ishlamayapti"
description: "Server manzili, brauzer cookie fayllari va Google hisobi mamlakatini bosqichma-bosqich tekshiring."
entrance: open
order: 28
---

# Gemini VPN bilan ham ishlamayapti

[English](gemini.md)

Google Gemini mamlakatingizda qo‘llab-quvvatlanmasligini yozadi yoki VPN ulangan bo‘lsa ham ochilishdan bosh tortadi.

## Bosqichma-bosqich nimalarni tekshirish kerak

Kompyuterdagi dastur hozircha o‘zbek tilida mavjud emas va inglizcha ko‘rsatiladi. Shuning uchun uning tugmalari nomi bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

1. Kompyuterda **All ways and settings** (Barcha usullar va sozlamalar), keyin **For AI services: ChatGPT, Claude, Gemini** (Sun’iy intellekt xizmatlari uchun: ChatGPT, Claude, Gemini) bo‘limini oching, Gemini’ni belgilang va **Find a way and connect** (Yo‘l topish va ulanish) tugmasini bosing ([ChatGPT va boshqa sun’iy intellekt xizmatlari](ai-services.uz.md)). Android’da **Yana** → **Sun’iy intellekt xizmatlari** bo‘limini oching va Gemini’ni tanlang.
2. [Ulanishni tekshirish sahifasida](https://proxyworkbench.com/vpn-check.uz.html) saytlar ko‘rayotgan mamlakatni tekshiring va uni Google’ning [Gemini qo‘llab-quvvatlanadigan mamlakatlar ro‘yxati](https://support.google.com/gemini/answer/13594961) bilan solishtiring.
3. Saqlangan cookie fayllarisiz sinash uchun `gemini.google.com` manzilini yangi maxfiy (inkognito) oynada oching.
4. Google hisobingiz mamlakati, yosh talabi va to‘lov profilini tekshiring. Google faqat IP manzilingizni emas, hisob bog‘langan mamlakatni hamda ish, maktab yoki Family Link qoidalarini ham tekshiradi. Doimiy ko‘chib o‘tgan bo‘lsangiz va ko‘rsatilgan mamlakat noto‘g‘ri bo‘lsa, [Google mamlakat bog‘lash shakli](https://policies.google.com/country-association-form)ni ko‘rib chiqing.
5. Gemini mobil ilovasidan foydalansangiz, uning qo‘llab-quvvatlanadigan mamlakatlar ro‘yxati veb-versiyadan farq qilishi va Google Play mamlakatingizga ham bog‘liq bo‘lishi mumkinligini yodda tuting.

Bepul ochiq serverlar ko‘pincha Google tomonidan bloklanadi yoki tekshiruv so‘raydi. Begona odamlar yuritadigan serverlar orqali Google parolingizni kiritmang ([Bu qanchalik xavfsiz?](is-it-safe.uz.md)); muntazam kirish uchun [o‘z serveringiz](own-server.uz.md) yoki [o‘z proksingiz](own-proxy.uz.md)dan foydalaning.

## Ishlamasa

- Server rad etildi. **Another server** (Boshqa server)ni sinab ko‘ring yoki **For AI services** (Sun’iy intellekt xizmatlari) bo‘limida boshqa mamlakatni tanlang.
- Ish, o‘quv yoki boshqariladigan hisob. Administrator joylashuvingiz yoki VPN’dan qat’i nazar Gemini’ni o‘chirib qo‘ygan bo‘lishi mumkin.
- Google sizdan odam ekaningizni tasdiqlashni so‘raydi. Tekshiruvni brauzerda o‘zingiz bajaring. Proxy Workbench uni hech qachon sizning o‘rningizga bajarmaydi.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
