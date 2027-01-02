---
layout: guide
lang: id
title: "Siapkan file router untuk server VPN Anda sendiri"
description: "Buat profil WireGuard untuk enam keluarga router atau profil VLESS untuk OpenClash. Periksa file secara luring dan simpan jalan kembali."
entrance: open
order: 34.1
---

# Siapkan file router untuk server VPN Anda sendiri

[English](home-router.md)

Anda memerlukan [server sendiri](own-server.id.md) dan profil klien terpisah untuk router. Jangan gunakan profil WireGuard yang sama di ponsel secara bersamaan. Jangan masukkan daftar publik gratis ke router. Perintah ini menerima satu file lokal dan tidak bisa memverifikasi siapa pemilik servernya.

## Siapkan file

1. **Simpan cadangan di komputer Anda terlebih dahulu.** Catat DNS, rute, aturan perangkat, dan setelan VPN saat ini. Gunakan koneksi kabel ke router selama pengujian. Pakai nama profil baru.
2. Di Linux atau macOS yang sudah terpasang Proxy Workbench, simpan profil pribadi Anda sebagai `input.conf` di folder lokal pribadi. Batasnya adalah 16 KiB. Gunakan file biasa dan jangan tulis kunci di baris perintah.
3. Pilih satu nama dari kolom pertama di bawah. Misalnya, untuk Keenetic jalankan:

   ```sh
   chmod 600 input.conf
   python -m proxy_workbench.vpn.home_router --own-server keenetic input.conf router-kit
   ```

4. Buka `router-kit/steps.txt` sebelum mengimpor. Program memeriksa profil secara luring, menulis file impor dengan izin `0600`, dan tidak mengubah router. Pilih folder baru setiap kali. Jaga kerahasiaan folder dan cadangannya.

WireGuard memerlukan file klien standar dengan satu antarmuka, satu peer, satu alamat IPv4, dan `AllowedIPs = 0.0.0.0/0`. Jika Anda menyertakan alamat IPv6, tambahkan `::/0` bersamanya. Profil khusus IPv4 juga boleh mencantumkan `::/0` agar lalu lintas IPv6 tidak keluar melewati terowongan. Skrip, domain pencarian, AmneziaWG, dan rute yang tumpang tindih akan ditolak. Program menulis `home.conf` yang bersih dan memeriksanya ulang. Pastikan model Anda mendukung IPv6, DNS, dan kolom tambahan sebelum mengimpor.

VLESS ditujukan untuk `openwrt` dengan [OpenClash](https://github.com/vernesong/OpenClash) dan inti Mihomo yang kompatibel. Simpan satu tautan VLESS dengan pemeriksaan sertifikat TLS atau Reality di file masukan. Perintah menghasilkan `home.yaml`. Di OpenClash, gunakan **Config Manage → Upload**. Periksa setelan perutean dan DNS sebelum mengaktifkannya. Ini paket terpisah untuk OpenWrt. Tidak ada target lain di tabel yang menerima VLESS pada perintah ini.

## Tempat mengimpor WireGuard

Gunakan panduan produsen untuk model Anda. Jika klien atau opsi impor yang disebutkan tidak ada, berhenti di sini.

| Nama | Impor dan perutean |
| --- | --- |
| `openwrt` | [OpenWrt](https://openwrt.org/docs/guide-user/services/vpn/wireguard/client) dengan [LuCI WireGuard](https://github.com/openwrt/luci/blob/master/protocols/luci-proto-wireguard/htdocs/luci-static/resources/protocol/wireguard.js). Di Network → Interfaces, tambahkan antarmuka WireGuard VPN bernama `pwhome`. Gunakan Load configuration. Periksa zona firewall, penerusan, dan Route Allowed IPs. Rute bawaan dapat memengaruhi seluruh rumah. |
| `keenetic` | [KeeneticOS](https://support.keenetic.com/peak/kn-2710/en/16937-wireguard-vpn.html) dengan WireGuard. Di Other connections → WireGuard, pilih Import from a file. Periksa [akses internet lewat terowongan](https://support.keenetic.com/peak/kn-2710/en/21424-internet-access-through-a-wireguard-vpn-tunnel.html) dan prioritas koneksi. |
| `mikrotik` | [RouterOS](https://manual.mikrotik.com/docs/virtual-private-networks/wireguard/) dengan `wg-import config-file`. Unggah `home.conf` di Files, lalu jalankan perintah impor di `steps.txt`. Hapus file yang diunggah setelah impor. Periksa alamat antarmuka, rute, firewall, dan source NAT. Impor saja belum mengarahkan TV. |
| `asus-merlin` | [Asuswrt-Merlin](https://www.asuswrt-merlin.net/changelog) dengan WireGuard Client. Di VPN → VPN Client, pilih WireGuard, impor file, lalu atur aturan perangkat di VPN Director. |
| `gl-inet` | [GL.iNet firmware 4](https://docs.gl-inet.com/router/en/4/interface_guide/wireguard_client/). Di VPN → WireGuard Client, tambahkan profil secara manual lalu unggah file. Pilih profil dan perangkat di VPN Dashboard. |
| `fritzbox` | [FRITZ!OS dengan impor WireGuard penyedia VPN](https://fritz.com/en/apps/knowledge-base/FRITZ-Box-7590/3688_Setting-up-a-WireGuard-connection-to-a-VPN-provider-in-the-FRITZ-Box/). Di Internet → Permit Access → VPN (WireGuard), tambahkan koneksi jaringan. Pilih konfigurasi yang ada untuk sisi jarak jauh lalu impor file. Periksa perangkat mana yang akan memakainya. |

## Periksa dan kembalikan

Sebelum mengaktifkan, periksa DNS, IPv6, dan opsi untuk memblokir lalu lintas saat terowongan terputus. Jika tidak, router bisa mengirim lalu lintas secara langsung. Jika memungkinkan, mulai dengan satu perangkat. [Periksa alamatnya](check-connection.id.md) dan pastikan halaman baru berhenti dimuat saat Anda memutuskan server VPN.

Untuk mengembalikan, hapus aturan perangkat baru Anda, matikan lalu hapus profil baru, kemudian pulihkan rute, firewall, dan DNS asli. Untuk OpenWrt, `ifdown pwhome` hanya menghentikan antarmuka yang Anda buat dengan nama itu. Untuk OpenClash, hentikan lalu kembalikan file dan mode sebelumnya. Di MikroTik, periksa nama antarmuka sebelum menonaktifkannya. Memulihkan cadangan penuh juga membatalkan perubahan berikutnya dan memulai ulang router. Baca langkah terpisah di `steps.txt` lebih dulu.

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
