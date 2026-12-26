---
layout: guide
lang: id
title: "VPN di ponsel atau tablet Huawei"
description: "Periksa apakah perangkat Huawei Anda menjalankan EMUI/HarmonyOS 2 hingga 4 atau HarmonyOS NEXT (5+) untuk memasang Workbench VPN atau memakai proxy."
entrance: open
order: 2.3
---

# VPN di ponsel atau tablet Huawei

[English](huawei.md)

Anda ingin memasang Workbench VPN di perangkat Huawei, dan belum jelas apakah file `.apk` bisa dipasang atau Anda perlu proxy dari komputer.

## Periksa kompatibilitas Android

Buka Setelan → Tentang ponsel (lihat [Dukungan Huawei](https://consumer.huawei.com/en/support/) dan [Huawei Developers](https://developer.huawei.com/consumer/en/)):

| Versi sistem | Bisa menjalankan Workbench VPN? | Yang harus dilakukan |
| --- | --- | --- |
| EMUI 10 hingga 14 | Jika perangkat mendukung Android 10 atau lebih baru | Pasang Workbench VPN langsung di bawah |
| HarmonyOS 2 hingga 4 dengan dukungan aplikasi Android | Jika perangkat mendukung Android 10 atau lebih baru | Pasang Workbench VPN langsung di bawah |
| EMUI 9 atau lebih lama (Android 9 atau lebih lama) | Tidak | Gunakan proxy Wi-Fi dari [komputer](tv-console-router.id.md#old-phone) atau [ponsel lain](share-from-phone.id.md) |
| HarmonyOS NEXT / HarmonyOS 5+ | Tidak | Tidak menjalankan file `.apk` Android; gunakan proxy dari [komputer](tv-console-router.id.md), [ponsel lain](share-from-phone.id.md), atau [router](home-router.id.md) |

## Pasang di EMUI 10+ atau HarmonyOS 2 hingga 4 (Android)

1. Buka [halaman unduhan](https://proxyworkbench.com/download.id.html#android) lalu unduh file `.apk` `ARM64`.
2. Buka Setelan → Keamanan (atau Keamanan & privasi) → Setelan lainnya → Instal aplikasi dari sumber eksternal, lalu izinkan browser Anda.
3. Buka `.apk` yang sudah diunduh. Jika HarmonyOS App Guard memperingatkan aplikasi bukan dari AppGallery, lanjutkan hanya jika Anda mengunduhnya dari halaman resmi kami dan sudah memeriksa SHA-256.
4. Buka Workbench VPN, ketuk **Mulai**, lalu **Hubungkan**, dan setujui permintaan VPN.
5. Matikan izin sumber eksternal dari langkah 2. Opsional: buka Setelan → Baterai → Peluncuran aplikasi, temukan Workbench VPN, matikan Kelola secara otomatis, lalu biarkan Berjalan di latar belakang tetap aktif agar ponsel tidak menutup VPN.

Server gratis milik orang asing, yang bisa melihat situs yang Anda kunjungi. Hindari perbankan dan kata sandi melalui server tersebut ([Seberapa amankah ini?](is-it-safe.id.md)).

## Jika tidak berhasil

- File tidak terbuka atau tertulis tidak kompatibel. Perangkat Anda mungkin menjalankan HarmonyOS NEXT (5+) atau EMUI 9 atau lebih lama. Gunakan proxy Wi-Fi dari [komputer](tv-console-router.id.md) atau [ponsel Android](share-from-phone.id.md), atau [router dengan server sendiri](home-router.id.md).
- Sistem melaporkan malware atau virus. Segera berhenti dan jangan lewati peringatan; periksa SHA-256 file di halaman unduhan.
- VPN terputus saat layar mati. Periksa setelan baterai Peluncuran aplikasi dari langkah 5.

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
