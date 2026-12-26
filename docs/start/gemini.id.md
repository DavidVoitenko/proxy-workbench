---
layout: guide
lang: id
title: "Gemini tidak tersedia meskipun memakai VPN"
description: "Periksa alamat server, cookie browser, dan negara akun Google langkah demi langkah."
entrance: open
order: 28
---

# Gemini tidak tersedia meskipun memakai VPN

[English](gemini.md)

Google Gemini mengatakan tidak didukung di negara Anda atau menolak terbuka meskipun VPN Anda sudah terhubung.

## Yang perlu diperiksa langkah demi langkah

1. Di komputer, buka **All ways and settings** (Semua cara dan setelan), lalu **For AI services: ChatGPT, Claude, Gemini** (Untuk layanan AI: ChatGPT, Claude, Gemini), centang Gemini, lalu tekan **Find a way and connect** (Cari cara dan hubungkan) ([ChatGPT dan layanan AI lainnya](ai-services.id.md)). Di Android, buka **Lainnya** → **Untuk layanan AI**, lalu pilih Gemini.
2. Periksa negara yang dilihat situs di [halaman pemeriksaan koneksi](https://proxyworkbench.com/vpn-check.id.html), lalu bandingkan dengan daftar [negara yang mendukung Gemini](https://support.google.com/gemini/answer/13594961) dari Google.
3. Buka `gemini.google.com` di jendela pribadi baru untuk menguji tanpa cookie yang tersimpan.
4. Periksa negara akun Google, syarat usia, dan profil pembayaran Anda. Google memeriksa afiliasi akun serta aturan kerja, sekolah, atau Family Link, bukan hanya alamat IP Anda. Jika Anda sudah pindah permanen dan negara yang tercantum salah, tinjau [formulir asosiasi negara Google](https://policies.google.com/country-association-form).
5. Jika Anda memakai aplikasi seluler Gemini, perlu diingat daftar negara yang didukung bisa berbeda dari versi web dan juga bergantung pada negara Google Play Anda.

Server publik gratis sering diblokir Google atau ditandai untuk verifikasi. Jangan masukkan kata sandi Google Anda melalui server milik orang asing ([Seberapa amankah ini?](is-it-safe.id.md)). Untuk masuk secara rutin, gunakan [server sendiri](own-server.id.md) atau [proxy sendiri](own-proxy.id.md).

## Jika tidak berhasil

- Server ditolak. Coba **Another server** (Server lain) atau pilih negara lain di **For AI services** (**Untuk layanan AI**).
- Akun kerja, sekolah, atau yang dikelola. Administrator dapat menonaktifkan Gemini tanpa memandang lokasi atau VPN Anda.
- Google meminta Anda membuktikan bahwa Anda manusia. Selesaikan pemeriksaan itu sendiri di browser. Proxy Workbench tidak pernah menyelesaikannya untuk Anda.

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
