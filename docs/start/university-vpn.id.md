---
layout: guide
lang: id
title: "VPN universitas dan Proxy Workbench bersamaan"
description: "Biarkan VPN kampus tetap aktif untuk situs belajar sementara Proxy Workbench membuka situs lain di peramban."
entrance: open
order: 38
---

# VPN universitas dan Proxy Workbench bersamaan

[English](university-vpn.md)

Anda perlu membiarkan VPN universitas tetap aktif untuk portal kampus dan jurnal perpustakaan, sambil membuka situs lain melalui Proxy Workbench tanpa kedua VPN saling mengganggu.

1. Periksa aturan jaringan universitas Anda terlebih dahulu ([Bolehkah memakai Proxy Workbench di tempat kerja?](use-at-work.id.md)). Hubungkan VPN universitas seperti biasa.
2. Buka Proxy Workbench lalu buka **Internet → All ways and settings → Choose which sites go through the connection** (Internet → Semua cara dan setelan → Pilih situs yang melewati koneksi).
3. Pilih **Browser and most programs** (Browser dan sebagian besar program) dan biarkan **Entire computer** (Seluruh komputer) tetap mati. Dengan begitu, Proxy Workbench memakai proxy sistem dan tidak mengganggu terowongan VPN universitas.
4. Pilih **Everything except** (Semua kecuali), masukkan domain universitas Anda satu per baris (portal, email, perpustakaan), lalu tekan **Save** (Simpan). Situs tersebut langsung melewati VPN universitas Anda.
5. Kembali ke **Internet** lalu tekan **Connect** (Hubungkan). Jika Anda sempat mencoba **Entire computer** (Seluruh komputer) dan muncul konflik, tekan **Connect the browser only** (Hubungkan peramban saja). Jika ada peringatan tentang VPN lain, tekan **Name the work sites** (Sebutkan situs kerja) untuk meninjau daftar Anda.

Biarkan **Always hide my address** (Selalu sembunyikan alamat saya) tetap mati saat memakai pengecualian situs: ketika opsi itu aktif, pengecualian akan diabaikan.

Jangan pernah mengirim akun universitas, ujian, atau sumber daya internal melalui server gratis milik orang asing ([Seberapa aman?](is-it-safe.id.md)). Di Windows dan Linux, Anda juga dapat mengecualikan aplikasi komputer di bagian **Programs without the VPN** (Program tanpa VPN) ([Satu program melalui VPN](one-program.id.md)); di macOS, gunakan daftar situs di atas.

## Jika tidak berhasil

- **Portal kampus meminta masuk lagi atau menolak alamat Anda.** Tambahkan semua subdomain universitas ke **Everything except** (Semua kecuali), simpan, lalu muat ulang halaman.
- **VPN universitas melarang perubahan proxy lokal.** Tanyakan kepada layanan bantuan TI kampus Anda. Jangan mencoba mengabaikan kebijakan jaringan yang dikelola kampus.
- **Masih bentrok.** Ikuti [Biarkan VPN lain tetap aktif saat menjelajah](../vpn/connection-control.md#keep-another-vpn-on-while-browsing) atau periksa [Terhubung, tetapi tidak ada yang terbuka](connected-but-nothing-opens.id.md).

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
