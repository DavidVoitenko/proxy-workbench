---
layout: guide
lang: id
title: "Periksa daftar proxy saya sendiri"
description: "Tempel daftar Anda dan lihat proxy mana yang membuka situs yang Anda perlukan."
entrance: proxies
order: 21
---

# Periksa daftar proxy saya sendiri

[English](check-my-list.md)

Anda memiliki daftar proxy dan ingin tahu proxy mana yang dapat membuka situs yang Anda perlukan.

**Tombol yang Anda perlukan: Cari**

## Yang perlu dilakukan

1. Buka Proxy Workbench, lalu pilih **Sumber** di sebelah kiri. Belum punya aplikasinya? [Unduh](https://proxyworkbench.com/download.id.html) dan [buka dengan aman](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Nonaktifkan **Semua daftar publik**. Sekarang aplikasi tidak menambahkan apa pun dari daftar terbuka.
3. Buka **Setelan lainnya**. Di bawah **Tambahkan daftar sendiri**, tempel proxy Anda, satu per baris. Formatnya seperti `203.0.113.5:8080` atau `socks5://203.0.113.5:1080`. Anda juga dapat menekan **↑ Pilih file TXT**.
4. Pilih **Periksa** di sebelah kiri.
5. Ketik alamat situs yang boleh Anda periksa.
6. Tekan **Cari**. Baris di bawah menghitung proxy yang berfungsi.
7. Tekan **Salin** untuk mengambilnya, atau pilih **Proxy** di sebelah kiri untuk melihat kecepatan masing-masing.

![Halaman Sumber: daftar publik dalam kelompok, masing-masing dengan sakelar](../assets/screenshots/open/sources.webp)

## Proxy yang memalsukan situs

Beberapa proxy gratis menampilkan salinan palsu dari sebuah situs untuk membaca apa yang Anda ketik. Aplikasi mencarinya sendiri: setiap proxy yang membuka situs Anda diminta sertifikat dari dua situs terkenal. Proxy yang memberikan sertifikat palsu masuk ke **Gagal** dengan alasan “Memalsukan situs web: menampilkan sertifikat palsu”. Jangan gunakan proxy itu bahkan untuk situs tanpa kata sandi.

## Jika tidak berhasil

- **Proxy Anda memakai login dan kata sandi.** Daftar ini tidak menerimanya. Gunakan [Proxy sendiri](own-proxy.id.md) untuk terhubung melaluinya, atau [Proxy pribadi](../proxies/personal.md) untuk memeriksa banyak sekaligus.
- **Aplikasi berhenti di 20.** Di halaman **Periksa**, buka **Setelan lainnya**, lalu ketik jumlah proxy dalam daftar Anda di **Berhenti setelah menemukan**.
- **Tidak ada yang ditemukan.** Pilih **Proxy** di sebelah kiri, buka **Setelan lainnya**, lalu pilih **Gagal** untuk melihat alasannya. Jika baris tidak memiliki protokol, buka **Setelan lainnya** di **Sumber**, lalu centang **Coba HTTP, SOCKS4, dan SOCKS5 untuk alamat tanpa protokol**.
- **Ada alamat yang bukan milik Anda.** Aplikasi mengingat apa yang dikumpulkan sebelumnya.
- **Tidak semua sempat diperiksa.** Pemeriksaan cepat ini berhenti setelah tiga menit. Untuk daftar panjang, gunakan formulir lengkap di bawah **Setelan lainnya** pada halaman **Periksa**. [Panduan](../program/manual.en.md#check) menjelaskannya.
- **Nama di sebelah kiri berbeda.** **Lanjutan** sedang aktif. Tekan tombol itu di bagian atas untuk kembali ke tampilan sederhana yang dijelaskan halaman ini.

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
