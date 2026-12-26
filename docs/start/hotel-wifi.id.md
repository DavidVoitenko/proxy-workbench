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

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis dalam bahasa Inggris, dengan artinya dalam tanda kurung.

Wi-Fi hotel, kafe, atau bandara meminta Anda masuk di halamannya sendiri, dan VPN dapat menghalangi halaman itu atau macet saat menghubungkan.

1. Hubungkan ke Wi-Fi hotel atau kafe, lalu buka Proxy Workbench. Di komputer buka **Internet → Connect** (Hubungkan); di Android ketuk **Hubungkan**.
2. Saat aplikasi memberi tahu bahwa jaringan meminta Anda masuk terlebih dahulu: di komputer buka situs biasa apa saja di peramban agar halaman masuk Wi-Fi muncul. Di Android ketuk **Buka halaman masuk** (atau **Masuk**): hanya halaman masuk itu yang melewati VPN sementara aplikasi lain tetap terlindungi.
3. Selesaikan proses masuk (nomor kamar, kode akses, atau tombol setuju) lalu tutup halaman masuk tersebut.
4. Tunggu beberapa detik. Di komputer, pencarian berlanjut sendiri (aplikasi memantau hingga 30 menit). Di Android, pencarian dimulai sendiri setelah masuk.
5. Untuk perjalanan berikutnya di komputer, buka **All ways and settings → Unfamiliar networks** (Semua cara dan setelan → Jaringan tidak dikenal), tandai Wi-Fi rumah dengan **This network is mine** (Ini jaringan saya), lalu centang **Turn the VPN on in networks I have not marked as mine** (Aktifkan VPN di jaringan yang tidak saya tandai sebagai milik saya). Detik-detik pertama di jaringan baru tetap berjalan tanpa VPN.

Jika **Always hide my address** (Selalu sembunyikan alamat saya), perlindungan **Double** (Ganda), atau Tor aktif, internet tetap tertutup sampai terhubung. Tekan **Disconnect** (Putuskan) lebih dulu, masuk di halaman Wi-Fi, lalu tekan **Connect** (Hubungkan) lagi ([Semua tentang koneksi](../vpn/connection-control.md)).

Di Wi-Fi publik, jangan pernah memasukkan kata sandi atau membuka perbankan melalui server gratis milik orang asing ([Seberapa amankah ini?](is-it-safe.id.md)).

## Jika tidak berhasil

- **Halaman masuk tidak terbuka.** Tekan **Disconnect** (Putuskan), buka situs biasa di peramban untuk memunculkan layar masuk, selesaikan masuk, lalu tekan **Connect** (Hubungkan) lagi.
- **Tetap tidak terhubung setelah masuk.** Tunggu sebentar lalu tekan **Try again** (Coba lagi) (di Android: **Coba lagi**), atau periksa apakah Wi-Fi hotel memblokir port VPN ([Terhubung, tetapi tidak ada yang terbuka](connected-but-nothing-opens.id.md)).
- **Aplikasi tidak pernah meminta untuk melanjutkan.** Biarkan Proxy Workbench tetap terbuka saat masuk. Jika masih diam, tekan **Connect** (Hubungkan) secara manual.

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
