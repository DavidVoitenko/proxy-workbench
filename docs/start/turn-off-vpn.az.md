---
layout: guide
lang: az
title: "İstənilən VPN-i necə söndürmək və ya silmək olar"
description: "iPhone, Android, Windows və ya Mac-də VPN-i söndürün və ya silin və internet kəsilibsə geri qaytarın."
entrance: both
order: 6
---

# İstənilən VPN-i necə söndürmək və ya silmək olar

[English](turn-off-vpn.md)

VPN-i söndürdükdə cihazda qalır, sildikdə isə pozulur. Ödənişli plan hər iki halda davam edir: baxın [onu necə ləğv etməli](cancel-vpn-subscription.az.md). Cihaz işdən və ya məktəbdəndir? Əvvəlcə ona baxan şəxslərdən soruşun.

## iPhone və iPad

1. **Settings → General → VPN & Device Management** bölməsini açın.
2. VPN-i söndürmək üçün oradan bağlantını kəsin.
3. Silmək üçün yanındakı “i” işarəsinə, sonra **Delete VPN** düyməsinə toxunun və təsdiqləyin ([Apple](https://support.apple.com/en-gb/guide/platform-support/sup7e57396ba/web)).
4. VPN-in tətbiqini də silin: işarəsinə basıb saxlayın, **Remove App** seçin və silin ([Apple](https://support.apple.com/en-us/101550)).

## iPhone-da VPN öz-özünə açılır

- **Connect On Demand.** VPN-in yanındakı “i” işarəsinə toxunun. **Connect On Demand** görsəniz, söndürün.
- **Tətbiq.** VPN tətbiqi VPN-i yenidən əlavə edə bilər. İçində avtomatik qoşulmanı söndürün və ya tətbiqi silin.
- **Profil.** **Settings → General → VPN & Device Management** bölməsində istəmədiyiniz profilə, sonra **Delete Profile** düyməsinə toxunun və iPhone-u yenidən başladın. Profillə gələn ayarlar və tətbiqlər də silinir ([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web)).

## Android

1. **Parametrlər → Şəbəkə və internet → VPN** bölməsini açın. Telefonlarda adlar fərqli ola bilər: tapmasanız, parametrlərdə “VPN” axtarın.
2. VPN-in yanındakı çarx işarəsinə toxunun. VPN-i söndürün. **Həmişə aktiv VPN** açıqdır? Onu da söndürün.
3. Silmək üçün **Unut** düyməsinə toxunun ([Google](https://support.google.com/android/answer/9089766)).
4. Tətbiqlə birlikdə gəlib? **Google Play**-də profil şəklinizə, **Tətbiqləri və cihazı idarə et**, **İdarə et** bölməsinə toxunun, tətbiqi seçin və **Sil** düyməsinə toxunun ([Google](https://support.google.com/googleplay/answer/13627402)).

## Windows

1. Söndürmək üçün tapşırıq panelindəki şəbəkə işarəsini seçin və VPN-i söndürün. Eyni VPN-lər **Ayarlar → Şəbəkə və internet → VPN** bölməsindədir ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/connect-to-a-vpn-in-windows)).
2. Öz proqramı olan VPN: **Ayarlar → Tətbiqlər → Quraşdırılmış tətbiqlər** bölməsini açın, onu tapın, üç nöqtəyə və **Sil** düyməsinə basın ([Microsoft](https://support.microsoft.com/en-us/windows/uninstall-or-remove-apps-and-programs-in-windows-4b55f974-2cc6-2d2b-d092-5905080eaf98)).
3. Windows-a əl ilə əlavə edilmiş bağlantı PowerShell-də silinə bilər: `Get-VpnConnection` adları göstərir, `Remove-VpnConnection -Name "the name"` birini silir ([Microsoft](https://learn.microsoft.com/en-us/powershell/module/vpnclient/remove-vpnconnection)).

## Mac

1. **System Settings** bölməsini açın və solda **VPN** üzərinə klikləyin. Keçidi söndürün.
2. Silmək üçün yanındakı “i” işarəsinə, sonra **Remove Configuration** düyməsinə klikləyin ([Apple](https://support.apple.com/guide/mac-help/change-vpn-settings-on-mac-mchlp1579/mac)). **Connect on demand** eyni səhifədədir: VPN geri qayıdırsa, onu söndürün.
3. Profil: **System Settings → General → Device Management** bölməsində onu seçin və silin ([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web)).
4. Tətbiq: varsa silmə proqramını işlədin, yoxsa onu **Applications** qovluğundan Trash-a sürükləyin ([Apple](https://support.apple.com/en-us/102610)).

## VPN-dən sonra internet yoxdur

VPN arxasında proksi və ya DNS ayarı buraxa bilər. Əvvəlcə kompüteri yenidən başladın, sonra bura baxın. İş kompüterində bu ayarlar qəsdən ola bilər.

- **Windows, proksi.** **Ayarlar → Şəbəkə və internet → Proksi**: **Proksi serverdən istifadə et** yanındakı **Quraşdır** düyməsinə basın, söndürün və **Saxla** düyməsinə basın. **Quraşdırma skriptindən istifadə et** üçün də eynisini edin ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/use-a-proxy-server-in-windows)).
- **Windows, DNS.** **Ayarlar → Şəbəkə və internet → Wi-Fi** və ya **Ethernet**, şəbəkənizi açın, **IP təyinatı** yanındakı **Redaktə et** düyməsinə basın, **Avtomatik (DHCP)** seçin və **Saxla** düyməsinə basın ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/essential-network-settings-and-tasks-in-windows)). Əvvəlcə köhnə dəyərləri qeyd edin.
- **Mac, proksi.** **System Settings → Network**, bağlantınız, **Details → Proxies**: özünüz qurmadığınız proksiləri söndürün, sonra **OK** düyməsinə basın.
- **Mac, DNS.** Eyni **Details**, sonra **DNS**: özünüz əlavə etmədiyiniz serveri seçin və minus düyməsinə basın ([Apple](https://support.apple.com/guide/mac-help/mh14127/mac)).

## VPN Proxy Workbench idisə

Kompüterdəki proqram hələ Azərbaycan dilində mövcud deyil və ingiliscə göstərilir. Buna görə onun düymələrinin adları burada mötərizədə mənası ilə birlikdə ingiliscə verilir.

- **Disconnect** (Bağlantını kəsin) tətbiqin dəyişdirdiyi internet ayarlarını geri qaytarır.
- Çöküşdən sonra tətbiqi yenidən başladın. Ayarların qayıtmadığını yazarsa, **Details** (Ətraflı), sonra **Restore the settings** (Ayarları bərpa edin) düyməsinə basın.
- Bütün kompüter üçün şifrələnmiş DNS-i yandırmışdınız? **Put the previous settings back** (Əvvəlki ayarları geri qaytar) düyməsinə basın.
- Hər şeyi silmək üçün [Tətbiqi silin](remove-the-app.az.md) səhifəsinə əməl edin.

Tətbiq yalnız öz dəyişikliklərini geri qaytarır. Başqa VPN-in buraxdıqlarını yuxarıda göstərildiyi kimi əl ilə silirsiniz.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) vasitəsilə yazın.
