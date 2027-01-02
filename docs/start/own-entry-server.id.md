---
layout: guide
lang: id
title: "Server masuk sendiri untuk jaringan dengan situs yang disetujui"
description: "Uji sebuah alamat sebelum membayar lebih lanjut, lalu gabungkan dua server menjadi satu jalan keluar."
entrance: expert
order: 32
---

# Server masuk sendiri untuk jaringan dengan situs yang disetujui

[English](own-entry-server.md)

Baca dulu [Hanya situs yang disetujui yang bisa dibuka](allowed-sites-only.id.md): halaman itu menjelaskan biayanya, siapa yang akan mengenal Anda, dan mengapa tidak ada yang dapat menjanjikan hasilnya.

Sejauh ini aplikasi hanya mengetahui daftar situs yang disetujui di satu negara, dan cara ini memerlukannya. Di tempat lain, pemeriksaan pertama tidak memberikan jawaban yang jelas.

Anda memerlukan [server sendiri di luar negeri](own-server.id.md) dan dana untuk server kedua di dalam negeri, yaitu server masuk. Aplikasi akan memeriksa apakah jaringan mengizinkan alamatnya lewat sebelum Anda melanjutkan.

**Tombol yang Anda perlukan: Periksa dari komputer ini**

## Yang perlu dilakukan

Buka Proxy Workbench, lalu pilih **Internet** di sebelah kiri. Belum punya aplikasinya? [Unduh](https://proxyworkbench.com/download.id.html) dan [buka dengan aman](../program/download-warnings.md#if-your-system-warns-about-a-download). Tekan **Semua cara dan setelan → Cari tahu alasan situs tidak terbuka**, lalu **Hanya sedikit situs yang bisa dibuka di sini**. Aplikasi akan memandu Anda melalui tujuh langkah.

1. **Periksa jaringan.** Matikan semua VPN dan hubungkan komputer ke [hotspot ponsel Anda](allowed-sites-only.id.md#di-komputer). Tekan **Periksa dari komputer ini**.
2. **Server di luar negeri.** Pilih server Anda di luar negeri, lalu tekan **Lanjutkan**.
3. **Atas nama siapa server tersebut.** Baca peringatannya. Lanjutkan hanya jika Anda menerimanya: centang **Saya mengerti bahwa penyedia mengetahui siapa saya**, lalu tekan **Lanjutkan**.
4. **Sewa server di dalam negeri.** Pesan server termurah dengan pembayaran per jam. Aplikasi menampilkan baris yang diawali `ssh-ed25519`: tempel di bagian yang meminta kunci SSH saat memesan. Ketik alamat server baru, lalu tekan **Lanjutkan**.
5. **Periksa alamatnya.** Hubungkan lagi ke hotspot ponsel, lalu tekan **Periksa dari komputer ini**. Pemeriksaan ini yang menentukan.
   - **Alamat terbuka.** Lanjut ke langkah 6.
   - **Tidak terbuka.** Pesan alamat baru dulu, baru hapus server lama setelahnya. Jika tidak, Anda bisa saja mendapatkan alamat yang sama lagi. Ketik alamat baru, lalu tekan **Pakai alamat lain**.
6. **Siapkan server.** Hubungkan komputer ke internet biasa, lalu tekan **Mulai menyiapkan**. Bandingkan sidik jarinya dengan yang ada di situs hosting. Sama? Tekan **Keduanya sama**, baca daftar perubahannya, lalu tekan **Siapkan server**.
7. **Periksa kedua server bersamaan.** Kembali ke hotspot, lalu tekan **Periksa dari komputer ini**. Saat melihat **Semuanya berfungsi.**, tekan **Hubungkan**.

<!-- screenshot: ../assets/screenshots/open/entry-check.png | alt: Aplikasi menampilkan apakah jaringan mengizinkan alamat server masuk lewat -->

**Yang perlu diketahui.** Tentukan sebelumnya berapa jumlah yang siap Anda relakan jika gagal. Aplikasi menjumlahkan biaya yang telah Anda bayar agar Anda tahu total pengeluaran.

## Jika tidak berhasil

- **Tiga alamat berturut-turut tidak lolos.** Tekan **Penyedia lain** atau berhenti di sini. Percobaan tambahan di tempat yang sama jarang membantu.
- **Tidak dapat memeriksa dari komputer ini.** Tombol **Minta bantuan orang di sana** membuat tautan. Orang itu membukanya di aplikasinya dan mengirim balik jawabannya kepada Anda.
- **Tadinya berfungsi lalu berhenti.** Buka bagian yang sama, lalu periksa lagi. Aplikasi akan memberi tahu server mana dari keduanya yang tidak merespons.
- **Anda memutuskan berhenti.** Hapus kedua server di situs hosting, atau tagihan akan terus berjalan.

Ada yang tidak berfungsi? Tanyakan kepada kecerdasan buatan atau tulis ke proyek ini di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
