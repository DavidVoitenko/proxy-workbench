---
layout: guide
lang: id
title: "Tidak berfungsi: apa yang harus dilakukan"
description: "Cari pesan yang ditampilkan aplikasi dan ketahui tombol yang harus ditekan."
entrance: both
order: 30
---

# Tidak berfungsi: apa yang harus dilakukan

[English](it-does-not-work.md)

Di komputer, pilih **Internet** di sebelah kiri, lalu lihat baris besar. Baris itu menjelaskan apa yang terjadi. Di ponsel Android, mulai dari [Apakah semuanya baik-baik saja](#apakah-semuanya-baik-baik-saja). Tidak ada **Internet** di sebelah kiri? Unduh versi 4.0.0 atau yang lebih baru dari [halaman unduhan](https://davidvoitenko.github.io/proxy-workbench/download.id.html).

Program komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Nama-nama dalam panduan ini terlihat seperti ini di sana:

- Baris besar: **Not connected** (Tidak terhubung), **Looking for a server** (Mencari server), **You are connected** (Terhubung), **On, without a server** (Aktif, tanpa server), **Weak connection** (Koneksi lemah), **Not yet** (Belum berhasil), **No internet** (Tidak ada koneksi)
- Tombol dan kata lainnya: **Try again** (Coba lagi), **All ways and settings** (Semua cara dan setelan), **Find out why a site does not open** (Cari tahu alasan situs tidak terbuka), **For experienced people** (Untuk pengguna berpengalaman), **My servers** (Server saya), **Check all** (Periksa semua), **Does not work** (Tidak berfungsi), **Connect** (Hubungkan), **Disconnect** (Putuskan), **Details** (Detail), **Restore the settings** (Pulihkan setelan), **Advanced mode** (Mode lanjutan), **How it works** (Cara kerja), **Report a problem** (Laporkan masalah), **Copy report** (Salin laporan)

**Tombol yang diperlukan: Coba lagi**

## Apa isi baris itu

| Yang terlihat | Yang harus dilakukan |
| --- | --- |
| **Tidak terhubung** | Tekan tombol bulat besar. |
| **Mencari server** selama lebih dari tiga menit | Tekan tombol untuk berhenti, lalu tekan lagi. |
| **Terhubung** atau **Aktif, tanpa server**, tetapi situs tetap tidak terbuka | Muat ulang halaman. Masih tidak terbuka? Tekan **Semua cara dan setelan**, lalu **Cari tahu alasan situs tidak terbuka**, kemudian [masukkan alamatnya](site-does-not-open.md). |
| **Koneksi lemah** | Tunggu sebentar. Aplikasi sedang mencari server lain. |
| **Belum berhasil** | Tekan **Coba lagi**, lalu coba jaringan Wi-Fi lain atau hotspot ponsel. |
| **Tidak ada koneksi** | Periksa Wi-Fi atau kabel. Aplikasi tidak dapat membantu tanpa koneksi internet. |

## Proxy pribadi Anda tidak merespons

1. Tekan **Semua cara dan setelan**, lalu **Untuk pengguna berpengalaman** dan **Server saya**.
2. Tekan **Periksa semua**. Proxy atau server yang berfungsi akan menampilkan angka, misalnya **84 md**.
3. Semuanya menampilkan **Tidak berfungsi**? Minta proxy lain kepada penjual, atau hapus semuanya, kembali ke **Internet**, lalu tekan **Hubungkan**: aplikasi akan mencari server gratis.

<!-- screenshot: ../assets/screenshots/open/keys-checked.png | alt: Daftar server setelah diperiksa, dengan waktu respons dan tanda Tidak berfungsi -->

## Koneksi internet benar-benar terputus

Ambil foto bagian ini sekarang: tanpa internet, Anda tidak dapat membukanya.

1. Jalankan Proxy Workbench dan pilih **Internet**. Apakah tertulis bahwa setelan jaringan komputer belum dipulihkan? Tekan **Detail**, lalu **Pulihkan setelan**. Jika tombol besar bertuliskan **Putuskan**, tekan tombol itu.
2. Aplikasi tidak dapat dimulai? Matikan proxy secara manual.
   - **Windows:** buka **Setelan → Jaringan & internet → Proxy**. Di bagian **Penyiapan proxy manual**, matikan **Gunakan server proxy**. Di Windows 11, tekan dahulu tombol di sampingnya dan akhiri dengan **Simpan**.
   - **Mac:** buka **Setelan Sistem → Jaringan**, pilih koneksi Anda, lalu **Detail → Proxy**. Matikan **Proxy web (HTTP)** dan **Proxy web aman (HTTPS)**, lalu tekan **Oke**.

## Apakah semuanya baik-baik saja

Di aplikasi Android, buka **Lainnya**, lalu **Bantuan**, dan ketuk baris pertama **Apakah semuanya baik-baik saja**. Baris yang sama juga muncul setelah koneksi gagal, di bagian **Cara lain**.

1. Ketuk **Periksa**.
2. Aplikasi memeriksa secara berurutan internet, jam, jenis jaringan, VPN lain, izin VPN, daftar server, server cadangan, proses mulai mesin, koneksi saat ini, aturan baterai, notifikasi, ruang kosong, versi yang lebih baru, dan kerusakan terakhir.
3. Setiap baris menampilkan status dan, jika aplikasi dapat membantu, satu tombol. Di bagian bawah ada satu petunjuk singkat tentang tindakan pertama.
4. Jika ingin menghubungi pengelola proyek, ketuk **Salin laporan**. Teksnya tidak memuat alamat, nama jaringan, situs, atau aplikasi.

Jika Anda menyembunyikan alamat atau menggunakan Perlindungan Ganda, pemeriksaan jaringan langsung dilewati kecuali Anda menyetujuinya.

## Bertanya kepada orang lain

1. Di komputer, aktifkan **Mode lanjutan**, buka **Cara kerja**, lalu tekan **Laporkan masalah**. Di ponsel Android, salin laporan seperti dijelaskan di atas, lalu lanjut ke langkah 3.
2. Jelaskan tindakan Anda, lalu tekan **Salin laporan**.
3. Kirimkan ke [diskusi proyek](https://github.com/DavidVoitenko/proxy-workbench/discussions). Anda dapat menulis dalam bahasa apa pun. Anda memerlukan akun GitHub gratis, dan situs itu berbahasa Inggris.

Semua orang dapat membacanya, jadi jangan pernah mengirim tautan, kata sandi, atau alamat server Anda.

## Jika masih belum berfungsi

- **Sistem tidak mengizinkan Anda membuka aplikasi.** Lihat [cara membukanya dengan aman](../program/download-warnings.md#if-your-system-warns-about-a-download).
- **Proxy terlalu sedikit.** Lihat [Cari proxy gratis yang berfungsi](find-free-proxies.md).
- **Aplikasi di ponsel tidak berfungsi.** Lihat [Android](phone-android.id.md#jika-tidak-berhasil) atau [iPhone](phone-iphone.md#if-it-did-not-work).

Ada yang tidak berfungsi? Tanyakan kepada AI atau [hubungi pengelola proyek](https://github.com/DavidVoitenko/proxy-workbench/discussions).
