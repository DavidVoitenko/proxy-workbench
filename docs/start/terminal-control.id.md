---
layout: guide
lang: id
title: "Kendalikan Proxy Workbench dari terminal"
description: "Hubungkan, periksa status dan situs, lalu putuskan koneksi tanpa membuka jendela aplikasi."
entrance: expert
order: 35
---

# Kendalikan Proxy Workbench dari terminal

[English](terminal-control.md)

Anda ingin menghubungkan, memeriksa apakah suatu situs terbuka, dan memutuskan koneksi dari terminal tanpa membuka jendela, atau mengendalikan koneksi yang sudah berjalan.

Dengan paket Python, perintahnya adalah `proxy-workbench`. Dengan pemasang Windows, perintahnya adalah `proxy-workbench-cli`.

1. Pasang komponen koneksi sekali jika belum ada: `proxy-workbench unblock install`. Jika unduhan diblokir, sertakan arsip Mihomo atau file `.pwopen` yang sudah disimpan dengan `--file FILE`.
2. Opsional: simpan kunci atau proxy Anda sendiri dengan `proxy-workbench unblock add` (tempel baris lalu tekan Ctrl+D) atau `proxy-workbench unblock add --file FILE`. Lewati langkah ini untuk mode otomatis.
3. Hubungkan dan biarkan terminal ini tetap terbuka:

   ```sh
   proxy-workbench unblock up --auto --system-proxy
   ```

   Tambahkan `--agree` untuk mengizinkan server publik tanpa pertanyaan, atau gunakan `--own` khusus untuk kunci Anda sendiri. Hapus `--system-proxy` jika hanya ingin proxy lokal `127.0.0.1:PORT` (HTTP dan SOCKS5). Tambahkan `--try-minutes 5` agar terputus sendiri setelah lima menit.
4. Di terminal kedua, periksa status dan situs:

   ```sh
   proxy-workbench unblock status
   proxy-workbench unblock check example.com
   ```

   Tanpa nama situs, `check` menguji layanan AI.
5. Putuskan koneksi dengan menekan `Ctrl+C` di terminal pertama, atau jalankan `proxy-workbench unblock down` dari terminal lain.
6. Untuk skrip, tambahkan `--json` ke `up`, `status`, `check`, atau `down`.

## Jika tidak berhasil

- **Komponen tidak ada (`core_missing`).** Jalankan `proxy-workbench unblock install` terlebih dahulu, atau tambahkan `--archive FILE` ke `up`.
- **Tidak ada kunci tersimpan.** Jalankan `proxy-workbench unblock add` atau sertakan `--auto --agree` pada `up`.
- **Terminal lain tidak melihat koneksi.** Berikan `--data FOLDER` yang sama kepada kedua perintah.
- **Setelan jaringan tetap berubah setelah aplikasi berhenti mendadak.** Jalankan `proxy-workbench unblock recover`.
- **Opsi lainnya.** Lihat [Semua tentang koneksi](../vpn/connection-control.md) dan [Server Linux tanpa layar](../vpn/linux-server.md).

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
