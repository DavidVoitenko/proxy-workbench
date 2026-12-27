---
layout: guide
lang: id
title: "Server IKEv2 sendiri untuk perangkat Apple"
description: "Server IKEv2 sendiri untuk perangkat Apple · iPhone, iPad, Mac, Apple TV · strongSwan, Debian / Ubuntu, SSH, UDP 500/4500"
entrance: open
order: 14.95
---

# Server IKEv2 sendiri untuk perangkat Apple

[English](iphone-own-server.md)

iPhone · iPad · Mac · Apple TV

## 1. Debian / Ubuntu · systemd · SSH · UDP 500/4500

Cocokkan sidik jari dengan panel hosting. Ganti alamat, lokasi berkas kunci SSH, dan kunci publik server. Tinjau perubahan sebelum menyetujui pemasangan.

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

Pindai kode di jaringan Wi-Fi yang sama dan rahasiakan kode itu. Sambungkan lewat pengaturan VPN. Untuk koneksi manual saja, tambahkan `--no-always` saat membuat profil.

```sh
proxy-workbench unblock ikev2 profile iPhone --page
```

Jika server IKEv2 Anda memberikan file `.mobileconfig`, buka di **Safari** (peramban lain hanya menyimpan file), ketuk **Izinkan**, lalu dalam 8 menit buka **Pengaturan → Profil Diunduh → Instal** ([Apple](https://support.apple.com/102400)).

- Mac · `proxy-workbench unblock ikev2 add Mac --platform mac --output mac.mobileconfig` → System Settings → General → Device Management
- Apple TV · `proxy-workbench unblock ikev2 add TV --platform appletv --output tv.mobileconfig` → Apple Configurator / MDM

## 3. VPN · iPhone

```sh
proxy-workbench unblock ikev2 status
proxy-workbench unblock ikev2 devices
```

Untuk mencabut akses iPhone, putuskan VPN, hapus profil, lalu jalankan perintah terakhir.

```sh
proxy-workbench unblock ikev2 revoke iPhone
```

[VPN bawaan iPhone: apa yang bisa dan tidak bisa dilakukan](iphone-built-in-vpn.id.md) · [VPN di iPhone yang mengganti server sendiri](iphone-auto-switch.id.md)

Ada yang tidak berfungsi? Tanyakan kepada AI atau hubungi tim proyek lewat [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
