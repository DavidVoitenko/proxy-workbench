---
layout: guide
lang: id
title: "Aktifkan kembali Telegram"
description: "Aktifkan pesan Telegram tanpa server dan tanpa akun selama aplikasi berjalan."
entrance: open
order: 7
---

# Aktifkan kembali Telegram

[English](telegram.md)

Di komputer, Anda tidak perlu server. Aplikasi menjalankan web-proxy lokal di `127.0.0.1` (MTProto/SOCKS5) dan membawa Telegram di dalam TLS WebSocket ke pintu masuk web resmi (`web.telegram.org`, [transpor MTProto Telegram](https://core.telegram.org/mtproto/mtproto-transports)), tanpa server milik orang lain. Saat mode pintas tanpa server aktif, aplikasi mengarahkan pintu masuk web melalui mode tersebut, dan jika alamat web gagal saat VPN terhubung, aplikasi beralih ke VPN yang sedang berjalan. Penyedia internet Anda dapat melihat alamat itu. Telegram tetap mengenkripsi pesan Anda sendiri seperti biasa. Cara ini hanya untuk pesan. Untuk panggilan, [hubungkan dengan satu tombol](connect.id.md) dan aktifkan [**Entire computer** (Seluruh komputer)](whole-computer.id.md). Butuh proxy SOCKS5 yang sudah diperiksa? Lihat [proxy gratis yang berfungsi untuk Telegram](free-telegram-proxy.id.md).

**Tombol yang Anda perlukan: Turn on for Telegram (Aktifkan untuk Telegram)**

## Di komputer

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis dalam bahasa Inggris, dengan artinya dalam tanda kurung.

1. Buka Proxy Workbench, lalu pilih **Internet** di sebelah kiri. Belum punya aplikasinya? [Unduh](https://proxyworkbench.com/download.id.html) dan [buka dengan aman](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Tekan **All ways and settings** (Semua cara dan setelan), lalu **Free ways: without a server, Telegram** (Cara gratis: tanpa server, Telegram) dan **Telegram**.
3. Tekan **Turn on for Telegram** (Aktifkan untuk Telegram). Saat tombol berubah menjadi **Open in Telegram** (Buka di Telegram), tekan lagi.
4. Telegram menampilkan jendela kecil tentang server proxy dengan alamat `127.0.0.1`. Itu adalah komputer Anda sendiri. Tekan **Connect Proxy**.
5. Dalam beberapa detik, obrolan Anda mulai diperbarui.

<img src="../assets/screenshots/open/telegram-on.webp" alt="Telegram aktif, dengan tombol Open in Telegram" width="440">

**Yang perlu diketahui.** Proxy Workbench tidak pernah meminta kode atau kata sandi akun Telegram Anda.

Biarkan aplikasi tetap berjalan saat Anda menggunakan Telegram. Anda boleh menutup halamannya di peramban: layanan tetap aktif sampai Anda keluar dari aplikasi (di Mac lewat menu di dekat jam, di Windows lewat **Quit Proxy Workbench** di menu Mulai). Setiap kali aplikasi dimulai ulang, aktifkan kembali di tempat ini. Ini hanya untuk Telegram di komputer ini.

## Di ponsel Android

1. Buka [Workbench VPN](phone-android.id.md), lalu ketuk **Hubungkan**.
2. Tunggu sampai muncul **Terhubung**, lalu lihat baris di bawahnya. Apakah baris itu menyebutkan sebuah negara? Berarti Telegram melewati server. Buka Telegram.
3. Barisnya bertuliskan **Tanpa server**? Situs lain mungkin terbuka, tetapi Telegram bisa tetap tertutup. Ketuk **Negara**, pilih satu negara, lalu hubungkan lagi: sekarang aplikasi hanya memakai server.

Di iPhone, gunakan salah satu dari [tiga cara ini](phone-iphone.id.md).

## Saat Anda tidak lagi membutuhkannya

Di Telegram, buka **Settings → Advanced → Connection type** lalu pilih **Disable proxy**. Jika Anda menghapus Proxy Workbench dan lupa langkah ini, Telegram akan terus mencarinya dan tidak dapat terhubung.

## Jika tidak berhasil

- **Telegram terus menyambungkan.** Di aplikasi, tekan **Turn off** (Matikan), lalu **Turn on for Telegram** (Aktifkan untuk Telegram) dan **Open in Telegram** (Buka di Telegram) lagi.
- **Telegram berhenti setelah Anda menutup aplikasi atau memulai ulang komputer.** Jalankan aplikasi, buka tempat yang sama, lalu tekan **Turn on for Telegram** (Aktifkan untuk Telegram) lagi. Telegram akan terhubung ulang sendiri. Atau matikan proxy seperti dijelaskan di atas.
- **Tidak ada yang membantu.** Jaringan Anda mungkin juga memblokir situs web Telegram. Jika begitu, [hubungkan dengan satu tombol](connect.id.md).

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
