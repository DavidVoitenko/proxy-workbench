---
layout: guide
lang: id
title: "Proxy gratis yang berfungsi untuk Telegram"
description: "Aktifkan Telegram dengan jembatan lokal tanpa server orang lain, proxy SOCKS5 gratis yang diperiksa setiap 3 jam, atau VPN satu tombol."
entrance: open
order: 7.5
---

# Proxy gratis yang berfungsi untuk Telegram

[English](free-telegram-proxy.md)

Anda punya tiga cara di Proxy Workbench: jembatan lokal di komputer tanpa server pihak ketiga, proxy SOCKS5 gratis yang sudah diperiksa dari [halaman server](https://proxyworkbench.com/servers.id.html#links-proxies) atau aplikasi, atau VPN penuh dengan satu tombol.

**Tombol yang Anda perlukan: Turn on for Telegram (Aktifkan untuk Telegram)**

## 1. Jembatan lokal di komputer (tanpa server pihak ketiga)

Paling cocok untuk bertukar pesan di komputer tanpa mengirim lalu lintas lewat server orang lain:

1. Buka Proxy Workbench, lalu pilih **Internet**.
2. Buka **All ways and settings → Free ways: without a server, Telegram → Telegram** (Semua cara dan setelan → Cara gratis: tanpa server, Telegram → Telegram).
3. Tekan **Turn on for Telegram** (Aktifkan untuk Telegram), lalu **Open in Telegram** (Buka di Telegram).
4. Di Telegram, tekan **Connect Proxy** (`127.0.0.1`). Biarkan Proxy Workbench tetap berjalan selama Anda mengobrol.

Langkah lengkap dan cara mematikannya nanti: [Kembalikan Telegram](telegram.id.md).

## 2. Proxy SOCKS5 gratis yang sudah diperiksa

- **Dari halaman aktif:** buka [servers.id.html](https://proxyworkbench.com/servers.id.html#links-proxies) dan salin `proxies/socks5.txt` (diperbarui setiap 3 jam oleh pemeriksaan GitHub; gunakan tautan **cermin** jika GitHub tidak terbuka). Tempel alamatnya di setelan proxy Telegram.
- **Di aplikasi komputer:** pilih **Check → More settings** (Periksa → Setelan lainnya), pilih **Telegram web page** (Halaman web Telegram) di bagian **What do you need?** (Apa yang Anda perlukan?), lalu tekan **Find** (Cari). Tekan **Copy** (Salin) untuk mendapatkan daftar alamat yang berfungsi, atau aktifkan **Gateway** (`127.0.0.1:8899`) lalu tekan **Open in Telegram Desktop** (Buka di Telegram Desktop). Lihat [Cari proxy gratis](find-free-proxies.id.md) dan [Satu alamat untuk program saya](one-address.id.md).
- **Di ponsel Android:** di **Workbench VPN**, buka **More → Free proxies → Find proxies** (**Lainnya → Proxy gratis → Cari proxy**), saring berdasarkan **SOCKS5**, salin alamatnya lalu tempel di setelan proxy Telegram.

## Fakta jujur tentang proxy gratis untuk Telegram

- **Panggilan suara dan video:** pemeriksaan **Telegram web page** (Halaman web Telegram) hanya menguji halaman web publik, bukan panggilan. Sebagian besar proxy SOCKS5 gratis dan gateway lokal tidak meneruskan UDP. Untuk panggilan, hubungkan dengan satu tombol dan aktifkan [**Entire computer**](whole-computer.id.md) (Seluruh komputer), atau gunakan **Workbench VPN** di Android dengan server yang meneruskan UDP.
- **Masa pakai singkat:** proxy gratis cepat berhenti berfungsi. Periksa ulang tepat sebelum digunakan.
- **Keamanan:** proxy gratis dijalankan orang asing. Proxy Workbench tidak pernah meminta kode masuk atau kata sandi Telegram Anda ([FAQ Telegram](https://telegram.org/faq)). Telegram tetap mengenkripsi pesan Anda seperti biasa.
- **Proxy sendiri:** jika Anda punya daftar SOCKS5 atau MTProto sendiri, lihat [Pindahkan setelan SOCKS5 dan MTProto pribadi](../gateway/telegram-profile.md).

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
