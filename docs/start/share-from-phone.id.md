---
layout: guide
lang: id
title: "Bagikan VPN ponsel ke ponsel lain atau komputer"
description: "Kirim VPN Android ke ponsel kedua, lewat kabel USB atau sebagai proxy, serta tiga cara yang bisa dipakai dengan iPhone."
entrance: open
order: 2.25
---

# Bagikan VPN ponsel ke ponsel lain atau komputer

[English](share-from-phone.md)

VPN sudah berjalan di ponsel Anda dan Anda ingin membagikannya ke ponsel kedua atau komputer, atau Anda sudah mencoba berbagi dari iPhone tetapi tidak berhasil.

**Bagikan VPN** (di Android)

## Ponsel kedua dari Android

1. Di ponsel Android pertama, hubungkan Workbench VPN melalui server. Mode sambungan langsung tanpa server tidak bisa berbagi.
2. Nyalakan hotspot ponsel, atau sambungkan kedua ponsel ke jaringan Wi-Fi yang sama (bukan Wi-Fi tamu).
3. Buka **Lainnya → Bagikan VPN**, lalu ketuk **Bagikan**. Kode QR, **Alamat**, dan **Port** (biasanya `8899`) akan muncul.
4. Di ponsel kedua, pindai kode QR:
   - Android dengan Workbench VPN: ketuk **Hubungkan melalui ponsel ini**. Semua aplikasi melewati ponsel pertama, termasuk panggilan dan permainan melalui UDP jika server mendukung UDP.
   - iPhone: buka halaman penyiapan, salin alamat `/proxy.pac`, lalu buka Pengaturan → Wi-Fi → i → Konfigurasi Proxy → Otomatis dan tempel ke URL (atau masukkan **Alamat** dan **Port** secara manual).
   - Android tanpa aplikasi: buka setelan jaringan Wi-Fi ini, pilih proxy manual, lalu masukkan **Alamat** dan **Port**.
5. Saat ponsel kedua membuka situs lewat proxy, ketuk **Izinkan** di ponsel Android pertama.

## Komputer lewat kabel USB atau sebagai proxy dari Android

[Hotspot dan tethering USB Android](https://support.google.com/android/answer/9059108) standar melewati aplikasi VPN ([VpnService](https://developer.android.com/reference/android/net/VpnService)). Sebagai gantinya, gunakan **Bagikan VPN**:

1. Hubungkan Workbench VPN melalui server di ponsel Android.
2. Untuk kabel USB (Windows, Linux, atau macOS jika USB Ethernet didukung), sambungkan kabel data dan nyalakan tethering USB di setelan jaringan Android terlebih dahulu. Untuk penggunaan nirkabel, nyalakan hotspot atau gunakan Wi-Fi yang sama.
3. Buka **Lainnya → Bagikan VPN**, lalu ketuk **Bagikan**. Aplikasi menampilkan **Alamat** lokal, **Port** (biasanya `8899`), dan tautan `/proxy.pac`.
4. Di komputer, atur URL `/proxy.pac` tersebut atau **Alamat** dan **Port** HTTP/HTTPS secara manual (nama pengguna dan kata sandi dikosongkan): Windows (Setelan → Jaringan & internet → Proxy), macOS (Setelan Sistem → Jaringan → Detail → Proxy), setelan jaringan Linux, atau di satu program saja.
5. Buka situs mana saja di komputer, lalu ketuk **Izinkan** di ponsel Android.

Hanya aplikasi yang menggunakan proxy yang mengirim lalu lintas TCP melalui ponsel. Permainan yang memakai UDP dan aplikasi yang mengabaikan proxy dapat menampilkan alamat Anda. Kembalikan setelan proxy sebelumnya setelah selesai. Jika berbagi berhenti, ponsel akan mencoba melanjutkannya setelah VPN aktif kembali. Alamat hotspot baru mungkin memerlukan izin ulang.

## Tiga cara jika Anda memakai iPhone

[Personal Hotspot](https://support.apple.com/en-us/111785) iOS membagikan data seluler secara langsung dan tidak meneruskan aplikasi VPN pihak ketiga ke perangkat lain. Sebagai gantinya, gunakan salah satu dari tiga cara ini:

1. Nyalakan Personal Hotspot di iPhone hanya untuk internet, lalu jalankan [Proxy Workbench di komputer](connect.id.md) atau [Workbench VPN di Android](phone-android.id.md).
2. Jalankan [Proxy Workbench di komputer](phone-iphone.id.md) di Wi-Fi yang sama dan bagikan VPN ke iPhone serta perangkat lain (atau gunakan [gateway rumah di Linux](home-gateway.id.md)).
3. Siapkan koneksi ke [server Anda sendiri](i-have-a-key.id.md) di [router](home-router.id.md), lalu periksa koneksi di setiap perangkat.

## Jika tidak berhasil

- Ponsel Android tidak meminta izin. Nyalakan tethering USB atau hotspot sebelum mengetuk **Bagikan**, dan hindari jaringan Wi-Fi tamu yang memisahkan perangkat.
- Tidak ada internet setelah dihentikan. Atur kembali proxy ke mati di ponsel kedua atau komputer.
- Catatan privasi. Jangan masukkan kata sandi atau membuka layanan bank melalui server gratis milik orang lain ([Seberapa amannya?](is-it-safe.id.md)).

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
