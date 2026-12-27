---
layout: guide
lang: id
title: "Steam Deck: pembaruan pertama dan VPN di Gaming Mode"
description: "Perbarui Steam Deck baru lewat jaringan VPN dan jaga VPN WireGuard tetap aktif di Gaming Mode tanpa mengubah SteamOS."
entrance: open
order: 19.5
---

# Steam Deck: pembaruan pertama dan VPN di Gaming Mode

[English](steam-deck.md)

Steam Deck baru tidak dapat mengunduh pembaruan pertamanya di jaringan yang terbatas, atau VPN terputus saat Anda kembali ke Gaming Mode.

## Peluncuran dan pembaruan pertama

Layar penyiapan awal tidak memiliki kolom proxy, dan hotspot Android biasa melewati VPN. Hubungkan Steam Deck ke jaringan yang sudah membawa VPN:

- [Router dengan server Anda sendiri](home-router.id.md), atau [gateway rumah di Linux](home-gateway.id.md).
- Komputer Windows yang menjalankan Proxy Workbench dengan **Entire computer** (Seluruh komputer) dan berbagi internet yang diatur untuk hotspot (lihat [Xbox](xbox.id.md)).

Menurut [panduan Valve](https://help.steampowered.com/en/faqs/view/69E3-14AF-9764-4C28), model LCD dikirim dalam mode penyimpanan baterai: colokkan pengisi daya sebentar sebelum menyalakan Deck.

## VPN di Gaming Mode

Menambahkan profil WireGuard di Desktop Mode menyimpannya di dalam NetworkManager, tanpa mengubah file sistem SteamOS yang hanya-baca ([FAQ Desktop Steam Deck](https://help.steampowered.com/en/faqs/view/671A-4453-E8D2-323C)):

1. Tekan STEAM → Power → Switch to Desktop (trackpad kanan menggerakkan kursor; STEAM + X membuka papan ketik).
2. Simpan file `.conf` WireGuard untuk [server Anda sendiri](i-have-a-key.id.md) lalu salin ke Steam Deck.
3. Buka System Settings → Connections (atau Network) → + → Import VPN connection, pilih file `.conf`, lalu simpan.
4. Klik Connect pada koneksi VPN baru dan periksa apakah sebuah situs terbuka di peramban.
5. Klik dua kali Return to Gaming Mode di desktop. Pastikan VPN masih aktif setelah berpindah mode. Jangan berasumsi VPN akan bertahan setelah mode tidur atau mulai ulang. Untuk mematikannya, kembali ke Desktop Mode lalu putuskan koneksi.

Tanpa server sendiri, Anda dapat mengatur proxy HTTP/HTTPS manual di setelan jaringan Desktop Mode memakai **Alamat** dan **Port** dari [Bagikan VPN Android](share-from-phone.id.md) atau komputer. Hanya aplikasi yang memakai proxy yang mengirim lalu lintas TCP melaluinya. Permainan daring lewat UDP dapat menampilkan alamat Anda.

## Jika tidak berhasil

- VPN hilang setelah mode tidur atau pembaruan. Beralih ke Desktop Mode lalu hubungkan kembali profil WireGuard yang tersimpan. Jangan instal alat VPN lewat `pacman`, karena pembaruan SteamOS menghapus perubahan tingkat sistem.
- Tidak ada internet setelah berbagi dihentikan. Matikan proxy manual di setelan jaringan Desktop Mode.
- Pembaruan pertama terhenti. Coba adaptor Ethernet kabel yang tersambung ke router dengan VPN, atau server yang lebih dekat.

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
