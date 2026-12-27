---
layout: guide
lang: id
title: "Buka situs yang diblokir dengan satu tombol"
description: "Tekan Connect. Aplikasi mencari cara yang berfungsi, gratis dan tanpa akun."
entrance: open
order: 1
---

# Buka situs yang diblokir dengan satu tombol

[English](connect.md)

Ini adalah VPN gratis untuk komputer Anda. Anda menekan satu tombol, lalu aplikasi mencari cara yang berfungsi. Anda tidak perlu akun atau pengaturan.

**Tombol yang Anda perlukan: Connect (Hubungkan)**

## Yang perlu dilakukan

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis dalam bahasa Inggris dengan artinya dalam tanda kurung.

1. Buka Proxy Workbench, lalu pilih **Internet** di sebelah kiri. Belum punya aplikasinya? [Unduh](https://proxyworkbench.com/download.id.html) dan [buka dengan aman](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Tekan **Connect** (Hubungkan). Pertama kali, aplikasi menanyakan soal server gratis. Orang asing menjalankannya dan melihat situs yang Anda buka: cocok untuk situs dan video, bukan untuk kata sandi dan bank. Tekan **Got it, connect** (Mengerti, hubungkan), atau **Only without other people’s servers** (Hanya tanpa server milik orang lain) untuk tidak memakainya.
3. Tunggu, biasanya kurang dari satu menit.
4. Saat melihat **You are connected** (Terhubung) atau **On, without a server** (Aktif, tanpa server), buka situs yang sebelumnya tidak terbuka.
5. Selesai? Tekan **Disconnect** (Putuskan).

![Aplikasi terhubung: tombol bulat besar, negara, dan kecepatan](../assets/screenshots/open/connected.webp)

> **Yang perlu diketahui.** Saat aplikasi terhubung melalui proxy gratis atau cara tanpa server, penyedia internet Anda tetap melihat situs yang Anda buka.

## Jika tidak berhasil

- **“Not yet” (Belum berhasil).** Internet berfungsi, tetapi jaringan ini menutup semua yang ditemukan aplikasi. Tekan **Try again** (Coba lagi).
- **Tidak membantu.** Biarkan aplikasi terbuka dan sambungkan ke Wi-Fi lain atau hotspot ponsel. Selama satu setengah jam, aplikasi mendeteksi jaringan baru dan mencari ulang otomatis. Tidak terjadi apa-apa? Tekan **Try again** (Coba lagi).
- **“This network wants a sign-in or a payment first.” (Jaringan ini meminta masuk atau pembayaran lebih dulu.)** Buka situs apa saja di peramban dan lakukan itu. Pencarian berlanjut sendiri.
- **Tidak ada yang membantu.** Coba lagi nanti atau di jaringan lain: server gratis datang dan pergi. Jika Anda sudah membeli proxy, [hubungkan melaluinya](own-proxy.id.md).
- **Satu situs tetap tidak terbuka.** Tekan **All ways and settings** (Semua cara dan setelan), lalu **Find out why a site does not open** (Cari tahu alasan situs tidak terbuka), kemudian [ketik alamatnya](site-does-not-open.id.md).
- **Satu program tidak melewati VPN.** Aktifkan [**Entire computer** (Seluruh komputer)](whole-computer.id.md).
- **Bank menolak berjalan.** Tekan **Disconnect** (Putuskan) selama menggunakannya, atau [biarkan bank berjalan di luar VPN](whole-computer.id.md#hanya-beberapa-situs).
- **Internet hilang setelah aplikasi berhenti mendadak.** Jalankan ulang aplikasi. [Info selengkapnya](it-does-not-work.id.md#koneksi-internet-benar-benar-terputus)

## Hal lain yang dapat dilakukan di sini

- **Pilih negara.** Tekan **Country** (Negara). Di awal, pilihannya **The fastest one** (Tercepat). Saat terhubung, tekan kartu dengan nama negara.
- **Tidak perlu melakukan apa pun saat server mati.** Aplikasi otomatis berpindah ke server berikutnya. Jika tidak ada server atau proxy milik Anda yang merespons, aplikasi bertanya dulu sebelum memakai server orang asing. Sebelum Anda menjawab, tidak ada situs yang terbuka.
- **Tutup halaman.** Koneksi tetap aktif. Untuk memutuskan, buka Proxy Workbench lagi. Di Mac, menu di dekat jam juga bisa melakukannya.
- **Mulai ulang komputer.** Centang **Connect when the computer starts** (Hubungkan saat komputer menyala) di **All ways and settings → Choose which sites go through the connection** (Semua cara dan setelan → Pilih situs yang melewati koneksi), maka aplikasi akan berjalan dan terhubung lagi. Jika **Entire computer** (Seluruh komputer) aktif, tekan **Connect** (Hubungkan) sendiri: sistem meminta izin setiap kali.
- **Tentukan situs yang harus terbuka.** Tekan **All ways and settings** (Semua cara dan setelan), lalu **Set which sites must open** (Atur situs yang harus terbuka) dan **Which sites must open?** (Situs mana yang harus terbuka?). Ketik hingga delapan situs, lalu tekan **Save** (Simpan). Aplikasi hanya terhubung melalui cara yang membuka semuanya.
- **Selalu sembunyikan alamat Anda.** <a id="always-hide"></a>Beberapa cara membuka situs tanpa server, sehingga situs melihat alamat asli Anda. Tekan **All ways and settings** (Semua cara dan setelan), lalu **Choose which sites go through the connection** (Pilih situs yang melewati koneksi), centang **Always hide my address** (Selalu sembunyikan alamat saya), lalu tekan **Save** (Simpan). Aplikasi akan melewati cara tersebut. Panggilan di peramban dan sebagian program masih bisa keluar di luar VPN: aktifkan juga [**Entire computer** (Seluruh komputer)](whole-computer.id.md).

<a id="one-command"></a>

## Pasang dengan satu perintah

Tutup Proxy Workbench dulu. Untuk membaca skrip sebelum menjalankannya, jalankan hanya bagian sebelum `|`.

**macOS dan Linux**

```sh
curl -fsSL https://proxyworkbench.com/install.sh | sh
```

**Windows PowerShell 5.1 atau lebih baru**

```powershell
irm https://proxyworkbench.com/install.ps1 | iex
```

Skrip memilih rilis terbaru untuk komputer Anda dan memeriksa SHA-256 terhadap GitHub. Ini tidak memverifikasi penerbit. Di Mac, lihat di `~/Applications` dan [baca peringatan saat peluncuran pertama](../program/download-warnings.md). Di Linux akan ada entri menu dan `~/.local/bin/proxy-workbench`. Di Windows, pemasang dijalankan untuk akun Anda.

- **Pratinjau** dengan mengganti `| sh` menjadi `| PW_DRY_RUN=1 sh`. Di PowerShell, jalankan `$env:PW_DRY_RUN='1'` terlebih dahulu.
- **Pilih versi** dengan cara yang sama memakai `PW_VERSION` alih-alih `PW_DRY_RUN` dan nomor seperti `4.2.0` alih-alih `1`.
- **Hapus aplikasi dan simpan data Anda** dengan mengganti `| sh` menjadi `| sh -s -- --uninstall`. Di jendela PowerShell baru, jalankan `$env:PW_UNINSTALL='1'` lalu perintah Windows di atas. Tutup jendela itu untuk menghapus pengaturan. Aplikasi lebih dulu mengembalikan setelan sistem. Jika gagal, aplikasi tetap terpasang dan skrip menjelaskan [yang harus dilakukan](remove-the-app.id.md).

Di Linux dan macOS, skrip menjalankan aplikasi baru sekali sebelum melaporkan berhasil. Jika sistem tidak dapat menjalankannya, skrip menyebut alasannya dan solusinya. Perintah tetap berfungsi setelah aplikasi [memperbarui dirinya sendiri](../program/auto-update.md). File yang bukan dari skrip ini maupun dari rilis kami akan dibiarkan di tempatnya.

## Untuk pengguna berpengalaman

- **Tor.** Tekan **All ways and settings** (Semua cara dan setelan), lalu **For experienced people** (Untuk pengguna berpengalaman) dan **Tor**. Tekan **Download Tor** (Unduh Tor) jika ditawarkan, lalu **Turn on** (Aktifkan), kembali ke halaman pertama, dan tekan **Connect** (Hubungkan). Tor lambat, dan penyedia internet mungkin melihat Anda memakainya, tetapi tidak melihat situs yang Anda buka.
- **Cloudflare WARP.** Cara gratis lain melalui perusahaan Cloudflare. Tekan **All ways and settings** (Semua cara dan setelan), lalu **For experienced people** (Untuk pengguna berpengalaman) dan **Cloudflare WARP**. Centang **I accept the Cloudflare terms** (Saya menerima syarat Cloudflare), lalu tekan **Get a key** (Ambil kunci). Kemudian tekan **Connect** (Hubungkan) lagi.
- **Lainnya.** [Hubungkan server sendiri](i-have-a-key.id.md) atau [bagikan internet Anda](help-relatives.id.md).

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
