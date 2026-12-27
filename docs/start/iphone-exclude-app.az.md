---
layout: guide
lang: az
title: "iPhone-da bir tətbiq üçün VPN-i söndürmək"
description: "iOS niyə adətən bir tətbiqi VPN-dən çıxarmağa icazə vermir və iPhone-da hansı praktik çıxış yolları var."
entrance: open
order: 14.4
---

# iPhone-da bir tətbiq üçün VPN-i söndürmək

[English](iphone-exclude-app.md)

iOS adətən adi VPN tətbiqinin başqa bir tətbiqi adına görə istisna etməsinə icazə vermir. Apple Per-App VPN qaydalarını yalnız təşkilat tərəfindən MDM ilə idarə olunan cihazlarla məhdudlaşdırır ([Apple](https://support.apple.com/guide/deployment/depae3d361d0/web)). Buna görə nə [Hiddify](https://apps.apple.com/app/id6596777532), nə də [Karing](https://apps.apple.com/app/id6472431552) tətbiqində Android-dəki kimi tətbiq istisna siyahısı yoxdur.

## Bunun əvəzinə nə istifadə etməli

### 1. Sayt adına (domenə) görə qayda

Bir xidmət VPN-i qəbul etmirsə, onun domenini (məsələn, bankınızın domenini) [Karing](https://apps.apple.com/app/id6472431552) və ya [Streisand](https://apps.apple.com/app/id6450534064) tətbiqindəki birbaşa yönləndirmə qaydalarına əlavə edin. Həmin domenə sorğular birbaşa gedir, digər trafik isə VPN daxilində qalır.

### 2. Həmin tətbiq açıq olanda VPN-i söndürün

Apple-ın **Shortcuts** tətbiqi ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)) və **Karing** ilə iki avtomatlaşdırma yaradın:

1. **Automation → + → App**: tətbiqi seçin, **Is Opened** işarələyin, **Run Immediately** seçin və VPN-i söndürmək üçün **Karing** əməliyyatını əlavə edin.
2. **Is Closed** ilə **Karing** tətbiqini yenidən yandıran ikinci avtomatlaşdırma yaradın.

Tam addımlar üçün [iPhone-da VPN-in avtomatik başlaması](iphone-auto-vpn.az.md) təlimatına baxın. Nəzərə alın ki, həmin tətbiq açıq olanda iPhone-un bütün trafiki VPN olmadan birbaşa gedir.

### 3. Tətbiq daxilində regional qaydalar

Quraşdırma zamanı hazırda olduğunuz ölkəni seçin: [Hiddify](https://apps.apple.com/app/id6596777532) tətbiqində **Region** və ya [Karing](https://apps.apple.com/app/id6472431552) tətbiqində **Country Or Region**. Bu, öz siyahınızı yaratmadan bir çox yerli saytı avtomatik birbaşa yönləndirir.

### 4. Evdəki kompüter vasitəsilə

iPhone kompüterdəki Proxy Workbench vasitəsilə **Without apps, over this Wi-Fi** (Tətbiqsiz, bu Wi-Fi ilə) ilə qoşulduqda ([təlimat](phone-iphone.az.md#2-tətbiqsiz-bu-wi-fi-üzərindən)), kompüterdə **All ways and settings** (Bütün üsullar və ayarlar) **→ Choose which sites go through the connection** (Hansı saytların bağlantıdan keçəcəyini seçin) **→ All except** (Bunlardan başqa hamısı) bölməsini açın, domenləri əlavə edin və **Save** (Saxla) düyməsinə basın.

Android-də və kompüterlərdə tək bir tətbiqi adına görə istisna etmək birbaşa işləyir ([VPN vasitəsilə bir proqram](one-program.az.md)).

## Yadda saxlayın

Birbaşa gedən istənilən sayt və ya tətbiq əsl IP ünvanınızı görür, internet provayderiniz də onu açdığınızı görür. Bank, parollar və ödənişlər üçün birbaşa bağlantı adətən tanımadığınız şəxslərin pulsuz serverlərindən daha təhlükəsizdir.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
