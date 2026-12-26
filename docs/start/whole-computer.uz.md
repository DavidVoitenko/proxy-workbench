---
layout: guide
lang: uz
title: "VPN orqali nima o‘tishini tanlang"
description: "Butun kompyuter yoki faqat brauzer, barcha saytlar yoki ularning faqat ba’zilari."
entrance: open
order: 8
---

# VPN orqali nima o‘tishini tanlang

[English](whole-computer.md)

Boshlanishida VPN brauzer va ko‘pchilik dasturlarga xizmat qiladi. Ayrim dasturlar uni e’tiborsiz qoldirib, avvalgidek internetga chiqadi. Bitta o‘zgartirgich hamma dasturni o‘zi bilan olib ketadi.

**Kerakli o‘zgartirgich: Entire computer (Butun kompyuter)**

## Butun kompyuter

Kompyuterdagi dastur hozircha o‘zbek tilida mavjud emas va inglizcha ko‘rsatiladi. Shuning uchun uning tugmalari nomi bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

1. Proxy Workbench’ni oching va chap tomondan **Internet**ni tanlang. Ilova hali yo‘qmi? [Yuklab oling](https://proxyworkbench.com/download.uz.html) va [xavfsiz oching](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **Connect** (Ulanish) tugmasini bosing va **You are connected** (Ulandingiz) yozuvini kuting.
3. **All ways and settings** (Barcha usullar va sozlamalar)ni bosing va **Entire computer** (Butun kompyuter)ni yoqing. **On, without a server** (Yoqilgan, serversiz) degan yozuv ko‘rinib, bunday o‘zgartirgich yo‘qmi? Hozir ilova serversiz ishlayapti. **Connect through a server** (Server orqali ulanish)ni bosing, keyin **Entire computer**ni yoqing. Har safar server orqali o‘tish uchun **All ways and settings → Choose which sites go through the connection** (Ulanish orqali qaysi saytlar o‘tishini tanlash)ni tanlang, **Always hide my address** (Manzilimni doim yashirish)ni belgilang, **Save** (Saqlash)ni bosing va qayta ulaning.
4. Tizim ruxsat so‘raydi. Mac yoki Linux’da parolingizni kiriting, Windows’da **Yes** (Ha)ni bosing. Bu oyna tizimga tegishli, ilova parolni ko‘rmaydi.
5. O‘zgartirgich ostida **All browsers and apps** (Barcha brauzerlar va ilovalar) yozuvini kuting.

![Entire computer o‘zgartirgichi va All browsers and apps yozuvi bilan All ways and settings sahifasi](../assets/screenshots/open/whole-computer.webp)

O‘zgartirgich yoqiq turganda ilova faqat server orqali o‘tadigan yo‘llardan foydalanadi. Uni o‘chirsangiz, VPN yana faqat brauzer va ko‘pchilik dasturlarga xizmat qiladi. Tizimga hech narsa o‘rnatilmaydi, shuning uchun ilovani qayta ishga tushirganingizdan keyin u yana ruxsat so‘raydi.

## Faqat ba’zi saytlar

1. **All ways and settings**ni, keyin **Choose which sites go through the connection**ni bosing.
2. Uchtadan birini tanlang:
   - **Everything** (Hammasi).
   - **Only sites from my list** (Faqat ro‘yxatimdagi saytlar). Qolganlarning hammasi VPN’sizdagidek to‘g‘ridan-to‘g‘ri ochiladi.
   - **Everything except** (Quyidagilardan tashqari hammasi). Bankingiz va VPN’ni rad etadigan boshqa saytlar uchun qulay.
3. Saytlarni har bir qatorga bittadan kiriting.
4. **Save** (Saqlash)ni bosing.

To‘g‘ridan-to‘g‘ri ochiladigan saytlar har doim o‘z manzilingizni ko‘radi.

## Faqat ba’zi dasturlar

Windows va Linux’da dasturlar ro‘yxati qanday ishlashini tanlashingiz mumkin:

1. **All ways and settings**ni, keyin **Choose which sites go through the connection**ni bosing.
2. **Programs** (Dasturlar) ostida ikkitadan birini tanlang:
   - **These programs without the VPN** (Bu dasturlar VPN’siz). Ular to‘g‘ridan-to‘g‘ri chiqadi, qolgan hamma narsa esa VPN’dan foydalanadi.
   - **Only these programs through the VPN** (Faqat bu dasturlar VPN orqali). Qolgan hamma narsa, jumladan uning DNS’i ham to‘g‘ridan-to‘g‘ri chiqadi.
3. **Choose a program** (Dastur tanlash) bilan dasturlarni qo‘shing. Agar dastur boshqasini, masalan o‘yin launcheri yoki yordamchi dasturni ishga tushirsa, o‘sha faylni ham qo‘shing.
4. **Only these programs through the VPN** uchun **Whole computer, every program (VPN)** (Butun kompyuter, barcha dasturlar (VPN))ni ham yoqing va **Save** (Saqlash)ni bosing. Tizim proksisi dasturlarni bir-biridan ajrata olmaydi.

**Only these programs through the VPN** yoqilganida va hech bir server javob bermasa, faqat ro‘yxatdagi dasturlar aloqani yo‘qotadi. **Stay offline if the connection drops** (Aloqa uzilsa, internetsiz qolish)ni belgilangan holda qoldiring: shunda VPN qayta ishga tushayotgan paytda ham ular to‘g‘ridan-to‘g‘ri chiqmaydi. Ilovaning mahalliy portiga qo‘lda yo‘naltirilgan brauzer ham bu rejimda VPN’dan foydalanadi. Ro‘yxat bo‘sh bo‘lsa, dastur qo‘shmaguningizcha **Connect** (Ulanish) tugmasi o‘chiq qoladi.

macOS’da tizim qaysi dastur ulanish ochganini ilovaga ishonchli xabar qilmaydi, shuning uchun bu tanlov u yerda yashirilgan. Buning o‘rniga yuqoridagi sayt ro‘yxatlaridan foydalaning.

Buyruqlar satrida `--device` va bir yoki bir nechta `--only-app` yo‘llarini uzating:

```sh
proxy-workbench unblock up --device --only-app /usr/lib/firefox/firefox
```

## Agar VPN uzilib qolsa

VPN uzilib qolganida saytlar haqiqiy manzilingizni ko‘rmasligi uchun **All ways and settings → Choose which sites go through the connection** bo‘limini oching, **Stay offline if the connection drops**ni belgilang va **Save** (Saqlash)ni bosing. Shunda brauzerdagi saytlar VPN qaytguncha kutadi. VPN’ni e’tiborsiz qoldiradigan dasturlar baribir uni chetlab o‘tadi: ular uchun **Entire computer**ni ham yoqing. Ilovadan chiqish yoki **Disconnect** (Uzish) tugmasini bosish bu himoyani tugatadi.

## Ishlamasa

- **Tizim oynasini yopib qo‘ydingiz.** O‘zgartirgichni yana yoqing va rozi bo‘ling.
- **Kompaniya yoki maktab kompyuteridan foydalanyapsiz.** U bunga ruxsat bermasligi mumkin. O‘zgartirgichni o‘chiq qoldiring: brauzer usiz ham ishlaydi.
- **Boshqa VPN yoqilgan.** Avval uni o‘chiring.
- **Linux’da o‘zgartirgich ko‘rinmayapti.** Ish stoliga `pkexec` kerak. `polkit` paketini (ayrim tizimlarda `pkexec`) o‘rnating va ilovani qayta ishga tushiring.
- **Sayt ochilishni rad etyapti.** Uni **Everything except** ro‘yxatiga qo‘shing.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
