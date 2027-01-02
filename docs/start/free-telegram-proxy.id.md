---
layout: guide
lang: id
title: "Proxy gratis yang berfungsi untuk Telegram"
description: "Buka proxy SOCKS5 atau MTProto yang sudah diperiksa di Telegram, gunakan jembatan lokal di komputer, atau hubungkan VPN."
entrance: open
order: 7.5
---

# Proxy gratis yang berfungsi untuk Telegram

[English](free-telegram-proxy.md)

## Buka proxy di Telegram

1. Kunjungi [Proxy gratis untuk Telegram](https://proxyworkbench.com/telegram-proxy.id.html) dan lihat waktu pemeriksaan daftar.
2. Tekan **Buka di Telegram**, lalu tekan **Hubungkan Proxy** di aplikasi untuk mengonfirmasi. Jika aplikasi tidak terbuka, coba **Buka lewat t.me**.
3. Untuk cadangan, gunakan **Tambahkan satu per satu**. Setiap ketukan membuka satu dari tiga proxy tercepat yang tersedia. Konfirmasi di Telegram dan kembali ke halaman untuk berikutnya. Hanya satu proxy aktif setiap saat.

Pemilik proxy bisa melihat IP dan waktu Anda terhubung. Telegram mengenkripsi pesan sehingga pemilik tidak dapat membacanya. Jangan pernah bagikan kode masuk.

Jika proxy MTProto ini memiliki saluran promosi, Anda akan melihatnya di daftar obrolan. Kami tidak bisa memeriksanya sebelum Anda masuk. Anda dapat mengganti atau mematikan proxy.

## Jika pesan berhenti masuk

Pilih cadangan tersimpan di pengaturan proxy Telegram. Atau kembali ke halaman, tekan **Berikutnya**, buka alamat baru dan konfirmasi lagi. Jika tidak ada yang merespons, muat ulang halaman untuk mencari daftar baru atau coba jembatan lokal di bawah.

## Mematikan atau menghapus proxy

Di ponsel buka **Pengaturan → Data dan Penyimpanan → Pengaturan Proxy**. Di Telegram Desktop buka **Pengaturan → Lanjutan → Jenis Koneksi**.

Matikan **Gunakan Proxy** atau pilih **Nonaktifkan proxy**. Untuk menghapus alamat tersimpan buka menunya, pilih **Hapus**. Pengaturan aplikasi lain tetap sama.

## Cara daftar diperiksa

Program pemeriksa di GitHub mengirim permintaan awal Telegram melalui tiap proxy SOCKS5 atau MTProto dua kali dengan selang minimal 10 detik. Halaman menampilkan hingga 20 alamat. Untuk setiap alamat, yang ditampilkan adalah waktu respons yang lebih lambat dari dua pengujian. Hasil di jaringan Anda mungkin berbeda. Pemeriksaan berhenti sebelum Anda masuk dan tidak menguji panggilan atau memverifikasi identitas server.

Daftar publik berasal dari [monosans/proxy-list](https://github.com/monosans/proxy-list) ([MIT](https://github.com/monosans/proxy-list/blob/main/LICENSE)) dan [0xRadikal/Free-Telegram-Proxy](https://github.com/0xRadikal/Free-Telegram-Proxy) ([MIT](https://github.com/0xRadikal/Free-Telegram-Proxy/blob/main/LICENSE)).

## Jembatan lokal di komputer tanpa server pihak lain

Cara ini paling cocok untuk berkirim pesan di komputer tanpa meneruskan lalu lintas melalui server orang yang tidak Anda kenal.

1. Buka Proxy Workbench dan pilih **Internet**.
2. Buka **Semua cara dan setelan → Cara gratis: tanpa server, Telegram → Telegram**.
3. Tekan **Aktifkan untuk Telegram**, lalu **Buka di Telegram**.
4. Di Telegram tekan **Hubungkan Proxy** (`127.0.0.1`). Biarkan Proxy Workbench tetap berjalan selama mengobrol.

Langkah lengkap dan cara mematikannya ada di [Pulihkan Telegram](telegram.id.md).

## Cara lain menemukan proxy SOCKS5

Daftar ini berdasarkan pemeriksaan web. Proxy harus dicoba lagi di Telegram.

- **Dari halaman terkini:** buka [servers.html](https://proxyworkbench.com/servers.id.html#links-proxies) dan salin `proxies/socks5.txt`. Pemeriksaan GitHub memperbarui daftar setiap 3 jam. Gunakan tautan **cermin** jika GitHub tidak terbuka. Tempel alamat di pengaturan proxy Telegram.
- **Di aplikasi komputer:** pilih **Periksa → Setelan lainnya**, pilih **Halaman web Telegram** di **Apa yang Anda perlukan?** lalu tekan **Cari**. Tekan **Salin** untuk mendapatkan daftar alamat aktif, atau aktifkan **Gateway** (`127.0.0.1:8899`) lalu tekan **Buka di Telegram Desktop**. Lihat [Cari proxy gratis](find-free-proxies.id.md) dan [Satu alamat untuk program saya](one-address.id.md).
- **Di Android:** dalam **Workbench VPN**, buka **Lainnya → Proxy gratis → Cari proxy**, filter **SOCKS5**, salin alamat dan tempel di pengaturan proxy Telegram.

## Tentang keterbatasan proxy gratis untuk Telegram

- **Panggilan suara dan video:** **Halaman web Telegram** hanya menguji halaman web publik, bukan panggilan. Sebagian besar proxy SOCKS5 gratis dan gateway lokal tidak meneruskan UDP. Untuk panggilan, hubungkan dengan satu tombol dan aktifkan [**Seluruh komputer**](whole-computer.id.md) atau gunakan **Workbench VPN** di Android dengan server yang meneruskan UDP.
- **Masa aktif singkat:** proxy gratis cepat berhenti bekerja. Periksa ulang sebelum dipakai.
- **Keamanan:** orang tak dikenal menjalankan proxy gratis. Proxy Workbench tidak pernah meminta kode masuk atau kata sandi Telegram ([FAQ Telegram](https://telegram.org/faq)). Telegram mengenkripsi pesan seperti biasa.
- **Proxy sendiri:** jika punya daftar SOCKS5 atau MTProto sendiri, lihat [Pindahkan setelan SOCKS5 dan MTProto pribadi](../gateway/telegram-profile.md).

Ada yang tidak berfungsi? Tanyakan kepada AI atau hubungi tim proyek lewat [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
