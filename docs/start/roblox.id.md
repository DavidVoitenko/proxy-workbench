---
layout: guide
lang: id
title: "Roblox tidak terbuka atau terputus"
description: "Hubungkan Roblox di komputer atau ponsel Android, dan ketahui apa kata aturan Roblox tentang VPN."
entrance: open
order: 21
---

# Roblox tidak terbuka atau terputus

[English](roblox.md)

Roblox tidak terbuka, gagal memuat permainan, atau terputus di jaringan Anda.

## Di komputer

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis di sini dalam bahasa Inggris, dengan artinya dalam tanda kurung.

1. Buka Proxy Workbench, lalu pilih **Internet** di sebelah kiri. Belum punya aplikasinya? [Unduh](https://proxyworkbench.com/download.id.html) dan [buka dengan aman](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Tekan **Connect** (Hubungkan), lalu tunggu sampai muncul **You are connected** (Terhubung).
3. Buka **All ways and settings** (Semua cara dan setelan), lalu aktifkan **Entire computer** (Seluruh komputer) (Roblox adalah aplikasi terpisah, bukan hanya peramban; lihat [Pilih apa yang melewati VPN](whole-computer.id.md)).
4. Jika Roblox memerlukan negara lain, tekan **Country** (Negara), lalu pilih salah satu ([Pilih negara](choose-country.id.md)).
5. Jalankan Roblox, lalu coba masuk ke permainan.

## Di ponsel Android

1. Buka [Workbench VPN](phone-android.id.md), lalu ketuk **Hubungkan**. Pastikan aplikasi terhubung melalui server, bukan **Tanpa server**.
2. Ketuk **Lainnya**, lalu **Permainan dan panggilan**, kemudian tekan **Cari server permainan** (atau pilih **Untuk apa: semua** → **Permainan** di layar utama).
3. Agar hanya Roblox yang memakai VPN, centang Roblox di bawah **Hanya permainan yang menggunakan VPN**. Aplikasi lain terhubung langsung dan melihat alamat asli Anda.

## Apa kata aturan Roblox

Roblox mendeteksi lokasi akun Anda secara otomatis dari sinyal perangkat, termasuk alamat IP Anda ([Lokasi Akun Roblox](https://en.help.roblox.com/hc/en-us/articles/23030386766484-Account-Location)). Sebelum terhubung, baca [Ketentuan Penggunaan Roblox](https://en.help.roblox.com/hc/en-us/articles/115004647846-Roblox-Terms-of-Use) dan [Standar Komunitas](https://about.roblox.com/community-standards), karena perubahan lokasi yang cepat dapat memicu pemeriksaan keamanan atau pembatasan akun. Server gratis dijalankan oleh orang lain: jangan masukkan kata sandi atau detail pembayaran melaluinya ([Seberapa amankah ini?](is-it-safe.id.md)).

## Jika tidak berhasil

- Jeda tinggi atau terputus. VPN jarang menurunkan ping; VPN membantu saat permainan diblokir. Tekan **Another server** (Server lain). Server gratis sering berganti, jadi [server Anda sendiri](own-server.id.md) atau [proxy Anda sendiri](own-proxy.id.md) lebih stabil.
- Aplikasi menampilkan Aktif, tanpa server. Pilih negara di bawah **Country** (Negara), atau aktifkan **Always hide my address** (Selalu sembunyikan alamat saya) agar aplikasi melewati cara tanpa server.
- Hanya peramban yang memakai VPN. Periksa apakah **Entire computer** (Seluruh komputer) sudah aktif dan Anda sudah mengonfirmasi permintaan izin sistem.

Ada yang tidak berfungsi? Tanyakan kepada kecerdasan buatan atau tulis ke proyek ini di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
