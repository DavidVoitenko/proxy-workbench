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

**Sakelar yang Anda perlukan: Entire computer** (Seluruh komputer)

## Seluruh komputer

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis di sini dalam bahasa Inggris, dengan artinya dalam tanda kurung.

1. Buka Proxy Workbench, lalu pilih **Internet** di sebelah kiri. Belum punya aplikasinya? [Unduh](https://proxyworkbench.com/download.id.html) dan [buka dengan aman](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Tekan **Connect** (Hubungkan) dan tunggu hingga muncul **You are connected** (Terhubung).
3. Tekan **All ways and settings** (Semua cara dan setelan), lalu aktifkan **Entire computer** (Seluruh komputer). Anda melihat **On, without a server** (Aktif, tanpa server) dan tidak ada sakelar itu? Aplikasi sedang bekerja tanpa server. Tekan **Connect through a server** (Hubungkan melalui server), lalu aktifkan **Entire computer** (Seluruh komputer). Agar selalu melalui server, pilih **All ways and settings → Choose which sites go through the connection** (Semua cara dan setelan → Pilih situs yang melewati koneksi), centang **Always hide my address** (Selalu sembunyikan alamat saya), tekan **Save** (Simpan), lalu hubungkan lagi.
4. Sistem meminta izin. Masukkan kata sandi di Mac atau Linux, atau tekan **Yes** (Ya) di Windows. Jendela itu milik sistem, dan aplikasi tidak melihat kata sandi Anda.
5. Tunggu hingga muncul tulisan **All browsers and apps** (Semua browser dan aplikasi) di bawah sakelar.

![Halaman All ways and settings dengan sakelar Entire computer dan tulisan All browsers and apps](../assets/screenshots/open/whole-computer.webp)

Selama sakelar aktif, aplikasi hanya memakai jalur melalui server. Matikan kembali, dan VPN akan kembali melayani browser dan sebagian besar program saja. Tidak ada yang dipasang ke sistem, sehingga aplikasi akan meminta izin lagi setelah Anda memulainya ulang.

## Hanya beberapa situs

1. Tekan **All ways and settings** (Semua cara dan setelan), lalu **Choose which sites go through the connection** (Pilih situs yang melewati koneksi).
2. Pilih salah satu dari tiga opsi:
   - **Everything.** (Semuanya.)
   - **Only sites from my list.** (Hanya situs dari daftar saya.) Semua situs lain terbuka langsung, seperti tanpa VPN.
   - **Everything except.** (Semua kecuali.) Cocok untuk bank dan situs lain yang menolak VPN.
3. Ketik situs, satu per baris.
4. Tekan **Save** (Simpan).

Situs yang terbuka langsung selalu melihat alamat asli Anda.

## Hanya beberapa program

Di Windows dan Linux Anda dapat memilih cara kerja daftar program:

1. Tekan **All ways and settings** (Semua cara dan setelan), lalu **Choose which sites go through the connection** (Pilih situs yang melewati koneksi).
2. Di bawah **Programs** (Program), pilih salah satu dari dua opsi:
   - **These programs without the VPN.** (Program ini tanpa VPN.) Program tersebut terhubung langsung, sementara sisanya memakai VPN.
   - **Only these programs through the VPN.** (Hanya program ini melalui VPN.) Semua sisanya terhubung langsung, termasuk DNS-nya.
3. Tambahkan program dengan **Choose a program** (Pilih program). Jika program menjalankan program lain, seperti peluncur game atau proses pembantu, tambahkan juga file tersebut.
4. Untuk **Only these programs through the VPN**, aktifkan juga **Whole computer, every program (VPN)** (Seluruh komputer, semua program (VPN)) lalu tekan **Save** (Simpan). Proxy sistem tidak bisa membedakan antarprogram.

Saat **Only these programs through the VPN** aktif dan tidak ada server yang merespons, hanya program dalam daftar yang kehilangan koneksi. Biarkan **Stay offline if the connection drops** (Tetap offline jika koneksi terputus) tercentang: dengan begitu program tersebut tidak langsung terhubung saat VPN memulai ulang. Browser yang diarahkan secara manual ke port lokal aplikasi juga memakai VPN dalam mode ini. Jika daftar kosong, tombol **Connect** (Hubungkan) tetap mati sampai Anda menambahkan program.

Di macOS, sistem tidak memberi tahu aplikasi secara andal program mana yang membuka koneksi, jadi pilihan ini disembunyikan di sana. Gunakan daftar situs di atas sebagai gantinya.

Di baris perintah, berikan `--device` dan satu atau lebih jalur `--only-app`:

```sh
proxy-workbench unblock up --device --only-app /usr/lib/firefox/firefox
```

## Jika VPN terputus

Agar situs tidak melihat alamat asli Anda saat VPN terputus, buka **All ways and settings → Choose which sites go through the connection** (Semua cara dan setelan → Pilih situs yang melewati koneksi), centang **Stay offline if the connection drops** (Tetap offline jika koneksi terputus), lalu tekan **Save** (Simpan). Situs di browser akan menunggu sampai VPN kembali. Program yang mengabaikan VPN tetap melewatinya secara langsung: untuk program itu aktifkan juga **Entire computer** (Seluruh komputer). Menutup aplikasi atau menekan **Disconnect** (Putuskan) akan mengakhiri perlindungan ini.

## Jika tidak berhasil

- **Anda menutup jendela sistem.** Aktifkan kembali sakelar dan setujui.
- **Anda memakai komputer kantor atau sekolah.** Mungkin Anda tidak diizinkan. Biarkan sakelar mati: browser tetap berfungsi tanpanya.
- **VPN lain sedang aktif.** Matikan VPN lainnya lebih dulu.
- **Linux tidak menampilkan sakelar.** Desktop memerlukan `pkexec`. Pasang paket `polkit` (di beberapa sistem `pkexec`) lalu mulai ulang aplikasi.
- **Suatu situs menolak dibuka.** Tambahkan ke **Everything except** (Semua kecuali).

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
