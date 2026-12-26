---
layout: guide
lang: id
title: "Nintendo Switch dan Switch 2 melalui VPN"
description: "Masukkan alamat dan port dari ponsel Android atau komputer di pengaturan jaringan Switch."
entrance: open
order: 18
---

# Nintendo Switch dan Switch 2 melalui VPN

[English](nintendo-switch.md)

Anda tidak bisa menginstal aplikasi VPN di Nintendo Switch atau Switch 2, tetapi pengaturan jaringannya menyediakan proxy manual. Proxy adalah alamat ponsel atau komputer Anda yang meneruskan lalu lintas web konsol melalui VPN.

**Yang Anda perlukan:** Nintendo Switch atau Switch 2, serta ponsel Android atau komputer di Wi-Fi rumah atau hotspot ponsel yang sama (atau terhubung kabel ke router yang sama). Wi-Fi tamu memisahkan perangkat sehingga tidak dapat digunakan.

**Tombol yang Anda perlukan: Bagikan VPN** (Android)

## Dari ponsel Android

1. Hubungkan **Workbench VPN** di ponsel melalui sebuah server. Mode sambungan langsung tidak bisa berbagi. Cara menginstal aplikasi: [Android](phone-android.id.md).
2. Di halaman utama, ketuk **Bagikan VPN ke TV** (atau buka **Lainnya → Bagikan VPN**), lalu ketuk **Bagikan**. Biarkan halaman ini terbuka: **Alamat** dan **Port** berada tepat di bawah langkah-langkahnya (biasanya port `8899`).
3. Hubungkan Switch atau Switch 2 ke Wi-Fi yang sama, hotspot ponsel, atau kabel LAN ke router yang sama.
4. Buka pengaturan proxy ([panduan Nintendo](https://en-americas-support.nintendo.com/app/answers/detail/a_id/22411)): HOME Menu → System Settings → Internet → Internet Settings. Untuk Wi-Fi, pilih jaringan Anda di Registered Networks; di Switch 2 dengan LAN lewat dock, pilih Wired Connection di Saved Networks. Pilih Change Settings → Proxy Settings → On.
5. Masukkan alamat ponsel ke Server dan port ke Port. Biarkan Auto-Authentication di posisi Off (kosongkan nama pengguna dan kata sandi). Pilih Save, lalu **OK**.
6. Hubungkan ke jaringan atau jalankan Test Connection. Ponsel akan menanyakan apakah perangkat itu milik Anda: ketuk **Izinkan**. Jalankan Test Connection di konsol sekali lagi.

**Cara mengetahui ini berhasil:** Test Connection berhasil, alamat konsol muncul di bagian **Perangkat yang diizinkan** pada ponsel, dan Nintendo eShop atau video terbuka di negara VPN.

## Dari komputer

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis di sini dalam bahasa Inggris, dengan artinya dalam tanda kurung.

1. Buka Proxy Workbench di komputer, lalu pilih **Internet** di sebelah kiri. Belum punya aplikasinya? [Unduh](https://proxyworkbench.com/download.id.html) dan [buka dengan aman](../program/download-warnings.md#if-your-system-warns-about-a-download). Tekan **Connect** (Hubungkan).
2. Tekan **All ways and settings** (Semua cara dan setelan) **→ Connect a phone, a TV, a console or a router** (Hubungkan ponsel, TV, konsol, atau router), lalu **TV and console** (TV dan konsol), **Console, or a TV with a proxy setting** (Konsol, atau TV dengan setelan proxy), dan **Show the address and the port** (Tampilkan alamat dan port). **Address** (Alamat) dan **Port** muncul di halaman itu (biasanya port `8888`, `8080`, atau `3128`). Di Wi-Fi publik tanpa kata sandi, aplikasi akan bertanya dulu karena orang lain memakai jaringan yang sama.
3. Masukkan alamat dan port itu di Switch atau Switch 2 pada bagian Proxy Settings, biarkan Auto-Authentication di posisi Off, lalu pilih Save dan **OK**.
4. Jalankan Test Connection di konsol. Tekan **Yes, allow** (Ya, izinkan) di komputer, lalu ulangi Test Connection.

**Cara mengetahui ini berhasil:** komputer menampilkan **It works through this computer.** (Berfungsi melalui komputer ini.) di samping alamat konsol, dan Test Connection berhasil.

## Apa yang melewati VPN dan cara mengembalikannya

- Nintendo eShop, pembaruan, unduhan, dan video melewati VPN (hanya TCP).
- Permainan daring umumnya memakai UDP sehingga melewati proxy. Untuk bermain daring, Anda memerlukan router dengan [server sendiri](i-have-a-key.id.md). Lihat [TV, konsol, atau router](tv-console-router.id.md).
- Di ponsel Android, persetujuan hanya berlaku untuk sesi ini. Jika VPN atau Wi-Fi terputus, berbagi berhenti otomatis. Ketuk **Putuskan** di samping perangkat atau **Hentikan** untuk mengakhirinya.
- Di komputer, akses tetap tersimpan di jaringan rumah yang sama setelah dimulai ulang (hingga 8 perangkat sekaligus). Gunakan **Remove** (Hapus) di samping perangkat atau **Turn off for all** (Matikan untuk semua) untuk mengakhirinya.
- Saat berbagi dihentikan atau komputer mati, konsol tidak memiliki internet. Kembalikan Proxy Settings ke Off lalu pilih Save.

## Jika tidak berhasil

- **Ponsel atau komputer tidak bertanya.** Konsol harus berada di jaringan rumah yang sama, bukan di Wi-Fi tamu. Izinkan koneksi masuk jika firewall komputer menanyakannya.
- **Tadinya berhasil lalu berhenti.** Router mungkin memberi ponsel atau komputer alamat baru, atau berbagi di ponsel berhenti. Periksa layar lagi dan masukkan alamat serta port terbaru.
- **eShop terbuka, tetapi permainan daring tidak.** Lalu lintas permainan lewat UDP tidak melewati proxy. Permainan daring memerlukan router dengan server sendiri.
- **Tidak ada internet setelah berbagi dimatikan.** Kembalikan Proxy Settings ke Off di Switch atau Switch 2 lalu simpan.

Ada yang tidak berfungsi? Tanyakan kepada AI atau hubungi proyek melalui [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
