---
layout: guide
lang: id
title: "Satu program melalui VPN"
description: "Arahkan satu program agar tidak melalui VPN, atau hanya satu program yang menggunakannya."
entrance: open
order: 9
---

# Satu program melalui VPN

[English](one-program.md)

Sebuah permainan atau aplikasi bank menolak bekerja dengan VPN? Biarkan program itu terhubung langsung ke internet. Atau sebaliknya: hanya satu program yang memerlukan VPN.

## Satu program tanpa VPN, di komputer

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis di sini dalam bahasa Inggris, dengan artinya dalam tanda kurung.

1. Buka Proxy Workbench, lalu pilih **Internet** di sebelah kiri. Belum punya aplikasinya? [Unduh](https://proxyworkbench.com/download.id.html) dan [buka dengan aman](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Tekan **All ways and settings** (Semua cara dan setelan), lalu **Choose which sites go through the connection** (Pilih situs mana yang melewati koneksi).
3. Di bawah **Programs without the VPN** (Program tanpa VPN), tekan **Choose a program** (Pilih program), lalu pilih filenya. Program langsung tersimpan.
4. Program itu menjalankan program lain, misalnya permainan dari peluncur? Tambahkan program itu juga.

Pada program ini, situs melihat alamat asli Anda. Daftar ini menunggu selama **Always hide my address** (Selalu sembunyikan alamat saya) aktif. Di Mac dengan macOS 27 tombol ini tidak ada: Mac ini tidak membedakan antarprogram. Pilih **Everything except** (Semua kecuali), lalu tulis alamat situsnya sebagai gantinya.

## Hanya satu program melalui VPN, di komputer

1. Di tempat yang sama, pilih **Only programs that I set up myself** (Hanya program yang saya atur sendiri), lalu tekan **Save** (Simpan).
2. Tekan **Connect** (Hubungkan), lalu buka **Details** (Detail). Salin **Local address** (Alamat lokal).
3. Di setelan program Anda, cari bagian proxy lalu masukkan alamat ini.

Peramban dan semua program lainnya akan terhubung ke internet seperti biasa.

## Di ponsel Android

1. Di [Workbench VPN](phone-android.id.md), ketuk **Lainnya**, lalu **Aplikasi yang menggunakan VPN**.
2. Matikan aplikasi yang harus tetap berada di luar VPN. Tersedia ruang untuk 50 aplikasi.

## Jika tidak berhasil

- **Program tetap melalui VPN.** Tutup lalu jalankan kembali. Di Linux, pilih file program aslinya, biasanya di `/usr/lib` atau `/opt`. Snap, Flatpak, dan AppImage tidak dapat digunakan dengan cara ini.
- **Baris menampilkan “not found” (tidak ditemukan).** Pembaruan telah memindahkan program tersebut. Hapus barisnya, lalu pilih kembali.
- **Program tidak memiliki kolom untuk proxy.** Jika begitu, [**Entire computer** (Seluruh komputer)](whole-computer.id.md) dengan daftar program yang dikecualikan adalah cara yang lebih mudah.

Ada yang tidak berfungsi? Tanyakan kepada kecerdasan buatan atau tulis ke proyek ini di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
