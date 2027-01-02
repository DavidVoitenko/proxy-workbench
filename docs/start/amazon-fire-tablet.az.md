---
layout: guide
lang: az
title: "Amazon Fire planşetində VPN"
description: "Fire planşetinizdə Fire OS 7 və ya daha yeni versiyanın işlədiyini yoxlayın, sonra Workbench VPN quraşdırın və ya Wi-Fi proxy istifadə edin."
entrance: open
order: 3.7
---

# Amazon Fire planşetində VPN

[English](amazon-fire-tablet.md)

Amazon Fire planşetlərində Google Play yoxdur, köhnə Fire OS versiyaları isə Workbench VPN (Android tətbiqi) üçün çox köhnədir.

## Fire OS versiyanızı yoxlayın

Fire OS versiyasını görmək üçün **Settings → Device Options → System Updates** bölməsini açın (baxın: [Amazon-un planşet modelləri siyahısı](https://developer.amazon.com/docs/device-specs/ft-identify-tablet-devices)):

- [Fire OS 8](https://developer.amazon.com/docs/fire-tablets/fire-os-8) (Android 11, API 30 əsasında) Android versiyası tələbinə uyğundur. Məsələn, Fire 7 (12-ci nəsil, 2022), Fire HD 8 (12-ci nəsil, 2022 və 2024), Fire HD 10 (13-cü nəsil, 2023) və Fire Max 11 (13-cü nəsil, 2023).
- [Fire OS 7](https://developer.amazon.com/docs/fire-tablets/fire-os-7) (Android 9 əsasında) də uyğundur.
- Fire OS 6 (Android 7.1 əsasında) və ya daha köhnə: Workbench VPN Android 8 və ya daha yeni versiya tələb edir və quraşdırılmayacaq. [Telefondan](share-from-phone.az.md) və ya [kompüterdən](tv-console-router.az.md#old-phone) Wi-Fi proxy, yaxud [yönləndirici](home-router.az.md) istifadə edin.

## Fire OS 7 və daha yeni versiyalarda Android tətbiqini quraşdırın

1. Planşetdə Silk Browser-i açın, [yükləmə səhifəsinə](https://proxyworkbench.com/download.az.html#android) keçin və `ARM64` `.apk` faylını yükləyin. Quraşdırılmasa, `ARMv7` faylını sınayın.
2. **Settings → Security & Privacy → Apps from Unknown Sources** (və ya Install unknown apps) bölməsini açın.
3. Silk Browser-ə (və ya `.apk` faylını açacağınız fayl menecerinə) tətbiq quraşdırmağa icazə verin.
4. Yüklənmiş `.apk` faylını açın və **Quraşdır** düyməsinə toxunun.
5. 2-ci addımdakı ayara qayıdıb bu icazəni yenidən söndürün.
6. Workbench VPN-i açın, **Başla**, sonra **Qoşul** düyməsinə toxunun və VPN sorğusunu təsdiqləyin.

Pulsuz serverlər tanımadığınız şəxslərə məxsusdur və onlar hansı saytları açdığınızı görə bilirlər. Onlarda bank tətbiqlərindən və parollardan istifadə etməyin ([Bu nə qədər təhlükəsizdir?](is-it-safe.az.md)).

## İşləmirsə

- **“Paketin təhlilində problem var idi.”** Çox vaxt planşetdə Fire OS 6 və ya daha köhnə versiya (Android 7.1 və ya daha köhnə) olur, yaxud fayl tam yüklənməyib. Faylı silin və əvvəlcə Fire OS versiyanızı yoxlayın.
- Yanlış arxitektura xətası. Eyni yükləmə səhifəsindən `ARMv7` `.apk` faylını sınayın.
- Naməlum tərtibatçı haqqında xəbərdarlıq. Amazon Appstore-dan kənarda bu adi haldır. Xəbərdarlıqda zərərli proqram və ya virus qeyd olunursa, dayanın və təhlükəsizlik yoxlamalarını söndürməyin.
- Başqa seçim lazımdır. VPN-i [kompüterdən](tv-console-router.az.md#old-phone) və ya [Android telefondan](share-from-phone.az.md) Wi-Fi proxy üzərindən paylaşın.

Nəsə işləmir? Süni intellektdən soruşun və ya [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən layihəyə yazın.
