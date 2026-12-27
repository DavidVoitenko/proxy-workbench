---
layout: guide
lang: id
title: "Tidak berfungsi: apa yang harus dilakukan"
description: "Cari pesan yang ditampilkan aplikasi dan ketahui tombol yang harus ditekan."
entrance: both
order: 1
---

# Tidak berfungsi: apa yang harus dilakukan

[English](it-does-not-work.md)

**iPhone / iPad**. Periksa profil terpilih dan sakelar VPN di sing-box. Jika pintasan gagal, mulai VPN di sana. Segarkan daftar server, coba negara lain, lalu periksa lagi. [Cara kerja kontrol](iphone-auto-switch.id.md) · [Tanpa aplikasi atau App Store](iphone-built-in-vpn.id.md)

Di komputer, pilih **Internet** di sebelah kiri, lalu lihat baris besar. Baris itu menjelaskan apa yang terjadi. Di ponsel Android, mulai dari [Apakah semuanya baik-baik saja](#apakah-semuanya-baik-baik-saja). Tidak ada **Internet** di sebelah kiri? Unduh versi 4.0.0 atau yang lebih baru dari [halaman unduhan](https://proxyworkbench.com/download.id.html).

Program komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Baris besarnya terlihat seperti ini: **Not connected** (Tidak terhubung), **Looking for a server** (Mencari server), **You are connected** (Terhubung), **On, without a server** (Aktif, tanpa server), **Weak connection** (Koneksi lemah), **Not yet** (Belum berhasil), **No internet** (Tidak ada koneksi). Tombol dan teks lainnya: **Try again** (Coba lagi), **All ways and settings** (Semua cara dan setelan), **Find out why a site does not open** (Cari tahu alasan situs tidak terbuka), **For experienced people** (Untuk pengguna berpengalaman), **My servers** (Server saya), **Check all** (Periksa semua), **Does not work** (Tidak berfungsi), **Connect** (Hubungkan), **Disconnect** (Putuskan), **Details** (Detail), **Restore the settings** (Pulihkan setelan), **How it works** (Cara kerja), **It did not work? Write to us** (Tidak berhasil? Hubungi kami), **Copy and open Telegram** (Salin dan buka Telegram), **Copy and open GitHub** (Salin dan buka GitHub), **Only copy** (Salin saja).

**Tombol yang diperlukan: Coba lagi**

## Apa isi baris itu

| Yang terlihat | Yang harus dilakukan |
| --- | --- |
| **Tidak terhubung** | Tekan tombol bulat besar. |
| **Mencari server** selama lebih dari tiga menit | Tekan tombol untuk berhenti, lalu tekan lagi. |
| **Terhubung** atau **Aktif, tanpa server**, tetapi situs tetap tidak terbuka | Muat ulang halaman. Masih tidak terbuka? Tekan **Semua cara dan setelan**, lalu **Cari tahu alasan situs tidak terbuka**, kemudian [masukkan alamatnya](site-does-not-open.id.md). |
| **Koneksi lemah** | Tunggu sebentar. Aplikasi sedang mencari server lain. |
| **Belum berhasil** | Tekan **Coba lagi**, lalu coba jaringan Wi-Fi lain atau hotspot ponsel. |
| **Tidak ada koneksi** | Periksa Wi-Fi atau kabel. Aplikasi tidak dapat membantu tanpa koneksi internet. |

## Proxy pribadi Anda tidak merespons

1. Tekan **Semua cara dan setelan**, lalu **Untuk pengguna berpengalaman** dan **Server saya**.
2. Tekan **Periksa semua**. Proxy atau server yang berfungsi akan menampilkan angka, misalnya **84 md**.
3. Semuanya menampilkan **Tidak berfungsi**? Minta proxy lain kepada penjual. Atau hapus semuanya, kembali ke **Internet**, lalu tekan **Hubungkan**: aplikasi akan mencari server gratis.

<!-- screenshot: ../assets/screenshots/open/keys-checked.png | alt: Daftar server setelah diperiksa, dengan waktu respons dan tanda Tidak berfungsi -->

## Koneksi internet benar-benar terputus

Ambil foto bagian ini sekarang: tanpa internet, Anda tidak dapat membukanya.

1. Jalankan Proxy Workbench dan pilih **Internet**. Apakah tertulis bahwa setelan jaringan komputer belum dipulihkan? Tekan **Detail**, lalu **Pulihkan setelan**. Jika tombol besar bertuliskan **Putuskan**, tekan tombol itu.
2. Aplikasi tidak dapat dimulai? Matikan proxy secara manual.
   - **Windows:** buka **Setelan → Jaringan & internet → Proxy** dan cari **Penyiapan proxy manual**. Di Windows 11, tekan tombol di samping **Gunakan server proxy**, matikan sakelar, lalu tekan **Simpan**. Di Windows 10, matikan **Gunakan server proxy**.
   - **Mac:** buka **Setelan Sistem → Jaringan**, pilih koneksi Anda, lalu **Detail → Proxy**. Matikan **Proxy web (HTTP)** dan **Proxy web aman (HTTPS)**, lalu tekan **Oke**.

## Apakah semuanya baik-baik saja

Di aplikasi Android, buka **Lainnya**, lalu **Bantuan**, dan ketuk baris pertama **Apakah semuanya baik-baik saja**. Baris yang sama juga muncul setelah koneksi gagal, di bagian **Cara lain**.

1. Ketuk **Periksa**.
2. Tunggu beberapa detik. Aplikasi memeriksa internet, setelan ponsel, daftar server dan VPN, lalu memberi tahu apa yang harus diperbaiki terlebih dahulu.
3. Setiap baris menampilkan status dan, jika aplikasi dapat membantu, satu tombol. Di bagian bawah ada satu petunjuk singkat tentang tindakan pertama.
4. Jika ingin menghubungi pengelola proyek, ketuk **Salin laporan**. Teksnya tidak memuat alamat, nama jaringan, situs, atau aplikasi.

Jika Anda menyembunyikan alamat atau menggunakan Perlindungan Ganda, pemeriksaan jaringan langsung dilewati kecuali Anda menyetujuinya.

## Bertanya kepada orang lain

1. Di komputer, tekan **It did not work? Write to us** (Tidak berhasil? Hubungi kami) pada kartu galat, di pemeriksaan koneksi, atau di **How it works** (Cara kerja). Di ponsel Android, ketuk **Tidak berhasil? Hubungi kami** pada kartu **Belum bisa terhubung** atau di **Lainnya**.
2. Tulis apa yang ingin Anda buka dan apa yang terjadi. Jangan sertakan kata sandi, kunci, atau alamat pribadi. Baca teks yang sudah disiapkan di bawah catatan Anda.
3. Pilih **Salin dan buka Telegram** (tidak memerlukan akun GitHub) atau **Salin dan buka GitHub**, lalu tempel teks itu ke obrolan atau diskusi baru. Jika keduanya sedang diblokir, pilih **Salin saja** dan kirim nanti. Aplikasi tidak mengirim apa pun dengan sendirinya.

## Jika masih belum berfungsi

- **Sistem tidak mengizinkan Anda membuka aplikasi.** Lihat [cara membukanya dengan aman](../program/download-warnings.md#if-your-system-warns-about-a-download).
- **Terhubung, tetapi tidak ada yang terbuka.** [Lima alasan secara berurutan](connected-but-nothing-opens.id.md).
- **VPN lain mengganggu.** [Matikan atau hapus VPN itu](turn-off-vpn.id.md).
- **Tagihan VPN?** [Cara membatalkannya](cancel-vpn-subscription.id.md).
- **Proxy terlalu sedikit.** Lihat [Cari proxy gratis yang berfungsi](find-free-proxies.id.md).
- **Aplikasi di ponsel tidak berfungsi.** Lihat [Android](phone-android.id.md#jika-tidak-berhasil) atau [iPhone](phone-iphone.id.md#jika-tidak-berhasil).

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
