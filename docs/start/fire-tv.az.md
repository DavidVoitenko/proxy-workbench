---
layout: guide
lang: az
title: "Fire TV Stick: VPN tətbiqimizi quraşdırın"
description: "Workbench VPN-i Fire OS 7 və ya daha yeni versiyalı Fire TV-yə quraşdırın, pultla idarə edin və silin."
entrance: open
order: 20.6
---

# Fire TV Stick: VPN tətbiqimizi quraşdırın

[English](fire-tv.md)

**Lazım olan düymə: Qoşulun**

## Mənim Fire TV-mə uyğun gəlirmi?

Settings → My Fire TV (və ya Device & Software) → About bölməsini açın və sistem versiyasını tapın.

- **Fire OS 7 və ya daha yeni:** tətbiqi quraşdırmaq olar. [Amazon siyahısına](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html) görə bunlara Fire TV Stick 4K (2023), 4K Max (2023) və 4K Plus (2025) daxildir. Buraya 3-cü nəsil Stick, Stick Lite və ilk 4K Max daxildir.
- **Fire OS 6 və ya daha köhnə:** quraşdırılmayacaq, çünki tətbiqimiz Android 8 tələb edir, [Fire OS 6 isə Android 7.1-dur](https://developer.amazon.com/docs/fire-tv/fire-os-overview.html).
- **Vega OS:** Android faylımız orada quraşdırılmır. Belə cihazlara, məsələn, 4K Select və 2026-cı il modelləri daxildir, [siyahıya baxın](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html).

Uyğun gəlmirsə, kompüterdən HDMI kabel və ya [öz serveriniz olan yönləndirici](tv-console-router.az.md#təcrübəli-istifadəçilər-üçün-yönləndirici) istifadə edin.

## Android tətbiqimizi quraşdırın

1. Settings → My Fire TV → About bölməsini açın, cihazın adını seçin və orta düyməni 7 dəfə basın. Developer Options görünəcək.
2. Amazon Appstore-da ünvanla fayl yükləyən bir tətbiq, məsələn Downloader quraşdırın.
3. Developer Options bölməsində həmin tətbiq üçün [naməlum mənbələrdən tətbiqlərə icazə verin](https://developer.amazon.com/docs/fire-tv/connecting-adb-to-device.html) (Apps from Unknown Sources və ya Install unknown apps).
4. Orada [yükləmə səhifəsini](https://proxyworkbench.com/download.az.html) açın və `android-armv7.apk` faylını götürün ([hansı fayl](../phone/personal-vpn-android.md#which-file-to-take)). Fire TV onu qəbul etməsə, `android-arm64.apk` götürün.
5. Quraşdırın, **Workbench VPN**-i açın və 3-cü addımdakı icazəni yenidən söndürün.
6. **Qoşulun** düyməsini basın, **Aydındır, qoşul** (həmçinin başqalarının serverləri) və ya **Başqalarının serverləri olmadan** seçin və VPN sorğusuna razılıq verin.

Başqalarının serverləri üzərindən parol daxil etməyin və bank əməliyyatı aparmayın.

## Android tətbiqimizdə pult

- Oxlar parlaq çərçivəni hərəkət etdirir, orta düymə seçir, Back əvvəlki səhifəyə qaytarır.
- **Əsas**, **Ölkələr** və **Daha çox** bölmələrinə keçmək üçün son sətirdən aşağı basın.
- Televizorda kamera yoxdur: öz serverinizin QR kodunu orada skan etmək olmaz.
- Tətbiq Android-in icazə pəncərəsini göstərmədiyini yazarsa, VPN başlaya bilmir. Daimi kimi qurulmuş başqa VPN-i söndürün; bu da kömək etməsə, kabel və ya yönləndirici istifadə edin.

## Tətbiqi silin

**Bağlantını kəsin** düyməsini basın, sonra Fire TV-də Settings → Applications → Manage Installed Applications → Workbench VPN → [Uninstall](https://www.amazon.com/gp/help/customer/display.html?nodeId=G45H7PUWXUSTAY48) bölməsini açın.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
