---
layout: guide
lang: id
title: "VPN gratis untuk Mac tanpa daftar"
description: "Gunakan Proxy Workbench di macOS (Apple Silicon dan Intel) tanpa akun atau iklan, termasuk Safari dan mode seluruh Mac."
entrance: open
order: 62
---

# VPN gratis untuk Mac tanpa daftar

[English](free-vpn-mac.md)

Proxy Workbench adalah VPN gratis dan sumber terbuka untuk macOS (Apple Silicon dan Intel) tanpa akun, tanpa iklan, dan tanpa pendaftaran. Secara bawaan, aplikasi mengatur proxy sistem macOS sehingga Safari dan peramban lain langsung berfungsi, lalu memulihkan setelan Anda saat diputuskan.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.id.html">Unduh Proxy Workbench</a></p>

## Cara terhubung di Mac

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis dalam bahasa Inggris, dengan artinya dalam tanda kurung.

1. Unduh file `.dmg` untuk Mac Anda dari [halaman unduhan](https://proxyworkbench.com/download.id.html) (atau pasang lewat Terminal: `curl -fsSL https://proxyworkbench.com/install.sh | sh`) lalu periksa checksum SHA-256 terlebih dahulu.
2. Buka image disk tersebut lalu seret Proxy Workbench ke **Applications**.
3. Jalankan aplikasi. Jika macOS mengatakan tidak dapat memverifikasi aplikasi, klik **Done**, buka **System Settings → Privacy & Security → Security**, lalu klik **Open Anyway** ([selengkapnya](../program/download-warnings.md#if-your-system-warns-about-a-download)).
4. Pilih **Internet** di sebelah kiri, lalu tekan **Connect** (Hubungkan). Konfirmasikan kata sandi administrator macOS jika sistem meminta izin mengubah setelan proxy.
5. Tunggu sampai muncul **You are connected** (Terhubung) atau **On, without a server** (Aktif, tanpa server). Putuskan dari aplikasi atau dari ikon bilah menu di dekat jam.

Server gratis dijalankan oleh orang asing: jangan membuka layanan bank, memasukkan kata sandi, atau mengelola dokumen kerja melaluinya ([Seberapa amankah ini?](is-it-safe.id.md)). Untuk program yang mengabaikan proxy sistem, aktifkan [**Entire computer** (Seluruh komputer)](whole-computer.id.md).

## Mengapa macOS mengatakan tidak dapat memverifikasi aplikasi?

Build Mac belum memiliki tanda tangan Apple Developer berbayar, sehingga Gatekeeper memberi peringatan bahkan untuk file asli. Pesan itu tidak berarti ditemukan malware. Periksa checksum SHA-256 di halaman unduhan sebelum memakai **Open Anyway**.

## Apakah berfungsi dengan Safari?

Ya. Dalam mode bawaan **Browser and most programs** (Browser dan sebagian besar program), Proxy Workbench memperbarui setelan proxy HTTP dan HTTPS macOS, sehingga Safari memakai koneksi ini tanpa ekstensi peramban apa pun ([panduan Safari di Mac](safari-mac.id.md)).

## Bisakah saya memilih aplikasi tertentu saja untuk melewati VPN di Mac?

Tidak. macOS tidak memberi tahu aplikasi secara andal program mana yang membuka koneksi, sehingga daftar per aplikasi disembunyikan di Mac. Gunakan **Everything except** (Semua kecuali) atau **Only sites from my list** (Hanya situs dari daftar saya) di **Choose which sites go through the connection** (Pilih situs yang melewati koneksi) sebagai gantinya ([selengkapnya](whole-computer.id.md#hanya-beberapa-situs)).

## Jika tidak berhasil

- **Safari masih menampilkan negara lama Anda.** Jeda iCloud Private Relay di setelan macOS atau aktifkan [**Entire computer** (Seluruh komputer)](whole-computer.id.md) ([panduan Safari](safari-mac.id.md)).
- **Tombol Open Anyway tidak muncul.** Jalankan aplikasi sekali terlebih dahulu agar macOS mencatat percobaan tersebut; tombol itu muncul selama sekitar satu jam.
- **Tidak ada tombol Done.** Anda memakai macOS 14 atau yang lebih lama. Klik **Cancel**, tahan Control lalu klik aplikasi di **Applications**, pilih **Open**, lalu **Open** sekali lagi.
- **VPN lain sedang aktif.** Putuskan VPN lain terlebih dahulu, atau lihat [Terhubung, tetapi tidak ada yang terbuka](connected-but-nothing-opens.id.md).
- **Tidak ada internet setelah aplikasi berhenti mendadak.** Buka ulang Proxy Workbench untuk memulihkan setelan proxy, atau ikuti [Perbaiki internet setelah VPN](fix-internet.id.md).

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
