---
layout: guide
lang: id
title: "WireGuard di Linux dengan jendela"
description: "Hubungkan file .conf WireGuard atau AmneziaWG Anda di jendela Proxy Workbench pada Linux."
entrance: expert
order: 37
---

# WireGuard di Linux dengan jendela

[English](wireguard-linux-window.md)

Anda memiliki file WireGuard `.conf` di Linux dan ingin terhubung dari jendela Proxy Workbench daripada menjalankan `wg-quick` secara manual.

Proxy Workbench sudah mendukung dua cara memakai file `.conf` di Linux: menempelkannya di jendela **Internet** (mendukung WireGuard maupun AmneziaWG), atau mendaftarkan profil sementara di NetworkManager.

1. Buka Proxy Workbench di Linux lalu pilih **Internet** di sebelah kiri. Belum punya aplikasinya? [Unduh](https://proxyworkbench.com/download.id.html) dan [buka dengan aman](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Buka file `.conf` Anda di editor teks dan salin seluruh isinya (baik `[Interface]` maupun `[Peer]`). Jika Anda lebih suka membaca file sekali dari terminal, jalankan `proxy-workbench unblock add --file tunnel.conf` dan lewati langkah 3.
3. Tekan **I have my own proxy** (Saya punya proxy sendiri), tempel isinya ke kolom yang tersedia, lalu tekan **Check and connect** (Periksa dan hubungkan).
4. Tunggu hingga muncul **You are connected** (Terhubung). Agar aplikasi di luar peramban juga melewati WireGuard, buka **All ways and settings** (Semua cara dan setelan) lalu aktifkan **Entire computer** (Seluruh komputer) (lihat [Pilih apa yang melewati VPN](whole-computer.id.md)).
5. Tekan **Disconnect** (Putuskan) saat Anda ingin kembali ke internet normal.

## Mode asli NetworkManager (tanpa menempel kunci)

Jika Anda ingin NetworkManager di Linux menangani terowongan tanpa menempel kunci ke kotak teks, jalankan Desktop dengan `PROXY_WORKBENCH_HOST_VPN=1` (memerlukan NetworkManager, `nmcli`, `busctl` dengan JSON, dan PyGObject). Matikan akses LAN ke gerbang, buka **Gateway → Temporary WireGuard** (Gerbang → WireGuard sementara), masukkan jalur lengkap ke file `.conf` Anda (izin `0400` atau `0600`), lalu tekan **Review registration → Register profile** (Tinjau pendaftaran → Daftarkan profil) dan **Preview connect → Connect VPN** (Pratinjau koneksi → Hubungkan VPN). Persyaratan lengkap: [panduan profil WireGuard](../vpn/wireguard-profile.md) (dalam bahasa Rusia).

## Jika tidak berhasil

- **Teks tidak dikenali.** Pastikan Anda menyalin `[Interface]` (`PrivateKey`, `Address`) dan `[Peer]` (`PublicKey`, `Endpoint`) secara lengkap.
- **Entire computer disembunyikan di Linux.** Pasang `polkit` (`pkexec`) lalu mulai ulang Proxy Workbench.
- **Temporary WireGuard menolak file.** Jalankan `chmod 600 file.conf`, matikan akses gerbang LAN, dan hapus perintah `PreUp`/`PostUp` atau kolom AmneziaWG. Untuk AmneziaWG, gunakan langkah tab **Internet** di atas.
- **Perlu menjaga kerahasiaan kunci.** Jangan pernah mengirim file `.conf` atau kuncinya di obrolan maupun laporan publik.

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
