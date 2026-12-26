---
layout: guide
lang: id
title: "Pesan, panggilan, dan proxy TLS Signal"
description: "Hubungkan pesan dan panggilan Signal melalui VPN, atau masukkan tautan proxy TLS Signal."
entrance: open
order: 31
---

# Pesan, panggilan, dan proxy TLS Signal

[English](signal.md)

Signal tidak mengirim pesan atau gagal menyambungkan panggilan suara dan video di jaringan Anda.

## Yang perlu dilakukan

1. Coba dulu fitur bawaan Signal untuk melewati sensor (Signal Settings → Privacy → Advanced → Censorship circumvention) jika tersedia di perangkat Anda.
2. Di komputer (programnya menampilkan bahasa Inggris, dengan arti tombol dalam tanda kurung), buka Proxy Workbench, pilih **Internet**, tekan **Connect** (Hubungkan), lalu aktifkan **Entire computer** (Seluruh komputer; [Pilih apa yang melewati VPN](whole-computer.id.md)) agar Signal Desktop dan lalu lintas panggilan UDP melewati VPN.
3. Di ponsel, buka tautan proxy Signal (`https://signal.tube/#...`) dari orang yang Anda percaya, lalu konfirmasi di Signal ([dukungan proxy Signal](https://support.signal.org/hc/articles/360056058012-Proxy-Support)).
4. Untuk menjalankan proxy TLS sendiri di server, ikuti panduan resmi [Signal-TLS-Proxy](https://github.com/signalapp/Signal-TLS-Proxy). Proxy Workbench tidak menyiapkan proxy TLS Signal secara otomatis.

## Di ponsel Android

1. Buka [Workbench VPN](phone-android.id.md), ketuk **Untuk apa: semua**, lalu pilih **Panggilan**.
2. Ketuk **Hubungkan** dan periksa **Lainnya** → **Permainan dan panggilan** jika kualitas suara tidak stabil.

Signal mengenkripsi pesan dan panggilan secara ujung ke ujung, jadi server proxy atau VPN tidak membaca isi pesan, meski proxy melihat alamat IP Anda. Panggilan Signal memerlukan TCP 443 dan bekerja paling baik saat UDP (termasuk port 3478 dan 10000 untuk panggilan grup) diizinkan ([Dukungan Signal](https://support.signal.org/hc/articles/360056058012-Proxy-Support)).

## Jika tidak berhasil

- Pesan terkirim, panggilan gagal. Server mungkin memblokir UDP. Tekan **Another server** (Server lain) di komputer, atau gunakan **Permainan dan panggilan** di Android.
- Signal Desktop tetap luring. Pastikan **Entire computer** (Seluruh komputer) sudah aktif.
- Tautan proxy TLS tidak terhubung. Tanyakan kepada orang yang mengelolanya, atau beralih ke VPN saja.

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
