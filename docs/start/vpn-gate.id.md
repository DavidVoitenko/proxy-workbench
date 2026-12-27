---
layout: guide
lang: id
title: "VPN Gate dan server publik gratis"
description: "Proxy Workbench tidak menyertakan relai VPN Gate, dan cara terhubung ke daftar server gratis kami sendiri sebagai gantinya."
entrance: open
order: 42
---

# VPN Gate dan server publik gratis

[English](vpn-gate.md)

Anda sedang mencari server sukarelawan gratis seperti [VPN Gate](https://www.vpngate.net/) (proyek Universitas Tsukuba) atau mencoba membuka file `.ovpn` dari VPN Gate di Proxy Workbench.

Proxy Workbench **tidak** menyertakan server VPN Gate dan tidak dapat membuka profil `.ovpn`, SoftEther, L2TP/IPsec, atau MS-SSTP. Sebagai gantinya, aplikasi memakai katalog server publik gratis miliknya sendiri (VLESS, VMess, Shadowsocks, Trojan, Hysteria2, dan lainnya) yang diperbarui setiap 3 jam di [halaman server langsung](https://proxyworkbench.com/servers.id.html).

1. Buka Proxy Workbench, buka **Internet**, lalu tekan **Connect** (Hubungkan). Izinkan server gratis sekali dengan menekan **Got it, connect** (Mengerti, hubungkan).
2. Butuh Jepang atau negara lain? Tekan **Country** (Negara) (di Android: **Negara**), ketik nama negara atau `JP`, lalu pilih negara itu ([Pilih negara](choose-country.id.md)).
3. Untuk melihat negara mana saja yang merespons saat ini, periksa [halaman server](https://proxyworkbench.com/servers.id.html).
4. Jika Anda memang membutuhkan relai SoftEther, OpenVPN, atau L2TP/IPsec milik VPN Gate, unduh langsung dari [vpngate.net](https://www.vpngate.net/) dan gunakan klien yang mendukung protokol tersebut.

Baik relai sukarelawan VPN Gate maupun server publik gratis kami dijalankan oleh orang asing yang dapat melihat situs yang Anda buka. Jangan pernah memakainya untuk kata sandi atau perbankan daring ([Seberapa aman?](is-it-safe.id.md)).

## Jika tidak berhasil

- **File `.ovpn` ditolak.** Proxy Workbench tidak mendukung OpenVPN atau SoftEther. Gunakan server gratis bawaan kami, atau buka konfigurasi VPN Gate di klien yang disarankan.
- **Tidak ada server yang berfungsi di negara yang Anda inginkan.** Tekan **Search for more** (Cari lagi) (di Android: **Cari lagi**), atau pilih negara terdekat yang merespons sekarang.
- **Anda butuh server stabil setiap hari.** Server publik gratis datang dan pergi; pertimbangkan [server Anda sendiri](own-server.id.md).

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
