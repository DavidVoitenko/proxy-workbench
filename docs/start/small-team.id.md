---
layout: guide
lang: id
title: "Kantor kecil, staf yang keluar, dan profil klien"
description: "Bagikan akses hingga sepuluh orang, cabut saat seseorang keluar, dan pisahkan akun klien agensi."
entrance: expert
order: 34
---

# Kantor kecil, staf yang keluar, dan profil klien

[English](small-team.md)

Anda mengelola tim kecil atau agensi dan perlu mengundang hingga sepuluh orang, memutus akses saat seseorang keluar, serta memisahkan akun klien.

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis dalam bahasa Inggris, dengan artinya dalam tanda kurung.

1. Siapkan server tepercaya terlebih dahulu. Periksa lisensi dan aturan tempat kerja ([Bolehkah memakai Proxy Workbench di tempat kerja?](use-at-work.id.md)). Gunakan [server Anda sendiri](own-server.id.md) atau proxy berbayar milik tim, jangan pernah memakai server gratis milik orang lain untuk data kerja.
2. Undang hingga sepuluh orang dengan batas dan masa berlaku. Di **Internet → All ways and settings → For experienced people → Share my internet** (Internet → Semua cara dan setelan → Untuk pengguna berpengalaman → Bagikan internet saya), atur jumlah tamu (hingga 20), lalu lintas harian per orang, dan jumlah hari (1 sampai 365), tinjau port yang terbuka, lalu kirim undangan masing-masing ([Beri akses ke orang lain](../vpn/access-for-others.md)). Situs yang dibuka tamu akan melihat alamat IP Anda. Untuk langganan pribadi per perangkat (hingga 32 izin aktif, 60 detik sampai 90 hari), gunakan [Izin perangkat](../vpn/vpn-grants.md). Untuk akses API v1 baca-saja ke pool atau koleksi, gunakan [Akses tim](../gateway/team-access.md).
3. Cabut akses saat seseorang keluar. Di **Share my internet** (Bagikan internet saya), tekan **Turn off** (Matikan) pada baris orang tersebut agar yang lain tetap bekerja (tamu Hysteria 2 mungkin perlu terhubung ulang). Untuk langganan perangkat, buka **Sources → Manage device access** (Sumber → Kelola akses perangkat) lalu pilih **Revoke access** (Cabut akses), atau jalankan `vpn-grants revoke`. Untuk kunci API, jalankan `team-access revoke --key-id <ID>`.
4. Ganti kunci statis yang dibagikan. Mencabut langganan menghentikan unduhan berikutnya, tetapi tidak dapat menghapus kunci server statis yang sudah tersimpan di perangkat lama. Ganti kunci itu di server Anda.
5. Pisahkan akun klien agensi (dengan izin klien). Simpan proxy khusus tiap klien di **My proxies** (Proxy saya), atau buat satu port TCP lokal per klien di **Rotating Gateway → Group ports** ([Port grup](../gateway/group-ports.md)).
6. Kaitkan tiap port klien ke profil perambannya sendiri. Ekspor port untuk ekstensi peramban ([Grup peramban](../gateway/browser-groups.md)) atau kirim ke profil terpisah dengan **To an antidetect browser** (Ke peramban antidetect; [Peramban antidetect](../gateway/antidetect.md)).

## Jika tidak berhasil

Jika penyedia Anda memblokir berbagi koneksi masuk, pertimbangkan [server Anda sendiri](own-server.id.md). Port grup mulai dalam keadaan mati setelah aplikasi dimulai ulang, jadi aktifkan lagi saat diperlukan. Jika mantan rekan tim masih bisa terhubung, pastikan tidak ada kunci statis terpisah yang disalin ke perangkatnya.

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
