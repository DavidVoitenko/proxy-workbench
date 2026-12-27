---
layout: guide
lang: uz
title: "Uy kompyuteriga masofadan ulanish"
description: "Kompyuterni yoqilgan holda qoldiring. HOST o‘rniga tashqaridan ulanish mumkin bo‘lgan manzilni yozing. Oldindan ko‘rish port ochmaydi. CGNAT uchun vositachi kerak bo‘lishi mumkin."
entrance: open
order: 34.4
---

# Uy kompyuteriga masofadan ulanish

[English](home-pc-remote.md)

Moonlight · `--preset moonlight` → `10.66.0.1`

Steam Link · `--preset steam_link` → `10.66.0.1`

TCP · `--preset single --port 3389 --protocol tcp`

## 1. WireGuard · UDP 51820

Kompyuterni yoqilgan holda qoldiring. HOST o‘rniga tashqaridan ulanish mumkin bo‘lgan manzilni yozing. Oldindan ko‘rish port ochmaydi. CGNAT uchun vositachi kerak bo‘lishi mumkin.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset moonlight --endpoint HOST:51820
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

[Safarda uy internetidan foydalanish](home-exit.uz.md) · [Do‘st bilan Minecraft o‘ynash](minecraft-with-friend.uz.md)

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
