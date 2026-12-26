---
layout: guide
lang: id
title: "ChatGPT dan layanan AI lainnya tidak terbuka"
description: "Pilih layanan yang Anda perlukan. Aplikasi mencari jalur yang benar-benar mengizinkan Anda masuk, lalu terhubung."
entrance: open
order: 6
---

# ChatGPT dan layanan AI lainnya tidak terbuka

[English](ai-services.md)

Layanan AI bisa saja menampilkan halamannya, tetapi tetap menolak negara atau alamat Anda. Aplikasi memeriksa setiap layanan sesuai aturannya sendiri, jadi halaman bertuliskan “tidak tersedia di negara Anda” tidak dianggap terbuka. Aplikasi ini mengenali ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney, dan Mistral.

**Tombol yang Anda perlukan: Find a way and connect** (Cari cara dan hubungkan)

## Di komputer

Program di komputer belum tersedia dalam bahasa Indonesia dan menampilkan bahasa Inggris. Jadi, nama tombolnya ditulis di sini dalam bahasa Inggris, dengan artinya dalam tanda kurung.

1. Buka Proxy Workbench, lalu pilih **Internet** di sebelah kiri. Belum punya aplikasinya? [Unduh](https://proxyworkbench.com/download.id.html) dan [buka dengan aman](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Tekan **All ways and settings** (Semua cara dan setelan), lalu **For AI services: ChatGPT, Claude, Gemini** (Untuk layanan AI: ChatGPT, Claude, Gemini).
3. Pilih hanya layanan yang Anda perlukan, lalu tekan **Check from here** (Periksa dari sini). Jika semuanya bertuliskan **works** (berfungsi), masalahnya bukan pada jaringan.
4. Tekan **Find a way and connect** (Cari cara dan hubungkan). Aplikasi mencoba server Anda sendiri terlebih dulu dan meminta izin sebelum memakai server milik orang lain.
5. Tunggu hingga muncul **You are connected** (Terhubung) atau **On, without a server** (Aktif, tanpa server), lalu buka layanan dan masuk seperti biasa.

Setelah Anda menyetujui penggunaan server publik, aplikasi juga membaca `opens.json` di samping daftar server (paling sering tiga jam sekali, dan diabaikan jika umurnya lebih dari 24 jam). Di bawah ChatGPT, Claude, Gemini, dan Copilot, aplikasi menampilkan berapa banyak negara yang mengizinkannya masuk, misalnya **Opens in 53 of 55 countries** (Terbuka di 53 dari 55 negara). Jika negara yang dipilih menolak salah satu layanan Anda, aplikasi menyarankan negara lain beserta tombol untuk beralih. Selama pencarian, negara tempat semua layanan pilihan berhasil terbuka akan dicoba lebih dulu, lalu negara yang belum diketahui, dan terakhir negara yang menolak. Setiap server tetap diuji sebelum dipakai, dan negara pilihan Anda selalu diutamakan.

<img src="../assets/screenshots/open/ai-services.webp" alt="Daftar layanan AI dengan hasil pemeriksaan" width="440">

## Di ponsel Android

1. Di [Workbench VPN](phone-android.id.md), ketuk **Lainnya**, lalu **Untuk layanan AI**.
2. Pilih layanan yang Anda perlukan. Aplikasi mencari server yang membuka semuanya, lalu terhubung.

## Arti hasil pemeriksaan

- **Berfungsi.** Layanan mengizinkan alamat ini masuk. Aplikasi tidak masuk ke akun Anda, jadi tidak bisa melihat batasan pada akun Anda.
- **Tidak tersedia di negara alamat ini.** Anda memerlukan server di negara lain.
- **Menolak alamat ini.** Negaranya sudah sesuai, tetapi layanan memblokir alamat ini. Alamat lain mungkin berfungsi.
- **Layanan sedang bermasalah.** Tunggu dan coba lagi.
- **Belum jelas.** Buka layanan di browser dan periksa.

**Yang perlu diketahui.** Negara lain tidak mengubah ketentuan layanan, dan layanan tetap dapat membatasi akun Anda. OpenAI dan Anthropic menerbitkan daftar negara mereka: [ChatGPT](https://help.openai.com/en/articles/7947663-chatgpt-supported-countries), [Claude](https://www.anthropic.com/legal/supported-regions).

## Jika tidak berhasil

- **“Situs ini tidak dapat dibuka lewat jalur mana pun yang dimiliki aplikasi.”** Pilih lebih sedikit layanan dan coba lagi. Pesan tersebut menyebutkan layanan mana yang menolak.
- **Aplikasi menyatakan “berfungsi”, tetapi browser menanyakan apakah Anda manusia.** Konfirmasi sendiri di browser. Aplikasi tidak pernah melakukannya untuk Anda.
- **Sempat berfungsi lalu berhenti.** Layanan telah memblokir alamat tersebut. Tekan **Find a way and connect** (Cari cara dan hubungkan) lagi.
- **Sering terjadi.** Layanan ini memblokir banyak alamat gratis. [Proxy sendiri](own-proxy.id.md) lebih stabil, dan alamatnya tetap sama.
- **Anda lebih suka terminal.** Dengan paket Python, `proxy-workbench unblock check` memeriksa dari sini (dan menampilkan jumlah negara serta saran yang sama saat `opens.json` terbaru tersimpan), dan `proxy-workbench unblock up --auto --for chatgpt --system-proxy` mencari jalur dan menghubungkan browser. Untuk semua layanan, tulis `ai`. Dengan pemasang Windows, perintahnya adalah `proxy-workbench-cli`.

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
