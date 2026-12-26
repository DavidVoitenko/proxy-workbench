---
layout: guide
lang: id
title: "Cara mematikan atau menghapus VPN apa pun"
description: "Matikan atau hapus VPN di iPhone, Android, Windows, atau Mac, dan pulihkan internet jika terputus."
entrance: both
order: 6
---

# Cara mematikan atau menghapus VPN apa pun

[English](turn-off-vpn.md)

Mematikan VPN membiarkannya tetap ada di perangkat. Menghapusnya akan membuangnya. Paket berbayar tetap berjalan dalam kedua kasus: lihat [cara membatalkannya](cancel-vpn-subscription.id.md). Apakah perangkat itu milik kantor atau sekolah? Tanyakan kepada pengelolanya terlebih dahulu.

## iPhone dan iPad

1. Buka **Pengaturan → Umum → VPN & Manajemen Perangkat**.
2. Untuk mematikan VPN, putuskan sambungannya di sana.
3. Untuk menghapusnya, ketuk “i” di sampingnya, lalu **Delete VPN** (Hapus VPN), dan konfirmasi ([Apple](https://support.apple.com/en-gb/guide/platform-support/sup7e57396ba/web)).
4. Hapus juga aplikasi VPN tersebut: tekan dan tahan ikonnya, pilih **Hapus App**, lalu hapus ([Apple](https://support.apple.com/en-us/101550)).

## VPN di iPhone menyala sendiri

- **Connect On Demand.** Ketuk “i” di samping VPN. Jika Anda melihat **Connect On Demand**, matikan.
- **Aplikasinya.** Aplikasi VPN dapat menambahkan kembali VPN. Matikan koneksi otomatis di dalamnya, atau hapus aplikasinya.
- **Profil.** Di **Pengaturan → Umum → VPN & Manajemen Perangkat**, ketuk profil yang tidak Anda inginkan, lalu **Hapus Profil**, dan mulai ulang iPhone. Setelan dan aplikasi yang datang bersama profil itu juga akan terhapus ([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web)).

## Android

1. Buka **Setelan → Jaringan & internet → VPN**. Nama menu bisa berbeda antarponsel: jika tidak menemukannya, cari “VPN” di setelan.
2. Ketuk ikon roda gigi di samping VPN. Matikan VPN. Apakah **VPN selalu aktif** (Always-on VPN) menyala? Matikan juga.
3. Untuk menghapusnya, ketuk **Lupakan** ([Google](https://support.google.com/android/answer/9089766)).
4. Apakah datang bersama aplikasi? Di **Google Play**, ketuk foto profil Anda, **Kelola aplikasi & perangkat**, **Kelola**, pilih aplikasinya, lalu ketuk **Uninstal** ([Google](https://support.google.com/googleplay/answer/13627402)).

## Windows

1. Untuk mematikannya, pilih ikon jaringan di bilah tugas lalu matikan VPN. VPN yang sama ada di **Setelan → Jaringan & internet → VPN** ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/connect-to-a-vpn-in-windows)).
2. VPN dengan programnya sendiri: buka **Setelan → Aplikasi → Aplikasi terinstal**, temukan, tekan tiga titik, lalu **Hapus instalan** ([Microsoft](https://support.microsoft.com/en-us/windows/uninstall-or-remove-apps-and-programs-in-windows-4b55f974-2cc6-2d2b-d092-5905080eaf98)).
3. Koneksi yang ditambahkan ke Windows secara manual dapat dihapus di PowerShell: `Get-VpnConnection` menampilkan namanya, `Remove-VpnConnection -Name "nama"` menghapus salah satunya ([Microsoft](https://learn.microsoft.com/en-us/powershell/module/vpnclient/remove-vpnconnection)).

## Mac

1. Buka **Setelan Sistem** lalu klik **VPN** di sebelah kiri. Matikan sakelarnya.
2. Untuk menghapusnya, klik “i” di sampingnya, lalu **Remove Configuration** (Hapus Konfigurasi) ([Apple](https://support.apple.com/guide/mac-help/change-vpn-settings-on-mac-mchlp1579/mac)). **Connect on demand** ada di halaman yang sama: matikan jika VPN muncul kembali.
3. Profil: **Setelan Sistem → Umum → Manajemen Perangkat**, pilih profil itu, lalu hapus ([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web)).
4. Aplikasinya: jalankan penghapus instalasinya jika ada, atau seret dari **Aplikasi** ke Tong Sampah ([Apple](https://support.apple.com/en-us/102610)).

## Tidak ada internet setelah memakai VPN

VPN bisa meninggalkan setelan proxy atau DNS. Mulai ulang komputer dulu, lalu lihat di sini. Di komputer kantor, setelan ini mungkin memang disengaja.

- **Windows, proxy.** **Setelan → Jaringan & internet → Proxy**: tekan **Siapkan** di samping **Gunakan server proxy**, matikan, lalu tekan **Simpan**. Lakukan hal yang sama untuk **Gunakan skrip penyiapan** ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/use-a-proxy-server-in-windows)).
- **Windows, DNS.** **Setelan → Jaringan & internet → Wi-Fi** atau **Ethernet**, buka jaringan Anda, tekan **Edit** di samping **Penetapan IP**, pilih **Otomatis (DHCP)**, lalu tekan **Simpan** ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/essential-network-settings-and-tasks-in-windows)). Catat nilai lamanya terlebih dahulu.
- **Mac, proxy.** **Setelan Sistem → Jaringan**, pilih koneksi Anda, **Detail → Proxy**: matikan proxy yang tidak Anda atur sendiri, lalu tekan **Oke**.
- **Mac, DNS.** Masih di **Detail**, lalu **DNS**: pilih server yang tidak Anda tambahkan lalu tekan tombol minus ([Apple](https://support.apple.com/guide/mac-help/mh14127/mac)).

## Jika VPN-nya adalah Proxy Workbench

- **Disconnect** (Putuskan) mengembalikan setelan internet yang diubah aplikasi.
- Setelah aplikasi berhenti mendadak, jalankan lagi. Jika muncul pesan bahwa setelan belum kembali, tekan **Details** (Detail), lalu **Restore the settings** (Pulihkan setelan).
- Apakah Anda mengaktifkan DNS terenkripsi untuk seluruh komputer? Tekan **Put the previous settings back** (Kembalikan setelan sebelumnya).
- Untuk menghapus semuanya, ikuti [Hapus aplikasi](remove-the-app.id.md).

Aplikasi hanya mengembalikan perubahannya sendiri. Apa yang ditinggalkan VPN lain harus dihapus secara manual seperti di atas.

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
