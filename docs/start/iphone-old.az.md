---
layout: guide
lang: az
title: "Köhnə iPhone: iOS versiyanıza hansı pulsuz tətbiq quraşdırılır"
description: "iOS versiyasına görə pulsuz App Store tətbiqləri cədvəli və iOS 12, 13 və ya 14 işlədən iPhone-da nə etməli."
entrance: open
order: 14.2
---

# Köhnə iPhone: iOS versiyanıza hansı pulsuz tətbiq quraşdırılır

[English](iphone-old.md)

iOS versiyanızı **Settings → General → About** bölməsində yoxlayın ([Apple](https://support.apple.com/109065)). iOS 15 və daha yeni versiyalarda beş əsas pulsuz App Store tətbiqinin hamısı birbaşa quraşdırılır. iOS 12–14-də [Fair VPN](https://apps.apple.com/app/id1533873488), [OneClick](https://apps.apple.com/app/id1545555197) istifadə edin və ya iPhone-da tətbiq olmadan ev Wi-Fi şəbəkənizdəki kompüter vasitəsilə qoşulun.

| iOS versiyası | Pulsuz tətbiq (tərtibatçı) | Bilməkdə fayda var |
| --- | --- | --- |
| iOS 15.5 və daha yeni | [Hiddify Proxy & VPN](https://apps.apple.com/app/id6596777532) (Holistic Resilience) və bütün iOS 15.0 tətbiqləri | [Serverlər səhifəsində](https://proxyworkbench.com/servers.az.html) bir toxunuşlu **Hiddify** düyməsi var |
| iOS 15.0 və daha yeni | [Karing](https://apps.apple.com/app/id6472431552) (SUPERNOVA NEBULA LLC), [Happ - Proxy Utility](https://apps.apple.com/app/id6504287215) (Flyfrog LLC), [Streisand](https://apps.apple.com/app/id6450534064) (ARCADIA ODYSSEY INC.), [V2Box - V2ray Client](https://apps.apple.com/app/id6446814690) (techlaim) | Abunə linkini [serverlər səhifəsindən](https://proxyworkbench.com/servers.az.html) yapışdırın; [beş tətbiq cədvəlinə](iphone-apps.az.md) baxın |
| iOS 14.0–14.8 | [OneClick](https://apps.apple.com/app/id1545555197) (WE MUM PTY LTD), [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.) | OneClick Shadowsocks, Trojan və VMess dəstəkləyir; [şifrələnmiş DNS profilimiz](iphone-dns-proxy.az.md) də işləyir ([Apple](https://support.apple.com/102400)) |
| iOS 13.0–13.7 | [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.), [1.1.1.1](https://apps.apple.com/app/id1423538627) (Cloudflare Inc.) | 1.1.1.1 şifrələnmiş DNS və WARP təklif edir, lakin sərt şəbəkələr onu bloklaya bilər |
| iOS 12.0–12.5 | [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.) | VLESS, VMess, Trojan və Shadowsocks dəstəkləyir |

Minimum iOS versiyaları və pulsuz qiymətlər App Store (`itunes.apple.com/lookup`) vasitəsilə yoxlanılıb.

## iOS 12–14-də nə etməli

1. [Fair VPN](https://apps.apple.com/app/id1533873488) (iOS 12+) və ya [OneClick](https://apps.apple.com/app/id1545555197) (iOS 14+) quraşdırın. Tətbiqin mövcudluğu Apple hesabınızın ölkəsindən asılıdır.
2. [Serverlər səhifəsini](https://proxyworkbench.com/servers.az.html) açın və öz ölkənizdən başqa istənilən ölkənin linkini kopyalayın, ya da öz server açarınızı yapışdırın. Köhnə tətbiqlər yeni protokolları (məsələn, REALITY və ya Hysteria2) buraxa bilər, ona görə adi VLESS, VMess, Trojan və ya Shadowsocks qeydlərinə, yaxud öz serverinizə üstünlük verin.
3. iPhone-a heç bir tətbiq quraşdırılmırsa, kompüterdən **Without apps, over this Wi-Fi** (Tətbiqsiz, bu Wi-Fi ilə) üsulunu ([təlimat](phone-iphone.az.md#2-tətbiqsiz-bu-wi-fi-üzərindən)) və ya Linux [ev şlüzünü](home-gateway.az.md) istifadə edin. Hər ikisi Wi-Fi olan istənilən iOS versiyasında işləyir.

Bu tətbiqləri başqaları hazırlayır və bu layihə onlara nəzarət etmir. Ödənişli saxta tətbiq quraşdırmamaq üçün App Store-da tərtibatçının adını yoxlayın.

Bu pulsuz serverləri tanımadığınız şəxslər işlədir və hansı saytları açdığınızı görürlər. Onlar vasitəsilə parol daxil etməyin və bankınızı açmayın.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
