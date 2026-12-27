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

**Tombol yang Anda perlukan: Find (Cari)**

## Yang perlu dilakukan

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis dalam bahasa Inggris dengan artinya dalam tanda kurung.

1. Buka Proxy Workbench, lalu pilih **Sources** (Sumber) di sebelah kiri. Belum punya aplikasinya? [Unduh](https://proxyworkbench.com/download.id.html) dan [buka dengan aman](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Nonaktifkan **All public lists** (Semua daftar publik). Sekarang aplikasi tidak menambahkan apa pun dari daftar terbuka.
3. Buka **More settings** (Pengaturan lain). Di bawah **Add your own list** (Tambahkan daftar sendiri), tempel proxy Anda, satu per baris. Formatnya seperti `203.0.113.5:8080` atau `socks5://203.0.113.5:1080`. Anda juga dapat menekan **↑ Choose TXT file** (↑ Pilih file TXT).
4. Pilih **Check** (Periksa) di sebelah kiri.
5. Ketik alamat situs yang boleh Anda periksa.
6. Tekan **Find** (Cari). Baris di bawah menghitung proxy yang berfungsi.
7. Tekan **Copy** (Salin) untuk mengambilnya, atau pilih **Proxies** (Proxy) di sebelah kiri untuk melihat kecepatan masing-masing.

![Halaman Sources: daftar publik dalam kelompok, masing-masing dengan sakelar](../assets/screenshots/open/sources.webp)

## Proxy yang memalsukan situs

Beberapa proxy gratis menampilkan salinan palsu dari sebuah situs untuk membaca apa yang Anda ketik. Aplikasi mencarinya sendiri: setiap proxy yang membuka situs Anda diminta sertifikat dari dua situs terkenal. Proxy yang memberikan sertifikat palsu masuk ke **Failed** (Gagal) dengan alasan “Forges websites: shows a false certificate” (Memalsukan situs web: menampilkan sertifikat palsu). Jangan gunakan proxy itu bahkan untuk situs tanpa kata sandi.

## Jika tidak berhasil

- **Proxy Anda memakai login dan kata sandi.** Daftar ini tidak menerimanya. Gunakan [Proxy sendiri](own-proxy.id.md) untuk terhubung melaluinya, atau [Proxy pribadi](../proxies/personal.md) untuk memeriksa banyak sekaligus.
- **Aplikasi berhenti di 20.** Di halaman **Check** (Periksa), buka **More settings** (Pengaturan lain), lalu ketik di **Stop after finding** (Berhenti setelah menemukan) jumlah proxy dalam daftar Anda.
- **Tidak ada yang ditemukan.** Pilih **Proxies** (Proxy) di sebelah kiri, buka **More settings** (Pengaturan lain), lalu pilih **Failed** (Gagal) untuk melihat alasannya. Jika baris tidak memiliki protokol, buka **More settings** (Pengaturan lain) di **Sources** (Sumber), lalu centang **Try HTTP, SOCKS4 and SOCKS5 for addresses without a protocol** (Coba HTTP, SOCKS4, dan SOCKS5 untuk alamat tanpa protokol).
- **Ada alamat yang bukan milik Anda.** Aplikasi mengingat apa yang dikumpulkan sebelumnya.
- **Tidak semua sempat diperiksa.** Pemeriksaan cepat ini berhenti setelah tiga menit. Untuk daftar panjang, gunakan formulir lengkap di bawah **More settings** (Pengaturan lain) pada halaman **Check** (Periksa). [Panduan](../program/manual.en.md#check) menjelaskannya.
- **Nama di sebelah kiri berbeda.** **Advanced mode** (Mode lanjutan) sedang aktif. Tekan di bagian atas untuk kembali ke tampilan sederhana yang dijelaskan halaman ini.

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
