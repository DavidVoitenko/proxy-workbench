---
layout: guide
lang: uz
title: "Zoom va video uchrashuvlar"
description: "Qotib qoladigan yoki ulanmaydigan Zoom qo‘ng‘iroqlarini tuzating va video uchrashuvlarga mos server tanlang."
entrance: open
order: 32
---

# Zoom va video uchrashuvlar

[English](zoom.md)

Zoom uchrashuvlari tarmog‘ingizda qotib qoladi, ovozni uzadi yoki ulanmaydi.

## Nima qilish kerak

1. [Zoom’ning tarmoq qo‘llanmasi](https://support.zoom.com/hc/en/article?id=zm_kb&sysparm_article=KB0060548) real vaqtdagi audio va video uchun veb-proksilarni chetlab o‘tishni tavsiya qiladi, chunki proksilar kechikish qo‘shadi. Agar Zoom’ga IP manzilingizni ko‘rsatishga rozi bo‘lsangiz, uni [VPN orqali bitta dastur](one-program.uz.md) yordamida istisno qilishingiz mumkin.
2. Agar tarmog‘ingiz Zoom’ni bloklasa, Proxy Workbench’ni oching, **Internet**ni tanlang, **Ulanish**ni bosing va Zoom’ning UDP media oqimlari ([Zoom Support](https://support.zoom.com/hc/en/article?id=zm_kb&sysparm_article=KB0060548) bo‘yicha 3478, 3479 va 8801 dan 8810 gacha portlar) VPN orqali o‘tishi uchun **Butun kompyuter**ni yoqing ([VPN orqali nima o‘tishini tanlang](whole-computer.uz.md)).
3. **Mamlakat** bo‘limidan yaqinroq mamlakatni tanlang ([Mamlakatni tanlang](choose-country.uz.md)).
4. Uchrashuvdan oldin tezlik va barqarorlikni tekshirish uchun **Tezlik va tozalik** tugmasini bosing ([Tezlik va manzilni tekshirish](check-connection.uz.md)).
5. Mikrofon va kamerangizni tekshirish uchun qisqa sinov qo‘ng‘irog‘iga kiring.

## Android telefonda

1. [Workbench VPN](phone-android.uz.md)ni oching, **Nima uchun: hammasi**ga teging va **Qo‘ng‘iroqlar**ni tanlang.
2. **Ulanish**ni bosing, agar ovoz kechiksa **Yana** → **O‘yinlar va qo‘ng‘iroqlar** bo‘limida UDP kechikishini tekshiring.

Bepul ommaviy serverlar qo‘ng‘iroq o‘rtasida sekinlashishi yoki uzilishi mumkin. Ish qo‘ng‘iroqlari yoki uzoq uchrashuvlar uchun [o‘z serveringiz](own-server.uz.md) barqarorroq.

## Ishlamasa

- Ovoz yoki video uzilib-uzilib chiqadi. Yaqinroq mamlakatni tanlang yoki **Boshqa server**ni bosing, qo‘ng‘iroq paytida esa HD videoni o‘chiring.
- Zoom tarmoq xatosini ko‘rsatyapti. **Butun kompyuter** yoqilganiga ishonch hosil qiling. Ish yoki maktab tarmoqlarida qattiq firewall’lar UDP’ni butunlay bloklashi mumkin.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
