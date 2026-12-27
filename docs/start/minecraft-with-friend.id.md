---
layout: guide
lang: id
title: "Main Minecraft bersama teman"
description: "Biarkan komputer menyala. Ganti HOST dengan alamat yang dapat dijangkau dari luar. Pratinjau tidak membuka port. CGNAT mungkin memerlukan relai."
entrance: open
order: 34.5
---

# Main Minecraft bersama teman

[English](minecraft-with-friend.md)

Java · `--preset minecraft_java` → `10.66.0.1:25565` (TCP)

LAN · `--port 51234` → `10.66.0.1:51234`

Bedrock · `--preset minecraft_bedrock` → `10.66.0.1:19132` (UDP)

## 1. WireGuard · UDP 51820

Biarkan komputer menyala. Ganti HOST dengan alamat yang dapat dijangkau dari luar. Pratinjau tidak membuka port. CGNAT mungkin memerlukan relai.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset minecraft_java --endpoint HOST:51820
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

[Server Minecraft menolak VPN atau proxy](minecraft.id.md) · [Internet rumah saat bepergian](home-exit.id.md)

Ada yang tidak berfungsi? Tanyakan kepada AI atau hubungi tim proyek lewat [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
