---
layout: guide
lang: id
title: "Satu alamat untuk program saya"
description: "Masukkan satu alamat di program Anda, lalu aplikasi akan mengganti proxy di baliknya."
entrance: proxies
order: 22
---

# Satu alamat untuk program saya

[English](one-address.md)

Panduan ini untuk program yang memiliki setelan proxy sendiri. Untuk membuka situs di peramban, lebih mudah [menekan satu tombol](connect.id.md). Proxy Workbench memberi Anda satu alamat. Masukkan sekali: setiap koneksi baru akan melewati proxy berikutnya yang berfungsi, dan proxy yang gagal akan dilewati.

Pertama, [cari proxy gratis](find-free-proxies.id.md) atau [periksa daftar Anda sendiri](check-my-list.id.md): aplikasi memerlukan setidaknya satu proxy yang berfungsi.

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis di sini dalam bahasa Inggris, dengan artinya dalam tanda kurung.

**Tombol yang Anda perlukan: Copy (Salin)**

## Yang perlu dilakukan

1. Buka Proxy Workbench, lalu pilih **Gateway** (Gerbang) di sebelah kiri. Belum punya aplikasinya? [Unduh](https://proxyworkbench.com/download.id.html) dan [buka dengan aman](../program/download-warnings.md#if-your-system-warns-about-a-download). Di bagian atas terlihat **On** (Aktif), dan di bawahnya sebuah alamat, biasanya `127.0.0.1:8899`.
2. Tertulis **Off** (Nonaktif)? Aktifkan sakelar di sampingnya.
3. Tekan **Copy** (Salin) di samping alamat.
4. Buka setelan proxy pada program Anda, lalu pilih jenis **SOCKS5** atau **HTTP**. Biasanya keduanya bisa digunakan.
5. Program Anda hanya memiliki satu kolom untuk semuanya? Tempel yang Anda salin pada langkah 3: nama pengguna dan kata sandi sudah ada di dalamnya. Memiliki beberapa kolom? Masukkan alamat `127.0.0.1` dan port `8899`, atau sesuai yang ditampilkan aplikasi, lalu salin nama pengguna dan kata sandi dari halaman yang sama. Alamat tidak berfungsi tanpa keduanya.
6. Di program tersebut, buka halaman mana saja yang menampilkan alamat IP Anda. Alamat itu seharusnya bukan alamat asli Anda.

![Halaman dengan alamat untuk program Anda](../assets/screenshots/open/gateway.webp)

Biarkan Proxy Workbench tetap berjalan selama program Anda digunakan. Anda boleh menutup halamannya di peramban. Alamat ini hanya terbuka untuk komputer ini. Kata sandi tetap sama setelah program dimulai ulang, jadi Anda cukup memasukkannya sekali. Ada orang lain yang mengetahuinya? Tekan **New password** (Kata sandi baru) di sampingnya, lalu masukkan kata sandi baru ke program Anda.

**Yang perlu diketahui.** Proxy gratis dijalankan oleh orang lain. Jangan pasang alamat ini di peramban harian Anda, dan jangan pernah membuka email atau layanan bank melaluinya.

## Jika Anda memerlukan lebih banyak

- **Alamat lain saat terjadi galat, setiap beberapa menit, atau segera saat diminta.** Lihat [Ubah jalan keluar secara otomatis](../gateway/exit-rotation.md).
- **Alamat yang sama untuk sementara waktu.** Masukkan nama sesi ke dalam login. Lihat [panduan lengkap](../program/manual.en.md#gateway).
- **Satu port untuk setiap negara atau tugas.** Lihat [Port grup](../gateway/group-ports.md).
- **Proxy milik sendiri dan berbayar juga.** Tambahkan di [Proxy saya](../proxies/personal.md), lalu aktifkan [di setelan yang sama](../gateway/exit-rotation.md).

## Jika tidak berhasil

- **“Proxies in pool” menampilkan 0.** Angka ini terlihat di bawah **More settings** (Setelan lainnya). Belum ada proxy yang berfungsi saat ini: cari atau periksa lagi.
- **Program sama sekali tidak dapat terhubung.** Cocokkan alamat, port, nama pengguna, dan kata sandi dengan yang ada di aplikasi, lalu periksa apakah **Gateway** (Gerbang) aktif. Coba jenis lain, HTTP atau SOCKS5.
- **Sebagian situs terbuka dan sebagian tidak.** Proxy yang membuka satu situs bisa saja diblokir oleh situs lain. Periksa proxy terhadap situs yang Anda perlukan.
- **Program Anda berupa skrip.** Lihat contoh siap pakai untuk [beberapa bahasa pemrograman](../automation/clients-other-languages.md) atau [hubungkan ke API](api-mcp-n8n.id.md).
- **Nama di sebelah kiri berbeda.** **Advanced mode** (Mode lanjutan) sedang aktif. Tekan tombol itu di bagian atas untuk kembali ke tampilan sederhana yang dijelaskan halaman ini.
- **Ingin kembali seperti semula.** Matikan proxy di setelan program Anda.

Ada yang tidak berfungsi? Tanyakan kepada kecerdasan buatan atau tulis ke proyek ini di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
