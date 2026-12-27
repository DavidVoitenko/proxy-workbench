---
layout: guide
lang: id
title: "Hubungkan skrip, agen AI, atau n8n"
description: "Dapatkan proxy yang berfungsi dari alamat lokal dan pilih cara terbaik untuk menghubungkan lebih banyak."
entrance: proxies
order: 23
---

# Hubungkan skrip, agen AI, atau n8n

[English](api-mcp-n8n.md)

Halaman ini untuk Anda yang menulis skrip atau membuat otomatisasi. Skrip Anda meminta ke aplikasi di komputer sendiri lalu mendapat proxy yang berfungsi. Tidak ada yang dibuka ke jaringan luar.

Pertama, [cari proxy gratis](find-free-proxies.id.md) atau [periksa daftar Anda sendiri](check-my-list.id.md). Proxy gratis dijalankan orang lain, jadi jangan kirim kata sandi atau data pribadi melaluinya.

**Tombol yang Anda perlukan: Copy** (Salin)

## Yang harus dilakukan

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis di sini dalam bahasa Inggris, dengan artinya dalam tanda kurung.

1. Buka Proxy Workbench, lalu pilih **Gateway** di sebelah kiri.
2. Buka **More settings** (Setelan lainnya). Di bagian bawah halaman, temukan baris **API for your programs:** (API untuk program Anda:) lalu klik **Copy** (Salin).
3. Tempel alamat yang disalin ke browser. Anda akan melihat satu proxy yang berfungsi. Muat ulang halaman untuk mendapatkan yang lain.
4. Gunakan alamat yang sama dalam skrip Anda:

   ```sh
   curl 'http://127.0.0.1:8765/random?protocol=socks5&format=txt'
   ```

<!-- screenshot: ../assets/screenshots/open/api-line.png | alt: The line API for your programs with the button Copy -->

## Saat Anda memerlukan lebih banyak

- **Menjalankan pemeriksaan dan membaca hasil dari program.** Aktifkan **Advanced mode** (Mode lanjutan) di bagian atas, buka **API Keys** (Kunci API), lalu klik **Issue the first key** (Terbitkan kunci pertama). Kunci rahasia hanya ditampilkan sekali. Setelah itu ikuti [panduan API](../automation/api.md).
- **Agen AI.** Server MCP lokal memberi tahu berapa banyak proxy yang berfungsi dan bagaimana proses pemeriksaan berjalan. Secara bawaan server ini hanya membaca hingga Anda memberi izin lebih. [Panduan MCP](../automation/mcp-status.md)
- **n8n.** Di server n8n Anda sendiri, pasang node komunitas `n8n-nodes-proxy-workbench`. [Panduan n8n](../automation/n8n.md)

## Jika tidak berhasil

- **Browser menampilkan pesan error, bukan proxy.** Mungkin saat ini belum ada proxy SOCKS5. Ubah `socks5` menjadi `all` di alamat tersebut, atau cari lagi.
- **Browser tidak bisa membuka alamat.** Proxy Workbench harus sedang berjalan di komputer yang sama. Bandingkan portnya dengan yang tertulis di aplikasi.
- **API menjawab 403.** Kunci tersebut tidak memiliki izin yang diperlukan. Terbitkan kunci lain dengan izin itu.
- **Anda memakai Docker.** Di dalam kontainer, `127.0.0.1` merujuk ke kontainer itu sendiri. Lihat [panduan Docker](../automation/docker.md).
- **Nama di sebelah kiri berbeda.** **Advanced mode** (Mode lanjutan) sedang aktif. Tekan di bagian atas untuk kembali ke tampilan sederhana yang dijelaskan halaman ini.

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
