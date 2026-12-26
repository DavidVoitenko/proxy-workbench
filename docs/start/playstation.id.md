---
layout: guide
lang: id
title: "PlayStation: PS5 dan PS4 melalui VPN"
description: "Masukkan alamat dan port dari ponsel Android atau komputer ke setelan jaringan PlayStation."
entrance: open
order: 17
---

# PlayStation: PS5 dan PS4 melalui VPN

[English](playstation.md)

Anda tidak dapat memasang aplikasi VPN di PlayStation, tetapi Anda bisa mengatur proxy ([panduan Sony](https://www.playstation.com/en-us/support/connectivity/internet-connect-playstation/)). PlayStation tidak mendukung jaringan khusus IPv6.

**Yang Anda perlukan:** PS5 atau PS4, serta ponsel Android atau komputer di jaringan rumah yang sama (bukan Wi-Fi tamu).

**Tombol yang Anda perlukan: Bagikan VPN** (Android)

## Dari ponsel Android

1. Hubungkan **Workbench VPN** di ponsel melalui sebuah server (mode sambungan langsung tidak dapat berbagi; [panduan pemasangan](phone-android.id.md)).
2. Buka **Lainnya → Bagikan VPN**, lalu ketuk **Bagikan**. **Alamat** dan **Port** Anda akan muncul (biasanya `8899`).
3. Hubungkan PlayStation ke Wi-Fi, titik akses ponsel, atau router rumah yang sama melalui kabel LAN.
4. Buka kolom proxy:
   - PS5: Settings → Network → Settings → Set Up Internet Connection. Sorot jaringan Anda, tekan Options di kontroler, pilih Advanced Settings, lalu Proxy Server.
   - PS4: Settings → Network → Set Up Internet Connection → Custom (biarkan IP, DHCP, DNS, dan MTU pada Automatic sampai Proxy Server muncul).
5. Atur Proxy Server ke Use, lalu isi kolom persis sesuai yang tertera: Address (dari **Alamat** di ponsel atau komputer) dan Port Number (dari **Port**). Tidak ada kolom login. Pilih Done.
6. Jalankan Test Internet Connection. Ketuk **Izinkan** di ponsel, lalu jalankan pengujian lagi di PlayStation.

**Cara mengetahui ini berhasil:** pengujian berhasil, konsol muncul di bawah **Perangkat yang diizinkan**, dan toko terbuka sesuai negara VPN.

## Dari komputer

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis di sini dalam bahasa Inggris, dengan artinya dalam tanda kurung.

1. Buka Proxy Workbench di komputer, lalu pilih **Internet** di sebelah kiri. Belum punya aplikasinya? [Unduh](https://proxyworkbench.com/download.id.html) dan [buka dengan aman](../program/download-warnings.md#if-your-system-warns-about-a-download). Tekan **Connect** (Hubungkan).
2. Tekan **All ways and settings → Connect a phone, a TV, a console or a router** (Semua cara dan setelan → Hubungkan ponsel, TV, konsol, atau router), lalu **TV and console** (TV dan konsol), **Console, or a TV with a proxy setting** (Konsol, atau TV dengan setelan proxy), dan **Show the address and the port** (Tampilkan alamat dan port). **Address** (Alamat) dan **Port** akan muncul di halaman tersebut (biasanya port `8888`, `8080`, atau `3128`). Pada Wi-Fi publik tanpa kata sandi, aplikasi akan bertanya dulu karena orang lain berbagi jaringan tersebut.
3. Masukkan alamat dan port itu di PS5 atau PS4 pada menu Proxy Server yang sama, lalu pilih Use.
4. Jalankan Test Internet Connection di PlayStation. Tekan **Yes, allow** (Ya, izinkan) di komputer, lalu ulangi Test Internet Connection di konsol.

**Cara mengetahui ini berhasil:** komputer menampilkan **It works through this computer.** (Berfungsi melalui komputer ini.) di samping alamat konsol, dan pengujian PlayStation berhasil.

## Apa yang melewati VPN dan cara mengembalikannya

- PlayStation Store, aplikasi video, dan unduhan permainan melewati VPN (hanya TCP).
- Bermain daring sebagian besar menggunakan UDP dan melewati proxy. Untuk bermain daring, Anda memerlukan [server Anda sendiri](i-have-a-key.id.md) di router, atau [VPN untuk seluruh rumah](home-gateway.id.md) di komputer Linux berkabel dengan server Anda sendiri (server gratis cocok untuk toko, video, dan unduhan, bukan untuk bermain daring bersama teman). Lihat [TV, konsol, atau router](tv-console-router.id.md).
- Di ponsel Android, izin hanya berlaku untuk sesi ini. Jika VPN atau Wi-Fi terputus, berbagi berhenti otomatis. Ketuk **Putuskan** di samping perangkat atau **Hentikan** untuk mengakhirinya.
- Di komputer, akses tetap tersimpan pada jaringan rumah yang sama setelah dimulai ulang (hingga 8 perangkat sekaligus). Gunakan **Remove** (Hapus) di samping perangkat atau **Turn off for all** (Matikan untuk semua) untuk mengakhirinya.
- Saat berbagi dihentikan atau komputer dimatikan, PlayStation tidak memiliki internet. Buka menu Proxy Server yang sama dan kembalikan ke Do Not Use.

## Jika tidak berhasil

- **Ponsel atau komputer tidak meminta izin.** Konsol harus berada di jaringan rumah yang sama, bukan di Wi-Fi tamu. Izinkan koneksi masuk jika firewall komputer menanyakannya.
- **Tadinya berfungsi lalu berhenti.** Router mungkin memberi ponsel atau komputer alamat baru, atau fitur berbagi di ponsel berhenti. Periksa layar lagi, lalu masukkan alamat dan port terbaru di konsol.
- **Toko terbuka, tetapi bermain daring tidak.** Lalu lintas permainan melalui UDP tidak melewati proxy. Bermain daring memerlukan router dengan server Anda sendiri.
- **Tidak ada internet setelah berbagi dimatikan.** Kembalikan Proxy Server ke Do Not Use di PlayStation.

Ada yang tidak berfungsi? Tanyakan kepada kecerdasan buatan atau tulis ke proyek ini di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
