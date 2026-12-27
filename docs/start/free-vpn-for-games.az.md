---
layout: guide
lang: az
title: "Oyunlar üçün pulsuz VPN: PC, Android və konsollar"
description: "Oyun və ya onun serverləri bloklananda Proxy Workbench-i PC, Android və ya konsolda istifadə edin. Ping, UDP və oyun qaydaları üzrə real limitlər."
entrance: open
order: 67
---

# Oyunlar üçün pulsuz VPN: PC, Android və konsollar

[English](free-vpn-for-games.md)

Proxy Workbench Windows, macOS, Linux və Android-də hesabsız və pulsuz olaraq bloklanmış oyunları və ya oyun serverlərini açmağa kömək edə bilər. VPN ping-i nadir hallarda azaldır: əsasən oyun və ya onun serverləri şəbəkənizdə bloklananda kömək edir.

Kompüterdəki proqram hələ Azərbaycan dilində mövcud deyil və ingiliscə göstərilir. Buna görə onun düymələrinin adları burada mötərizədə mənası ilə birlikdə ingiliscə verilir.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.az.html">Proxy Workbench-i yükləyin</a></p>

## Oyunu necə qoşmalı

1. [Yükləmə səhifəsindən](https://proxyworkbench.com/download.az.html) kompüterinizə Proxy Workbench və ya Android-ə **Workbench VPN** yükləyib açın.
2. **Connect** (Qoşulun) düyməsinə basın və onun **On, without a server** (Serversiz aktivdir) deyil, serverlə işlədiyinə əmin olun (lazımdırsa ölkə seçin və ya **Always hide my address** (Ünvanımı həmişə gizlət) seçimini yandırın).
3. Kompüterdə oyun başladıcılarının və UDP trafikinin serverdən keçməsi üçün [**Entire computer** (Bütün kompüter)](whole-computer.az.md) seçimini yandırın. Windows və Linux-da **Only these programs through the VPN** (Yalnız bu proqramlar VPN-dən) seçimini də edə bilərsiniz ([ətraflı](one-program.az.md)).
4. Android-də **Nə üçün: hər şey → Oyunlar** seçin, sonra daha az gecikməli UDP serveri tapmaq üçün **Daha çox → Oyunlar və zənglər → Oyunlar üçün server tapın** bölməsini açın ([Android təlimatı](phone-android.az.md)). İstəsəniz **VPN-dən yalnız oyun istifadə etsin** seçimini yandırın.
5. **Country** (Ölkə) bölməsində yaxın bir ölkə seçin, oyunu açın və matç zamanı serveri dəyişməyin.

Oyunlara aid təlimatlar: [Roblox](roblox.az.md), [PUBG Mobile və Free Fire](pubg-free-fire.az.md) və [Minecraft](minecraft.az.md). Pulsuz serverlər tanımadığınız şəxslərə məxsusdur: onlardan heç vaxt parol və ya ödəniş məlumatı daxil etməyin ([Bu nə qədər təhlükəsizdir?](is-it-safe.az.md)).

## Pulsuz VPN ping-i azaldırmı?

Adətən yox. Trafiki başqa serverdən yönləndirmək məsafəni artırır, ona görə ping çox vaxt eyni qalır və ya yüksəlir. Bu, şəbəkəniz oyunu və ya matç serverlərini bloklayanda kömək edir. Oyun bloklanmayıbsa, VPN-siz oynamaq adətən daha az gecikmə verir.

## Oyun VPN istifadəsinə görə hesabımı məhdudlaşdıra bilərmi?

Bəzi oyunlar məhdudiyyətləri aşmağı qadağan edir və ya paylaşılan VPN ünvanlarından tez-tez IP və region dəyişikliklərini işarələyir. Əvvəlcə oyununuzun qaydalarını yoxlayın, matçın ortasında ölkə dəyişməyin və VPN-dən öz məsuliyyətinizlə istifadə edin.

## PlayStation, Xbox və ya Nintendo Switch-i necə qoşmalı?

Konsollarda Proxy Workbench birbaşa quraşdırılmır. VPN-i Windows, Mac və ya Linux kompüterindən, Android telefondan (**Daha çox → VPN-i paylaş**) paylaşın ya da ruterdən istifadə edin ([konsol təlimatı](tv-console-router.az.md), [PlayStation](playstation.az.md), [Nintendo Switch](nintendo-switch.az.md), [Xbox](xbox.az.md)).

## İşləmirsə

- **“Burada zənglər və oyunlar işləməyə bilər.”** Həmin server UDP trafikini etibarlı ötürmür. **Oyunlar üçün server tapın** (Android) düyməsinə toxunun və ya yaxınlıqdakı başqa ölkə seçin.
- **Tətbiq On, without a server (Serversiz aktivdir) göstərir.** **Country** (Ölkə) bölməsində ölkə seçin və ya serversiz üsulların ötürülməsi üçün **Always hide my address** (Ünvanımı həmişə gizlət) qutusunu işarələyin.
- **Uzun matçlarda bağlantı kəsilir.** Pulsuz ictimai serverlər tez-tez dəyişir; reytinqli oyunlar üçün [öz serveriniz](own-server.az.md) daha sabitdir.
- **Bloklanmamış oyunda gecikmə yüksəkdir.** **Disconnect** (Bağlantını kəsin) düyməsinə basın və arxa planda gedən yükləmələri bağlayın.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
