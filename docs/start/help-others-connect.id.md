---
layout: guide
lang: id
title: "Bantu orang lain terhubung ke internet"
description: "Jalankan pembantu Snowflake untuk Tor dari Proxy Workbench dengan batas harian dan jam aktif."
entrance: expert
order: 33.5
---

# Bantu orang lain terhubung ke internet

[English](help-others-connect.md)

Internet Anda terbuka dan Anda ingin membantu orang di jaringan terbatas menjangkau Tor tanpa membuat situs web melihat alamat IP Anda.

1. Instal `snowflake-proxy` dari Tor Project. Ikuti [panduan pemasangan mandiri Snowflake](https://community.torproject.org/relay/setup/snowflake/). Jika lebih suka tidak menginstal program terpisah, Anda bisa memakai ekstensi browser dari [Snowflake](https://snowflake.torproject.org/). Langkah selanjutnya ditujukan untuk program mandiri.
2. Buka halaman pembantu di Proxy Workbench. Masuk ke **Internet → Semua cara dan setelan → Untuk pengguna berpengalaman → Log dan alat lainnya → Bantu orang lain**.
3. Pilih file programnya. Jika Proxy Workbench tidak menemukan `snowflake-proxy` secara otomatis, tekan **Pilih…** lalu pilih filenya.
4. Atur batasan. Isi **Jumlah orang bersamaan** dari 1 sampai 100, batas opsional **Lalu lintas per hari, MB**, dan jam lokal opsional (**Dari jam** dan **Sampai jam**). Biarkan kotak baterai dan jaringan berbasis kuota tidak dicentang agar dijeda otomatis.
5. Tinjau peringatan lalu aktifkan. Tekan **Lihat yang akan berubah**, baca peringatannya (orang yang Anda bantu dan Tor Project melihat alamat IP Anda; situs web melihat server keluar Tor; unggahan mungkin melambat), centang **Saya sudah membaca ini dan ingin membantu**, lalu tekan **Mulai membantu**.
6. Hentikan atau ubah batasan kapan saja. Tekan **Berhenti membantu** untuk menjeda dan mengubah setelan. Untuk membantu teman secara langsung atau meneruskan aplikasi tanpa internet, lihat [Bagikan internet dengan orang terdekat](help-relatives.id.md) dan [Teruskan aplikasi tanpa internet](without-internet.id.md).

## Jika tidak berhasil

Pastikan Anda memilih file program `snowflake-proxy` yang sebenarnya. Isi kedua kolom waktu atau kosongkan keduanya untuk bantuan sepanjang waktu. NAT ketat atau firewall dapat memblokir relai; lihat opsi lain di [Beri akses ke orang lain](../vpn/access-for-others.md).

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
