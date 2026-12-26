---
layout: guide
lang: id
title: "Cari proxy gratis yang berfungsi"
description: "Kumpulkan proxy gratis dari daftar terbuka dan simpan hanya yang membuka situs yang Anda perlukan."
entrance: proxies
order: 20
---

# Cari proxy gratis yang berfungsi

[English](find-free-proxies.md)

Proxy adalah komputer orang lain yang meneruskan permintaan Anda. Situs lalu melihat alamat komputer itu, bukan alamat Anda. Daftar terbuka berisi ribuan proxy gratis, dan sebagian besar sudah mati. Aplikasi mengujinya sampai menemukan cukup banyak yang berfungsi.

Aplikasi mulai dari daftar yang diperiksa beberapa jam lalu, lalu mengambil daftar terbuka lain jika daftar itu tidak ada. Dalam kedua kasus, aplikasi tetap menguji setiap proxy sekali lagi di perangkat Anda.

> **Hanya ingin membuka situs yang diblokir?** Lebih baik [tekan satu tombol](connect.id.md): itu lebih mudah dan lebih cepat.

Cara ini berfungsi di komputer dan [di ponsel Android](#di-ponsel-android).

**Tombol yang Anda perlukan: Find (Cari)**

## Yang perlu dilakukan

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis dalam bahasa Inggris dengan artinya dalam tanda kurung.

1. Buka Proxy Workbench, lalu pilih **Check** (Periksa) di sebelah kiri. Belum punya aplikasinya? [Unduh](https://proxyworkbench.com/download.id.html) dan [buka dengan aman](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Ketik situs yang harus dibuka oleh proxy, atau biarkan kosong. Periksa hanya situs yang boleh Anda periksa.
3. Tekan **Find** (Cari). Baris di bawah menghitung: **Found 7 / 20** (Ditemukan 7 / 20). Pencarian memerlukan waktu hingga tiga menit.
4. Tekan **Copy** (Salin). Alamat yang berfungsi kini berada di papan klip Anda, satu per baris.
5. Tempel salah satu alamat, atau seluruh daftar jika program Anda menerimanya, ke pengaturan proxy program itu. Atau biarkan aplikasi menggantinya sendiri: [Satu alamat untuk program saya](one-address.id.md).

![Aplikasi telah menemukan proxy yang berfungsi](../assets/screenshots/open/quick-start-found.webp)

## Di ponsel Android

1. Di [Workbench VPN](phone-android.id.md), ketuk **Lainnya**, lalu **Proxy gratis**.
2. Ketuk **Cari proxy**. Hasil pertama biasanya muncul dalam sepuluh detik. Pencarian berhenti saat mencapai 30 proxy, setelah empat menit, atau saat Anda meninggalkan halaman.
3. Perlu negara tertentu atau hanya **HTTP** atau **SOCKS5**? Pilih di atas daftar.
4. Ketuk proxy untuk menyalin alamatnya atau terhubung melaluinya. **Salin semua** menyalin seluruh daftar.

**Yang perlu diketahui.** Orang asing menjalankan proxy gratis: jangan pernah ketik kata sandi atau buka bank melaluinya.

## Jika tidak berhasil

- **Hanya sedikit atau tidak ada yang ditemukan.** Buka **More settings** (Pengaturan lain), kosongkan kolom **Countries** (Negara), centang **All enabled sources** (Semua sumber yang aktif), lalu tekan **Find** (Cari) lagi.
- **Tidak membuka Telegram atau YouTube.** Buka **More settings** (Pengaturan lain), pilih itu di **What do you need?** (Apa yang Anda perlukan?), lalu cari lagi.
- **Lambat, atau situs menganggap Anda robot.** Centang **Only fast** (Hanya cepat) atau **Only clean** (Hanya bersih) di bawah **Find** (Cari), lalu cari lagi. Pencarian lalu memakan waktu lebih lama.
- **“Service unavailable.” (Layanan tidak tersedia.)** Situsnya sendiri tidak menjawab atau meminta Anda menunggu. Periksa alamatnya dan coba lagi nanti.
- **Sejam lalu berfungsi, sekarang tidak.** Itu normal untuk proxy gratis. Periksa lagi tepat sebelum memakainya.
- **Ingin tahu mengapa proxy gagal.** Pilih **Proxies** (Proxy) di sebelah kiri, buka **More settings** (Pengaturan lain), lalu pilih **Failed** (Gagal).
- **Internet rumah melambat selama pencarian.** Banyak koneksi sekaligus membebani router kecil. Aplikasi melambat saat router menolaknya. Tunggu sampai pencarian selesai.
- **Nama di sebelah kiri berbeda.** **Advanced mode** (Mode lanjutan) sedang aktif. Tekan di bagian atas untuk kembali ke tampilan sederhana yang dijelaskan halaman ini.

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
