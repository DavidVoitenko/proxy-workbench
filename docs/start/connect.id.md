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

**Tombol yang Anda perlukan: Hubungkan**

## Yang perlu dilakukan

1. Buka Proxy Workbench, lalu pilih **Internet** di sebelah kiri. Belum punya aplikasinya? [Unduh](https://proxyworkbench.com/download.id.html) dan [buka dengan aman](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Tekan **Hubungkan**. Pertama kali, aplikasi menanyakan soal server gratis. Orang asing menjalankannya dan melihat situs yang Anda buka: cocok untuk situs dan video, bukan untuk kata sandi dan bank. Tekan **Mengerti, hubungkan**, atau **Hanya tanpa server orang lain** untuk tidak memakainya.
3. Tunggu, biasanya kurang dari satu menit.
4. Saat melihat **Anda sudah terhubung** atau **Aktif, tanpa server**, buka situs yang sebelumnya tidak terbuka.
5. Selesai? Tekan **Putuskan**.

![Aplikasi terhubung: tombol bulat besar, negara, dan kecepatan](../assets/screenshots/open/connected.webp)

> **Yang perlu diketahui.** Saat aplikasi terhubung melalui proxy gratis atau cara tanpa server, penyedia internet Anda tetap melihat situs yang Anda buka.

## Jika tidak berhasil

[Tiga pertanyaan, satu langkah](it-does-not-work.id.md#tree)

- **“Belum berhasil”.** Internet berfungsi, tetapi jaringan ini menutup semua yang ditemukan aplikasi. Tekan **Coba lagi**.
- **Tidak membantu.** Biarkan aplikasi terbuka dan sambungkan ke Wi-Fi lain atau hotspot ponsel. Selama satu setengah jam, aplikasi mendeteksi jaringan baru dan mencari ulang otomatis. Tidak terjadi apa-apa? Tekan **Coba lagi**.
- **“Jaringan ini meminta masuk atau pembayaran terlebih dahulu”** Buka situs apa saja di peramban dan lakukan itu. Pencarian berlanjut sendiri.
- **Tidak ada yang membantu.** Coba lagi nanti atau di jaringan lain: server gratis datang dan pergi. Jika Anda sudah membeli proxy, [hubungkan melaluinya](own-proxy.id.md).
- **Satu situs tetap tidak terbuka.** Tekan **Semua cara dan setelan**, lalu **Cari tahu alasan situs tidak terbuka**, kemudian [ketik alamatnya](site-does-not-open.id.md).
- **Satu program tidak melewati VPN.** Aktifkan [**Seluruh komputer**](whole-computer.id.md).
- **Bank menolak berjalan.** Tekan **Putuskan** selama menggunakannya, atau [biarkan bank berjalan di luar VPN](whole-computer.id.md#hanya-beberapa-situs).
- **Internet hilang setelah aplikasi berhenti mendadak.** Jalankan ulang aplikasi. [Info selengkapnya](it-does-not-work.id.md#koneksi-internet-benar-benar-terputus)

## Hal lain yang dapat dilakukan di sini

- **Pilih negara.** Tekan **Negara**. Di awal, pilihannya **Tercepat**. Saat terhubung, tekan kartu dengan nama negara.
- **Tidak perlu melakukan apa pun saat server mati.** Aplikasi otomatis berpindah ke server berikutnya. Jika tidak ada server atau proxy milik Anda yang merespons, aplikasi bertanya dulu sebelum memakai server orang asing. Sebelum Anda menjawab, tidak ada situs yang terbuka.
- **Tutup halaman.** Koneksi tetap aktif. Untuk memutuskan, buka Proxy Workbench lagi. Di Mac, menu di dekat jam juga bisa melakukannya.
- **Mulai ulang komputer.** Centang **Hubungkan saat komputer menyala** di **Semua cara dan setelan → Pilih situs yang melewati koneksi**, maka aplikasi akan berjalan dan terhubung lagi. Jika **Seluruh komputer** aktif, tekan **Hubungkan** sendiri: sistem meminta izin setiap kali.
- **Tentukan situs yang harus terbuka.** Tekan **Semua cara dan setelan**, lalu **Atur situs yang harus terbuka** dan **Situs mana yang harus terbuka?**. Ketik hingga delapan situs, lalu tekan **Simpan**. Aplikasi hanya terhubung melalui cara yang membuka semuanya.
- **Selalu sembunyikan alamat Anda.** <a id="always-hide"></a>Beberapa cara membuka situs tanpa server, sehingga situs melihat alamat asli Anda. Tekan **Semua cara dan setelan**, lalu **Pilih situs yang melewati koneksi**, centang **Selalu sembunyikan alamat saya**, lalu tekan **Simpan**. Aplikasi akan melewati cara tersebut. Panggilan di peramban dan sebagian program masih bisa keluar di luar VPN: aktifkan juga [**Seluruh komputer**](whole-computer.id.md).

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

- **Tor.** Tekan **Semua cara dan setelan**, lalu **Untuk pengguna berpengalaman** dan **Tor**. Tekan **Unduh Tor** jika ditawarkan, lalu **Aktifkan**, kembali ke halaman pertama, dan tekan **Hubungkan**. Tor lambat, dan penyedia internet mungkin melihat Anda memakainya, tetapi tidak melihat situs yang Anda buka.
- **Cloudflare WARP.** Cara gratis lain melalui perusahaan Cloudflare. Tekan **Semua cara dan setelan**, lalu **Untuk pengguna berpengalaman** dan **Cloudflare WARP**. Centang **Saya menerima ketentuan Cloudflare**, lalu tekan **Ambil kunci**. Kemudian tekan **Hubungkan** lagi.
- **Lainnya.** [Hubungkan server sendiri](i-have-a-key.id.md) atau [bagikan internet Anda](help-relatives.id.md).

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
