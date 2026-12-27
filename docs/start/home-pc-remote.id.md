---
layout: guide
lang: id
title: "Akses komputer rumah dari jauh"
description: "Biarkan komputer menyala. Ganti HOST dengan alamat yang dapat dijangkau dari luar. Pratinjau tidak membuka port. CGNAT mungkin memerlukan relai."
entrance: open
order: 34.4
---

# Akses komputer rumah dari jauh

[English](home-pc-remote.md)

Moonlight · `--preset moonlight` → `10.66.0.1`

Steam Link · `--preset steam_link` → `10.66.0.1`

TCP · `--preset single --port 3389 --protocol tcp`

## 1. WireGuard · UDP 51820

Biarkan komputer menyala. Ganti HOST dengan alamat yang dapat dijangkau dari luar. Pratinjau tidak membuka port. CGNAT mungkin memerlukan relai.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset moonlight --endpoint HOST:51820
```

## 2. CODE → WireGuard

Di komputer yang sama, ganti CODE dengan kode konfirmasi dalam dua menit. Masukkan undangan sekali pakai saat perintah kedua menunggu masukan.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

Kirim hanya profil klien secara pribadi ke perangkat lain. Terapkan profil berikutnya di rumah. Atur WireGuard dan firewall di kedua sisi. Koneksi langsung melewati jalur di luar VPN.

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

Hentikan terowongan. Ganti PEER_ID dengan ID perangkat. Setelah akses dicabut atau berakhir, terapkan profil baru di rumah.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

[Internet rumah saat bepergian](home-exit.id.md) · [Main Minecraft bersama teman](minecraft-with-friend.id.md)

Ada yang tidak berfungsi? Tanyakan kepada AI atau hubungi tim proyek lewat [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
