---
layout: guide
lang: uz
title: "Proxy Workbench’ni terminaldan boshqarish"
description: "Ilova oynasini ochmasdan ulaning, holat va saytlarni tekshiring hamda uzing."
entrance: expert
order: 35
---

# Proxy Workbench’ni terminaldan boshqarish

[English](terminal-control.md)

Ilova oynasini ochmasdan terminaldan ulanish, sayt ochilishini tekshirish va uzish yoki allaqachon ishlab turgan ulanishni boshqarish kerak.

Python paketi bilan buyruq nomi `proxy-workbench`. Windows o‘rnatuvchisi bilan esa `proxy-workbench-cli`.

1. Ulanish komponenti hali bo‘lmasa, uni bir marta o‘rnating: `proxy-workbench unblock install`. Agar yuklab olish bloklangan bo‘lsa, saqlangan Mihomo arxivi yoki `.pwopen` faylini `--file FILE` bilan bering.
2. Ixtiyoriy: o‘z kalitingiz yoki proksingizni `proxy-workbench unblock add` (qatorni joylab, Ctrl+D bosing) yoki `proxy-workbench unblock add --file FILE` bilan saqlang. Avtomatik rejim uchun bu qadamni o‘tkazib yuboring.
3. Ulaning va bu terminalni ochiq qoldiring:

   ```sh
   proxy-workbench unblock up --auto --system-proxy
   ```

   Ommaviy serverlarga so‘rovsiz ruxsat berish uchun `--agree` qo‘shing yoki faqat o‘z kalitlaringiz uchun `--own` ishlating. Faqat mahalliy `127.0.0.1:PORT` proksi (HTTP va SOCKS5) olish uchun `--system-proxy`siz ishga tushiring. Besh daqiqadan keyin o‘zi uzilishi uchun `--try-minutes 5` qo‘shing.
4. Ikkinchi terminalda holat va saytlarni tekshiring:

   ```sh
   proxy-workbench unblock status
   proxy-workbench unblock check example.com
   ```

   Sayt nomi ko‘rsatilmasa, `check` sun’iy intellekt xizmatlarini tekshiradi.
5. Birinchi terminalda `Ctrl+C` bosib uzing yoki boshqa terminaldan `proxy-workbench unblock down` buyrug‘ini bajaring.
6. Skriptlar uchun `up`, `status`, `check` yoki `down` buyruqlariga `--json` qo‘shing.

## Ishlamasa

- **Komponent yetishmayapti (`core_missing`).** Avval `proxy-workbench unblock install` buyrug‘ini bajaring yoki `up` ga `--archive FILE` qo‘shing.
- **Saqlangan kalitlar yo‘q.** `proxy-workbench unblock add` buyrug‘ini bajaring yoki `up` ga `--auto --agree` bering.
- **Boshqa terminal ulanishni ko‘rmayapti.** Ikkala buyruqqa ham bir xil `--data FOLDER` yo‘lini bering.
- **Xatodan keyin tarmoq sozlamalari o‘zgargan holda qoldi.** `proxy-workbench unblock recover` buyrug‘ini bajaring.
- **Qo‘shimcha parametrlar.** [Everything about the connection](../vpn/connection-control.md) va [A Linux server without a screen](../vpn/linux-server.md) sahifalariga qarang.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
