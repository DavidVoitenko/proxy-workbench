---
layout: guide
lang: id
title: "Layanan video dan streaming"
description: "Pilih server cepat untuk video, periksa apa yang terbuka, dan pahami alasan aplikasi streaming memblokir VPN."
entrance: open
order: 29
---

# Layanan video dan streaming

[English](video-services.md)

Situs video atau aplikasi streaming mengalami buffering, menyatakan konten tidak tersedia, atau meminta Anda mematikan VPN atau proxy.

Platform streaming besar secara aktif memblokir alamat VPN dan pusat data yang dikenal karena lisensi wilayah. Misalnya, [Bantuan Netflix](https://help.netflix.com/en/node/277) menjelaskan mengapa VPN dan proxy memicu kesalahan proxy dan mencatat bahwa VPN tidak didukung pada paket beriklan atau acara langsung. Tidak ada VPN yang dapat menjamin akses ke setiap katalog video.

## Di komputer

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis di sini dalam bahasa Inggris, dengan artinya dalam tanda kurung.

1. Buka Proxy Workbench, lalu pilih **Internet** di sebelah kiri. Belum punya aplikasinya? [Unduh](https://proxyworkbench.com/download.id.html) dan [buka dengan aman](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Tekan **Country** (Negara), lalu pilih negara yang Anda perlukan ([Pilih negara](choose-country.id.md)).
3. Buka **All ways and settings** (Semua cara dan setelan) → **Set which sites must open** (Atur situs yang harus terbuka) → **Which sites must open?** (Situs mana yang harus terbuka?), ketik alamat situs (misalnya `youtube.com`), tekan **Save** (Simpan), lalu tekan **Connect** (Hubungkan).
4. Klik **Speed and cleanliness** (Kecepatan dan kebersihan) untuk memeriksa kecepatan dan apakah alamat server ditandai sebagai proxy ([Periksa kecepatan dan alamat](check-connection.id.md)).
5. Jika Anda memakai aplikasi video desktop bukan browser, aktifkan **Entire computer** (Seluruh komputer) ([Pilih apa yang melewati VPN](whole-computer.id.md)).

## Di ponsel Android

1. Buka [Workbench VPN](phone-android.id.md), ketuk **Untuk apa: semua**, lalu pilih **Video** agar aplikasi memilih server yang lebih cepat dan stabil.
2. Pilih negara di **Negara** jika perlu, lalu ketuk **Hubungkan**. Periksa **Lainnya** → **Yang bisa dibuka** untuk menguji situs umum.

## Jika tidak berhasil

- Layanan menyebut Anda memakai VPN atau proxy. Server publik gratis sering dikenali. Coba **Server lain** (di komputer: **Another server**), gunakan [proxy Anda sendiri](own-proxy.id.md), atau gunakan **Everything except** (Semua kecuali) hanya jika Anda setuju membagikan alamat IP Anda ke situs tersebut dan subdomainnya.
- Video terus buffering. Di komputer, [uji koneksi video](../vpn/network-modes.md) melalui server saat ini. Ini mengukur kecepatan dan jeda. Ini tidak bisa memeriksa akses Anda ke film tertentu.
- Menonton di TV atau konsol. Lihat [TV, konsol, atau router](tv-console-router.id.md).

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
