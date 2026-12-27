---
layout: guide
lang: uz
title: "ChatGPT va boshqa sun’iy intellekt xizmatlari ochilmayapti"
description: "Kerakli xizmatlarni tanlang. Ilova ular haqiqatan ham kiritadigan yo‘lni topib, ulanadi."
entrance: open
order: 6
---

# ChatGPT va boshqa sun’iy intellekt xizmatlari ochilmayapti

[English](ai-services.md)

Sun’iy intellekt xizmati o‘z sahifasini ko‘rsatib, baribir mamlakatingiz yoki manzilingizni rad etishi mumkin. Ilova har bir xizmatni o‘z qoidasi bo‘yicha tekshiradi, shuning uchun “mamlakatingizda mavjud emas” degan sahifa ochilgan deb sanalmaydi. U ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney va Mistralni biladi.

**Kerakli tugma: Find a way and connect (Yo‘l topish va ulanish)**

## Kompyuterda

Kompyuterdagi dastur hozircha o‘zbek tilida emas va inglizcha ko‘rsatiladi. Shu sababli uning tugmalari nomi bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

1. Proxy Workbench’ni oching va chap tomondan **Internet**ni tanlang. Ilova hali yo‘qmi? [Yuklab oling](https://proxyworkbench.com/download.uz.html) va [xavfsiz oching](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **All ways and settings** (Barcha usullar va sozlamalar), keyin **For AI services: ChatGPT, Claude, Gemini** (Sun’iy intellekt xizmatlari uchun: ChatGPT, Claude, Gemini)ni bosing.
3. Faqat kerakli xizmatlarni tanlang va **Check from here** (Shu yerdan tekshirish)ni bosing. Agar hammasi **works** (ishlaydi) desa, muammo tarmoqda emas.
4. **Find a way and connect** (Yo‘l topish va ulanish)ni bosing. Ilova avval o‘z serverlaringizni sinaydi va begonalarning serverlaridan foydalanishdan oldin so‘raydi.
5. **You are connected** (Ulandingiz) yoki **On, without a server** (Yoqilgan, serversiz) yozuvini kuting, xizmatni oching va odatdagidek kiring.

Ommaviy serverlarga rozi bo‘lganingizdan keyin ilova serverlar ro‘yxati yonidagi `opens.json` faylini ham o‘qiydi (ko‘pi bilan uch soatda bir marta, 24 soatdan eski bo‘lsa e’tiborga olinmaydi). ChatGPT, Claude, Gemini va Copilot ostida nechta mamlakat ularni ochishini ko‘rsatadi, masalan **Opens in 53 of 55 countries** (55 ta mamlakatdan 53 tasida ochiladi). Tanlangan mamlakat xizmatlaringizdan birini rad etsa, boshqa mamlakatlarni taklif qiladi va o‘tish tugmasini beradi. Qidiruv vaqtida barcha tanlangan xizmatlar ochilgan mamlakatlar birinchi, noma’lumlari keyin, rad etilganlari oxirida sinaladi. Har bir server ishlatilishidan oldin baribir tekshiriladi va siz tanlagan mamlakat doim birinchi turadi.

<img src="../assets/screenshots/open/ai-services.webp" alt="Sun’iy intellekt xizmatlari ro‘yxati va tekshiruv natijasi" width="440">

## Android telefonda

1. [Workbench VPN](phone-android.uz.md)da **Yana**, keyin **Sun’iy intellekt xizmatlari**ni bosing.
2. Kerakli xizmatlarni tanlang. Ilova ularning barchasiga kiritadigan serverni topib, ulanadi.

## Natijalar nimani anglatadi

- **Ishlaydi.** Xizmat bu manzilni kiritadi. Ilova hisobingizga kirmaydi, shuning uchun hisob cheklovlarini ko‘ra olmaydi.
- **Bu manzil mamlakatida mavjud emas.** Boshqa mamlakatdagi server kerak.
- **Bu manzilni rad etadi.** Mamlakat mos, ammo xizmat aynan shu manzilni bloklagan. Boshqa manzil ishlashi mumkin.
- **Xizmatning o‘zi ishlamayapti.** Biroz kuting va qayta urinib ko‘ring.
- **Aniq emas.** Xizmatni brauzerda ochib ko‘ring.

**Bilish kerak.** Boshqa mamlakat xizmat shartlarini o‘zgartirmaydi va xizmat hisobni cheklashi mumkin. OpenAI va Anthropic o‘z mamlakatlar ro‘yxatini e’lon qiladi: [ChatGPT](https://help.openai.com/en/articles/7947663-chatgpt-supported-countries), [Claude](https://www.anthropic.com/legal/supported-regions).

## Ishlamasa

- **“Bu saytlar ilovadagi hech bir yo‘l orqali ochilmadi.”** Kamroq xizmat tanlab qayta urinib ko‘ring. Xabarda rad etgan xizmatlar nomi ko‘rsatiladi.
- **Ilova “ishlaydi” deydi, brauzer esa inson ekaningizni so‘raydi.** Buni brauzerda o‘zingiz tasdiqlang. Ilova buni sizning o‘rningizga hech qachon qilmaydi.
- **Ishlab turib to‘xtab qoldi.** Xizmat manzilni bloklagan. **Find a way and connect** (Yo‘l topish va ulanish)ni yana bosing.
- **Tez-tez takrorlanadi.** Bu xizmatlar ko‘plab bepul manzillarni bloklaydi. [O‘z proksingiz](own-proxy.uz.md) barqarorroq va manzili o‘zgarmaydi.
- **Terminalni afzal ko‘rasiz.** Python paketi bilan `proxy-workbench unblock check` shu yerdan tekshiradi (yangi `opens.json` saqlangan bo‘lsa, mamlakatlar soni va takliflarni ham ko‘rsatadi), `proxy-workbench unblock up --auto --for chatgpt --system-proxy` esa yo‘l topib brauzerni ulaydi. Barcha xizmatlar uchun `ai` deb yozing. Windows o‘rnatuvchisida buyruq `proxy-workbench-cli` bo‘ladi.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
