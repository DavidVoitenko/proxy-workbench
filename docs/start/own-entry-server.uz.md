---
layout: guide
lang: uz
title: "Faqat ruxsat berilgan saytlar ochiladigan tarmoq uchun o‘z kirish serveringiz"
description: "Ko‘proq to‘lashdan oldin manzilni tekshiring, keyin ikkita serverni bitta chiqish yo‘liga ulang."
entrance: expert
order: 32
---

# Faqat ruxsat berilgan saytlar ochiladigan tarmoq uchun o‘z kirish serveringiz

[English](own-entry-server.md)

Avval [Faqat ruxsat berilgan saytlar ochiladi](allowed-sites-only.uz.md) sahifasini o‘qing: u yerda buning narxi, sizni kim bilishi va nima uchun hech kim natijani va’da qila olmasligi yozilgan.

Hozircha ilova faqat bitta mamlakatning ruxsat berilgan saytlarini biladi, bu usul uchun esa ular kerak. Boshqa joylarda birinchi tekshiruv aniq javob bermaydi.

Sizga [xorijdagi o‘z serveringiz](own-server.uz.md) va mamlakat ichidagi ikkinchi server, ya’ni kirish serveri uchun pul kerak bo‘ladi. Ilova davom etishdan oldin tarmoq uning manzilini o‘tkazishini tekshiradi.

**Kerakli tugma: Bu kompyuterdan tekshirish**

## Nima qilish kerak

Proxy Workbench’ni oching va chap tomondan **Internet**ni tanlang. Ilova hali yo‘qmi? [Yuklab oling](https://proxyworkbench.com/download.uz.html) va [xavfsiz oching](../program/download-warnings.md#if-your-system-warns-about-a-download). **Barcha usullar va sozlamalar → Sayt nima uchun ochilmayotganini aniqlash**, keyin **Bu yerda faqat ayrim saytlar ochiladi** tugmasini bosing. Ilova sizni yetti bosqichdan olib o‘tadi.

1. **Tarmoqni tekshirish.** Har qanday VPN’ni o‘chiring va kompyuterni [telefoningizning ulanish nuqtasiga](allowed-sites-only.uz.md#kompyuterda) ulang. **Bu kompyuterdan tekshirish** tugmasini bosing.
2. **Xorijdagi server.** Xorijdagi serveringizni tanlang va **Davom etish** tugmasini bosing.
3. **Server kimning nomida.** Ogohlantirishni o‘qing. Faqat bunga rozi bo‘lsangiz davom eting: **Provayder kimligimni bilishini tushunaman** katakchasini belgilang va **Davom etish** tugmasini bosing.
4. **Mamlakat ichida server ijaraga olish.** Soatbay to‘lanadigan eng arzon serverni buyurtma qiling. Ilova `ssh-ed25519` bilan boshlanadigan satrni ko‘rsatadi: uni buyurtmada SSH kaliti so‘ralgan joyga qo‘ying. Yangi server manzilini yozing va **Davom etish** tugmasini bosing.
5. **Uning manzilini tekshirish.** Yana telefonning ulanish nuqtasi orqali **Bu kompyuterdan tekshirish** tugmasini bosing. Shu tekshiruv hal qiladi.
   - **Manzil ochiladi.** 6-bosqichga o‘ting.
   - **Ochilmaydi.** Avval yangi manzil buyurtma qiling, eski serverni esa shundan keyin o‘chiring. Aks holda o‘sha eski manzil qaytib berilishi mumkin. Yangi manzilni yozing va **Boshqa manzil olish** tugmasini bosing.
6. **Serverni sozlash.** Kompyuterni odatiy internetga ulang va **Sozlashni boshlash** tugmasini bosing. Barmoq izini xosting saytidagi bilan solishtiring. Bir xilmi? **Ular bir xil** tugmasini bosing, o‘zgarishlar ro‘yxatini o‘qing va **Serverni sozlash** tugmasini bosing.
7. **Ikkala serverni birga tekshirish.** Yana ulanish nuqtasiga qayting va **Bu kompyuterdan tekshirish** tugmasini bosing. **Hammasi ishlaydi.** degan yozuv chiqqanda **Ulanish** tugmasini bosing.

<!-- screenshot: ../assets/screenshots/open/entry-check.png | alt: Ilova tarmoq kirish serverining manzilini o‘tkazish yoki o‘tkazmasligini ko‘rsatadi -->

**Bilish kerak.** Qancha pul yo‘qotishga tayyor ekaningizni oldindan hal qiling. Ilova to‘lagan summalaringizni qo‘shib boradi, shuning uchun qancha sarflaganingizni ko‘rib turasiz.

## Ishlamasa

- **Ketma-ket uchta manzil o‘tmadi.** **Boshqa provayder** tugmasini bosing yoki shu yerda to‘xtang. Bir joyda qayta-qayta urinish kamdan-kam yordam beradi.
- **Bu kompyuterdan tekshirib bo‘lmaydi.** **O‘sha yerda bo‘lgan odamdan so‘rash** tugmasi havola yaratadi. U odam havolani o‘zidagi ilovada ochadi va sizga javobni yuboradi.
- **Ishlab turib to‘xtab qoldi.** Xuddi shu bo‘limni oching va yana tekshiring. Ilova ikkala serverdan qaysi biri javob bermayotganini aytadi.
- **To‘xtatishga qaror qildingiz.** Xosting saytlarida ikkala serverni ham o‘chiring, aks holda pul yechilishda davom etadi.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)da yozing.
