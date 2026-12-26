---
layout: guide
lang: id
title: "Yang harus dipilih: proxy, VPN, Tor, atau DNS"
description: "Apa itu VPN, apa yang dilihat penyedia internet Anda, dan apa yang disembunyikan tiap cara dari penyedia, situs, dan pemilik server."
entrance: open
order: 4.5
---

# Yang harus dipilih: proxy, VPN, Tor, atau DNS

[English](vpn-proxy-tor-dns.md)

## Apa itu VPN dan apa yang dilihat penyedia

VPN adalah jalur terenkripsi dari perangkat Anda ke komputer lain, yaitu server. Situs dibuka dari sana. Penyedia internet Anda melihat bahwa Anda terhubung ke server, kapan, dan berapa banyak data yang lewat, tetapi tidak melihat situs mana yang Anda buka. Sebaliknya, pemilik server yang melihatnya. Jadi VPN tidak membuat Anda tak terlihat: ia memindahkan kepercayaan dari penyedia internet ke pemilik server.

<!-- who-sees -->

## Apa yang tersembunyi dari siapa

| Cara | Dari penyedia: situs mana yang Anda buka | Dari situs: alamat Anda | Dari pemilik server |
| --- | --- | --- | --- |
| Proxy | Biasanya tidak tersembunyi | Tersembunyi, di program yang memakainya | Melihat alamat Anda dan situsnya |
| VPN | Tersembunyi | Tersembunyi | Melihat alamat Anda dan situsnya |
| Tor | Tersembunyi | Tersembunyi | Tidak ada satu pemilik pun yang melihat keduanya |
| DNS terenkripsi | Hanya pencarian alamat: penyedia sering kali tetap bisa tahu situsnya | Tidak tersembunyi | Layanan DNS melihat alamat Anda dan nama yang Anda minta |

**Proxy.** Ini adalah perantara untuk satu program, misalnya browser. Sebagian besar proxy gratis tidak memakai enkripsi, jadi penyedia Anda juga melihat situsnya.

**VPN.** Ini membawa browser, atau seluruh komputer, melalui server. Panggilan di browser dan beberapa program bisa melewatinya secara langsung kecuali [seluruh komputer](whole-computer.id.md) ikut tercakup.

**Tor.** Ini meneruskan koneksi melalui beberapa server milik orang yang berbeda. Kecepatannya lambat. Penyedia Anda mungkin melihat bahwa Anda memakai Tor, dan banyak situs mencurigai alamatnya. Server terakhir melihat situsnya, tetapi tidak melihat alamat Anda. [Tor di dalam aplikasi](../vpn/tor-and-warp.md).

**DNS terenkripsi.** Ini hanya menyembunyikan pertanyaan “apa alamat situs ini” dan mencegahnya diganti. Ini membantu mengatasi blokir sederhana, dan bukan VPN.

Dengan cara apa pun, situs mengenal Anda begitu Anda masuk ke akun. Dengan `https://`, pemilik server melihat nama situsnya, bukan apa yang Anda baca dan ketik. Server gratis dimiliki orang asing: jangan buka bank dan jangan masukkan kata sandi lewat sana. Selengkapnya: [Seberapa aman?](is-it-safe.id.md)

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
