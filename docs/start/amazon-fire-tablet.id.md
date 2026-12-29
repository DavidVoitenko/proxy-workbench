---
layout: guide
lang: id
title: "VPN di tablet Amazon Fire"
description: "Periksa apakah tablet Fire Anda memakai Fire OS 7 atau lebih lama, lalu pasang Workbench VPN atau gunakan proxy Wi-Fi."
entrance: open
order: 3.7
---

# VPN di tablet Amazon Fire

[English](amazon-fire-tablet.md)

Tablet Amazon Fire tidak dilengkapi Google Play, dan versi Fire OS lama terlalu tua untuk Workbench VPN (aplikasi Android).

## Periksa versi Fire OS Anda

Buka **Settings → Device Options → System Updates** untuk melihat versi Fire OS Anda (lihat [daftar model tablet Amazon](https://developer.amazon.com/docs/device-specs/ft-identify-tablet-devices)):

- [Fire OS 8](https://developer.amazon.com/docs/fire-tablets/fire-os-8) (berbasis Android 11, API 30) memenuhi syarat versi Android. Contohnya Fire 7 (gen ke-12, 2022), Fire HD 8 (gen ke-12, 2022 dan 2024), Fire HD 10 (gen ke-13, 2023), dan Fire Max 11 (gen ke-13, 2023).
- [Fire OS 7](https://developer.amazon.com/docs/fire-tablets/fire-os-7) (berbasis Android 9) juga bisa.
- Fire OS 6 (berbasis Android 7.1) atau lebih lama: Workbench VPN memerlukan Android 8 atau lebih baru dan tidak dapat dipasang. Gunakan proxy Wi-Fi dari [ponsel](share-from-phone.id.md) atau [komputer](tv-console-router.id.md#old-phone), atau pakai [router](home-router.id.md).

## Pasang aplikasi Android di Fire OS 7+

1. Buka Silk Browser di tablet, kunjungi [halaman unduhan](https://proxyworkbench.com/download.id.html#android), lalu unduh file `ARM64` `.apk`. Jika gagal dipasang, coba `ARMv7`.
2. Buka **Settings → Security & Privacy → Apps from Unknown Sources** (atau Install unknown apps).
3. Izinkan Silk Browser (atau aplikasi Files tempat Anda membuka `.apk`) untuk memasang aplikasi.
4. Buka file `.apk` yang sudah diunduh lalu ketuk **Install**.
5. Kembali ke setelan yang sama pada langkah 2 dan matikan kembali izin tersebut.
6. Buka Workbench VPN, ketuk **Mulai**, lalu **Hubungkan**, dan konfirmasi permintaan izin VPN.

Server gratis milik orang lain, dan mereka bisa melihat situs yang Anda buka. Hindari perbankan dan kata sandi melalui server tersebut ([Seberapa amankah ini?](is-it-safe.id.md)).

## Jika tidak berhasil

- **“There was a problem parsing the package.”** Paling sering tablet memakai Fire OS 6 atau lebih lama (Android 7.1 atau lebih lama), atau unduhan belum lengkap. Hapus file tersebut dan periksa versi Fire OS Anda terlebih dulu.
- Kesalahan arsitektur tidak cocok. Coba file `ARMv7` `.apk` dari halaman unduhan yang sama.
- Peringatan tentang pengembang yang tidak dikenal. Hal ini normal di luar Amazon Appstore. Jika peringatan menyebut malware atau virus, berhenti dan jangan matikan pemeriksaan keamanan.
- Perlu pilihan lain. Bagikan VPN melalui proxy Wi-Fi dari [komputer](tv-console-router.id.md#old-phone) atau [ponsel Android](share-from-phone.id.md).

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
