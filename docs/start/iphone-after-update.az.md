---
layout: guide
lang: az
title: "iPhone yeniləməsindən sonra VPN pozuldu: addım-addım yoxlayın"
description: "iOS yeniləməsindən sonra VPN qoşulmur və ya saytları açmırsa, sadədən mürəkkəbə altı yoxlama."
entrance: open
order: 14.3
---

# iPhone yeniləməsindən sonra VPN pozuldu: addım-addım yoxlayın

[English](iphone-after-update.md)

iOS yeniləməsindən sonra VPN ən çox pulsuz server siyahısının köhnəlməsi, tətbiqin App Store-da yenilənməməsi və ya saxlanmış VPN konfiqurasiyasının yenidən yaradılmalı olması səbəbindən dayanır. Aşağıdakı addımları sadədən mürəkkəbə doğru yerinə yetirin və saytlar açılan kimi dayanın.

## 1. Adi interneti yoxlayın və iPhone-u yenidən başladın

Tətbiqdə VPN-i söndürün və istənilən adi saytı açın. Heç nə açılmırsa, əvvəlcə Wi-Fi və ya mobil interneti yoxlayın, sonra iPhone-u yenidən başladın.

## 2. Server siyahısını yeniləyin

Pulsuz serverlər uzun müddət işləmir.

- [Hiddify](https://apps.apple.com/app/id6596777532) tətbiqində profil kartındakı iki oxlu düyməyə toxunun.
- [Karing](https://apps.apple.com/app/id6472431552) tətbiqində **My Profiles** bölməsini açın və oxlu bulud işarəsinə toxunun.
- Bu kömək etmirsə, [serverlər səhifəsindən](https://proxyworkbench.com/servers.az.html) öz ölkənizdən başqa bir ölkə seçin.

## 3. Tətbiqi App Store-da yeniləyin

App Store-u açın və [Hiddify](https://apps.apple.com/app/id6596777532), [Karing](https://apps.apple.com/app/id6472431552), [Happ - Proxy Utility](https://apps.apple.com/app/id6504287215), [Streisand](https://apps.apple.com/app/id6450534064) və ya [V2Box - V2ray Client](https://apps.apple.com/app/id6446814690) üçün mövcud olan yeniləməni quraşdırın. Böyük iOS buraxılışından sonra tərtibatçılar tez-tez tunel düzəlişləri yayımlayırlar.

## 4. İkinci VPN, Wi-Fi proxy, DNS və tarixi yoxlayın

- **Settings → General → VPN & Device Management** bölməsini açın ([Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web)). Digər VPN-ləri söndürün və **DNS** bəndini yoxlayın: köhnə DNS profili münaqişə yarada bilər.
- **Settings → Wi-Fi** bölməsini açın, şəbəkənizin yanındakı “i” işarəsinə toxunun və **Configure Proxy** bəndini yoxlayın. Kompüterdən paylaşım etmirsinizsə, onu **Off** vəziyyətinə gətirin.
- Tarix və saatın avtomatik quraşdırıldığına əmin olun: yanlış saat şifrələnmiş bağlantıları pozur.

## 5. VPN konfiqurasiyasını silin və yenidən yaradın

1. **Settings → General → VPN & Device Management → VPN** bölməsini açın ([Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web)).
2. Tətbiqin yanındakı “i” işarəsinə, sonra **Delete VPN** düyməsinə toxunun və təsdiqləyin.
3. Tətbiqi yenidən açın, qoşulma düyməsinə toxunun, **Allow** seçin və iPhone-un parol kodunu daxil edin.

IKEv2 profilindən istifadə edirsinizsə, nəzərə alın ki, iOS 26-dan başlayaraq Apple köhnə şifrləri (DES, 3DES, SHA-1 və zəif açar qruplarını) ləğv edib. Sizə AES-256-GCM və SHA2-256 dəstəkli müasir profil lazımdır.

## 6. İkinci tətbiqi sınayın və ya şəbəkə ayarlarını sıfırlayın

Bir tətbiq yenə də işləmirsə, eyni siyahını [beş tətbiq cədvəlindəki](iphone-apps.az.md) ikinci tətbiqə əlavə edin. Son çarə olaraq **Settings → General → Transfer or Reset iPhone → Reset → Reset Network Settings** bölməsini açın ([Apple](https://support.apple.com/guide/iphone/iphea1c2fe48/ios)). Bu, saxlanmış Wi-Fi parollarını və əl ilə əlavə edilmiş VPN-ləri silir, fotolarınızı, tətbiqlərinizi və fayllarınızı isə saxlayır.

Əlaqəli təlimatlar: [İstənilən VPN-i necə söndürmək və ya silmək olar](turn-off-vpn.az.md) · [Qoşulub, amma heç nə açılmır](connected-but-nothing-opens.az.md).

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
