---
layout: guide
lang: az
title: "iPhone-un daxili VPN-i: nəyi bacarır və nəyi bacarmır"
description: "iPhone Settings bölməsi niyə öz IKEv2 serverinizi dəstəkləyir, amma VLESS, WireGuard və açıq server siyahılarını yox."
entrance: open
order: 14.8
---

# iPhone-un daxili VPN-i: nəyi bacarır və nəyi bacarmır

[English](iphone-built-in-vpn.md)

App Store-dan heç bir tətbiq quraşdırmadan, yalnız Apple-ın daxili **Settings → VPN** bölməsi və ya `.mobileconfig` profili ilə iPhone-da VPN istəyirsiniz.

- **Nəyi bacarır:** əl ilə və ya `.mobileconfig` profili ilə əlavə edilmiş **öz IKEv2 serverinizə** (məsələn, strongSwan) müasir şifrələmə (AES-256-GCM və SHA2-256 kimi), istifadəçi adı və şifrə (EAP), sertifikat və ya ümumi açar, MOBIKE və On-Demand qaydaları ilə qoşulur. iPhone şifrələnmiş DNS üçün də `.mobileconfig` profilini (`proxy-workbench unblock share --dns`) qəbul edir, lakin tək DNS VPN deyil.
- **Nəyi bacarmır:** Apple-ın daxili müştərisi `VLESS`, `VMess`, `Trojan`, `Shadowsocks`, `Hysteria 2`, `TUIC` və `WireGuard` protokollarını dəstəkləmir. Açıq server siyahıları daxili VPN ayarları ilə qoşula bilmir. Proxy Workbench-in öz server quraşdırması IKEv2 deyil, Mihomo quraşdırır, buna görə tətbiq hazır `.mobileconfig` VPN profili yaratmır. IKEv2-də trafik maskalanması da yoxdur və VPN protokollarını süzən şəbəkələrdə asanlıqla bloklanır.

1. Artıq öz IKEv2 serveriniz varsa, **Settings → General → VPN & Device Management → VPN → Add VPN Configuration** bölməsini açın, **IKEv2** seçin, Server, Remote ID, Local ID və giriş məlumatlarınızı və ya sertifikatınızı daxil edin, sonra onu yandırın.
2. IKEv2 serveriniz sizə `.mobileconfig` faylı verirsə, onu **Safari**-də açın (digər brauzerlər faylı yalnız saxlayır), **Allow** düyməsinə toxunun və 8 dəqiqə ərzində **Settings → Profile Downloaded → Install** bölməsini açın ([Apple](https://support.apple.com/102400)).
3. Açıq server siyahımızdan və ya VLESS, Trojan, Shadowsocks yaxud WireGuard açarından kompütersiz iPhone-da istifadə etmək üçün əvəzində App Store-dan bir pulsuz tətbiq quraşdırın: baxın [iPhone-unuz: uyğun bir üsul](iphone.az.md) və [iPhone üçün beş pulsuz tətbiq](iphone-apps.az.md).
4. Tətbiq quraşdıra bilmirsinizsə və eyni Wi-Fi-də kompüteriniz varsa, bir sətirlik Wi-Fi proksisindən və ya şifrələnmiş DNS profilindən istifadə edin: baxın [Şifrələnmiş DNS və Wi-Fi proksi](iphone-dns-proxy.az.md).

## Alınmadısa

- **Daxili IKEv2 qoşulmada qalır və ya kəsilir.** Şəbəkə IKEv2-ni (UDP 500/4500) bloklaya bilər, yaxud server yeni iOS versiyalarının dəstəkləmədiyi köhnə şifrlərdən istifadə edir. [Hiddify və ya Karing](iphone.az.md) tətbiqində maskalanmış protokola keçin.
- **Yüklənmiş `.mobileconfig` yoxa çıxdı.** Onu 8 dəqiqə ərzində **Settings → Profile Downloaded** bölməsində quraşdırın. Köhnə profilləri **Settings → General → VPN & Device Management** bölməsində silin.
- **iPhone-unuz üçün hansı seçimin uyğun olduğundan əmin deyilsiniz.** [iPhone-unuz: uyğun bir üsul](iphone.az.md) səhifəsində üç qısa suala cavab verin.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) vasitəsilə yazın.
