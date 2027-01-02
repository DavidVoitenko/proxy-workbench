---
layout: guide
lang: uz
title: "O‘z serveringizni ulang"
description: "O‘z serveringiz havolasini (VLESS, Shadowsocks, Trojan va boshqalar) joylang va ulaning."
entrance: expert
order: 30
---

# O‘z serveringizni ulang

[English](i-have-a-key.md)

Boshlash uchun bu shart emas: [bitta tugma](connect.uz.md) bepul serverlarni o‘zi topadi. VPN sotib oldingizmi? Unda o‘sha VPN ilovasidan foydalaning. Bu sahifa o‘z serverini yuritadigan odamlar uchun.

Server sizga `vless://`, `vmess://`, `ss://`, `trojan://`, `hysteria2://`, `tuic://`, `anytls://` yoki `wireguard://` bilan boshlanadigan havola beradi. `https://` bilan boshlanadigan havola bir vaqtning o‘zida bir nechta server olib kelishi mumkin. Hali server yo‘qmi? [Ilova uni sozlab beradi](own-server.uz.md).

**Kerakli tugma: Tekshirib ulanish**

## Nima qilish kerak

1. Birinchi harfdan oxirgi harfgacha butun qatorni nusxalang.
2. Proxy Workbench’ni oching va chap tomondan **Internet**ni tanlang. Ilova hali yo‘qmi? [Yuklab oling](https://proxyworkbench.com/download.uz.html) va [xavfsiz oching](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. **O‘z proksim bor** tugmasini bosing va qatorni joylang. Maydon server havolalarini ham qabul qiladi va ilova nimani taniganini yozadi.
4. **Tekshirib ulanish** tugmasini bosing.
5. **Ulandingiz** yozuvi chiqqanda avval ochilmagan saytni oching.

<img src="../assets/screenshots/open/own-server-added.webp" alt="Havola joylangan maydon va Tekshirib ulanish tugmasi" width="440">

**Bilish kerak.** Serveringizning xosting kompaniyasi uning trafigi qayerga ketayotganini ko‘radi. Havola serveringizni ochadi: uni hech kimga bermang.

## Bir nechta server

- Xohlagancha ko‘p joylang. Ilova eng tezini oladi va biri ishlamay qolganda boshqasiga o‘tadi.
- O‘z serverlaringiz doim bepul serverlardan oldin turadi.
- Server bu ma’lumotni yuborsa, `https://` havolasi qancha trafik qolgani va qachon tugashini ham ko‘rsatadi.
- Ularni telefonga ko‘chirish kerakmi? [Android](phone-android.uz.md) va [iPhone](phone-iphone.uz.md) sahifalariga qarang.

## Ishlamasa

- **Ilova qatorni tanimayapti.** Bir qismi yetishmayapti. Uni qaytadan nusxalang.
- **Bu fayl yoki kvadrat kodli rasm.** Android telefonda **Yana**, keyin **O‘z serveringiz yoki proksi** va **QR kodni skanerlash**ni bosing. Kompyuterda havolani matn sifatida joylang. Nomi `.pwopen` bilan tugaydigan fayl ham shu yerda ochiladi: telefonda **Faylni ochish**ni, kompyuterda **Yana nimalar mos keladi**, keyin **Faylni ochish**ni bosing.
- **Hech bir server javob bermadi.** Server o‘chiq yoki bu yerda bloklangan. Uni xosting kompaniyasi panelida tekshiring yoki [qaytadan sozlang](own-server.uz.md).
- **Server sizni rad etdi.** Havola eskirgan. Serverdan yangisini oling.
- **Sizda login va parolli proksi bor.** [O‘z proksim](own-proxy.uz.md) sahifasiga qarang.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
