---
layout: guide
lang: uz
title: "Linux uchun ro‘yxatdan o‘tishsiz bepul VPN"
description: "Linux’da Proxy Workbench’ni AppImage, bitta buyruq yoki CLI orqali ishlating: alohida dastur qoidalari va ekransiz server qo‘llab-quvvatlovi bilan."
entrance: open
order: 64
---

# Linux uchun ro‘yxatdan o‘tishsiz bepul VPN

[English](free-vpn-linux.md)

Proxy Workbench Linux kompyuterlari va serverlari uchun hisobsiz va reklamasiz bepul, ochiq kodli VPN (AGPL-3.0-only). Brauzerni, bitta dasturni yoki butun qurilmani yo‘naltirish uchun AppImage, bitta buyruqli o‘rnatgich yoki terminal CLI’dan foydalaning.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.uz.html">Proxy Workbench’ni yuklab olish</a></p>

## Linux’da qanday o‘rnatish va ulanish mumkin

1. [Yuklab olish sahifasidan](https://proxyworkbench.com/download.uz.html) Linux AppImage faylini yuklab oling va uni `sha256sum 'FILE'` buyrug‘i bilan tekshiring. Yoki bitta buyruq bilan o‘rnating: `curl -fsSL https://proxyworkbench.com/install.sh | sh` ([batafsil](connect.uz.md#one-command)).
2. Agar AppImage’dan to‘g‘ridan-to‘g‘ri foydalansangiz, `chmod u+x 'FILE'` buyrug‘ini ishga tushirib uni oching. Ilova brauzeringizda ochiladi.
3. Chap tomondan **Internet**ni tanlang va **Ulanish** tugmasini bosing.
4. Bepul serverlar haqidagi birinchi xabarni o‘qing va **Tushundim, ulash**ni yoki ularni o‘tkazib yuborish uchun **Faqat begona serverlarsiz**ni tanlang.
5. Terminal vositalari va tizim proksisiga e’tibor bermaydigan dasturlar uchun [**Butun kompyuter**](whole-computer.uz.md)ni yoqing va `polkit`/`pkexec` so‘rovini tasdiqlang.

Bepul serverlarni begonalar yuritadi: ular orqali parol kiritishdan, bank va ish kalitlarini ishlatishdan saqlaning ([Bu qanchalik xavfsiz?](is-it-safe.uz.md)). Agar oynali WireGuard dasturi qulayroq bo‘lsa, [Linux’da oynali WireGuard](wireguard-linux-window.uz.md) sahifasiga qarang.

## Ekransiz Linux serverda ishlaydimi?

Ha. Yadro 5.12 yoki undan yangisida `sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5` buyrug‘i butun serverni manzilingiz orqali yo‘naltiradi va SSH portini ochiq qoldiradi. To‘liq qadamlar va `systemd` sozlamasi: [Butun Linux’ni bitta manzil orqali yuborish](linux-whole-system.uz.md).

## Faqat bitta Linux dasturini VPN orqali yuborish mumkinmi?

Ha. Kompyuter dasturida **Qaysi saytlar ulanish orqali o‘tishini tanlash → Dasturlar** bo‘limida **Faqat bu dasturlar VPN orqali**ni tanlang va **Butun kompyuter**ni yoqing. Terminalda `--device --only-app /path/to/program` parametrini bering ([batafsil](whole-computer.uz.md#faqat-bazi-dasturlar)).

## Proxy Workbench’ni qanday qilib toza o‘chirish mumkin?

Tizim proksi sozlamalarini tiklab, ma’lumotlaringizni saqlagan holda ilovani olib tashlash uchun `curl -fsSL https://proxyworkbench.com/install.sh | sh -s -- --uninstall` buyrug‘ini ishga tushiring. Agar biror narsani qo‘lda tozalash kerak bo‘lsa, [Ilovani o‘chirish](remove-the-app.uz.md) sahifasiga qarang.

## Ishlamasa

- **“Butun kompyuter” o‘zgartirgichi yashiringan.** `polkit` (ayrim distributivlarda `pkexec`)ni o‘rnating va ilovani qayta ishga tushiring.
- **Boshqa VPN (WireGuard, Tailscale) yoqilgan.** `--device` uni almashtirishdan bosh tortadi; avval uni uzing yoki faqat brauzer rejimidan foydalaning.
- **AppImage ochilmayapti.** `chmod u+x 'FILE'` va tizimingiz FUSE’ni qo‘llab-quvvatlashini tekshiring yoki terminal CLI’ni sinab ko‘ring.
- **Bepul serverlar tez-tez uzilib qoladi.** Kundalik serverlar yoki ish kompyuterlari uchun [o‘z serveringiz](own-server.uz.md) barqarorroq.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
