---
layout: guide
lang: az
title: "iPhone-un əsas ekranında Proxy Workbench"
description: "Safari-də işarəni əlavə edin, ölkə profilini yükləyin və qısayolla qoşulun. Saytların hansı ölkəni gördüyünü yoxlayıb son nəticəni internetsiz də görə bilmək üçün saxlayın."
entrance: open
order: 14.06
---

# iPhone-un əsas ekranında Proxy Workbench

[English](iphone-home-screen.md)

iPhone və ya iPad-də Safari ilə [Proxy Workbench](https://proxyworkbench.com/my.az.html) səhifəsini açın. **Share → Add to Home Screen** seçin. **Open as Web App** görünürsə, açıq saxlayın. **Add** düyməsinə toxunun, sonra internetə qoşulmuş halda yeni işarəyə toxunun.

Serverləri biz tapır, yoxlayır və yeniləyirik. VPN-i [SagerNet və layihəyə töhfə verənlərin hazırladığı sing-box tətbiqi](https://github.com/SagerNet/sing-box-for-apple) yandırır. Tətbiq [GPL 3 və ya daha yeni versiyanın lisenziyası](https://github.com/SagerNet/sing-box-for-apple/blob/main/LICENSE) ilə yayılır. Pulsuz serverləri tanımadığınız şəxslər idarə edir. Onlar hansı saytlara girdiyinizi görə bilərlər. Parol daxil etməkdən və bank xidmətlərindən istifadə etməkdən çəkinin.

## İlk qoşulma

1. “**Quraşdır**”, sonra “[**sing-box tətbiqini App Store-dan quraşdır**](https://apps.apple.com/app/id6785326793)” düyməsinə toxunun. Tətbiq artıq quraşdırılıbsa, quraşdırma addımını ötürün.
2. “**Bütün ölkələr**” seçimini saxlayın və ya “**Ölkə seç**” düyməsinə toxunun. “**sing-box tətbiqinə əlavə et**”, sonra **Open** düyməsinə toxunub profilin əlavə edilməsini təsdiqləyin. sing-box-da **Import**, sonra **Create** düyməsinə toxunun.
3. İlk dəfə sing-box-da **Install Network Extension**, sonra **Allow** düyməsinə toxunun və iPhone-un passcode kodunu daxil edin. Yeni profili seçin və ▶︎ düyməsinə toxunun. Quraşdırma səhifəsində “**VPN-i yoxla**” düyməsinə toxunun.

Ayrı-ayrı saytlar üçün ölkə seçmək və ya reklamları bloklamaq istəyirsiniz? 2-ci addımda “**Bütün ölkələr**” seçimini saxlayın və “**Tənzimlənən profil**” xanasını işarələyin. Əvvəlcə bu xana boş olur. Səhifə GitHub-dakı siyahını yoxlayır. Profil tapılmazsa, adi profil seçilmiş qalır. Yenidən adi profili seçmək üçün işarəni götürün. sing-box-da [Groups](iphone-auto-switch.az.md) bölməsini açın. Hər iki profili artıq əlavə etmisinizsə, adi profilə qayıtmaq üçün onu sing-box-da seçin.

## Böyük düymə ilə qoşulma

1. **Shortcuts** tətbiqində **+** düyməsinə toxunun və **sing-box** axtarın. **Start sing-box** əməlini əlavə edin və indicə istifadə etdiyiniz Proxy Workbench profilini seçin.
2. Qısayola **Proxy Workbench** adını verin. Onu Shortcuts tətbiqində işə salın və sing-box-da bağlantını yoxlayın.
3. Veb tətbiqimizdə “**Bir toxunuşla qoşulma**” bölməsini açıb “**Öz Proxy Workbench qısayolumdan istifadə et**” seçimini yandırın. İndi “**Qoşul**” düyməsi [həmin qısayolu işə salır](https://support.apple.com/en-us/guide/shortcuts/apd624386f42/ios). iOS təsdiq istəyə bilər. Bu seçimi söndürsəniz, “**Quraşdır**” düyməsi qayıdacaq. VPN-i sing-box-da söndürün.

[Start sing-box](https://github.com/SagerNet/sing-box-for-apple/blob/main/IntentsExtension/ServiceIntents.swift) iOS 16 və sonrakı versiyalar üçün nəzərdə tutulub. Görünən əməllər tətbiqin və iOS-un versiyasından asılıdır. Bu əməl yoxdursa, iOS 16.4 və sonrakı versiyalarda Apple-ın [Set VPN](https://support.apple.com/en-us/101583) əməlini sınayın. **Connect** seçimini və **sing-box** VPN konfiqurasiyasını seçin. Siyahıda yoxdursa, sing-box-da qoşulun. Keçid yalnız profili əlavə edir. VPN-i ayrıca yandırmaq lazımdır.

Ölkəni dəyişmək üçün yeni profil əlavə edib onu sing-box-da seçin. Qısayolda profil göstərilibsə, orada da yeni profili seçin.

## Yoxlamanın nəticəsi nə deməkdir?

“**VPN-i yoxla**” düyməsinə toxunduqda səhifə Cloudflare-dən IP ünvanınızın hansı ölkəyə aid göründüyünü soruşur. Nəticəni olduğunuz ölkə ilə müqayisə edin. Səhifəni bağlamadan yenidən yoxlasanız, hər iki ünvan da müqayisə edilir. Nəticə yalnız ipucu verir. VPN öz ölkənizdəki serverdən istifadə edə bilər, ünvanı proksi də dəyişə bilər. VPN-in qoşulu olduğunu yalnız iOS və sing-box təsdiqləyə bilər. Ətraflı məlumat üçün [bağlantını yoxlayın](https://proxyworkbench.com/vpn-check.az.html).

Əsas ekrandakı işarədən daxil olun və “**Əsas ekrana əlavə et**” bölməsində “**Oflayn nüsxəni saxla**” seçimini yandırın. “**İnternetsiz istifadəyə hazırdır**” yazısını gözləyin. Cihazda səhifə, seçdiyiniz profilin adı, son yoxlamadakı ölkə və vaxt, eləcə də açıq serverlərin sayı saxlanır. IP ünvanınız saxlanmır. Seçimi söndürsəniz, nüsxə silinəcək. Safari və işarədən açılan səhifə parametrləri ayrı saxlaya bilər. İnternetsiz yalnız son yoxlamanın nəticəsini görürsünüz.

## İşləmir?

- **Ölkə dəyişmədi?** Server öz ölkənizdə ola bilər. sing-box-da profili və VPN düyməsini yoxlayın. Başqa ölkə seçib “**VPN-i yoxla**” düyməsinə yenidən toxunun.
- **İnternet yoxdur?** Wi-Fi şəbəkəsinə qoşulun və ya mobil interneti yandırın, sonra “**VPN-i yoxla**” düyməsinə toxunun.
- **Siyahı bir gündən çoxdur yenilənməyib?** “**Siyahını yenilə**” düyməsinə toxunub sing-box-da profili yeniləyin.

1. Profil əlavə olunmursa, “**İşləmir?**” bölməsini açın. Ünvanı kopyalayıb sing-box-da yeni uzaq profilə yapışdırın. Profilə **Proxy Workbench** adını verin.
2. Qısayol işləmirsə, adını və profilini yoxlayın. VPN-i sing-box-da yandırmağa çalışın.
3. Ölkələrin siyahısını yeniləyib başqa profil sınayın. [iPhone-da kompütersiz VPN](iphone-without-computer.az.md) təlimatına baxın.

Nəsə işləmir? Süni intellektdən soruşun və ya [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) vasitəsilə layihəyə yazın.
