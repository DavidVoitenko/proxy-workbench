---
layout: guide
lang: id
title: "Pindah dari aplikasi VPN lain"
description: "Bawa tautan server, langganan, dan pengecualian situs yang kompatibel ke Proxy Workbench."
entrance: both
order: 4.5
---

# Pindah dari aplikasi VPN lain

[English](move-from-another-app.md)

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis dalam bahasa Inggris, dengan artinya dalam tanda kurung.

Anda berpindah ke Proxy Workbench dari aplikasi VPN atau proxy lain dan ingin membawa server serta daftar situs Anda tanpa memutus koneksi.

**Yang bisa dipindahkan:** tautan (`vless://`, `vmess://`, `ss://` termasuk Outline, `trojan://`, `hysteria2://`, `tuic://`, `anytls://`, `wireguard://`, `vpn://` dari AmneziaVPN), langganan `https://`, Clash/Mihomo YAML, sing-box JSON, Xray/V2Ray JSON, SIP008 JSON, WireGuard/AmneziaWG `.conf`, daftar Base64, dan `.pwopen`.

**Yang tidak bisa dipindahkan:** OpenVPN (`.ovpn`), IKEv2, SoftEther, dan aplikasi VPN berbayar tertutup yang hanya masuk dengan email dan kata sandi. Jika penyedia menawarkan file WireGuard `.conf` di panel akunnya, Anda dapat mengimpor file tersebut sebagai gantinya.

1. Di aplikasi lama Anda (seperti Hiddify, v2rayN, Nekobox, Clash, Outline, WireGuard, atau AmneziaVPN), salin tautan server atau URL langganan Anda, atau ekspor file konfigurasi. Jaga kerahasiaan kunci.
2. Putuskan dan tutup aplikasi VPN lama agar kedua aplikasi tidak saling mengganggu ([Cara mematikan atau menghapus VPN apa pun](turn-off-vpn.id.md)).
3. Buka Proxy Workbench, buka **Internet**, lalu tekan **I have my own proxy** (Saya punya proxy sendiri).
4. Tempel tautan atau langganan `https://` Anda, atau tekan **What else fits → Open the file** (Apa lagi yang cocok → Buka file) untuk memuat file `.conf`, YAML, atau JSON. Di Android buka **Lainnya → Server atau proxy saya**, lalu tempel, **Pindai kode QR**, atau **Buka file**.
5. Tekan **Check and connect** (Periksa dan hubungkan). Jika sebelumnya ada pengecualian situs langsung (seperti bank Anda), tambahkan di **All ways and settings → Choose which sites go through the connection → Everything except** (Semua cara dan setelan → Pilih situs yang melewati koneksi → Semuanya kecuali) ([Pilih apa yang melewati VPN](whole-computer.id.md)).

## Jika tidak berhasil

- **Aplikasi tidak mengenali file.** Konfigurasi `.ovpn`, IKEv2, dan SoftEther tidak didukung oleh mesin kami. Periksa apakah penyedia Anda menawarkan ekspor VLESS, Shadowsocks, atau WireGuard.
- **Tidak ada server yang merespons.** Pastikan VPN lama sudah benar-benar mati dan kunci Anda belum kedaluwarsa ([Hubungkan server sendiri](i-have-a-key.id.md)).
- **Memindahkan Proxy Workbench sendiri ke komputer lain.** Gunakan [Pindah ke komputer baru](new-computer.id.md) sebagai gantinya.

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
