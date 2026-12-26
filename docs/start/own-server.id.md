---
layout: guide
lang: id
title: "Siapkan server Anda sendiri"
description: "Sewa server kecil, lalu aplikasi akan mengubahnya menjadi VPN yang tidak digunakan orang lain."
entrance: expert
order: 31
---

# Siapkan server Anda sendiri

[English](own-server.md)

Untuk pengguna berpengalaman. Anda menyewa server kecil di negara lain, lalu aplikasi yang menyiapkannya. Tidak ada orang lain yang menggunakannya, dan kecepatannya hanya untuk Anda.

> **Ini lebih sulit daripada panduan lainnya.** Anda mengetik dua perintah dan membayar perusahaan hosting, yaitu perusahaan yang menyewakan server. Belum pernah membuka terminal? Minta seseorang yang berpengalaman menemani Anda.

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis di sini dalam bahasa Inggris, dengan artinya dalam tanda kurung.

**Tombol yang Anda perlukan: Set up the server (Siapkan server)**

## Pertama, sewa server

1. Buka Terminal di Mac atau PowerShell di Windows. Ketik `ssh-keygen -t ed25519` lalu tekan Enter sampai berhenti bertanya. Ini membuat file yang membuka server Anda sebagai pengganti kata sandi. Jika ditanya tentang menimpa file, ketik `n`: Anda sudah memilikinya.
2. Ketik `cat ~/.ssh/id_ed25519.pub`. Anda akan melihat satu baris yang diawali `ssh-ed25519`. Salin baris itu.
3. Pesan server terkecil di luar negeri dengan **Debian** atau **Ubuntu**. Lihat harga bulanannya dulu dan bayar per bulan, bukan per tahun. Tempel baris itu di bagian yang meminta kunci SSH saat memesan.

## Lalu biarkan aplikasi menyiapkannya

1. Buka Proxy Workbench, lalu pilih **Internet** di sebelah kiri. Belum punya aplikasinya? [Unduh](https://proxyworkbench.com/download.id.html) dan [buka dengan aman](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Tekan **All ways and settings** (Semua cara dan setelan), lalu **For experienced people** (Untuk pengguna berpengalaman) dan **Set up my own server** (Siapkan server saya sendiri).
3. Tempel alamat server baru ke **Server address** (Alamat server). Di **SSH key file on this computer** (File kunci SSH di komputer ini), ketik `~/.ssh/id_ed25519`.
4. Di **Cover site** (Situs samaran), ketik sebuah situs luar negeri besar yang dapat dibuka dari lokasi Anda. Pihak luar akan melihat situs itu, bukan server Anda.
5. Tekan **See what will change** (Lihat apa yang akan berubah). Bandingkan sidik jarinya dengan yang ada di situs hosting. Berbeda? Berhenti di sini.
6. Tekan **Set up the server** (Siapkan server), lalu tunggu sampai muncul **Done** (Selesai).
7. Tekan **Connect** (Hubungkan).

<!-- screenshot: ../assets/screenshots/open/own-server-review.png | alt: Daftar perubahan pada server dan sidik jarinya -->

**Yang perlu diketahui.** Perusahaan hosting tahu siapa yang membayar, dan sebuah alamat bisa saja diblokir di kemudian hari. File `id_ed25519` membuka server Anda: jangan pernah mengirimkannya kepada siapa pun.

## Jika tidak berhasil

- **“Could not work with the server.” (Tidak dapat bekerja dengan server.)** Periksa alamatnya. Beberapa perusahaan memakai nama lain selain `root`, misalnya `ubuntu`: ketik di kolom **User** (Pengguna).
- **Anda hanya mendapat kata sandi.** Buka konsol server di situs hosting, lalu masuk. Jalankan perintah ini dengan mengganti `LINE` menggunakan baris Anda: `umask 077; mkdir -p ~/.ssh; echo 'LINE' >> ~/.ssh/authorized_keys`
- **Situs hosting tidak menampilkan sidik jari.** Di konsol yang sama, jalankan `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`.
- **“This cover site is not suitable.” (Situs samaran ini tidak cocok.)** Ketik situs besar lainnya.
- **Tadinya berfungsi lalu berhenti.** Tekan **Check the server** (Periksa server). Jika server tetap berjalan, alamatnya mungkin diblokir: minta alamat lain kepada perusahaan hosting.
- **Anda tidak membutuhkannya lagi.** Tekan **Remove from the server** (Hapus dari server). Lalu hapus server di situs hosting, atau tagihan akan terus berjalan.

Ada yang tidak berfungsi? Tanyakan kepada kecerdasan buatan atau tulis ke proyek ini di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
