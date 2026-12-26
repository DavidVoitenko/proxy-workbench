---
layout: guide
lang: az
title: "Telegram üçün işləyən pulsuz proxy"
description: "Telegram-ı başqalarının serveri olmadan yerli körpü ilə, hər 3 saatdan bir yoxlanılan pulsuz SOCKS5 proxy-lərlə və ya bir düyməlik VPN ilə işə salın."
entrance: open
order: 7.5
---

# Telegram üçün işləyən pulsuz proxy

[English](free-telegram-proxy.md)

Proxy Workbench-də üç yolunuz var: üçüncü tərəf serveri olmadan kompüterdə yerli körpü, [serverlər səhifəsindən](https://proxyworkbench.com/servers.az.html#links-proxies) və ya tətbiqdən yoxlanılmış pulsuz SOCKS5 proxy-lər, ya da bir düyməlik tam VPN.

**Lazım olan düymə: Turn on for Telegram (Telegram üçün yandır)**

## 1. Kompüterdə yerli körpü (üçüncü tərəf serveri olmadan)

Kompüterdəki proqram hələ Azərbaycan dilində mövcud deyil və ingiliscə göstərilir. Buna görə onun düymələrinin adları burada mötərizədə mənası ilə birlikdə ingiliscə verilir.

Kompüterdə trafiki tanımadığınız şəxslərdən keçirmədən yazışmaq üçün ən yaxşı yol:

1. Proxy Workbench-i açın və **Internet** (İnternet) bölməsini seçin.
2. **All ways and settings → Free ways: without a server, Telegram → Telegram** (Bütün yollar və ayarlar → Pulsuz yollar: serversiz, Telegram → Telegram) bölməsini açın.
3. **Turn on for Telegram** (Telegram üçün yandır), sonra **Open in Telegram** (Telegram-da aç) düyməsinə basın.
4. Telegram-da **Connect Proxy** (Proxy-yə qoşul) düyməsinə basın (`127.0.0.1`). Yazışdığınız müddətdə Proxy Workbench-i açıq saxlayın.

Tam addımlar və sonra necə söndürmək olar: [Telegram-ı geri qaytarın](telegram.az.md).

## 2. Yoxlanılmış pulsuz SOCKS5 proxy-lər

- **Canlı səhifədən:** [servers.az.html](https://proxyworkbench.com/servers.az.html#links-proxies) səhifəsini açın və `proxies/socks5.txt` keçidini kopyalayın (GitHub yoxlamaları onu hər 3 saatdan bir yeniləyir; GitHub açılmırsa, **güzgü** keçidindən istifadə edin). Ünvanı Telegram-ın proxy ayarlarına yapışdırın.
- **Kompüter proqramında:** **Check → More settings** (Yoxlama → Daha çox ayar) seçin, **What do you need?** (Sizə nə lazımdır?) bölməsində **Telegram web page** (Telegram veb-səhifəsi) seçin və **Find** (Tap) düyməsinə basın. İşləyən ünvanların siyahısı üçün **Copy** (Kopyala) düyməsinə basın, ya da **Gateway** (Şlüzdə `127.0.0.1:8899`) seçimini yandırıb **Open in Telegram Desktop** (Telegram Desktop-da aç) düyməsinə basın. Baxın: [İşləyən pulsuz proxy tapın](find-free-proxies.az.md) və [Proqramım üçün bir ünvan](one-address.az.md).
- **Android telefonda:** **Workbench VPN** tətbiqində **Daha çox → Pulsuz proxy-lər → Proxy tapın** bölməsini açın, **SOCKS5** üzrə süzün, bir ünvanı kopyalayın və Telegram-ın proxy ayarlarına yapışdırın.

## Telegram üçün pulsuz proxy-lər haqqında açıq şəkildə

- **Səsli və görüntülü zənglər:** **Telegram web page** (Telegram veb-səhifəsi) yoxlaması yalnız açıq veb-səhifəni sınayır, zəngləri yox. Əksər pulsuz SOCKS5 proxy-lər və yerli şlüz UDP ötürmür. Zənglər üçün bir düymə ilə qoşulun və [**Entire computer** (Bütün kompüter)](whole-computer.az.md) seçimini yandırın (və ya Android-də UDP ötürən serverlə **Workbench VPN** istifadə edin).
- **Qısa ömür:** pulsuz proxy-lər tez işdən çıxır. İstifadədən dərhal əvvəl yenidən yoxlayın.
- **Təhlükəsizlik:** pulsuz proxy-ləri tanımadığınız şəxslər işlədir. Proxy Workbench heç vaxt Telegram giriş kodunuzu və ya şifrənizi soruşmur ([Telegram FAQ](https://telegram.org/faq)). Mesajlarınızı hər zaman olduğu kimi Telegram özü şifrələyir.
- **Öz proxy-ləriniz:** öz SOCKS5 və ya MTProto siyahınız varsa, [Şəxsi SOCKS5 və MTProto ayarlarının köçürülməsi](../gateway/telegram-profile.md) bölməsinə baxın.

Nəsə işləmir? Süni intellektdən soruşun və ya [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-da layihəyə yazın.
