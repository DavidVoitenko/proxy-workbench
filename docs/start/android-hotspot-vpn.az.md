---
layout: guide
lang: az
title: "Android qaynar nöqtəsi VPN-i paylaşmır"
description: "Adi Android qaynar nöqtəsi VPN-dən niyə yan keçir və Workbench VPN-i noutbuk, planşet, televizor və ya konsolla necə paylaşmalı."
entrance: open
order: 2.2
---

# Android qaynar nöqtəsi VPN-i paylaşmır

[English](android-hotspot-vpn.md)

Standart Android qaynar nöqtəsi trafikini birbaşa mobil operatorunuza göndərir və istənilən VPN tətbiqindən yan keçir ([Android qaynar nöqtəsi](https://support.google.com/android/answer/9059108), [VpnService](https://developer.android.com/reference/android/net/VpnService)). Buna görə qaynar nöqtənizə qoşulan cihazlar adi ünvanınızı görür. Onları VPN-dən keçirmək üçün **Workbench VPN**-də **VPN-i paylaş** seçimini yandırın.

Qaynar nöqtəniz aktiv olanda **Workbench VPN** əsas ekranda bu sətri göstərir: **“İnternetinizi paylaşırsınız. Bu cihazlar VPN-dən yan keçir.”**

**Lazım olan düymə: VPN-i paylaş** (Android-də)

## Android-də VPN-i necə paylaşmalı

1. **Workbench VPN**-i bir server üzərindən qoşun. Serversiz rejimdə paylaşmaq olmur.
2. Telefonun qaynar nöqtəsini yandırın və ya hər iki cihazı eyni Wi-Fi şəbəkəsinə qoşun.
3. Əsas səhifədə **VPN-i televizorla paylaş** düyməsinə toxunun (yaxud **Daha çox → VPN-i paylaş** açın) və **Paylaşımı yandırın** düyməsinə toxunun. QR kod, **Ünvan** və **Port** görünəcək (adətən port `8899`).
4. Digər cihazı eyni qaynar nöqtəyə və ya Wi-Fi şəbəkəsinə qoşun və qurun:
   - **Telefon və ya planşet:** kameranı QR koda tutun. Addımları və kopyalama düymələri olan quraşdırma səhifəsi açılacaq. iPhone və iPad-də **Settings → Wi-Fi → i → Configure Proxy → Automatic** seçib həmin səhifədəki `/proxy.pac` ünvanını yapışdırın. **Workbench VPN** olan başqa Android telefonda **Bu telefon vasitəsilə qoşulun** düyməsinə toxunun.
   - **Kompüter, televizor və ya konsol:** şəbəkə ayarlarını açın, əl ilə proxy seçin və telefonda göstərilən **Ünvan** və **Port** məlumatlarını daxil edin. İstifadəçi adı və parolu boş saxlayın.
5. Digər cihaz proxy vasitəsilə həqiqətən sayt açanda birinci telefon onun sizə aid olub-olmadığını soruşur. **Bəli, icazə verin** düyməsinə toxunun.

Quraşdırma səhifəsini və ya `/proxy.pac` ünvanını açmaq icazə sorğusunu çıxarmır. İcazə verilən hər cihaz yalnız bu sessiya ərzində icazəli qalır.

## VPN-dən nə keçir

- Proxy ayarı vasitəsilə (kompüter, iPhone, iPad, televizor, konsol): brauzerlər, videolar və yükləmələr telefondan keçir (yalnız TCP). UDP ilə işləyən əksər onlayn oyunlar və proxy ayarını nəzərə almayan tətbiqlər kənardan gedir.
- **Workbench VPN olan başqa Android telefonda:** bütün tətbiqlər, o cümlədən aktiv server UDP dəstəkləyirsə UDP ilə zənglər və oyunlar birinci telefondan keçir.
- **Android TV və ya TV qutusu:** [Workbench VPN-i birbaşa televizora](android-tv.az.md) quraşdırmaq daha yaxşıdır.

Ətraflı məlumat və problemlərin həlli: [Televizor, konsol və ya yönləndirici: Android telefondan](tv-console-router.az.md#android-telefondan).

## Bitirdikdə

1. Tək cihazın yanındakı **Bağlantını kəsin** düyməsinə və ya hamısını dayandırmaq üçün Android-də **Paylaşımı söndürün** düyməsinə toxunun. VPN və ya Wi-Fi kəsiləndə paylaşım özü də dayanır.
2. Digər cihazda əl ilə və ya avtomatik proxy ayarını yenidən **Off** vəziyyətinə gətirin, yoxsa onda internet olmayacaq.

Tanımadığınız şəxslərin pulsuz serverlərindən bank tətbiqlərini açmayın və parol daxil etməyin ([Bu nə qədər təhlükəsizdir?](is-it-safe.az.md)).

İkinci telefon, USB kabeli ilə kompüter, telefondan proxy kimi istifadə və iPhone ilə üç üsul üçün baxın: [Telefon VPN-ini başqa telefon və ya kompüterlə paylaşın](share-from-phone.az.md).

Nəsə işləmir? Süni intellektdən soruşun və ya [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən layihəyə yazın.
