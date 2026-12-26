---
layout: guide
lang: az
title: "VPN ilə Xbox: giriş nöqtəsi, kabel və ya yönləndirici"
description: "Xbox-da proxy ayarı yoxdur. İşləyən üsullar: Windows giriş nöqtəsi, kompüterdən kabel və ya yönləndirici."
entrance: open
order: 19
---

# VPN ilə Xbox: giriş nöqtəsi, kabel və ya yönləndirici

[English](xbox.md)

Xbox Series X|S və Xbox One şəbəkə menyusunda proxy ayarı yoxdur. Settings → General → Network settings → Advanced settings bölməsində yalnız IP, DNS, alternativ MAC ünvanı, alternativ port və QoS teqləri var. Telefondan və ya kompüterdən ünvan və port daxil etmək olmur. Bütün kompüter üçün VPN aktiv olan Windows kompüterindən və ya yönləndiricidən istifadə edin.

**Nə lazımdır:** Xbox Series X|S və ya Xbox One, həmçinin Proxy Workbench işləyən Windows kompüteri, yaxud öz serveriniz olan yönləndirici.

**Lazım olan düymə: Entire computer (Bütün kompüter)**

## Windows kompüterində mobil giriş nöqtəsi

1. Windows-da Proxy Workbench-i açın və soldan **Internet** (İnternet) bölməsini seçin. Tətbiq hələ yoxdur? [Yükləyin](https://proxyworkbench.com/download.az.html) və [təhlükəsiz açın](../program/download-warnings.md#if-your-system-warns-about-a-download). **Connect** (Qoşulun) düyməsinə basın.
2. **All ways and settings** (Bütün üsullar və ayarlar) bölməsini açın və **Entire computer** (Bütün kompüter) seçimini yandırın. Windows icazə istəyəndə **Yes** basın və **All browsers and apps** (Bütün brauzerlər və tətbiqlər) yazısını gözləyin. Bax: [VPN-dən nəyin keçdiyini seçin](whole-computer.az.md).
3. Windows-da Settings → Network & internet → Mobile hotspot bölməsini açın. Paylaşılacaq internet bağlantısını seçin, Wi-Fi seçin, şəbəkə adını və parolu qeyd edin, sonra Mobile hotspot seçimini yandırın.
4. Xbox-da Xbox düyməsinə basın, Profile & system → Settings → General → Network settings bölməsini açın və həmin Windows Wi-Fi şəbəkəsinə qoşulun.

Bəzi Windows versiyalarında Mobile hotspot VPN tuneli əvəzinə birbaşa fiziki Wi-Fi və ya Ethernet adapterini paylaşır. Xbox mağazasının və ya tətbiqlərin VPN ölkəsini görüb-görmədiyini yoxlayın; Xbox yenə də adi ünvanınızı və ya bölgənizi göstərirsə, aşağıdakı Ethernet kabeli üsulundan və ya yönləndiricidən istifadə edin.

<a id="ethernet-cable-from-a-windows-computer"></a>

## Windows kompüterindən Ethernet kabeli

1. Xbox-u Windows kompüterinə Ethernet kabeli ilə qoşun. Proxy Workbench-də **Entire computer** (Bütün kompüter) seçimini aktiv saxlayın.
2. Windows-da Win+R basın, `ncpa.cpl` yazın və Enter basın. Aktiv VPN şəbəkə adapterinin Properties bölməsini açın, Sharing tabına keçin, digər şəbəkə istifadəçilərinin bu kompüterin internet bağlantısı ilə qoşulmasına icazə verin və Xbox-un qoşulu olduğu Ethernet adapterini seçin.
3. Xbox-da Profile & system → Settings → General → Network settings → Advanced settings bölməsini açın. IP settings və DNS settings seçimlərini Automatic olaraq saxlayın.

## Yönləndirici

Bu, Xbox üçün ən etibarlı üsuldur və kompüter sönülü qala bilər. Sizə [öz serveriniz](i-have-a-key.az.md) lazımdır. Proxy Workbench-də **All ways and settings → Connect a phone, a TV, a console or a router** (Bütün üsullar və ayarlar → Telefon, televizor, konsol və ya yönləndirici qoş) → **Router** (Yönləndirici) bölməsini açın və WireGuard və ya OpenClash üçün fayl saxlayın. Bax: [televizor, konsol və ya yönləndirici](tv-console-router.az.md) və [yönləndirici quraşdırılması](../phone/other-devices.md#router).

Yönləndiriciyə Ethernet kabeli ilə qoşulmuş və Docker işləyən, həmişə açıq Linux kompüteriniz varsa, [bütün ev üçün VPN](home-gateway.az.md) üsulundan da istifadə edə bilərsiniz: yönləndiricini dəyişmədən Xbox-un IP, Gateway və DNS dəyərlərini həmin konteynerə yönəldin. UDP üzərindən onlayn oyun və səsli çat üçün öz serveriniz yenə də pulsuz serverdən yaxşıdır.

## Xbox Cloud Gaming

[Microsoft-un tələblərinə](https://support.xbox.com/en-US/help/games-apps/cloud-gaming/getting-started-cloud-gaming) görə bulud oyunları üçün Ethernet və ya 5 GHz Wi-Fi üzərindən ən azı 20 Mbps yükləmə sürəti (1080p üçün 18 Mbps-dək, 1440p üçün 30 Mbps-dək), aşağı gecikmə və az paket itkisi lazımdır. Kompüterdə [Sürət və ünvan](check-connection.az.md) bölməsini yoxlayın; Android-də **Daha çox → Oyunlar və zənglər** və **Daha çox → Sürət və ünvan** bölmələrini açın ([Android](phone-android.az.md)). Pulsuz serverlər nadir hallarda sabit yayım saxlayır; [öz serverinizdən](i-have-a-key.az.md) istifadə edin.

## İşlədiyini necə görmək olar

Xbox-da Test network connection yoxlamasını işə salın və mağazanı ya da video tətbiqini açın: VPN ölkəsini görməlidir.

## Nə keçir və necə geri qayıtmalı

- Windows tuneli və ya yönləndirici vasitəsilə mağaza, video və yükləmələr VPN-dən istifadə edir; UDP üzərindən onlayn oyun və səsli çat yönləndiricidəki öz serverinizlə daha yaxşı işləyir.
- Bitirdikdə Windows-da Mobile hotspot və ya internet paylaşımını söndürün, Xbox-u ev Wi-Fi şəbəkəsinə yenidən qoşun.

## İşləmirsə

- **Xbox adi ünvanınızı görür.** Windows Mobile hotspot VPN-dən yan keçib: Ethernet kabeli paylaşımından və ya yönləndiricidən istifadə edin.
- **Onlayn oyun və ya səsli çat işləmir.** Çox vaxt pulsuz serverdə UDP və ya NAT problemidir: başqa server və ya yönləndiricidə öz serverinizi sınayın.
- **Kabeli çıxardıqdan sonra internet yoxdur.** Xbox-u avtomatik IP və DNS ilə ev Wi-Fi şəbəkəsinə yenidən qoşun.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
