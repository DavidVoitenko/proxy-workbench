---
layout: guide
lang: id
title: "Catatan untuk jurnalis"
description: "Apa yang dilindungi VPN, apa yang tidak disembunyikan, dan kapan Anda sebaiknya memakai Tor Browser."
entrance: open
order: 4.3
---

# Catatan untuk jurnalis

[English](for-journalists.md)

Anda bekerja dengan sumber sensitif atau situs yang diblokir dan perlu tahu apa yang dilindungi VPN, apa yang terlihat, dan kapan Anda memerlukan Tor.

1. Pahami batas setiap VPN. VPN memindahkan kepercayaan dari penyedia internet ke pemilik server. Jangan pernah memakai server gratis orang asing untuk sumber, draf, akun, atau kata sandi ([Apakah ini aman?](is-it-safe.id.md)). Penyedia internet Anda tetap dapat mendeteksi VPN, dan situs tempat Anda masuk tetap mengetahui akun Anda.
2. Gunakan server sendiri atau dua lompatan untuk kerja harian. Utamakan [server sendiri](own-server.id.md). Jika tidak boleh ada satu server yang melihat alamat sekaligus situs Anda, pilih perlindungan **Double** (Ganda) atau **Sealed** (Tertutup) (**Internet → All ways and settings → Protection: usual, sealed, double or Tor** di komputer; **Lainnya → Perlindungan** di Android; lihat [Perlindungan ganda](../vpn/double-protection.md)) dan aktifkan **Entire computer** (Seluruh komputer) dengan kill switch ([Pilih apa yang lewat VPN](whole-computer.id.md)).
3. Gunakan Tor Browser untuk melindungi identitas atau sumber. Peramban biasa membocorkan cookie dan sidik jari bahkan melalui VPN atau rute **Lewat Tor** di aplikasi. Unduh [Tor Browser](https://www.torproject.org/download/) resmi dan baca [Panduan Tor Browser](https://tb-manual.torproject.org/). Proxy Workbench juga dapat memakai **Lewat Tor** dengan jembatan saat cara lebih cepat gagal ([Tor dan WARP](../vpn/tor-and-warp.md)), meski jaringan mungkin tetap menyadari penggunaan Tor.
4. Kurangi tampilan di ponsel jika ikon VPN berisiko. Di Android, buka **Lainnya → Aplikasi yang tidak mencolok** untuk ikon dan nama netral (Kalkulator, Catatan, Cuaca, atau Jam), kunci aplikasi, atau **Hapus semua**. Android tetap menampilkan nama asli di setelan sistem dan ikon VPN di bilah status saat terhubung.
5. Bagikan aplikasi secara luring saat unduhan diblokir. Ikuti langkah Wi-Fi lokal atau file `.pwopen` terenkripsi di flashdisk USB ([Kirim aplikasi tanpa internet](without-internet.id.md)).

## Jika terjadi sesuatu yang tidak beres

Hentikan pengiriman data sensitif. Hindari menulis detail sensitif secara publik di GitHub, karena kiriman dan bintang terlihat di samping nama akun Anda. Jika Anda memasukkan kredensial di server orang asing atau melihat [peringatan sertifikat](certificate-error.id.md), ikuti langkah pemulihan di [Apakah ini aman?](is-it-safe.id.md).

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
