---
layout: guide
lang: id
title: "Zoom dan rapat video"
description: "Perbaiki panggilan Zoom yang macet atau gagal bergabung, dan pilih server yang cocok untuk rapat video."
entrance: open
order: 32
---

# Zoom dan rapat video

[English](zoom.md)

Rapat Zoom macet, suara terputus, atau gagal terhubung di jaringan Anda.

## Yang harus dilakukan

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis di sini dalam bahasa Inggris, dengan artinya dalam tanda kurung.

1. [Panduan jaringan Zoom](https://support.zoom.com/hc/en/article?id=zm_kb&sysparm_article=KB0060548) menyarankan untuk melewati proxy web bagi audio dan video waktu nyata karena proxy menambah jeda. Jika Anda setuju Zoom melihat alamat IP Anda, Anda dapat mengecualikannya menggunakan [Satu program melalui VPN](one-program.id.md).
2. Jika jaringan Anda memblokir Zoom, buka Proxy Workbench, pilih **Internet**, tekan **Connect** (Hubungkan), lalu aktifkan **Entire computer** (Seluruh komputer) ([Pilih apa yang melewati VPN](whole-computer.id.md)) agar aliran media UDP Zoom (port 3478, 3479, dan 8801 sampai 8810 menurut [Dukungan Zoom](https://support.zoom.com/hc/en/article?id=zm_kb&sysparm_article=KB0060548)) melewati VPN.
3. Pilih negara terdekat di **Country** (Negara) ([Pilih negara](choose-country.id.md)).
4. Tekan **Speed and cleanliness** (Kecepatan dan kebersihan) sebelum rapat untuk memeriksa kecepatan dan stabilitas ([Periksa kecepatan dan alamat](check-connection.id.md)).
5. Ikuti panggilan uji singkat untuk memeriksa mikrofon dan kamera Anda.

## Di ponsel Android

1. Buka [Workbench VPN](phone-android.id.md), ketuk **Untuk apa: semua**, lalu pilih **Panggilan**.
2. Ketuk **Hubungkan**, lalu periksa jeda UDP di **Lainnya** → **Permainan dan panggilan** jika suara tertunda.

Server publik gratis dapat melambat atau terputus di tengah panggilan. Untuk panggilan kerja atau rapat panjang, [server Anda sendiri](own-server.id.md) lebih stabil.

## Jika tidak berhasil

- Suara atau video patah-patah. Pilih negara yang lebih dekat atau tekan **Another server** (Server lain), lalu matikan video HD selama panggilan.
- Zoom menampilkan kesalahan jaringan. Pastikan **Entire computer** (Seluruh komputer) aktif. Di jaringan kantor atau sekolah, firewall ketat dapat memblokir UDP sepenuhnya.

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
