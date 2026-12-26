---
layout: guide
lang: id
title: "Hanya situs yang disetujui yang bisa dibuka"
description: "Cari tahu apakah jaringan Anda hanya mengizinkan beberapa situs dibuka dan apa lagi yang bisa dicoba."
entrance: both
order: 3
---

# Hanya situs yang disetujui yang bisa dibuka

[English](allowed-sites-only.md)

Beberapa jaringan hanya membuka situs dari daftar yang disetujui, misalnya bank, situs pemerintah, dan beberapa perusahaan besar di negara Anda. Situs lainnya tidak merespons, begitu pula server biasa. Hal ini paling sering terjadi pada jaringan seluler.

**Tidak ada yang bisa menjanjikan cara untuk keluar dari jaringan seperti ini, termasuk aplikasi ini.** Semuanya bergantung pada operator dan wilayah, dan bisa berubah dalam sehari.

Jika semua situs kecuali beberapa situs ditutup untuk Anda, tidak seorang pun bisa keluar dari jaringan itu.

**Tombol yang diperlukan: Periksa apakah hanya situs yang diizinkan yang dapat dibuka di sini**

## Di ponsel Android

Aplikasi [Workbench VPN](phone-android.id.md) kami memeriksa jaringan ponsel itu sendiri. Anda tidak memerlukan komputer.

1. Matikan Wi-Fi dan VPN lain jika ada: sekarang ponsel menggunakan internet seluler.
2. Buka aplikasi dan ketuk **Lainnya**, lalu **Jaringan tertutup**.
3. Ketuk **Periksa**.
4. Baca jawabannya. Jawaban itu juga akan tetap terlihat di halaman utama.
   - **“Jaringan biasa.”** Ketuk **Beranda** lalu **Hubungkan**: cukup tekan tombol.
   - **“Di sini hanya situs yang disetujui yang bisa dibuka.”** Lanjutkan ke langkah 5.
   - **Tidak ada jawaban yang jelas.** Periksa secara manual: jika situs bank Anda terbuka, tetapi `wikipedia.org` dan `github.com` tidak, lanjutkan ke langkah 5.
5. Hubungkan ke jaringan lain, misalnya Wi-Fi rumah, lalu ketuk **Hubungkan**.
6. Tidak ada jaringan lain? Ketuk **Hubungkan** di sini. Aplikasi akan mencoba server yang sudah disimpan sebelumnya.

**Persiapkan sebelumnya.** Di halaman yang sama, Anda dapat melihat jumlah server dalam cadangan dan waktu pembaruannya. Tombol **Siapkan** mengumpulkan server sekaligus: lakukan ini di jaringan biasa. Aplikasi juga memperbaruinya sendiri: izinkan server gratis sekali dengan **Mengerti, hubungkan**, lalu sesekali buka aplikasi saat menggunakan Wi-Fi. Sekali sehari, aplikasi memperbarui cadangan hingga 100 server aktif jika tersedia daftar untuk jaringan seperti itu.

## Di komputer

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis di sini dalam bahasa Inggris, dengan artinya dalam tanda kurung.

1. Di ponsel, matikan Wi-Fi dan VPN apa pun, lalu aktifkan fitur berbagi internet (di iPhone, **Berbagi Internet Pribadi**). Hubungkan komputer ke fitur itu: sekarang komputer menggunakan internet seluler.
2. Buka Proxy Workbench dan pilih **Internet** di sebelah kiri. Belum punya aplikasinya? [Unduh](https://proxyworkbench.com/download.id.html) dan [buka dengan aman](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. Tekan **All ways and settings** (Semua cara dan setelan), lalu **Find out why a site does not open** (Cari tahu mengapa situs tidak bisa dibuka).
4. Tekan **Check whether only allowed sites open here** (Periksa apakah hanya situs yang diizinkan yang dapat dibuka di sini) dan baca jawabannya.
   - **“This network has no allowed list.”** (“Jaringan ini tidak memakai daftar situs yang diizinkan.”) Cukup tekan [satu tombol](connect.id.md).
   - **“Only sites from an allowed list open on this network now.”** (“Saat ini hanya situs dari daftar yang diizinkan yang bisa dibuka di jaringan ini.”) Lanjutkan ke langkah 5.
   - **Tidak ada jawaban yang jelas.** Saat ini aplikasi mengetahui situs yang disetujui di tiga negara. Di tempat lain, periksa secara manual: jika situs bank Anda terbuka, tetapi `wikipedia.org` dan `github.com` tidak, lanjutkan ke langkah 5.
5. Hubungkan ke jaringan lain, misalnya Wi-Fi rumah, lalu tekan **Connect** (Hubungkan). Internet rumah sering kali tidak memiliki daftar seperti itu.
6. Tidak ada jaringan lain? Tekan **Connect** (Hubungkan) di sini. Aplikasi akan mencoba server yang sudah disimpan sebelumnya.

<img src="../assets/screenshots/open/allowed-check.webp" alt="Jawaban pemeriksaan daftar situs yang diizinkan" width="440">

Punya iPhone dan tidak ada komputer di dekat Anda? Jika situs bank di ponsel terbuka, tetapi `wikipedia.org` dan `github.com` tidak, jaringan Anda mungkin menggunakan daftar seperti itu.

## Persiapkan selagi internet masih bisa diakses

Di jaringan seperti ini, tidak ada lagi yang bisa diunduh, jadi aplikasi di komputer menyimpan server terlebih dahulu.

1. Tekan **Connect** (Hubungkan) sekali dan izinkan server gratis dengan **Got it, connect** (Mengerti, hubungkan).
2. Sesekali biarkan aplikasi berjalan. Sekali sehari, aplikasi memperbarui cadangan hingga 200 server aktif dan menyimpannya di komputer Anda.
3. Bagikan cadangan itu kepada orang terdekat juga: [bagikan aplikasi tanpa internet](without-internet.id.md).

Selagi jaringan masih terbuka, tidak ada yang tahu server mana yang bisa diakses setelah jaringan ditutup. Beberapa bisa diakses, kadang tidak ada satu pun.

## Cara terakhir: server masuk milik sendiri

Anda menyewa dua server, satu di luar negeri dan satu di dalam negeri. Biaya sewanya perlu dibayar, dan setiap alamat yang tidak bisa diakses juga menambah biaya. Penyedia layanan server di dalam negeri mengetahui siapa yang menyewa server dan mungkin diwajibkan untuk memberi tahu pihak berwenang. Aturannya berbeda di setiap negara: cari tahu aturan di negara Anda terlebih dahulu. [Cara kerjanya](own-entry-server.id.md)

## Jika tidak berhasil

- **Pemeriksaan tidak memberikan jawaban yang jelas.** Untuk saat ini, hal itu biasa terjadi di sebagian besar negara: periksa secara manual seperti dijelaskan di atas. Jika tidak, tunggu beberapa menit lalu coba lagi. Pembatasan bisa muncul dan hilang.
- **Kemarin berhasil.** Daftarnya berubah. Coba jaringan lain sekali lagi.
- **Anda hanya perlu menelepon atau mengirim pesan.** Panggilan telepon biasa dan SMS tidak memerlukan internet.

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
