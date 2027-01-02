---
layout: guide
lang: id
title: "Pilih apa yang melewati VPN"
description: "Seluruh komputer atau hanya browser, semua situs atau hanya sebagian saja."
entrance: open
order: 8
---

# Pilih apa yang melewati VPN

[English](whole-computer.md)

Pada awalnya VPN melayani browser dan sebagian besar program. Beberapa program mengabaikannya dan tetap terhubung langsung seperti biasa. Satu sakelar mengarahkan semua program lewat VPN.

**Sakelar yang Anda perlukan: Seluruh komputer**

## Seluruh komputer

1. Buka Proxy Workbench, lalu pilih **Internet** di sebelah kiri. Belum punya aplikasinya? [Unduh](https://proxyworkbench.com/download.id.html) dan [buka dengan aman](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Tekan **Hubungkan** dan tunggu hingga muncul **Anda sudah terhubung**.
3. Tekan **Semua cara dan setelan**, lalu aktifkan **Seluruh komputer**. Anda melihat **Aktif, tanpa server** dan tidak ada sakelar itu? Aplikasi sedang bekerja tanpa server. Tekan **Hubungkan melalui server**, lalu aktifkan **Seluruh komputer**. Agar selalu melalui server, pilih **Semua cara dan setelan → Pilih situs yang melewati koneksi**, centang **Selalu sembunyikan alamat saya**, tekan **Simpan**, lalu hubungkan lagi.
4. Sistem meminta izin. Masukkan kata sandi di Mac atau Linux, atau tekan **Yes** (Ya) di Windows. Jendela itu milik sistem, dan aplikasi tidak melihat kata sandi Anda.
5. Tunggu hingga muncul tulisan **Semua browser dan aplikasi** di bawah sakelar.

![Halaman Semua cara dan setelan dengan sakelar Seluruh komputer dan tulisan Semua browser dan aplikasi](../assets/screenshots/open/whole-computer.webp)

Selama sakelar aktif, aplikasi hanya memakai jalur melalui server. Matikan kembali, dan VPN akan kembali melayani browser dan sebagian besar program saja. Tidak ada yang dipasang ke sistem, sehingga aplikasi akan meminta izin lagi setelah Anda memulainya ulang.

## Hanya beberapa situs

1. Tekan **Semua cara dan setelan**, lalu **Pilih situs yang melewati koneksi**.
2. Pilih salah satu dari tiga opsi:
   - **Semua.**
   - **Hanya situs dari daftar saya.** Semua situs lain terbuka langsung, seperti tanpa VPN.
   - **Semua, kecuali.** Cocok untuk bank dan situs lain yang menolak VPN.
3. Ketik situs, satu per baris.
4. Tekan **Simpan**.

Situs yang terbuka langsung selalu melihat alamat asli Anda.

## Hanya beberapa program

Di Windows dan Linux Anda dapat memilih cara kerja daftar program:

1. Tekan **Semua cara dan setelan**, lalu **Pilih situs yang melewati koneksi**.
2. Di bawah **Program**, pilih salah satu dari dua opsi:
   - **Program ini tanpa VPN.** Program tersebut terhubung langsung, sementara sisanya memakai VPN.
   - **Hanya program ini melalui VPN.** Semua sisanya terhubung langsung, termasuk DNS-nya.
3. Tambahkan program dengan **Pilih program**. Jika program menjalankan program lain, seperti peluncur game atau proses pembantu, tambahkan juga file tersebut.
4. Untuk **Hanya program ini melalui VPN**, aktifkan juga **Seluruh komputer, semua program (VPN)** lalu tekan **Simpan**. Proxy sistem tidak bisa membedakan antarprogram.

Saat **Hanya program ini melalui VPN** aktif dan tidak ada server yang merespons, hanya program dalam daftar yang kehilangan koneksi. Biarkan **Blokir internet jika koneksi terputus** tercentang: dengan begitu program tersebut tidak langsung terhubung saat VPN memulai ulang. Browser yang diarahkan secara manual ke port lokal aplikasi juga memakai VPN dalam mode ini. Jika daftar kosong, tombol **Hubungkan** tetap mati sampai Anda menambahkan program.

Di macOS, sistem tidak memberi tahu aplikasi secara andal program mana yang membuka koneksi, jadi pilihan ini disembunyikan di sana. Gunakan daftar situs di atas sebagai gantinya.

Di baris perintah, berikan `--device` dan satu atau lebih jalur `--only-app`:

```sh
proxy-workbench unblock up --device --only-app /usr/lib/firefox/firefox
```

## Jika VPN terputus

Agar situs tidak melihat alamat asli Anda saat VPN terputus, buka **Semua cara dan setelan → Pilih situs yang melewati koneksi**, centang **Blokir internet jika koneksi terputus**, lalu tekan **Simpan**. Situs di browser akan menunggu sampai VPN kembali. Program yang mengabaikan VPN tetap melewatinya secara langsung: untuk program itu aktifkan juga **Seluruh komputer**. Menutup aplikasi atau menekan **Putuskan** akan mengakhiri perlindungan ini.

## Jika tidak berhasil

- **Anda menutup jendela sistem.** Aktifkan kembali sakelar dan setujui.
- **Anda memakai komputer kantor atau sekolah.** Mungkin Anda tidak diizinkan. Biarkan sakelar mati: browser tetap berfungsi tanpanya.
- **VPN lain sedang aktif.** Matikan VPN lainnya lebih dulu.
- **Linux tidak menampilkan sakelar.** Desktop memerlukan `pkexec`. Pasang paket `polkit` (di beberapa sistem `pkexec`) lalu mulai ulang aplikasi.
- **Suatu situs menolak dibuka.** Tambahkan ke **Semua, kecuali**.

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
