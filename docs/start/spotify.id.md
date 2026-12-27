---
layout: guide
lang: id
title: "Spotify melalui Proxy Workbench"
description: "Masukkan alamat proxy lokal di Spotify pada komputer, atau hubungkan Spotify di Android."
entrance: open
order: 25
---

# Spotify melalui Proxy Workbench

[English](spotify.md)

Spotify tidak terbuka di jaringan Anda, atau Anda hanya ingin aplikasi Spotify di komputer memakai Proxy Workbench.

## Di komputer

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis dalam bahasa Inggris, dengan artinya dalam tanda kurung.

1. Buka Proxy Workbench, lalu pilih **Internet** di sebelah kiri. Belum punya aplikasinya? [Unduh](https://proxyworkbench.com/download.id.html) dan [buka dengan aman](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Tekan **All ways and settings** (Semua cara dan setelan), lalu **Choose which sites go through the connection** (Pilih situs mana yang melewati koneksi).
3. Pilih **Only programs that I set up myself** (Hanya program yang saya atur sendiri) lalu tekan **Save** (Simpan), atau biarkan mode VPN biasa aktif jika aplikasi lain juga memerlukannya; lihat [Satu program melalui VPN](one-program.id.md).
4. Pilih **Country** (Negara) jika perlu. Tekan **Connect** (Hubungkan). Aplikasi lain tetap memakai koneksi biasa dan dapat menampilkan alamat Anda.
5. Buka **Details** (Detail) lalu salin **Local address** (Alamat lokal: `127.0.0.1` dan nomor port).
6. Di aplikasi desktop Spotify, buka menu profil → Settings, gulir ke Proxy settings, pilih HTTP atau SOCKS5, masukkan `127.0.0.1` dan port tersebut, lalu mulai ulang Spotify.

## Di ponsel Android

Spotify di Android tidak memiliki kolom proxy. Buka [Workbench VPN](phone-android.id.md), pilih negara yang didukung di bawah **Negara**, lalu ketuk **Hubungkan**.

## Aturan Spotify

[Spotify Abuse Detection](https://support.spotify.com/us/article/abuse-detection/) menyatakan bahwa VPN atau proxy dapat memicu kesalahan perlindungan dan meminta pengguna menonaktifkannya. Negara akun Anda terikat pada tempat Anda mendaftar dan metode pembayaran Anda ([Setelan negara atau wilayah Spotify](https://support.spotify.com/us/article/country-region-settings/)). Jangan masukkan kata sandi atau kartu pembayaran Spotify Anda melalui server publik gratis ([Seberapa amannya?](is-it-safe.id.md)).

## Jika tidak berhasil

- Spotify mengatakan tidak dapat memproses permintaan. Tekan **Another server** (Server lain) atau coba [proxy Anda sendiri](own-proxy.id.md) jika alamat bersama ditandai.
- Bagian Proxy tidak ada atau tidak berfungsi. Kembalikan proxy Spotify ke No Proxy atau Auto-detect, lalu kembalikan Proxy Workbench ke **Everything** (Semua) dan aktifkan **Entire computer** (Seluruh komputer; [Pilih apa yang melewati VPN](whole-computer.id.md)).
- Spotify berhenti berfungsi setelah Anda menutup Proxy Workbench. Kembalikan setelan proxy Spotify ke Auto-detect atau No Proxy saat aplikasi tidak berjalan.

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
