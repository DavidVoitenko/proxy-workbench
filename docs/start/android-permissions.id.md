---
layout: guide
lang: id
title: "Izin apa saja yang diperlukan Workbench VPN di Android?"
description: "Periksa alasan Android meminta izin akses VPN, kamera, notifikasi, dan pembaruan."
entrance: open
order: 2.1
---

# Izin apa saja yang diperlukan Workbench VPN di Android?

[English](android-permissions.md)

Ponsel Anda memberi tahu bahwa aplikasi dapat memantau lalu lintas jaringan, dan Anda perlu memutuskan apakah akan mengizinkannya.

1. Pastikan permintaan itu muncul setelah Anda mengetuk **Hubungkan** di [Workbench VPN](phone-android.id.md). Batalkan jika Anda tidak memulai koneksi.
2. Tentukan siapa yang Anda percaya untuk koneksi ini. Akses VPN memungkinkan aplikasi mengarahkan lalu lintas. Pemilik server dapat melihat situs yang Anda buka. [Siapa melihat apa](is-it-safe.id.md)
3. Cocokkan permintaan lain dengan daftar di bawah. Tinjau izin di setelan ponsel menggunakan [petunjuk Android](https://support.google.com/android/answer/9431959).

## Fungsi setiap izin

| Izin | Tujuan |
| --- | --- |
| Internet dan status jaringan | Terhubung ke server dan mendeteksi perubahan jaringan. |
| Layanan latar depan dan jenis khususnya untuk VPN | Menjaga koneksi tetap aktif saat Anda meninggalkan aplikasi. |
| Notifikasi | Menampilkan status koneksi dan kontrol VPN. |
| Mulai setelah perangkat dimulai ulang | Memeriksa status VPN sebelumnya, lalu menyambung kembali atau memberi tahu bahwa VPN mati. |
| Kamera | Memindai kode QR saat Anda memintanya. Anda juga bisa menempelkan tautan sebagai gantinya. |
| Biometrik | Meminta sistem memverifikasi Anda jika Anda mengaktifkan kunci aplikasi. |
| Pasang paket dan perbarui tanpa konfirmasi tambahan | Memberikan pembaruan Workbench VPN yang sudah diperiksa kepada Android. Android dapat memasangnya otomatis jika diizinkan. |

Agar Anda bisa memilih aplikasi, VPN bertanya kepada Android aplikasi apa saja yang terpasang. Namanya tetap berada di ponsel Anda. Daftar izin [AndroidManifest.xml](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/AndroidManifest.xml) tidak menyertakan mikrofon, kontak, pesan, lokasi, atau akses ke semua file. Membuka file yang Anda pilih hanya memberi akses ke file tersebut. Lihat [Privasi](../privacy.md) untuk mengetahui apa yang disimpan dan dihubungi aplikasi.

## Jika permintaan terlihat asing

Batalkan lalu [periksa asal aplikasi](phone-android.id.md). Jangan berikan izin tambahan karena diminta seseorang di obrolan. Untuk meminta bantuan, bagikan teks permintaannya saja tanpa kode atau data pribadi.

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
