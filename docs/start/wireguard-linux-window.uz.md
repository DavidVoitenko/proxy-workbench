---
layout: guide
lang: uz
title: "Linux’da oynali WireGuard"
description: "Linux’dagi Proxy Workbench oynasida WireGuard yoki AmneziaWG .conf faylini ulang."
entrance: expert
order: 37
---

# Linux’da oynali WireGuard

[English](wireguard-linux-window.md)

Sizda Linux’da WireGuard `.conf` fayli bor va `wg-quick`ni qo‘lda ishga tushirish o‘rniga Proxy Workbench oynasidan ulanmoqchisiz.

Proxy Workbench Linux’da `.conf` faylini ikki xil yo‘l bilan qo‘llaydi: **Internet** oynasiga joylash (WireGuard ham, AmneziaWG ham ishlaydi) yoki NetworkManager’da vaqtinchalik profilni ro‘yxatdan o‘tkazish.

Kompyuterdagi dastur hozircha o‘zbek tilida emas va inglizcha ko‘rsatiladi. Shuning uchun uning tugmalari nomi bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

1. Linux’da Proxy Workbench’ni oching va chap tomondan **Internet**ni tanlang. Ilova hali yo‘qmi? [Yuklab oling](https://proxyworkbench.com/download.uz.html) va [xavfsiz oching](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. `.conf` faylingizni matn muharririda ochib, barcha matnini nusxalang (`[Interface]` va `[Peer]` ikkalasini ham). Faylni terminaldan bir marta o‘qishni afzal ko‘rsangiz, `proxy-workbench unblock add --file tunnel.conf` buyrug‘ini bajaring va 3-qadamni o‘tkazib yuboring.
3. **I have my own proxy** (O‘z proksim bor) tugmasini bosing, nusxalangan matnni maydonga joylang va **Check and connect** (Tekshirish va ulanish)ni bosing.
4. **You are connected** (Ulandingiz) yozuvini kuting. Brauzerdan tashqari ilovalarni ham WireGuard orqali yuborish uchun **All ways and settings** (Barcha usullar va sozlamalar)ni ochib, **Entire computer** (Butun kompyuter)ni yoqing ([VPN orqali nima o‘tishini tanlang](whole-computer.uz.md)ga qarang).
5. Oddiy internetga qaytmoqchi bo‘lsangiz, **Disconnect** (Uzish) tugmasini bosing.

## NetworkManager rejimi (kalit joylamasdan)

Kalitni matn maydoniga joylamasdan tunnelni Linux NetworkManager boshqarishini istasangiz, Desktop’ni `PROXY_WORKBENCH_HOST_VPN=1` bilan ishga tushiring (NetworkManager, `nmcli`, JSON qo‘llovchi `busctl` va PyGObject kerak). Shlyuzga LAN kirishini o‘chiring, **Gateway → Temporary WireGuard** (Shlyuz → Vaqtinchalik WireGuard)ni oching, `.conf` faylingizning to‘liq yo‘lini kiriting (`0400` yoki `0600` ruxsatlari bilan), so‘ng **Review registration → Register profile** (Ro‘yxatdan o‘tishni tekshirish → Profilni ro‘yxatdan o‘tkazish) va **Preview connect → Connect VPN** (Ulanishni oldindan ko‘rish → VPN’ni ulash)ni bosing. To‘liq talablar: [WireGuard profile guide](../vpn/wireguard-profile.md) (rus tilida).

## Ishlamasa

- **Matn tanilmadi.** `[Interface]` (`PrivateKey`, `Address`) va `[Peer]` (`PublicKey`, `Endpoint`) bo‘limlarining ikkalasini ham to‘liq nusxalaganingizga ishonch hosil qiling.
- **Linux’da Entire computer (Butun kompyuter) yashiringan.** `polkit` (`pkexec`) o‘rnating va Proxy Workbench’ni qayta ishga tushiring.
- **Temporary WireGuard (Vaqtinchalik WireGuard) faylni rad etadi.** `chmod 600 file.conf` buyrug‘ini bajaring, LAN shlyuz kirishini o‘chiring va `PreUp`/`PostUp` buyruqlari yoki AmneziaWG maydonlarini olib tashlang. AmneziaWG uchun yuqoridagi **Internet** bo‘limi qadamlaridan foydalaning.
- **Kalitlarni maxfiy saqlash kerak.** `.conf` faylini yoki uning kalitlarini hech qachon chatlarda yoxud ochiq hisobotlarda yubormang.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
