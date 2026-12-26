---
layout: guide
lang: az
title: "Android TV, Google TV, TV qutuları, Apple TV, Samsung və LG"
description: "Tətbiqi Android TV, Google TV və Fire TV-də quraşdırın, Apple TV, Samsung və LG üçün işləyən yolları öyrənin."
entrance: open
order: 20
---

# Android TV, Google TV, TV qutuları, Apple TV, Samsung və LG

[English](android-tv.md)

Android TV, Google TV, TV qutuları və Fire TV-də (APK faylları quraşdırıla bilən modellərdə) tətbiq birbaşa televizora quraşdırılır. Android olmayan televizorlar və Apple TV üçün yönləndirici, bütün ekranın yansıtılması, HDMI kabeli və ya mövcuddursa proxy ayarından istifadə edin.

Televizorunuzda hansı sistemin olduğunu bilmirsiniz? [Televizoruma hansı yol uyğundur](tv-brands.az.md). Fire TV Stick üçün [Fire TV](fire-tv.az.md) səhifəsinə baxın (Fire OS 8 və ya daha yeni versiya lazımdır). Tizen və webOS üçün [Samsung və LG](tv-samsung-lg.az.md) səhifəsinə baxın.

**Lazım olan düymə: Qoşulun**

## Android TV, Google TV, TV qutusu və ya Fire TV-də

Android 10 və ya daha yeni versiya lazımdır. `android-arm64.apk` faylını götürün. Televizor onu qəbul etməsə, `android-armv7.apk` götürün. Baxın: [hansı faylı götürməli](../phone/personal-vpn-android.md#which-file-to-take).

### APK faylını televizora necə köçürməli

- **Televizordakı brauzer və ya Downloader ilə.** Televizorda brauzeri və ya Downloader tətbiqini açın, [yükləmə səhifəsinə](https://proxyworkbench.com/download.az.html) keçin və Android APK faylını yükləyin.
- **USB fleş yaddaşla.** APK-nı kompüterdə yükləyin, fleş yaddaşa köçürün, televizora qoşun və fayl meneceri ilə açın.
- **Android telefondan Wi-Fi ilə paylaşaraq.** Telefonda **Workbench VPN**-i açın və **Daha çox → Tətbiqi paylaş → GitHub açılmır? → Wi-Fi ilə paylaşın** seçin. Eyni Wi-Fi-dəki televizor brauzerində və ya Downloader-də telefonda göstərilən ünvanı açın, kodu daxil edin və APK-nı hətta internetsiz yükləyin.

### Quraşdırmaya icazə verin və pultla qoşulun

Menyu adları sistem versiyasından asılı olaraq bir qədər fərqlənə bilər.

- Android TV və Google TV-də Settings → System → About (köhnə Android TV-də: Settings → Device Preferences → About) bölməsini açın, Android TV OS build (və ya Build) sətrini seçin və Developer options açılması üçün OK düyməsini 7 dəfə basın. Sonra Settings → Apps → Security & restrictions (və ya Special app access → Install unknown apps) bölməsini açın və brauzer, Downloader və ya fayl menecerinə icazə verin.
- Fire TV-də Settings → My Fire TV (və ya Device & Software) → About bölməsini açın, cihazın adında Select düyməsini 7 dəfə basaraq Developer Options açın, Geri basın, Developer Options bölməsini açın və Downloader və ya brauzeriniz üçün Install Unknown Apps (və ya Apps from Unknown Sources) seçimini yandırın.

1. APK-nı quraşdırın və televizorun tətbiq siyahısından **Workbench VPN**-i açın.
2. Parlaq çərçivə seçilmiş elementi göstərir. İlk olaraq böyük **Qoşulun** düyməsi seçilir: **OK** düyməsini basın.
3. Ox düymələri ilə **Aydındır, qoşul** və ya **Başqalarının serverləri olmadan** seçin, sonra Android-in VPN icazə sorğusunu təsdiqləyin. Geri düyməsi əvvəlki ekrana qaytarır; son sətirdən aşağı basmaq alt tablara aparır.
4. Quraşdırmadan sonra brauzer və ya Downloader üçün naməlum tətbiqləri quraşdırma icazəsini söndürün.
5. Yenidən başladıqdan sonra televizorla birlikdə işə düşməsi üçün **Daha çox → Avtomatik yandır** bölməsini açın və Android ayarlarında Həmişə aktiv VPN-i yandırın.

Tətbiq birbaşa televizorda işləyəndə mağaza, video, yükləmələr və tətbiqlər VPN-dən keçir. **Daha çox → VPN-dən istifadə edən tətbiqlər** bölməsində söndürülən tətbiqlər birbaşa açılır. Seçilmiş server UDP dəstəkləyirsə, UDP ilə işləyən onlayn oyunlar da işləyir.

Tətbiqi quraşdırmaq istəmirsinizsə, Android TV və Google TV-də Settings → Network & Internet → Wi-Fi şəbəkəniz → Proxy settings → Manual altında əl ilə proxy da var. [Televizor, konsol və ya yönləndirici](tv-console-router.az.md) təlimatında göstərildiyi kimi telefondan və ya kompüterdən paylaşın, amma tətbiqi birbaşa quraşdırmaq daha yaxşıdır.

## Android olmayan televizorlar: Samsung, LG və digərləri

Əksər ev Samsung (Tizen) və LG (webOS) televizorlarının şəbəkə menyusunda proxy ayarı yoxdur: yalnız IP və DNS mövcuddur. Əl ilə proxy yalnız bəzi köhnə və ya kommersiya modellərində olur.

- **Apple TV (tvOS).** Adi Apple TV modellərinin Wi-Fi və ya Şəbəkə ayarlarında əl ilə proxy menyusu yoxdur (tvOS-da proxy yalnız MDM və ya Apple Configurator konfiqurasiya profilləri ilə qurulur). Pulsuz App Store VPN tətbiqindən (tvOS 17 və ya daha yeni), ev şlüzündən, yönləndiricidən, bütün ekranın AirPlay ilə yansıtılmasından və ya HDMI kabelindən istifadə edin. Baxın: [VPN üzərindən Apple TV](apple-tv.az.md).
- **Televizorda proxy ayarı varsa.** VPN-i Android telefondan (**Daha çox → VPN-i paylaş**) və ya kompüterdən (**All ways and settings → Connect a phone, a TV, a console or a router → TV and console** (Bütün yollar və ayarlar → Telefon, televizor, konsol və ya yönləndirici qoş → Televizor və konsol)) paylaşın. Ünvanı və portu televizorun proxy menyusuna yazın, istifadəçi adı və parolu boş saxlayın və **Bəli, icazə verin** düyməsinə toxunun. Proxy üzərindən mağaza, video və yükləmələr VPN-dən keçir (yalnız TCP); UDP ilə onlayn oyunlar və televizor proxy-sini nəzərə almayan tətbiqlər kənardan gedir. Paylaşım dayananda televizorda internetin qalması üçün proxy-ni söndürün.
- **HDMI kabeli və ya bütün ekranın yansıtılması.** Proxy Workbench işləyən kompüteri HDMI kabeli ilə televizora qoşun və videonu kompüterdə açın. Video pleyerin içindəki yayım və ya AirPlay düyməsi kömək etmir, çünki televizor videonu VPN-dən yan keçərək özü yükləyir. Əvəzinə bütün ekranı yansıdın (bəzi ödənişli xidmətlər yansıtmanı qadağan edir).
- **Linux-da ev şlüzü.** Yönləndiriciyə Ethernet kabeli ilə qoşulu, Docker olan və daim işləyən Linux kompüteriniz varsa, [bütün ev üçün VPN](home-gateway.az.md) işə sala və yönləndiriciyə toxunmadan Samsung, LG və ya Apple TV-də yalnız IP, Gateway və DNS daxil edə bilərsiniz.
- **Yönləndirici.** WireGuard və ya OpenClash olan yönləndirici və [öz serveriniz](i-have-a-key.az.md) kompüter sönülü olanda da işləyir. Baxın: [televizor, konsol və ya yönləndirici](tv-console-router.az.md).

## İşləmirsə

- **APK quraşdırılmır.** `android-armv7.apk` faylını sınayın və cihazda Android 10 və ya daha yeni versiyanın olduğunu yoxlayın.
- **TV qutusu Android VPN icazə pəncərəsini göstərmir.** Bəzi TV qutuları bu dialoqu silir və tətbiq bunu bildirir. Əvəzinə HDMI kabeli və ya yönləndirici istifadə edin.
- **Samsung, LG və ya Apple TV-də proxy menyusu yoxdur.** Adi Tizen, webOS və tvOS modellərində bu normaldır. Yönləndirici, bütün ekranın yansıtılması və ya HDMI kabeli istifadə edin.
- **Paylaşım dayanandan sonra televizorda internet itdi.** Televizorun şəbəkə ayarlarında əl ilə proxy-ni söndürün.

Nəsə işləmir? Süni intellektdən soruşun və ya [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən layihəyə yazın.
