---
layout: guide
lang: id
title: "Mulai otomatis VPN di iPhone: Wi-Fi asing dan aplikasi pilihan"
description: "Cara menyalakan VPN secara otomatis di iPhone dengan Pintasan, Hubungkan Sesuai Permintaan, dan apa yang didukung generator profil konfigurasi kami."
entrance: open
order: 14.1
---

# Mulai otomatis VPN di iPhone: Wi-Fi asing dan aplikasi pilihan

[English](iphone-auto-vpn.md)

Tanpa komputer, iPhone dapat menyalakan VPN secara otomatis saat Anda membuka aplikasi pilihan atau meninggalkan Wi-Fi rumah dengan memakai aplikasi **Pintasan** dari Apple ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)) dan [Karing](https://apps.apple.com/app/id6472431552). Untuk menjaga VPN tetap aktif terus-menerus, gunakan fitur iOS **Hubungkan Sesuai Permintaan** ([Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web)).

## Dengan aplikasi pilihan

Hiddify tidak memiliki tindakan Pintasan untuk menyalakan tunnel-nya dari luar aplikasi, jadi gunakan **Karing**. Hubungkan secara manual di dalam Karing sekali terlebih dahulu agar iOS menyimpan konfigurasi VPN.

1. Buka **Pintasan**, lalu masuk ke tab **Automasi**.
2. Ketuk **+** dan pilih **Aplikasi**.
3. Pilih aplikasi yang Anda inginkan, biarkan **Dibuka**, pilih **Jalankan Segera**, lalu ketuk **Berikutnya**.
4. Ketuk **Automasi Kosong Baru**, cari **Karing**, tambahkan tindakan sakelar VPN-nya, lalu atur **ON** ke aktif.
5. Ketuk **Selesai**. Untuk mematikan VPN saat aplikasi ditutup, buat automasi kedua dengan **Ditutup** dan sakelar diatur ke mati.

Di sebagian versi iOS, sakelar Pintasan milik Karing bisa gagal memperbarui status: jika itu terjadi, ketuk perisai langsung di dalam Karing.

## Di Wi-Fi asing

Pintasan bekerja pada jaringan bernama, bukan pada sembarang Wi-Fi tak dikenal, jadi pilih jaringan rumah Anda:

1. Di **Pintasan**, buka **Automasi → + → Wi-Fi** ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)).
2. Pilih jaringan rumah Anda, pilih saat terputus darinya, pilih **Jalankan Segera**, lalu tambahkan tindakan **Karing** untuk menyalakan VPN.
3. Buat automasi kedua yang mematikan **Karing** saat Anda tersambung ke jaringan rumah.

Untuk menjaga VPN tetap terhubung sepanjang waktu, buka **Pengaturan → VPN**, ketuk ikon “i” di samping **Karing**, lalu aktifkan **Hubungkan Sesuai Permintaan** (atau **Always keep connected** di dalam Karing).

Jika VPN terus menyala sendiri dan Anda ingin menghentikannya, lihat [Cara mematikan atau menghapus VPN apa pun](turn-off-vpn.id.md).

Ada yang tidak berfungsi? Tanyakan kepada AI atau hubungi proyek melalui [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
