---
layout: guide
lang: az
title: "VPN üzərindən Apple TV"
description: "Apple TV-də (tvOS 17 və ya daha yeni) öz serveriniz üçün pulsuz App Store tətbiqi ilə VPN qurun və ya tətbiq quraşdırmadan Linux ev şlüzündən istifadə edin."
entrance: open
order: 20.8
---

# VPN üzərindən Apple TV

[English](apple-tv.md)

Öz tətbiqimiz Apple TV-də işləmir. İki əsas seçiminiz var: Apple TV-də (tvOS 17 və ya daha yeni) pulsuz üçüncü tərəf VPN tətbiqi quraşdırıb öz serverinizi və ya açıq siyahımızı əlavə etmək, yaxud Apple TV-yə heç nə quraşdırmadan kabel ilə qoşulu Linux kompüterində [ev şlüzümüzü](home-gateway.az.md) işə salmaq.

## 1. Apple TV-də pulsuz App Store tətbiqi (tvOS 17 və ya daha yeni)

[tvOS 17](https://developer.apple.com/documentation/tvos-release-notes/tvos-17-release-notes) versiyasından bəri Apple TV HD və Apple TV 4K yerli VPN tətbiqlərini dəstəkləyir. Bu tətbiqlər App Store-da pulsuzdur və tətbiqdaxili alış tələb etmir (ABŞ mağazasında yoxlanıb; bu layihədən kənar hazırlanıb və əlçatanlıq Apple hesabınızın ölkəsindən asılıdır):

- **Karing** ([App Store](https://apps.apple.com/app/id6472431552), tərtibatçı Supernova Nebula LLC, tvOS 17.0 və ya daha yeni).
- **Happ - Proxy Utility for TV** ([App Store](https://apps.apple.com/app/id6748297274), tərtibatçı Flyfrog LLC, tvOS 17.6 və ya daha yeni).

Addımlar:

1. Apple TV-də App Store-u açın və **Karing** və ya **Happ - Proxy Utility for TV** quraşdırın. Bənzər saxta tətbiq quraşdırmamaq üçün tərtibatçının adını yoxlayın.
2. [Öz serveriniz](i-have-a-key.az.md) üçün keçid hazırlayın və ya [serverlər səhifəsindən](https://proxyworkbench.com/servers.az.html) ölkə siyahısı keçidini kopyalayın.
3. Keçidi Apple TV-yə əlavə etmək üçün tətbiqin idxal ekranını izləyin (telefondan və ya veb ünvandan).
4. Bağlantını başladın və tvOS VPN sorğusuna icazə verin.

Açıq siyahıdakı pulsuz serverlər tanımadığınız şəxslərə məxsusdur və onlar hansı saytların açıldığını görür: bu serverlərlə vacib hesablara və ya banka daxil olmayın ([Bu nə qədər təhlükəsizdir?](is-it-safe.az.md)).

## 2. Linux-da ev şlüzü (Apple TV-də tətbiq olmadan)

Köhnələr daxil olmaqla istənilən Apple TV modelində yönləndiricinizi dəyişmədən işləyir. Yönləndiriciyə Ethernet kabeli ilə qoşulu, daim işləyən və Docker olan Linux kompüterinə ehtiyacınız var. Əvvəlcə [mənə uyğundurmu](home-gateway.az.md#mənə-uyğun-gələcəkmi) bölməsini yoxlayın.

1. Konteyneri başladın və [bütün ev üçün VPN](home-gateway.az.md#quraşdırma) təlimatındakı `steps` komandasını işə salın.
2. Apple TV-də **Settings → Network** bölməsini açın və **Wi-Fi** və ya **Ethernet** bağlantınızı seçin.
3. **Configure IP** bölməsini açın, **Manual** seçin və `steps` nəticəsində göstərilən cihaz IP ünvanını, alt şəbəkə maskasını və yönləndiricini (konteyner ünvanı) daxil edin.
4. **Configure DNS** bölməsini açın, **Manual** seçin və konteyner ünvanını daxil edin.
5. Trafikin yalnız IPv4 olan şlüzdən yan keçməməsi üçün yönləndirici ayarlarında IPv6-nı söndürün ([IPv6-nı yoxlayın](home-gateway.az.md#ipv6-nı-yoxlayın)).

Apple TV-ni adi internetə qaytarmaq üçün **Configure IP** və **Configure DNS** seçimlərini yenidən **Automatic** vəziyyətinə çevirin.

## Digər üsullar

- **AirPlay ilə bütün ekranın yansıtılması:** Mac, iPhone və ya iPad-də VPN-i yandırın və bütün ekranı Apple TV-yə yansıdın ([Apple AirPlay](https://support.apple.com/en-us/102661)). Video pleyerin içindəki AirPlay düyməsi VPN-dən yan keçir, çünki Apple TV videonu özü yükləyir.
- **HDMI kabeli və ya yönləndirici:** kompüteri HDMI ilə qoşun və ya [öz serverinizlə yönləndirici](tv-console-router.az.md#təcrübəli-istifadəçilər-üçün-yönləndirici) qurun.

Adi Apple TV modellərinin Wi-Fi ayarlarında əl ilə proxy menyusu yoxdur; tvOS-da əl ilə proxy MDM konfiqurasiya profilləri tələb edir.

Nəsə işləmir? Süni intellektdən soruşun və ya [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən layihəyə yazın.
