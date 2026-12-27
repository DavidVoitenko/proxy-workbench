---
layout: guide
lang: id
title: "Xbox melalui VPN: hotspot, kabel, atau router"
description: "Xbox tidak memiliki setelan proxy. Cara yang berhasil: hotspot Windows, kabel dari komputer, atau router."
entrance: open
order: 19
---

# Xbox melalui VPN: hotspot, kabel, atau router

[English](xbox.md)

Xbox Series X|S dan Xbox One tidak memiliki setelan proxy di menu jaringannya. Di Settings → General → Network settings → Advanced settings hanya ada IP, DNS, alternate MAC address, alternate port, dan QoS tags. Anda tidak bisa memasukkan alamat dan port dari ponsel atau komputer. Gunakan komputer Windows dengan VPN untuk seluruh komputer, atau router.

**Yang Anda perlukan:** Xbox Series X|S atau Xbox One, serta komputer Windows yang menjalankan Proxy Workbench atau router dengan server Anda sendiri.

**Tombol yang Anda perlukan: Entire computer** (Seluruh komputer)

## Hotspot seluler di komputer Windows

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis di sini dalam bahasa Inggris, dengan artinya dalam tanda kurung.

1. Buka Proxy Workbench di Windows, lalu pilih **Internet** di sebelah kiri. Belum punya aplikasinya? [Unduh](https://proxyworkbench.com/download.id.html) dan [buka dengan aman](../program/download-warnings.md#if-your-system-warns-about-a-download). Tekan **Connect** (Hubungkan).
2. Buka **All ways and settings** (Semua cara dan setelan), lalu aktifkan **Entire computer** (Seluruh komputer). Tekan **Yes** (Ya) saat Windows meminta izin, dan tunggu hingga muncul **All browsers and apps** (Semua browser dan aplikasi). Lihat [pilih apa yang melewati VPN](whole-computer.id.md).
3. Di Windows buka **Setelan → Jaringan & internet → Hotspot seluler** (Mobile hotspot). Pilih koneksi internet yang akan dibagikan, pilih Wi-Fi, catat nama jaringan dan kata sandinya, lalu aktifkan Hotspot seluler.
4. Di Xbox tekan tombol Xbox, buka Profile & system → Settings → General → Network settings, lalu hubungkan ke jaringan Wi-Fi Windows tersebut.

Pada beberapa versi Windows, Hotspot seluler membagikan adaptor Wi-Fi atau Ethernet fisik secara langsung, bukan terowongan VPN. Periksa apakah toko atau aplikasi Xbox melihat negara VPN; jika Xbox masih menampilkan alamat atau wilayah biasa Anda, gunakan metode kabel Ethernet atau router di bawah.

<a id="ethernet-cable-from-a-windows-computer"></a>

## Kabel Ethernet dari komputer Windows

1. Hubungkan Xbox ke komputer Windows dengan kabel Ethernet. Biarkan **Entire computer** (Seluruh komputer) tetap aktif di Proxy Workbench.
2. Di Windows tekan Win+R, ketik `ncpa.cpl`, lalu tekan Enter. Buka Properties dari adaptor jaringan VPN yang aktif, buka tab Sharing, izinkan pengguna jaringan lain terhubung melalui koneksi internet komputer ini, lalu pilih adaptor Ethernet yang terhubung ke Xbox.
3. Di Xbox buka Profile & system → Settings → General → Network settings → Advanced settings. Biarkan IP settings dan DNS settings tetap pada Automatic.

## Router

Ini adalah cara paling andal untuk Xbox, dan komputer boleh dimatikan. Anda memerlukan [server Anda sendiri](i-have-a-key.id.md). Di Proxy Workbench buka **All ways and settings → Connect a phone, a TV, a console or a router** (Semua cara dan setelan → Hubungkan ponsel, TV, konsol, atau router) → **Router**, lalu simpan file untuk WireGuard atau OpenClash. Lihat [TV, konsol, atau router](tv-console-router.id.md) dan [penyiapan router](../phone/other-devices.md#router).

Jika Anda memiliki komputer Linux yang selalu menyala dan terhubung ke router lewat kabel Ethernet dengan Docker, Anda juga dapat memakai [VPN untuk seluruh rumah](home-gateway.id.md): arahkan IP, Gateway, dan DNS Xbox ke kontainer itu tanpa mengubah router. Untuk permainan daring dan obrolan suara lewat UDP, server Anda sendiri tetap lebih baik daripada server gratis.

## Xbox Cloud Gaming

Menurut [persyaratan Microsoft](https://support.xbox.com/en-US/help/games-apps/cloud-gaming/getting-started-cloud-gaming), cloud gaming memerlukan kecepatan unduh minimal 20 Mbps (hingga 18 Mbps untuk 1080p dan hingga 30 Mbps untuk 1440p), latensi rendah, dan paket hilang rendah melalui Ethernet atau Wi-Fi 5 GHz. Di komputer periksa [Kecepatan dan alamat](check-connection.id.md); di Android buka **Lainnya → Permainan dan panggilan** dan **Lainnya → Kecepatan dan alamat** ([Android](phone-android.id.md)). Server gratis jarang menjaga aliran tetap stabil; gunakan [server Anda sendiri](i-have-a-key.id.md).

## Cara melihat apakah ini berhasil

Jalankan Test network connection di Xbox lalu buka toko atau aplikasi video: seharusnya terlihat negara VPN.

## Apa yang melewati VPN dan cara mengembalikan

- Melalui terowongan Windows atau router, toko, video, dan unduhan memakai VPN; permainan daring dan suara lewat UDP bekerja paling baik dengan server Anda sendiri di router.
- Setelah selesai, matikan Hotspot seluler atau berbagi internet di Windows, lalu hubungkan kembali Xbox ke Wi-Fi rumah Anda.

## Jika tidak berhasil

- **Xbox melihat alamat biasa Anda.** Hotspot seluler Windows melewati VPN: gunakan berbagi kabel Ethernet atau router.
- **Permainan daring atau obrolan suara gagal.** Sering kali karena UDP atau NAT di server gratis: coba server lain atau server Anda sendiri di router.
- **Tidak ada internet setelah mencabut kabel.** Hubungkan kembali Xbox ke Wi-Fi rumah dengan IP dan DNS otomatis.

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
