---
layout: guide
lang: az
title: "Zoom və video görüşlər"
description: "Donan və ya qoşulmayan Zoom zənglərini düzəldin, video görüşlər üçün uyğun server seçin."
entrance: open
order: 32
---

# Zoom və video görüşlər

[English](zoom.md)

Zoom görüşləri donur, səs kəsilir və ya şəbəkənizdə qoşulmur.

## Nə etməli

1. [Zoom-un şəbəkə təlimatı](https://support.zoom.com/hc/en/article?id=zm_kb&sysparm_article=KB0060548) real vaxt rejimində səs və video üçün veb proxy-lərdən yan keçməyi tövsiyə edir, çünki proxy-lər gecikmə əlavə edir. Zoom-un IP ünvanınızı görməsinə razısınızsa, onu [VPN-dən bir proqram](one-program.az.md) ilə istisna edə bilərsiniz.
2. Şəbəkəniz Zoom-u bloklayırsa, Proxy Workbench-i açın, **Internet** (İnternet) seçin, **Connect** (Qoşulun) düyməsinə basın və **Entire computer** (Bütün kompüter) seçimini yandırın ([VPN-dən nəyin keçdiyini seçin](whole-computer.az.md)) ki, Zoom-un UDP media axınları ([Zoom Dəstək](https://support.zoom.com/hc/en/article?id=zm_kb&sysparm_article=KB0060548) məlumatına görə 3478, 3479 və 8801-dən 8810-dək portlar) VPN-dən keçsin.
3. **Country** (Ölkə) altında yaxın bir ölkə seçin ([Ölkə seçin](choose-country.az.md)).
4. Sürəti və sabitliyi yoxlamaq üçün görüşdən əvvəl **Speed and cleanliness** (Sürət və təmizlik) düyməsinə basın ([Sürəti və ünvanı yoxlayın](check-connection.az.md)).
5. Mikrofon və kameranızı yoxlamaq üçün qısa sınaq zənginə qoşulun.

## Android telefonda

1. [Workbench VPN](phone-android.az.md)-i açın, **Nə üçün: hər şey** bölməsinə toxunun və **Zənglər** seçin.
2. **Qoşulun** düyməsinə toxunun, sonra səs gecikirsə **Daha çox** → **Oyunlar və zənglər** altında UDP gecikməsini yoxlayın.

Pulsuz ictimai serverlər zəng zamanı yavaşlaya və ya kəsilə bilər. İş zəngləri və ya uzun görüşlər üçün [öz serveriniz](own-server.az.md) daha sabitdir.

## İşləmirsə

- Kəsik-kəsik səs və ya görüntü. Daha yaxın ölkə seçin və ya **Another server** / **Başqa server** düyməsinə basın, zəng zamanı HD videonu söndürün.
- Zoom şəbəkə xətası göstərir. **Entire computer** (Bütün kompüter) seçiminin aktiv olduğunu təsdiqləyin. İş və ya məktəb şəbəkələrində sərt təhlükəsizlik divarları UDP-ni tamamilə bloklaya bilər.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
