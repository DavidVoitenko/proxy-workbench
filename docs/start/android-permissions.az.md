---
layout: guide
lang: az
title: "Workbench VPN Android-də hansı icazələri istəyir?"
description: "Android-in VPN girişi, kamera, bildirişlər və yeniləmələr haqqında niyə soruşduğunu yoxlayın."
entrance: open
order: 2.1
---

# Workbench VPN Android-də hansı icazələri istəyir?

[English](android-permissions.md)

Telefonunuz tətbiqin trafikə nəzarət edə biləcəyini bildirir və icazə verib-verməyəcəyinizə qərar verməlisiniz.

1. Sorğunun [Workbench VPN](phone-android.az.md)-də **Qoşulun** düyməsinə toxunduqdan sonra çıxdığına əmin olun. Bağlantını özünüz başlatmamısınızsa, ləğv edin.
2. Bağlantını kimə etibar edəcəyinizə qərar verin. VPN icazəsi tətbiqə trafiki yönləndirməyə imkan verir. Serveri işlədən şəxs hansı saytları açdığınızı görə bilər. [Kim nəyi görür](is-it-safe.az.md)
3. Digər sorğuları aşağıdakı siyahı ilə yoxlayın. Telefon ayarlarında icazələrə baxmaq üçün [Android-in təlimatından](https://support.google.com/android/answer/9431959) istifadə edin.

## İcazələr nə üçündür

| İcazə | Məqsəd |
| --- | --- |
| İnternet və şəbəkə vəziyyəti | Serverlərə qoşulmaq və şəbəkə dəyişikliklərini müəyyən etmək. |
| Ön plan xidməti və VPN üçün xüsusi növü | Tətbiqdən çıxanda bağlantını aktiv saxlamaq. |
| Bildirişlər | Bağlantı vəziyyətini və VPN idarəetmə düymələrini göstərmək. |
| Yenidən başladıqdan sonra işə salmaq | Əvvəlki VPN vəziyyətini yoxlamaq və yenidən qoşulmaq və ya VPN-in sönülü olduğunu bildirmək. |
| Kamera | Siz istəyəndə QR kodunu oxumaq. Əvəzinə keçid yapışdıra bilərsiniz. |
| Biometriya | Tətbiq kilidini qurmussunuzsa, sistemdən sizi təsdiqləməsini istəmək. |
| Paketləri quraşdırmaq və əlavə sorğusuz yeniləmək | Workbench VPN-in yoxlanmış yeniləməsini Android-ə ötürmək. İcazə veriləndə Android onu avtomatik quraşdıra bilər. |

Tətbiqləri seçməyinizə imkan vermək üçün VPN Android-dən hansı tətbiqlərin quraşdırıldığını soruşur. Onların adları telefonunuzda qalır. [AndroidManifest.xml](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/AndroidManifest.xml) icazə siyahısında mikrofon, kontaktlar, mesajlar, məkan və ya bütün fayllara giriş yoxdur. Seçdiyiniz faylı açmaq yalnız həmin fayla giriş verir. Tətbiqin nəyi saxladığını və hara müraciət etdiyini [Məxfilik](../privacy.md) bölməsində görə bilərsiniz.

## Sorğu tanış deyilsə

Ləğv edin və [tətbiqin haradan gəldiyini yoxlayın](phone-android.az.md). Çatda kiminsə xahişi ilə əlavə icazə verməyin. Kömək almaq üçün yalnız sorğu mətnini, kodlar və şəxsi məlumatlar olmadan paylaşın.

Nəsə işləmir? Süni intellektdən soruşun və ya [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən layihəyə yazın.
