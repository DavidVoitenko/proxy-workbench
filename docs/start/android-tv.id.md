---
layout: guide
lang: id
title: "Android TV, Google TV, TV box, Apple TV, Samsung, dan LG"
description: "Pasang aplikasi di Android TV, Google TV, dan Fire TV, serta lihat cara yang berfungsi di Apple TV, Samsung, dan LG."
entrance: open
order: 20
---

# Android TV, Google TV, TV box, Apple TV, Samsung, dan LG

[English](android-tv.md)

Di Android TV, Google TV, TV box, dan Fire TV (yang mengizinkan pemasangan file APK), aplikasi dapat dipasang langsung di TV. Untuk TV tanpa Android dan Apple TV, gunakan router, pencerminan layar penuh, kabel HDMI, atau pengaturan proxy jika tersedia.

Belum yakin sistem apa yang dipakai TV Anda? [Cara mana yang cocok untuk TV saya](tv-brands.id.md). Untuk Fire TV Stick lihat [Fire TV](fire-tv.id.md) (memerlukan Fire OS 8 atau lebih baru). Untuk Tizen dan webOS lihat [Samsung dan LG](tv-samsung-lg.id.md).

**Tombol yang Anda perlukan: Hubungkan**

## Di Android TV, Google TV, TV box, atau Fire TV

Anda memerlukan Android 10 atau lebih baru. Ambil `android-arm64.apk`. Jika TV menolaknya, ambil `android-armv7.apk`. Lihat [file mana yang harus diambil](../phone/personal-vpn-android.md#which-file-to-take).

### Cara memasukkan APK ke TV

- **Melalui browser atau Downloader di TV.** Buka browser atau aplikasi Downloader di TV, kunjungi [halaman unduhan](https://proxyworkbench.com/download.id.html), lalu unduh APK Android.
- **Melalui flashdisk USB.** Unduh APK di komputer, salin ke flashdisk USB, colokkan ke TV, lalu buka file dengan pengelola file.
- **Dari ponsel Android dengan Bagikan melalui Wi-Fi.** Di ponsel, buka **Workbench VPN**, ketuk **Lainnya → Bagikan aplikasi → GitHub tidak bisa dibuka? → Bagikan melalui Wi-Fi**. Di browser TV atau Downloader pada Wi-Fi yang sama, buka alamat yang tampil di ponsel, masukkan angka kodenya, lalu unduh APK bahkan tanpa internet.

### Izinkan pemasangan dan hubungkan dengan remote

Label menu sedikit berbeda antar versi sistem.

- Di Android TV dan Google TV, buka Settings → System → About (di Android TV lama: Settings → Device Preferences → About), sorot Android TV OS build (atau Build), lalu tekan OK 7 kali untuk membuka Developer options. Setelah itu buka Settings → Apps → Security & restrictions (atau Special app access → Install unknown apps) dan izinkan browser, Downloader, atau pengelola file Anda.
- Di Fire TV, buka Settings → My Fire TV (atau Device & Software) → About, tekan Select 7 kali pada nama perangkat untuk membuka Developer Options, tekan Back, buka Developer Options, lalu aktifkan Install Unknown Apps (atau Apps from Unknown Sources) untuk Downloader atau browser Anda.

1. Pasang APK lalu buka **Workbench VPN** dari daftar aplikasi TV.
2. Garis terang menandai item yang sedang dipilih. Tombol besar **Hubungkan** dipilih lebih dulu: tekan **OK**.
3. Gunakan tombol panah untuk memilih **Mengerti, hubungkan** atau **Tanpa server milik orang lain**, lalu setujui permintaan izin VPN Android. Tombol kembali mengembalikan Anda ke layar sebelumnya; menekan bawah di bawah baris terakhir menuju tab bagian bawah.
4. Setelah pemasangan selesai, matikan izin pemasangan aplikasi dari sumber tidak dikenal untuk browser atau Downloader.
5. Agar aktif otomatis bersama TV setelah dimulai ulang, buka **Lainnya → Aktifkan otomatis** dan nyalakan VPN selalu aktif di setelan Android.

Saat aplikasi berjalan langsung di TV, toko aplikasi, video, unduhan, dan aplikasi lewat VPN. Aplikasi yang dimatikan di **Lainnya → Aplikasi yang menggunakan VPN** akan terhubung langsung. Permainan daring melalui UDP berfungsi jika server yang dipilih mendukung UDP.

Jika tidak ingin memasang aplikasi, Android TV dan Google TV juga memiliki proxy manual di Settings → Network & Internet → jaringan Wi-Fi Anda → Proxy settings → Manual. Bagikan dari ponsel atau komputer seperti dijelaskan di [TV, konsol, atau router](tv-console-router.id.md), walaupun memasang aplikasi langsung tetap lebih baik.

## TV tanpa Android: Samsung, LG, dan lainnya

Sebagian besar TV rumah Samsung (Tizen) dan LG (webOS) tidak punya pengaturan proxy di menu jaringan: hanya IP dan DNS yang tersedia. Proxy manual hanya muncul di beberapa model lama atau komersial.

- **Apple TV (tvOS).** Model Apple TV rumahan tidak punya menu proxy manual di pengaturan Wi-Fi atau Jaringan (proxy di tvOS hanya diatur melalui profil konfigurasi MDM atau Apple Configurator). Gunakan aplikasi VPN gratis dari App Store (tvOS 17 atau lebih baru), gateway rumah, router, pencerminan layar penuh AirPlay, atau kabel HDMI. Lihat [Apple TV melalui VPN](apple-tv.id.md).
- **Jika TV punya pengaturan proxy.** Bagikan VPN dari ponsel Android (**Lainnya → Bagikan VPN**) atau dari komputer (**All ways and settings** (Semua cara dan setelan) → **Connect a phone, a TV, a console or a router** (Hubungkan ponsel, TV, konsol, atau router) → **TV and console** (TV dan konsol); program di komputer masih menampilkan bahasa Inggris). Masukkan alamat dan port di menu proxy TV, kosongkan nama pengguna dan kata sandi, lalu ketuk **Izinkan**. Melalui proxy, toko aplikasi, video, dan unduhan lewat VPN (hanya TCP); permainan daring melalui UDP dan aplikasi yang mengabaikan proxy TV akan berjalan di luar VPN. Saat berbagi dihentikan, matikan proxy di TV agar internet kembali berjalan.
- **Kabel HDMI atau pencerminan layar penuh.** Hubungkan komputer yang menjalankan Proxy Workbench ke TV dengan kabel HDMI, lalu putar video di komputer. Tombol cast atau AirPlay di dalam pemutar video tidak membantu karena TV memuat video sendiri tanpa melalui VPN. Cerminkan seluruh layar saja (beberapa layanan berbayar melarang pencerminan).
- **Gateway rumah di Linux.** Jika Anda punya komputer Linux yang selalu menyala dan terhubung ke router lewat kabel Ethernet dengan Docker, Anda bisa menjalankan [VPN untuk seluruh rumah](home-gateway.id.md) dan cukup memasukkan IP, Gateway, dan DNS di TV Samsung, LG, atau Apple TV tanpa menyentuh router.
- **Router.** Router dengan WireGuard atau OpenClash dan [server sendiri](i-have-a-key.id.md) berfungsi walau komputer mati. Lihat [TV, konsol, atau router](tv-console-router.id.md).

## Jika tidak berhasil

- **APK tidak terpasang.** Coba `android-armv7.apk` dan pastikan perangkat menjalankan Android 10 atau lebih baru.
- **TV box tidak menampilkan permintaan izin VPN Android.** Sebagian TV box menghapus dialog tersebut, dan aplikasi akan melaporkannya. Gunakan kabel HDMI atau router sebagai gantinya.
- **Samsung, LG, atau Apple TV tidak punya menu proxy.** Hal ini normal di model Tizen, webOS, dan tvOS rumahan. Gunakan router, pencerminan layar penuh, atau kabel HDMI.
- **TV kehilangan internet setelah berbagi dihentikan.** Matikan proxy manual di pengaturan jaringan TV.

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
