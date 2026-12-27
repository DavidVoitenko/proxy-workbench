---
layout: guide
lang: id
title: "VPN gratis melalui proxy gratis"
description: "Aplikasi menemukan proxy gratis, memeriksanya pada situs Anda, dan terhubung melalui yang berfungsi."
entrance: open
order: 11
---

# VPN gratis melalui proxy gratis

[English](free-proxies-vpn.md)

Tombol **Connect** (Hubungkan) sudah mencoba proxy gratis jika tidak ada pilihan yang lebih baik. Gunakan halaman ini saat Anda memang ingin memakai proxy gratis, misalnya untuk satu situs.

**Tombol yang Anda perlukan: Find and connect (Cari dan hubungkan)**

## Yang perlu dilakukan

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis di sini dalam bahasa Inggris, dengan artinya dalam tanda kurung.

1. Buka Proxy Workbench, lalu pilih **Internet** di sebelah kiri. Belum punya aplikasinya? [Unduh](https://proxyworkbench.com/download.id.html) dan [buka dengan aman](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Tekan **All ways and settings** (Semua cara dan setelan), lalu **Free ways: without a server, Telegram** (Cara gratis: tanpa server, Telegram).
3. Buka **Free proxies found and checked by the app** (Proxy gratis yang ditemukan dan diperiksa aplikasi).
4. Ketik situs yang Anda perlukan, atau biarkan kolomnya kosong.
5. Centang **I understand the risk and will not enter passwords** (Saya memahami risikonya dan tidak akan memasukkan kata sandi), lalu tekan **Find and connect** (Cari dan hubungkan). Aplikasi membaca daftar terbuka dan menghitung: **Checking which ones work** (Memeriksa mana yang berfungsi).
6. Saat melihat **You are connected** (Terhubung), buka situsnya.

<img src="../assets/screenshots/open/free-proxies.webp" alt="Aplikasi menghitung proxy gratis yang sudah diperiksa" width="440">

## Yang diperiksa aplikasi

- Situs yang Anda tulis benar-benar terbuka melalui proxy tersebut.
- Tidak ada yang mengganti sertifikat situs itu pada saat tersebut. Proxy yang ketahuan melakukannya langsung dibuang.
- Proxy masih berfungsi. Jika proxy berhenti bekerja, aplikasi beralih ke proxy berikutnya, dan memberi tahu saat jumlah yang tersisa sedikit.

## Yang dapat dilihat pemilik proxy

Orang asing menjalankan proxy ini. Pemiliknya melihat alamat Anda dan situs yang Anda buka. Apa yang Anda baca dan tulis di situs `https://` tetap tertutup bagi mereka. Penyedia internet Anda tetap melihat situs yang Anda buka.

**Kapan tidak boleh digunakan:** untuk bank, email, pekerjaan, dan apa pun yang memakai kata sandi. Gunakan [proxy sendiri](own-proxy.id.md) untuk itu.

## Jika tidak berhasil

- **Tidak ada proxy yang ditemukan.** Kosongkan kolom situs lalu tekan tombol lagi.
- **Koneksi lambat.** Itu wajar untuk proxy gratis. Tekan **Find more free proxies** (Cari proxy gratis lainnya).
- **Tadinya berfungsi lalu berhenti.** Proxy gratis hanya bertahan hitungan jam, bukan bulan. Cari lagi.
- **Anda memerlukan alamatnya saja.** Lihat [Cari proxy gratis yang berfungsi](find-free-proxies.id.md).

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
