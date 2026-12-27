---
layout: guide
lang: id
title: "Hapus aplikasi"
description: "Satu tombol mengembalikan setelan asli komputer. Setelah itu, hapus programnya."
entrance: both
order: 5
---

# Hapus aplikasi

[English](remove-the-app.md)

Tidak lagi membutuhkan Proxy Workbench? Biarkan aplikasi mengembalikan setelan asli komputer terlebih dahulu, lalu hapus programnya.

**Tombol yang Anda perlukan: Remove everything from this computer (Hapus semuanya dari komputer ini)**

## Di komputer

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis di sini dalam bahasa Inggris, dengan artinya dalam tanda kurung.

1. Buka aplikasi, lalu pilih **Internet** di sebelah kiri. Tekan **All ways and settings** (Semua cara dan setelan), lalu **Remove everything from this computer** (Hapus semuanya dari komputer ini).
2. Tekan **Put everything back** (Kembalikan semuanya). Aplikasi akan memutuskan koneksi, mengembalikan setelan internet, menutup akses untuk perangkat lain, dan tidak lagi berjalan otomatis saat komputer menyala. Semua itu akan diperiksa satu per satu.
3. Tunggu sampai muncul **The computer is set up as before.** (Komputer telah kembali seperti semula.) Baris tanpa centang menunjukkan apa yang masih harus dilakukan.
4. Anda juga tidak lagi memerlukan server, kata sandi, dan hasil pemeriksaan? Centang **I understand that nothing can be brought back** (Saya mengerti bahwa tidak ada yang dapat dikembalikan), lalu tekan **Delete everything and close the app** (Hapus semuanya dan tutup aplikasi). Data tersebut tidak dapat dipulihkan.
5. Anda mengaktifkan Telegram di sini? Di Telegram, pilih **Pengaturan → Lanjutan → Jenis koneksi** dan **Nonaktifkan proxy**.
6. Keluar dari aplikasi, lalu hapus programnya.
   - **Windows:** buka **Setelan → Aplikasi → Aplikasi terinstal**, cari **Proxy Workbench**, lalu tekan **Hapus instalan**. Menggunakan versi portabel? Hapus foldernya.
   - **Mac:** di **Aplikasi**, seret **Proxy Workbench** ke **Tong Sampah**.
   - **Linux:** hapus file AppImage.

Apakah aplikasi menyiapkan server untuk Anda? Sebelum langkah 1, tekan **Remove from the server** (Hapus dari server) seperti [dijelaskan di sini](own-server.id.md#jika-tidak-berhasil). Lalu hentikan sewa di situs hosting, atau tagihan akan terus berjalan.

## Di ponsel

- **Android:** buka Workbench VPN, lalu ketuk **Putuskan**. Setelah itu hapus seperti aplikasi lain.
- **iPhone:** hapus aplikasi yang diunduh dari App Store. Menggunakan cara tanpa aplikasi? Buka **Pengaturan → Wi-Fi**, ketuk ikon “i” di samping jaringan Anda, lalu **Konfigurasi Proxy** dan **Mati**.

## Jika tidak berhasil

- **Koneksi internet hilang.** Pasang kembali aplikasi, jalankan, dan biarkan aplikasi [mengembalikan setelannya](it-does-not-work.id.md#koneksi-internet-benar-benar-terputus). Lalu hapus sekali lagi.
- **Anda sudah telanjur menghapus programnya.** Pasang kembali, lakukan langkah 1 sampai 3, lalu hapus sekali lagi.
- **Telegram tidak dapat terhubung.** Proxy Telegram masih aktif: lakukan langkah 5.

Ada yang tidak berfungsi? Tanyakan kepada kecerdasan buatan atau tulis ke proyek ini di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
