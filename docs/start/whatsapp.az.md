---
layout: guide
lang: az
title: "WhatsApp mesajları və zəngləri"
description: "VPN üzərindən WhatsApp zənglərini UDP ilə düzəldin və ya mesajlar üçün rəsmi WhatsApp Chat Proxy işlədin."
entrance: open
order: 30
---

# WhatsApp mesajları və zəngləri

[English](whatsapp.md)

WhatsApp mesajları getmir, yaxud səsli və görüntülü zənglər yenidən qoşulma vəziyyətində qalıb kəsilir.

## Android telefonda zənglər və mesajlar

1. [Workbench VPN](phone-android.az.md)-i açın, **Nə üçün: hər şey** bölməsinə toxunun və tətbiqin UDP-ni kiçik, bərabər gecikmə ilə ötürən serverlər seçməsi üçün **Zənglər** seçin.
2. **Qoşulun** düyməsinə toxunun və **Serversiz** yox, bir serverlə qoşulduğundan əmin olun.
3. Zənglər hələ də kəsilirsə, UDP cavab vaxtlarını müqayisə etmək üçün **Daha çox** → **Oyunlar və zənglər** bölməsini açın və **Oyunlar üçün server tapın** düyməsinə toxunun.

## Kompüterdə zənglər və mesajlar

1. Proxy Workbench-i açın, **Internet** (İnternet) seçin, **Connect** (Qoşulun) düyməsinə basın və **Entire computer** (Bütün kompüter) seçimini yandırın ([VPN-dən nəyin keçdiyini seçin](whole-computer.az.md)).
2. WhatsApp zəngləri üçün UDP və TCP 3478, 3480 və 3484 portları lazımdır ([WhatsApp zəng FAQ](https://faq.whatsapp.com/1318057905455179)). Yalnız brauzer proxy-si zəngləri ötürmür.

## Telefon VPN-i olmadan mesajlar üçün proxy

1. Docker olan Linux kompüterində `proxy-workbench whatsapp-proxy` əmrindən istifadə edin. Planı yoxlayın (`plan`), təsviri təsdiqləyin, sonra proxy-ni başladın (`start`) və quraşdırma təlimatını alın (`guide`) ([WhatsApp proxy təlimatı](../gateway/whatsapp-proxy.md)).
2. Etibarlı şəbəkədən istifadə edin. Açıq portlara çata bilən hər kəs proxy-dən istifadə edə bilər. Telefonda WhatsApp Settings → Storage and data → Proxy bölməsini açın və ünvanı daxil edin ([WhatsApp proxy FAQ](https://faq.whatsapp.com/520504143274092)).

WhatsApp-ın daxili söhbət proxy-si mətn və medianı ötürür, səsli və ya görüntülü zəngləri yox. Mesajlar WhatsApp tərəfindən uçdan-uca şifrəli qalır.

## İşləmirsə

- Zənglər yenidən qoşulur. Bəzi pulsuz serverlər UDP-ni bloklayır və ya itirir. **Another server** / **Başqa server** düyməsinə basın və ya daha yaxın ölkə seçin. Müntəzəm zənglər üçün [öz serveriniz](own-server.az.md) daha sabitdir.
- WhatsApp Web işləyir, masaüstü tətbiqi işləmir. **Entire computer** (Bütün kompüter) seçiminin aktiv olduğundan əmin olun.
- Docker proxy-ni dayandırdıqdan sonra mesajlar dayanır. WhatsApp-da proxy ayarını söndürün.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
