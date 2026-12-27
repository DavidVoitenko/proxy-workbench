---
layout: guide
lang: az
title: "Signal: mesajlar, zənglər və TLS proksi"
description: "Signal mesajlarını və zənglərini VPN vasitəsilə qoşun və ya Signal TLS proksi keçidi daxil edin."
entrance: open
order: 31
---

# Signal: mesajlar, zənglər və TLS proksi

[English](signal.md)

Şəbəkənizdə Signal mesaj göndərmir və ya səsli və görüntülü zəngləri qoşa bilmir.

Kompüterdəki proqram hələ Azərbaycan dilində mövcud deyil və ingiliscə göstərilir. Buna görə onun düymələrinin adları burada mötərizədə mənası ilə birlikdə ingiliscə verilir.

## Nə etməli

1. Cihazınızda varsa, əvvəlcə Signal-ın daxili bloklama keçmə ayarını sınayın (Signal Settings → Privacy → Advanced → Censorship circumvention).
2. Kompüterdə Proxy Workbench-i açın, **Internet** (İnternet) bölməsini seçin, **Connect** (Qoşulun) düyməsinə basın və Signal Desktop ilə UDP zəng trafikinin VPN-dən keçməsi üçün **Entire computer** (Bütün kompüter) seçimini yandırın ([VPN-dən nəyin keçəcəyini seçin](whole-computer.az.md)).
3. Telefonda güvəndiyiniz bir şəxsin göndərdiyi Signal proksi keçidini (`https://signal.tube/#...`) açın və Signal-da təsdiqləyin ([Signal proksi dəstəyi](https://support.signal.org/hc/articles/360056058012-Proxy-Support)).
4. Serverdə öz TLS proksinizi qurmaq üçün rəsmi [Signal-TLS-Proxy](https://github.com/signalapp/Signal-TLS-Proxy) təlimatına əməl edin. Proxy Workbench Signal TLS proksisini avtomatik quraşdırmır.

## Android telefonda

1. [Workbench VPN](phone-android.az.md)-i açın, **Nə üçün: hər şey** düyməsinə toxunun və **Zənglər** seçin.
2. **Qoşulun** düyməsinə toxunun və səs keyfiyyəti qeyri-sabitdirsə, **Daha çox** → **Oyunlar və zənglər** bölməsini yoxlayın.

Signal mesajları və zəngləri başdan-başa şifrələyir, buna görə proksi və ya VPN serveri mesajların məzmununu oxuya bilmir, lakin proksi IP ünvanınızı görür. Signal zəngləri üçün TCP 443 lazımdır və UDP (qrup zəngləri üçün 3478 və 10000 portları daxil olmaqla) açıq olduqda ən yaxşı şəkildə işləyir ([Signal dəstəyi](https://support.signal.org/hc/articles/360056058012-Proxy-Support)).

## Alınmadısa

- Mesajlar işləyir, zənglər alınmır. Server UDP-ni bloklaya bilər. Kompüterdə **Another server** (Başqa server) düyməsinə basın və ya Android-də **Oyunlar və zənglər** bölməsindən istifadə edin.
- Signal Desktop oflayn qalır. **Entire computer** (Bütün kompüter) seçiminin yandırıldığını yoxlayın.
- TLS proksi keçidi qoşulmur. Onu işlədən şəxslə dəqiqləşdirin və ya bunun əvəzinə VPN-ə keçin.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) vasitəsilə yazın.
