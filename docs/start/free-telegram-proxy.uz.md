---
layout: guide
lang: uz
title: "Telegram uchun ishlaydigan bepul proksi"
description: "Telegram’da tekshirilgan SOCKS5 yoki MTProto proksini oching, kompyuterda mahalliy ko‘prikdan foydalaning yoki VPN’ga ulaning."
entrance: open
order: 7.5
---

# Telegram uchun ishlaydigan bepul proksi

[English](free-telegram-proxy.md)

## Proksini Telegram’da ochish

1. “[Telegram uchun bepul proksilar](https://proxyworkbench.com/telegram-proxy.uz.html)” sahifasini ochib, ro‘yxat qachon tekshirilganini ko‘ring.
2. “**Telegram’da ochish**”ni bosing va ilovada “**Proksiga ulanish**”ni bosib tasdiqlang. Ilova ochilmasa, “**t.me orqali ochish**”ni sinab ko‘ring.
3. Zaxira proksilarni saqlash uchun uning o‘rniga “**Bittadan qo‘shish**”ni bosing. Har bosganingizda hozir ishlayotgan eng tez uchta proksidan biri ochiladi. Telegram’da tasdiqlab, keyingisini qo‘shish uchun sahifaga qayting. Bir vaqtda faqat bitta proksi ishlaydi.

Proksi egasi IP manzilingizni va qachon ulanganingizni ko‘radi. Telegram xabarlarni shifrlaydi, shuning uchun proksi egasi ularni o‘qiy olmaydi. Kirish kodini hech kimga bermang.

MTProto proksi biror kanalni reklama qilsa, o‘sha kanal chatlar ro‘yxatida ko‘rinadi. Tekshiruv dasturi buni hisobga kirmasdan oldin aniqlay olmaydi. Proksini almashtirishingiz yoki o‘chirishingiz mumkin.

## Xabarlar kelmay qolsa

Telegram’ning proksi sozlamalarida saqlab qo‘ygan zaxira proksini tanlang. Yoki sahifaga qaytib, “**Keyingisi**”ni bosing, yangi manzilni oching va yana tasdiqlang. Hech biri javob bermasa, sahifani yangilab, yangi ro‘yxat chiqqanini tekshiring yoki quyidagi mahalliy ko‘prikni sinab ko‘ring.

## Proksini o‘chirib qo‘yish yoki olib tashlash

Telefonda **Sozlamalar → Ma’lumotlar va xotira → Proksi sozlamalari** bo‘limini oching. Telegram Desktop’da **Sozlamalar → Kengaytirilgan → Ulanish turi** bo‘limiga kiring.

“**Proksidan foydalanish**”ni o‘chiring yoki “**Proksini o‘chirish**”ni tanlang. Saqlangan manzilni olib tashlash uchun uning menyusini ochib, “**O‘chirish**”ni tanlang. Boshqa ilovalarning sozlamalari o‘zgarmaydi.

## Ro‘yxatni qanday tekshiramiz?

GitHub’dagi tekshiruv dasturi har bir SOCKS5 yoki MTProto proksi orqali Telegram’ning dastlabki so‘rovini kamida 10 soniya oraliq bilan ikki marta yuboradi. Sahifada 20 tagacha manzil ko‘rsatiladi. Har bir manzil uchun ikki javobdan kechroq kelganining vaqti beriladi. Tarmog‘ingizda natija boshqacha bo‘lishi mumkin. Tekshiruv hisobga kirishdan oldin tugaydi. Qo‘ng‘iroqlar sinalmaydi va serverning haqiqiyligi tekshirilmaydi.

Ochiq ro‘yxatlar [monosans/proxy-list](https://github.com/monosans/proxy-list) ([MIT](https://github.com/monosans/proxy-list/blob/main/LICENSE)) va [0xRadikal/Free-Telegram-Proxy](https://github.com/0xRadikal/Free-Telegram-Proxy) ([MIT](https://github.com/0xRadikal/Free-Telegram-Proxy/blob/main/LICENSE)) loyihalaridan olinadi.

## Kompyuterda mahalliy ko‘prik (begona server kerak emas)

Kompyuterda boshqa odamlarning serverlaridan foydalanmay yozishmoqchi bo‘lsangiz, shu usul qulay.

1. Proxy Workbench’ni oching va **Internet** bo‘limini tanlang.
2. **Barcha usullar va sozlamalar → Bepul usullar: serversiz, Telegram → Telegram** bo‘limini oching.
3. **Telegram uchun yoqish**ni, keyin **Telegram’da ochish**ni bosing.
4. Telegram’da “**Proksiga ulanish**”ni (`127.0.0.1`) bosing. Yozishayotganingizda Proxy Workbench’ni yopmang.

Barcha qadamlar va keyin qanday o‘chirishni [Telegram’ni qayta ishlatish](telegram.uz.md) yo‘riqnomasidan bilib olasiz.

## SOCKS5 proksilarini topishning boshqa usullari

Bu ro‘yxatlar veb-sahifalarni ochish orqali tekshiriladi. Proksi Telegram’da ishlashini ilovaning o‘zida sinab ko‘rish kerak.

- **Yangilanib turadigan ro‘yxat.** [servers.uz.html](https://proxyworkbench.com/servers.uz.html#links-proxies) sahifasini ochib, `proxies/socks5.txt` faylini nusxalang. GitHub’dagi tekshiruvlar uni har 3 soatda yangilaydi. GitHub ochilmasa, “**oyna**” havolasidan foydalaning. Bitta manzilni Telegram’ning proksi sozlamalariga joylang.
- **Kompyuter ilovasida** **Tekshirish → Boshqa sozlamalar**ni tanlang. **Sizga nima kerak?** bo‘limida **Telegram: veb-sahifa**ni tanlab, **Topish** tugmasini bosing. Ishlayotgan manzillar ro‘yxatini olish uchun **Nusxalash** tugmasini bosing. Yoki **Shlyuz** (`127.0.0.1:8899`) xizmatini yoqib, **Telegram Desktop’da ochish** tugmasini bosing. [Bepul proksi topish](find-free-proxies.uz.md) va [Dasturim uchun bitta manzil](one-address.uz.md) yo‘riqnomalarini ko‘ring.
- **Android telefonda** **Workbench VPN** ilovasida **Yana → Bepul proksilar → Proksi topish** bo‘limini oching. **SOCKS5** bo‘yicha filtrlang, bitta manzilni nusxalang va Telegram’ning proksi sozlamalariga joylang.

## Telegram uchun bepul proksilar haqida nimalarni bilish kerak?

- **Ovozli va videoqo‘ng‘iroqlar.** **Telegram: veb-sahifa** faqat ochiq veb-sahifani tekshiradi, qo‘ng‘iroqlarni sinamaydi. Aksariyat bepul SOCKS5 proksilari va mahalliy shlyuz UDP trafigini o‘tkazmaydi. Qo‘ng‘iroqlar uchun bir bosishda ulaning va [**Butun kompyuter**](whole-computer.uz.md) rejimini yoqing. Android’da esa **Workbench VPN** ilovasida UDP’ni o‘tkazadigan serverdan foydalaning.
- **Qisqa muddat.** Bepul proksilar tezda ishlamay qoladi. Ishlatishdan oldin yana bir bor tekshiring.
- **Xavfsizlik.** Bepul proksilarni siz tanimaydigan odamlar boshqaradi. Proxy Workbench hech qachon Telegram’ga kirish kodi yoki parolingizni so‘ramaydi ([Telegram haqida ko‘p so‘raladigan savollar](https://telegram.org/faq)). Xabarlarni odatdagidek Telegram’ning o‘zi shifrlaydi.
- **O‘z proksilaringiz.** O‘zingizning SOCKS5 yoki MTProto ro‘yxatingiz bo‘lsa, [Shaxsiy SOCKS5 va MTProto sozlamalarini ko‘chirish](../gateway/telegram-profile.md) yo‘riqnomasini ko‘ring.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
