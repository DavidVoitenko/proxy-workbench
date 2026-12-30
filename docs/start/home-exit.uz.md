---
layout: guide
lang: uz
title: "Safarda uy internetidan foydalanish"
description: "Kompyuterni yoqilgan holda qoldiring. HOST o‘rniga tashqaridan ulanish mumkin bo‘lgan manzilni yozing. Oldindan ko‘rish port ochmaydi. CGNAT uchun vositachi kerak bo‘lishi mumkin."
entrance: open
order: 34.3
---

# Safarda uy internetidan foydalanish

[English](home-exit.md)

IPv4 uy orqali o‘tadi. IPv6 bevosita chiqishi mumkin. Uyda yo‘naltirish, NAT va DNS ni sozlang.

`0.0.0.0/0` · DNS `10.66.0.1`

## 1. WireGuard · UDP 51820

Kompyuterni yoqilgan holda qoldiring. HOST o‘rniga tashqaridan ulanish mumkin bo‘lgan manzilni yozing. Oldindan ko‘rish port ochmaydi. CGNAT uchun vositachi kerak bo‘lishi mumkin.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset home_exit --endpoint HOST:51820
```

## 2. CODE → WireGuard

O‘sha kompyuterda ikki daqiqa ichida CODE o‘rniga tasdiqlash kodini kiriting. Ikkinchi buyruq kutayotganda bir martalik taklifni kiriting.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

Boshqa qurilmaga faqat mijoz profilini maxfiy yuboring. Keyingi profilni uyda qo‘llang. Ikkala tomonda WireGuard va xavfsizlik devorini sozlang. Bevosita aloqa VPN tashqarisida bo‘ladi.

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

Tunnelni o‘chiring. PEER_ID o‘rniga qurilma ID raqamini yozing. Ruxsat bekor qilinganda yoki muddati tugaganda uyda yangi profilni qo‘llang.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

[Butun uy uchun VPN: konsol, televizor, iPhone](home-gateway.uz.md) · [O‘z serveringizni sozlash](own-server.uz.md)

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
