---
layout: guide
lang: id
title: "Matikan VPN untuk satu aplikasi di iPhone"
description: "Alasan iOS biasanya tidak mengizinkan Anda mengecualikan satu aplikasi dari VPN, serta solusi praktis yang bisa digunakan di iPhone."
entrance: open
order: 14.4
---

# Matikan VPN untuk satu aplikasi di iPhone

[English](iphone-exclude-app.md)

iOS biasanya tidak mengizinkan aplikasi VPN biasa mengecualikan aplikasi lain berdasarkan nama. Apple membatasi aturan Per-App VPN hanya untuk perangkat yang dikelola organisasi melalui MDM ([Apple](https://support.apple.com/guide/deployment/depae3d361d0/web)). Itulah mengapa baik [Hiddify](https://apps.apple.com/app/id6596777532) maupun [Karing](https://apps.apple.com/app/id6472431552) tidak punya daftar pengecualian aplikasi seperti di Android.

## Yang bisa digunakan sebagai gantinya

### 1. Aturan berdasarkan nama situs (domain)

Jika satu layanan menolak VPN, tambahkan domainnya (misalnya domain bank Anda) ke aturan perutean langsung di [Karing](https://apps.apple.com/app/id6472431552) atau [Streisand](https://apps.apple.com/app/id6450534064). Permintaan ke domain tersebut akan lewat langsung, sementara lalu lintas lain tetap di dalam VPN.

### 2. Matikan VPN selama aplikasi itu terbuka

Dengan aplikasi **Pintasan** dari Apple ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)) dan **Karing**, buat dua automasi:

1. **Automasi → + → Aplikasi**: pilih aplikasinya, pilih **Dibuka**, pilih **Jalankan Segera**, lalu tambahkan tindakan **Karing** untuk mematikan VPN.
2. Buat automasi kedua dengan **Ditutup** untuk menyalakan **Karing** kembali.

Lihat langkah lengkapnya di [Mulai otomatis VPN di iPhone](iphone-auto-vpn.id.md). Perlu diingat bahwa selama aplikasi itu terbuka, seluruh lalu lintas iPhone lewat langsung tanpa VPN.

### 3. Aturan wilayah di dalam aplikasi

Pilih negara Anda saat ini sewaktu penyiapan: **Wilayah** (Region) di [Hiddify](https://apps.apple.com/app/id6596777532) atau **Negara dan wilayah** (Country Or Region) di [Karing](https://apps.apple.com/app/id6472431552). Pengaturan ini otomatis mengarahkan banyak situs lokal secara langsung tanpa perlu membuat daftar sendiri.

### 4. Melalui komputer di rumah

Saat iPhone terhubung melalui Proxy Workbench dengan **Without apps, over this Wi-Fi** (Tanpa aplikasi, lewat Wi-Fi ini) ([panduan](phone-iphone.id.md#2-tanpa-aplikasi-melalui-wi-fi-ini)), buka **All ways and settings** (Semua cara dan setelan) **→ Choose which sites go through the connection** (Pilih situs yang lewat koneksi) **→ All except** (Semua kecuali) di komputer, tambahkan domainnya, lalu tekan **Save** (Simpan).

Di Android dan komputer desktop, mengecualikan satu aplikasi berdasarkan nama dapat dilakukan secara langsung ([Satu program melalui VPN](one-program.id.md)).

## Perlu diingat

Situs atau aplikasi mana pun yang lewat langsung dapat melihat alamat IP asli Anda, dan penyedia internet juga melihat bahwa Anda membukanya. Untuk perbankan, kata sandi, dan pembayaran, lewat langsung biasanya lebih aman daripada memakai server gratis yang dijalankan orang lain.

Ada yang tidak berfungsi? Tanyakan kepada AI atau hubungi proyek melalui [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
