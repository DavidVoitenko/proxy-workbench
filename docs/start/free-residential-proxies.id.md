---
layout: guide
lang: id
title: "Proxy rumahan gratis: dari mana asalnya dan mengapa berisiko"
description: "Bagaimana alamat proxy rumahan gratis muncul, apa risikonya, dan pilihan yang lebih aman."
entrance: proxies
order: 20.5
---

# Proxy rumahan gratis: dari mana asalnya dan mengapa berisiko

[English](free-residential-proxies.md)

Daftar, kanal obrolan, dan aplikasi terkadang menjanjikan "proxy residensial (rumahan) gratis", atau menawarkan akses VPN gratis dan bayaran kecil jika Anda berbagi internet rumah. Alamat-alamat ini jarang milik sukarelawan yang secara sadar setuju menjadi host bagi orang asing.

- **Dari mana asalnya:** (1) modul monetisasi yang disisipkan ke dalam VPN gratis, ekstensi peramban, gim, atau utilitas yang meneruskan lalu lintas orang asing melalui koneksi rumah pengguna; (2) router rumah, kamera, dan TV box murah yang terinfeksi lalu diubah menjadi node proxy tanpa sepengetahuan pemiliknya; (3) perangkat rumah yang salah konfigurasi sehingga terbuka ke internet.
- **Mengapa berisiko:** jika Anda memakai proxy seperti ini, siapa pun yang menjalankan node dapat melihat situs yang Anda buka serta membaca atau mengubah halaman yang tidak terenkripsi (`http://`). Jika perangkat Anda sendiri menjadi node, spam, scraping, atau penyalahgunaan milik orang asing keluar dari IP rumah Anda dan dapat menyebabkan pemblokiran akun atau pertanyaan dari penyedia internet Anda.

1. Jangan pernah memasukkan kata sandi, cookie, kartu pembayaran, atau data login pribadi melalui proxy gratis jenis apa pun ([Seberapa amankah ini?](is-it-safe.id.md)).
2. Untuk membaca halaman publik tanpa masuk akun, gunakan [Temukan proxy gratis yang berfungsi](find-free-proxies.id.md): Proxy Workbench memeriksa sertifikat dan membuang proxy yang ketahuan memalsukan halaman.
3. Untuk akses yang stabil atau tepercaya, sewa [server sendiri](buy-own-vpn.id.md) atau pilih penyedia proxy berbayar yang menjelaskan bagaimana alamatnya diperoleh dengan persetujuan pemilik.
4. Lindungi jaringan rumah Anda: hapus aplikasi dan ekstensi tidak dikenal bertema "VPN gratis" atau "dapatkan uang dari kuota menganggur", ubah kata sandi bawaan router, dan pasang pembaruan router.

## Jika tidak berhasil

- **Situs publik memblokir proxy pusat data.** Bandingkan jenis proxy, harga, dan pemeriksaannya di [VPN aman milik sendiri](buy-own-vpn.id.md#jika-anda-memerlukan-proxy-bukan-vpn).
- **Proxy gratis gagal dengan galat 403, 407, atau waktu habis.** Lihat [Mengapa proxy gratis gagal](../proxies/free-proxies-not-working.md).

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
