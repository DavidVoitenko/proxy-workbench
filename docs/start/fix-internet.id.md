---
layout: guide
lang: id
title: "Perbaiki internet setelah VPN"
description: "Temukan sisa pengaturan dari VPN yang dimatikan atau dihapus di Windows, macOS, atau Linux, pulihkan atas izin Anda, dan cari arti kode galat VPN Windows."
entrance: both
order: 6.5
---

# Perbaiki internet setelah VPN

[English](fix-internet.md)

Anda mematikan atau menghapus VPN, lalu situs berhenti terbuka. Program lain mungkin meninggalkan proxy atau alamat DNS. Untuk mematikan atau menghapus aplikasi VPN terlebih dahulu, lihat [Cara mematikan atau menghapus VPN apa pun](turn-off-vpn.id.md).

**Kartu yang Anda perlukan: Fix internet after a VPN (Perbaiki internet setelah VPN)**

## 1. Periksa tanpa perubahan

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis dalam bahasa Inggris dengan artinya dalam tanda kurung.

Buka kartu **Fix internet after a VPN** (Perbaiki internet setelah VPN), lalu tekan **Inspect** (Periksa). Pemeriksaan tetap di komputer Anda, tidak mengubah apa pun, dan tidak membuka situs mana pun.

Yang diperiksa:
- Proxy sistem dan pemilihan proxy otomatis (PAC atau WPAD) di Windows, macOS, dan Linux.
- Alamat DNS, termasuk yang mengarah ke `127.0.0.1` atau alamat tidak valid saat tidak ada layanan DNS yang berjalan.
- Rute bawaan dan adaptor jaringan yang ditinggalkan aplikasi VPN.
- Layanan latar belakang dari alat VPN dan proxy yang dikenal.
- Variabel lingkungan proxy (`HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY`, `FTP_PROXY`, `NO_PROXY`).
- Proxy layanan Windows (WinHTTP) dan aturan DNS Windows (NRPT).
- Aplikasi startup dan tugas terjadwal yang mungkin mengaktifkan proxy lagi.

Nama aplikasi di samping baris hanya petunjuk. Penyebab sebenarnya bisa berbeda.

## 2. Perbaiki atas izin dan Kembalikan

Setelah pemeriksaan, aplikasi menampilkan daftar periksa perubahan aman yang dapat dilakukan. Tidak ada yang dipilih secara otomatis.

1. Baca daftarnya dan centang hanya langkah yang Anda inginkan.
2. Tekan **Apply selected** (Terapkan yang dipilih). Sebelum setiap langkah, aplikasi menyimpan nilai sebelumnya di `~/.proxy-workbench/repair/undo.json`.
3. Untuk mengembalikan setelan, tekan **Inspect** (Periksa), centang langkah yang tersimpan, lalu tekan **Undo** (Kembalikan).

Menjalankan pemeriksaan lagi tidak pernah merusak cadangan yang tersimpan. Jika alat lain mengubah setelan setelah cadangan dibuat, aplikasi membiarkan setelan dan cadangan tersebut apa adanya.

**Komputer kantor atau terkelola.** Jika ada kebijakan grup, profil MDM, atau aturan NRPT, kartu beralih ke mode periksa saja. Hubungi administrator Anda.

**Proxy Workbench sendiri.** Jika koneksi, perlindungan, atau pemulihan milik aplikasi sedang aktif, kartu hanya memeriksa agar tidak mengganggu proses pemulihannya sendiri. Untuk menghapus semua yang diatur Proxy Workbench, lihat [Hapus aplikasi](remove-the-app.id.md).

## 3. Proxy aktif kembali sendiri

Beberapa program mengaktifkan lagi proxy sistem saat masuk atau sesuai jadwal. Pemeriksaan menandai:
- **Windows:** item startup dan tugas terjadwal aktif yang nama atau perintahnya menyebut VPN atau penulisan proxy (`ProxyEnable`, `ProxyServer`, `AutoConfigURL`, `winhttp set proxy`, `Set-ItemProperty`, atau `reg add`).
- **macOS:** file plist aktif di `~/Library/LaunchAgents`.
- **Linux:** file `.desktop` aktif di `~/.config/autostart`.

Baris yang ditandai menulis proxy berarti perintah itu tampaknya mengubah setelan proxy. Buka Startup, Task Scheduler, Login Items, atau setelan autostart desktop Anda, temukan nama itu, lalu matikan pengaturan proxy otomatis di dalam program tersebut.

## 4. WSL 2 dan Docker

Kedua setelan ditawarkan terpisah dan hanya diterapkan jika Anda mencentangnya.

- **WSL 2 (Windows 11 build 22621 atau lebih baru):** menambahkan `dnsTunneling=true` dan `autoProxy=true` di bawah `[wsl2]` pada `~/.wslconfig`, tanpa mengubah komentar, akhir baris, dan bagian lain. Simpan pekerjaan Anda dan mulai ulang WSL setelah menerapkan atau mengembalikan.
- **Docker:** membuat `~/.proxy-workbench/repair/docker-proxy.list` untuk `docker run --env-file` yang mengarah ke `http://host.docker.internal:<port>`. Aplikasi tidak pernah membuka kredensial Docker. Di Linux Engine, tambahkan `--add-host=host.docker.internal:host-gateway`. Jika Anda mengatur `DOCKER_HOST`, `DOCKER_CONTEXT`, atau `DOCKER_CONFIG`, tinjau setelan itu langsung di Docker.

## 5. Kode galat VPN Windows

Masukkan kode di kolom **Windows VPN error code** (Kode galat VPN Windows) pada kartu perbaikan, atau jalankan perintah luring ini:

```sh
proxy-workbench diagnose vpn-error 809
```

Kode yang didukung:

- **628:** Server mengakhiri koneksi. Buka **Setelan → Jaringan & internet → VPN**. Pilih koneksi, periksa alamat dan jenis VPN dengan penyedia Anda, lalu coba lagi.
- **691:** Masuk ditolak. Di VPN, pilih koneksi → **Advanced options** → **Clear sign-in info**. Masukkan detail Anda lagi. Jika masih terjadi, periksa akses dengan administrator Anda.
- **720:** Negosiasi protokol jaringan gagal. Tekan Win+R, ketik `ncpa.cpl`, lalu buka properti VPN → **Networking**. Pastikan protokol IPv4 atau IPv6 yang diminta penyedia aktif.
- **789:** Negosiasi keamanan L2TP/IPsec gagal. Buka properti VPN → **Security** → **Advanced settings**. Pastikan metode autentikasi, sertifikat, atau kunci bersama sesuai dengan administrator Anda.
- **806:** Server merespons tetapi terowongan gagal. Untuk PPTP, minta administrator memeriksa GRE (protokol 47). Di setelan VPN, pilih jenis lain jika penyedia mendukungnya.
- **809:** Server VPN tidak merespons tepat waktu. Buka VPN → **Advanced options** → **Edit** dan periksa alamatnya. Untuk IPsec, minta administrator memeriksa port UDP 500 dan 4500.
- **868:** DNS tidak dapat menemukan nama server. Buka VPN → **Advanced options** → **Edit** dan periksa namanya. Jika benar, tekan **Inspect** (Periksa) di kartu perbaikan dan periksa DNS.

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
