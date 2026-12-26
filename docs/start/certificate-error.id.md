---
layout: guide
lang: id
title: "Error sertifikat: gangguan atau jaringan normal?"
description: "Apa yang perlu diperiksa saat browser memperingatkan tentang sertifikat, agar Anda bisa membedakan pemalsuan dari masalah jam, Wi-Fi, atau jaringan kantor."
entrance: both
order: 2.5
---

# Error sertifikat: gangguan atau jaringan normal?

[English](certificate-error.md)

Browser Anda memperingatkan tentang sertifikat situs atau menyatakan koneksi tidak pribadi, dan Anda perlu tahu apakah aman untuk melanjutkan.

1. Berhenti dan jangan klik lanjut. Jangan pernah memasukkan kata sandi, detail kartu, atau kode di halaman dengan peringatan sertifikat.
2. Periksa tanggal dan waktu perangkat Anda. Jam atau zona waktu yang salah membuat sertifikat yang sah tampak kedaluwarsa atau belum berlaku ([bantuan Chrome](https://support.google.com/chrome/answer/6098869), [bantuan Firefox](https://support.mozilla.org/kb/troubleshoot-security-error-codes-secure-websites)). Aktifkan waktu otomatis lalu muat ulang halaman.
3. Periksa Wi-Fi publik dan server milik orang lain. Di hotel atau kafe, selesaikan halaman masuk jaringan terlebih dulu. Jika server gratis atau proxy sedang aktif, putuskan atau ganti server. Baca tentang [pemeriksaan sertifikat](../vpn/certificate-errors.md) dan cara aplikasi menangani server publik ([Perlindungan dari server milik orang lain](../vpn/strangers-servers.md)).
4. Periksa apakah ada jaringan kantor atau pemindai HTTPS antivirus. Buka detail peringatan untuk melihat penerbit sertifikat dan tanyakan kepada administrator TI Anda. Untuk menguji layanan HTTPS internal Anda sendiri di Proxy Workbench, setujui hanya sertifikat root yang telah diverifikasi SHA-256 dari administrator untuk satu situs tersebut ([CA korporat untuk satu layanan](../gateway/personal-ca.md), [CA korporat](../gateway/corporate-ca.md)).
5. Wajar jika muncul satu peringatan lokal saat transfer Wi-Fi luring. Saat menerima aplikasi dengan [Bagikan aplikasi tanpa internet](without-internet.id.md), browser memperingatkan karena halaman dikirim dari perangkat orang lain. Gunakan hanya kode QR yang ditunjukkan orang yang Anda percaya. Periksa alamat di layar mereka sebelum memasukkan angka.
6. Periksa apakah hanya satu situs yang gagal di berbagai jaringan. Jika situs HTTPS lain terbuka normal, pemilik situs mungkin memiliki sertifikat yang kedaluwarsa atau salah dikonfigurasi.

## Jika tidak berhasil atau Anda sudah terlanjur lanjut

Putuskan koneksi dari server milik orang lain dan beralih ke koneksi normal atau [server sendiri](own-server.id.md). Jika Anda sudah memasukkan kata sandi atau nomor kartu setelah peringatan muncul, ikuti langkah pemulihan di [Seberapa amankah ini?](is-it-safe.id.md).

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
