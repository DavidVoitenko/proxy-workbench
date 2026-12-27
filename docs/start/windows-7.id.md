---
layout: guide
lang: id
title: "Windows 7: bagikan VPN dari komputer yang lebih baru"
description: "Arahkan lalu lintas peramban PC Windows 7 melalui Proxy Workbench yang berjalan di komputer yang lebih baru di rumah."
entrance: open
order: 40
---

# Windows 7: bagikan VPN dari komputer yang lebih baru

[English](windows-7.md)

Proxy Workbench tidak berjalan di Windows 7, jadi komputer Windows 7 yang lama dapat meminjam VPN dari komputer yang lebih baru di jaringan rumah yang sama.

1. Di komputer Windows, macOS, atau Linux yang lebih baru di jaringan rumah yang sama, buka Proxy Workbench, buka **Internet**, lalu tekan **Connect** (Hubungkan).
2. Buka **All ways and settings → Connect a phone, a TV, a console or a router → TV and console → Console, or a TV with a proxy setting** (Semua cara dan setelan → Hubungkan ponsel, TV, konsol, atau router → TV dan konsol → Konsol, atau TV dengan setelan proxy), lalu tekan **Show the address and the port** (Tampilkan alamat dan port). Catat **Address** (Alamat) dan **Port** (biasanya `8888`, `8080`, atau `3128`).
3. Hubungkan PC Windows 7 ke router rumah yang sama (Wi-Fi atau kabel, bukan jaringan tamu).
4. Di Windows 7, buka **Control Panel → Network and Internet → Internet Options → Connections → LAN settings**.
5. Centang **Use a proxy server for your LAN**, ketik **Address** (Alamat) dan **Port** dari komputer yang lebih baru, centang **Bypass proxy server for local addresses**, lalu klik **OK** dua kali.
6. Buka sebuah halaman web di Windows 7 (pertama kali mungkin gagal), tekan **Yes, allow** (Ya, izinkan) di komputer yang lebih baru, lalu muat ulang halaman tersebut.

[Microsoft telah mengakhiri pembaruan keamanan untuk Windows 7](https://learn.microsoft.com/en-us/lifecycle/products/windows-7) pada Januari 2020. Jangan gunakan Windows 7 untuk perbankan daring, kata sandi email, atau akun sensitif, dan jangan mengirim info masuk melalui server gratis milik orang asing ([Seberapa aman?](is-it-safe.id.md)).

Beberapa program mengabaikan setelan proxy LAN Windows. Di Firefox, pilih **Use system proxy settings** atau masukkan alamat dan port yang sama. Saat komputer yang lebih baru dimatikan atau berbagi dihentikan, hapus centang **Use a proxy server for your LAN** di Windows 7 agar bisa terhubung ke internet lagi.

## Jika tidak berhasil

- **Komputer yang lebih baru tidak meminta izin.** Pastikan kedua PC terhubung ke jaringan rumah yang sama dan bukan jaringan tamu. Jika firewall PC yang lebih baru menanyakan soal koneksi masuk, izinkan.
- **Berfungsi lalu berhenti setelah mulai ulang.** Router mungkin memberi komputer yang lebih baru alamat IP yang baru. Periksa halaman aplikasi dan perbarui alamat di Windows 7.
- **Tidak ada internet setelah berhenti.** Hapus centang **Use a proxy server for your LAN** di **LAN settings** Windows 7.

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
