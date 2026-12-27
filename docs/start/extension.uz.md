---
layout: guide
lang: uz
title: "Bitta tugmali brauzer kengaytmasi"
description: "Faqat shu brauzerni tekshirilgan bepul proksilar, o‘z proksingiz yoki mahalliy shlyuz orqali o‘tkazish uchun kengaytmani Chrome, Edge, Brave, Opera yoki Firefox’ga o‘rnating."
entrance: open
order: 12
---

# Bitta tugmali brauzer kengaytmasi

[English](extension.md)

Bu kengaytma hech narsa o‘rnatib bo‘lmaydigan kompyuter uchun. U faqat shu brauzer manzilini o‘zgartiradi va administrator huquqlarini talab qilmaydi.

**Kerakli tugma: Ulanish**

## Arxivni yuklab olish

- Chrome, Edge, Brave va Opera uchun: [proxy-workbench-extension-chrome.zip](https://proxyworkbench.com/assets/extension/proxy-workbench-extension-chrome.zip)
- Firefox 109 yoki undan yangisi uchun: [proxy-workbench-extension-firefox.zip](https://proxyworkbench.com/assets/extension/proxy-workbench-extension-firefox.zip)

Brauzer do‘konlarida kengaytma hali yo‘q, shu bois uni qo‘lda yuklaysiz. Python ham, boshqa dastur ham kerak emas. Yuklab olish boshlanmasa, xuddi shu fayllarni [GitHub’dan](https://github.com/DavidVoitenko/proxy-workbench/tree/main/docs/assets/extension) oling.

## Chrome, Edge, Brave va Opera’ga o‘rnatish

1. Arxivni o‘z joyida qoladigan papkaga, masalan hujjatlaringizga oching. Brauzer kengaytmani o‘sha yerdan o‘qiydi, shuning uchun papkani o‘chirmang va ko‘chirmang.
2. Kengaytmalar sahifasini oching: `chrome://extensions`, `edge://extensions`, `brave://extensions` yoki `opera://extensions`.
3. **Developer mode** (Dasturchi rejimi)ni yoqing.
4. **Load unpacked** (Arxivdan ochilganini yuklash)ni bosing va `manifest.json` joylashgan papkani tanlang.
5. Proxy Workbench’ni asboblar paneliga mahkamlang.

Yangi versiya o‘zi kelmaydi. Arxivni qayta yuklab oling, fayllarni o‘sha papkada almashtiring va kengaytma kartasidagi dumaloq strelkani bosing.

### Kompyuterdagi boshqa brauzerlar

| Brauzer | Nima kerak |
| --- | --- |
| Edge | Chrome arxivi, `edge://extensions` sahifasida dasturchi rejimi. |
| Opera | Chrome arxivi, `opera://extensions`. Kerakli saytlarga kirishni tekshiring. O‘rnatilgan VPN yoki proksi vositalari proksi boshqaruvini bloklashi mumkin. |
| Brave | Chrome arxivi, `brave://extensions`. Proksini qaysi kengaytma boshqarayotganini tekshiring. |
| Yandex Browser | Papka yuklash mavjud bo‘lsa, `browser://extensions` sahifasida Chrome arxivini sinab ko‘ring. |
| Vivaldi | Chrome arxivi, `vivaldi://extensions`. |
| Safari | Ikkala arxiv ham tushmaydi. Safari tarmoqni boshqarishning boshqa usuli va Apple imzosi bo‘lgan alohida yig‘mani talab qiladi. |

Chrome turidagi brauzerlar uchun Manifest V3 va proksini boshqarish ruxsati kerak. Parol bilan kirish uchun Chrome 108 yoki `webRequestAuthProvider` qo‘llab-quvvatlaydigan mos brauzer kerak. Brauzer va administrator himoyalari bunga to‘sqinlik qilsa, ularni o‘chirmang.

## Firefox’ga o‘rnatish

1. Arxivni papkaga oching.
2. `about:debugging#/runtime/this-firefox` sahifasini oching.
3. **Load Temporary Add-on** (Vaqtinchalik qo‘shimchani yuklash)ni bosing va o‘sha papkadan `manifest.json` faylini tanlang.

Firefox shu tarzda yuklangan qo‘shimchani faqat brauzerni yopguningizcha saqlaydi. Har safar ishga tushirganingizda `manifest.json`ni qayta yuklang. Kengaytma do‘konga chiqquncha shunday bo‘ladi.

## Qanday foydalanish

1. Kengaytma belgisini bosing va manbani tanlang:
   - **Tekshirilgan bepul**: bu loyiha uchun GitHub Actions har uch soatda tekshiradigan HTTP va SOCKS5 proksilar, ko‘zgu zaxiralari bilan.
   - **O‘z serverim**: manzil, port hamda ixtiyoriy login va parol. Loginli proksi uchun **Serverga kirishga ruxsat berish**ni bosing.
   - **Shlyuz**: shu kompyuterda ishlayotgan Proxy Workbench (dastlab `127.0.0.1:8899`).
2. Bepul proksilar uchun **Mamlakat**ni tanlang (dastlab **Eng tez**) va **Ulanish**ni bosing.
3. Birinchi bepul proksidan oldin kengaytma ogohlantirish ko‘rsatadi. Uni o‘qing va **Tushundim, ulanish**ni bosing.
4. Kengaytma nomzodlarni navbatma-navbat tekshiradi, har biri 6 soniya chegara bilan 12 tagacha manzil, va jarayonni ko‘rsatadi: **Server tekshirilmoqda: 3 / 12**.
5. Nishonda **ON** chiqqanda saytingizni oching. Tugatganingizda **Uzish**ni bosing.

## Proksi orqali qaysi saytlar o‘tadi

Dastlab **Barcha saytlar** tanlangan. Localhost, mahalliy manzillar va **Serverni chetlab o‘tish** ro‘yxatidagi yozuvlar to‘g‘ridan-to‘g‘ri o‘tadi. Domen qoidalari subdomenlarni ham qamrab oladi.

**Bitta sayt, ro‘yxat yoki varaqni tanlasangiz, qolgan trafik bu proksi himoyasisiz to‘g‘ridan-to‘g‘ri o‘tadi.** Rasmlar va videolar boshqa domenlardan kelishi mumkin. Ulanish tekshiruvi baribir proksidan foydalanadi. Chrome’da bunga `www.gstatic.com` ga barcha HTTPS so‘rovlar kiradi, chunki brauzer sahifa yo‘lini yashiradi.

1. Oddiy veb-sahifani ochib, kengaytma belgisini bosing. Ko‘rsatilgan domenni barcha varaqlarda yo‘naltirish uchun **Faqat shu sayt**ni tanlang. Chrome’da `activeTab` qalqib chiquvchi oynani ochganingizda kengaytmaga joriy sahifa manzilini o‘qish imkonini beradi.
2. Firefox’da **Faqat shu varaq** shu varaqdagi o‘tishlarni kuzatadi. Boshqa varaqlar va varaq ID’sisiz so‘rovlar to‘g‘ridan-to‘g‘ri o‘tadi.
3. Tanlovingizni tekshirib, **Ulanish**ni bosing va sahifani yangilang. Bekor qilish uchun ulanishdan oldin tanlovni yana bir marta bosing. **Uzish** brauzerning oldingi sozlamalarini qaytaradi. Tanlangan varaqni yopish ham proksini uzadi.
4. Saqlangan ro‘yxat uchun **Sozlamalar → Faqat ruxsat berilgan saytlar**ni oching. **Video**, **Sun’iy intellekt**, **Ijtimoiy tarmoqlar** yoki alohida xizmatlarni tanlang. O‘z domenlaringizni har qatorda bittadan qo‘shib, **Saqlash**ni bosing. O‘zgarishlar keyingi ulanishda kuchga kiradi. Oddiy holatga qaytish uchun **Barcha saytlar**ni tanlang va istisnolarni tekshiring.

## SwitchyOmega yoki ZeroOmega qoidalarini ko‘chirish

1. Eski kengaytmada "Import/Export -> Make backup" ni tanlang. Bu faylni maxfiy saqlang.
2. Proxy Workbench’da **Sozlamalar → Qoidalarni import qilish**ni tanlang va `.bak` faylini (schema 2 JSON) yoki UTF-8 yoxud Base64 AutoProxy ro‘yxatini tanlang. Chegaralar: 1 MiB, 256 ta profil va mavjud ro‘yxat bilan birga 4096 ta qoida.
3. Taklif qilingan rejim, proksi domenlari va istisnolarni tekshiring. O‘tkazib yuborilgan yozuvlarda qator raqamlari yoki `#2/3` kabi profil va qoida raqamlari ko‘rsatiladi. `*.example.org`, `||example.org^` kabi oddiy domenlar va `@@||example.org^` kabi istisnolar qo‘llab-quvvatlanadi. Turli profillardagi domenlarning hammasi tanlangan bitta proksidan foydalanadi. Yo‘llar, murakkab andozalar, serverlar, parollar, obunalar va skriptlar import qilinmaydi.
4. **Ro‘yxatga qo‘shish**ni bosing, maydonlarni tekshirib **Saqlash**ni bosing. Proksi domenlarini qo‘shish **Faqat ruxsat berilgan saytlar**ni tanlaydi. Mavjud yozuvlar o‘z joyida qoladi. Oldindan ko‘rishda **Bekor qilish** hammasini o‘zgarishsiz qoldiradi. Saqlagandan keyin o‘zgarishni bekor qilish uchun qo‘shilgan qatorlarni o‘chiring va eski rejimni tiklang.

## Omega’da Workbench proksisidan foydalanish

Avval Omega zaxira nusxasini oling. Kompyuter ilovasida ishlayotgan HTTP shlyuzingizning manzili va portini tekshiring. SwitchyOmega yoki ZeroOmega’da "Proxy" profilini yarating, HTTP, `127.0.0.1` va o‘sha portni kiriting, o‘zgarishlarni qo‘llang va profilni tanlang. Proksini faqat bitta kengaytma boshqarishi kerak.

ZeroOmega uchun "Gateway -> Developer tools -> ZeroOmega" bo‘limidan [shlyuz profilini yuklab olishingiz](../gateway/omega-profile.md#download-from-desktop) mumkin. Mavjud sozlamalarni saqlashni tanlang, o‘zgarishlarni tekshiring va yangi faylni "Import/Export -> Restore from file" orqali yuklang. Tiklash sozlamalarni almashtiradi. Orqaga qaytish uchun asl zaxira nusxasini tiklang va oldingi profilni tanlang.

## Chrome’da proksi parollari

**O‘z serverim** ostida HTTP ni tanlang hamda manzil, port, login va parolni kiriting. **Serverga kirishga ruxsat berish**ni bosing. Barcha saytlarga kirish brauzerga istalgan manzil uchun proksi kirish so‘rovlarini yuborish imkonini beradi. Kengaytma har bir so‘rovda faqat tanlangan proksi manzili va portiga bir marta javob beradi. Rad etilsa, ma’lumotlaringizni tekshiring. Chrome SOCKS5 uchun bu kirish usulini qo‘llab-quvvatlamaydi.

Brauzer profili bu ma’lumotlarni saqlaydi. Parolni kompyuter ilovasida qoldirish uchun parolsiz shaxsiy mahalliy portli **Shlyuz**dan foydalaning. Bu portni boshqa qurilmalarga yopiq holda saqlang.

## Saytlar nimani ko‘radi

Brauzerning vaqt mintaqasi va tillari uchun **Saytlar nimani ko‘radi**ni oching. Kengaytma ularni o‘zgartirmaydi. **IP va WebRTC ni tekshirish** `api64.ipify.org` ga murojaat qiladi. Xizmat kengaytma sahifasi so‘rovining IP manzilini ko‘radi. Sayt, ro‘yxat yoki varaq rejimida bu so‘rov to‘g‘ridan-to‘g‘ri ketishi mumkin, shuning uchun tanlangan sahifa boshqa manzilni ko‘rsatishi mumkin.

WebRTC tekshiruvi tashqi serversiz mahalliy manzillarni qidiradi. Brauzer `.local` nomini ko‘rsatishi yoki manzillarni yashirishi mumkin. Bo‘sh natija himoyani kafolatlamaydi. **Ulanish vaqtida WebRTC ni cheklash** barcha varaqlar uchun brauzer sozlamasini boshqaradi. Kengaytma cheklovini olib tashlash uchun belgini oling.

## Bilish kerak bo‘lgan narsalar

- **Faqat shu brauzer.** U butun kompyuterni o‘zgartirmaydi va tizim VPN’i emas. Boshqa dasturlar to‘g‘ridan-to‘g‘ri o‘tadi.
- **Begonalar serverlari.** Bepul proksilar begonalarga tegishli. Egasi qaysi saytlarni ochganingizni ko‘radi. Ular orqali parol kiritmang va bankingizni ochmang.
- **Faqat HTTPS.** Bepul proksi orqali faqat `https://` va `wss://` o‘tadi. Tanlangan saytlardagi oddiy `http://` sahifalar bloklanadi.
- **WebRTC.** Katakcha belgilanganda, brauzer ruxsat bersa, kengaytma `webRTCIPHandlingPolicy` ni `disable_non_proxied_udp` ga o‘rnatadi. Brauzer siyosati bu sozlamani bloklasa, WebRTC baribir haqiqiy manzilingizni ko‘rsatishi mumkin.
- **Mamlakat yorliqlari.** Oddiy `proxies.txt` faylida har bir qatorda mamlakat belgisi yo‘q. Metama’lumotlarda faqat har bir mamlakat bo‘yicha sonlar berilsa, kengaytma buni ochiq aytadi.
- **Mahalliy saqlash.** Sozlamalar va qoidalar brauzerda qoladi. Ro‘yxatlar va tekshiruvlar tashqi xizmatlardan foydalanadi.

## Ishlamasa

- **Developer mode’ni yoqib bo‘lmaydi.** Bu kompyuterni boshqaradigan odam buni taqiqlagan va kengaytmani u yerga yuklab bo‘lmaydi.
- **Ishlaydigan server topilmadi.** Kengaytma 12 tagacha manzilni sinab ko‘rib, proksini o‘chirdi. Boshqa mamlakatni sinang, **Ro‘yxatni yangilash**ni bosing yoki keyinroq urinib ko‘ring.
- **Serverlar ro‘yxatini GitHub yoki uning ko‘zgularidan yuklab bo‘lmadi.** Bu tarmoq GitHub va uning ko‘zgularini bloklaydi. **O‘z serverim** yoki **Shlyuz**dan foydalaning.
- **Proksi ishlatish paytida uzildi.** Bepul proksilar uchun kengaytma keyingi nomzodni sinaydi va nishonni yangilaydi (qidirishda `...`, ulanganda `ON`, xatoda `X`). O‘z proksingiz va mahalliy shlyuz hech qachon begona serverga o‘tmaydi.
- **Bankingiz yoki mahalliy sayt ochilmayapti.** Uning domenini **Serverni chetlab o‘tish**ga qo‘shing va **Saqlash**ni bosing.
- **Parolli o‘z proksingiz ishlamayapti.** Login va parolni tekshiring va **Serverga kirishga ruxsat berish**ni bosing.
- **Butun kompyuter uchun VPN kerak.** Kompyuterdagi Proxy Workbench ilovasidan foydalaning: [Bitta tugma bilan bloklangan saytlarni ochish](connect.uz.md).

## O‘zingiz yig‘ing

Arxivlar [extensions/browser](https://github.com/DavidVoitenko/proxy-workbench/tree/main/extensions/browser) papkasidan tayyorlanadi. O‘zingiz yig‘ishni istasangiz, manba kodini olib, Python 3.11 yoki undan yangisi bilan shu buyruqni bajaring. Arxivda yangi tugmalar bo‘lmasa, joriy manbalardan yig‘ing.

```sh
python3 packaging/build_extension.py --target all --out dist/extension --unpack
```

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
