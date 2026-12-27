---
layout: guide
lang: id
title: "iPhone Anda: satu cara yang cocok"
description: "Jawab paling banyak tiga pertanyaan singkat untuk mendapatkan satu cara jelas membuka situs yang diblokir di iPhone atau iPad, lengkap dengan setiap langkahnya."
entrance: open
order: 2.5
styles:
  - iphone.css
scripts:
  - iphone.js
---

# iPhone Anda: satu cara yang cocok

[English](iphone.md)

Kami tidak memiliki aplikasi sendiri di App Store. Tambahkan profil kami ke aplikasi gratis sing-box atau gunakan VPN bawaan. Kami tidak bertanggung jawab atas server milik pihak lain.

[sing-box · Profil dengan kontrol](iphone-auto-switch.id.md) · [Tanpa aplikasi atau App Store](iphone-built-in-vpn.id.md) · [Tambahkan Proxy Workbench ke Layar Utama](iphone-home-screen.id.md)

<div class="caution iphone-intro-caution" role="note"><p><strong>Tentang server gratis:</strong> server ini dikelola orang lain dan mereka dapat melihat situs yang Anda buka. Jangan buka situs bank atau masukkan kata sandi melalui server gratis.</p></div>

<div class="iphone-stage" data-cable-home data-progress-tpl="Pertanyaan {done} dari {total}" data-done-label="Cara Anda siap" data-next-tpl="Coba {way}" data-announce-tpl="Cara yang disarankan: {way}" data-reset-announce="Jawaban dihapus. Mulai dari pertanyaan pertama." markdown="1">
<section class="iphone-picker plate" aria-label="Pilih cara untuk iPhone Anda" hidden markdown="0">
    <div class="iphone-bar">
      <div class="iphone-progress">
        <span class="iphone-dots" aria-hidden="true">
          <i class="lamp"></i>
          <i class="lamp"></i>
          <i class="lamp"></i>
        </span>
        <span class="iphone-progress-text">Pertanyaan 1 dari 2</span>
      </div>
      <button type="button" class="station iphone-reset" hidden>Mulai ulang</button>
    </div>

    <fieldset class="iphone-q" data-question="pc">
      <legend><i class="lamp" aria-hidden="true"></i><span>Apakah ada komputer di dekat Anda?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">Ya</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">Tidak</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="key" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>Apakah Anda punya kunci atau server sendiri?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">Ya</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">Tidak</button>
        <button type="button" class="station" data-value="idk" aria-pressed="false">Saya tidak tahu itu apa</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="open" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>Apa yang ingin Anda buka?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="browser" aria-pressed="false">Situs di peramban</button>
        <button type="button" class="station" data-value="apps" aria-pressed="false">Semua aplikasi</button>
      </div>
    </fieldset>

    <p class="iphone-prompt">Ketuk salah satu jawaban di atas untuk melihat langkah berikutnya.</p>
    <i class="iphone-cable-out" data-cable="down 34" aria-hidden="true"></i>
</section>

<span class="site-hidden iphone-live" role="status" aria-live="polite"></span>

<div class="iphone-ways" markdown="1">
<section class="iphone-way" id="hiddify" data-short="Hiddify dengan daftar kami" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Paling cocok untuk Anda</span></p>

## Hiddify dengan daftar kami dalam satu ketukan

Cara ini berfungsi untuk semua aplikasi di iPhone atau iPad tanpa perlu komputer. Anda cukup menginstal satu aplikasi gratis dari App Store dan menambahkan daftar server terbuka kami (diperiksa setiap 3 jam).

1. Instal **Hiddify Proxy & VPN** dari [App Store](https://apps.apple.com/app/id6596777532), pengembang Holistic Resilience. Aplikasi ini gratis dan memerlukan iOS atau iPadOS 15.5 atau versi lebih baru.
2. Buka Hiddify. Saat pertama dibuka, pilih negara tempat Anda berada sekarang di bagian **Wilayah** (Region), atau **Lainnya** (Other) jika tidak ada, lalu ketuk **Mulai** (Start).
3. Di iPhone, ketuk tombol sekali ketuk di bawah untuk menambahkan daftar server lengkap kami (atau buka [halaman server](https://proxyworkbench.com/servers.id.html) lalu ketuk **Hiddify** di baris negara mana saja selain negara Anda sendiri). Izinkan Hiddify terbuka.

   <p class="actions"><a class="button" href="hiddify://import/https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt">Tambahkan daftar kami ke Hiddify</a></p>

4. Hiddify akan menanyakan **Tambah profil?** (Add profile?) Ketuk **Oke** (OK) lalu tunggu sampai daftar ditambahkan.
5. Ketuk tombol bulat besar **Ketuk untuk menyambungkan** (Tap to connect). Hiddify otomatis memilih server tercepat.
6. iPhone akan meminta izin konfigurasi VPN: ketuk **Izinkan**, lalu masukkan kode sandi iPhone Anda. Anda hanya perlu melakukan ini satu kali.
7. Tunggu sampai tertulis **Tersambung** (Connected), lalu buka situs atau aplikasi yang Anda perlukan.

Jika suatu situs tetap tidak terbuka, Hiddify mungkin memilih server di negara Anda sendiri: ketuk kartu server di bawah tombol besar, lalu pilih server di negara lain.

Jika tautan sekali ketuk tidak berfungsi, buka [halaman server](https://proxyworkbench.com/servers.id.html), ketuk **Salin tautan** (atau tekan dan tahan tautan **cermin** di sampingnya lalu salin), kemudian di Hiddify ketuk **+** di kanan atas dan pilih **Papan klip** (Clipboard). Untuk mengambil daftar baru nanti, ketuk tombol dengan dua panah di kartu profil. Hiddify dibuat oleh pihak lain, dan proyek ini tidak mengendalikannya.

<div class="caution" role="note"><p>Server gratis ini dijalankan oleh orang lain dan mereka dapat melihat situs yang Anda buka. Jangan masukkan kata sandi atau buka situs bank lewat server ini.</p></div>

Info selengkapnya: [VPN gratis di iPhone tanpa komputer](iphone-without-computer.id.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Tidak berhasil?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Coba cara berikutnya</button>
    <button type="button" class="station iphone-prev" hidden>Cara sebelumnya</button>
    <a class="iphone-alt-link" href="it-does-not-work.id.html" hidden>Buka panduan bantuan</a>
  </div>
</div>
</section>

<section class="iphone-way" id="karing" data-short="Karing" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Paling cocok untuk Anda</span></p>

## Karing (aplikasi kedua jika Hiddify tidak berfungsi)

Gunakan **Karing** jika Hiddify tidak ada di App Store Anda, menolak terhubung, atau jika Anda ingin memakai automasi Pintasan iPhone di bawah. Karing gratis (pengembang Supernova Nebula LLC, iOS atau iPadOS 15.0 atau versi lebih baru).

1. Instal [Karing](https://apps.apple.com/app/id6472431552) dari App Store.
2. Buka [halaman server](https://proxyworkbench.com/servers.id.html) di iPhone lalu ketuk **Salin tautan** di baris negara yang Anda inginkan (hindari negara Anda sendiri). Jika GitHub tidak terbuka, tekan dan tahan tautan **cermin** di sampingnya lalu salin tautan itu.
3. Buka Karing lalu ketuk **Setujui dan lanjutkan** (Accept & Continue). Pilih bahasa Anda, lalu ketuk **Berikutnya** (Next) di kanan atas. Di bagian **Negara dan wilayah** (Country Or Region), pilih lokasi Anda sekarang. Ketuk **Berikutnya**, lalu **Selesai** (Done) di layar terakhir tanpa mengubah setelan lainnya. Menu untuk menambahkan daftar akan terbuka sendiri.
4. Ketuk **Impor dari papan klip** (Import From Clipboard), lalu izinkan tempel jika iPhone meminta izin.
5. Di layar **Tambahkan tautan konfigurasi** (Add Profile Link), alamatnya sudah terisi. Jika **Catatan** (Remark) kosong, ketik nama apa saja di sana. Ketuk tanda centang di kanan atas, tunggu sampai tertulis **Berhasil ditambahkan** (Added successfully), lalu ketuk **OK**.
6. Ketuk panah di kiri atas untuk kembali ke layar utama, lalu ketuk tombol bulat dengan perisai merah di bagian bawah. Saat iPhone meminta izin konfigurasi VPN, ketuk **Izinkan** dan masukkan kode sandi Anda.
7. Saat perisai berubah menjadi hijau, buka situs atau aplikasi yang Anda perlukan.

Untuk mematikan VPN, ketuk perisai yang sama. Karing memperbarui daftar sendiri setiap 12 jam. Untuk memperbarui secara manual, buka **Konfigurasi saya** (My Profiles), lalu ketuk ikon awan berpanah. Periksa nama pengembang di App Store (Supernova Nebula LLC) agar Anda tidak memasang aplikasi tiruan berbayar.

<div class="caution" role="note"><p>Server gratis ini dijalankan oleh orang lain dan mereka dapat melihat situs yang Anda buka. Jangan masukkan kata sandi atau buka situs bank lewat server ini.</p></div>

Info selengkapnya: [VPN gratis di iPhone tanpa komputer](iphone-without-computer.id.md#jika-hiddify-tidak-ada-di-app-store-anda).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Tidak berhasil?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Coba cara berikutnya</button>
    <button type="button" class="station iphone-prev" hidden>Cara sebelumnya</button>
    <a class="iphone-alt-link" href="it-does-not-work.id.html" hidden>Buka panduan bantuan</a>
  </div>
</div>
</section>

<section class="iphone-way" id="own-key" data-short="kunci Anda sendiri" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Paling cocok untuk Anda</span></p>

## Kunci atau server Anda sendiri

Jika Anda sudah punya tautan server (`vless://`, `vmess://`, `ss://`, `trojan://`, `hysteria2://`, `tuic://`, `anytls://`, `wireguard://`) atau langganan `https://`, tambahkan langsung di iPhone. Cara ini bekerja tanpa komputer dan tetap berfungsi saat Anda pergi dari rumah.

1. Salin seluruh barisnya, dari huruf pertama sampai terakhir.
2. Instal **Hiddify Proxy & VPN** dari [App Store](https://apps.apple.com/app/id6596777532) (pengembang Holistic Resilience). Jika tidak ada di App Store Anda, instal [Karing](https://apps.apple.com/app/id6472431552) (pengembang Supernova Nebula LLC).
3. Di Hiddify, ketuk **+** di kanan atas dan **Papan klip** (Clipboard), lalu izinkan tempel jika diminta. Di Karing, buka **Konfigurasi saya** (My Profiles) atau menu tambah, ketuk **Impor dari papan klip** (Import From Clipboard), isi nama di **Catatan** (Remark) jika kosong, lalu ketuk tanda centang di kanan atas.
4. Ketuk tombol sambungkan yang besar (di Karing, perisai bulat). Saat iPhone meminta izin konfigurasi VPN, ketuk **Izinkan** dan masukkan kode sandi Anda.
5. Buka situs atau aplikasi yang Anda perlukan.

**Punya proxy berbayar dengan nama pengguna dan kata sandi, atau ingin komputer menyiapkan kode QR?** Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis dalam bahasa Inggris dengan artinya dalam tanda kurung. Buka Proxy Workbench di komputer, pilih **Internet**, tekan **I have my own proxy** (Saya punya proxy sendiri), tempel barisnya, lalu tekan **Check and connect** (Periksa dan hubungkan). Kemudian tekan **All ways and settings** (Semua cara dan setelan), **Connect a phone, a TV, a console or a router** (Hubungkan ponsel, TV, konsol, atau router), **iPhone dan Apple TV**, dan **With my server** (Dengan server saya). Pindai kode itu dengan kamera iPhone dan ikuti halamannya.

Jaga kerahasiaan tautan Anda: siapa pun yang memilikinya dapat memakai server Anda. Perusahaan hosting atau penjual proxy dapat melihat ke mana lalu lintas mengarah. Panduan: [Hubungkan server sendiri](i-have-a-key.id.md) · [Hubungkan lewat proxy saya sendiri](own-proxy.id.md) · [Siapkan server sendiri](own-server.id.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Tidak berhasil?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Coba cara berikutnya</button>
    <button type="button" class="station iphone-prev" hidden>Cara sebelumnya</button>
    <a class="iphone-alt-link" href="it-does-not-work.id.html" hidden>Buka panduan bantuan</a>
  </div>
</div>
</section>

<section class="iphone-way" id="wifi" data-short="komputer di Wi-Fi yang sama" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Paling cocok untuk Anda</span></p>

## Melalui komputer di Wi-Fi yang sama (satu kode QR)

Anda tidak memerlukan aplikasi apa pun di iPhone. Komputer tetap menyala dan membagikan koneksi VPN-nya ke Safari serta sebagian besar aplikasi melalui Wi-Fi rumah. Belum punya Proxy Workbench? [Unduh untuk komputer Anda](https://proxyworkbench.com/download.id.html).

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis dalam bahasa Inggris dengan artinya dalam tanda kurung.

1. Di komputer, buka Proxy Workbench, pilih **Internet**, tekan **Connect** (Hubungkan), lalu tunggu sampai muncul **You are connected** (Terhubung).
2. Tekan **All ways and settings** (Semua cara dan setelan), lalu **Connect a phone, a TV, a console or a router** (Hubungkan ponsel, TV, konsol, atau router), **iPhone dan Apple TV**, dan **Without apps, over this Wi-Fi** (Tanpa aplikasi, lewat Wi-Fi ini). Anda akan melihat kode QR.
3. Arahkan kamera iPhone ke kode itu dan buka halamannya. Di halaman itu, ketuk **Copy the address** (Salin alamat).
4. Di iPhone, buka **Pengaturan → Wi-Fi**, lalu ketuk ikon “i” di samping jaringan Anda.
5. Di bagian paling bawah, buka **Konfigurasi Proxy**, pilih **Otomatis**, tempel alamat tadi ke **URL**, lalu ketuk **Simpan**.
6. Kembali ke halaman di ponsel lalu ketuk **Check** (Periksa).

**Perlu diketahui:** panggilan, permainan, surel, dan beberapa aplikasi pesan berjalan langsung tanpa melalui komputer (Telegram punya tombol sendiri di halaman yang sama). Hingga 8 perangkat dapat terhubung sekaligus. Jika komputer mati atau kehilangan koneksi selama sekitar satu setengah menit, iPhone diam-diam kembali ke internet langsung. **Setelah selesai, kembalikan Konfigurasi Proxy ke Mati** agar situs tidak tersendat saat komputer mati.

<div class="caution" role="note"><p>Jika komputer memakai server gratis, server itu dijalankan oleh orang lain dan mereka dapat melihat situs yang Anda buka. Jangan masukkan kata sandi atau buka situs bank lewat server ini.</p></div>

Info selengkapnya: [Hubungkan iPhone: tiga cara](phone-iphone.id.md#2-tanpa-aplikasi-melalui-wi-fi-ini).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Tidak berhasil?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Coba cara berikutnya</button>
    <button type="button" class="station iphone-prev" hidden>Cara sebelumnya</button>
    <a class="iphone-alt-link" href="it-does-not-work.id.html" hidden>Buka panduan bantuan</a>
  </div>
</div>
</section>

<section class="iphone-way" id="home-gateway" data-short="gerbang rumah" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Paling cocok untuk Anda</span></p>

## Gerbang rumah (semua aplikasi, tanpa aplikasi di iPhone)

Cara ini untuk komputer Linux yang terus menyala di rumah dan terhubung ke router lewat kabel Ethernet (NAS, Raspberry Pi, atau komputer mini dengan Docker; lihat [persyaratan](home-gateway.id.md#apakah-ini-cocok-untuk-saya)). Wi-Fi pada komputer Linux tidak berfungsi untuk ini, dan Docker di Windows serta Mac tidak dapat memberi kontainer alamat sendiri di jaringan rumah. Tidak ada yang diinstal di iPhone, dan seluruh lalu lintas IPv4 semua aplikasi melewati gerbang saat Anda memakai Wi-Fi rumah (matikan IPv6 di router agar lalu lintas tidak keluar langsung tanpa melaluinya).

1. Unduh [compose.gateway.yml](../../compose.gateway.yml) ke satu folder di mesin Linux Anda.
2. Buat file `.env` di sebelahnya menggunakan nilai dari `ip route` (apit nilai dengan tanda kutip tunggal):

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   Punya kunci atau langganan sendiri? Masukkan ke `PW_VPN_KEY='...'` dan hapus `PW_VPN_STRANGERS`.
3. Jalankan kontainer: `docker compose -f compose.gateway.yml up -d`.
4. Tunggu sampai `docker compose -f compose.gateway.yml ps` menampilkan `healthy`.
5. Tampilkan angka persisnya untuk iPhone Anda:

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

   Jika router Anda membagikan IPv6, matikan IPv6 di setelan router terlebih dahulu; jika tidak, sebagian lalu lintas tidak akan melewati VPN.

6. Di iPhone, buka **Pengaturan → Wi-Fi** dan ketuk ikon “i” di samping jaringan rumah Anda. Buka **Konfigurasi IP**, pilih **Manual**, masukkan **Alamat IP**, **Masker Subnet**, dan **Router** dari keluaran di atas, lalu ketuk **Simpan**. Kemudian buka **Konfigurasi DNS**, pilih **Manual**, hapus entri DNS lama, tambahkan alamat **DNS** dari keluaran tadi, lalu ketuk **Simpan**.

Saat Anda keluar rumah atau ingin internet normal kembali, kembalikan **Konfigurasi IP** dan **Konfigurasi DNS** ke **Otomatis**. Jika tidak ada server VPN yang merespons, lalu lintas IPv4 berhenti alih-alih keluar langsung (dengan IPv6 dimatikan di router, tidak ada yang keluar langsung).

<div class="caution" role="note"><p>Dengan <code>PW_VPN_STRANGERS='yes'</code>, server dijalankan oleh orang lain dan mereka dapat melihat situs yang Anda buka (bank, layanan pembayaran, akun penjual, dan layanan negara dari daftar kami keluar langsung kecuali fitur menyembunyikan alamat aktif). Jangan masukkan kata sandi atau buka situs bank lewat server gratis.</p></div>

Info selengkapnya: [VPN untuk seluruh rumah: konsol, TV, iPhone](home-gateway.id.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Tidak berhasil?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Coba cara berikutnya</button>
    <button type="button" class="station iphone-prev" hidden>Cara sebelumnya</button>
    <a class="iphone-alt-link" href="it-does-not-work.id.html" hidden>Buka panduan bantuan</a>
  </div>
</div>
</section>
</div>
</div>

<section class="iphone-auto" id="turn-on-by-itself" markdown="1">

## Menyala sendiri

Anda dapat mengatur iPhone agar menyalakan VPN saat aplikasi pilihan dibuka dengan memakai aplikasi **Pintasan** dari Apple dan **Karing**. Hubungkan secara manual di dalam Karing minimal satu kali terlebih dahulu agar iOS menyimpan konfigurasi VPN.

1. Buka aplikasi **Pintasan** di iPhone, lalu masuk ke tab **Automasi** di bagian bawah.
2. Ketuk **+** untuk membuat automasi baru, lalu pilih **Aplikasi**.
3. Pilih aplikasi yang Anda inginkan, biarkan **Dibuka** tetap tercentang, pilih **Jalankan Segera**, lalu ketuk **Berikutnya**.
4. Ketuk **Automasi Kosong Baru**, cari **Karing**, tambahkan tindakan sakelar VPN-nya, lalu atur sakelar **ON** ke aktif.
5. Ketuk **Selesai**. Kini saat aplikasi itu dibuka, Karing akan diminta terhubung. Untuk mematikan VPN saat keluar dari aplikasi, buat automasi kedua dengan **Ditutup** dan sakelar yang sama diatur ke mati.

**Tetap terhubung sepanjang waktu (Hubungkan Sesuai Permintaan):** Karing juga mendukung **Hubungkan Sesuai Permintaan** iOS. Buka **Pengaturan → VPN**, ketuk ikon “i” di samping **Karing**, lalu aktifkan **Hubungkan Sesuai Permintaan** (atau **Always keep connected** di dalam Karing).

**Tentang Hiddify:** Hiddify tidak menyediakan tindakan Pintasan iOS untuk menyalakan VPN saat aplikasi dibuka, karena tunnel iOS-nya dimulai dari dalam aplikasi (setelannya hanya menyertakan **Always-on VPN** untuk menyambung ulang setelah terputus). Jika ingin VPN menyala saat Anda membuka aplikasi tertentu, gunakan **Karing**. Perlu diketahui bahwa di sebagian versi iOS, sakelar Pintasan milik Karing bisa gagal memperbarui status: jika itu terjadi, nyalakan perisai langsung di dalam Karing.

</section>

Panduan iPhone lainnya: [kelima aplikasi gratis](iphone-apps.id.md) · [iPhone lama (iOS 12–14)](iphone-old.id.md) · [nyala otomatis di Wi-Fi atau per aplikasi](iphone-auto-vpn.id.md) · [lewati VPN untuk satu aplikasi](iphone-exclude-app.id.md) · [bermasalah setelah pembaruan iOS](iphone-after-update.id.md) · [DNS terenkripsi dan proxy Wi-Fi](iphone-dns-proxy.id.md).

Ada yang tidak berfungsi? Tanyakan kepada AI atau hubungi proyek melalui [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
