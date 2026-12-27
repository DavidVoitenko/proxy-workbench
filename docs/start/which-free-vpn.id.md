---
layout: guide
lang: id
title: "VPN gratis mana yang harus dipilih: perbandingan jujur"
description: "Bandingkan daftar server terbuka, paket gratis VPN terkenal, Tor, Psiphon, dan server sendiri dengan tautan resmi dan kekurangan yang jelas."
entrance: open
order: 69
---

# VPN gratis mana yang harus dipilih: perbandingan jujur

[English](which-free-vpn.md)

Tidak ada satu VPN gratis yang cocok untuk semua kebutuhan, karena server membutuhkan biaya dan setiap opsi gratis menukar privasi, batasan, atau stabilitas demi harga. Pilih jenis di bawah ini yang sesuai dengan kebutuhan Anda yang sebenarnya.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.id.html">Unduh Proxy Workbench</a></p>

| Jenis | Kelebihan | Batasan dan risiko | Paling cocok untuk |
| --- | --- | --- | --- |
| **Server publik terbuka** (Proxy Workbench, [VPN Gate](https://www.vpngate.net/)) | Gratis, tanpa akun, klien sumber terbuka ([Hubungkan](connect.id.md), [catatan VPN Gate](vpn-gate.id.md)) | Dijalankan orang asing yang melihat IP dan nama situs Anda; server muncul dan hilang | Membaca terbuka dan menonton video tanpa masuk akun |
| **Paket gratis layanan terkenal** ([Proton VPN Free](https://protonvpn.com/free-vpn), [Windscribe Free](https://windscribe.com/features/use-for-free), [Cloudflare WARP](https://www.cloudflare.com/application/terms/)) | Kebijakan tertulis dan server terkelola; Proton Free memberi data tanpa batas di 1 perangkat tanpa iklan dengan aplikasi sumber terbuka; Windscribe Free memberi 10 GB/bulan dengan email (2 GB tanpa email) di 10 negara | Perlu akun untuk paket VPN, batas perangkat/data/negara; Cloudflare WARP bukan pengubah negara dan melihat IP asli Anda saat dipakai sendiri | Pemakaian harian dalam batas tersebut jika Anda memercayai perusahaannya |
| **[Tor](https://www.torproject.org/)** ([panduan](https://tb-manual.torproject.org/)) | Gratis, sumber terbuka, jaringan relawan berlapis sehingga tidak ada satu server pun yang melihat IP Anda sekaligus situsnya; [jembatan](https://tb-manual.torproject.org/bridges/) membantu di jaringan ketat | Jeda lebih tinggi secara bawaan, tidak cocok untuk game atau panggilan, sering muncul pemeriksaan situs (CAPTCHA) | Menjelajah web yang sensitif terhadap privasi |
| **[Psiphon](https://psiphon.ca/)** | Gratis, sumber terbuka, tanpa akun; berpindah otomatis antara transpor VPN, SSH, dan proxy HTTP | Versi gratis menampilkan iklan dan lebih berfokus pada akses daripada anonimitas | Akses cepat saat protokol VPN standar diblokir |
| **Server sendiri (VPS)** ([panduan](buy-own-vpn.id.md), [penyiapan](own-server.id.md)) | IP khusus, koneksi lebih stabil, cocok untuk akun dan email; tidak ada orang asing yang melihat lalu lintas Anda (penyedia hosting melihat tagihan dan lalu lintas) | Biaya sekitar $2 sampai $7 atau €2 sampai €7 per bulan, perlu penyiapan singkat, satu negara per server | Pekerjaan harian, kehati-hatian bank, dan akun pribadi |

Proxy Workbench dapat bekerja dengan server publik terbuka, Tor, Cloudflare WARP, salinan Psiphon Anda sendiri, dan server Anda sendiri dalam satu aplikasi sumber terbuka ([Tor dan WARP](../vpn/tor-and-warp.md)).

## Cara memilih dengan aman

1. Tentukan apakah Anda hanya butuh situs terbuka dan video, atau akun, email, dan pekerjaan.
2. Cocokkan kebutuhan itu dengan satu baris di atas: jangan gunakan server terbuka milik orang asing untuk kata sandi atau layanan bank ([Seberapa amankah ini?](is-it-safe.id.md)).
3. Unduh hanya dari situs resmi dan periksa checksum SHA-256 bila tersedia ([peringatan unduhan](../program/download-warnings.md#if-your-system-warns-about-a-download)).
4. Setelah terhubung, periksa apa yang benar-benar dilihat situs di [vpn-check](https://proxyworkbench.com/vpn-check.id.html) lalu baca [proxy, VPN, Tor, atau DNS](vpn-proxy-tor-dns.id.md).

## Mengapa sebagian VPN gratis berisiko?

Menjalankan server memerlukan biaya. Jika suatu layanan tidak menjelaskan cara pendanaannya (paket berbayar, hibah, iklan, atau relawan), berhati-hatilah terhadap kebijakan privasi, izin aplikasi, dan pelacakannya.

## Apakah Tor sama dengan VPN?

Tidak. Tor mengarahkan lalu lintas peramban melalui beberapa relawan sehingga tidak satu pun relawan melihat siapa Anda sekaligus situs mana yang Anda buka, sedangkan VPN biasa mengirim lalu lintas melalui satu server yang Anda percayai.

## Kapan menyewa server sendiri lebih baik daripada VPN gratis mana pun?

Saat Anda membutuhkan negara yang sama setiap hari, video atau panggilan yang stabil, atau akses ke akun dan email tanpa berbagi alamat IP dengan orang asing.

## Jika tidak berhasil

- **Tidak ada yang terhubung di jaringan ketat.** Coba jembatan Tor ([selengkapnya](../vpn/tor-and-warp.md)) atau baca [Hanya situs yang disetujui yang bisa dibuka](allowed-sites-only.id.md).
- **Situs web terus menampilkan CAPTCHA.** Alamat keluar bersama memicu pemeriksaan tambahan; ganti server atau gunakan [server sendiri](own-server.id.md).
- **Tidak yakin siapa yang melihat lalu lintas Anda.** Bandingkan semua jalur di [proxy, VPN, Tor, atau DNS](vpn-proxy-tor-dns.id.md).

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
