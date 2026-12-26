---
layout: guide
lang: id
title: "Home Assistant sebagai proxy VPN"
description: "Buat aplikasi lokal Home Assistant dan hubungkan perangkat dengan setelan proxy HTTP atau SOCKS5 ke server VLESS Anda sendiri."
entrance: open
order: 34.2
---

# Home Assistant sebagai proxy VPN

[English](home-assistant-vpn.md)

Gunakan cara ini di Home Assistant OS dengan Supervisor pada komputer Intel, AMD, atau ARM 64-bit. Perangkat atau aplikasi perlu memiliki kolom proxy, nama pengguna, dan kata sandi. Hanya permintaan yang dikirim ke proxy ini yang melaluinya. Aplikasi lain, DNS, dan UDP masih bisa terhubung langsung. Jika TV Anda hanya punya kolom gateway dan DNS, gunakan [gateway Linux berkabel](home-gateway.id.md).

Aplikasi lokal ini memakai citra kontainer yang sama dengan gateway. Supervisor memberikannya jaringan internal. Rute dan DNS Home Assistant tetap tidak berubah. [Panel pemantauan](../automation/home-assistant.md) adalah aplikasi terpisah.

## Pasang secara lokal

1. Di komputer yang sudah terpasang Proxy Workbench, jalankan perintah berikut di folder yang dapat Anda tulisi. Pilih nama folder baru.

   ```sh
   python -m proxy_workbench.vpn.home_assistant pw_home
   ```

2. Salin seluruh folder, termasuk `.dockerignore`, ke `/addons/pw_home` di Home Assistant, misalnya melalui folder berbagi Samba lokal. Jangan letakkan kunci di folder ini.
3. Buka **Pengaturan → Aplikasi → Toko aplikasi** (sebelumnya **Add-ons**). Periksa pembaruan di menu, temukan **Proxy Workbench Home** di bagian aplikasi lokal, lalu pilih **Instal**. Proses pembuatan memerlukan citra yang sudah diterbitkan untuk versi Anda. Lihat [petunjuk Supervisor](https://developers.home-assistant.io/docs/apps/tutorial/).
4. Buka **Konfigurasi**. Di `server`, tempel satu tautan VLESS pribadi dengan TLS atau Reality. Isi `password` dengan kata sandi acak baru berisi 12 hingga 255 karakter ASCII yang dapat dicetak tanpa spasi. Lindungi akses ke setelan dan cadangan. Keduanya menyimpan dua rahasia tersebut.
5. Hanya pada jaringan rumah yang tepercaya, atur port host untuk `7890/tcp` ke `7890` jika kosong. Aktifkan `enabled`, simpan, lalu tekan **Mulai**. Aplikasi dijalankan secara manual. Setiap kali dijalankan, aplikasi mengunduh komponen VPN ke folder sementara yang baru.

## Hubungkan satu aplikasi dan periksa

Pilih proxy HTTP atau SOCKS5 di aplikasi klien. Gunakan alamat lokal Home Assistant, port yang Anda pilih, nama pengguna `workbench`, dan kata sandi baru Anda. Pada SOCKS5, pilih DNS jarak jauh jika tersedia. Kata sandi melintasi jaringan lokal tanpa enkripsi. Biarkan port tetap tertutup dari internet. Matikan peralihan otomatis ke koneksi langsung di aplikasi klien.

[Periksa alamatnya](check-connection.id.md) di aplikasi itu. Hentikan aplikasi Home Assistant lalu buka halaman baru. Jika halaman tetap terbuka, periksa apakah klien Anda beralih ke koneksi langsung.

## Kembalikan seperti semula

Kembalikan setelan proxy sebelumnya di aplikasi klien. Hentikan aplikasi, matikan `enabled`, kosongkan port host, lalu simpan. Hapus rahasia atau hapus instalasi aplikasi jika tidak lagi diperlukan.

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
