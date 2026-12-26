---
layout: guide
lang: id
title: "Periksa kecepatan dan alamat"
description: "Satu tombol menunjukkan seberapa cepat server, bagaimana situs melihat alamatnya, dan apakah ada lalu lintas yang keluar di luar VPN."
entrance: open
order: 13
---

# Periksa kecepatan dan alamat

[English](check-connection.md)

Sudah terhubung dan ingin tahu apakah servernya bagus? Satu tombol menjawab tiga pertanyaan: apakah cepat, apakah situs menyukai alamatnya, dan apakah ada yang keluar tanpa melalui VPN.

**Tombol yang Anda perlukan: Speed and cleanliness (Kecepatan dan kebersihan)**

## Di komputer

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis dalam bahasa Inggris dengan artinya dalam tanda kurung.

1. Buka Proxy Workbench, lalu pilih **Internet** di sebelah kiri. Belum punya aplikasinya? [Unduh](https://proxyworkbench.com/download.id.html) dan [buka dengan aman](../program/download-warnings.md#if-your-system-warns-about-a-download). Tekan **Connect** (Hubungkan).
2. Tekan **Speed and cleanliness** (Kecepatan dan kebersihan). Tiga kartu terisi satu per satu, biasanya dalam setengah menit.
3. Hasil salah satu kartu buruk? Tekan **Another server** (Server lain) di kartu itu. Aplikasi berpindah ke server berikutnya dan memeriksa lagi.

<img src="../assets/screenshots/open/speed-check.webp" alt="Tiga kartu: kecepatan, alamat bersih, kebocoran" width="440">

## Di ponsel Android

1. Di [Workbench VPN](phone-android.id.md), tunggu sampai muncul **Terhubung**, lalu ketuk **Lainnya** dan **Kecepatan dan alamat**. Kartu lalu lintas di halaman utama membuka halaman yang sama.
2. Ketuk **Periksa**. Proses ini memerlukan sekitar setengah menit dan hingga 25 MB. Di data seluler, aplikasi akan bertanya dulu.
3. Hasilnya buruk? Ketuk **Server lain**, lalu pilih negara atau server lain.

## Arti kata-katanya

- **Kecepatan.** Kata terbaik cukup untuk video 4K, **Baik** untuk video HD, **Lambat** hanya untuk situs dan pesan.
- **Alamat bersih.** Apakah alamat server masuk daftar hitam, dan apakah situs menganggapnya VPN? Dengan server gratis, hal ini sering terjadi: ChatGPT dan toko daring mungkin meminta Anda membuktikan bahwa Anda bukan robot. Masuk daftar hitam? Ambil server lain.
- **Kebocoran.** Apakah situs dapat melihat alamat asli Anda di luar VPN? **Ada kebocoran**: hubungkan ulang. Masih muncul? Ambil server lain.
- **Tidak dapat diketahui, tidak jelas, belum diperiksa.** Ini bukan kesalahan server: ada layanan yang tidak merespons, atau dua layanan memberi hasil berbeda. Coba lagi nanti.

**Yang perlu diketahui.** Alamat yang bersih tidak membuat orang asing menjadi jujur: jangan masukkan kata sandi atau buka perbankan melalui server gratis. Aplikasi menanyakan alamat server ke layanan luar. Layanan mana saja dijelaskan di halaman [Privasi](../privacy.md).

## Jika tidak berhasil

- **Semuanya lambat, apa pun server yang dipilih.** Putuskan koneksi, lalu periksa sekali lagi. Aplikasi akan mengukur internet biasa Anda.
- **Situs menolak meskipun alamatnya bersih.** Situs itu mungkin menolak semua alamat pusat data. [Proxy sendiri](own-proxy.id.md) dengan alamat rumahan lebih sering berhasil.
- **Panggilan di peramban.** Pemeriksaan di ponsel tidak dapat melihat kebocoran di dalam peramban. Pemeriksaan di komputer hanya memeriksa peramban tempat Anda membukanya.

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
