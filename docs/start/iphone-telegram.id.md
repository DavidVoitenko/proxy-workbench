---
layout: guide
lang: id
title: "VPN gratis di iPhone melalui Telegram Mini App"
description: "Cara kerja halaman iPhone satu ketuk kami di Safari dan di dalam Telegram, mengapa Safari terbuka lebih dulu sebelum aplikasi VPN, dan langkah jika Telegram diblokir."
entrance: open
order: 14.8
---

# VPN gratis di iPhone melalui Telegram Mini App

[English](iphone-telegram.md)

Telegram tidak dapat mengaktifkan VPN di iPhone sendiri: Apple hanya mengizinkan hal itu untuk aplikasi yang terpasang. Telegram Mini App bahkan tidak bisa membuka aplikasi lain secara langsung, karena Telegram hanya mengizinkannya membuka tautan `http` dan `https` biasa.

[Halaman VPN iPhone](https://proxyworkbench.com/iphone.id.html) kami bekerja langsung di Safari maupun sebagai Telegram Mini App tanpa server atau backend bot.

## Cara menghubungkan

1. Buka [halaman VPN iPhone](https://proxyworkbench.com/iphone.id.html) (atau buka dari bot proyek di dalam Telegram setelah dipublikasikan).
2. Pilih **Karing**, **Hiddify**, atau **Happ**, lalu pasang dari App Store jika Anda belum memilikinya.
3. Pilih sebuah negara (hindari negara Anda sendiri) atau biarkan **All countries** (Semua negara).
4. Ketuk **Add to Karing** (Tambahkan ke Karing) (atau aplikasi pilihan Anda).
   - Di **Safari**, peramban langsung meminta izin untuk membuka aplikasi.
   - Di **Telegram**, Safari terbuka terlebih dahulu dengan satu tombol. Ketuk **Open** (Buka) di sana, lalu konfirmasi pada prompt yang muncul.
5. Konfirmasi penambahan langganan di dalam aplikasi lalu tekan hubungkan. Pertama kali, iPhone meminta izin konfigurasi VPN: ketuk **Izinkan** lalu masukkan kode sandi Anda.

Untuk tangkapan layar langkah demi langkah dan pemecahan masalah tiap aplikasi, lihat [VPN gratis di iPhone tanpa komputer](iphone-without-computer.id.md), [tabel lima aplikasi gratis](iphone-apps.id.md), dan [pemilih cara untuk iPhone](iphone.id.md).

## Keamanan dan privasi

- Orang asing menjalankan server gratis dan dapat melihat situs yang Anda buka. Jangan masukkan kata sandi atau membuka bank melalui server tersebut.
- **Orang lain yang membuat aplikasi ini.** Pastikan nama pengembang di App Store benar (Supernova Nebula LLC untuk Karing, Holistic Resilience untuk Hiddify, Flyfrog LLC untuk Happ).
- **Tidak ada data yang dibaca dari Telegram.** Halaman kami tidak memuat skrip eksternal dari `telegram.org`. Saat dibuka di dalam Telegram, halaman langsung menghapus data peluncuran Telegram (nama, ID akun, dan bahasa) dari alamat halaman, tidak pernah membacanya, dan tidak mengirim apa pun ke proyek. GitHub melihat alamat IP Anda saat memuat halaman dan daftar server, seperti situs web pada umumnya.

## Telegram tidak terbuka?

Mini App tidak bisa dimuat saat Telegram sendiri diblokir. Buka [halaman VPN iPhone](https://proxyworkbench.com/iphone.id.html) langsung di Safari, atau lihat [Proxy gratis yang berfungsi untuk Telegram](free-telegram-proxy.id.md) untuk proxy SOCKS5 gratis dan jembatan lokal komputer.

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
