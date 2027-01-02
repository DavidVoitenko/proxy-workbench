---
layout: guide
lang: id
title: "Berikan aplikasi tanpa internet"
description: "Berikan aplikasi dan server Anda kepada orang di dekat Anda: melalui Wi-Fi, dengan kode, atau lewat flashdisk USB."
entrance: open
order: 15
---

# Berikan aplikasi tanpa internet

[English](without-internet.md)

Orang lain tidak dapat membuka halaman unduhan. Berikan aplikasi dan server yang berfungsi sendiri kepada mereka.

> **Seseorang memberikan aplikasi ini kepada Anda?** Ambil hanya dari orang yang Anda kenal. Program dari orang asing dapat melakukan apa saja di perangkat Anda.

**Tombol yang Anda perlukan: Bagikan aplikasi**


## File `.pwpack` dan lokasi cadangan pembaruan

Mulai pembaruan berikutnya setelah 4.8.0, proyek memublikasikan bagian awal bertanda tangan (`one/head`) dan daftar server (`one/fresh.txt`) di cabang `spare`. Siapa pun yang dapat membuka GitHub bisa menyusun file `.pwpack` lengkap dengan `python -m proxy_workbench.delivery.offline_pack make --output proxy-workbench.pwpack --allow-network` (buka di komputer lewat **Internet** atau di Android lewat **Lainnya → Bantuan → Saya diberi file**).

Saat **Lokasi unduhan cadangan** aktif dan GitHub tidak merespons, aplikasi mencari pembaruan bertanda tangan proyek terpisah di `raw.githubusercontent.com`, `cdn.jsdelivr.net`, dan alamat HTTPS Anda sendiri. Versi lama atau yang ditarik selalu ditolak.

## Anda berada di satu ruangan: melalui Wi-Fi

1. Buka Proxy Workbench, lalu pilih **Internet** di sebelah kiri. Belum punya aplikasinya? [Unduh](https://proxyworkbench.com/download.id.html) dan [buka dengan aman](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Tekan **Semua cara dan setelan**, lalu **Bagikan aplikasi**. Buka **GitHub tidak bisa dibuka?** dan tekan **Bagikan tanpa internet**.
3. Di **Tambahkan aplikasi untuk**, pilih sistem perangkat lain.
4. Tekan **Bagikan melalui Wi-Fi**. Anda akan melihat kode QR dan sebuah angka.
5. Orang lain terhubung ke Wi-Fi yang sama, mengarahkan kamera ke kode QR, lalu membuka halaman tersebut. Browser mungkin memperingatkan soal sertifikat: itu wajar, karena halamannya berada di komputer Anda. Lalu mereka mengetik angka itu.
6. Mereka mengunduh aplikasi dari halaman itu dan membukanya.

<img src="../assets/screenshots/open/handoff-page.webp" alt="Kode dan angka untuk perangkat lain" width="440">

Dari ponsel Android lebih singkat: ketuk **Lainnya**, lalu **Bagikan aplikasi**, **GitHub tidak bisa dibuka?**, dan **Bagikan melalui Wi-Fi**. Wi-Fi tidak perlu terhubung ke internet, hotspot ponsel saja sudah cukup.

## Anda membawanya dengan flashdisk USB

1. Unduh aplikasi untuk komputer lain dari [halaman unduhan](https://proxyworkbench.com/download.id.html). [Bandingkan checksum-nya](../program/download-warnings.md#step-2-compare-the-checksum), lalu salin file ke flashdisk.
2. Buka Proxy Workbench, pilih **Internet**, lalu **Semua cara dan setelan** dan **Bagikan aplikasi**. Buka **GitHub tidak bisa dibuka?**, tekan **Bagikan tanpa internet**, lalu pilih server di **Server mana yang dikirim**.
3. Tekan **Buat file**. Anda akan melihat file berakhiran `.pwopen` dan sebuah kata sandi.
4. Salin file itu ke flashdisk. Tulis kata sandi di kertas dan simpan terpisah.
5. Di komputer lain, salin kedua file dari flashdisk lalu [buka aplikasi dengan aman](../program/download-warnings.md#step-3-open-the-file).
6. Di aplikasi pada komputer itu, buka tempat yang sama: **Bagikan aplikasi → GitHub tidak bisa dibuka? → Bagikan tanpa internet**. Tekan **Saya menerima file**, pilih file berakhiran `.pwopen`, lalu ketik kata sandinya.
7. Tekan **Periksa file**, lalu **Tambahkan server dan simpan file**. Sekarang tekan **Hubungkan**.

<!-- screenshot: ../assets/screenshots/open/handoff-saved.png | alt: File tersimpan dan aplikasi menampilkan kata sandinya -->

**Satu hal yang perlu diketahui.** Siapa pun yang menerima server Anda memakainya sama seperti Anda. Berikan hanya kepada orang yang Anda percaya.

## Jika tidak berhasil

- **Anda tidak menemukan file yang tersimpan.** Tekan **Salin** di samping lokasinya. Di Mac, tekan Cmd+Shift+G di Finder lalu tempel. Di Windows, tempel ke bilah alamat folder, hapus nama file di bagian akhir, lalu tekan Enter.
- **Komputer lain mengatakan ada bagian aplikasi yang hilang.** Kemungkinan antivirus menghapusnya: [yang harus dilakukan](../program/download-warnings.md#the-antivirus-removes-only-the-network-component). Atau tekan **Ambil dari file** dan pilih file `.pwopen`, jika Anda menyertakan aplikasi untuk sistem tersebut di dalamnya.
- **Kata sandi tidak cocok.** Bandingkan dengan kertas, kelompok demi kelompok. Kata sandi tidak pernah memakai huruf I, L, O, atau U.
- **Browser memperingatkan tentang sertifikat halaman.** Itu wajar: halamannya ada di komputer Anda. Cocokkan angkanya.
- **Orang lain memakai iPhone.** Lihat [Hubungkan iPhone](phone-iphone.id.md).

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
