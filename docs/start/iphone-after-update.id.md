---
layout: guide
lang: id
title: "VPN bermasalah setelah pembaruan iPhone: periksa langkah demi langkah"
description: "Enam pemeriksaan dari yang sederhana hingga lanjutan saat VPN berhenti terhubung atau memuat situs setelah pembaruan iOS."
entrance: open
order: 14.3
---

# VPN bermasalah setelah pembaruan iPhone: periksa langkah demi langkah

[English](iphone-after-update.md)

Setelah pembaruan iOS, VPN paling sering berhenti karena daftar server gratis sudah kedaluwarsa, aplikasi perlu diperbarui di App Store, atau konfigurasi VPN yang tersimpan perlu dibuat ulang. Ikuti langkah di bawah ini dari yang sederhana hingga lanjutan, lalu berhenti segera setelah situs kembali terbuka.

## 1. Uji internet biasa dan mulai ulang iPhone

Matikan VPN di dalam aplikasi, lalu buka situs biasa apa saja. Jika tidak ada yang termuat, periksa Wi-Fi atau data seluler terlebih dahulu, kemudian mulai ulang iPhone Anda.

## 2. Perbarui daftar server

Server gratis tidak bertahan lama.

- Di [Hiddify](https://apps.apple.com/app/id6596777532), ketuk tombol dengan dua panah pada kartu profil.
- Di [Karing](https://apps.apple.com/app/id6472431552), buka **Konfigurasi saya** (My Profiles), lalu ketuk ikon awan berpanah.
- Jika belum berhasil, pilih negara lain (selain negara Anda sendiri) dari [halaman server](https://proxyworkbench.com/servers.id.html).

## 3. Perbarui aplikasi di App Store

Buka App Store dan pasang pembaruan apa pun untuk [Hiddify](https://apps.apple.com/app/id6596777532), [Karing](https://apps.apple.com/app/id6472431552), [Happ - Proxy Utility](https://apps.apple.com/app/id6504287215), [Streisand](https://apps.apple.com/app/id6450534064), atau [V2Box - V2ray Client](https://apps.apple.com/app/id6446814690). Setelah rilis besar iOS, pengembang sering menerbitkan perbaikan tunnel.

## 4. Periksa VPN kedua, proxy Wi-Fi, DNS, dan tanggal

- Buka **Pengaturan → Umum → VPN & Manajemen Perangkat** ([Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web)). Matikan VPN lain apa pun dan periksa **DNS**: profil DNS lama bisa bentrok.
- Buka **Pengaturan → Wi-Fi**, ketuk ikon “i” di samping jaringan Anda, lalu periksa **Konfigurasi Proxy**. Kecuali Anda sedang berbagi dari komputer, atur ke **Mati**.
- Pastikan tanggal dan waktu diatur otomatis: jam yang salah membuat koneksi terenkripsi gagal.

## 5. Hapus dan buat ulang konfigurasi VPN

1. Buka **Pengaturan → Umum → VPN & Manajemen Perangkat → VPN** ([Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web)).
2. Ketuk ikon “i” di samping aplikasi, ketuk **Hapus VPN**, lalu konfirmasi.
3. Buka aplikasi itu lagi, ketuk sambungkan, ketuk **Izinkan**, lalu masukkan kode sandi iPhone Anda.

Jika Anda memakai profil IKEv2, perlu diketahui bahwa mulai iOS 26 Apple menghentikan sandi lama (DES, 3DES, SHA-1, dan grup kunci lemah). Anda memerlukan profil modern dengan AES-256-GCM dan SHA2-256.

## 6. Coba aplikasi kedua atau atur ulang pengaturan jaringan

Jika satu aplikasi masih gagal, tambahkan daftar yang sama ke aplikasi kedua dari [tabel lima aplikasi](iphone-apps.id.md). Sebagai langkah terakhir, buka **Pengaturan → Umum → Transfer atau Atur Ulang iPhone → Atur Ulang → Atur Ulang Pengaturan Jaringan** ([Apple](https://support.apple.com/guide/iphone/iphea1c2fe48/ios)). Tindakan ini menghapus kata sandi Wi-Fi tersimpan dan VPN manual, namun foto, aplikasi, dan file Anda tetap aman.

Panduan terkait: [Cara mematikan atau menghapus VPN apa pun](turn-off-vpn.id.md) · [Terhubung, tetapi tidak ada yang terbuka](connected-but-nothing-opens.id.md).

Ada yang tidak berfungsi? Tanyakan kepada AI atau hubungi proyek melalui [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
