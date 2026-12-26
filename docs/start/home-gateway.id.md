---
layout: guide
lang: id
title: "VPN untuk seluruh rumah: konsol, TV, iPhone"
description: "Hubungkan PlayStation, Xbox, Switch, Apple TV, TV, atau ponsel melalui satu kontainer Docker Linux dengan mengubah Gateway dan DNS saja."
entrance: open
order: 34
---

# VPN untuk seluruh rumah: konsol, TV, iPhone

[English](home-gateway.md)

## Apakah ini cocok untuk saya?

**Yang Anda perlukan:**

- Komputer Linux yang selalu menyala dan terhubung ke router dengan **kabel Ethernet** (Raspberry Pi dengan OS 64-bit, komputer mini, atau NAS yang menjalankan Docker dengan `macvlan`).
- Kernel Linux **4.11 atau lebih baru**, `/dev/net/tun`, dan `nf_tables` (diperlukan untuk mode tertutup bawaan). Banyak model NAS lama, termasuk banyak model Synology, tidak memiliki `/dev/net/tun` setelah mulai ulang atau menjalankan kernel 4.4 sehingga tidak memenuhi syarat ini. Periksa dulu di komputer Linux:

  ```sh
  uname -r; ls /dev/net/tun /proc/sys/net/ipv4/ip_unprivileged_port_start
  ```

  Versi kernel harus `4.11` atau lebih tinggi dan kedua jalur tersebut harus ada.
- Wi-Fi di komputer Linux tidak berfungsi untuk mode ini (`macvlan` membutuhkan kartu jaringan kabel), dan Docker di Windows serta Mac tidak dapat memberi kontainer alamat sendiri di jaringan rumah Anda.

**Kapan cara lain lebih baik:**

Jika Anda tidak punya komputer Linux berkabel yang selalu menyala, panduan ini tidak cocok untuk Anda. Xbox, Apple TV, dan sebagian besar TV Samsung atau LG tidak memiliki kolom proxy, jadi dengan gateway lalu lintasnya lewat VPN tanpa mengubah router. Tanpa server Linux, ada cara lain:

- [Xbox](xbox.id.md): hotspot seluler Windows, kabel Ethernet dari komputer Windows, atau router.
- [PlayStation](playstation.id.md) dan [Nintendo Switch](nintendo-switch.id.md): proxy dari ponsel Android atau komputer.
- [Android TV dan Google TV](android-tv.id.md): instal Workbench VPN langsung di TV.
- Samsung, LG, dan Apple TV: kabel HDMI, pencerminan seluruh layar, atau router ([TV, konsol, atau router](tv-console-router.id.md)).

Anda menjalankan satu kontainer di komputer Linux itu dan hanya mengubah **IP**, **Gateway**, dan **DNS** di perangkat. Tidak ada yang dipasang di konsol atau TV, dan router dibiarkan seperti semula.

> **Batasan jujur:** server gratis milik orang asing, dan pemiliknya melihat situs yang dibuka di rumah Anda (bank, layanan pembayaran, akun penjual, dan layanan pemerintah [dari daftar kami](../vpn/finance-domain-sources.md) berjalan langsung kecuali Anda mengaktifkan penyembunyian alamat). Server gratis cocok untuk toko aplikasi, video, dan unduhan, **bukan** untuk permainan daring bersama teman: koneksinya lambat untuk bermain daring dan sering tidak meneruskan UDP. Untuk permainan daring atau pemakaian rumah sehari-hari, [server sendiri](i-have-a-key.id.md) lebih baik.

### Jika Anda hanya bisa mengubah DNS

DNS memberi tahu perangkat alamat sebuah situs. Gateway menentukan jalurnya. Sekalipun DNS mengembalikan alamat kontainer, nama situs di awal koneksi (SNI) bisa tersembunyi. Browser dapat meminta beberapa situs lewat satu koneksi ke server bersama. Gateway tidak bisa membaca nama di dalam permintaan terenkripsi. Aplikasi dengan DNS sendiri bisa saja terhubung langsung.

Di sini tidak ada mode khusus DNS saja. Jika Anda sudah mengubah DNS, kembalikan ke nilai sebelumnya. Anda dapat [menggunakan router dengan server sendiri](home-router.id.md). Untuk aplikasi dengan kolom proxy, pengguna, dan kata sandi, lihat [Home Assistant](home-assistant-vpn.id.md).

### Jika Anda memakai Starlink

Anda memerlukan port Ethernet di router atau adaptor yang kompatibel. Hubungkan komputer dengan kabel. TV harus dapat menjangkaunya di jaringan rumah yang sama. Jaringan tamu yang terisolasi bisa mencegah TV membuka halaman pemeriksaan. Gunakan alamat jaringan Anda sendiri seperti ditunjukkan di bawah. Biarkan router dalam mode normal. Tidak perlu mengaktifkan Bypass atau membuka port ke internet.

## Penyiapan

1. Unduh [compose.gateway.yml](../../compose.gateway.yml) ke sebuah folder di komputer Linux berkabel Anda (Raspberry Pi, komputer mini, atau NAS yang kompatibel).
2. Buat file `.env` di sebelahnya berisi kartu jaringan kabel, subnet rumah, alamat router, dan satu alamat kosong untuk kontainer (tulis nilai di dalam tanda kutip tunggal):

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   Perintah `ip route` di komputer ini menampilkan angka-angka tersebut. Pada baris `default via 192.168.1.1 dev eth0`, router berada setelah `via` dan kartu berada setelah `dev`. `PW_NET_CARD` harus berupa antarmuka Ethernet kabel yang terhubung ke router lewat kabel, bukan Wi-Fi. Untuk kontainer, pilih alamat yang tidak dipakai perangkat lain, sebaiknya mendekati akhir subnet.

   Punya kunci atau langganan? Masukkan di `PW_VPN_KEY='...'` lalu hapus `PW_VPN_STRANGERS`.
3. Jalankan kontainer: `docker compose -f compose.gateway.yml up -d`.
4. Tunggu sampai `docker compose -f compose.gateway.yml ps` menampilkan `healthy`.
5. Cetak angka dan langkah tepat untuk setiap perangkat, serta negara dan jeda server yang sedang digunakan:

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

6. Di PlayStation, Xbox, Switch, Apple TV, TV (Android TV, Google TV, Samsung, atau LG), iPhone, Android, atau Windows Anda, buka setelan jaringan, pilih IP dan DNS **Manual** (atau **Statis**), lalu masukkan keempat nilai yang ditampilkan perintah di atas: alamat IP perangkat, subnet mask (atau panjang awalan), gateway (router), dan DNS. Di iPhone, ketuk **Simpan** di **Konfigurasi IP** lebih dulu, lalu buka **Konfigurasi DNS**, hapus entri lama, tambahkan alamat DNS, lalu ketuk **Simpan**.

## Langkah untuk TV

Label menu sedikit berbeda tergantung model dan tahun. Masukkan keempat angka yang dicetak oleh perintah `steps` (IP perangkat, subnet mask atau panjang awalan, gateway, dan DNS). Baik **Gateway** maupun **DNS** diisi dengan alamat kontainer.

- **Android TV / Google TV:** jika TV mengizinkan pemasangan file APK, memasang [Workbench VPN langsung di TV](android-tv.id.md) lebih sederhana dan tidak memerlukan komputer Linux. Untuk memakai gateway rumah saja, buka **Setelan → Jaringan & Internet → jaringan Wi-Fi atau Ethernet Anda → Setelan IP → Statis**. Masukkan IP perangkat, gateway, panjang awalan (misalnya `24`), dan DNS 1.
- **Samsung (Tizen):** buka **Pengaturan → Umum (atau Koneksi) → Jaringan → Status Jaringan → Pengaturan IP**. Ubah **Pengaturan IP** ke **Masukkan secara manual** (dan **Pengaturan DNS** ke **Masukkan secara manual** jika ditampilkan terpisah), lalu isi Alamat IP, Subnet Mask, Gateway, dan Server DNS.
- **LG (webOS):** buka **Pengaturan (ikon roda gigi) → Semua Pengaturan → Umum → Jaringan** (pada webOS lama: **Semua Pengaturan → Jaringan**). Pilih **Koneksi Kabel (Ethernet)** atau **Koneksi Wi-Fi → Pengaturan Wi-Fi Lainnya → Pengaturan Wi-Fi Lanjutan → Edit**. Matikan **Atur Secara Otomatis**, isi Alamat IP, Subnet Mask, Gateway, dan Server DNS, lalu pilih **Sambungkan**.
- **Roku:** gateway tidak dapat digunakan di sini. [Penyiapan jaringan Roku](https://support.roku.com/en-us/article/connect-to-wifi) hanya meminta koneksi kabel atau Wi-Fi, nama jaringan, dan kata sandi, tanpa kolom gateway atau DNS. Gunakan router dengan server sendiri atau [hotspot Windows](tv-samsung-lg.id.md#through-a-windows-computer).

## Apakah konsol saya benar-benar lewat VPN?

**Di perangkat dengan browser** (TV, ponsel, komputer), buka `http://` diikuti alamat kontainer, misalnya `http://192.168.1.250`. Setelah beberapa detik, halaman menampilkan salah satu pesan berikut:

- *Perangkat ini melalui VPN*, beserta negara dan jedanya.
- *Perangkat ini tidak melalui VPN*, dan apa yang harus dimasukkan.
- *Saat ini tidak ada server yang berfungsi*, dan apakah perangkat diblokir atau berjalan langsung.

Halaman ini hanya menampilkan status. Tidak ada yang perlu ditekan, dan hanya terbuka untuk perangkat yang boleh memakai kontainer.

Tanda centang hijau “VPN berfungsi” muncul ketika browser berhasil menjangkau halaman internal gateway baik melalui alamat maupun nama dan gateway terhubung ke VPN. Ini memeriksa penyiapan browser. Ini tidak dapat memverifikasi setiap aplikasi atau IPv6. Untuk membagikan hasilnya, potong tangkapan layar hanya pada kotak bertanda centang dan tiga langkah tersebut. Alamat perangkat tetap berada di luarnya.

**Untuk konsol tanpa browser**, tanyakan kepada kontainer jalur mana yang dipakai setiap perangkat dalam sepuluh menit terakhir:

```sh
docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container devices
```

```text
Now: the VPN works, delay 48 ms.

Devices of the last 10 minutes:

  Device         Through the VPN   Directly    Refused
  192.168.1.50   5 s ago           -           -
  192.168.1.70   -                 1 min ago   -   (always directly)
  192.168.1.99   -                 -           2 min ago
```

Alamat konsol ada di setelan jaringannya. Buka toko aplikasi di konsol lalu periksa lagi: waktu di kolom **Through the VPN** harus baru. **Refused** juga dapat berarti koneksi tanpa enkripsi: pada server gratis, kontainer menghentikannya karena pemilik server bisa membacanya. Daftar ini disimpan di memori kontainer selama sepuluh menit dan tidak mencatat situs.

## Aturan berbeda untuk perangkat berbeda

Semua setelan dimasukkan ke file `.env`. Perangkat dikenali dari alamatnya; beberapa alamat dipisahkan dengan koma. Jadi, beri perangkat tersebut **alamat tetap**: masukkan secara manual di perangkat, atau pesan di router. Setelah ada perubahan, jalankan `docker compose -f compose.gateway.yml up -d`.

### TV tetap terhubung saat VPN terputus

```sh
PW_VPN_DIRECT_WHEN_DOWN='192.168.1.70'
```

Selama server berfungsi, TV lewat VPN seperti perangkat lain. Saat tidak ada yang berfungsi, TV terhubung langsung, sementara semua perangkat lain tetap ditutup. Perubahannya memerlukan waktu hingga sekitar satu menit, dan begitu server kembali aktif, TV lewat VPN lagi. Saat berjalan langsung, situs melihat alamat asli Anda, dan yang diblokir di tempat Anda tidak akan terbuka.

Perangkat yang juga tercantum di `PW_VPN_DEVICES` tetap ditutup: daftar itu berarti “hanya lewat VPN”. Saat kontainer sendiri dimatikan, tidak ada perangkat yang menggunakannya yang mendapat internet.

### Mode anak

```sh
PW_VPN_KIDS='192.168.1.60, 192.168.1.61'
```

Untuk perangkat ini, kontainer menolak situs dewasa: sekitar 48.000 nama dari [daftar publik Steven Black](https://github.com/StevenBlack/hosts), beserta seluruh turunannya. Kontainer mengunduh daftar lewat VPN dan memperbaruinya seminggu sekali. Jika pembaruan gagal, daftar lama tetap berlaku. Jika tidak ada daftar sama sekali, seperti saat pertama dijalankan, perangkat ini tetap **tanpa internet** sampai daftar tersedia.

**Ini bantuan, bukan jaminan.** Daftar ini hanya mengenal nama yang tercatat, sehingga situs baru masih bisa lolos, begitu juga gambar di mesin pencari, aplikasi pesan, dan jejaring sosial. Anak dapat melewatinya dengan internet seluler, VPN atau proxy lain di perangkat, alamat atau gateway lain di setelan jaringan, IPv6 yang masih aktif di router, atau browser yang menyembunyikan nama situs. Kontainer juga tidak dapat menyalakan filter keluarga layanan DNS hanya untuk satu perangkat, karena memakai satu DNS untuk semuanya. Atur juga kontrol orang tua di ponsel, konsol, atau TV.

### Lebih sedikit iklan

```sh
PW_VPN_BLOCK_ADS='yes'
```

Untuk semua perangkat, kontainer menolak nama iklan dan pelacak, memakai daftar yang sama seperti sakelar **Block ads and trackers** (Blokir iklan dan pelacak) di aplikasi desktop. Ini membantu di TV, yang tidak bisa dipasangi pemblokir iklan. Iklan yang datang dari alamat yang sama dengan video, seperti di YouTube, tetap tampil. Jika ada aplikasi yang berhenti bekerja, hapus baris ini.

### Permainan

```sh
PW_VPN_UDP='yes'
```

Permainan dan suara memerlukan UDP, dan banyak server gratis tidak meneruskannya. Dengan setelan ini, kontainer mencoba hingga delapan server yang berfungsi setelah terhubung, lalu mempertahankan server yang meneruskan UDP dengan jeda terendah. Ini memakan waktu sekitar setengah menit, dan unduhan bisa terputus sementara. Server tidak diganti saat ada yang bermain. Perintah `devices` dan `steps` menampilkan jedanya.

## Periksa IPv6

Kontainer hanya menangani IPv4. Jika router Anda membagikan IPv6, perangkat tetap memakai alamat IPv6 dan DNS IPv6 dari router, sehingga sebagian lalu lintasnya langsung keluar lewat router melewati VPN, bahkan saat tidak ada server VPN yang berfungsi.

- **Cara mengenalinya:** detail jaringan perangkat menampilkan alamat IPv6 atau DNS IPv6 (alamat panjang dengan tanda titik dua `:`), situs pemeriksa IP menampilkan alamat atau negara biasa Anda alih-alih negara VPN, atau situs tetap terbuka saat tidak ada server VPN yang merespons.
- **Cara mengatasinya:** matikan IPv6 di setelan router terlebih dahulu (sebagian besar TV, konsol, dan ponsel tidak punya sakelar IPv6 sendiri). Di Windows, Anda juga bisa mematikan **Internet Protocol Version 6 (TCP/IPv6)** di properti adaptor jaringan.

## Saat server berhenti dan cara kembali ke semula

Kontainer harus terus berjalan selama perangkat menggunakannya. Dalam mode tertutup bawaan, pemblokiran aktif sejak momen pertama kontainer mulai (kecuali satu atau dua detik singkat saat kontainer mulai): selama tidak ada server VPN yang merespons, lalu lintas **IPv4** dari perangkat tersebut berhenti alih-alih keluar langsung. Jika IPv6 dimatikan di router atau perangkat, tidak ada yang keluar langsung.

Untuk mengembalikan perangkat ke internet normal, ubah kembali setelan IP dan DNS-nya ke **Otomatis** (di LG: aktifkan kembali **Atur Secara Otomatis**).

Hanya TV yang tetap jalan, atau semuanya? Lihat [TV tetap terhubung saat VPN terputus](#tv-tetap-terhubung-saat-vpn-terputus). `PW_VPN_WHEN_DOWN='direct'` mengizinkan semua perangkat berjalan langsung.

Semua setelan dan cara kerjanya di dalam: [Penerapan Docker](../automation/docker.md#home-gateway).

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
