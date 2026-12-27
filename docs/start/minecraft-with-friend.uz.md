---
layout: guide
lang: uz
title: "Do‘st bilan Minecraft o‘ynash"
description: "Kompyuterni yoqilgan holda qoldiring. HOST o‘rniga tashqaridan ulanish mumkin bo‘lgan manzilni yozing. Oldindan ko‘rish port ochmaydi. CGNAT uchun vositachi kerak bo‘lishi mumkin."
entrance: open
order: 34.5
---

# Do‘st bilan Minecraft o‘ynash

[English](minecraft-with-friend.md)

Java · `--preset minecraft_java` → `10.66.0.1:25565` (TCP)

LAN · `--port 51234` → `10.66.0.1:51234`

Bedrock · `--preset minecraft_bedrock` → `10.66.0.1:19132` (UDP)

## 1. WireGuard · UDP 51820

Kompyuterni yoqilgan holda qoldiring. HOST o‘rniga tashqaridan ulanish mumkin bo‘lgan manzilni yozing. Oldindan ko‘rish port ochmaydi. CGNAT uchun vositachi kerak bo‘lishi mumkin.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset minecraft_java --endpoint HOST:51820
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

[Minecraft serveri VPN yoki proksini rad etmoqda](minecraft.uz.md) · [Safarda uy internetidan foydalanish](home-exit.uz.md)

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
