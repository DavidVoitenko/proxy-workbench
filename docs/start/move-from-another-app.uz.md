---
layout: guide
lang: uz
title: "Boshqa VPN ilovasidan ko‘chish"
description: "Mos keladigan server havolalari, obunalar va sayt istisnolarini Proxy Workbench’ga o‘tkazing."
entrance: both
order: 4.5
---

# Boshqa VPN ilovasidan ko‘chish

[English](move-from-another-app.md)

Siz boshqa VPN yoki proksi ilovasidan Proxy Workbench’ga o‘tyapsiz va ulanishingizni buzmasdan serverlar hamda saytlar ro‘yxatini ko‘chirmoqchisiz.

**Nimalar o‘tadi:** havolalar (`vless://`, `vmess://`, `ss://` jumladan Outline, `trojan://`, `hysteria2://`, `tuic://`, `anytls://`, `wireguard://`, AmneziaVPN’dagi `vpn://`), `https://` obunalar, Clash/Mihomo YAML, sing-box JSON, Xray/V2Ray JSON, SIP008 JSON, WireGuard/AmneziaWG `.conf`, Base64 ro‘yxatlari va `.pwopen`.

**Nimalar o‘tmaydi:** OpenVPN (`.ovpn`), IKEv2, SoftEther va faqat elektron pochta hamda parol bilan kiriladigan yopiq pullik VPN ilovalari. Agar provayder shaxsiy kabinetida WireGuard `.conf` faylini bersa, uning o‘rniga o‘sha faylni import qilishingiz mumkin.

Kompyuterdagi dastur hozircha o‘zbek tilida emas va inglizcha ko‘rsatiladi. Shuning uchun uning tugmalari nomi bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

1. Eski ilovangizda (masalan, Hiddify, v2rayN, Nekobox, Clash, Outline, WireGuard yoki AmneziaVPN) server havolalarini yoki obuna URL manzilini nusxalang yoxud konfiguratsiya faylini eksport qiling. Kalitlarni sir saqlang.
2. Ikki ilova bir-biriga xalaqit bermasligi uchun eski VPN ilovasini uzing va yoping ([Istalgan VPN’ni qanday o‘chirish yoki olib tashlash](turn-off-vpn.uz.md)).
3. Proxy Workbench’ni oching, **Internet** bo‘limiga o‘ting va **I have my own proxy** (Menda o‘z proksim bor) tugmasini bosing.
4. Havolalar yoki `https://` obunani joylang yoxud `.conf`, YAML yoki JSON faylini yuklash uchun **What else fits → Open the file** (Yana nima mos keladi → Faylni ochish) tugmasini bosing. Android’da **Yana → O‘z serveringiz yoki proksi** bo‘limini oching, keyin joylang, **QR kodni skanerlash** yoki **Faylni ochish**ni bosing.
5. **Check and connect** (Tekshirish va ulanish) tugmasini bosing. Agar to‘g‘ridan-to‘g‘ri ochiladigan sayt istisnolaringiz bo‘lsa (masalan, bankingiz), ularni **All ways and settings → Choose which sites go through the connection → Everything except** (Barcha usullar va sozlamalar → Ulanish orqali qaysi saytlar o‘tishini tanlash → Quyidagilardan tashqari hammasi) bo‘limida qo‘shing ([VPN orqali nimalar o‘tishini tanlash](whole-computer.uz.md)).

## Ishlamasa

- **Ilova faylni tanimayapti.** `.ovpn`, IKEv2 va SoftEther konfiguratsiyalarini bizning tizimimiz qo‘llab-quvvatlamaydi. Provayderingiz VLESS, Shadowsocks yoki WireGuard eksportini beradimi, tekshiring.
- **Hech bir server javob bermayapti.** Eski VPN to‘liq o‘chirilganiga va kalitingiz muddati tugamaganiga ishonch hosil qiling ([O‘z serveringizni ulang](i-have-a-key.uz.md)).
- **Proxy Workbench’ning o‘zini boshqa kompyuterga ko‘chirish.** Buning o‘rniga [Yangi kompyuterga ko‘chish](new-computer.uz.md) qo‘llanmasidan foydalaning.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
