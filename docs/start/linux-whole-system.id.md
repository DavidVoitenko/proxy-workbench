---
layout: guide
lang: id
title: "Arahkan seluruh Linux melalui satu alamat"
description: "Rute seluruh sistem Linux melalui satu alamat proxy atau server dengan uji coba dan pemeriksaan."
entrance: expert
order: 36
---

# Arahkan seluruh Linux melalui satu alamat

[English](linux-whole-system.md)

Setelan proxy di peramban membiarkan alat terminal, layanan latar belakang, dan banyak aplikasi Linux berjalan langsung. Anda dapat mengarahkan seluruh sistem Linux melalui satu alamat dengan perintah siap pakai dan pemeriksaan.

Perlindungan penuh (`--device --kill-switch`) berjalan sebagai root dan memerlukan kernel Linux 5.12 atau lebih baru (serta `systemd` untuk mulai otomatis). Setiap pengguna menyimpan kunci terpisah, jadi tetap pakai `sudo` di setiap langkah.

1. Pasang komponen Mihomo untuk root: `sudo proxy-workbench unblock install`.
2. Simpan alamat Anda (proxy seperti `socks5://user:pass@host:port`, `http://...`, atau tautan server seperti `vless://...`, `wireguard://...`): `sudo proxy-workbench unblock add`, tempel baris tersebut, lalu tekan Ctrl+D. Untuk proxy `host:port` biasa tanpa skema, tambahkan `--kind socks5` atau `--kind http`.
3. Mulai dengan uji coba lima menit terlebih dahulu agar semuanya kembali sendiri jika akses terputus:

   ```sh
   sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5
   ```

   Melalui SSH, aplikasi menemukan dan menjaga port SSH tetap dapat diakses. Jika port tidak terdeteksi, tambahkan `--open-port 22`. Setelah diperiksa, hapus `--try-minutes 5` (atau ganti `--own` menjadi `--auto --agree` untuk server publik).
4. Di terminal kedua, periksa status dan alamat keluar yang terlihat:

   ```sh
   sudo proxy-workbench unblock status
   curl -s https://www.cloudflare.com/cdn-cgi/trace | grep -E '^(ip|loc)='
   ```

5. Putuskan koneksi dengan `Ctrl+C` atau `sudo proxy-workbench unblock down`. Untuk mulai otomatis bersama Linux:

   ```sh
   sudo proxy-workbench unblock service --device --own --kill-switch | sudo tee /etc/systemd/system/proxy-workbench-vpn.service
   sudo systemctl daemon-reload
   sudo systemctl enable --now proxy-workbench-vpn.service
   ```

Di Linux desktop dengan jendela grafis, aktifkan saja **Internet → All ways and settings → Entire computer** (Semua cara dan setelan → Seluruh komputer) (memerlukan `polkit`/`pkexec`; lihat [Pilih apa yang melewati VPN](whole-computer.id.md)).

## Jika tidak berhasil

- **VPN lain (WireGuard, Tailscale) sedang aktif.** `--device` menolak agar terowongan itu tetap utuh; matikan terlebih dahulu atau masuk lewat SSH langsung.
- **Root mengatakan tidak ada kunci.** Menjalankan `add` tanpa `sudo` menyimpan kunci ke pengguna biasa Anda; jalankan `sudo proxy-workbench unblock add`.
- **Port layanan masuk harus tetap terbuka.** Tambahkan `--open-port PORT` (TCP di host itu sendiri; kontainer Docker tetap diblokir oleh kill switch).
- **Detail selengkapnya.** Lihat [Server Linux tanpa layar](../vpn/linux-server.md).

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
