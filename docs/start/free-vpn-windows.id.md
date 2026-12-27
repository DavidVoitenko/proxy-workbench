---
layout: guide
lang: id
title: "VPN gratis untuk Windows tanpa daftar"
description: "Pasang Proxy Workbench di Windows 10 atau 11 tanpa akun atau iklan, periksa filenya, dan hubungkan dengan satu tombol."
entrance: open
order: 61
---

# VPN gratis untuk Windows tanpa daftar

[English](free-vpn-windows.md)

Proxy Workbench adalah VPN gratis dan sumber terbuka untuk Windows 10 dan 11 (64-bit) tanpa akun, tanpa iklan, dan tanpa dokumen. Tekan **Connect** (Hubungkan), dan aplikasi akan mencari server atau proxy yang berfungsi sekaligus menjaga setelan peramban tetap mudah dipulihkan.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.id.html">Unduh Proxy Workbench</a></p>

## Cara terhubung di Windows

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis dalam bahasa Inggris, dengan artinya dalam tanda kurung.

1. Unduh pemasang Windows (atau arsip portabel) dari [halaman unduhan](https://proxyworkbench.com/download.id.html) lalu bandingkan checksum SHA-256 sebelum membukanya. Anda juga dapat memakai PowerShell: `irm https://proxyworkbench.com/install.ps1 | iex` ([info satu perintah](connect.id.md#one-command)).
2. Jalankan file tersebut. Jika Windows menampilkan “Windows protected your PC”, klik **More info** lalu **Run anyway** ([alasan peringatan](../program/download-warnings.md#if-your-system-warns-about-a-download)).
3. Buka Proxy Workbench, pilih **Internet** di sebelah kiri, lalu tekan **Connect** (Hubungkan).
4. Baca catatan pertama tentang server gratis: orang asing menjalankannya dan melihat situs yang Anda buka. Tekan **Got it, connect** (Mengerti, hubungkan), atau **Only without other people’s servers** (Hanya tanpa server milik orang lain) untuk melewatinya.
5. Tunggu sampai muncul **You are connected** (Terhubung) atau **On, without a server** (Aktif, tanpa server). Untuk aplikasi di luar peramban, aktifkan [**Entire computer** (Seluruh komputer)](whole-computer.id.md). Tekan **Disconnect** (Putuskan) saat selesai.

Server gratis milik orang asing: cocok untuk halaman publik dan video, bukan untuk kata sandi, layanan bank, atau dokumen kerja ([Seberapa amankah ini?](is-it-safe.id.md)). Kode sumbernya terbuka di bawah lisensi AGPL-3.0-only.

## Mengapa Windows SmartScreen memperingatkan tentang pemasang?

Build Windows belum memiliki tanda tangan penerbit berbayar, sehingga SmartScreen menampilkan “Unknown publisher” bahkan untuk file asli. Periksa checksum SHA-256 di halaman unduhan terlebih dahulu, dan jangan pernah mematikan Smart App Control atau peringatan antivirus.

## Apakah berfungsi di Windows 7 atau dengan Smart App Control?

Proxy Workbench tidak berjalan di Windows 7; PC lama dapat meminjam koneksi dari komputer yang lebih baru di jaringan rumah yang sama ([panduan Windows 7](windows-7.id.md)). Smart App Control memblokir aplikasi tanpa tanda tangan, jadi biarkan aktif dan gunakan komputer lain atau [ponsel Android](phone-android.id.md).

## Bisakah saya mengarahkan hanya satu program Windows melalui VPN?

Ya. Di **All ways and settings → Choose which sites go through the connection → Programs** (Semua cara dan setelan → Pilih situs yang melewati koneksi → Program), pilih **Only these programs through the VPN** (Hanya program ini melalui VPN), tambahkan programnya, lalu aktifkan **Whole computer, every program (VPN)** (Seluruh komputer, semua program (VPN)) ([selengkapnya](one-program.id.md)).

## Jika tidak berhasil

- **Antivirus menghapus `mihomo-`.** Itu adalah pembantu jaringan sumber terbuka yang disertakan bersama aplikasi. Ikuti [langkah yang tepat](../program/download-warnings.md#the-antivirus-removes-only-the-network-component), bukan mematikan antivirus.
- **Hanya peramban yang memakai VPN.** Aktifkan [**Entire computer** (Seluruh komputer)](whole-computer.id.md) lalu setujui dialog izin Windows.
- **Tidak ada internet setelah aplikasi berhenti mendadak.** Buka ulang Proxy Workbench agar setelan proxy dipulihkan, atau baca [Perbaiki internet setelah VPN](fix-internet.id.md).

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
