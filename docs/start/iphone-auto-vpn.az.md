---
layout: guide
lang: az
title: "iPhone-da VPN-in avtomatik başlaması: tanımadığınız Wi-Fi və seçilmiş tətbiqlər"
description: "Shortcuts və Connect On Demand ilə iPhone-da VPN-in avtomatik yandırılması və konfiqurasiya profili generatorumuzun dəstəklədikləri."
entrance: open
order: 14.1
---

# iPhone-da VPN-in avtomatik başlaması: tanımadığınız Wi-Fi və seçilmiş tətbiqlər

[English](iphone-auto-vpn.md)

Kompüter olmadan da iPhone Apple-ın **Shortcuts** tətbiqi ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)) və [Karing](https://apps.apple.com/app/id6472431552) vasitəsilə seçilmiş tətbiqi açanda və ya ev Wi-Fi şəbəkəsindən çıxanda VPN-i avtomatik yandıra bilər. VPN-i daim aktiv saxlamaq üçün iOS **Connect On Demand** funksiyasından istifadə edin ([Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web)).

## Seçilmiş tətbiqlə

Hiddify-da tuneli tətbiqdən kənarda başlatmaq üçün Shortcuts əməliyyatı yoxdur, ona görə **Karing** istifadə edin. iOS-un VPN konfiqurasiyasını saxlaması üçün əvvəlcə Karing-in içində bir dəfə əl ilə qoşulun.

1. **Shortcuts** tətbiqini açın və **Automation** vərəqinə keçin.
2. **+** işarəsinə toxunun və **App** seçin.
3. İstədiyiniz tətbiqi seçin, **Is Opened** işarəsini saxlayın, **Run Immediately** seçin və **Next** düyməsinə toxunun.
4. **New Blank Automation** düyməsinə toxunun, **Karing** axtarın, onun VPN keçid əməliyyatını əlavə edin və **ON** açarını aktiv edin.
5. **Done** düyməsinə toxunun. Tətbiqi bağlayanda VPN-i söndürmək üçün **Is Closed** və sönülü açarla ikinci avtomatlaşdırma yaradın.

Bəzi iOS versiyalarında Karing-in Shortcuts keçidi vəziyyəti yeniləməyə bilər: belə olarsa, qalxana birbaşa Karing-in içində toxunun.

## Tanımadığınız Wi-Fi-də

Shortcuts istənilən naməlum Wi-Fi yerinə adlı şəbəkələrə görə işə düşür, ona görə ev şəbəkənizi seçin:

1. **Shortcuts** tətbiqində **Automation → + → Wi-Fi** açın ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)).
2. Ev şəbəkənizi seçin, ondan ayrılma variantını işarələyin, **Run Immediately** seçin və VPN-i yandırmaq üçün **Karing** əməliyyatını əlavə edin.
3. Ev şəbəkənizə qoşulanda **Karing** tətbiqini söndürən ikinci avtomatlaşdırma yaradın.

VPN-i həmişə qoşulu saxlamaq üçün **Settings → VPN** bölməsini açın, **Karing** yanındakı “i” işarəsinə toxunun və **Connect On Demand** (yaxud Karing daxilində **Always keep connected**) seçimini yandırın.

VPN özü-özünə yandırılırsa və onu dayandırmaq istəyirsinizsə, [İstənilən VPN-i necə söndürmək və ya silmək olar](turn-off-vpn.az.md) təlimatına baxın.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
