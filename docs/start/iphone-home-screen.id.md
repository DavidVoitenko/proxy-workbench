---
layout: guide
lang: id
title: "Proxy Workbench di Layar Utama iPhone"
description: "Tambahkan ikon di Safari, impor profil negara dan sambungkan lewat pintasan. Periksa negara yang terlihat oleh situs dan simpan hasil terakhir secara offline."
entrance: open
order: 14.06
---

# Proxy Workbench di Layar Utama iPhone

[English](iphone-home-screen.md)

Di iPhone atau iPad, buka [Proxy Workbench](https://proxyworkbench.com/my.id.html) di Safari. Ketuk **Bagikan → Tambahkan ke Layar Utama**. Jika muncul **Buka sebagai App Web**, biarkan aktif. Ketuk **Tambah**, lalu buka ikon baru saat terhubung ke internet.

Kami mencari, memeriksa, dan memperbarui daftar server. [Aplikasi sing-box buatan SagerNet dan para kontributornya](https://github.com/SagerNet/sing-box-for-apple) yang menyalakan VPN. Aplikasi ini menggunakan [lisensi GPL 3 atau versi lebih baru](https://github.com/SagerNet/sing-box-for-apple/blob/main/LICENSE). Orang yang tidak Anda kenal mengelola server ini dan mungkin bisa melihat situs yang Anda kunjungi. Hindari memasukkan kata sandi dan melakukan transaksi perbankan.

## Koneksi pertama

1. Ketuk **Siapkan**, lalu [**Instal sing-box dari App Store**](https://apps.apple.com/app/id6785326793). Lewati pemasangan jika aplikasi sudah ada.
2. Biarkan **Semua negara** terpilih atau ketuk **Pilih negara**. Ketuk **Tambahkan ke sing-box**, lalu **Buka** dan konfirmasikan impor. Di sing-box, ketuk **Import**, lalu **Create**.
3. Saat pertama kali, ketuk **Install Network Extension** di sing-box, lalu **Izinkan**, dan masukkan kode sandi iPhone Anda. Pilih profil baru dan ketuk ▶︎. Di halaman penyiapan, ketuk **Periksa VPN**.

Ingin memilih negara untuk setiap situs atau memblokir iklan? Pada langkah 2 biarkan **Semua negara** dan centang **Profil dengan kontrol**. Opsi ini awalnya mati. Halaman memeriksa daftar di GitHub. Jika profil tidak ada, profil biasa tetap terpilih. Hapus centang untuk kembali ke profil biasa. Di sing-box buka [Groups](iphone-auto-switch.id.md). Jika sudah menambah kedua profil, pilih profil biasa di sing-box.

## Hubungkan dengan tombol besar

1. Di **Pintasan**, ketuk **+**, lalu cari **sing-box**. Tambahkan **Start sing-box** dan pilih profil Proxy Workbench yang baru saja Anda gunakan.
2. Beri nama pintasan **Proxy Workbench**. Jalankan di Pintasan lalu periksa koneksi di sing-box.
3. Di aplikasi web buka **Hubungkan dengan sekali ketuk** dan aktifkan **Gunakan pintasan Proxy Workbench saya**. **Hubungkan** kini [menjalankan pintasan tadi](https://support.apple.com/en-us/guide/shortcuts/apd624386f42/ios). iOS bisa meminta konfirmasi. Matikan opsi ini agar **Siapkan** kembali. Putuskan koneksi di sing-box.

[Start sing-box](https://github.com/SagerNet/sing-box-for-apple/blob/main/IntentsExtension/ServiceIntents.swift) dirancang untuk iOS 16 atau versi lebih baru. Tindakan yang tersedia bergantung pada versi aplikasi dan iOS. Jika tindakan itu tidak ada, di iOS 16.4 atau versi lebih baru, coba tindakan [Atur VPN](https://support.apple.com/en-us/101583) dari Apple. Pilih **Hubungkan** dan konfigurasi VPN **sing-box**. Jika tidak tercantum, hubungkan melalui sing-box. Tautan impor hanya menambahkan profil.

Untuk mengganti negara tambahkan profil dan pilih di sing-box. Jika pintasan menentukan profil, pilih yang baru di sana juga.

## Arti hasil pemeriksaan

Saat Anda mengetuk **Periksa VPN**, halaman ini menanyakan kepada Cloudflare negara yang terdeteksi dari alamat IP Anda. Bandingkan dengan negara Anda. Jika Anda memeriksa lagi tanpa menutup halaman, kedua alamat juga dibandingkan. Hasilnya hanya petunjuk. Server VPN bisa berada di negara Anda sendiri dan proxy juga bisa mengubah alamat. Hanya iOS dan sing-box yang bisa memastikan apakah sakelar VPN aktif. Untuk informasi lebih lengkap, [periksa koneksi](https://proxyworkbench.com/vpn-check.id.html).

Buka halaman dari ikon yang sudah ditambahkan. Di bagian **Tambahkan ke Layar Utama**, aktifkan **Simpan salinan offline**. Tunggu sampai muncul **Siap digunakan offline**. Perangkat menyimpan halaman, pilihan profil, negara dan waktu pemeriksaan terakhir, serta jumlah server publik. Alamat IP Anda tidak disimpan. Nonaktifkan opsi ini untuk menghapus salinan. Safari dan ikon dapat menyimpan pengaturan yang berbeda. Saat offline, Anda hanya melihat hasil pemeriksaan terakhir.

## Tidak berfungsi?

- **Negaranya masih sama?** Server mungkin ada di negara Anda. Periksa profil dan sakelar VPN di sing-box. Pilih negara lain dan ketuk **Periksa VPN** lagi.
- **Sedang offline?** Hubungkan ke Wi-Fi atau nyalakan data seluler, lalu ketuk **Periksa VPN**.
- **Daftar sudah lebih dari sehari?** Ketuk **Perbarui daftar** dan perbarui profil di sing-box.

1. Jika impor gagal, buka **Tidak berfungsi?** dan salin alamat ke profil jarak jauh baru di sing-box. Beri nama **Proxy Workbench**.
2. Jika pintasan gagal, periksa nama dan profilnya. Coba menyalakan VPN di sing-box.
3. Segarkan daftar negara dan coba profil lain. Lihat [VPN di iPhone tanpa komputer](iphone-without-computer.id.md).

Ada yang tidak berfungsi? Tanyakan kepada AI atau hubungi tim proyek lewat [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
