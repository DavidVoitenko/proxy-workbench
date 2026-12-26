---
layout: guide
lang: uz
title: "Dasturim uchun bitta manzil"
description: "Dasturingizga bitta manzil kiriting, uning ortidagi proksilarni ilova o‘zi almashtirib turadi."
entrance: proxies
order: 22
---

# Dasturim uchun bitta manzil

[English](one-address.md)

Bu o‘zining proksi sozlamalariga ega dasturlar uchun. Brauzerdagi saytlar uchun [bitta tugmani bosish](connect.uz.md) osonroq. Proxy Workbench sizga bitta manzil beradi. Uni bir marta kiriting: har bir yangi ulanish keyingi ishlayotgan proksi orqali o‘tadi, ishlamaydiganlari esa o‘tkazib yuboriladi.

Avval [bepul proksilarni toping](find-free-proxies.uz.md) yoki [o‘z ro‘yxatingizni tekshiring](check-my-list.uz.md): kamida bitta ishlaydigan proksi kerak.

Kompyuterdagi dastur hozircha o‘zbek tilida mavjud emas va inglizcha ko‘rsatiladi. Shuning uchun uning tugmalari nomi bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

**Kerakli tugma: Copy (Nusxalash)**

## Nima qilish kerak

1. Proxy Workbench’ni oching va chap tomondan **Gateway** (Shlyuz)ni tanlang. Ilova hali yo‘qmi? [Yuklab oling](https://proxyworkbench.com/download.uz.html) va [xavfsiz oching](../program/download-warnings.md#if-your-system-warns-about-a-download). Yuqorida **On** (Yoqilgan), ostida esa odatda `127.0.0.1:8899` kabi manzil ko‘rinadi.
2. **Off** (O‘chiq) deb turibdimi? Yonidagi kalitni yoqing.
3. Manzil yonidagi **Copy** (Nusxalash) tugmasini bosing.
4. Dasturingizning proksi sozlamalarini oching va **SOCKS5** yoki **HTTP** turini tanlang. Odatda ikkalasi ham ishlaydi.
5. Dasturingizda hamma narsa uchun bitta maydon bormi? 3-qadamda nusxalagan matningizni joylang: login va parol uning ichida tayyor turadi. Bir nechta maydon bo‘lsa, `127.0.0.1` manzilini va `8899` portini (yoki ilova ko‘rsatganini) kiriting hamda shu sahifadan login va parolni nusxalang. Ularsiz manzil ishlamaydi.
6. O‘sha dasturda IP-manzilingizni ko‘rsatadigan istalgan sahifani oching. U sizning haqiqiy manzilingiz bo‘lmasligi kerak.

![Dasturlaringiz uchun manzil ko‘rsatilgan sahifa](../assets/screenshots/open/gateway.webp)

Dasturingiz ishlab turganda Proxy Workbench ochiq tursin. Brauzerdagi sahifasini yopishingiz mumkin. Manzil faqat shu kompyuter uchun ochiq. Qayta ishga tushirgandan keyin ham parol o‘zgarmaydi, shuning uchun uni bir marta kiritasiz. Uni boshqa birov bilib qoldimi? Yonidagi **New password** (Yangi parol) tugmasini bosing, keyin dasturingizga yangisini kiriting.

**Bilish kerak.** Bepul proksilarni begona odamlar yuritadi. Bu manzilni kundalik brauzeringizga qo‘ymang va u orqali pochtangizga yoki bankingizga hech qachon kirmang.

## Ko‘proq imkoniyat kerak bo‘lsa

- **Xatolarda, har bir necha daqiqada yoki siz so‘raganda boshqa manzil.** Qarang: [Chiqish manzilini avtomatik almashtirish](../gateway/exit-rotation.md).
- **Bir muddat bir xil manzil.** Loginga seans nomini qo‘shing. Qarang: [qo‘llanma](../program/manual.en.md#gateway).
- **Har bir mamlakat yoki vazifa uchun alohida port.** Qarang: [Guruh portlari](../gateway/group-ports.md).
- **O‘z proksilaringiz va pullik proksilar ham.** Ularni [Mening proksilarim](../proxies/personal.md) bo‘limiga qo‘shing va [shu sozlamalarning o‘zida](../gateway/exit-rotation.md) yoqing.

## Ishlamasa

- **“Proxies in pool” (Puldagi proksilar) 0 ko‘rsatadi.** U **More settings** (Qo‘shimcha sozlamalar) ostida joylashgan. Hozir birorta ham proksi ishlamayapti: yana qidiring yoki qayta tekshiring.
- **Dastur umuman ulanmayapti.** Manzil, port, login va parolni ilovadagi qiymatlar bilan solishtiring hamda **Gateway** (Shlyuz) yoqilganini tekshiring. Boshqa turni, HTTP yoki SOCKS5 ni sinab ko‘ring.
- **Ba’zi saytlar ochiladi, boshqalari yo‘q.** Bir saytni ochgan proksini boshqa sayt bloklashi mumkin. Proksilarni kerakli saytda tekshirib ko‘ring.
- **Dasturingiz skript bo‘lsa.** [Bir nechta til uchun](../automation/clients-other-languages.md) tayyor misollarga qarang yoki [uni API’ga ulang](api-mcp-n8n.uz.md).
- **Chap tomondagi nomlar boshqacha.** **Advanced mode** (Kengaytirilgan rejim) yoqilgan. Ushbu sahifa tasvirlaydigan oddiy ko‘rinishga qaytish uchun yuqorida uni bosing.
- **Avvalgi holatga qaytmoqchisiz.** Dasturingiz sozlamalarida proksini o‘chiring.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)da yozing.
