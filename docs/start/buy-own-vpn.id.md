---
layout: guide
lang: id
title: "VPN aman milik sendiri: apa yang harus dibeli dan di mana"
description: "Server mana yang harus dipilih, berapa biayanya, cara membayar, dan apa yang harus ditekan setelahnya. Harga penjual beserta tanggal dan tautannya."
entrance: expert
order: 29
---

# VPN aman milik sendiri: apa yang harus dibeli dan di mana

[English](buy-own-vpn.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Anda memerlukan versi lebih baru dari 3.3.3.** Nomor versi ada di bagian bawah halaman aplikasi. Jika [daftar rilis](https://github.com/DavidVoitenko/proxy-workbench/releases) belum punya yang lebih baru, tombol ini belum ada di aplikasi.
<!-- {% endcomment %} -->

Anda menyewa server kecil, lalu Proxy Workbench mengubahnya menjadi VPN khusus untuk Anda sendiri. Biaya sewanya sekitar 2 hingga 7 dolar atau euro per bulan, sedangkan aplikasinya gratis. Anda tidak memerlukan terminal di komputer. Anda mungkin hanya perlu menempelkan satu atau dua perintah siap pakai ke konsol server di situs hosting.

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis di sini dalam bahasa Inggris, dengan artinya dalam tanda kurung.

**Tombol yang Anda perlukan: A safe VPN of your own** (VPN aman milik sendiri). Tombol ini ada di halaman **Tools** (Alat) dan di **Internet → All ways and settings** (Semua cara dan setelan).

## Apakah Anda memerlukannya

| | Server gratis | Server sendiri | VPN berbayar siap pakai |
| --- | --- | --- | --- |
| Harga | 0 | sekitar $2–7 atau €2–7 per bulan | lihat penjual |
| Penyiapan | satu tombol | pesan di perusahaan hosting dan tiga langkah di aplikasi | biasanya memakai aplikasi dan akun mereka |
| Siapa yang melihat situs yang Anda buka | pemilik server, orang asing | perusahaan hosting bisa melihat alamat tujuan yang dihubungi server | perusahaan; apa yang dicatat hanya diketahui dari pernyataannya sendiri |
| Siapa lagi yang memakai alamat itu | siapa saja | hanya Anda dan orang yang Anda beri kunci | pelanggan lain |
| Berapa banyak negara | banyak, tetapi tidak selalu | satu untuk setiap server | biasanya banyak |
| Apa yang bisa terjadi | server hilang kapan saja | alamat diblokir, lalu Anda perlu yang baru | situs mengenali alamat bersama lalu menolaknya |

Belum yakin? Mulai dengan tombol gratis **Connect** (Hubungkan). Server gratis bukan untuk kata sandi, bank, atau pekerjaan: untuk itu Anda memerlukan server sendiri atau perusahaan yang Anda percaya.

Server sendiri tidak membuat Anda tak terlihat. Perusahaan hosting tahu siapa yang membayar. Situs tempat Anda masuk tahu siapa Anda. Alamatnya selalu sama dan hanya milik Anda, jadi situs dapat mengenali Anda darinya.

## Apa yang harus dibeli

Ini disebut VPS atau “server virtual”. Saat memesan, pilih:

- **Memori:** 1 GB sudah cukup, 512 MB juga bisa. Tidak perlu membayar lebih.
- **Sistem:** Ubuntu atau Debian polos. Jangan pilih image dengan program siap pakai (WordPress, LEMP, Plesk): server webnya memakai port yang diperlukan VPN. Di Amazon Lightsail, ini adalah tab **OS Only**.
- **Alamat:** IPv4 khusus milik sendiri. Paket termurah kadang hanya punya IPv6: itu tidak cocok.
- **Lalu lintas data:** 500 GB per bulan biasanya cukup untuk satu orang. Video definisi tinggi menghabiskan beberapa gigabyte per jam. Beberapa penjual menghitung gabungan data masuk dan keluar: berarti tersisa setengah dari 1 TB untuk Anda. Cari tahu apa yang terjadi jika melewati batas: ada yang memperlambat server, ada yang mengenakan biaya tambahan. Di Amazon Lightsail, kelebihan satu gigabyte dikenakan biaya mulai $0,09, jadi 100 GB biayanya lebih mahal daripada servernya sendiri.
- **Jangka waktu:** per jam atau satu bulan. Jangan langsung membayar untuk satu tahun.
- **Kunci SSH:** tempel baris dari aplikasi. Tombol **Create a key for the server** (Buat kunci untuk server) akan membuatnya.

Anda tidak memerlukan panel kontrol, cadangan, lisensi, atau alamat kedua.

## Negara mana

- **Makin dekat, makin cepat.** Negara tetangga biasanya lebih baik daripada benua lain.
- **Situs yang Anda perlukan harus terbuka di sana.** Layanan AI dan video tidak berfungsi di semua negara.
- **Ingin menyembunyikan negara Anda?** Pilih server di negara lain.
- **Hukum berbeda.** Periksa apa yang diperbolehkan di tempat Anda tinggal dan di tempat server berada. Anda bertanggung jawab atas apa yang dilakukan melalui server Anda.

Beberapa situs, kadang termasuk bank, mengenali alamat pusat data lalu menolaknya, meskipun server itu milik Anda sendiri. Jadi pesanlah server untuk satu jam atau satu bulan dulu, lalu buka situs yang Anda perlukan.

## Cara membayar dan apa yang diminta

- Sebagian besar penjual menerima kartu dan PayPal. Tidak semua menerima mata uang kripto.
- Kartu bank Anda mungkin ditolak di luar negeri. Cari tahu sebelum memasukkan data: situs penjual mencantumkan metode pembayaran.
- Kartu virtual dan prabayar terkadang ditolak.
- Pelanggan baru mungkin perlu mengonfirmasi nomor telepon atau menunjukkan dokumen. Berikan data asli: pesanan dengan data palsu atau milik orang lain bisa dibatalkan.
- Matikan VPN dan proxy saat memesan. Beberapa penjual meminta hal ini.

## Cara mencoba dengan murah

1. Pilih pembayaran per jam. Server untuk satu malam hanya berharga beberapa sen.
2. Siapkan lalu buka situs yang Anda perlukan.
3. Tidak cocok? **Hapus** server di situs perusahaan hosting. Server yang hanya dimatikan tetap dikenakan biaya.

Tidak ada pembayaran per jam? Baca apakah mereka mengembalikan uang, lalu pilih satu bulan.

## Penjual server

**Kami tidak menerima uang untuk ini dan tidak merekomendasikan penjual tertentu.** Tautannya biasa dan tidak memberi kami keuntungan apa pun. Daftar penjual diurutkan menurut abjad.

Tabel ini berisi penjual terkenal yang pada hari pemeriksaan memenuhi semua hal berikut:

- harga tertera di halaman mereka sendiri dan bisa dilihat tanpa akun;
- ada paket paling mahal $7 atau €7 per bulan sebelum pajak, dengan memori 512 MB atau lebih, Ubuntu atau Debian, dan IPv4 sendiri;
- harga itu untuk satu bulan, tanpa komitmen satu tahun;
- situs mereka mencantumkan metode pembayaran.

Tidak ada di tabel bukan berarti buruk. Kami membaca situsnya dan tidak membeli apa pun dari penjual ini.

<!-- sellers: day -->

Kami membaca harga dan aturan di situs para penjual pada 23 Desember 2026. Mungkin sudah berubah sejak saat itu: periksa halaman penjual sebelum membayar.

<!-- /sellers: day -->

<!-- sellers: servers -->

| Penjual | Paket terkecil yang cocok | Lokasi | Cara bayar | Yang diminta | Cara mencoba |
| --- | --- | --- | --- | --- | --- |
| [Akamai Cloud (Linode)](https://www.akamai.com/cloud/pricing/cpu), AS [2](https://techdocs.akamai.com/cloud-computing/docs/understanding-how-billing-works) [3](https://techdocs.akamai.com/cloud-computing/docs/manage-payment-methods) [4](https://techdocs.akamai.com/cloud-computing/docs/getting-started) [5](https://techdocs.akamai.com/cloud-computing/docs/how-to-choose-a-data-center) [6](https://techdocs.akamai.com/cloud-computing/docs/create-a-compute-instance) | Nanode 1 GB: memori 1 GB, lalu lintas 1 TB. **$5** per bulan, $0,0075 per jam | AS, Kanada, 7 negara Eropa, India, Indonesia, Jepang, Singapura, Australia, Brasil | Kartu, PayPal, Google Pay | Nomor telepon: kode dikirim melalui SMS | Per jam. Sisa saldo di akun dikembalikan sesuai permintaan: seluruhnya jika akun ditutup dalam 7 hari pertama, setelah itu dikurangi $5 |
| [Amazon Lightsail](https://aws.amazon.com/lightsail/pricing/), AS [2](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-frequently-asked-questions-faq-billing-and-account-management.html) [3](https://docs.aws.amazon.com/accounts/latest/reference/manage-acct-creating.html) [4](https://docs.aws.amazon.com/lightsail/latest/userguide/understanding-regions-and-availability-zones-in-amazon-lightsail.html) [5](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-ssh-using-terminal.html) [6](https://docs.aws.amazon.com/lightsail/latest/userguide/understanding-firewall-and-port-mappings-in-amazon-lightsail.html) | Linux, 512 MB: memori 512 MB, lalu lintas 1 TB, masuk dan keluar digabung. **$5** per bulan, $0,0067 per jam. Paket $3,50 tidak punya IPv4 jadi tidak cocok | AS, Kanada, 6 negara Eropa, 8 lokasi di Asia dan Australia, Brasil | Sebagian besar kartu kredit | Nomor telepon dengan kode, alamat, metode pembayaran | Per jam. AWS menjanjikan kredit hingga $200 untuk pelanggan baru |
| [Contabo](https://contabo.com/en/vps/cloud-vps-10/), Jerman [2](https://contabo.com/blog/kb/103000269311-which-currencies-are-accepted-by-contabo/) [3](https://contabo.com/blog/kb/103000280031-can-i-cancel-or-revoke-my-new-contabo-product/) [4](https://help.contabo.com/en/support/solutions/articles/103000271271-how-do-i-connect-to-my-contabo-server-for-the-first-time-) | Cloud VPS Core 4: memori 8 GB, lalu lintas tanpa batas tetap, “pemakaian wajar”. **€6,40** per bulan. Tambah €2 sekali saat bayar satu bulan; pajak tergantung negara Anda | Eropa, Amerika, Asia, Australia | Kartu, PayPal. Dalam euro juga transfer bank dan Skrill. Tidak ada kripto | Tidak ditemukan di halaman yang kami baca | Pengguna pribadi bisa membatalkan dalam 14 hari pertama |
| [DigitalOcean](https://www.digitalocean.com/pricing/droplets), AS [2](https://docs.digitalocean.com/platform/billing/manage-payment-methods/) [3](https://docs.digitalocean.com/support/can-i-have-a-refund/) [4](https://docs.digitalocean.com/platform/regional-availability/) [5](https://docs.digitalocean.com/products/droplets/how-to/connect-with-ssh/) | Basic Droplet 512 MiB: memori 512 MB, lalu lintas 500 GB. **$4** per bulan, $0,00595 per jam | AS, Kanada, Belanda, Jerman, Inggris, India, Singapura, Australia | Kartu, PayPal, Google Pay, Apple Pay, Alipay; stablecoin tidak untuk semua orang. Tanpa kartu virtual atau prabayar | Metode pembayaran. PayPal: pembayaran verifikasi $5 | Per detik. Tidak ada pengembalian dana |
| [Hetzner](https://www.hetzner.com/cloud/regular-performance/), Jerman [2](https://www.hetzner.com/cloud/) [3](https://docs.hetzner.com/accounts-panel/accounts/payment-faq/) [4](https://docs.hetzner.com/general/security-and-identify/fraud-prevention-faq/) [5](https://docs.hetzner.com/cloud/billing/faq/) [6](https://docs.hetzner.com/cloud/servers/getting-started/connecting-to-the-server/) [7](https://docs.hetzner.com/cloud/servers/faq/) | CPX02: memori 1 GB, lalu lintas 20 TB, di Singapura 500 GB. **€5,49** per bulan, €0,0088 per jam. Dengan IPv4, belum termasuk PPN, di Finlandia. Di Jerman €6,49, di Singapura €7,99. Paket lini Cost-Optimized bertanda “tidak tersedia” pada hari itu | Jerman, Finlandia, Singapura; AS lebih mahal | Kartu, PayPal, debit SEPA, transfer bank. Tanpa Apple Pay, tanpa kripto | Bisa meminta paspor atau KTP, atau pembayaran di muka dengan kartu sendiri. Meminta daftar tanpa VPN | Per jam |
| [IONOS](https://www.ionos.com/servers/vps-usa), Jerman [2](https://www.ionos.com/servers/vps) | VPS S+: memori 2 GB, lalu lintas tanpa batas. **$6** per bulan. Di situs AS; pajak mungkin ditambahkan | AS, Inggris, Jerman, Spanyol | Visa, Mastercard, American Express, Discover, PayPal (situs AS) | Tidak ditemukan di halaman yang kami baca | Uang kembali dalam 30 hari. Bisa dibatalkan kapan saja |
| [Kamatera](https://www.kamatera.com/pricing/), AS dan Israel [2](https://www.kamatera.com/faq/answer/which-payment-methods-do-you-accept/) [3](https://www.kamatera.com/faq/answer/do-you-accept-paypal/) [4](https://www.kamatera.com/faq/answer/how-many-ip-addresses-can-i-add-to-my-server/) [5](https://www.kamatera.com/tos/) | Basic 1 GB: memori 1 GB, lalu lintas 5 TB. **$4** per bulan | AS, Kanada, 7 negara Eropa, Israel, Hong Kong, Jepang, Singapura, Australia | Kartu atas nama pemilik. PayPal setelah pembayaran pertama dengan kartu | Kartu dengan verifikasi bank (3-D Secure). Tanpa itu, deposit $10 | 30 hari gratis untuk satu server, lalu lintas hingga 1 TB; perlu kartu. Hapus server sebelum itu, atau pembayaran mulai otomatis. Bulan berjalan tidak dikembalikan |
| [LunaNode](https://www.lunanode.com/pricing), Kanada [2](https://www.lunanode.com/locations) [3](https://www.lunanode.com/terms) [4](https://dynamic.lunanode.com/info) [5](https://wiki.lunanode.com/index.php/Frequently_asked_questions) | m.1s: memori 1 GB, lalu lintas 1 TB. **$3,50** per bulan, $0,00486 per jam | Kanada (Toronto) | Kartu, PayPal, Bitcoin | Meminta daftar tanpa VPN atau proxy. VPN pribadi boleh, VPN publik tidak boleh | Per jam, bayar di muka. Sisa saldo dikembalikan sesuai permintaan |
| [OVHcloud](https://www.ovhcloud.com/en-ie/vps/), Prancis [2](https://us.ovhcloud.com/vps/) [3](https://docs.ovhcloud.com/en/guides/account-and-service-management/managing-billing-payments-and-services/manage-payment-methods) [4](https://docs.ovhcloud.com/en/guides/account-and-service-management/managing-billing-payments-and-services/ovh-orders) [5](https://docs.ovhcloud.com/en/guides/bare-metal-cloud/virtual-private-servers/starting-with-a-vps) [6](https://api.ovh.com/1.0/order/catalog/public/vps?ovhSubsidiary=IE) | VPS-1: memori 4 GB, lalu lintas tanpa batas, di Asia 500 GB. **€4,49** per bulan. Pembayaran bulanan, belum termasuk PPN, untuk Irlandia. Angka €3,81 di halaman adalah harga bagi yang berkomitmen 12 bulan (tautan 6 adalah daftar harga publik). Pada hari itu paket ini habis | Eropa, AS, India, Singapura, Australia | Kartu, PayPal | Bisa memeriksa pesanan secara manual dan meminta dokumen | Pengguna pribadi bisa membatalkan dalam 14 hari pertama; hari yang sudah dipakai tetap dihitung |
| [Vultr](https://www.vultr.com/pricing/), AS [2](https://api.vultr.com/v2/plans?type=vc2) [3](https://docs.vultr.com/support/platform/billing/what-payment-methods-do-you-accept) [4](https://docs.vultr.com/support/platform/billing/what-is-vultrs-refund-policy) [5](https://docs.vultr.com/platform/create-an-account) [6](https://docs.vultr.com/how-to-access-your-vultr-vps) | Cloud Compute 1 GB: memori 1 GB, lalu lintas 1 TB. **$5** per bulan, $0,007 per jam. 512 MB dengan IPv4 seharga $3,50, hanya di dekat New York. Paket $2,50 tidak punya IPv4. Angka berasal dari daftar paket publik (tautan 2): halaman harga tidak terbuka saat kami periksa | 31 kota di enam benua | Kartu, PayPal, Alipay, UnionPay, kripto melalui BitPay | Alamat email dan metode pembayaran | Per jam. Tidak ada pengembalian dana |
| [Webdock](https://webdock.io/en/pricing), Denmark [2](https://webdock.io/en/docs/webdock-control-panel/shell-users-and-sudo/working-default-admin-sudo-user) [3](https://webdock.io/en/docs/webdock-control-panel/getting-started/managing-shell-users) [4](https://webdock.io/en/docs/webdock-control-panel/shell-users-and-sudo/how-to-get-shell-access) | VPS Essential: memori 2 GB, lalu lintas keluar 1 TB. **€2,15** per bulan | Denmark | Kartu, PayPal | Tidak ditemukan di halaman yang kami baca | Jangka waktu tersingkat satu bulan. Tidak ada pengembalian dana |

<!-- /sellers: servers -->

Angka di sebelah nama mengarah ke halaman lain tempat kami membaca informasi ini.

**Nama pengguna.** Aplikasi akan menanyakannya. Situs para penjual menyebutkan:

<!-- sellers: logins -->

- Amazon Lightsail: `ubuntu` atau `admin` (Debian)
- Contabo: `root`
- DigitalOcean: `root`
- Hetzner: `root`. Konsol di situs meminta kata sandi: **Rescue → Reset Root Password** memberikannya
- LunaNode: `ubuntu` atau `debian`
- OVHcloud: `ubuntu` atau `debian`
- Vultr: `root`
- Webdock: pada server kosong, Anda membuat pengguna sendiri di panel (**Shell Users**): berikan kuncinya dan aktifkan **Passwordless Sudo**. `admin` hanya ada di image dengan server web, dan itu tidak cocok

<!-- /sellers: logins -->

Untuk penjual lain, lihat email informasi server. Umumnya `root`.

## Tanda penjual yang buruk

- Harga jauh di bawah semua penjual di tabel, atau “seumur hidup dengan sekali bayar”.
- Situs tidak mencantumkan nama perusahaan, alamat, maupun aturan pengembalian dana.
- Hanya menerima kripto atau transfer ke perorangan.
- Menjanjikan “anonim penuh”, “semuanya diperbolehkan”, atau “tidak pernah diblokir”.
- Menjual kunci siap pakai atau “server VPN yang sudah diatur” alih-alih server kosong: penjual tetap memegang akses.
- Meminta kata sandi email atau file kunci Anda. Perusahaan hosting asli hanya memerlukan baris yang diawali dengan `ssh-ed25519`.

## Setelah membeli: tiga langkah

1. **Beli.** Di aplikasi, buka **All ways and settings → A safe VPN of your own** (Semua cara dan setelan → VPN aman milik sendiri) lalu tekan **Create a key for the server** (Buat kunci untuk server). Salin baris itu ke kolom “SSH key” saat memesan. Server sudah ada, atau tidak ada kolom seperti itu? Salin perintahnya lalu tempel ke konsol server di situs hosting.
2. **Tempel alamat.** Bentuknya seperti `203.0.113.5` dan ada di panel hosting atau di email. Periksa nama penggunanya.
3. **Siapkan.** Aplikasi menampilkan apa yang akan berubah di server serta sidik jari server. Bandingkan sidik jari itu dengan yang ada di situs hosting. Tidak ada di sana? Di sebelahnya ada perintah untuk menampilkannya di konsol server. Sudah sama? Tekan **Set up the server** (Siapkan server), lalu **Connect** (Hubungkan).

Ponsel: setelah penyiapan, tekan **Show the code to a phone** (Tampilkan kode untuk ponsel) lalu arahkan kamera ponsel ke kode itu. Info lebih lanjut: [Android](phone-android.id.md), [iPhone](phone-iphone.id.md).

## Jika tidak berhasil

- **“Server tidak mengizinkan aplikasi masuk.”** Periksa nama pengguna dan kuncinya. Tekan **Create a key for the server** (Buat kunci untuk server) lagi: kuncinya sama. Tempel perintah ke konsol server. Nama di aplikasi harus sama dengan yang Anda pakai untuk masuk ke konsol.
- **Konsol meminta kata sandi.** Ada di panel hosting atau email server, dan sering kali bisa direset di sana. Konsol tidak bisa menempel teks? Ketik perintahnya.
- **“Server sudah siap, tetapi tidak merespons dari sini.”** Situs hosting memiliki firewall sendiri. Buka port yang disebutkan aplikasi di sana. Pada awalnya, Amazon Lightsail hanya membuka port 22 dan 80 untuk Ubuntu dan Debian.
- **“Server ini tidak cocok”** atau **“Program lain di server sudah memakai port tersebut.”** Pasang ulang Ubuntu atau Debian polos di panel hosting. Semua isi server akan terhapus.
- **Situs yang Anda perlukan menolak.** Coba negara lain atau penjual lain. Untuk layanan AI ada [pemeriksaan khusus](ai-services.id.md).
- **Sudah tidak membutuhkannya lagi.** Hapus server di situs hosting, atau Anda akan terus membayar.

Pertanyaan lain: [Siapkan server Anda sendiri](own-server.id.md).

## Agar tetap aman

- **Perbarui sistem sebulan sekali.** Aplikasi tidak melakukannya. Di konsol server, ketik `sudo -i`, lalu `apt update && apt upgrade`, dan mulai ulang server di panel hosting.
- **Lindungi akun Anda di perusahaan hosting.** Siapa pun yang masuk ke sana memiliki server Anda. Gunakan kata sandi yang tidak dipakai di tempat lain dan aktifkan login dua langkah.
- **Jangan berikan file kunci atau kata sandi server kepada siapa pun.** Kode atau tautan dari aplikasi sudah cukup untuk teman. Anda yang dimintai pertanggungjawaban atas apa yang teman Anda lakukan melalui server Anda.

## Jika Anda memerlukan proxy, bukan VPN

Proxy hanya mengubah alamat satu program atau satu profil browser. Proxy tidak mengenkripsi semua aktivitas komputer. Penjual dapat melihat situs yang Anda buka melaluinya. Belilah proxy dengan nama pengguna dan kata sandi: tanpa itu, siapa pun yang tahu alamatnya bisa menggunakannya.

| Jenis | Pengertian | Kegunaan | Harga wajar |
| --- | --- | --- | --- |
| Pusat data | alamat server | cepat dan murah: memeriksa harga, skrip, situs tanpa perlindungan ketat | sekitar $0,5–2,5 per bulan untuk alamat sendiri; seratus alamat bersama sekitar $3 |
| Rumahan (residensial) | alamat koneksi rumah | situs yang menolak pusat data | sekitar $1–8 per gigabyte |
| Seluler | alamat jaringan seluler | situs paling ketat; untuk keperluan lain biasanya boros | mulai $2 per gigabyte atau sekitar $10 per hari untuk satu alamat |

Proxy bersama lebih murah, tetapi bisa saja sudah ditutup situs karena ulah orang lain. Proxy rumahan dihitung per gigabyte: menonton video melaluinya menjadi mahal. Tanyakan kepada penjual dari mana alamat rumahan berasal dan apakah pemiliknya setuju.

### Penjual proxy

Kriterianya sama: harga di halaman sendiri tanpa akun, pesanan pertama kecil tanpa telepon atau kontrak, metode pembayaran tercantum di situs. Penjual yang situsnya menyatakan hanya menjual kepada perusahaan tidak masuk daftar ini. **Kami tidak menerima uang untuk ini dan tidak merekomendasikan penjual tertentu.**

<!-- sellers: proxies -->

| Penjual | Pusat data | Rumahan | Seluler | Cara bayar | Yang diminta | Cara mencoba |
| --- | --- | --- | --- | --- | --- | --- |
| [DataImpulse](https://dataimpulse.com/) [2](https://dataimpulse.com/residential-proxies/) [3](https://docs.dataimpulse.com/billing/payment-methods) | $0,50 per GB | $1 per GB | $2 per GB | Kartu, Google Pay, Apple Pay, Alipay; kripto setelah verifikasi identitas | Dokumen, jika membayar dengan kripto | Pesanan pertama $5, berikutnya mulai $50. Penjual menjanjikan pengembalian dalam 7 hari untuk pesanan pertama; pembayaran kripto tidak dikembalikan |
| [Decodo](https://decodo.com/proxies/residential-proxies/pricing) [2](https://decodo.com/proxies/datacenter-proxies/pricing) [3](https://decodo.com/proxies/mobile/pricing) | 100 bersama seharga $3,50 per bulan | $4 per GB | $8 per GB; $4 dengan diskon hari itu | Kartu, PayPal, Google Pay, Apple Pay, Alipay, kripto (tidak untuk semua jenis) | Tidak ditemukan di halaman yang kami baca | 3 hari dan 100 MB gratis, lalu paket mulai berjalan otomatis. Pengembalian dalam 14 hari jika pemakaian maksimal 20% |
| [IPRoyal](https://iproyal.com/pricing/residential-proxies/) [2](https://iproyal.com/pricing/datacenter-proxies/) [3](https://iproyal.com/pricing/mobile-proxies/) [4](https://help.iproyal.com/en/articles/7222680-what-payment-methods-do-you-offer) [5](https://help.iproyal.com/en/articles/7215815-what-is-your-refund-policy-for-residential-proxies) | 5 alamat sendiri seharga $9 untuk 30 hari | $7,35 per GB | $10,11 per hari atau $130 untuk 30 hari per satu alamat | Kartu, PayPal, Google Pay, Apple Pay, Alipay, kripto | Dengan PayPal: bukti identitas | Rumahan: pengembalian dalam 24 jam jika tidak berfungsi dan pemakaian maksimal 100 MB. Pembayaran kripto tidak dikembalikan |
| [Oxylabs](https://oxylabs.io/pricing/residential-proxy-pool) [2](https://oxylabs.io/pricing/datacenter-proxies) [3](https://oxylabs.io/products/residential-proxy-pool) [4](https://developers.oxylabs.io/help-center/billing-and-payments/what-forms-of-payment-do-you-accept) [5](https://oxylabs.io/products/mobile-proxies/pricing) [6](https://oxylabs.io/kyc-and-safety) | $1 untuk satu alamat per bulan | $5 per GB | $7,50 per GB | Kartu, PayPal, Google Pay, Apple Pay. Tanpa kripto | Semua orang mengisi formulir: nama perusahaan, kontak, tujuan. Penjual menulis bahwa setidaknya seperempat pendaftar ditolak | Paket terkecil $15 per bulan, tanpa pengembalian dana. Uji coba gratis hanya berdasarkan permintaan |
| [Proxy-Seller](https://proxy-seller.com/) [2](https://proxy-seller.com/price/) [3](https://proxy-seller.com/return/) | mulai $0,49 per alamat; durasi tertera saat memesan | $3,50 per GB | mulai $10 per alamat; durasi tertera saat memesan | Kartu, PayPal, kripto | Tidak ditemukan di halaman yang kami baca | Pengembalian dana atau penggantian proxy dalam 24 jam jika tidak berfungsi |
| [Rayobyte](https://rayobyte.com/pricing/) [2](https://portal.rayobyte.com/en/support/solutions/articles/64000256657-what-payment-methods-do-you-accept-) [3](https://portal.rayobyte.com/en/support/solutions/articles/64000256660-does-rayobyte-process-refunds-) | $2,50 untuk satu alamat di AS per bulan, minimal 5 alamat | $3,50 per GB | mulai $250 per bulan | Kartu, PayPal. Tanpa kripto | Tidak ditemukan di halaman yang kami baca | Uji coba gratis tanpa kartu. Pusat data: pengembalian dalam 2 hari |
| [Webshare](https://www.webshare.io/pricing) | 100 bersama seharga $2,99 per bulan | $3,50 per GB | tidak ditemukan | Kartu; Google Pay dan Apple Pay di ponsel | Tidak ditemukan di halaman yang kami baca | 10 proxy bersama dan 1 GB per bulan gratis, tanpa kartu. Pengembalian dalam 2 hari jika lalu lintas masih sedikit |

<!-- /sellers: proxies -->

Kami tidak menebak: “tidak ditemukan” berarti halaman yang kami baca tidak mencantumkan harga tersebut. Pajak mungkin ditambahkan.

### Periksa sebelum memesan dalam jumlah besar

1. Beli yang paling kecil: satu alamat, satu gigabyte, atau satu hari.
2. Di komputer, tekan **I have my own proxy** (Saya punya proxy sendiri); di Android buka **Lainnya → Server atau proxy saya**. Tempel baris dari penjual lalu tekan **Check and connect** (di Android: **Periksa dan hubungkan**).
3. Di halaman [Kecepatan dan kebersihan](../vpn/speed-and-cleanliness.md), periksa negara, kecepatan, dan daftar yang mencantumkan alamat itu.
4. Buka situs yang Anda perlukan. Berfungsi selama satu atau dua hari? Baru beli lebih banyak.

Tidak berfungsi? Segera tulis kepada penjual: biasanya Anda hanya punya satu atau dua hari untuk pengembalian dana.

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
