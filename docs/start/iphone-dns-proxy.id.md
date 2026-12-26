---
layout: guide
lang: id
title: "DNS terenkripsi dalam satu file dan proxy Wi-Fi satu baris"
description: "Pilihan yang sudah tersedia di Proxy Workbench untuk iPhone tanpa aplikasi: profil DNS terenkripsi dan proxy Wi-Fi otomatis satu baris."
entrance: open
order: 14.6
---

# DNS terenkripsi dalam satu file dan proxy Wi-Fi satu baris

[English](iphone-dns-proxy.md)

Kedua pilihan ini sudah ada di Proxy Workbench dan berjalan lewat komputer di Wi-Fi yang sama: profil DNS terenkripsi dijalankan dari terminal, dan proxy Wi-Fi satu baris ada langsung di dalam aplikasi desktop. Keduanya tidak menggantikan VPN penuh di luar Wi-Fi rumah Anda.

## DNS terenkripsi dalam satu file (iOS 14 dan lebih baru)

Profil `.mobileconfig` mengenkripsi kueri DNS melalui Cloudflare (`cloudflare`), Google (`google`), Quad9 (`quad9`), atau AdGuard (`adguard`). Ini bukan VPN: ini hanya menyembunyikan permintaan DNS dari blokir sederhana dan tidak mengubah alamat IP Anda ([Proxy, VPN, Tor, atau DNS](vpn-proxy-tor-dns.id.md)).

1. Di terminal pada komputer, jalankan:

   ```sh
   proxy-workbench unblock share --dns cloudflare
   ```

   Anda dapat mengganti `cloudflare` dengan `google`, `quad9`, atau `adguard`.
2. Pindai kode QR dengan kamera iPhone di Wi-Fi yang sama dan buka halamannya di **Safari** (peramban lain tidak akan menginstal profil ini). Peringatan tentang sertifikat komputer Anda memang wajar: lanjutkan hanya jika alamatnya cocok.
3. Ketuk **Download the setting** (Unduh pengaturan) dan **Izinkan**.
4. Dalam waktu 8 menit, buka **Pengaturan → Profil Diunduh**, lalu ketuk **Instal** ([Apple](https://support.apple.com/102400)).

Untuk menghapus profil nanti, buka **Pengaturan → Umum → VPN & Manajemen Perangkat**, lalu ketuk **Hapus Profil** ([Apple](https://support.apple.com/guide/personal-safety/ips327569a75/web)). Saat ini belum ada tombol desktop atau unduhan `.mobileconfig` langsung di situs web: untuk sementara hanya berjalan dari terminal. Info selengkapnya: [Hubungkan ponsel dari komputer](../phone/phones-from-the-computer.md#encrypt-dns-requests-on-my-iphone).

## Proxy satu baris di Wi-Fi

Cara ini mengirim Safari dan sebagian besar aplikasi iPhone melalui koneksi Proxy Workbench komputer Anda tanpa aplikasi terinstal di iPhone ([Apple](https://support.apple.com/guide/iphone/iphd1cf4268/ios)).

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis dalam bahasa Inggris dengan artinya dalam tanda kurung.

1. Di komputer, buka **Internet**, tekan **Connect** (Hubungkan), dan tunggu sampai muncul **You are connected** (Terhubung).
2. Tekan **All ways and settings** (Semua cara dan setelan) **→ Connect a phone, a TV, a console or a router** (Hubungkan ponsel, TV, konsol, atau router) **→ iPhone → Without apps, over this Wi-Fi** (Tanpa aplikasi, lewat Wi-Fi ini). (Terminal: `proxy-workbench unblock share --wifi`.)
3. Pindai kode QR di iPhone, lalu ketuk **Copy the address** (Salin alamat).
4. Buka **Pengaturan → Wi-Fi**, ketuk ikon “i” di samping jaringan Anda, buka **Konfigurasi Proxy** di bagian bawah, pilih **Otomatis**, tempel alamatnya ke **URL**, lalu ketuk **Simpan**.
5. Kembali ke halaman di ponsel, lalu ketuk **Check** (Periksa).

**Batasan:** cara ini hanya berfungsi selama komputer tetap menyala di Wi-Fi yang sama (tidak ada proxy satu baris jarak jauh tanpa komputer di dekat Anda). Panggilan, permainan, surel, dan beberapa aplikasi pesan berjalan langsung tanpa melalui komputer. Setelah selesai, kembalikan **Konfigurasi Proxy** ke **Mati**; jika tidak, situs akan tersendat saat komputer mati. Info selengkapnya: [Hubungkan iPhone: tiga cara](phone-iphone.id.md#2-tanpa-aplikasi-melalui-wi-fi-ini).

Jika komputer Anda memakai server gratis, server itu dijalankan oleh orang lain dan mereka dapat melihat situs yang Anda buka. Jangan masukkan kata sandi atau buka situs bank lewat server ini.

Ada yang tidak berfungsi? Tanyakan kepada AI atau hubungi proyek melalui [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
