---
layout: guide
lang: az
title: "Smart TV və TV pristavkalar üçün pulsuz VPN"
description: "Workbench VPN-i birbaşa Android TV, Google TV və Fire TV (Fire OS 8+) cihazlarına quraşdırın. Samsung, LG və Apple TV üçün real seçimlər."
entrance: open
order: 65
---

# Smart TV və TV pristavkalar üçün pulsuz VPN

[English](free-vpn-tv.md)

Android TV, Google TV (Android 10+) və Fire TV (Fire OS 8+) cihazlarında **Workbench VPN** tətbiqini hesabsız və pulsuz olaraq birbaşa televizora quraşdıra bilərsiniz. Samsung (Tizen), LG (webOS), Apple TV (tvOS) və Roku cihazlarında tətbiqimiz quraşdırılmır, ona görə HDMI ekran əks etdirmə, ruter və ya aşağıdakı başqa seçimdən istifadə edin.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.az.html">Proxy Workbench-i yükləyin</a></p>

## Android TV, Google TV və ya Fire TV-yə necə quraşdırmalı

1. Televizorunuzun sistemini **Ayarlar → Haqqında** (`Settings → About`) bölməsində yoxlayın ([marka təlimatı](tv-brands.az.md)). Android 10 və ya daha yeni, yaxud Fire OS 8 və ya daha yeni versiya lazımdır ([Fire TV təlimatı](fire-tv.az.md)).
2. APK faylını (`android-arm64.apk`, rədd edilərsə `android-armv7.apk`) TV brauzeri/Downloader vasitəsilə [yükləmə səhifəsindən](https://proxyworkbench.com/download.az.html), USB yaddaş kartı ilə və ya Android telefondan **Wi-Fi ilə paylaşın** seçimi ilə televizora göndərin ([ətraflı](android-tv.az.md)).
3. Tərtibatçı seçimlərini açın (Build/cihaz adına 7 dəfə OK basın) və brauzeriniz, Downloader və ya fayl meneceri üçün naməlum tətbiqlərin quraşdırılmasına icazə verin.
4. **Workbench VPN** tətbiqini quraşdırıb açın. Fokus **Qoşulun** düyməsindədir: **OK** basın, **Aydındır, qoşul** və ya **Başqalarının serverləri olmadan** seçin və Android VPN sorğusunu təsdiqləyin.
5. Sonra naməlum tətbiqlər icazəsini söndürün. Yenidən başladıqdan sonra həmişə aktiv VPN istəyirsinizsə, **Daha çox → Avtomatik yandır** bölməsindən istifadə edin.

Pulsuz serverləri tanımadığınız şəxslər işlədir və video zamanı bağlantı kəsilə bilər: onlardan vacib hesablarınıza daxil olmayın ([Bu nə qədər təhlükəsizdir?](is-it-safe.az.md)). Sabit gündəlik baxış üçün [öz serveriniz](own-server.az.md) daha yaxşı işləyir.

## Tətbiqi Samsung, LG və ya Apple TV-yə quraşdırmaq olarmı?

Xeyr. İstehlakçı Samsung (Tizen), LG (webOS), Apple TV (tvOS), Roku, VIDAA və Titan OS modelləri Android APK fayllarını işlədə bilmir. Bunun əvəzinə kompüterdən HDMI kabeli və ya bütün ekranın əks etdirilməsini, [öz serveriniz](tv-console-router.az.md) olan ruteri, Linux [ev şlüzünü](home-gateway.az.md) və ya tvOS 17+ üçün pulsuz App Store VPN-ni istifadə edin ([Samsung və LG](tv-samsung-lg.az.md), [Apple TV](apple-tv.az.md)).

## TV pristavkama hansı APK faylı uyğun gəlir?

Əvvəlcə `android-arm64.apk` faylını sınayın. Televizor və ya pristavka onu uyğunsuz kimi rədd edərsə, eyni [yükləmə səhifəsindən](https://proxyworkbench.com/download.az.html#android) `android-armv7.apk` faylını quraşdırın.

## Telefonun video pleyerindən yayım (Cast) telefonun VPN-indən istifadə edirmi?

Adətən yox. Video pleyerdəki Cast və ya AirPlay düyməsi televizora videonu birbaşa yükləməyi deyir və telefonun VPN-indən yan keçir. Bunun əvəzinə bütün ekranı əks etdirin və ya kompüteri HDMI ilə qoşun (bəzi ödənişli xidmətlər ekran əks etdirməni bloklayır).

## İşləmirsə

- **APK quraşdırılmır.** Android 10 və ya daha yeni olduğunu yoxlayın və `android-armv7.apk` sınayın.
- **Android VPN sorğusu çıxmır.** Bəzi TV pristavkalarda sistem VPN dialoqu çıxarılıb. Bunun əvəzinə HDMI kabeli və ya ruterdən istifadə edin.
- **Əl ilə proksi paylaşımı dayanandan sonra televizorda internet itdi.** Televizorun şəbəkə ayarlarında əl ilə proksini söndürün.
- **Pulsuz serverlərdə video donur və ya dayanır.** Başqa ölkəyə keçin və ya [öz serverinizdən](own-server.az.md) istifadə edin.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
