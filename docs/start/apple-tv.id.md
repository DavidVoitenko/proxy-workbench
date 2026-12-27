---
layout: guide
lang: id
title: "Apple TV melalui VPN"
description: "Atur VPN di Apple TV (tvOS 17 atau lebih baru) dengan aplikasi gratis dari App Store untuk server sendiri, atau gunakan gateway rumah Linux tanpa memasang aplikasi."
entrance: open
order: 20.8
---

# Apple TV melalui VPN

[English](apple-tv.md)

Aplikasi kami tidak berjalan di Apple TV. Anda punya dua pilihan utama: pasang aplikasi VPN pihak ketiga yang gratis di Apple TV (tvOS 17 atau lebih baru) lalu tambahkan server sendiri atau daftar terbuka kami, atau jalankan [gateway rumah](home-gateway.id.md) kami di komputer Linux yang terhubung kabel tanpa memasang apa pun di Apple TV.

## 1. Aplikasi gratis dari App Store di Apple TV (tvOS 17 atau lebih baru)

Sejak [tvOS 17](https://developer.apple.com/documentation/tvos-release-notes/tvos-17-release-notes), Apple TV HD dan Apple TV 4K mendukung aplikasi VPN bawaan. Aplikasi klien berikut gratis di App Store tanpa pembelian dalam aplikasi (diperiksa di toko AS; dibuat di luar proyek ini, dan ketersediaannya bergantung pada negara akun Apple Anda):

- **Karing** ([App Store](https://apps.apple.com/app/id6472431552), pengembang Supernova Nebula LLC, tvOS 17.0 atau lebih baru).
- **Happ - Proxy Utility for TV** ([App Store](https://apps.apple.com/app/id6748297274), pengembang Flyfrog LLC, tvOS 17.6 atau lebih baru).

Langkah-langkah:

1. Buka App Store di Apple TV dan pasang **Karing** atau **Happ - Proxy Utility for TV**. Periksa nama pengembang agar tidak memasang aplikasi tiruan.
2. Siapkan tautan untuk [server sendiri](i-have-a-key.id.md), atau salin tautan daftar negara dari [halaman server](https://proxyworkbench.com/servers.id.html).
3. Ikuti layar impor di aplikasi (dari ponsel atau alamat web) untuk menambahkan tautan Anda ke Apple TV.
4. Mulai koneksi dan izinkan permintaan VPN tvOS.

Server gratis dari daftar terbuka milik orang lain yang bisa melihat situs apa yang dibuka: jangan masuk ke akun penting atau perbankan melaluinya ([Seberapa amankah ini?](is-it-safe.id.md)).

## 2. Gateway rumah di Linux (tanpa aplikasi di Apple TV)

Berfungsi di semua model Apple TV, termasuk model lama, tanpa mengubah router Anda. Anda memerlukan komputer Linux yang selalu menyala, terhubung ke router dengan kabel Ethernet, dan menjalankan Docker. Periksa dulu [apakah ini cocok untuk saya](home-gateway.id.md#apakah-ini-cocok-untuk-saya).

1. Jalankan kontainer dan jalankan perintah `steps` dari [VPN untuk seluruh rumah](home-gateway.id.md#penyiapan).
2. Di Apple TV, buka **Settings → Network** lalu pilih koneksi **Wi-Fi** atau **Ethernet** Anda.
3. Buka **Configure IP**, pilih **Manual**, lalu masukkan alamat IP perangkat, subnet mask, dan router (alamat kontainer) yang ditampilkan oleh `steps`.
4. Buka **Configure DNS**, pilih **Manual**, lalu masukkan alamat kontainer.
5. Matikan IPv6 di pengaturan router agar lalu lintas tidak berjalan langsung di luar gateway yang hanya mendukung IPv4 ([periksa IPv6](home-gateway.id.md#periksa-ipv6)).

Untuk mengembalikan Apple TV ke internet normal, ubah kembali **Configure IP** dan **Configure DNS** ke **Automatic**.

## Cara lainnya

- **Pencerminan layar penuh AirPlay:** nyalakan VPN di Mac, iPhone, atau iPad lalu cerminkan seluruh layar ke Apple TV ([Apple AirPlay](https://support.apple.com/en-us/102661)). Tombol AirPlay di dalam pemutar video berjalan langsung tanpa melalui VPN karena Apple TV memuat videonya sendiri.
- **Kabel HDMI atau router:** hubungkan komputer lewat HDMI, atau atur [router dengan server sendiri](tv-console-router.id.md#untuk-pengguna-berpengalaman-router).

Model Apple TV rumahan tidak memiliki menu proxy manual di pengaturan Wi-Fi; proxy manual di tvOS memerlukan profil konfigurasi MDM.

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
