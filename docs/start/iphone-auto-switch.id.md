---
layout: guide
lang: id
title: "VPN di iPhone yang mengganti server sendiri"
description: "Cukup tambahkan profil satu kali ke aplikasi gratis. Setelah itu, daftar server diperbarui otomatis dan aplikasi akan beralih sendiri ke server yang aktif."
entrance: open
order: 14.05
---

# VPN di iPhone yang mengganti server sendiri

[English](iphone-auto-switch.md)

Server gratis bisa berhenti merespons kapan saja. Tambahkan profil kami yang berisi hingga 48 server teruji. Aplikasi akan memeriksa server tersebut dan beralih ke salah satu yang aktif. Profil juga diperbarui otomatis.

## [QR · Ponsel dan perangkat lain](phone-iphone.id.md)

**Ponsel dan perangkat lain → iPhone dan Apple TV → VPN dengan pergantian server otomatis**

Instal aplikasi sing-box gratis di iPhone atau iPad. Di aplikasi, pilih New Profile → Scan QR Code. Simpan profil dan izinkan penggunaan VPN. Di Mac, tempel tautan ke profil baru berjenis Remote di sing-box.

## Yang harus dilakukan

Buka [halaman VPN iPhone](https://proxyworkbench.com/iphone.id.html) di Safari.

1. Ketuk **Instal sing-box dari App Store**. Jika aplikasi sudah terinstal, lanjutkan ke langkah berikutnya.
2. Biarkan **Semua negara** terpilih atau ketuk **Pilih negara**. Ketuk **Tambahkan ke sing-box**, lalu **Buka** dan konfirmasikan impor. Di sing-box, ketuk **Import**, lalu **Create**.
3. Saat pertama kali, ketuk **Install Network Extension** di sing-box, lalu **Izinkan**, dan masukkan kode sandi iPhone Anda. Pilih profil baru dan ketuk ▶︎. Di halaman penyiapan, ketuk **Periksa VPN**.

Ingin memilih negara untuk setiap situs atau memblokir iklan? Pada langkah 2 biarkan **Semua negara** dan centang **Profil dengan kontrol**. Opsi ini awalnya mati. Halaman memeriksa daftar di GitHub. Jika profil tidak ada, profil biasa tetap terpilih. Hapus centang untuk kembali ke profil biasa.

Anda juga bisa memilih Karing, Hiddify, atau Clash Mi. Tombol akan menampilkan nama aplikasi. Profil dengan kontrol tersedia untuk sing-box dan Clash Mi.

## Mengubah setelan dalam satu profil

Buka **Groups** di sing-box 1.14 atau grup proxy di Clash Mi. Profil biasa di alamat lama tetap sama. Profil dengan kontrol memeriksa server tambahan dan mengunduh daftar iklan dari GitHub lewat VPN. Peluncuran pertama bisa gagal jika daftar tidak tersedia.

- **Negara** awalnya **Tercepat**. Setiap bendera mewakili setidaknya dua server di negara itu. Aplikasi memilih di antaranya. Nama negara kini menggunakan bahasa profil. Jika kode negara lama kembali ke **Tercepat** setelah pembaruan, pilih negara berdasarkan nama. Grup situs mungkin kembali ke **Seperti lainnya**.
- **Situs** memiliki grup terpisah untuk YouTube, Instagram dan Facebook, TikTok, X, Telegram, ChatGPT dan AI lain, film dan video, musik, serta gim. Pilih negara atau kembali ke **Seperti lainnya**.
- **Iklan dan pelacakan** awalnya **Tampilkan**. Pilih **Blokir** untuk menghentikan koneksi ke alamat dalam daftar. Iklan di dalam video mungkin tetap diputar.
- **Bank dan toko** awalnya **Lewat VPN**. Jika memilih **Langsung** di sini atau di grup situs, situs tersebut melihat IP Anda. Daftar hanya mencakup nama situs yang dikenal. Alamat lain dan aplikasi yang terhubung lewat IP tetap memakai VPN.
- **Perlindungan ganda** awalnya nonaktif. Gunakan **Mode** di dasbor sing-box atau grup Perlindungan ganda di Clash Mi. Saat fitur ini aktif, koneksi baru melewati dua server di dua negara berbeda. Pilihan negara dan pengecualian untuk koneksi langsung tidak berlaku sementara. Di sing-box, pemblokiran iklan juga berhenti sementara. Jika tidak ada pasangan server yang sesuai, situs harus menunggu. Kami mencari tanda bahwa kedua server mungkin dimiliki pihak yang sama, tetapi tidak dapat memastikan siapa pemilik tiap server.

Setelah mengganti mode, tutup koneksi yang ada dan buka situs kembali. Untuk memulihkan setelan awal, matikan perlindungan ganda dan pilih opsi pertama tiap grup. Untuk menghentikan pemeriksaan tambahan serta unduhan daftar, beralih ke profil biasa.

## Agar VPN menyala sendiri

Di sing-box, buka **Settings** → **On Demand Rules** dan pilih **Always On**. iPhone akan menyalakan VPN kembali saat bangun dari mode tidur atau saat berpindah jaringan. Lihat [VPN yang menyala sendiri](iphone-auto-vpn.id.md).

## Perlu diketahui

- Jika server terputus saat VPN aktif, situs harus menunggu. Ini tidak berlaku untuk situs yang sengaja Anda atur ke Langsung.
- Printer dan TV di Wi-Fi masih bisa dipakai.
- Server dijalankan oleh orang yang tidak Anda kenal dan mereka bisa melihat situs yang Anda buka. Jangan masukkan kata sandi atau buka situs bank lewat server ini. Aplikasinya dibuat oleh pihak lain.

## Jika tidak berhasil

- **Negaranya masih sama?** Server mungkin ada di negara Anda. Periksa profil dan sakelar VPN di sing-box. Pilih negara lain dan ketuk **Periksa VPN** lagi.
- **Sedang offline?** Hubungkan ke Wi-Fi atau nyalakan data seluler, lalu ketuk **Periksa VPN**.
- **Daftar sudah lebih dari sehari?** Ketuk **Perbarui daftar** dan perbarui profil di sing-box.
- **Tidak ada yang terbuka saat diketuk.** Instal aplikasinya dahulu, lalu ketuk lagi.
- **Halaman tidak bisa memuat daftar.** Di bagian bawah halaman, buka “Tombol tidak berfungsi?” dan salin sendiri alamat profil ke aplikasi.
- **Server lama masih ada.** Di sing-box buka profil dan nyalakan **Auto Update**.

Alamat ini hanya untuk profil biasa yang mencakup semua negara. Untuk satu negara atau profil dengan kontrol, tentukan pilihan dahulu lalu salin tautan di halaman pengaturan.

Alamat profil sing-box, Karing, dan Hiddify adalah `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/iphone.json`, sedangkan Clash Mi memakai `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/iphone.yaml`.

Lihat juga [VPN di iPhone tanpa komputer](iphone-without-computer.id.md) · [aplikasi gratis untuk iPhone](iphone-apps.id.md).

Matikan VPN di sing-box. Jika terhubung kembali, nonaktifkan koneksi sesuai permintaan di pengaturan VPN.

[Tambahkan Proxy Workbench ke Layar Utama](iphone-home-screen.id.md) · [Tanpa aplikasi atau App Store](iphone-built-in-vpn.id.md) · [Telegram](iphone-telegram.id.md)

Ada yang tidak berfungsi? Tanyakan kepada AI atau hubungi tim proyek lewat [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
