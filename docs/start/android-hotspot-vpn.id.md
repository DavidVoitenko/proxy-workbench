---
layout: guide
lang: id
title: "Hotspot Android tidak membagikan VPN"
description: "Mengapa hotspot Android biasa berjalan di luar VPN, dan cara membagikan Workbench VPN ke laptop, tablet, TV, atau konsol."
entrance: open
order: 2.2
---

# Hotspot Android tidak membagikan VPN

[English](android-hotspot-vpn.md)

Android standar mengirim lalu lintas hotspot langsung ke operator seluler dan melewati semua aplikasi VPN ([hotspot Android](https://support.google.com/android/answer/9059108), [VpnService](https://developer.android.com/reference/android/net/VpnService)). Itulah mengapa perangkat yang terhubung ke hotspot Anda tetap melihat alamat biasa. Untuk melewatkannya melalui VPN, aktifkan **Bagikan VPN** di **Workbench VPN**.

Saat hotspot menyala, **Workbench VPN** menampilkan baris ini di layar utama: **“Anda membagikan koneksi internet. Perangkat itu terhubung tanpa VPN.”**

**Tombol yang Anda perlukan: Bagikan VPN** (di Android)

## Cara membagikan VPN di Android

1. Hubungkan **Workbench VPN** melalui server. Mode tanpa server tidak bisa berbagi.
2. Nyalakan hotspot ponsel, atau hubungkan kedua perangkat ke jaringan Wi-Fi yang sama.
3. Di halaman utama ketuk **Bagikan VPN ke TV** (atau buka **Lainnya → Bagikan VPN**), lalu ketuk **Bagikan**. Kode QR, **Alamat**, dan **Port** akan muncul (biasanya port `8899`).
4. Hubungkan perangkat lain ke hotspot atau Wi-Fi yang sama, lalu atur:
   - **Ponsel atau tablet:** arahkan kamera ke kode QR. Halaman pengaturan akan terbuka dengan langkah dan tombol salin. Di iPhone dan iPad, atur **Pengaturan → Wi-Fi → i → Konfigurasi Proxy → Otomatis** dengan alamat `/proxy.pac` dari halaman itu. Di ponsel Android lain yang memiliki **Workbench VPN**, ketuk **Hubungkan melalui ponsel ini**.
   - **Komputer, TV, atau konsol:** buka setelan jaringan, pilih proxy manual, lalu masukkan **Alamat** dan **Port** yang tampil di ponsel. Kosongkan nama pengguna dan kata sandi.
5. Saat perangkat lain benar-benar membuka situs melalui proxy, ponsel pertama akan menanyakan apakah perangkat itu milik Anda. Ketuk **Izinkan**.

Membuka halaman pengaturan atau `/proxy.pac` tidak memunculkan permintaan izin. Setiap perangkat yang diizinkan hanya tetap berlaku untuk sesi ini saja.

## Apa yang melewati VPN

- Melalui pengaturan proxy (komputer, iPhone, iPad, TV, konsol): browser, video, dan unduhan lewat ponsel (hanya TCP). Sebagian besar permainan daring melalui UDP dan aplikasi yang mengabaikan pengaturan proxy akan berjalan di luar VPN.
- **Di ponsel Android lain dengan Workbench VPN:** semua aplikasi melewati ponsel pertama, termasuk panggilan dan permainan melalui UDP jika server yang aktif mendukung UDP.
- **Android TV atau TV box:** lebih baik pasang [Workbench VPN langsung di TV](android-tv.id.md).

Detail lebih lanjut dan pemecahan masalah: [TV, konsol, atau router: dari ponsel Android](tv-console-router.id.md#dari-ponsel-android).

## Setelah selesai

1. Ketuk **Putuskan** di samping satu perangkat, atau **Hentikan** di Android untuk menghentikan semuanya. Berbagi juga berhenti otomatis jika VPN atau Wi-Fi terputus.
2. Di perangkat lain, kembalikan proxy manual atau otomatis ke posisi mati, jika tidak perangkat itu tidak akan mendapat internet.

Jangan membuka perbankan atau memasukkan kata sandi melalui server gratis milik orang lain ([Seberapa amankah ini?](is-it-safe.id.md)).

Untuk ponsel kedua, komputer melalui kabel USB, menggunakan ponsel sebagai proxy, atau tiga cara dengan iPhone, lihat [Bagikan VPN ponsel ke ponsel lain atau komputer](share-from-phone.id.md).

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
