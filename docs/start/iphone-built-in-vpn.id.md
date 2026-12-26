---
layout: guide
lang: id
title: "VPN bawaan iPhone: apa yang bisa dan tidak bisa dilakukan"
description: "Mengapa Pengaturan iPhone mendukung server IKEv2 sendiri tetapi tidak mendukung VLESS, WireGuard, atau daftar server terbuka."
entrance: open
order: 14.8
---

# VPN bawaan iPhone: apa yang bisa dan tidak bisa dilakukan

[English](iphone-built-in-vpn.md)

Anda ingin VPN di iPhone hanya dengan memakai **Pengaturan → VPN** bawaan Apple atau profil `.mobileconfig`, tanpa memasang aplikasi apa pun dari App Store.

- **Yang bisa dilakukan:** terhubung ke **server IKEv2 Anda sendiri** (misalnya strongSwan) yang ditambahkan secara manual atau lewat profil `.mobileconfig`, dengan enkripsi modern (seperti AES-256-GCM dan SHA2-256), nama pengguna dan kata sandi (EAP), sertifikat atau shared secret, MOBIKE, serta aturan On-Demand. iPhone juga menerima profil `.mobileconfig` untuk DNS terenkripsi (`proxy-workbench unblock share --dns`), meskipun DNS saja bukan VPN.
- **Yang tidak bisa dilakukan:** klien bawaan Apple tidak mendukung `VLESS`, `VMess`, `Trojan`, `Shadowsocks`, `Hysteria 2`, `TUIC`, atau `WireGuard`. Daftar server terbuka tidak dapat terhubung lewat pengaturan VPN bawaan. Penyiapan server sendiri Proxy Workbench memasang Mihomo, bukan IKEv2, jadi aplikasi tidak membuat profil VPN `.mobileconfig` siap pakai. IKEv2 juga tidak memiliki penyamaran lalu lintas dan mudah diblokir di jaringan yang memfilter protokol VPN.

1. Jika Anda sudah menjalankan server IKEv2 sendiri, buka **Pengaturan → Umum → VPN & Manajemen Perangkat → VPN → Tambah Konfigurasi VPN**, pilih **IKEv2**, masukkan Server, Remote ID, Local ID, serta data login atau sertifikat Anda, lalu aktifkan.
2. Jika server IKEv2 Anda memberikan file `.mobileconfig`, buka di **Safari** (peramban lain hanya menyimpan file), ketuk **Izinkan**, lalu dalam 8 menit buka **Pengaturan → Profil Diunduh → Instal** ([Apple](https://support.apple.com/102400)).
3. Untuk memakai daftar server terbuka kami atau kunci VLESS, Trojan, Shadowsocks, atau WireGuard di iPhone tanpa komputer, pasang satu aplikasi gratis dari App Store sebagai gantinya: lihat [iPhone Anda: satu cara yang cocok](iphone.id.md) dan [Lima aplikasi gratis untuk iPhone](iphone-apps.id.md).
4. Jika Anda tidak bisa memasang aplikasi dan memiliki komputer di jaringan Wi-Fi yang sama, gunakan proxy Wi-Fi satu baris atau profil DNS terenkripsi: lihat [DNS terenkripsi dan proxy Wi-Fi](iphone-dns-proxy.id.md).

## Jika tidak berhasil

- **IKEv2 bawaan berhenti di Menghubungkan atau terputus.** Jaringan mungkin memblokir IKEv2 (UDP 500/4500), atau server memakai sandi lama yang sudah ditinggalkan iOS versi baru. Beralihlah ke protokol dengan penyamaran di [Hiddify atau Karing](iphone.id.md).
- **File `.mobileconfig` yang diunduh menghilang.** Pasang dalam 8 menit di **Pengaturan → Profil Diunduh**. Hapus profil lama di **Pengaturan → Umum → VPN & Manajemen Perangkat**.
- **Belum yakin pilihan mana yang cocok untuk iPhone Anda.** Jawab tiga pertanyaan singkat di [iPhone Anda: satu cara yang cocok](iphone.id.md).

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
