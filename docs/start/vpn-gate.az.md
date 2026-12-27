---
layout: guide
lang: az
title: "VPN Gate və pulsuz açıq serverlər"
description: "Proxy Workbench-də VPN Gate serverləri yoxdur; bunun əvəzinə öz pulsuz server siyahımıza necə qoşulmalı."
entrance: open
order: 42
---

# VPN Gate və pulsuz açıq serverlər

[English](vpn-gate.md)

[VPN Gate](https://www.vpngate.net/) (Tsukuba Universitetinin layihəsi) kimi pulsuz könüllü serverlər axtarırsınız və ya VPN Gate `.ovpn` faylını Proxy Workbench-də açmağa çalışırsınız.

Proxy Workbench-də VPN Gate serverləri **yoxdur** və tətbiq `.ovpn`, SoftEther, L2TP/IPsec və ya MS-SSTP profillərini aça bilmir. Bunun əvəzinə o, [canlı serverlər səhifəsində](https://proxyworkbench.com/servers.az.html) hər 3 saatdan bir yenilənən öz pulsuz açıq serverlər kataloqundan (VLESS, VMess, Shadowsocks, Trojan, Hysteria2 və digərləri) istifadə edir.

Kompüterdəki proqram hələ Azərbaycan dilində mövcud deyil və ingiliscə göstərilir. Buna görə onun düymələrinin adları burada mötərizədə mənası ilə birlikdə ingiliscə verilir.

1. Proxy Workbench-i açın, **Internet** (İnternet) bölməsinə keçin və **Connect** (Qoşulun) düyməsinə basın. **Got it, connect** (Aydındır, qoşul) ilə pulsuz serverlərə bir dəfə icazə verin.
2. Yaponiya və ya başqa ölkə lazımdır? **Country** (Ölkə) düyməsinə (Android-də: **Ölkələr**) basın, ölkənin adını və ya `JP` yazın və onu seçin ([Ölkə seçin](choose-country.az.md)).
3. Hazırda hansı ölkələrin cavab verdiyini görmək üçün [serverlər səhifəsini](https://proxyworkbench.com/servers.az.html) yoxlayın.
4. Sizə məhz VPN Gate-in SoftEther, OpenVPN və ya L2TP/IPsec serverləri lazımdırsa, onları birbaşa [vpngate.net](https://www.vpngate.net/) saytından yükləyin və həmin protokolları dəstəkləyən proqramla işlədin.

Həm VPN Gate könüllü serverlərini, həm də bizim pulsuz açıq serverlərimizi hansı saytları açdığınızı görə bilən tanımadığınız şəxslər işlədir. Onları heç vaxt parollar və ya onlayn bankçılıq üçün istifadə etməyin ([Bu nə dərəcədə təhlükəsizdir?](is-it-safe.az.md)).

## Alınmadısa

- **`.ovpn` faylı qəbul edilmir.** Proxy Workbench OpenVPN və ya SoftEther dəstəkləmir. Daxili pulsuz serverlərimizdən istifadə edin və ya VPN Gate fayllarını onun tövsiyə etdiyi proqramda açın.
- **İstədiyiniz ölkədə işləyən server yoxdur.** **Search for more** (Daha çox axtar) düyməsinə (Android-də: **Axtarışa davam et**) basın və ya indi cavab verən yaxın bir ölkə seçin.
- **Hər gün sabit server lazımdır.** Pulsuz açıq serverlər gəlib-gedir; [öz serverinizi](own-server.az.md) nəzərdən keçirin.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) vasitəsilə yazın.
