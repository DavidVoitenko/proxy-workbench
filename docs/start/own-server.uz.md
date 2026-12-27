---
layout: guide
lang: uz
title: "O‘z serveringizni sozlash"
description: "Kichik server ijaraga oling, ilova uni boshqa hech kim foydalanmaydigan VPN’ga aylantiradi."
entrance: expert
order: 31
---

# O‘z serveringizni sozlash

[English](own-server.md)

Tajribali foydalanuvchilar uchun. Boshqa mamlakatda kichik server ijaraga olasiz, ilova esa uni sozlaydi. Undan boshqa hech kim foydalanmaydi va butun tezlik faqat sizniki bo‘ladi.

> **Bu boshqa qo‘llanmalardan qiyinroq.** Siz ikkita buyruq kiritasiz va xosting kompaniyasiga, ya’ni serverlarni ijaraga beradigan kompaniyaga pul to‘laysiz. Hech qachon terminal ochmaganmisiz? Ochgan odamdan yoningizda o‘tirishini so‘rang.

Kompyuterdagi dastur hozircha o‘zbek tilida mavjud emas va inglizcha ko‘rsatiladi. Shuning uchun uning tugmalari nomi bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

**Kerakli tugma: Set up the server (Serverni sozlash)**

## Avval serverni ijaraga oling

1. Mac’da Terminal yoki Windows’da PowerShell’ni oching. `ssh-keygen -t ed25519` buyrug‘ini kiriting va savollar tugamaguncha Enter bosing. Bu parol o‘rniga serveringizni ochadigan fayl yaratadi. Agar ustidan yozish haqida so‘rasa, `n` deb yozing: sizda allaqachon bor.
2. `cat ~/.ssh/id_ed25519.pub` buyrug‘ini kiriting. `ssh-ed25519` bilan boshlanadigan bitta satr chiqadi. Uni nusxalang.
3. Xorijda **Debian** yoki **Ubuntu** o‘rnatilgan eng kichik serverni buyurtma qiling. Avval oylik narxga qarang va yillik emas, oylik to‘lang. Buyurtmada SSH kaliti so‘ralgan joyga shu satrni qo‘ying.

## Keyin ilova uni sozlasin

1. Proxy Workbench’ni oching va chap tomondan **Internet**ni tanlang. Ilova hali yo‘qmi? [Yuklab oling](https://proxyworkbench.com/download.uz.html) va [xavfsiz oching](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **All ways and settings** (Barcha usullar va sozlamalar), keyin **For experienced people** (Tajribali foydalanuvchilar uchun) va **Set up my own server** (O‘z serverimni sozlash) tugmasini bosing.
3. Yangi server manzilini **Server address** (Server manzili) maydoniga joylang. **SSH key file on this computer** (Shu kompyuterdagi SSH kalit fayli) maydoniga `~/.ssh/id_ed25519` deb yozing.
4. **Cover site** (Niqob sayti) maydoniga o‘zingizda ochiladigan yirik xorijiy saytni yozing. Begonalar serveringiz o‘rniga shu saytni ko‘radi.
5. **See what will change** (Nimalar o‘zgarishini ko‘rish) tugmasini bosing. Barmoq izini xosting saytidagi bilan solishtiring. Boshqachami? Shu yerda to‘xtang.
6. **Set up the server** (Serverni sozlash) tugmasini bosing va **Done** (Tayyor) yozuvini kuting.
7. **Connect** (Ulanish) tugmasini bosing.

<!-- screenshot: ../assets/screenshots/open/own-server-review.png | alt: Serverdagi o‘zgarishlar ro‘yxati va uning barmoq izi -->

**Bilish kerak.** Xosting kompaniyasi kim to‘layotganini biladi va manzil keyinchalik bloklanishi mumkin. `id_ed25519` fayli serveringizni ochadi: uni hech kimga yubormang.

## Ishlamasa

- **“Could not work with the server.” (Server bilan ishlab bo‘lmadi.)** Manzilni tekshiring. Ba’zi kompaniyalar `root` o‘rniga boshqa nom, masalan `ubuntu` ishlatadi: uni **User** (Foydalanuvchi) maydoniga yozing.
- **Sizga faqat parol berishdi.** Xosting saytida server konsolini oching va kiring. `LINE` o‘rniga o‘z satringizni qo‘yib, ushbu buyruqni bajaring: `umask 077; mkdir -p ~/.ssh; echo 'LINE' >> ~/.ssh/authorized_keys`
- **Xosting sayti barmoq izini ko‘rsatmaydi.** O‘sha konsolda `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` buyrug‘ini bajaring.
- **“This cover site is not suitable.” (Bu niqob sayti mos emas.)** Boshqa yirik saytni yozing.
- **Ishlab turib to‘xtab qoldi.** **Check the server** (Serverni tekshirish) tugmasini bosing. Agar u ishlayotgan bo‘lsa, manzili bloklangan bo‘lishi mumkin: xosting kompaniyasidan boshqasini so‘rang.
- **Endi kerak emas.** **Remove from the server** (Serverdan olib tashlash) tugmasini bosing. Keyin xosting saytida serverni o‘chiring, aks holda pul to‘lashda davom etasiz.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)da yozing.
