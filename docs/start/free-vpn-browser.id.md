---
layout: guide
lang: id
title: "Ekstensi VPN gratis untuk Chrome, Edge, dan Firefox"
description: "Muat ekstensi peramban sumber terbuka tanpa memasang aplikasi komputer atau hak admin di Chrome, Edge, Brave, Opera, atau Firefox."
entrance: open
order: 66
---

# Ekstensi VPN gratis untuk Chrome, Edge, dan Firefox

[English](free-vpn-browser.md)

Ekstensi peramban Proxy Workbench hanya mengarahkan peramban ini melalui proxy gratis yang sudah diperiksa, proxy Anda sendiri, atau gerbang lokal. Ekstensi ini gratis, sumber terbuka, tidak perlu akun, dan berjalan tanpa memasang aplikasi komputer atau hak administrator.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.id.html">Unduh Proxy Workbench</a></p>

## Cara memuat ekstensi peramban

1. Unduh arsip ZIP untuk peramban Anda dari [panduan ekstensi](extension.id.md#unduh-arsip) (Chrome/Edge/Brave/Opera/Vivaldi/Yandex, atau Firefox 109+) lalu ekstrak ke folder yang tidak akan dihapus.
2. **Chrome, Edge, Brave, Opera:** buka `chrome://extensions` (atau `edge://extensions`, `brave://extensions`, `opera://extensions`), aktifkan **Developer mode**, klik **Load unpacked**, lalu pilih folder yang berisi `manifest.json`.
3. **Firefox:** buka `about:debugging#/runtime/this-firefox`, klik **Load Temporary Add-on**, lalu pilih `manifest.json` (Firefox menghapus pengaya sementara saat ditutup, jadi muat ulang setelah peramban dibuka kembali).
4. Klik ikon ekstensi, pilih **Gratis terverifikasi** (atau **Proxy Anda** / **Gerbang**), pilih **Negara**, lalu tekan **Hubungkan**.
5. Baca peringatan proxy gratis sekali, tunggu sampai lencana menampilkan **ON**, lalu tekan **Putuskan** saat selesai.

Proxy gratis milik orang asing dan hanya membawa `https://` serta `wss://` (`http://` biasa diblokir di situs pilihan). Jangan pernah memasukkan kata sandi atau membuka bank melaluinya ([Seberapa amankah ini?](is-it-safe.id.md)). Anda juga dapat memilih **Hanya situs ini**, **Hanya tab ini** (Firefox), **Hanya situs dalam daftar**, **Lewati proxy**, dan **Batasi WebRTC saat terhubung** ([panduan lengkap](extension.id.md)).

## Apakah ekstensi peramban melindungi program lain di komputer saya?

Tidak. Ekstensi peramban hanyalah proxy untuk satu peramban itu saja, bukan VPN untuk seluruh perangkat. Peramban lain dan aplikasi komputer terhubung langsung. Untuk seluruh komputer, pasang aplikasi desktop ([panduan Hubungkan](connect.id.md), [Seluruh komputer](whole-computer.id.md)).

## Mengapa belum ada di Chrome Web Store atau Firefox Add-ons?

Ekstensi ini belum diterbitkan di toko peramban, jadi Anda memuatnya secara manual dari arsip ZIP resmi. Pembaruan tidak masuk otomatis: unduh arsip baru, ganti file di folder yang sama, lalu muat ulang kartu ekstensi.

## Bagaimana dengan Safari di Mac?

Kedua arsip tidak berfungsi di Safari karena Safari memerlukan ekstensi asli terpisah dan tanda tangan Apple. Pasang aplikasi desktop Mac sebagai gantinya; Safari memakai proxy sistemnya secara otomatis ([panduan Safari di Mac](safari-mac.id.md)).

## Jika tidak berhasil

- **Developer mode tidak dapat diaktifkan.** Kebijakan kantor atau sekolah memblokir ekstensi manual di peramban ini.
- **Tidak ada proxy yang berfungsi setelah 12 percobaan.** Pilih negara lain, klik **Perbarui daftar**, atau coba lagi nanti.
- **Bank atau situs lokal gagal terbuka.** Tambahkan domainnya ke **Lewati proxy**, lalu klik **Simpan**.
- **GitHub dan cerminnya diblokir.** Gunakan mode **Proxy Anda** atau **Gerbang** lokal sebagai gantinya.

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
