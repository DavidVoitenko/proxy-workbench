---
layout: guide
lang: uz
title: "Discord: ovoz va ekran ulashish"
description: "UDP bilan VPN orqali Discord ovoz xatolarini tuzating va VPN orqali faqat Discord’ni yo‘naltiring."
entrance: open
order: 33
---

# Discord: ovoz va ekran ulashish

[English](discord.md)

Discord chati ochilmayapti, ovoz RTC Connecting yoki No Route’da qotib qolyapti yoki ekran ulashish ishlamayapti.

[Discord Voice Connection Errors](https://support.discord.com/hc/articles/360028038312-Voice-Connection-Errors) sahifasida aytilishicha, Discord ovozi uchun UDP kerak va u faqat UDP’ni qo‘llab-quvvatlaydigan VPN’larda ishlaydi. Faqat brauzer uchun proksi Discord’ning ovoz trafigini o‘tkazmaydi.

## VPN orqali faqat Discord (Windows va Linux)

Kompyuterdagi dastur hozircha o‘zbek tilida mavjud emas va inglizcha ko‘rsatiladi. Shuning uchun uning tugmalari nomi bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

1. Proxy Workbench’ni oching va **Internet**ni tanlang. **All ways and settings** (Barcha usullar va sozlamalar), keyin **Choose which sites go through the connection** (Ulanish orqali qaysi saytlar o‘tishini tanlash)ni bosing.
2. Boshqa dasturlar haqiqiy manzilingizdan foydalanishiga rozi bo‘lsangizgina davom eting. **Programs** (Dasturlar) ostida **Only these programs through the VPN** (VPN orqali faqat shu dasturlar)ni tanlang, **Choose a program** (Dasturni tanlash)ni bosing va Discord’ni tanlang (yangilanishlar uni versiya papkasiga joylasa, o‘sha papka ichidagi Discord ijro faylini tanlang).
3. Ilova dastur bo‘yicha yo‘naltira olishi va UDP’ni o‘tkazishi uchun **Whole computer, every program (VPN)** (Butun kompyuter, barcha dasturlar (VPN))ni yoqing.
4. **Save** (Saqlash), keyin **Connect** (Ulanish) tugmasini bosing ([VPN orqali nima o‘tishini tanlash](whole-computer.uz.md)).

Mac’da dastur tanlagich bo‘lmasa, ovozli qo‘ng‘iroqlar uchun **Entire computer** (Butun kompyuter)ni yoqing yoki veb-chat uchun **Only sites from my list** (Faqat ro‘yxatimdagi saytlar)dan foydalaning.

## Android telefonda

1. [Workbench VPN](phone-android.uz.md) ilovasini oching, **Nima uchun: hammasi** tugmasini bosing va **Qo‘ng‘iroqlar**ni tanlang (yoki **Yana** → **O‘yinlar va qo‘ng‘iroqlar**ni oching).
2. **Ulanish** tugmasini bosing. Boshqa ilovalar manzilingizni ko‘rishiga rozi bo‘lsangiz, **Yana** → **VPN’dan foydalanadigan ilovalar** bo‘limida boshqa ilovalarni o‘chirib qo‘ying.
3. Ortga qayting va so‘ralsa **Qayta ulanish** tugmasini bosing. Agar Android VPN’siz ulanishlarni bloklasa, boshqa ilovalarda internet bo‘lmaydi.

Bepul serverlar ko‘pincha UDP’ni tashlab yuboradi yoki qo‘ng‘iroq paytida uzilib qoladi; uzoq ovozli suhbatlar va ekran ulashish uchun [o‘z serveringiz](own-server.uz.md) barqarorroq. Discord parolingizni bepul ochiq serverlarda kiritmang ([Bu qanchalik xavfsiz?](is-it-safe.uz.md)).

## Ishlamasa

- Ovoz RTC Connecting yoki No Route’da qotib qolgan. **Entire computer** (Butun kompyuter) yoqilganiga ishonch hosil qiling, keyin UDP’ni o‘tkazadigan serverni topish uchun **Another server** (Boshqa server)ni bosing.
- Yangilanishdan keyin Discord ishlamay qoldi. Yangilanish dastur faylini boshqa joyga ko‘chirishi mumkin. Eski qatorni o‘chiring va yangi Discord faylini qayta tanlang.
- Ovoz faqat brauzerda ishlayapti. [Discord Support](https://support.discord.com/hc/articles/360028038312-Voice-Connection-Errors) tavsiya qilganidek, Discord uchun mahalliy xavfsizlik devori yoki antivirus qoidalarini tekshiring.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
