---
layout: guide
lang: id
title: "Persiapan sebelum bepergian"
description: "Simpan aplikasi, cadangan server, dan file instalasi selagi internet biasa masih berfungsi."
entrance: open
order: 35
---

# Persiapan sebelum bepergian

[English](before-a-trip.md)

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis dalam bahasa Inggris, dengan artinya dalam tanda kurung.

Anda akan bepergian ke tempat yang halaman unduhan atau server biasanya mungkin diblokir, jadi Anda ingin aplikasi dan server yang berfungsi sudah siap sebelum berangkat.

1. Perbarui Proxy Workbench di komputer dan ponsel Android selagi internet biasa masih tersedia. Simpan pemasang di flashdisk atau ponsel dari [halaman unduhan](https://proxyworkbench.com/download.id.html) lalu [bandingkan checksum-nya](../program/download-warnings.md).
2. Buka **Internet → Country** (Negara) (di Android: **Negara**), periksa beberapa negara yang mungkin Anda perlukan, lalu ketuk tanda bintang pada server yang berfungsi agar aplikasi mencobanya lebih dulu ([Pilih negara](choose-country.id.md)).
3. Buat cadangan di jaringan Wi-Fi biasa: buka **All ways and settings → Find out why a site does not open** (Semua cara dan setelan → Cari tahu alasan situs tidak terbuka) lalu tekan **Prepare** (Siapkan) (di Android: di bagian **Jaringan tertutup** ketuk **Siapkan**). Aplikasi akan menyimpan server yang berfungsi sebelumnya ([Hanya situs yang disetujui yang bisa dibuka](allowed-sites-only.id.md)).
4. Jika Anda punya server sendiri, tambahkan di bagian **I have my own proxy** (Saya punya proxy sendiri) lalu pastikan server bisa terhubung ([Hubungkan server sendiri](i-have-a-key.id.md)). Server gratis sering berubah dan tidak aman untuk kata sandi atau perbankan.
5. Buat file cadangan luring `.pwopen` di **All ways and settings → Share the app → GitHub does not open? → Give it without internet → Make a file** (Semua cara dan setelan → Bagikan aplikasi → GitHub tidak bisa dibuka? → Berikan tanpa internet → Buat file), lalu catat kata sandinya secara terpisah di kertas ([Berikan aplikasi tanpa internet](without-internet.id.md)).
6. Jika Anda ingin perlindungan otomatis di Wi-Fi kafe dan hotel, buka **All ways and settings → Unfamiliar networks** (Semua cara dan setelan → Jaringan tidak dikenal) lalu aktifkan **Turn the VPN on in networks I have not marked as mine** (Aktifkan VPN di jaringan yang tidak saya tandai sebagai milik saya). Sebelum bepergian, periksa aturan setempat ([Apakah VPN legal di tempat Anda tinggal?](is-vpn-legal.id.md)).

Proxy Workbench belum membuat paket perjalanan sekali klik untuk negara tertentu, jadi langkah-langkah ini mengumpulkan bagian yang sama secara manual.

## Jika tidak berhasil

- **Cadangan kosong atau sudah kedaluwarsa.** Jalankan **Prepare** (Siapkan) lagi di Wi-Fi biasa sebelum berangkat, dan izinkan server gratis sekali jika Anda berencana memakainya.
- **Halaman unduhan tidak terbuka setelah tiba.** Pasang dari flashdisk atau file `.pwopen`, atau bagikan aplikasi dari perangkat kedua melalui Wi-Fi ([Berikan aplikasi tanpa internet](without-internet.id.md)).
- **Negara tujuan membatasi penggunaan VPN.** Periksa hukum setempat terlebih dahulu dan biarkan aplikasi mati jika diperlukan ([Apakah VPN legal di tempat Anda tinggal?](is-vpn-legal.id.md)).

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
