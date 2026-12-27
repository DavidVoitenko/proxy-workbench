---
layout: guide
lang: uz
title: "Apple qurilmalari uchun shaxsiy IKEv2 serveri"
description: "Apple qurilmalari uchun shaxsiy IKEv2 serveri · iPhone, iPad, Mac, Apple TV · strongSwan, Debian / Ubuntu, SSH, UDP 500/4500"
entrance: open
order: 14.95
---

# Apple qurilmalari uchun shaxsiy IKEv2 serveri

[English](iphone-own-server.md)

iPhone · iPad · Mac · Apple TV

## 1. Debian / Ubuntu · systemd · SSH · UDP 500/4500

Kalit izini hosting panelidagi qiymat bilan solishtiring. Manzilni, SSH kalitiga yo‘lni va serverning ochiq kalitini almashtiring. O‘rnatishni tasdiqlashdan oldin rejani ko‘ring.

```sh
proxy-workbench unblock server host-key SERVER_IP
```

**1.** `preview`

```sh
proxy-workbench unblock ikev2 preview --host SERVER_IP --identity ~/.ssh/id_ed25519 --host-key "ssh-ed25519 AAAA..."
```

**2.** `install` · strongSwan

```sh
proxy-workbench unblock ikev2 install --host SERVER_IP --identity ~/.ssh/id_ed25519 --host-key "ssh-ed25519 AAAA..." --output iphone.mobileconfig
```

## 2. iPhone / iPad · QR

Kodni bir xil Wi-Fi tarmog‘ida skanerlang, boshqalarga ko‘rsatmang. VPN sozlamalaridan ulaning. Faqat qo‘lda ulanish uchun profil yaratishda `--no-always` qo‘shing.

```sh
proxy-workbench unblock ikev2 profile iPhone --page
```

Agar IKEv2 serveringiz `.mobileconfig` faylini bersa, uni **Safari**’da oching (boshqa brauzerlar faylni faqat saqlaydi), **Allow** tugmasini bosing va 8 daqiqa ichida **Settings → Profile Downloaded → Install** bo‘limini oching ([Apple](https://support.apple.com/102400)).

- Mac · `proxy-workbench unblock ikev2 add Mac --platform mac --output mac.mobileconfig` → System Settings → General → Device Management
- Apple TV · `proxy-workbench unblock ikev2 add TV --platform appletv --output tv.mobileconfig` → Apple Configurator / MDM

## 3. VPN · iPhone

```sh
proxy-workbench unblock ikev2 status
proxy-workbench unblock ikev2 devices
```

iPhone ruxsatini bekor qilish uchun VPN ulanishini uzing, profilni o‘chiring va oxirgi buyruqni bajaring.

```sh
proxy-workbench unblock ikev2 revoke iPhone
```

[iPhone’dagi o‘rnatilgan VPN: nimalarni qila oladi va nimalarni qila olmaydi](iphone-built-in-vpn.uz.md) · [iPhone’da serverni o‘zi almashtiradigan VPN](iphone-auto-switch.uz.md)

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
