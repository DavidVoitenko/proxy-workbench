---
layout: guide
lang: id
title: "Gunakan Safari di Mac melalui Proxy Workbench"
description: "Arahkan Safari melalui Proxy Workbench memakai setelan proxy sistem macOS, tanpa ekstensi peramban."
entrance: open
order: 41
---

# Gunakan Safari di Mac melalui Proxy Workbench

[English](safari-mac.md)

Anda menjelajah di Safari pada Mac dan ingin mengarahkannya melalui Proxy Workbench, karena ekstensi peramban kami bekerja di Chrome dan Firefox, bukan di Safari.

1. Buka Proxy Workbench di Mac Anda, pilih **Internet** di sebelah kiri, lalu tekan **Connect** (Hubungkan).
2. Tunggu hingga muncul **You are connected** (Terhubung) atau **On, without a server** (Aktif, tanpa server). Dalam mode bawaan **Browser and most programs** (Browser dan sebagian besar program), Proxy Workbench mengatur proxy HTTP dan HTTPS macOS pada layanan jaringan aktif Anda, dan Safari memakainya secara otomatis ([setelan proxy Apple](https://support.apple.com/guide/mac-help/mchlp2591/mac)).
3. Jika macOS meminta kata sandi administrator untuk mengubah setelan proxy jaringan, konfirmasikan di jendela sistem.
4. Buka Safari dan periksa alamat yang dilihat situs ([Periksa kecepatan dan alamat](check-connection.id.md)). Saat aplikasi menampilkan **On, without a server** (Aktif, tanpa server), situs tetap melihat alamat Anda sendiri.
5. Setelah selesai, tekan **Disconnect** (Putuskan) di aplikasi atau dari bilah menu Mac di dekat jam. Proxy Workbench mengembalikan setelan proxy macOS sebelumnya.

Jangan memasukkan kata sandi atau membuka layanan bank melalui server gratis milik orang asing ([Seberapa aman?](is-it-safe.id.md)).

## Jika tidak berhasil

- **Safari mengabaikan proxy atau menampilkan negara lama Anda.** Periksa [iCloud Private Relay](https://support.apple.com/en-us/102602) di **System Settings → Apple Account → iCloud → Private Relay** lalu jeda selama Anda memakai Proxy Workbench, atau aktifkan [**Entire computer** (Seluruh komputer)](whole-computer.id.md).
- **Anda ingin memeriksa apa yang diterapkan macOS.** Di Safari, buka **Safari → Settings → Advanced → Proxies → Change Settings** ([Apple](https://support.apple.com/guide/mac-help/mchlp2591/mac)).
- **VPN lain sedang aktif.** Putuskan VPN tersebut atau ikuti [Biarkan VPN lain tetap aktif saat menjelajah](../vpn/connection-control.md#keep-another-vpn-on-while-browsing).
- **Tidak ada internet setelah aplikasi berhenti mendadak.** Buka ulang Proxy Workbench agar setelan dipulihkan, atau lihat [Perbaiki internet setelah VPN](fix-internet.id.md).

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
