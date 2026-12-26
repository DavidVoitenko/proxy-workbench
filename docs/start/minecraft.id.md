---
layout: guide
lang: id
title: "Server Minecraft menolak VPN atau proxy"
description: "Biarkan Minecraft terhubung langsung sementara aplikasi lain tetap memakai VPN, di komputer atau Android."
entrance: open
order: 23
---

# Server Minecraft menolak VPN atau proxy

[English](minecraft.md)

Server multipemain Minecraft menolak koneksi Anda saat VPN atau proxy aktif.

Banyak server multipemain memblokir alamat VPN dan proxy yang dikenal untuk mencegah bot dan penghindaran blokir akun. [Bantuan Minecraft](https://help.minecraft.net/hc/en-us) juga menyarankan untuk memeriksa VPN, proxy, firewall, NAT, dan port saat multipemain gagal. Buat pengecualian hanya jika Anda setuju menampilkan alamat IP Anda kepada server permainan. Program lain yang memakai file Java yang sama juga dapat keluar dari VPN.

## Di komputer

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis di sini dalam bahasa Inggris, dengan artinya dalam tanda kurung.

1. Buka Proxy Workbench, lalu pilih **Internet** di sebelah kiri. Belum punya aplikasinya? [Unduh](https://proxyworkbench.com/download.id.html) dan [buka dengan aman](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Tekan **All ways and settings** (Semua cara dan setelan), lalu **Choose which sites go through the connection** (Pilih situs yang lewat koneksi).
3. Di Windows atau Linux, di bawah **Programs without the VPN** (Program tanpa VPN), tekan **Choose a program** (Pilih program), lalu tambahkan Minecraft Launcher sekaligus file permainan atau Java yang dijalankannya (lihat [Satu program melalui VPN](one-program.id.md)).
4. Jika Mac Anda tidak memiliki pemilih program, pilih **Everything except** (Semua kecuali), lalu masukkan nama domain server tersebut. Ini juga mencakup subdomainnya.
5. Tekan **Save** (Simpan), mulai ulang Minecraft, lalu gabung ke server lagi.

## Di ponsel Android

1. Buka [Workbench VPN](phone-android.id.md), ketuk **Lainnya**, lalu **Aplikasi yang menggunakan VPN**.
2. Matikan Minecraft agar terhubung langsung sementara aplikasi lain tetap memakai VPN.
3. Tutup lalu buka kembali Minecraft.

Di komputer, daftar pengecualian dijeda selama **Always hide my address** (Selalu sembunyikan alamat saya) aktif. Selalu patuhi aturan masing-masing server terkait VPN dan proxy.

## Jika tidak berhasil

- Server tetap menolak Anda. Pastikan Anda sudah menambahkan file Java yang dipakai oleh launcher.
- Minecraft sendiri diblokir di jaringan Anda. Biarkan VPN aktif, nyalakan **Entire computer** (Seluruh komputer), lalu coba **Another server** (Server lain) atau [proxy sendiri](own-proxy.id.md) alih-alih mengecualikan permainan.
- Kesalahan multipemain lainnya. Pastikan versi permainan Anda cocok dengan server, lalu periksa tips akun atau firewall di [Bantuan Minecraft](https://help.minecraft.net/hc/en-us).

Ada yang tidak berfungsi? Tanyakan kepada AI atau hubungi proyek melalui [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
