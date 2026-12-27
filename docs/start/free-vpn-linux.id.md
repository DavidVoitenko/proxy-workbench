---
layout: guide
lang: id
title: "VPN gratis untuk Linux tanpa daftar"
description: "Jalankan Proxy Workbench di Linux lewat AppImage, pemasangan satu perintah, atau CLI, dengan aturan per aplikasi dan dukungan server tanpa layar."
entrance: open
order: 64
---

# VPN gratis untuk Linux tanpa daftar

[English](free-vpn-linux.md)

Proxy Workbench adalah VPN gratis dan sumber terbuka (AGPL-3.0-only) untuk desktop dan server Linux tanpa akun dan tanpa iklan. Gunakan AppImage, pemasang satu perintah, atau CLI terminal untuk mengarahkan peramban, satu program, atau seluruh mesin.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.id.html">Unduh Proxy Workbench</a></p>

## Cara memasang dan terhubung di Linux

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis dalam bahasa Inggris, dengan artinya dalam tanda kurung.

1. Unduh AppImage Linux dari [halaman unduhan](https://proxyworkbench.com/download.id.html) lalu periksa dengan `sha256sum 'FILE'`. Atau pasang dengan satu perintah: `curl -fsSL https://proxyworkbench.com/install.sh | sh` ([selengkapnya](connect.id.md#one-command)).
2. Jika memakai AppImage secara langsung, jalankan `chmod u+x 'FILE'` lalu buka. Aplikasi akan terbuka di peramban Anda.
3. Pilih **Internet** di sebelah kiri, lalu tekan **Connect** (Hubungkan).
4. Baca catatan pertama tentang server gratis, lalu pilih **Got it, connect** (Mengerti, hubungkan), atau **Only without other people’s servers** (Hanya tanpa server milik orang lain) untuk melewatinya.
5. Untuk alat terminal dan aplikasi yang mengabaikan proxy sistem, aktifkan [**Entire computer** (Seluruh komputer)](whole-computer.id.md) lalu setujui jendela `polkit`/`pkexec`.

Server gratis dijalankan oleh orang asing: hindari kata sandi, layanan bank, dan kunci kerja melaluinya ([Seberapa amankah ini?](is-it-safe.id.md)). Jika lebih suka jendela desktop WireGuard, lihat [WireGuard di Linux dengan jendela](wireguard-linux-window.id.md).

## Apakah berfungsi di server Linux tanpa layar?

Ya. Dengan kernel 5.12 atau lebih baru, `sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5` mengarahkan seluruh server melalui alamat Anda dan menjaga port SSH tetap dapat dijangkau. Langkah lengkap dan penyiapan `systemd`: [Arahkan seluruh Linux melalui satu alamat](linux-whole-system.id.md).

## Bisakah saya mengarahkan hanya satu program Linux melalui VPN?

Ya. Di aplikasi desktop, pilih **Only these programs through the VPN** (Hanya program ini melalui VPN) di **Choose which sites go through the connection → Programs** (Pilih situs yang melewati koneksi → Program), lalu aktifkan **Entire computer** (Seluruh komputer). Di terminal, berikan `--device --only-app /path/to/program` ([selengkapnya](whole-computer.id.md#hanya-beberapa-program)).

## Bagaimana cara menghapus Proxy Workbench dengan bersih?

Jalankan `curl -fsSL https://proxyworkbench.com/install.sh | sh -s -- --uninstall` untuk menghapus aplikasi sambil menyimpan data Anda, setelah setelan proxy sistem dipulihkan. Lihat [Hapus aplikasi](remove-the-app.id.md) jika ada yang perlu dibersihkan secara manual.

## Jika tidak berhasil

- **Sakelar Entire computer (Seluruh komputer) tersembunyi.** Pasang `polkit` (`pkexec` di sebagian distribusi) lalu mulai ulang aplikasi.
- **VPN lain (WireGuard, Tailscale) sedang aktif.** `--device` menolak menimpanya; putuskan dulu atau gunakan mode peramban saja.
- **AppImage tidak mau berjalan.** Periksa `chmod u+x 'FILE'` dan apakah sistem Anda mendukung FUSE, atau coba CLI terminal.
- **Server gratis sering terputus.** Untuk server harian atau komputer kerja, [server sendiri](own-server.id.md) lebih stabil.

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
