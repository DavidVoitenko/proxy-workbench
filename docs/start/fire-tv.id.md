---
layout: guide
lang: id
title: "Fire TV Stick: pasang aplikasi VPN kami"
description: "Pasang Workbench VPN di Fire TV dengan Fire OS 7 atau lebih baru, gunakan dengan remote, lalu hapus jika perlu."
entrance: open
order: 20.6
---

# Fire TV Stick: pasang aplikasi VPN kami

[English](fire-tv.md)

**Tombol yang Anda perlukan: Hubungkan**

## Apakah cocok untuk Fire TV saya

Buka Settings → My Fire TV (atau Device & Software) → About, lalu cari versi sistem.

- **Fire OS 7 atau lebih baru:** aplikasi dapat dipasang. Menurut [daftar Amazon](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html), ini termasuk Fire TV Stick 4K (2023), 4K Max (2023), dan 4K Plus (2025). Ini termasuk Stick generasi ke-3, Stick Lite, dan 4K Max pertama.
- **Fire OS 6 atau lebih lama:** tidak dapat dipasang karena aplikasi kami memerlukan Android 8 dan [Fire OS 6 berbasis Android 7.1](https://developer.amazon.com/docs/fire-tv/fire-os-overview.html).
- **Vega OS:** file Android kami tidak dapat dipasang di sana. Contohnya adalah 4K Select dan stick keluaran 2026, lihat [daftarnya](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html).

Jika tidak cocok, gunakan kabel HDMI dari komputer atau [router dengan server sendiri](tv-console-router.id.md#untuk-pengguna-berpengalaman-router).

## Pasang aplikasi Android kami

1. Buka Settings → My Fire TV → About, pilih nama perangkat, lalu tekan tombol tengah 7 kali. Developer Options akan muncul.
2. Di Amazon Appstore, pasang aplikasi pengunduh file berdasarkan alamat, misalnya Downloader.
3. Di Developer Options, [izinkan aplikasi dari sumber tidak dikenal](https://developer.amazon.com/docs/fire-tv/connecting-adb-to-device.html) (atau Install unknown apps) untuk aplikasi itu.
4. Di dalamnya, buka [halaman unduhan](https://proxyworkbench.com/download.id.html) dan ambil file `android-armv7.apk` ([file mana](../phone/personal-vpn-android.md#which-file-to-take)). Jika Fire TV menolaknya, ambil `android-arm64.apk`.
5. Pasang, buka **Workbench VPN**, lalu matikan kembali izin dari langkah 3.
6. Tekan **Hubungkan**, pilih **Mengerti, hubungkan** (termasuk server milik orang lain) atau **Tanpa server milik orang lain**, lalu setujui permintaan VPN.

Jangan masukkan kata sandi atau membuka perbankan melalui server milik orang lain.

## Remote di aplikasi Android kami

- Tombol panah memindahkan garis terang, tombol tengah menekan, Back kembali ke halaman sebelumnya.
- Tekan bawah melewati baris terakhir untuk mencapai **Beranda**, **Negara**, dan **Lainnya**.
- TV tidak punya kamera: kode QR server sendiri tidak bisa dipindai di sana.
- Jika aplikasi mengatakan Android tidak menampilkan jendela izin, VPN tidak dapat dimulai. Matikan VPN lain yang diatur permanen; jika tidak membantu, gunakan kabel atau router.

## Hapus aplikasi

Tekan **Putuskan**, lalu di Fire TV buka Settings → Applications → Manage Installed Applications → Workbench VPN → [Uninstall](https://www.amazon.com/gp/help/customer/display.html?nodeId=G45H7PUWXUSTAY48).

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
