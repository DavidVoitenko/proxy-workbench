---
layout: guide
lang: id
title: "Ekstensi peramban dengan satu tombol"
description: "Muat ekstensi di Chrome, Edge, Brave, Opera, atau Firefox untuk mengarahkan hanya peramban ini melalui proxy gratis terverifikasi, proxy Anda sendiri, atau gerbang lokal."
entrance: open
order: 12
---

# Ekstensi peramban dengan satu tombol

[English](extension.md)

Ekstensi ini untuk komputer tempat tidak ada aplikasi yang boleh dipasang. Ekstensi hanya mengubah alamat untuk peramban ini dan tidak memerlukan hak administrator.

**Tombol yang Anda perlukan: Hubungkan**

## Unduh arsip

- Untuk Chrome, Edge, Brave, dan Opera: [proxy-workbench-extension-chrome.zip](https://proxyworkbench.com/assets/extension/proxy-workbench-extension-chrome.zip)
- Untuk Firefox 109 atau lebih baru: [proxy-workbench-extension-firefox.zip](https://proxyworkbench.com/assets/extension/proxy-workbench-extension-firefox.zip)

Ekstensi ini belum ada di toko peramban, jadi Anda memuatnya secara manual. Anda tidak memerlukan Python atau program lain. Jika unduhan tidak dimulai, ambil file yang sama [dari GitHub](https://github.com/DavidVoitenko/proxy-workbench/tree/main/docs/assets/extension).

## Pasang di Chrome, Edge, Brave, dan Opera

1. Ekstrak arsip ke folder yang tidak akan dipindah, misalnya di folder dokumen Anda. Peramban membaca ekstensi dari sana, jadi jangan hapus atau pindahkan folder tersebut.
2. Buka halaman ekstensi: `chrome://extensions`, `edge://extensions`, `brave://extensions`, atau `opera://extensions`.
3. Aktifkan **Developer mode**.
4. Klik **Load unpacked**, lalu pilih folder yang berisi `manifest.json`.
5. Sematkan Proxy Workbench ke bilah alat.

Versi baru tidak datang sendiri. Unduh arsip lagi, ganti file di folder yang sama, lalu klik panah melingkar pada kartu ekstensi.

### Peramban desktop lainnya

| Peramban | Yang Anda perlukan |
| --- | --- |
| Edge | Arsip Chrome, mode pengembang di `edge://extensions`. |
| Opera | Arsip Chrome, `opera://extensions`. Periksa akses ke situs yang Anda perlukan. VPN atau alat proxy bawaan dapat menghalangi kontrol proxy. |
| Brave | Arsip Chrome, `brave://extensions`. Periksa ekstensi mana yang mengontrol proxy. |
| Yandex Browser | Coba arsip Chrome di `browser://extensions` jika pemuatan folder tersedia. |
| Vivaldi | Arsip Chrome, `vivaldi://extensions`. |
| Safari | Kedua arsip tidak cocok. Safari memerlukan build terpisah dengan cara kontrol jaringan yang berbeda dan tanda tangan Apple. |

Varian Chrome memerlukan Manifest V3 dan izin untuk mengontrol proxy. Masuk dengan kata sandi memerlukan Chrome 108 atau peramban yang kompatibel dengan `webRequestAuthProvider`. Biarkan perlindungan peramban dan administrator tetap aktif jika mencegah hal ini.

## Pasang di Firefox

1. Ekstrak arsip ke sebuah folder.
2. Buka `about:debugging#/runtime/this-firefox`.
3. Klik **Load Temporary Add-on**, lalu pilih `manifest.json` dari folder itu.

Firefox hanya menyimpan pengaya yang dimuat dengan cara ini sampai Anda menutup peramban. Setiap kali membuka ulang, muat `manifest.json` lagi. Ini tetap begitu sampai ekstensi tersedia di toko.

## Cara menggunakannya

1. Klik ikon ekstensi dan pilih sumber:
   - **Gratis terverifikasi**: proxy HTTP dan SOCKS5 yang diperiksa setiap tiga jam oleh GitHub Actions untuk proyek ini, dengan cadangan mirror.
   - **Proxy Anda**: host, port, serta login dan kata sandi opsional. Untuk proxy dengan login, klik **Izinkan masuk ke proxy**.
   - **Gerbang**: Proxy Workbench yang berjalan di komputer ini (bawaannya `127.0.0.1:8899`).
2. Untuk proxy gratis, pilih **Negara** (awalnya **Tercepat**), lalu klik **Hubungkan**.
3. Sebelum proxy gratis pertama digunakan, ekstensi menampilkan peringatan. Baca, lalu klik **Mengerti, hubungkan**.
4. Ekstensi memeriksa kandidat secara berurutan, hingga 12 alamat dengan batas 6 detik masing-masing, dan menampilkan progres: **Memeriksa proxy 3 dari 12**.
5. Saat lencana menampilkan **ON**, buka situs Anda. Setelah selesai, klik **Putuskan**.

## Situs mana yang melewati proxy

**Semua situs** adalah pilihan bawaan. Localhost, alamat privat, dan entri di **Lewati proxy** terhubung langsung. Aturan domain mencakup subdomain.

**Saat Anda memilih situs, daftar, atau tab, lalu lintas lain terhubung langsung tanpa perlindungan proxy ini.** Gambar dan video mungkin memakai domain lain. Pemeriksaan koneksi tetap memakai proxy. Di Chrome, ini mencakup semua permintaan HTTPS ke `www.gstatic.com` karena peramban menyembunyikan jalur halaman.

1. Buka halaman web biasa, lalu klik ikon ekstensi. Pilih **Hanya situs ini** untuk mengarahkan domain yang tampil di setiap tab. Di Chrome, `activeTab` mengizinkan ekstensi membaca alamat halaman saat ini ketika Anda membuka jendela ekstensi.
2. Di Firefox, **Hanya tab ini** mengikuti navigasi di tab itu. Tab lain dan permintaan tanpa ID tab terhubung langsung.
3. Periksa pilihan Anda, klik **Hubungkan**, lalu muat ulang halaman. Klik pilihan sekali lagi sebelum terhubung untuk membatalkannya. **Putuskan** mengembalikan setelan peramban sebelumnya. Menutup tab yang dipilih juga memutus proxy.
4. Untuk daftar tersimpan, buka **Pengaturan → Hanya situs dalam daftar**. Pilih **Video**, **AI**, **Media sosial**, atau layanan tertentu. Tambahkan domain Anda sendiri satu per baris, lalu klik **Simpan**. Perubahan berlaku pada koneksi berikutnya. Untuk kembali normal, pilih **Semua situs** dan periksa pengecualiannya.

## Pindahkan aturan dari SwitchyOmega atau ZeroOmega

1. Di ekstensi lama, pilih "Import/Export -> Make backup". Simpan file ini secara pribadi.
2. Di Proxy Workbench, pilih **Pengaturan → Impor aturan**, lalu pilih file `.bak` (JSON skema 2) atau daftar AutoProxy UTF-8 atau Base64. Batasnya adalah 1 MiB, 256 profil, dan 4096 aturan termasuk daftar yang ada.
3. Periksa mode yang diusulkan, domain proxy, dan pengecualian. Entri yang dilewati menampilkan nomor baris atau nomor profil dan aturan seperti `#2/3`. Domain sederhana, termasuk `*.example.org`, `||example.org^`, dan pengecualian seperti `@@||example.org^`, didukung. Domain dari berbagai profil semuanya memakai satu proxy yang dipilih. Jalur, pola rumit, server, kata sandi, langganan, dan skrip tidak ikut diimpor.
4. Klik **Tambah ke daftar**, periksa kolomnya, lalu klik **Simpan**. Menambahkan domain proxy akan memilih **Hanya situs dalam daftar**. Entri lama tetap ada. **Batal** di pratinjau membiarkan semuanya tidak berubah. Setelah disimpan, hapus baris yang ditambahkan dan kembalikan mode lama untuk membatalkan perubahan.

## Gunakan proxy Workbench di Omega

Cadangkan Omega terlebih dahulu. Di aplikasi komputer, periksa alamat dan port gerbang HTTP yang sedang berjalan. Di SwitchyOmega atau ZeroOmega, buat profil "Proxy", masukkan HTTP, `127.0.0.1`, dan port tersebut, terapkan perubahan, lalu pilih profil itu. Hanya satu ekstensi yang boleh mengontrol proxy.

Untuk ZeroOmega, Anda dapat [mengunduh profil gerbang](../gateway/omega-profile.md#download-from-desktop) di bawah "Gateway -> Developer tools -> ZeroOmega". Pilih untuk mempertahankan setelan yang ada, periksa perubahannya, lalu muat file baru melalui "Import/Export -> Restore from file". Pemulihan mengganti setelan. Untuk kembali, pulihkan cadangan asli dan pilih profil sebelumnya.

## Kata sandi proxy di Chrome

Di bawah **Proxy Anda**, pilih HTTP, lalu masukkan host, port, login, dan kata sandi. Klik **Izinkan masuk ke proxy**. Akses ke semua situs memungkinkan peramban melaporkan permintaan login proxy untuk tujuan mana pun. Ekstensi hanya merespons host dan port proxy yang dipilih, satu kali per permintaan. Periksa data Anda jika ditolak. Chrome tidak mendukung metode login ini untuk SOCKS5.

Profil peramban menyimpan data ini. Agar kata sandi tetap berada di aplikasi komputer, gunakan **Gerbang** dengan port lokal privat yang tidak memerlukan kata sandi. Jaga port itu agar tetap tertutup bagi perangkat lain.

## Yang terlihat oleh situs

Buka **Yang terlihat oleh situs** untuk melihat zona waktu dan bahasa peramban. Ekstensi tidak mengubahnya. **Periksa IP dan WebRTC** menghubungi `api64.ipify.org`. Layanan ini melihat IP permintaan halaman ekstensi. Dalam mode situs, daftar, atau tab, permintaan ini dapat terhubung langsung, sehingga halaman yang dipilih dapat menampilkan alamat berbeda.

Pemeriksaan WebRTC mencari alamat lokal tanpa server eksternal. Peramban mungkin menampilkan nama `.local` atau menyembunyikan alamat. Hasil kosong tidak menjamin perlindungan. **Batasi WebRTC saat terhubung** mengontrol setelan peramban untuk semua tab. Hapus centang untuk mencabut batasan ekstensi.

## Yang perlu diketahui

- **Hanya peramban ini.** Ekstensi tidak mengubah seluruh komputer dan bukan VPN sistem. Program lain terhubung langsung.
- **Server orang asing.** Proxy gratis milik orang asing. Pemiliknya melihat situs yang Anda buka. Jangan masukkan kata sandi atau membuka bank melaluinya.
- **Hanya HTTPS.** Hanya `https://` dan `wss://` yang melewati proxy gratis. Halaman `http://` biasa di situs pilihan diblokir.
- **WebRTC.** Dengan kotak centang aktif, ekstensi menyetel `webRTCIPHandlingPolicy` ke `disable_non_proxied_udp` jika peramban mengizinkannya. Jika kebijakan peramban memblokir setelan ini, WebRTC masih bisa menampilkan alamat asli Anda.
- **Label negara.** File `proxies.txt` biasa tidak memiliki label negara di setiap baris. Saat metadata hanya memuat jumlah per negara, ekstensi menyatakannya secara jujur.
- **Penyimpanan lokal.** Setelan dan aturan tetap di peramban. Daftar dan pemeriksaan memakai layanan eksternal.

## Jika tidak berhasil

- **Developer mode tidak dapat diaktifkan.** Pengelola komputer ini melarangnya, jadi ekstensi tidak dapat dimuat di sini.
- **Proxy yang berfungsi tidak ditemukan.** Ekstensi telah mencoba hingga 12 alamat dan mematikan proxy. Coba negara lain, klik **Perbarui daftar**, atau coba lagi nanti.
- **Tidak dapat memuat daftar proxy dari GitHub atau mirror-nya.** Jaringan ini memblokir GitHub dan mirror-nya. Gunakan **Proxy Anda** atau **Gerbang**.
- **Proxy mati saat digunakan.** Untuk proxy gratis, ekstensi mencoba kandidat berikutnya dan memperbarui lencana (`...` saat mencari, `ON` saat terhubung, `X` saat gagal). Proxy Anda sendiri dan gerbang lokal tidak pernah beralih ke server orang asing.
- **Bank atau situs lokal gagal.** Tambahkan domainnya ke **Lewati proxy**, lalu klik **Simpan**.
- **Proxy Anda sendiri dengan kata sandi gagal.** Periksa login dan kata sandi, lalu klik **Izinkan masuk ke proxy**.
- **Anda memerlukan VPN untuk seluruh komputer.** Gunakan aplikasi desktop Proxy Workbench: [Buka situs yang diblokir dengan satu tombol](connect.id.md).

## Bangun sendiri

Arsip dibuat dari folder [extensions/browser](https://github.com/DavidVoitenko/proxy-workbench/tree/main/extensions/browser). Jika Anda ingin membangunnya sendiri, ambil kode sumber lalu jalankan perintah ini dengan Python 3.11 atau lebih baru. Jika arsip belum memiliki tombol baru, bangun dari kode sumber terbaru.

```sh
python3 packaging/build_extension.py --target all --out dist/extension --unpack
```

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
