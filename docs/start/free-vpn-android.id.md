---
layout: guide
lang: id
title: "VPN gratis untuk Android tanpa daftar"
description: "Pasang Workbench VPN di Android 10 atau lebih baru tanpa akun, tanpa iklan, dan izin minimal, langsung dari file APK."
entrance: open
order: 63
---

# VPN gratis untuk Android tanpa daftar

[English](free-vpn-android.md)

**Workbench VPN** adalah aplikasi gratis dan sumber terbuka (GPL-3.0) untuk ponsel dan tablet Android 10 atau lebih baru. Aplikasi ini tidak meminta akun, tidak menampilkan iklan, tidak butuh komputer, dan memungkinkan Anda terhubung dengan satu ketukan.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.id.html">Unduh Proxy Workbench</a></p>

## Cara memasang dan terhubung di Android

1. Di ponsel, buka [halaman unduhan](https://proxyworkbench.com/download.id.html#android) lalu unduh file `.apk`. `ARM64` cocok untuk hampir semua ponsel modern; perangkat lama dan sebagian TV box memerlukan `ARMv7`.
2. Buka file tersebut. Izinkan peramban memasang aplikasi saat Android meminta, lalu ketuk **Instal**.
3. Buka **Workbench VPN**, ketuk **Mulai**, lalu **Hubungkan**. Baca catatan tentang server gratis, lalu pilih **Mengerti, hubungkan** atau **Tanpa server milik orang lain**.
4. Setujui permintaan VPN Android. Setelah muncul **Terhubung**, buka situs atau aplikasi yang Anda perlukan.
5. Setelah selesai, buka setelan Android, cari “aplikasi tidak dikenal”, lalu matikan izin pemasangan untuk peramban Anda.

Panduan lengkap dengan **Negara**, **Untuk apa** (Video, Panggilan, Permainan, AI), perlindungan **Tertutup** dan **Ganda**, serta **Bagikan VPN**: [panduan ponsel Android](phone-android.id.md). Server gratis milik orang asing: hindari layanan bank dan kata sandi melaluinya ([Seberapa amankah ini?](is-it-safe.id.md)).

## Mengapa aplikasi ini berupa APK dan bukan di Google Play?

Aplikasi ini diterbitkan di GitHub Releases sebagai APK bertanda tangan dengan checksum SHA-256, tanpa akun toko aplikasi dan tanpa iklan. Selalu unduh hanya dari halaman unduhan proyek, jangan dari obrolan. Jika Android meminta verifikasi pengembang untuk aplikasi yang belum terverifikasi, Anda juga dapat [memasang lewat kabel USB](phone-android.id.md#by-cable).

## Versi Android dan izin apa saja yang dibutuhkan?

Aplikasi memerlukan Android 10 atau lebih baru. Izin yang diminta hanya izin VPN, izin kamera saat Anda memindai kode QR saja, dan izin memasang pembaruannya sendiri. Aplikasi tidak pernah meminta kontak, lokasi, file, atau pesan ([penjelasan izin](android-permissions.id.md)).

## Bagaimana cara agar aplikasi bank tetap di luar VPN?

Buka **Lainnya → Aplikasi yang menggunakan VPN**, lalu matikan aplikasi bank Anda di daftar. Anda juga bisa mencari aplikasi berdasarkan nama dan membiarkan Android Auto, SMS/RCS, atau panggilan Wi-Fi tetap di luar VPN.

## Jika tidak berhasil

- **Samsung memblokir pemasangan.** Matikan **Auto Blocker** di **Setelan → Keamanan dan privasi** selama pemasangan, lalu nyalakan lagi.
- **“Ada masalah saat mengurai paket.”** Periksa **Setelan → Tentang ponsel**: diperlukan Android 10 atau lebih baru. Ponsel lama dapat memakai VPN yang dibagikan dari komputer ([selengkapnya](tv-console-router.id.md)).
- **“Aplikasi tidak kompatibel.”** Coba APK `ARMv7` dari halaman unduhan (atau `x86-64` untuk Chromebook atau emulator).
- **VPN lain sedang berjalan.** Android hanya mengizinkan satu VPN dalam satu waktu. Putuskan aplikasi lain terlebih dahulu.

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
