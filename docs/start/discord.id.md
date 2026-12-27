---
layout: guide
lang: id
title: "Discord: suara dan berbagi layar"
description: "Perbaiki kesalahan suara Discord melalui VPN dengan UDP dan arahkan hanya Discord melalui VPN."
entrance: open
order: 33
---

# Discord: suara dan berbagi layar

[English](discord.md)

Obrolan Discord tidak terbuka, suara tertahan di RTC Connecting atau No Route, atau berbagi layar gagal.

[Discord Voice Connection Errors](https://support.discord.com/hc/articles/360028038312-Voice-Connection-Errors) menyatakan bahwa suara Discord memerlukan UDP dan hanya berfungsi pada VPN yang mendukung UDP. Proxy yang hanya untuk peramban tidak membawa lalu lintas suara Discord.

## Hanya Discord melalui VPN (Windows dan Linux)

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis dalam bahasa Inggris dengan artinya dalam tanda kurung.

1. Buka Proxy Workbench, lalu pilih **Internet**. Tekan **All ways and settings** (Semua cara dan setelan), lalu **Choose which sites go through the connection** (Pilih situs yang melewati koneksi).
2. Lanjutkan hanya jika program lain boleh memakai alamat asli Anda. Di bawah **Programs** (Program), pilih **Only these programs through the VPN** (Hanya program ini melalui VPN), tekan **Choose a program** (Pilih program), lalu pilih Discord (jika pembaruan menaruhnya di folder versi, pilih file executable Discord di dalamnya).
3. Aktifkan **Whole computer, every program (VPN)** (Seluruh komputer, semua program (VPN)) agar aplikasi dapat mengatur rute per program dan membawa UDP.
4. Tekan **Save** (Simpan), lalu **Connect** (Hubungkan) ([Pilih apa yang lewat VPN](whole-computer.id.md)).

Jika Mac Anda tidak memiliki pemilih program, aktifkan **Entire computer** (Seluruh komputer) untuk panggilan suara, atau gunakan **Only sites from my list** (Hanya situs dari daftar saya) untuk obrolan web.

## Di ponsel Android

1. Buka [Workbench VPN](phone-android.id.md), ketuk **Untuk apa: semua**, lalu pilih **Panggilan** (atau buka **Lainnya** → **Permainan dan panggilan**).
2. Ketuk **Hubungkan**. Jika Anda setuju aplikasi lain melihat alamat Anda, matikan aplikasi lain di bawah **Lainnya** → **Aplikasi yang menggunakan VPN**.
3. Kembali dan ketuk **Hubungkan ulang sekarang** jika diminta. Jika Android memblokir koneksi tanpa VPN, aplikasi lain tidak akan memiliki akses internet.

Server gratis sering memutus UDP atau terputus di tengah panggilan; untuk obrolan suara panjang dan berbagi layar, [server sendiri](own-server.id.md) lebih stabil. Jangan masukkan kata sandi Discord Anda di server publik gratis ([Apakah ini aman?](is-it-safe.id.md)).

## Jika tidak berhasil

- Suara tertahan di RTC Connecting atau No Route. Pastikan **Entire computer** (Seluruh komputer) aktif, lalu tekan **Another server** (Server lain) untuk mencari server yang meneruskan UDP.
- Discord berhenti bekerja setelah pembaruan. Pembaruan bisa memindahkan file program. Hapus baris lama dan pilih lagi file Discord yang baru.
- Suara hanya bekerja di peramban. Periksa aturan firewall atau antivirus lokal untuk Discord seperti disarankan di [Bantuan Discord](https://support.discord.com/hc/articles/360028038312-Voice-Connection-Errors).

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
