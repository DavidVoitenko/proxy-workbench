---
layout: guide
lang: id
title: "Proxy untuk Janitor AI: alamat model, bukan proxy jaringan"
description: "Mengapa proxy IP:port tidak cocok untuk tab Proxy Janitor AI dan apa yang harus dimasukkan sebagai gantinya."
entrance: open
order: 6.5
---

# Proxy untuk Janitor AI: alamat model, bukan proxy jaringan

[English](janitor-ai-proxy.md)

Anda mencari "proxy untuk Janitor AI" lalu mendapat alamat `IP:port`, atau menempelkan alamat `127.0.0.1` dari Proxy Workbench ke tab **Proxy** di Janitor AI dan muncul galat.

Di Janitor AI (**API Settings → Proxy**), kata **Proxy** berarti **alamat API model AI yang kompatibel dengan OpenAI** (URL `https://` dari layanan model seperti OpenRouter), bukan proxy jaringan HTTP atau SOCKS5.

1. Pisahkan akses jaringan dari URL model. Jika situs web Janitor AI sendiri tidak terbuka di jaringan Anda, hubungkan peramban Anda dengan [satu tombol](connect.id.md) di Proxy Workbench terlebih dahulu. **Jangan** menempelkan `127.0.0.1` atau proxy jaringan ke setelan Janitor AI.
2. Pilih penyedia model AI resmi dengan API chat completions yang kompatibel dengan OpenAI (misalnya [OpenRouter](https://openrouter.ai/) atau layanan lain yang Anda percaya) lalu buat kunci API di akun Anda di sana. Jaga kerahasiaan kunci ini.
3. Salin **Model Name** (ID model) secara persis dari daftar model penyedia tanpa mengubah satu karakter pun.
4. Di obrolan Janitor AI, buka menu → **API Settings → Proxy**, tambahkan konfigurasi, lalu isi:
   - **Model Name**: ID model persis dari langkah 3.
   - **Proxy URL** (API URL): endpoint chat completions penyedia (untuk OpenRouter: `https://openrouter.ai/api/v1/chat/completions`, tanpa tambahan apa pun di belakangnya).
   - **API Key**: kunci API Anda dari langkah 2.
5. Tekan **Save Settings** lalu **muat ulang tab peramban** (`F5`). Tanpa memuat ulang, Janitor AI mungkin mengabaikan setelan baru.

## Jika tidak berhasil

- **Galat `401` atau `403`.** Tempel ulang kunci API tanpa spasi tambahan dan pastikan kunci masih aktif di akun penyedia Anda.
- **Galat `404` atau model tidak ditemukan.** Pastikan URL diakhiri dengan `/chat/completions` (untuk OpenRouter) dan ID model sama persis dengan halaman penyedia.
- **Galat `429` (batas permintaan).** Paket model gratis memiliki batas permintaan ketat; tunggu sebentar atau pilih ID model lain.
- **Situs Janitor AI sendiri tidak terbuka.** Lihat [ChatGPT dan layanan AI lainnya](ai-services.id.md) atau [Situs atau aplikasi pesan tidak terbuka](site-does-not-open.id.md). Jangan pernah mengirim kunci API berbayar melalui proxy gratis yang tidak tepercaya ([Seberapa amankah ini?](is-it-safe.id.md)).

Ada yang tidak berfungsi? Tanyakan kepada AI atau tulis ke proyek di [Telegram](https://t.me/david1799) atau [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
