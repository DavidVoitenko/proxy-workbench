---
layout: guide
lang: id
title: "VPN gratis untuk pelajar dan mahasiswa di perangkat pribadi"
description: "Buka sumber belajar publik di laptop atau ponsel pribadi tanpa akun atau kartu bank, sambil tetap mematuhi aturan jaringan kampus."
entrance: open
order: 68
---

# VPN gratis untuk pelajar dan mahasiswa di perangkat pribadi

[English](free-vpn-for-students.md)

Proxy Workbench gratis, sumber terbuka, dan tidak meminta akun atau kartu bank, sehingga pelajar dan mahasiswa dapat memakainya di laptop dan ponsel pribadi selama aturan setempat mengizinkannya. Di komputer sekolah atau universitas yang dikelola, patuhi kebijakan kampus dan minta bagian IT meninjau situs belajar yang diblokir alih-alih melewati filter.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.id.html">Unduh Proxy Workbench</a></p>

## Cara menggunakannya dengan aman untuk belajar

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis dalam bahasa Inggris, dengan artinya dalam tanda kurung.

1. Periksa aturan jaringan sekolah atau universitas Anda terlebih dahulu ([Di tempat kerja](use-at-work.id.md), [Guru dan pustakawan](teachers-and-libraries.id.md)).
2. Untuk jurnal dan makalah penelitian, coba akses resmi terlebih dahulu: proxy perpustakaan, [eduroam](https://eduroam.org/), [OpenAthens](https://www.openathens.net/), atau salinan akses terbuka yang legal melalui [Unpaywall](https://unpaywall.org/).
3. Di perangkat pribadi Anda, unduh Proxy Workbench dari [halaman unduhan](https://proxyworkbench.com/download.id.html) (atau muat [ekstensi peramban](extension.id.md) jika hanya butuh peramban).
4. Jika Anda juga menjalankan VPN universitas, biarkan **Entire computer** (Seluruh komputer) mati dan masukkan domain portal kampus serta perpustakaan ke **Everything except** (Semua kecuali) ([panduan VPN universitas](university-vpn.id.md)).
5. Tekan **Connect** (Hubungkan) untuk halaman referensi publik, lalu tekan **Disconnect** (Putuskan) sebelum masuk ke ujian, portal kampus, email, atau layanan bank.

Jangan pernah memasukkan kata sandi, akun ujian, atau dokumen pribadi melalui server gratis milik orang asing ([Seberapa amankah ini?](is-it-safe.id.md)). Untuk akun dan tugas kuliah sehari-hari, [server sendiri](own-server.id.md) lebih stabil dan khusus milik Anda.

## Bisakah digunakan bersamaan dengan VPN universitas?

Ya, dalam mode peramban saja. Biarkan **Entire computer** (Seluruh komputer) mati, tambahkan semua domain universitas di **All ways and settings → Choose which sites go through the connection → Everything except** (Semua cara dan setelan → Pilih situs yang melewati koneksi → Semua kecuali), tekan **Save** (Simpan), dan biarkan **Always hide my address** (Selalu sembunyikan alamat saya) tetap mati ([panduan langkah demi langkah](university-vpn.id.md)).

## Bagaimana jika situs belajar diblokir di komputer universitas?

Jangan melewati filter di komputer sekolah atau universitas yang dikelola. Kirimkan URL lengkap dan nama mata kuliah kepada layanan bantuan IT atau pustakawan memakai contoh pesan siap pakai di [Situs diblokir di jaringan sekolah atau universitas](school-or-university-block.id.md).

## Apakah aman mengikuti ujian atau masuk ke portal kampus melalui server gratis?

Tidak. Server gratis milik orang asing yang dapat melihat alamat IP dan nama situs yang Anda kunjungi. Selalu putuskan koneksi atau masukkan domain kampus ke **Everything except** (Semua kecuali) sebelum masuk.

## Jika tidak berhasil

- **Portal kampus menolak koneksi.** Tambahkan semua subdomain universitas ke **Everything except** (Semua kecuali), simpan, lalu muat ulang halaman.
- **Laptop terkelola memblokir pemasangan atau setelan proxy.** Tanyakan kepada IT kampus, jangan memaksa melewati kebijakan perangkat.
- **Wi-Fi kampus meminta masuk.** Buka halaman biasa di peramban dan masuk terlebih dahulu; aplikasi melanjutkan pencarian setelahnya.
- **Jaringan hanya mengizinkan situs yang disetujui.** Lihat cara yang masih berfungsi di [Hanya situs yang disetujui yang bisa dibuka](allowed-sites-only.id.md).

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
