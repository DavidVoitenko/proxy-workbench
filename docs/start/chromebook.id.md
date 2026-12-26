---
layout: guide
lang: id
title: "VPN di Chromebook: proxy atau aplikasi Android"
description: "Hubungkan Chromebook melalui proxy dari ponsel atau komputer, atau pasang Workbench VPN lewat Linux dan ADB pada perangkat pribadi."
entrance: open
order: 3.6
---

# VPN di Chromebook: proxy atau aplikasi Android

[English](chromebook.md)

Anda ingin VPN di Chromebook, tetapi ChromeOS tidak memasang file `.apk` hanya dengan mengetuknya seperti ponsel Android.

## Cara paling mudah: proxy dari ponsel atau komputer

Tidak perlu Linux atau sakelar pengembang ([setelan Wi-Fi ChromeOS](https://support.google.com/chromebook/answer/1047420)):

1. Mulai berbagi dari [ponsel Android](share-from-phone.id.md) atau [komputer](tv-console-router.id.md) di Wi-Fi yang sama (bukan jaringan tamu).
2. Di Chromebook, klik jam di kanan bawah → Settings → Network → Wi-Fi → nama jaringan Anda.
3. Buka bagian Proxy, pilih Manual proxy configuration, lalu aktifkan Use the same proxy for all protocols (atau tempel tautan `/proxy.pac` jika ditawarkan).
4. Masukkan **Alamat** dan **Port** yang tampil di ponsel Android atau komputer, biarkan login dan kata sandi kosong.
5. Buka sebuah situs, lalu ketuk **Izinkan** di ponsel Android atau komputer.

Setelah selesai, kembalikan Proxy ke Direct internet connection, atau Chromebook akan kehilangan internet. Hanya aplikasi yang memakai proxy yang mengirim lalu lintas melaluinya.

## Pasang aplikasi Android lewat Linux dan ADB

Di Chromebook pribadi (tidak dikelola) yang mendukung [aplikasi Android](https://support.google.com/chromebook/answer/7021273) dan [Linux](https://support.google.com/chromebook/answer/9145439), Anda dapat memasang Workbench VPN melalui [ADB debugging](https://chromeos.dev/en/android-environment/deploying-apps):

Sebelum mengaktifkan ADB, cadangkan file lokal. Mematikannya nanti mungkin memerlukan reset pabrik (Powerwash).

1. Buka Settings → Developers → Linux development environment, lalu pilih Turn on.
2. Di bawah Linux development environment, buka Develop Android apps, lalu aktifkan ADB debugging. Chromebook akan mulai ulang.
3. Unduh `.apk` dari [halaman unduhan](https://proxyworkbench.com/download.id.html#android): pilih `x86-64` untuk Chromebook Intel/AMD, atau `ARM64` untuk Chromebook ARM. Simpan di Linux files.
4. Di terminal Linux, pasang paket `adb` jika perlu. Jalankan `adb connect arc`, setujui perintah konfirmasi, lalu jalankan `adb install filename.apk`.
5. Buka Workbench VPN dari peluncur aplikasi, ketuk **Mulai** dan **Hubungkan**.

Chromebook sekolah atau kantor sering memblokir perubahan proxy maupun ADB.

## Jika tidak berhasil

- Opsi ADB tidak ada atau berwarna abu-abu. Chromebook sekolah atau kantor yang dikelola menonaktifkan ADB lokal; gunakan cara proxy jika diizinkan, atau [router dengan server sendiri](home-router.id.md).
- Aplikasi gagal dipasang. Pastikan file cocok dengan prosesor (`x86-64` atau `ARM64`).
- Catatan privasi. Jangan masukkan kata sandi atau membuka perbankan melalui server gratis milik orang asing ([Apakah ini aman?](is-it-safe.id.md)).

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
