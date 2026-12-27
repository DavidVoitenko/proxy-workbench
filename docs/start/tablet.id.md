---
layout: guide
lang: id
title: "VPN untuk tablet: Android dan iPad"
description: "Pasang Workbench VPN di tablet Android (Android 10 atau lebih baru) atau gunakan aplikasi gratis dari App Store dengan daftar terbuka kami di iPad."
entrance: open
order: 3.5
---

# VPN untuk tablet: Android dan iPad

[English](tablet.md)

Ya, ini berfungsi di tablet. Tablet Android (Android 10 atau lebih baru) menjalankan aplikasi gratis **Workbench VPN** kami secara langsung. iPad (iPadOS 15 atau lebih baru) terhubung melalui aplikasi gratis dari App Store dengan daftar server terbuka kami, atau melalui komputer atau ponsel Android.

**Tombol yang Anda perlukan: Hubungkan**

## Di tablet Android

Anda memerlukan Android 10 atau lebih baru dan tanpa akun.

1. Di tablet, buka [halaman unduhan](https://proxyworkbench.com/download.id.html#android) lalu ketuk file Android (`.apk`). Ambil `ARM64` dulu; jika tablet menolaknya, gunakan `ARMv7` (atau `x86-64` di Chromebook atau emulator).
2. Buka file yang diunduh. Izinkan peramban menginstal aplikasi saat diminta, lalu ketuk **Instal**.
3. Buka **Workbench VPN**, ketuk **Mulai**, lalu **Hubungkan**.
4. Pilih **Mengerti, hubungkan** untuk menyertakan server gratis milik orang lain, atau **Tanpa server milik orang lain** untuk melewatinya.
5. Konfirmasi permintaan izin VPN Android ([Google](https://support.google.com/android/answer/9089766)).
6. Tunggu sampai muncul **Terhubung**, lalu matikan izin menginstal aplikasi tidak dikenal untuk peramban Anda di setelan Android.

Untuk kesalahan instalasi Android (termasuk **Auto Blocker** Samsung), instalasi USB, dan opsi lainnya, lihat [Buka situs yang diblokir di ponsel Android](phone-android.id.md#does-not-install).

## Di iPad

Aplikasi kami sendiri tidak ada di App Store. Sebagai gantinya, instal aplikasi pihak ketiga gratis (dibuat di luar proyek ini) dan tambahkan daftar server terbuka kami, yang diperiksa setiap 3 jam:

1. Instal **Hiddify Proxy & VPN** dari [App Store](https://apps.apple.com/app/id6596777532) (pengembang Holistic Resilience, iPadOS 15.5 atau lebih baru). Jika tidak tersedia di wilayah Anda, instal **Karing** dari [App Store](https://apps.apple.com/app/id6472431552) (pengembang Supernova Nebula LLC, iPadOS 15.0 atau lebih baru).
2. Buka [halaman server](https://proxyworkbench.com/servers.id.html) di iPad dan gulir ke **Negara**.
3. Di Hiddify, ketuk **Hiddify** di baris negara mana saja selain negara Anda sendiri, konfirmasi **Tambah profil?** (Add profile?) → **Oke** (OK), lalu ketuk **Ketuk untuk menyambungkan** (Tap to connect). Di Karing, ketuk **Salin tautan** dan impor seperti yang ditunjukkan di [panduan iPhone dan iPad](iphone-without-computer.id.md#jika-hiddify-tidak-ada-di-app-store-anda).
4. Izinkan konfigurasi VPN saat iPadOS memintanya ([Apple](https://support.apple.com/en-gb/guide/platform-support/sup7e57396ba/web)) dan tunggu sampai tertulis **Tersambung** (Connected).

Anda juga dapat menghubungkan iPad [melalui komputer](phone-iphone.id.md) atau [dari ponsel Android](android-hotspot-vpn.id.md).

## Yang perlu diketahui

- Server gratis milik orang lain, dan pemiliknya melihat situs yang Anda buka. Server ini cocok untuk situs dan video, bukan untuk kata sandi, perbankan, atau dokumen. Lihat [Seberapa amannya?](is-it-safe.id.md).
- Untuk memindahkan server Anda sendiri antarperangkat Android, gunakan **Lainnya → Pindah ke ponsel lain** (juga berfungsi di tablet).
- Server gratis bisa tersedia lalu hilang. Untuk koneksi yang stabil setiap hari, tambahkan [server Anda sendiri](i-have-a-key.id.md) atau [proxy Anda sendiri](own-proxy.id.md).

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
