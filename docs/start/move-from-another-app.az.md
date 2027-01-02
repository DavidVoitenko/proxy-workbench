---
layout: guide
lang: az
title: "Başqa VPN tətbiqindən köçün"
description: "Uyğun server keçidlərini, abunəlikləri və sayt istisnalarını Proxy Workbench-ə gətirin."
entrance: both
order: 4.5
---

# Başqa VPN tətbiqindən köçün

[English](move-from-another-app.md)

Başqa VPN və ya proksi tətbiqindən Proxy Workbench-ə keçirsiniz və bağlantınızı pozmadan serverlərinizi və sayt siyahılarınızı gətirmək istəyirsiniz.

**Nə köçürülür:** keçidlər (`vless://`, `vmess://`, Outline daxil olmaqla `ss://`, `trojan://`, `hysteria2://`, `tuic://`, `anytls://`, `wireguard://`, AmneziaVPN-dən `vpn://`), `https://` abunəlikləri, Clash/Mihomo YAML, sing-box JSON, Xray/V2Ray JSON, SIP008 JSON, WireGuard/AmneziaWG `.conf`, Base64 siyahıları və `.pwopen`.

**Nə köçürülmür:** OpenVPN (`.ovpn`), IKEv2, SoftEther və yalnız e-poçt və şifrə ilə daxil olunan qapalı ödənişli VPN tətbiqləri. Provayder hesab panelində WireGuard `.conf` faylı təklif edirsə, onun əvəzinə həmin faylı idxal edə bilərsiniz.

1. Köhnə tətbiqinizdə (məsələn, Hiddify, v2rayN, Nekobox, Clash, Outline, WireGuard və ya AmneziaVPN) server keçidlərinizi və ya abunəlik URL-inizi kopyalayın, ya da konfiqurasiya faylını ixrac edin. Açarları məxfi saxlayın.
2. İki tətbiqin bir-birinə mane olmaması üçün köhnə VPN tətbiqində bağlantını kəsin və onu bağlayın ([İstənilən VPN-i necə söndürməli və ya silməli](turn-off-vpn.az.md)).
3. Proxy Workbench-i açın, **İnternet** bölməsinə keçin və **Öz proxy-m var** düyməsinə basın.
4. Keçidlərinizi və ya `https://` abunəliyinizi yapışdırın, ya da `.conf`, YAML və ya JSON faylı yükləmək üçün **Başqa nə uyğundur → Faylı aç** düyməsinə basın. Android-də **Daha çox → Öz serveriniz və ya proxy** bölməsini açın, sonra yapışdırın, **QR kodu skan et** və ya **Faylı aç** seçin.
5. **Yoxla və qoşul** düyməsinə basın. Birbaşa açılan sayt istisnalarınız (məsələn, bankınız) var idisə, onları **Bütün üsullar və ayarlar → Bağlantıdan hansı saytların keçdiyini seç → Bunlardan başqa hamısı** bölməsində əlavə edin ([VPN-dən nəyin keçəcəyini seçin](whole-computer.az.md)).

## Alınmadısa

- **Tətbiq faylı tanımır.** `.ovpn`, IKEv2 və SoftEther konfiqurasiyaları mühərrikimiz tərəfindən dəstəklənmir. Provayderinizin VLESS, Shadowsocks və ya WireGuard ixracı verib-vermədiyini yoxlayın.
- **Heç bir server cavab vermir.** Köhnə VPN-in tam söndürüldüyünə və açarınızın vaxtının bitmədiyinə əmin olun ([Öz serverinizi qoşun](i-have-a-key.az.md)).
- **Proxy Workbench-in özünü başqa kompüterə köçürürsünüz.** Bunun əvəzinə [Yeni kompüterə köçün](new-computer.az.md) bələdçisindən istifadə edin.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) vasitəsilə yazın.
