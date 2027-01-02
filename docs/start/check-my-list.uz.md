---
layout: guide
lang: uz
title: "O‘z proksilar ro‘yxatimni tekshirish"
description: "Ro‘yxatingizni joylang va qaysi proksilar kerakli saytni ochishini ko‘ring."
entrance: proxies
order: 21
---

# O‘z proksilar ro‘yxatimni tekshirish

[English](check-my-list.md)

Sizda proksilar ro‘yxati bor va ulardan qaysi biri kerakli saytni ochishini bilmoqchisiz.

**Kerakli tugma: Topish**

## Nima qilish kerak

1. Proxy Workbench’ni oching va chap tomondan **Manbalar** bo‘limini tanlang. Ilova hali yo‘qmi? [Yuklab oling](https://proxyworkbench.com/download.uz.html) va [xavfsiz oching](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **Barcha ommaviy ro‘yxatlar**ni o‘chirib qo‘ying. Shunda ilova ochiq ro‘yxatlardan hech narsa qo‘shmaydi.
3. **Boshqa sozlamalar**ni oching. **O‘z ro‘yxatingizni qo‘shish** ostiga proksilaringizni har qatorda bittadan joylang. Ular `203.0.113.5:8080` yoki `socks5://203.0.113.5:1080` ko‘rinishida bo‘ladi. **↑ TXT-fayl tanlash** tugmasini ham bosishingiz mumkin.
4. Chap tomondan **Tekshirish** bo‘limini tanlang.
5. Tekshirishga ruxsatingiz bor sayt manzilini kiriting.
6. **Topish** tugmasini bosing. Pastdagi qator ishlayotgan proksilar sonini sanaydi.
7. Ularni olish uchun **Nusxalash** tugmasini bosing yoki har birining tezligini ko‘rish uchun chap tomondan **Proksilar** bo‘limini tanlang.

![Manbalar sahifasi: ochiq ro‘yxatlar guruhlarga bo‘lingan, har birining o‘z kaliti bor](../assets/screenshots/open/sources.webp)

## Saytlarni qalbakilashtiradigan proksilar

Ba’zi bepul proksilar yozganlaringizni o‘qish uchun haqiqiy sayt o‘rniga uning soxta nusxasini ko‘rsatadi. Ilova ularni o‘zi aniqlaydi: saytingizni ochgan har bir proksidan ikkita mashhur saytning sertifikatini so‘raydi. Soxta sertifikat ko‘rsatgan proksi “Saytlarni almashtiradi: soxta sertifikat ko‘rsatmoqda” sababi bilan **Xatolar** bo‘limiga tushadi. Uni parolsiz saytlar uchun ham ishlatmang.

## Ishlamasa

- **Proksilaringizda login va parol bor.** Bu ro‘yxat ularni qabul qilmaydi. Ular orqali ulanish uchun [O‘z proksim](own-proxy.uz.md)dan, ko‘plarini tekshirish uchun esa [Mening proksilarim](../proxies/personal.md)dan foydalaning.
- **Ilova 20 tada to‘xtadi.** **Tekshirish** sahifasida **Boshqa sozlamalar**ni oching va **Shuncha topilgach to‘xtash** maydoniga ro‘yxatingizdagi proksilar sonini yozing.
- **Hech narsa topilmadi.** Chap tomondan **Proksilar**ni tanlang, **Boshqa sozlamalar**ni oching va sabablarni ko‘rish uchun **Xatolar**ni tanlang. Qatorlarda protokol ko‘rsatilmagan bo‘lsa, **Manbalar** bo‘limida **Boshqa sozlamalar**ni ochib, **Protokolsiz manzillar uchun HTTP, SOCKS4 va SOCKS5 ni sinash** katakchasini belgilang.
- **Sizniki bo‘lmagan manzillar ham bor.** Ilova avval yig‘ganlarini eslab qoladi.
- **Hammasi o‘z vaqtida tekshirilmadi.** Bu tezkor tekshiruv uch daqiqadan keyin to‘xtaydi. Uzun ro‘yxat uchun **Tekshirish** sahifasidagi **Boshqa sozlamalar** ostidagi to‘liq shakldan foydalaning. [Qo‘llanma](../program/manual.en.md#check) buni tushuntiradi.
- **Chap tomondagi nomlar boshqacha.** **Kengaytirilgan** rejimi yoqilgan. Ushbu sahifa tasvirlagan oddiy ko‘rinishga qaytish uchun tepada uni bosing.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
