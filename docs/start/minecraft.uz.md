---
layout: guide
lang: uz
title: "Minecraft serveri VPN yoki proksini rad etmoqda"
description: "Kompyuter yoki Android’da boshqa ilovalar VPN’da qolgan holda Minecraft’ni to‘g‘ridan-to‘g‘ri o‘tkazing."
entrance: open
order: 23
---

# Minecraft serveri VPN yoki proksini rad etmoqda

[English](minecraft.md)

VPN yoki proksi yoqiq bo‘lsa, Minecraft ko‘p o‘yinchili serveri ulanishingizni rad etadi.

Ko‘plab ko‘p o‘yinchili serverlar botlar va blokirovkani aylanib o‘tishning oldini olish uchun ma’lum VPN va proksi manzillarini bloklaydi. [Minecraft Help](https://help.minecraft.net/hc/en-us) ham ko‘p o‘yinchili rejim ishlamasa, VPN, proksi, firewall, NAT va portlarni tekshirishni tavsiya qiladi. Faqat o‘yin serveriga IP-manzilingizni ko‘rsatishga rozi bo‘lsangiz istisno qo‘shing. Xuddi shu Java faylidan foydalanadigan boshqa dasturlar ham VPN’dan tashqariga chiqishi mumkin.

## Kompyuterda

Kompyuterdagi dastur hozircha o‘zbek tilida mavjud emas va inglizcha ko‘rsatiladi. Shuning uchun tugmalar nomi bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

1. Proxy Workbench’ni oching va chap tomondan **Internet**ni tanlang. Ilova hali yo‘qmi? [Yuklab oling](https://proxyworkbench.com/download.uz.html) va [xavfsiz oching](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **All ways and settings** (Barcha usullar va sozlamalar), keyin **Choose which sites go through the connection** (Ulanish orqali qaysi saytlar o‘tishini tanlash)ni bosing.
3. Windows yoki Linux’da **Programs without the VPN** (VPN’siz dasturlar) bo‘limi ostida **Choose a program** (Dastur tanlash)ni bosing va Minecraft Launcher’ni hamda u ishga tushiradigan o‘yin yoki Java faylini qo‘shing ([VPN orqali bitta dastur](one-program.uz.md)ga qarang).
4. Mac’ingizda dastur tanlagich bo‘lmasa, **Everything except** (Quyidagilardan tashqari hammasi)ni tanlang va serverning domen nomini kiriting. Bu uning subdomenlariga ham tatbiq etiladi.
5. **Save** (Saqlash)ni bosing, Minecraft’ni qayta ishga tushiring va serverga yana qo‘shiling.

## Android telefonda

1. [Workbench VPN](phone-android.uz.md) ilovasini oching va **Yana**, keyin **VPN’dan foydalanadigan ilovalar**ni bosing.
2. Boshqa ilovalar VPN’da qolgan holda Minecraft to‘g‘ridan-to‘g‘ri ishlashi uchun uni o‘chirib qo‘ying.
3. Minecraft’ni yoping va qayta oching.

Kompyuterda **Always hide my address** (Manzilimni doim yashirish) yoqiq bo‘lsa, istisnolar ro‘yxati vaqtincha to‘xtaydi. Har bir serverning VPN va proksi haqidagi o‘z qoidalariga doim rioya qiling.

## Ishlamasa

- Server baribir rad etmoqda. Launcher ishlatadigan Java bajariluvchi faylini qo‘shganingizni tekshiring.
- Minecraft’ning o‘zi tarmog‘ingizda bloklangan. O‘yinni istisno qilmasdan, VPN’ni yoqiq qoldiring, **Entire computer** (Butun kompyuter)ni yoqing va **Another server** (Boshqa server) yoki [o‘z proksingizni](own-proxy.uz.md) sinab ko‘ring.
- Ko‘p o‘yinchili rejimdagi boshqa xatolar. O‘yin versiyangiz serverga mosligini tekshiring va [Minecraft Help](https://help.minecraft.net/hc/en-us) sahifasida hisob yoki firewall maslahatlariga qarang.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
