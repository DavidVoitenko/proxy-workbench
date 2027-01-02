---
layout: guide
lang: id
title: "VPN gratis untuk Smart TV dan TV box"
description: "Pasang Workbench VPN langsung di Android TV, Google TV, dan Fire TV (Fire OS 7+), atau lihat opsi jujur untuk Samsung, LG, dan Apple TV."
entrance: open
order: 65
---

# VPN gratis untuk Smart TV dan TV box

[English](free-vpn-tv.md)

Di Android TV, Google TV (Android 8+), dan Fire TV (Fire OS 7+), Anda dapat memasang **Workbench VPN** langsung di TV secara gratis tanpa akun. Di Samsung (Tizen), LG (webOS), Apple TV (tvOS), dan Roku, aplikasi kami tidak dapat dipasang, jadi gunakan pencerminan HDMI, router, atau opsi lain di bawah.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.id.html">Unduh Proxy Workbench</a></p>

## Cara memasang di Android TV, Google TV, atau Fire TV

1. Periksa sistem di dalam TV Anda pada **Settings → About** ([panduan merek](tv-brands.id.md)). Anda memerlukan Android 8 atau lebih baru, atau Fire OS 7 atau lebih baru ([panduan Fire TV](fire-tv.id.md)).
2. Pindahkan APK (`android-arm64.apk`, atau `android-armv7.apk` jika ditolak) ke TV melalui peramban TV atau Downloader dari [halaman unduhan](https://proxyworkbench.com/download.id.html), flashdisk USB, atau **Bagikan melalui Wi-Fi** dari ponsel Android ([selengkapnya](android-tv.id.md)).
3. Buka opsi pengembang (tekan OK 7 kali pada Build atau nama perangkat), lalu izinkan pemasangan aplikasi tidak dikenal untuk peramban, Downloader, atau pengelola file Anda.
4. Pasang lalu buka **Workbench VPN**. Fokus berada di **Hubungkan**: tekan **OK**, pilih **Mengerti, hubungkan** atau **Tanpa server milik orang lain**, lalu setujui permintaan VPN Android.
5. Setelah selesai, matikan izin aplikasi tidak dikenal. Gunakan **Lainnya → Aktifkan otomatis** jika Anda ingin VPN selalu aktif setelah TV dimulai ulang.

Server gratis dijalankan oleh orang asing dan bisa terputus saat memutar video: jangan masuk ke akun penting melaluinya ([Seberapa amankah ini?](is-it-safe.id.md)). Untuk menonton dengan stabil setiap hari, [server sendiri](own-server.id.md) bekerja lebih baik.

## Bisakah aplikasi dipasang di Samsung, LG, atau Apple TV?

Tidak. TV Samsung (Tizen), LG (webOS), Apple TV (tvOS), Roku, VIDAA, dan Titan OS versi konsumen tidak dapat menjalankan APK Android. Gunakan kabel HDMI atau pencerminan seluruh layar dari komputer, router dengan [server sendiri](tv-console-router.id.md), [gerbang rumah](home-gateway.id.md) Linux, atau VPN gratis dari App Store di tvOS 17+ ([Samsung dan LG](tv-samsung-lg.id.md), [Apple TV](apple-tv.id.md)).

## File APK mana yang cocok untuk TV box saya?

Coba `android-arm64.apk` terlebih dahulu. Jika TV atau TV box menolaknya karena tidak kompatibel, pasang `android-armv7.apk` dari [halaman unduhan](https://proxyworkbench.com/download.id.html#android) yang sama.

## Apakah cast dari pemutar video ponsel memakai VPN ponsel?

Biasanya tidak. Tombol cast atau AirPlay di dalam pemutar video meminta TV memuat video secara langsung, melewati VPN ponsel. Cerminkan seluruh layar atau sambungkan komputer lewat HDMI sebagai gantinya (beberapa layanan berbayar memblokir pencerminan).

## Jika tidak berhasil

- **APK tidak mau terpasang.** Pastikan Android 8 atau lebih baru, lalu coba `android-armv7.apk`.
- **Tidak muncul permintaan VPN Android.** Sebagian TV box menghapus dialog VPN sistem. Gunakan kabel HDMI atau router sebagai gantinya.
- **TV kehilangan internet setelah berbagi proxy manual berhenti.** Matikan proxy manual di setelan jaringan TV.
- **Video tersendat atau berhenti di server gratis.** Pindah ke negara lain atau gunakan [server sendiri](own-server.id.md).

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
