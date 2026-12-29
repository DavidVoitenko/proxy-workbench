---
layout: guide
lang: az
title: "VPN ilə Samsung və LG televizorları"
description: "Bizim VPN tətbiqimiz Tizen və ya webOS-a quraşdırılmır. Ev şlüzündən, yaxud televizorun yanındakı kompüter və ya telefondan istifadə edin."
entrance: open
order: 20.3
---

# VPN ilə Samsung və LG televizorları

[English](tv-samsung-lg.md)

Samsung televizorları Tizen, LG televizorları isə webOS sistemində işləyir. Tətbiqimizi onlara quraşdırmaq olmur. Şəbəkə ayarları ünvan, maska, şlüz və DNS yazmağa imkan verir ([Samsung](https://www.samsung.com/us/support/troubleshoot/TSG10002209/), [LG](https://www.lg.com/us/support/help-library/lg-tv-how-to-manually-change-the-dns-server-settings--20150576570174)), amma HTTP proxy menyusu yoxdur, ona görə proqramımızdakı ünvanı və portu daxil etmək olmur.

## Ev şlüzü vasitəsilə

**Nə lazımdır:** həmişə açıq qalan və yönləndiriciyə kabellə qoşulu Linux kompüteri. Əvvəlcə [şlüzü quraşdırın](home-gateway.az.md): o, televizor üçün dörd rəqəmi göstərir.

1. Samsung: Settings → General (və ya Connection) → Network → Network Status → IP Settings bölməsini açın. IP setting və DNS setting seçimlərini Enter manually edin.
2. webOS 6 və ya daha yeni LG: All Settings → General → Network bölməsini açın, kabelli və ya Wi-Fi bağlantısını, sonra Edit seçin (Wi-Fi üçün: Advanced Wi-Fi Settings). Set Automatically seçimini söndürün. Köhnə modellərdə All Settings → Network və ya Connection bölməsindən başlayın.
3. Şlüzdən alınan IP ünvanını, alt şəbəkə maskasını, şlüzü və DNS-i daxil edib qoşulun.
4. Geri qayıtmaq üçün hər şeyi yenidən avtomatik edin.

Yönləndiricidə [IPv6-nı da yoxlayın](home-gateway.az.md#ipv6-nı-yoxlayın), yoxsa trafikin bir hissəsi VPN-dən yan keçəcək.

<a id="through-a-windows-computer"></a>

## Windows kompüteri vasitəsilə

Televizor kompüterin öz Wi-Fi şəbəkəsinə qoşulur.

1. Proxy Workbench-də **Internet** (İnternet) seçin, **Connect** (Qoşulun) düyməsinə basın, **All ways and settings** (Bütün üsullar və ayarlar) bölməsini açın və **Entire computer** (Bütün kompüter) seçimini yandırın. Windows soruşanda **Yes** basın.
2. Windows-da Settings → Network & internet → Mobile hotspot bölməsini açın və onu yandırın.
3. Televizorda həmin Wi-Fi şəbəkəsinə qoşulun.

Bəzi Windows versiyaları adi bağlantını VPN-dən yan keçərək paylaşır. Televizor yenə də adi ölkənizi göstərirsə, şlüzdən və ya [kompüterdən kabeldən](xbox.az.md#ethernet-cable-from-a-windows-computer) istifadə edin.

## Kompüterin və ya telefonun ekranını göstərin

Bu halda video öz VPN-i ilə cihazınızda oynayır, televizor isə yalnız şəkli göstərir.

- Ən sadə yol kompüterdən HDMI kabelidir.
- Kabelsiz: Windows-da [Win+K](https://support.microsoft.com/en-us/windows/hardware/display-graphics/screen-mirroring-and-projecting-to-your-pc-or-wireless-display) basın, Mac-da [ekran əks etdirməsindən](https://support.apple.com/guide/mac-help/stream-video-and-audio-with-airplay-mchld7e543a0/mac) istifadə edin, telefondan isə [Samsung əks etdirməsinə](https://www.samsung.com/us/support/answer/ANS10001896/) və ya [LG əks etdirməsinə](https://www.lg.com/us/support/help-library/mirror-your-smartphone-to-your-lg-tv-wirelessly--20155311499809) baxın. Hər model bunların hamısını dəstəkləmir.
- Bütün ekranı əks etdirin. Videonun içindəki yayım düyməsi televizorun videonu VPN-dən yan keçərək özü yükləməsinə səbəb olur.
- Əks etdirmə VPN ayarı xətası bildirirsə, Samsung VPN-i söndürməyi məsləhət görür. Bu halda kabeldən istifadə edin. Bəzi ödənişli xidmətlər ekran əks etdirməsinə icazə vermir.

Telefonun giriş nöqtəsi kömək etmir: telefon tətbiqimiz VPN-i ünvan və portla paylaşır, bu televizorlarda isə onları yazmağa yer yoxdur.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
