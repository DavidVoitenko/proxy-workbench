---
layout: guide
lang: az
title: "iPhone-un daxili VPN-i: nəyi bacarır və nəyi bacarmır"
description: "iPhone Settings bölməsi niyə öz IKEv2 serverinizi dəstəkləyir, amma VLESS, WireGuard və açıq server siyahılarını yox."
entrance: open
order: 14.9
---

# iPhone-un daxili VPN-i: nəyi bacarır və nəyi bacarmır

[English](iphone-built-in-vpn.md)

App Store-dan heç bir tətbiq quraşdırmadan, yalnız Apple-ın daxili **Settings → VPN** bölməsi və ya `.mobileconfig` profili ilə iPhone-da VPN istəyirsiniz.

## VPN Gate

Serverləri tanımadığınız adamlar idarə edir. Onlar sayt ünvanlarını görə və yaza bilərlər. L2TP/IPsec köhnə şifrələmə üsulundan və hamıya məlum olan ortaq açardan istifadə edir.

[Tətbiqsiz və App Store olmadan](https://proxyworkbench.com/iphone.az.html#builtin) · Son yoxlamanı göstər

Tarixi yoxlayın. Siyahı özü yenilənmir. Safari-də profili endirin, açın və icazə verin. Parametrlərdə endirilmiş profili açın. Profil imzasızdır. Quraşdırmadan əvvəl yalnız VPN Gate bağlantılarının olduğunu, sertifikat və cihaz idarəetməsinin olmadığını yoxlayın.

Ümumi → VPN və cihazın idarə edilməsi → VPN bölməsində server seçib VPN-i yandırın. Bağlantı kəsilsə, məlumatlar VPN-dən kənar gedə bilər. Başqa serveri özünüz seçin. Hamısını silmək üçün Proxy Workbench · VPN Gate profilini açın və Profili sil düyməsinə toxunun.

[VPN Gate](https://www.vpngate.net/en/) saytında L2TP/IPsec serveri seçin və sahibinin şərtlərini oxuyun. VPN siyahısına L2TP konfiqurasiyası əlavə edin. Serverin ünvanını və [giriş məlumatlarını](https://www.vpngate.net/en/howto_l2tp.aspx) daxil edin. Bütün trafikin VPN-dən keçib-keçməyəcəyini seçin və parametrləri yadda saxlayın.

## IKEv2

[Apple cihazları üçün öz IKEv2 serveriniz](iphone-own-server.az.md)

**Telefon və digər cihazlar → iPhone və Apple TV → Daxili VPN**

Öz serveriniz üçün daxili VPN-i tövsiyə edirik. Quraşdırmadan sonra bu kompüter lazım deyil. Yalnız serverinizin profilindən istifadə edin. Quraşdırmazdan əvvəl ünvanı və sertifikatları yoxlayın. 256 KB-dan böyük olmayan XML IKEv2 profili seçin.

**QR kodu göstər** · Ev şəbəkəsində 5 dəqiqə ərzində bir dəfə endirmək olar. Kodu başqalarına göstərməyin. Eyni şəbəkədə Safari ilə açın. Xəbərdarlıq görsəniz, ünvanı və sertifikatın barmaq izini tutuşdurun. Endirməyə icazə verin. 8 dəqiqə ərzində “Ayarlar” → “Profil endirildi” → “Quraşdır” bölməsini açın.

**Endirməni ləğv et** · [sing-box](iphone-auto-switch.az.md)

- **Nəyi bacarır:** əl ilə və ya `.mobileconfig` profili ilə əlavə edilmiş **öz IKEv2 serverinizə** (məsələn, strongSwan) müasir şifrələmə (AES-256-GCM və SHA2-256 kimi), istifadəçi adı və şifrə (EAP), sertifikat və ya ümumi açar, MOBIKE və On-Demand qaydaları ilə qoşulur. iPhone şifrələnmiş DNS üçün də `.mobileconfig` profilini (`proxy-workbench unblock share --dns`) qəbul edir, lakin tək DNS VPN deyil.
- **Nəyi bacarmır:** Apple-ın daxili müştərisi `VLESS`, `VMess`, `Trojan`, `Shadowsocks`, `Hysteria 2`, `TUIC` və `WireGuard` protokollarını dəstəkləmir.

1. Artıq öz IKEv2 serveriniz varsa, **Settings → General → VPN & Device Management → VPN → Add VPN Configuration** bölməsini açın, **IKEv2** seçin, Server, Remote ID, Local ID və giriş məlumatlarınızı və ya sertifikatınızı daxil edin, sonra onu yandırın.
2. IKEv2 serveriniz sizə `.mobileconfig` faylı verirsə, onu **Safari**-də açın (digər brauzerlər faylı yalnız saxlayır), **Allow** düyməsinə toxunun və 8 dəqiqə ərzində **Settings → Profile Downloaded → Install** bölməsini açın ([Apple](https://support.apple.com/102400)).
3. Açıq server siyahımızdan və ya VLESS, Trojan, Shadowsocks yaxud WireGuard açarından kompütersiz iPhone-da istifadə etmək üçün əvəzində App Store-dan bir pulsuz tətbiq quraşdırın. Baxın: [iPhone-unuz: uyğun bir üsul](iphone.az.md) və [iPhone üçün beş pulsuz tətbiq](iphone-apps.az.md).
4. Tətbiq quraşdıra bilmirsinizsə və eyni Wi-Fi-də kompüteriniz varsa, bir sətirlik Wi-Fi proksisindən və ya şifrələnmiş DNS profilindən istifadə edin. Baxın: [Şifrələnmiş DNS və Wi-Fi proksi](iphone-dns-proxy.az.md).

## Alınmadısa

- **Daxili IKEv2 qoşulmada qalır və ya kəsilir.** Şəbəkə IKEv2-ni (UDP 500/4500) bloklaya bilər, yaxud server yeni iOS versiyalarının dəstəkləmədiyi köhnə şifrlərdən istifadə edir. [Hiddify və ya Karing](iphone.az.md) tətbiqində maskalanmış protokola keçin.
- **Yüklənmiş `.mobileconfig` yoxa çıxdı.** Onu 8 dəqiqə ərzində **Settings → Profile Downloaded** bölməsində quraşdırın. Köhnə profilləri **Settings → General → VPN & Device Management** bölməsində silin.
- **iPhone-unuz üçün hansı seçimin uyğun olduğundan əmin deyilsiniz.** [iPhone-unuz: uyğun bir üsul](iphone.az.md) səhifəsində üç qısa suala cavab verin.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) vasitəsilə yazın.
