---
layout: guide
lang: id
title: "Buka situs yang diblokir di ponsel Android"
description: "Instal satu aplikasi dan ketuk satu tombol. Anda tidak perlu komputer atau akun."
entrance: open
order: 2
---

# Buka situs yang diblokir di ponsel Android

[English](phone-android.md)

Ponsel memiliki aplikasi gratisnya sendiri, Workbench VPN. Anda tidak perlu komputer atau akun. Aplikasi ini dibuat untuk ponsel dengan Android 10 atau versi lebih baru.

**Tombol yang Anda perlukan: Hubungkan**

## Yang perlu dilakukan

1. Di ponsel, buka [halaman unduhan](https://davidvoitenko.github.io/proxy-workbench/download.id.html) lalu ketuk file Android, `.apk`. Ambil file hanya dari sana, jangan dari obrolan.
2. Buka file. Android akan bertanya apakah peramban boleh menginstal aplikasi. Izinkan, lalu ketuk **Instal**.
3. Buka **Workbench VPN**, ketuk **Mulai**, lalu **Hubungkan** dan **Mengerti, hubungkan**. Untuk menggunakan koneksi tanpa server gratis, ketuk **Tanpa server milik orang lain**.
4. Android memperingatkan bahwa aplikasi dapat memantau lalu lintas Anda. Peringatan itu muncul untuk setiap aplikasi VPN karena semua lalu lintas melewatinya. Pemilik server gratis dapat melihat situs yang Anda buka. Jika Anda tidak keberatan, setujui.
5. Saat melihat **Terhubung**, buka situs yang sebelumnya tidak bisa dibuka.

<img src="../assets/screenshots/open/android-on.webp" alt="Workbench VPN di ponsel: Terhubung, negara, dan kecepatan" width="260">

**Yang perlu diketahui.** Server gratis milik orang yang tidak Anda kenal, dan pemiliknya dapat melihat situs yang Anda buka. Server ini cocok untuk membuka situs dan menonton video, tetapi sebaiknya jangan gunakan untuk kata sandi dan urusan bank. Saat aplikasi terhubung tanpa server, penyedia internet Anda tetap melihat situs yang Anda buka.

## Kemampuan lain aplikasi

<p><img src="../assets/screenshots/open/android-countries.webp" alt="Halaman Negara: Tercepat dan daftar, bilah menunjukkan seberapa cepat setiap negara merespons" width="260"> <img src="../assets/screenshots/open/android-own-proxy.webp" alt="Halaman Server atau proxy saya dengan tombol Periksa dan hubungkan" width="260"></p>

- **Negara lain.** Ketuk **Negara** di bagian bawah, lalu pilih. Saat pertama dibuka, pilihan yang digunakan adalah **Tercepat**. [Info selengkapnya](choose-country.id.md)
- **Untuk apa.** Ketuk **Untuk apa: semua** di bawah negara pada halaman utama, lalu pilih **Semua**, **Video** (utamakan kecepatan unduh dan server yang lebih awet), **Panggilan** (mendukung UDP, dengan jeda singkat dan stabil), **Permainan** (jeda sesingkat mungkin dan UDP) atau **AI** (menggunakan layanan yang dipilih di **Untuk layanan AI**). Pemeriksaan singkat membandingkan kandidat teratas; pada data seluler, pemeriksaan kecepatan video paling besar 1 MB per server dan menunggu Anda mengetuknya. Pilihan Anda diingat dan tetap digunakan saat aplikasi mengganti server, tanpa mengurangi perlindungan atau mengubah negara. Jika tidak ada yang cocok, aplikasi tetap terhubung seperti biasa dan memberi tahu Anda.
- **Apakah server ini bagus?** Ketuk **Lainnya → Kecepatan dan alamat**, lalu **Periksa**. [Arti istilahnya](check-connection.md)
- **Situs yang bisa dibuka melalui server ini.** Ketuk **Lainnya**, lalu **Yang bisa dibuka**. Aplikasi memeriksa YouTube, Telegram, Instagram, layanan AI, dan lainnya. Ketuk salah satu yang tidak bisa dibuka, lalu aplikasi akan mencari server yang bisa membukanya.
- **Perlindungan.** Ketuk **Lainnya**, lalu **Perlindungan**. Pilih **Standar** (satu server), **Tertutup** (server dengan Cloudflare WARP di belakangnya, sehingga pemilik server tidak melihat situs yang Anda buka dan Cloudflare tidak melihat alamat Anda) atau **Ganda** (dua server di dua negara). [Info selengkapnya](../vpn/double-protection.md)
- **Jaringan yang hanya membuka situs yang disetujui.** Ketuk **Lainnya**, lalu **Jaringan tertutup**. Anda dapat melihat apakah jaringan ini termasuk jenis tersebut dan apakah cadangan server sudah siap. [Info selengkapnya](allowed-sites-only.id.md)
- **Bagikan ke TV atau konsol.** Ketuk **Lainnya**, lalu **Bagikan VPN** untuk membagikan VPN ponsel melalui Wi-Fi atau hotspot ke PlayStation, Switch, atau TV yang memiliki menu proxy. [Info selengkapnya](tv-console-router.md)
- **Biarkan aplikasi bank terhubung langsung.** Ketuk **Lainnya**, lalu **Aplikasi yang menggunakan VPN**, kemudian nonaktifkan VPN untuk aplikasi bank di daftar.
- **Permainan dan panggilan.** Ketuk **Lainnya**, lalu **Permainan dan panggilan**. Anda dapat melihat waktu respons dan paket yang hilang untuk panggilan dan permainan, mencari server dengan jeda lebih singkat dan lebih sedikit paket yang hilang, serta mengizinkan hanya permainan tertentu menggunakan VPN. VPN jarang mengurangi ping, tetapi membantu saat permainan atau servernya diblokir.
- **Proxy sendiri.** Ketuk **Lainnya**, lalu **Server atau proxy saya**. Tempel baris dari penjual, lalu ketuk **Periksa dan hubungkan**. [Info selengkapnya](own-proxy.md)
- **ChatGPT dan layanan AI lainnya.** Ketuk **Lainnya**, lalu **Untuk layanan AI**. Pilih layanan yang Anda perlukan, lalu aplikasi akan mencari server yang dapat membukanya. [Info selengkapnya](ai-services.md)
- **Aktif otomatis.** Ketuk **Lainnya**, lalu **Aktifkan otomatis**. Halaman ini menunjukkan tiga langkah di setelan Android.
- **Aktif di Wi-Fi asing.** Di **Lainnya → Aktifkan otomatis → Aktifkan di Wi-Fi asing** (nonaktif secara bawaan), VPN terhubung otomatis di setiap Wi-Fi yang tidak ditandai sebagai **Ini jaringan rumah**, dengan negara, perlindungan, dan situs terakhir yang dipilih. Jaringan seluler memiliki sakelarnya sendiri. Jaringan dikenali tanpa izin lokasi atau nama Wi-Fi, jadi tandai lagi **Ini jaringan rumah** jika router diganti. VPN yang dimatikan secara manual tetap mati sampai jaringan berubah, dan Wi-Fi dengan halaman masuk menunggu sampai Anda masuk. Saat aplikasi ditutup, VPN selalu aktif Android lebih andal; tanpa batasan baterai, aplikasi juga dapat dimulai di latar belakang. Jika Android mencegahnya, notifikasi dengan satu tombol **Hubungkan** akan muncul.
- **Jeda dan matikan otomatis.** Saat terhubung, ketuk **Jeda** untuk mematikan VPN selama 5 menit, 15 menit, atau 1 jam lalu mengaktifkannya kembali secara otomatis. Anda juga dapat memilih **Matikan dalam satu jam**.
- **Tombol di notifikasi.** Saat terhubung, notifikasi memiliki tombol **Putuskan**, **Server lain**, dan **Jeda** (15 menit). Di ponsel yang terkunci, **Putuskan** dan **Jeda** memerlukan PIN atau sidik jari (Android 12 dan yang lebih baru).
- **Tombol di layar utama.** Tambahkan tombol 2x1 melalui **Lainnya → Aktifkan otomatis → Tambahkan tombol ke layar utama** untuk melihat status dan mengaktifkan atau mematikan VPN.
- **Negara terbaru.** Di halaman utama, ketuk salah satu dari tiga bendera negara terakhir untuk terhubung ke sana. Tekan lama untuk menghapusnya.
- **Bagikan aplikasi kepada orang di dekat Anda.** Ketuk **Lainnya**, lalu **Bagikan aplikasi**. Ponsel penerima perlu internet untuk membuka kode. Tanpa internet, ketuk **GitHub tidak bisa dibuka?** di halaman yang sama, lalu ketuk **Bagikan melalui Wi-Fi** atau **Kirim sebagai file**.
- **Pindah ke ponsel lain.** Ketuk **Lainnya**, lalu **Pindah ke ponsel lain** (atau **Aplikasi ini sudah ada** di halaman pertama setelah memasang aplikasi di ponsel baru). Lihat di bawah.
- **Selalu sembunyikan alamat.** Ketuk **Lainnya → Untuk pengguna berpengalaman → Situs mana yang menggunakan VPN**, lalu aktifkan **Selalu sembunyikan alamat saya**. Setelah itu, situs hanya terbuka melalui server. Jika Android menutup aplikasi sendiri, situs dapat melihat alamat Anda lagi. **Blokir koneksi tanpa VPN** di setelan VPN Android mencegahnya.
- **Apakah semuanya baik-baik saja.** Ketuk **Lainnya → Bantuan → Apakah semuanya baik-baik saja** untuk memeriksa ponsel, jaringan, dan aplikasi dengan sekali ketuk, lalu menyalin laporan tanpa data pribadi. [Info selengkapnya](it-does-not-work.id.md#apakah-semuanya-baik-baik-saja)
- **Dapatkan versi baru.** Aplikasi memperbarui dirinya sendiri. Terkadang Android meminta konfirmasi. Semua pengaturannya ada di **Lainnya → Untuk pengguna berpengalaman → Perbarui** (dan **Lainnya → Perbarui** saat pembaruan tersedia).
- **Proxy gratis untuk aplikasi lain.** Ketuk **Lainnya**, lalu **Proxy gratis**. [Info selengkapnya](find-free-proxies.md#on-an-android-phone)
- **Aplikasi yang tidak mencolok.** Di **Lainnya → Aplikasi yang tidak mencolok**, Anda dapat memilih ikon dan nama netral di layar utama (Kalkulator, Catatan, Cuaca, atau Jam), mengaktifkan kunci dengan PIN, pola, sidik jari, atau wajah, atau mengetuk **Hapus semua** untuk menghapus data tersimpan dan menutup aplikasi. Android tetap menampilkan nama asli di setelan Android, ikon VPN di bilah status saat terhubung, dan notifikasi sistem yang diwajibkan.
- **Bahasa Anda.** Aplikasi mendukung 24 bahasa dan mengikuti bahasa ponsel. **Lainnya → Bahasa dan tema** hanya mengubah bahasa aplikasi.

**Setelah instalasi.** Cabut izin dari langkah 2: di setelan ponsel, cari “aplikasi tidak dikenal”, pilih peramban Anda, lalu nonaktifkan izinnya.

**Yang dapat dilakukan aplikasi.** Kamera: hanya untuk memindai kode, dan Android akan meminta izin terlebih dahulu. Kunci ponsel: hanya saat Anda mengaktifkan kunci aplikasi. Menginstal aplikasi: hanya untuk pembaruannya sendiri. Aplikasi tidak meminta akses ke kontak, lokasi, file, atau pesan.

## Pindah ke ponsel lain

Dalam satu langkah, Anda dapat memindahkan server sendiri beserta namanya, negara dan tingkat perlindungan pilihan, server berbintang dan tersembunyi, aturan aplikasi dan situs, penggantian server otomatis, bahasa, dan tema. Daftar publik, hasil pemeriksaan, catatan, dan pendaftaran perangkat (termasuk Cloudflare) tetap di ponsel lama.

1. Di ponsel lama, buka **Lainnya → Pindah ke ponsel lain** (juga ada di **Lainnya → Bantuan**), ketuk **Kirim dari ponsel ini**, lalu pilih **Kode di layar**, **File**, atau **Melalui Wi-Fi tanpa internet**. Aplikasi membuat frasa sekali pakai dan hanya menampilkannya sekali.
2. Di ponsel baru, ketuk **Aplikasi ini sudah ada** di halaman pertama (atau buka **Lainnya → Pindah ke ponsel lain → Pindahkan ke ponsel ini**), lalu pindai kode atau buka file dan masukkan frasa tersebut.
3. Baca apa yang akan diterima, lalu pilih **Ganti semua isi ponsel ini** atau **Tambahkan ke yang ada**. Tidak ada yang tersambung sendiri setelah dipindahkan.

Jangan pernah mengirim file bersama frasanya. Aplikasi ponsel versi lama akan menolak kode pemindahan yang lebih baru dengan sopan. File `.pwopen` yang sama juga dapat dibuka di program komputer: server sendiri akan diimpor dan setelan ponsel tidak disertakan tanpa menimbulkan kesalahan.

## Jika tidak berhasil

- **Ponsel memperingatkan tentang file.** “Pengembang tidak dikenal” adalah peringatan biasa untuk aplikasi dari luar toko aplikasi. Jika ponsel menyebut virus atau mengatakan aplikasi berbahaya, berhenti dan jangan matikan perlindungan.
- **File tidak bisa diinstal.** Di setelan, buka **Tentang ponsel** dan cari tahu apakah Android 10 atau versi lebih baru sudah terpasang.
- **“Belum bisa terhubung”.** Ketuk **Coba lagi**. Jika ada tombol **Pilih jaringan lain**, coba ketuk tombol itu.
- **Satu situs tidak bisa dibuka.** Ketuk **Lainnya**, lalu **Situs tidak bisa dibuka?** Ketik alamatnya.
- **VPN lain sedang aktif.** Android hanya mengizinkan satu VPN. Matikan VPN lainnya.
- **Hanya beberapa situs yang bisa dibuka, misalnya bank.** Baca [Hanya situs yang disetujui yang bisa dibuka](allowed-sites-only.id.md).

## Untuk pengguna berpengalaman

- **Ganti alamat otomatis.** Di **Lainnya → Untuk pengguna berpengalaman → Ganti alamat otomatis**, pilih setiap 10, 30, atau 60 menit. Aplikasi mencari server lain sambil tetap terhubung dan hanya berpindah jika server itu berfungsi.
- **Server sendiri.** Kolom di **Lainnya → Server atau proxy saya** juga menerima tautannya, misalnya `vless://…`. [Server sendiri](i-have-a-key.md)
- **Server Anda dari komputer.** Di komputer, tekan **All ways and settings** (Semua cara dan setelan), lalu **Connect a phone, a TV, a console or a router** (Hubungkan ponsel, TV, konsol, atau router), pilih **Android**, dan arahkan kamera ke kode agar aplikasi dikirimkan. Tekan **The app is installed** (Aplikasi sudah terinstal). Pindai kode berikutnya, yang berisi server Anda, langsung di aplikasi: **Lainnya → Server atau proxy saya → Pindai kode QR**.

Ada yang tidak berfungsi? Tanyakan kepada AI atau [hubungi proyek](https://github.com/DavidVoitenko/proxy-workbench/discussions).
