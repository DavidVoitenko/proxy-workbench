---
layout: guide
lang: id
title: "Pesan dan panggilan WhatsApp"
description: "Perbaiki panggilan WhatsApp lewat VPN dengan UDP, atau jalankan WhatsApp Chat Proxy resmi untuk pesan."
entrance: open
order: 30
---

# Pesan dan panggilan WhatsApp

[English](whatsapp.md)

Pesan WhatsApp tidak terkirim, atau panggilan suara dan video terus menyambungkan ulang lalu terputus.

## Panggilan dan pesan di ponsel Android

1. Buka [Workbench VPN](phone-android.id.md), ketuk **Untuk apa: semua**, lalu pilih **Panggilan** agar aplikasi memilih server yang meneruskan UDP dengan jeda kecil dan stabil.
2. Ketuk **Hubungkan** dan pastikan terhubung melalui server, bukan **Tanpa server**.
3. Jika panggilan masih tersendat, buka **Lainnya** → **Permainan dan panggilan**, lalu ketuk **Cari server permainan** untuk membandingkan waktu respons UDP.

## Panggilan dan pesan di komputer

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis di sini dalam bahasa Inggris, dengan artinya dalam tanda kurung.

1. Buka Proxy Workbench, pilih **Internet**, tekan **Connect** (Hubungkan), lalu aktifkan **Entire computer** (Seluruh komputer) ([Pilih apa yang melewati VPN](whole-computer.id.md)).
2. Panggilan WhatsApp memerlukan port UDP dan TCP 3478, 3480, dan 3484 ([FAQ panggilan WhatsApp](https://faq.whatsapp.com/1318057905455179)). Proxy khusus browser tidak meneruskan panggilan.

## Proxy untuk pesan tanpa VPN ponsel

1. Di komputer Linux dengan Docker, gunakan `proxy-workbench whatsapp-proxy`. Tinjau rencananya (`plan`), verifikasi image, lalu mulai proxy (`start`) dan ambil panduan penyiapan (`guide`) ([panduan proxy WhatsApp](../gateway/whatsapp-proxy.md)).
2. Gunakan jaringan tepercaya. Siapa pun yang bisa menjangkau port terbuka dapat memakai proxy tersebut. Di ponsel, buka Setelan WhatsApp → Penyimpanan dan data → Proxy, lalu masukkan alamatnya ([FAQ proxy WhatsApp](https://faq.whatsapp.com/520504143274092)).

Proxy obrolan bawaan WhatsApp hanya meneruskan teks dan media, bukan panggilan suara atau video. Pesan tetap terenkripsi ujung ke ujung oleh WhatsApp.

## Jika tidak berhasil

- Panggilan terus menyambungkan ulang. Beberapa server gratis memblokir atau memutus UDP. Tekan **Server lain** (di komputer: **Another server**) atau pilih negara yang lebih dekat. Untuk panggilan rutin, [server Anda sendiri](own-server.id.md) lebih stabil.
- WhatsApp Web berfungsi, aplikasi desktop tidak. Pastikan **Entire computer** (Seluruh komputer) aktif.
- Pesan berhenti setelah Anda menghentikan proxy Docker. Matikan setelan proxy di WhatsApp.

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
