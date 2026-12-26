---
layout: guide
lang: uz
title: "Faqat ruxsat berilgan saytlar ochiladi"
description: "Tarmog‘ingiz faqat ayrim saytlarga ruxsat beradimi va yana nimalarni sinab ko‘rishingiz mumkinligini bilib oling."
entrance: both
order: 3
---

# Faqat ruxsat berilgan saytlar ochiladi

[English](allowed-sites-only.md)

Ba’zi tarmoqlarda faqat ruxsat berilgan saytlar ro‘yxatidagi saytlar ochiladi. Masalan, banklar, davlat saytlari va mamlakatingizdagi bir nechta yirik kompaniya saytlari. Qolgan saytlar ham, oddiy serverlar ham javob bermaydi. Bunday holat ko‘proq mobil tarmoqlarda uchraydi.

**Bunday tarmoqdan chiqish yo‘lini hech kim, ilova ham kafolatlay olmaydi.** Bu operator va hududga bog‘liq, vaziyat bir kun ichida o‘zgarishi mumkin.

Siz uchun bir nechta saytdan boshqasi yopiq bo‘lsa, hech kim tashqariga chiqa olmaydi.

**Kerakli tugma: Bu yerda faqat ruxsat berilgan saytlar ochilayotganini tekshiring**

## Android telefonda

[Workbench VPN](phone-android.uz.md) ilovamiz telefonning o‘z tarmog‘ini tekshiradi. Kompyuter kerak emas.

1. Wi-Fi va boshqa VPN’larni o‘chiring. Endi telefon mobil internetdan foydalanadi.
2. Ilovani ochib, **Yana**, keyin **Yopiq tarmoqlar** bo‘limini bosing.
3. **Hozir tekshirish** tugmasini bosing.
4. Javobni o‘qing. U bosh sahifada ham ko‘rinadi.
   - **“Oddiy tarmoq.”** **Bosh sahifa** va **Ulanish** tugmalarini bosing. Ulanish tugmasining o‘zi yetarli.
   - **“Bu yerda faqat ruxsat berilgan saytlar ochiladi.”** 5-bosqichga o‘ting.
   - **Aniq javob yo‘q.** Qo‘lda tekshiring: bankingiz ochilib, `wikipedia.org` va `github.com` ochilmasa, 5-bosqichga o‘ting.
5. Masalan, uydagi Wi-Fi kabi boshqa tarmoqqa ulanib, **Ulanish** tugmasini bosing.
6. Boshqa tarmoq yo‘qmi? Shu yerning o‘zida **Ulanish** tugmasini bosing. Ilova oldindan saqlangan serverlarni sinab ko‘radi.

**Oldindan tayyorlaning.** Shu sahifada zaxirada nechta server borligi va u qachon yangilangani ko‘rsatiladi. **Tayyorlash** tugmasi zaxirani darhol yig‘adi. Buni oddiy tarmoqda bajaring. Ilova zaxirani o‘zi ham yangilaydi: **Tushundim, ulanish** tugmasi orqali bepul serverlarga bir marta ruxsat bering va Wi-Fi’da ilovani vaqti-vaqti bilan oching. Bunday tarmoq uchun ro‘yxatlar bo‘lsa, ilova kuniga bir marta ishlayotgan 100 tagacha serverdan iborat zaxirani yangilaydi.

## Kompyuterda

Kompyuterdagi dastur hozircha o‘zbek tilida mavjud emas va inglizcha ko‘rsatiladi. Shuning uchun uning tugmalari nomi bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

1. Telefonda Wi-Fi va VPN’ni o‘chiring, keyin internet ulashish nuqtasini yoqing (iPhone’da **Shaxsiy ulanish nuqtasi**). Kompyuterni telefonga ulang. Endi u mobil internetdan foydalanadi.
2. Proxy Workbench’ni ochib, chap tomondan **Internet** bo‘limini tanlang. Ilova hali yo‘qmi? [Yuklab oling](https://proxyworkbench.com/download.uz.html) va [xavfsiz oching](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. **All ways and settings** (Barcha usullar va sozlamalar), keyin **Find out why a site does not open** (Sayt nega ochilmayotganini aniqlash) tugmasini bosing.
4. **Check whether only allowed sites open here** (Bu yerda faqat ruxsat berilgan saytlar ochilayotganini tekshiring) tugmasini bosib, javobni o‘qing.
   - **“This network has no allowed list.”** (“Bu tarmoqda ruxsat berilgan saytlar ro‘yxati yo‘q.”) [Bitta tugma](connect.uz.md) yetarli.
   - **“Only sites from an allowed list open on this network now.”** (“Bu tarmoqda hozir faqat ruxsat berilgan ro‘yxatdagi saytlar ochiladi.”) 5-bosqichga o‘ting.
   - **Aniq javob yo‘q.** Hozircha ilova uchta mamlakatdagi ruxsat berilgan saytlarni biladi. Boshqa joylarda qo‘lda tekshiring: bankingiz ochilib, `wikipedia.org` va `github.com` ochilmasa, 5-bosqichga o‘ting.
5. Masalan, uydagi Wi-Fi kabi boshqa tarmoqqa ulanib, **Connect** (Ulanish) tugmasini bosing. Uy internetida odatda bunday ro‘yxat bo‘lmaydi.
6. Boshqa tarmoq yo‘qmi? Shu yerning o‘zida **Connect** (Ulanish) tugmasini bosing. Ilova oldindan saqlangan serverlarni sinab ko‘radi.

<img src="../assets/screenshots/open/allowed-check.webp" alt="Ruxsat berilgan saytlar ro‘yxatini tekshirish javobi" width="440">

Yoningizda kompyuter bo‘lmasa va iPhone ishlatsangiz: telefonda bankingiz ochilib, `wikipedia.org` va `github.com` ochilmasa, tarmoqda shunday ro‘yxat bo‘lishi mumkin.

## Internet hali ochiq paytda tayyorlaning

Bunday tarmoqda endi hech narsa yuklab bo‘lmaydi, shuning uchun kompyuterdagi ilova serverlarni oldindan saqlaydi.

1. **Connect** (Ulanish) tugmasini bir marta bosing va **Got it, connect** (Tushundim, ulanish) orqali bepul serverlarga ruxsat bering.
2. Ilovani vaqti-vaqti bilan ishga tushiring. U kuniga bir marta ishlayotgan 200 tagacha serverdan iborat zaxirani yangilab, kompyuteringizda saqlaydi.
3. Zaxirani yaqinlaringizga ham bering: [ilovani internetsiz ulashing](without-internet.uz.md).

Tarmoq ochiq paytda u yopilgach qaysi serverlar ishlashini hech kim ayta olmaydi. Ba’zilari ishlaydi, ba’zan esa birortasi ham ishlamaydi.

## Oxirgi yo‘l: o‘z kirish serveringiz

Bitta serverni chet elda, ikkinchisini mamlakat ichida ijaraga olasiz. Bu pul turadi, ruxsat berilmaydigan har bir manzil uchun ham pul to‘laysiz. Mamlakat ichidagi serverni joylashtirgan kompaniya uni kim ijaraga olganini biladi va bu ma’lumotni rasmiylarga berishga majbur bo‘lishi mumkin. Qoidalar mamlakatga qarab farq qiladi. Avval o‘zingiznikini bilib oling. [Bu qanday ishlashini ko‘ring](own-entry-server.uz.md)

## Ishlamasa

- **Tekshiruv aniq javob bermadi.** Hozircha aksariyat mamlakatlarda bu odatiy holat. Yuqorida aytilganidek, qo‘lda tekshiring. Aks holda bir necha daqiqa kutib, qayta urinib ko‘ring. Cheklovlar paydo bo‘lib, yo‘qolib turadi.
- **Kecha ishlagan edi.** Ro‘yxat o‘zgaradi. Boshqa tarmoqni yana bir marta sinab ko‘ring.
- **Faqat qo‘ng‘iroq qilish yoki yozish kerak.** Oddiy telefon qo‘ng‘iroqlari va SMS uchun internet kerak emas.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
