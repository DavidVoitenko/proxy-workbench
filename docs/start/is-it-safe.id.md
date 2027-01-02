---
layout: guide
lang: id
title: "Seberapa aman?"
description: "Siapa yang melihat situs yang Anda buka, apa yang aman lewat server orang lain dan apa yang tidak, serta apa yang harus dilakukan jika sudah terlanjur memasukkan kata sandi."
entrance: open
order: 4
---

# Seberapa aman?

[English](is-it-safe.md)

Server milik orang lain aman untuk membuka situs dan menonton video. Jangan menggunakannya untuk kata sandi, bank, pekerjaan, atau dokumen.

Server dan proxy gratis dijalankan oleh orang yang tidak Anda kenal. Kami tidak mengenal mereka dan tidak dapat menjamin mereka. Aplikasi mengambil alamat mereka dari daftar terbuka di internet. Tidak ada yang tahu mengapa seseorang membuka server untuk semua orang: bahkan sebuah proxy bisa terbuka secara tidak sengaja.

## Siapa melihat apa

<!-- who-sees -->

| Cara | Siapa yang melihat situs yang Anda buka | Cocok untuk | Tidak untuk |
| --- | --- | --- | --- |
| **Server gratis** | Pemiliknya, orang asing. Pemiliknya juga melihat alamat Anda. | Situs dan video tanpa masuk akun | Kata sandi, bank, pekerjaan, dokumen, torrent |
| **Proxy gratis** | Pemiliknya, orang asing, yang juga melihat alamat Anda. Penyedia internet Anda juga: koneksi ke proxy biasanya tidak terenkripsi. | Halaman publik, dan melihat tampilan situs dari negara lain | Kata sandi, bank, pekerjaan, dokumen, torrent |
| **Proxy atau VPN berbayar** | Penjualnya, yang juga melihat alamat Anda dan biasanya tahu siapa yang membayar. Dengan proxy tanpa enkripsi, penyedia internet Anda juga melihatnya. | Apa pun yang Anda percayakan kepada penjual | Bank dan dokumen, kecuali Anda yakin dengan penjualnya |
| [**Server sendiri**](own-server.id.md) | Perusahaan hosting melihat ke mana lalu lintas server pergi dan biasanya tahu siapa yang membayar. Tidak ada orang asing. | Akun, surel, dan keperluan sehari-hari. Bank mungkin menolak alamat server. | Membagikannya kepada orang asing: apa pun yang mereka lakukan akan terlihat seolah Anda yang melakukannya |
| **Tanpa server** | Penyedia internet Anda, seperti biasa. | Semua aktivitas di internet biasa, termasuk bank | Menyembunyikan alamat: situs tetap melihatnya |

Kunci yang dibagikan seseorang untuk umum di obrolan atau kanal juga termasuk server gratis: orang asing yang menjalankannya. Aplikasi tidak dapat membedakan kunci seperti itu dari kunci Anda sendiri dan menganggapnya milik Anda.

Kunci WARP gratis berbeda: di sana perusahaan Cloudflare berada di posisi pemilik dan juga melihat alamat Anda.

Mengapa tidak boleh torrent: semua orang yang berbagi file yang sama dapat melihat alamat server, lalu pemilik server menerima keluhannya. Program torrent juga dapat berjalan di luar koneksi ini dan menampilkan alamat asli Anda.

## Yang melindungi Anda

- **Enkripsi situs: `https://`.** Dengan enkripsi ini, pemilik server melihat nama situsnya, tetapi tidak melihat apa yang Anda baca dan ketik. Halaman yang ditandai “Tidak aman” oleh peramban dapat dibaca dan diubah. Jika peramban memberi peringatan tentang sertifikat, tutup halaman itu.
- **Pemeriksaan sertifikat.** Sebelum terhubung, aplikasi membuka situs sungguhan melalui server dan memeriksa sertifikatnya. Server yang mengganti sertifikat tidak digunakan.
- **Halaman tanpa enkripsi.** Aplikasi tidak membiarkan halaman `http://` biasa lewat server dan proxy gratis yang ditemukannya: pemiliknya dapat membaca dan mengubahnya. Di ponsel, Anda dapat mengizinkannya sampai koneksi diputus: **Lainnya → Untuk pengguna berpengalaman → Yang dilindungi saat ini**. Melalui kunci yang Anda tambahkan sendiri, halaman tersebut tetap terbuka.
- **Dua server.** Koneksi dapat melewati dua server secara berurutan. Server pertama melihat alamat Anda tetapi tidak melihat situsnya; server kedua melihat situsnya tetapi tidak melihat alamat Anda. Cara ini lebih lambat. Ini tidak membantu jika keduanya milik satu orang atau jika server kedua adalah proxy tanpa enkripsi. Tersedia juga **Tertutup**: di komputer di bawah **All ways and settings** (Semua cara dan setelan) **→ Protection: usual, sealed, double or Tor** (Perlindungan: biasa, tertutup, atau ganda), di Android di bawah **Lainnya → Perlindungan**. Ini memakai server dengan Cloudflare WARP di belakangnya, sehingga pemilik server tidak melihat situs Anda dan Cloudflare tidak melihat alamat Anda. [Info selengkapnya](../vpn/double-protection.md)

## Yang tidak dapat dilakukan aplikasi

- Mengetahui siapa yang menjalankan server gratis dan apa yang mereka catat. Pemeriksaan hanya menunjukkan server berfungsi, bukan bahwa server itu dapat dipercaya.
- Memeriksa setiap situs. Server dapat memalsukan situs yang tidak diperiksa, dan saat itu hanya peramban yang memperingatkan Anda.
- Mengawasi proxy yang Anda salin ke program lain. Pemeriksaan ini tidak berjalan di sana.
- Menyembunyikan Anda dari situs tempat Anda sudah masuk akun.
- Melindungi Anda dari virus di dalam file atau dari situs palsu.
- Menyembunyikan dari penyedia internet bahwa Anda memakai VPN.

## Jika Anda sudah terlanjur memasukkan sesuatu melalui server orang lain

1. Putuskan koneksi. Lakukan sisanya lewat internet biasa. Jika situs tidak terbuka di sana, gunakan server sendiri atau VPN yang Anda percaya.
2. Ubah kata sandi di situs itu, dan di mana pun Anda memakai kata sandi yang sama.
3. Aktifkan masuk dua langkah: kata sandi dan kode.
4. Di pengaturan akun, keluarkan semua perangkat lain.
5. Yang dimasukkan data kartu? Hubungi bank lewat nomor yang tercetak di kartu.

Jika alamat situsnya benar, dan peramban tidak menandainya “Tidak aman” maupun memberi peringatan, kemungkinan besar tidak ada yang melihat kata sandi itu. Meski begitu, tetap sebaiknya diubah.

## Tanggung jawab Anda

- **Hukum.** Hukum tentang VPN dan proxy berbeda di setiap negara. Cari tahu aturan di negara Anda: Anda bertanggung jawab atas cara penggunaan aplikasi ([Apakah VPN legal di tempat Anda tinggal?](is-vpn-legal.id.md)).
- **Di tempat kerja.** Penggunaan komersial dan internal diizinkan berdasarkan lisensi kami; tanyakan dulu kepada administrator TI Anda ([Bolehkah dipakai di tempat kerja?](use-at-work.id.md)).
- **Tanpa akun atau iklan.** Aplikasi tidak memerlukan pendaftaran, iklan, atau dokumen ([VPN tanpa pendaftaran, iklan, atau identitas](no-account-no-ads.id.md)).
- **Server milik orang lain.** Jangan lakukan serangan, spam, pembobolan, atau unduhan besar melalui server tersebut. Orang lain juga menggunakannya.
- **Tanpa garansi.** Aplikasi ini gratis dan diberikan tanpa garansi, sebagaimana tertulis dalam lisensinya: [untuk komputer](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE) dan [untuk Android](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE). Halaman ini bukan nasihat hukum. [Ketentuan penggunaan](../terms.md)

## Tempat menemukan ini di aplikasi

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis dalam bahasa Inggris dengan artinya dalam tanda kurung.

- **Di komputer:** **Internet → All ways and settings** (Semua cara dan setelan) **→ How safe is it?** (Seberapa aman?) Tautan yang sama juga ada di pertanyaan sebelum memakai server gratis dan di bawah daftar proxy.
- **Di ponsel Android:** **Lainnya → Bantuan → Seberapa aman?**

## Jika memiliki VPN di ponsel berisiko bagi Anda

Di Android, buka **Lainnya → Aplikasi yang tidak mencolok**:

- **Ikon dan nama lain.** Pilih Kalkulator, Catatan, Cuaca, atau Jam untuk layar utama dan Android TV. Notifikasi menjadi netral dan tersembunyi di layar kunci. Tombol Setelan Cepat dan widget layar utama juga tetap netral, atau dapat Anda hapus. Android tetap menampilkan nama asli di Setelan Android, ikon VPN di bilah status saat terhubung, serta notifikasi wajib dari sistem.
- **Kunci aplikasi.** Minta sidik jari, wajah, PIN, atau pola ponsel saat membuka aplikasi, baik langsung maupun setelah 1 atau 5 menit di latar belakang. Halaman aplikasi tidak pernah muncul di daftar aplikasi terbaru. Koneksi, tombol Setelan Cepat, dan tombol notifikasi tetap berfungsi sehingga Anda selalu dapat mematikan koneksi.
- **Hapus semua.** Setelah satu konfirmasi, semua koneksi, setelan, daftar, dan laporan tersimpan akan dihapus dari ponsel, lalu aplikasi ditutup seperti setelah dipasang.

Tidak yakin apa yang Anda perlukan? [Proxy, VPN, Tor, atau DNS](vpn-proxy-tor-dns.id.md). Ingin menyingkirkan VPN? [Matikan atau hapus](turn-off-vpn.id.md), lalu [batalkan pembayarannya](cancel-vpn-subscription.id.md).

Lebih memilih tanpa orang asing sama sekali? Gunakan [proxy atau VPN dari seseorang yang Anda percaya](i-have-a-key.id.md), atau siapkan [server Anda sendiri](own-server.id.md). Alamat apa saja yang diakses langsung oleh aplikasi dijelaskan di [Privasi](../privacy.md).

Ada yang tidak berfungsi? Tanyakan kepada AI atau hubungi proyek melalui [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
