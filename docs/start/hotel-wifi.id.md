---
layout: guide
lang: id
title: "Wi-Fi hotel, kafe, atau bandara"
description: "Lewati halaman masuk Wi-Fi terlebih dahulu, lalu biarkan Proxy Workbench terhubung sendiri."
entrance: open
order: 36
---

# Wi-Fi hotel, kafe, atau bandara

[English](hotel-wifi.md)

Wi-Fi hotel, kafe, atau bandara meminta Anda masuk di halamannya sendiri, dan VPN dapat menghalangi halaman itu atau macet saat menghubungkan.

1. Hubungkan ke Wi-Fi hotel atau kafe, lalu buka Proxy Workbench. Di komputer buka **Internet → Hubungkan**; di Android ketuk **Hubungkan**.
2. Saat aplikasi memberi tahu bahwa jaringan meminta Anda masuk terlebih dahulu: di komputer buka situs biasa apa saja di peramban agar halaman masuk Wi-Fi muncul. Di Android ketuk **Buka halaman masuk** (atau **Masuk**): hanya halaman masuk itu yang melewati VPN sementara aplikasi lain tetap terlindungi.
3. Selesaikan proses masuk (nomor kamar, kode akses, atau tombol setuju) lalu tutup halaman masuk tersebut.
4. Tunggu beberapa detik. Di komputer, pencarian berlanjut sendiri (aplikasi memantau hingga 30 menit). Di Android, pencarian dimulai sendiri setelah masuk.
5. Untuk perjalanan berikutnya di komputer, buka **Semua cara dan setelan → Jaringan tidak dikenal**, tandai Wi-Fi rumah dengan **Ini jaringan saya**, lalu centang **Aktifkan VPN di jaringan yang belum saya tandai sebagai milik saya**. Detik-detik pertama di jaringan baru tetap berjalan tanpa VPN.

Jika **Selalu sembunyikan alamat saya**, perlindungan **Ganda**, atau Tor aktif, internet tetap tertutup sampai terhubung. Tekan **Putuskan** lebih dulu, masuk di halaman Wi-Fi, lalu tekan **Hubungkan** lagi ([Semua tentang koneksi](../vpn/connection-control.md)).

Di Wi-Fi publik, jangan pernah memasukkan kata sandi atau membuka perbankan melalui server gratis milik orang asing ([Seberapa amankah ini?](is-it-safe.id.md)).

## Jika tidak berhasil

- **Halaman masuk tidak terbuka.** Tekan **Putuskan**, buka situs biasa di peramban untuk memunculkan layar masuk, selesaikan proses masuk, lalu tekan **Hubungkan** lagi.
- **Tetap tidak terhubung setelah masuk.** Tunggu sebentar lalu tekan **Coba lagi** (di Android juga **Coba lagi**), atau periksa apakah Wi-Fi hotel memblokir port VPN ([Terhubung, tetapi tidak ada yang terbuka](connected-but-nothing-opens.id.md)).
- **Aplikasi tidak pernah meminta untuk melanjutkan.** Biarkan Proxy Workbench tetap terbuka saat masuk. Jika belum berlanjut, tekan **Hubungkan** secara manual.

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
