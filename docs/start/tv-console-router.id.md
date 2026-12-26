---
layout: guide
lang: id
title: "TV, konsol, atau router"
description: "Bawa VPN ke televisi, PlayStation, Switch, Xbox, Apple TV, atau seluruh rumah."
entrance: open
order: 16
---

# TV, konsol, atau router

[English](tv-console-router.md)

Konsol atau TV tidak selalu bisa memasang VPN. Proxy adalah alamat ponsel atau komputer Anda yang meneruskan lalu lintas web melalui VPN. Komputer, ponsel Android, atau router Anda bisa membantu. Cari perangkat Anda di bawah.

| Perangkat | Yang membantu | Apakah komputer harus tetap menyala? |
| --- | --- | --- |
| [PlayStation (PS5, PS4)](playstation.id.md), [Nintendo Switch dan Switch 2](nintendo-switch.id.md), TV dengan setelan proxy | Alamat dan port dari ponsel Android atau komputer | Ya (atau ponsel) |
| [Ponsel Android lebih lama dari 10](#old-phone) | Alamat dan port dari komputer | Ya |
| [Android TV, Google TV, TV box, Fire TV](android-tv.id.md) | Aplikasi kami langsung di TV | Tidak |
| [Xbox (Series X, Series S, One)](xbox.id.md) | Hotspot Windows, kabel Ethernet dari Windows, router, atau [gateway Linux berkabel](home-gateway.id.md) | Ya, atau router / Linux |
| [Apple TV (tvOS)](apple-tv.id.md) | Aplikasi gratis di App Store (tvOS 17+), [gateway Linux berkabel](home-gateway.id.md), router, pencerminan AirPlay, atau HDMI | Tidak (aplikasi/router) / Linux |
| [TV tanpa Android (Samsung, LG)](tv-samsung-lg.id.md) | Kabel HDMI, pencerminan seluruh layar, router, atau [gateway Linux berkabel](home-gateway.id.md) (proxy hanya pada model langka) | Ya, atau router / Linux |
| Semua perangkat di rumah | Router dan server Anda sendiri, atau [gateway Linux berkabel](home-gateway.id.md) | Tidak (router) / Linux |

Panduan singkat per perangkat: [PlayStation](playstation.id.md) · [Nintendo Switch](nintendo-switch.id.md) · [Xbox](xbox.id.md) · [Apple TV](apple-tv.id.md) · [Android TV, Fire TV, Apple TV, Samsung, dan LG](android-tv.id.md) · [VPN untuk seluruh rumah](home-gateway.id.md) · [Cara yang cocok untuk TV saya](tv-brands.id.md) · [Fire TV Stick](fire-tv.id.md) · [Samsung dan LG](tv-samsung-lg.id.md).

## PlayStation, Nintendo Switch, TV dengan setelan proxy (dari komputer)

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis di sini dalam bahasa Inggris, dengan artinya dalam tanda kurung.

1. Buka Proxy Workbench, lalu pilih **Internet** di sebelah kiri. Belum punya aplikasinya? [Unduh](https://proxyworkbench.com/download.id.html) dan [buka dengan aman](../program/download-warnings.md#if-your-system-warns-about-a-download). Tekan **Connect** (Hubungkan).
2. Tekan **All ways and settings → Connect a phone, a TV, a console or a router** (Semua cara dan setelan → Hubungkan ponsel, TV, konsol, atau router), lalu **TV and console** (TV dan konsol) dan **Console, or a TV with a proxy setting** (Konsol, atau TV dengan setelan proxy).
3. Tekan **Show the address and the port** (Tampilkan alamat dan port). **Address** (Alamat) dan **Port** akan muncul di halaman itu (biasanya port `8888`, `8080`, atau `3128`). Di Wi-Fi publik tanpa kata sandi, aplikasi akan bertanya dulu karena orang lain juga memakai jaringan tersebut.
4. Di konsol atau TV, buka setelan jaringan, pilih jaringan rumah Anda, aktifkan server proxy, lalu ketik alamat dan port tersebut. Biarkan nama pengguna dan kata sandi kosong.
5. Mulai pemeriksaan internet di konsol. Pertama kali mungkin gagal. Komputer akan bertanya apakah perangkat itu milik Anda: tekan **Yes, allow** (Ya, izinkan).
6. Mulai pemeriksaan di konsol sekali lagi.

Komputer menampilkan **It works through this computer.** (Berfungsi melalui komputer ini.) di samping perangkat. Hingga 8 perangkat dapat menggunakannya sekaligus, dan akses tetap tersimpan di jaringan rumah yang sama setelah memulai ulang. Gunakan **Remove** (Hapus) di samping perangkat atau **Turn off for all** (Matikan untuk semua) untuk berhenti. Perangkat hanya bisa mengakses internet, tidak pernah ke komputer itu sendiri atau perangkat lain di jaringan rumah Anda.

Toko aplikasi, video, dan unduhan akan melewati komputer. Permainan daring sebagian besar melewati proxy secara langsung: untuk itu Anda memerlukan router. Saat komputer mati, matikan juga proxy di konsol agar internetnya tetap berfungsi.

<a id="old-phone"></a>

## Ponsel Android lebih lama dari 10

1. Ikuti langkah 1 sampai 3 di atas pada komputer untuk mendapatkan **Address** (Alamat) dan **Port**.
2. Di ponsel, buka **Setelan → Wi-Fi** (atau **Jaringan & internet → Wi-Fi**). Ketuk dan tahan jaringan Wi-Fi rumah Anda, atau ketuk ikon setelannya, lalu pilih **Ubah jaringan**.
3. Buka **Opsi lanjutan**, atur **Proxy** ke **Manual**, masukkan **Address** dan **Port** dari komputer, lalu ketuk **Simpan**.
4. Buka sebuah halaman di browser ponsel. Pertama kali mungkin gagal. Di komputer, tekan **Yes, allow** (Ya, izinkan), lalu muat ulang halaman di ponsel.

Beberapa aplikasi mengabaikan proxy Wi-Fi dan tidak melewati komputer. Saat komputer mati atau Anda keluar rumah, kembalikan **Proxy** ke **Tidak ada** di setelan Wi-Fi yang sama, agar ponsel tetap bisa terhubung ke internet di jaringan itu.

## Dari ponsel Android

Di Android TV, Google TV, atau TV box, pasang Workbench VPN langsung di TV. Untuk PlayStation, Switch, TV lain dengan menu proxy, atau tablet di Wi-Fi yang sama atau hotspot ponsel, ponsel dapat membagikan VPN-nya ([mengapa hotspot biasa melewati VPN](android-hotspot-vpn.id.md)):

1. Hubungkan Workbench VPN di ponsel melalui server. Mode sambungan langsung tidak bisa berbagi.
2. Di halaman utama, ketuk **Bagikan VPN ke TV** (atau buka **Lainnya → Bagikan VPN**) lalu ketuk **Bagikan**. Alamat dan port muncul di halaman itu (biasanya port `8899`).
3. Di TV, konsol, atau tablet, buka setelan jaringan, hubungkan ke Wi-Fi atau hotspot yang sama, pilih proxy manual, lalu masukkan alamat dan port tersebut. Biarkan nama pengguna dan kata sandi kosong.
4. Saat perangkat terhubung, ponsel akan bertanya apakah itu milik Anda. Ketuk **Izinkan**. Perangkat muncul di bawah **Perangkat yang diizinkan** dan hanya diizinkan selama sesi ini.

Dengan setelan proxy di TV atau konsol, toko aplikasi, video, dan unduhan melewati ponsel (hanya TCP), sedangkan permainan daring dan aplikasi yang mengabaikan proxy perangkat melewatinya secara langsung. Berbagi berhenti otomatis saat VPN atau Wi-Fi terputus, dan Anda dapat mengetuk **Putuskan** di samping perangkat yang diizinkan atau **Hentikan** kapan saja. Setelah selesai, matikan proxy di TV atau konsol agar internetnya kembali normal.

## Bagikan VPN ke perangkat mana pun dengan kode QR

1. Di ponsel Android yang sudah terhubung ke VPN melalui server, buka **Bagikan VPN** lalu aktifkan berbagi. Ponsel menampilkan kode QR serta alamat lokal dan port.
2. Di perangkat lain, hubungkan ke Wi-Fi atau hotspot ponsel yang sama.
3. Di ponsel atau tablet, arahkan kamera ke kode QR. Sebuah halaman terbuka dengan langkah untuk perangkat ini dan tombol untuk menyalin alamat serta port. Komputer, TV, atau konsol tidak punya kamera: ketik alamat dan port dari layar ponsel.
   - **iPhone dan iPad:** ikuti langkah untuk **Pengaturan → Wi-Fi → i → Konfigurasi Proxy → Otomatis** menggunakan alamat `/proxy.pac` yang tampil di halaman, atau atur proxy manual.
   - **Ponsel Android lain:** unduh Workbench VPN langsung dari ponsel pertama jika perlu, lalu ketuk **Hubungkan melalui ponsel ini** untuk menambahkan ponsel ini sebagai server dan terhubung. Panggilan dan permainan daring juga berfungsi melalui ponsel pertama jika servernya mendukung UDP. Langkah proxy Wi-Fi manual juga ditampilkan.
   - **Windows, macOS, dan Linux:** gunakan alamat skrip penyiapan otomatis (`/proxy.pac`) di setelan proxy sistem, atau atur proxy manual.
   - **ChromeOS, browser TV, dan konsol:** masukkan alamat dan port secara manual, lalu kosongkan nama pengguna dan kata sandi.
4. Saat perangkat lain benar-benar menggunakan proxy, ponsel pertama bertanya apakah perangkat itu milik Anda. Membuka halaman penyiapan atau `/proxy.pac` tidak memicu pertanyaan ini. Ketuk **Izinkan** satu kali untuk sesi ini.

File `/proxy.pac` mengirim situs publik melalui ponsel tanpa kembali ke koneksi langsung, dan membiarkan alamat jaringan rumah saja yang langsung. Melalui proxy, browser, video, dan unduhan melewati ponsel, sedangkan sebagian besar permainan daring dan beberapa aplikasi mengabaikan proxy dan melewatinya secara langsung. Ponsel Android lain dengan Workbench VPN mengirim semua aplikasi melalui ponsel pertama, termasuk panggilan dan permainan UDP saat server mendukung UDP. Saat berbagi berakhir, matikan proxy di perangkat lain agar mendapat internet lagi.

## Apple TV, Samsung, LG, atau Xbox

- **Xbox (Series X|S, One):** tidak ada setelan proxy. Gunakan hotspot seluler Windows dengan **Entire computer** (Seluruh komputer), kabel Ethernet dengan berbagi koneksi internet Windows, atau router. Lihat [Xbox](xbox.id.md).
- **Apple TV (tvOS):** model rumahan tidak memiliki menu proxy manual di setelan Wi-Fi (hanya profil konfigurasi melalui MDM). Lihat [Apple TV melalui VPN](apple-tv.id.md) untuk aplikasi gratis App Store (tvOS 17+), gateway rumah Linux, pencerminan AirPlay, HDMI, atau router.
- **Samsung (Tizen) dan LG (webOS):** model rumahan biasanya tidak memiliki menu proxy (hanya IP dan DNS). Hubungkan komputer dengan kabel HDMI lalu cerminkan seluruh layar.
- Tombol cast atau AirPlay di dalam pemutar video tidak membantu: TV memuat video sendiri di luar VPN. Cerminkan seluruh layar sebagai gantinya (beberapa layanan berbayar melarang pencerminan).

## Untuk pengguna berpengalaman: router

Router memerlukan [server Anda sendiri](i-have-a-key.id.md). Server gratis sering berhenti, dan saat itu seluruh rumah bisa kehilangan internet. Di **All ways and settings → Connect a phone, a TV, a console or a router → Router** (Semua cara dan setelan → Hubungkan ponsel, TV, konsol, atau router → Router), aplikasi membuat file untuk router dengan WireGuard atau OpenClash dan menjelaskan cara memakainya.

## Jika tidak berhasil

- **Ponsel atau komputer tidak bertanya.** Konsol harus berada di jaringan rumah yang sama. Jaringan tamu memisahkan perangkat. Jika firewall komputer menanyakan koneksi masuk, izinkan.
- **Sempat berfungsi lalu berhenti.** Router mungkin memberi komputer atau ponsel alamat lain, atau berbagi di ponsel berhenti. Halaman menampilkan alamat terbaru: ketik lagi di konsol.
- **Tidak ada internet setelah berhenti.** Matikan proxy di setelan jaringan konsol atau TV.

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
