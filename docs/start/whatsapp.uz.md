---
layout: guide
lang: uz
title: "WhatsApp xabarlari va qo‘ng‘iroqlari"
description: "WhatsApp qo‘ng‘iroqlarini UDP bilan VPN orqali tuzating yoki xabarlar uchun rasmiy WhatsApp Chat Proxy’ni ishga tushiring."
entrance: open
order: 30
---

# WhatsApp xabarlari va qo‘ng‘iroqlari

[English](whatsapp.md)

WhatsApp xabarlari ketmayapti yoki ovozli va video qo‘ng‘iroqlar qayta ulanishda qotib, uzilib qolyapti.

## Android telefonda qo‘ng‘iroqlar va xabarlar

1. [Workbench VPN](phone-android.uz.md)ni oching, **Nima uchun: hammasi**ga teging va ilova UDP’ni kichik hamda tekis kechikish bilan o‘tkazadigan serverlarni tanlashi uchun **Qo‘ng‘iroqlar**ni tanlang.
2. **Ulanish**ni bosing va u **Serversiz** emas, server orqali ulanganiga ishonch hosil qiling.
3. Agar qo‘ng‘iroqlar baribir uzilsa, **Yana** → **O‘yinlar va qo‘ng‘iroqlar**ni oching va UDP javob vaqtlarini solishtirish uchun **O‘yinlar uchun server topish**ni bosing.

## Kompyuterda qo‘ng‘iroqlar va xabarlar

Kompyuterdagi dastur hozircha o‘zbek tilida mavjud emas va inglizcha ko‘rsatiladi. Shuning uchun uning tugmalari nomi bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

1. Proxy Workbench’ni oching, **Internet**ni tanlang, **Connect** (Ulanish)ni bosing va **Entire computer** (Butun kompyuter)ni yoqing ([VPN orqali nima o‘tishini tanlang](whole-computer.uz.md)).
2. WhatsApp qo‘ng‘iroqlari uchun UDP va TCP 3478, 3480 va 3484 portlari kerak ([WhatsApp qo‘ng‘iroqlari FAQ](https://faq.whatsapp.com/1318057905455179)). Faqat brauzer uchun proksi qo‘ng‘iroqlarni o‘tkazmaydi.

## Telefonda VPN’siz xabarlar uchun proksi

1. Docker o‘rnatilgan Linux kompyuterda `proxy-workbench whatsapp-proxy` buyrug‘idan foydalaning. Rejani ko‘rib chiqing (`plan`), tasvirni tekshiring, keyin proksini ishga tushiring (`start`) va sozlash ko‘rsatmalarini oling (`guide`) ([WhatsApp proksi qo‘llanmasi](../gateway/whatsapp-proxy.md)).
2. Ishonchli tarmoqdan foydalaning. Ochiq portlarga kira oladigan har bir kishi proksidan foydalanishi mumkin. Telefonda WhatsApp Settings → Storage and data → Proxy bo‘limini oching va manzilni kiriting ([WhatsApp proksi FAQ](https://faq.whatsapp.com/520504143274092)).

WhatsApp’ning o‘rnatilgan chat proksisi ovozli va video qo‘ng‘iroqlarni emas, matn va medialarni o‘tkazadi. Xabarlar WhatsApp tomonidan oxiridan-oxirigacha shifrlangan holda qoladi.

## Ishlamasa

- Qo‘ng‘iroqlar qayta-qayta ulanmoqda. Ayrim bepul serverlar UDP’ni bloklaydi yoki tushirib yuboradi. **Another server** (Boshqa server)ni bosing yoki yaqinroq mamlakatni tanlang. Muntazam qo‘ng‘iroqlar uchun [o‘z serveringiz](own-server.uz.md) barqarorroq.
- WhatsApp Web ishlaydi, kompyuter ilovasi ishlamaydi. **Entire computer** (Butun kompyuter) yoqilganiga ishonch hosil qiling.
- Docker proksisini to‘xtatganingizdan keyin xabarlar kelmay qoldi. WhatsApp’da proksi sozlamasini o‘chiring.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
