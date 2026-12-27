---
layout: guide
lang: id
title: "TV Samsung dan LG melalui VPN"
description: "Aplikasi VPN kami tidak bisa dipasang di Tizen atau webOS. Gunakan gateway rumah, atau komputer maupun ponsel di dekat TV."
entrance: open
order: 20.3
---

# TV Samsung dan LG melalui VPN

[English](tv-samsung-lg.md)

TV Samsung menjalankan Tizen dan TV LG menjalankan webOS. Aplikasi kami tidak bisa dipasang di sana. Setelan jaringannya mengizinkan Anda mengetik alamat, mask, gateway, dan DNS ([Samsung](https://www.samsung.com/us/support/troubleshoot/TSG10002209/), [LG](https://www.lg.com/us/support/help-library/lg-tv-how-to-manually-change-the-dns-server-settings--20150576570174)), tetapi tidak memiliki menu untuk proxy HTTP, jadi alamat dan port dari program kami tidak bisa dimasukkan.

## Melalui gateway rumah

**Yang Anda perlukan:** komputer Linux yang selalu menyala dan terhubung ke router lewat kabel. [Siapkan gateway](home-gateway.id.md) dulu; ia akan menampilkan empat angka untuk TV.

1. Samsung: buka Settings → General (atau Connection) → Network → Network Status → IP Settings. Atur IP setting dan DNS setting ke Enter manually.
2. LG dengan webOS 6 atau lebih baru: buka All Settings → General → Network, pilih koneksi kabel atau Wi-Fi, lalu Edit (untuk Wi-Fi: Advanced Wi-Fi Settings). Matikan Set Automatically. Pada model lebih lama, mulai dari All Settings → Network atau Connection.
3. Ketik alamat IP, subnet mask, gateway, dan DNS dari gateway lalu hubungkan.
4. Untuk kembali, atur semuanya ke otomatis lagi.

[Periksa IPv6](home-gateway.id.md#periksa-ipv6) di router juga, kalau tidak sebagian lalu lintas akan melewati VPN secara langsung.

<a id="through-a-windows-computer"></a>

## Melalui komputer Windows

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis di sini dalam bahasa Inggris, dengan artinya dalam tanda kurung.

TV terhubung ke Wi-Fi komputer itu sendiri.

1. Di Proxy Workbench pilih **Internet**, tekan **Connect** (Hubungkan), buka **All ways and settings** (Semua cara dan setelan), lalu aktifkan **Entire computer** (Seluruh komputer). Tekan **Yes** (Ya) saat Windows bertanya.
2. Di Windows buka **Setelan → Jaringan & internet → Hotspot seluler** (Mobile hotspot) lalu aktifkan.
3. Di TV, hubungkan ke jaringan Wi-Fi tersebut.

Beberapa versi Windows membagikan koneksi biasa di luar VPN. Jika TV masih menampilkan negara Anda biasanya, gunakan gateway atau [kabel dari komputer](xbox.id.md#ethernet-cable-from-a-windows-computer).

## Tampilkan layar komputer atau ponsel

Video kemudian diputar di perangkat Anda melalui VPN-nya, dan TV hanya menampilkan gambarnya.

- Kabel HDMI dari komputer adalah cara paling sederhana.
- Tanpa kabel: dari Windows tekan [Win+K](https://support.microsoft.com/en-us/windows/hardware/display-graphics/screen-mirroring-and-projecting-to-your-pc-or-wireless-display), dari Mac gunakan [pencerminan layar](https://support.apple.com/guide/mac-help/stream-video-and-audio-with-airplay-mchld7e543a0/mac), dari ponsel gunakan [pencerminan Samsung](https://www.samsung.com/us/support/answer/ANS10001896/) atau [pencerminan LG](https://www.lg.com/us/support/help-library/mirror-your-smartphone-to-your-lg-tv-wirelessly--20155311499809). Tidak semua model mendukung setiap cara tersebut.
- Cerminkan seluruh layar. Tombol cast di dalam video membuat TV memuat video sendiri di luar VPN.
- Samsung menyarankan mematikan VPN jika pencerminan melaporkan kesalahan setelan VPN. Dalam hal itu, gunakan kabel. Beberapa layanan berbayar tidak mengizinkan pencerminan.

Hotspot ponsel tidak membantu: aplikasi ponsel kami membagikan VPN lewat alamat dan port, sedangkan TV ini tidak punya tempat untuk memasukkannya.

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
