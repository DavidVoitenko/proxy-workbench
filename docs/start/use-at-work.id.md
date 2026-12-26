---
layout: guide
lang: id
title: "Bolehkah memakai Proxy Workbench di tempat kerja?"
description: "Penggunaan komersial dan internal diizinkan di bawah AGPL-3.0 dan GPL-3.0. Arti lisensi dengan bahasa sederhana dan hal yang perlu ditanyakan ke admin TI."
entrance: open
order: 4.8
---

# Bolehkah memakai Proxy Workbench di tempat kerja?

[English](use-at-work.md)

Ya. Lisensi sumber terbuka Proxy Workbench mengizinkan pemakaian gratis di perusahaan, termasuk untuk keperluan komersial dan internal. Sebelum memasangnya di komputer kerja atau menjalankannya di jaringan perusahaan, tanyakan dulu kepada admin TI Anda. Halaman ini bukan nasihat hukum.

## AGPL-3.0 dan GPL-3.0 dengan bahasa sederhana

- **Program komputer, paket Python, dan kontainer:** [AGPL-3.0-only](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE).
- **Aplikasi Android:** [GPL-3.0](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE) (mesin Mihomo ada di dalamnya).
- **Penggunaan internal dan komersial:** diizinkan secara gratis. Menjalankan salinan di dalam satu organisasi tidak dianggap distribusi ([GNU GPL FAQ](https://www.gnu.org/licenses/gpl-faq.html#InternalDistribution)).
- **Perubahan yang disimpan di dalam perusahaan:** Anda tidak wajib menerbitkannya jika tidak ada orang di luar organisasi yang menerima salinan ubahan atau mengaksesnya melalui jaringan.
- **Perubahan yang dibagikan keluar atau lewat jaringan:** jika Anda memberikan salinan ubahan kepada orang lain, atau menurut AGPL-3.0 membiarkan pengguna luar memakai versi ubahan melalui jaringan, Anda harus memberikan kode sumber perubahannya di bawah lisensi yang sama ([AGPL-3.0](https://www.gnu.org/licenses/agpl-3.0.html)).
- **Tidak ada jaminan.** Selengkapnya: [Lisensi](../program/licences.md).

## Komputer kerja dan data perusahaan

1. **Tanyakan dulu kepada admin TI Anda.** Kebijakan perusahaan sering membatasi pemasangan aplikasi, perubahan setelan proxy/DNS, atau cara melewati firewall kantor.
2. **Jangan pernah mengirim data kerja lewat server orang asing.** Server dan proxy publik gratis dimiliki orang tidak dikenal yang bisa melihat nama situs dan lalu lintas tidak terenkripsi ([Seberapa aman?](is-it-safe.id.md)). Untuk pekerjaan, gunakan hanya proxy resmi perusahaan atau [server Anda sendiri](own-server.id.md).
3. **Untuk tinjauan keamanan.** Setiap alamat tujuan dan file lokal didokumentasikan di [Referensi teknis privasi](../privacy-technical.md). Pemeriksaan pembaruan otomatis dapat dimatikan dengan `PROXY_WORKBENCH_UPDATES=off`.
4. **Baca lisensi di dalam aplikasi.** Di komputer (aplikasi berbahasa Inggris), buka **How it works → Licenses** (Cara kerja → Lisensi). Di Android, buka **Lainnya → Bantuan → Lisensi**.

Periksa juga aturan setempat: [Apakah VPN legal di tempat Anda tinggal?](is-vpn-legal.id.md).

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
