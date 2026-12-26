---
layout: guide
lang: id
title: "Hubungkan server Anda sendiri"
description: "Tempel tautan server Anda sendiri, seperti VLESS, Shadowsocks, Trojan, dan lainnya, lalu hubungkan."
entrance: expert
order: 30
---

# Hubungkan server Anda sendiri

[English](i-have-a-key.md)

Anda tidak memerlukan ini untuk mulai: [satu tombol](connect.id.md) mencari server gratis sendiri. Sudah membeli VPN? Gunakan aplikasi VPN tersebut. Halaman ini untuk orang yang mengelola server sendiri.

Server memberi Anda tautan yang diawali dengan `vless://`, `vmess://`, `ss://`, `trojan://`, `hysteria2://`, `tuic://`, `anytls://`, atau `wireguard://`. Tautan yang diawali `https://` bisa memuat beberapa server sekaligus. Belum punya server? [Aplikasi bisa menyiapkannya](own-server.id.md).

**Tombol yang Anda perlukan: Check and connect (Periksa dan hubungkan)**

## Yang perlu dilakukan

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis di sini dalam bahasa Inggris, dengan artinya dalam tanda kurung.

1. Salin seluruh baris, dari huruf pertama sampai terakhir.
2. Buka Proxy Workbench, lalu pilih **Internet** di sebelah kiri. Belum punya aplikasinya? [Unduh](https://proxyworkbench.com/download.id.html) dan [buka dengan aman](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. Tekan **I have my own proxy** (Saya punya proxy sendiri), lalu tempel barisnya. Kolom ini juga menerima tautan server, dan aplikasi menunjukkan apa yang dikenali.
4. Tekan **Check and connect** (Periksa dan hubungkan).
5. Saat melihat **You are connected** (Terhubung), buka situs yang sebelumnya tidak bisa dibuka.

<img src="../assets/screenshots/open/own-server-added.webp" alt="Kolom berisi tautan yang ditempel dan tombol Check and connect" width="440">

**Yang perlu diketahui.** Perusahaan hosting server Anda melihat ke mana lalu lintasnya pergi. Tautan itu membuka akses ke server Anda: simpan untuk diri sendiri.

## Beberapa server

- Tempel sebanyak yang Anda mau. Aplikasi memilih yang tercepat dan beralih saat salah satunya gagal.
- Server Anda sendiri selalu didahulukan dibanding server gratis.
- Tautan `https://` juga menampilkan sisa kuota dan tanggal berakhirnya, jika server mengirim info tersebut.
- Ingin memindahkannya ke ponsel? Lihat [Android](phone-android.id.md) dan [iPhone](phone-iphone.id.md).

## Jika tidak berhasil

- **Aplikasi tidak mengenali barisnya.** Ada bagian yang terpotong. Salin lagi.
- **Berupa file atau gambar kode kotak.** Di ponsel Android, ketuk **Lainnya**, lalu **Server atau proxy saya**, dan **Pindai kode QR**. Di komputer, tempel tautannya sebagai teks. File berakhiran `.pwopen` dibuka di tempat yang sama: di ponsel ketuk **Buka file**, di komputer tekan **What else fits** (Apa lagi yang cocok), lalu **Open the file** (Buka file).
- **Tidak ada server yang merespons.** Server sedang mati atau diblokir di sini. Periksa di panel perusahaan hosting, atau [siapkan lagi](own-server.id.md).
- **Server menolak Anda.** Tautan sudah kedaluwarsa. Ambil yang baru dari server.
- **Anda punya proxy dengan nama pengguna dan kata sandi.** Lihat [Proxy sendiri](own-proxy.id.md).

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
