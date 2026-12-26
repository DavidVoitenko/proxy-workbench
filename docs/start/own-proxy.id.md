---
layout: guide
lang: id
title: "Hubungkan melalui proxy saya sendiri"
description: "Tempel pesan yang dikirim penjual. Aplikasi memeriksa proxy pada situs Anda lalu menghubungkannya."
entrance: open
order: 10
---

# Hubungkan melalui proxy saya sendiri

[English](own-proxy.md)

Anda membeli proxy dan ingin komputer atau ponsel terhubung ke internet melaluinya, seperti melalui VPN. Tidak ada yang perlu ditulis ulang: aplikasi dapat membaca satu baris, tabel, pesan berisi “Login: … Password: …”, serta tautan Telegram.

**Tombol yang Anda perlukan: Check and connect (Periksa dan hubungkan)**

## Di komputer

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis di sini dalam bahasa Inggris, dengan artinya dalam tanda kurung.

1. Salin semua yang dikirim oleh penjual.
2. Buka Proxy Workbench, lalu pilih **Internet** di sebelah kiri. Belum punya aplikasinya? [Unduh](https://proxyworkbench.com/download.id.html) dan [buka dengan aman](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. Tekan **I have my own proxy** (Saya punya proxy sendiri), lalu tempel yang Anda salin ke dalam kotak.
4. Tekan **Check and connect** (Periksa dan hubungkan). Aplikasi mencari tahu jenis proxy, memastikan situs dapat dibuka melaluinya, lalu terhubung.
5. Saat melihat **You are connected** (Terhubung), periksa negaranya. Jika pesan penjual menyebut satu negara tetapi situs melihat negara lain, aplikasi akan memberi tahu Anda.

<img src="../assets/screenshots/open/own-proxy-checked.webp" alt="Pesan dari penjual di kolom input, di bawahnya tombol Check and connect" width="440">

## Di ponsel

- **Android:** di [Workbench VPN](phone-android.id.md), ketuk **Lainnya**, lalu **Server atau proxy saya**. Tempel barisnya, lalu ketuk **Periksa dan hubungkan**.
- **iPhone:** tambahkan proxy di komputer, lalu [teruskan dengan kode](phone-iphone.id.md#3-dengan-proxy-sendiri).

## Satu alamat atau banyak

- **Beberapa proxy.** Tempel semuanya, satu per baris. Aplikasi menggunakan yang tercepat dan beralih saat ada yang gagal. Jika tidak ada proxy Anda yang merespons, aplikasi bertanya dulu sebelum memakai server gratis.
- **Selalu alamat yang sama.** Buka **All ways and settings → For experienced people → My servers** (Semua cara dan setelan → Untuk pengguna berpengalaman → Server saya), lalu tekan **Use** (Gunakan) di samping satu proxy. Aplikasi akan tetap memakainya.
- **Alamat baru untuk setiap koneksi.** Itu untuk program, bukan peramban: [Satu alamat untuk program saya](one-address.id.md).
- **Periksa daftar panjang pada situs Anda.** Lihat [Periksa daftar saya sendiri](check-my-list.id.md).

**Yang perlu diketahui.** Penjual dapat melihat situs yang Anda buka. Proxy biasa tidak mengenkripsi koneksi, jadi penyedia internet dan pemilik Wi-Fi juga dapat melihatnya.

## Jika tidak berhasil

- **“Wrong login or password” (Login atau kata sandi salah).** Salin ulang keduanya. Beberapa penjual hanya mengizinkan akses dari alamat internet yang sudah Anda masukkan di akun pada situs mereka.
- **Proxy tidak merespons.** Periksa di akun Anda bahwa proxy sudah dibayar dan aktif.
- **Aplikasi menanyakan jenis proxy.** Cari HTTP, HTTPS, atau SOCKS5 di pesan penjual, lalu pilih jenisnya.
- **SOCKS4.** VPN tidak dapat menggunakan jenis lama ini. Minta SOCKS5 kepada penjual.
- **Sebuah situs menolak alamatnya.** Banyak orang memakai proxy yang sama. Minta alamat lain.

Ada yang tidak berfungsi? Tanyakan kepada kecerdasan buatan atau tulis ke proyek ini di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
