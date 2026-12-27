---
layout: guide
lang: az
title: "Universitet VPN-i və Proxy Workbench birlikdə"
description: "Tədris saytları üçün universitet VPN-ini açıq saxlayın, digər saytları isə Proxy Workbench ilə açın."
entrance: open
order: 38
---

# Universitet VPN-i və Proxy Workbench birlikdə

[English](university-vpn.md)

Kampus portalları və kitabxana jurnalları üçün universitet VPN-ini açıq saxlamalı, eyni zamanda iki VPN bir-birini pozmadan digər saytları Proxy Workbench vasitəsilə açmalısınız.

Kompüterdəki proqram hələ Azərbaycan dilində mövcud deyil və ingiliscə göstərilir. Buna görə onun düymələrinin adları burada mötərizədə mənası ilə birlikdə ingiliscə verilir.

1. Əvvəlcə universitetinizin şəbəkə qaydalarını yoxlayın ([İşdə Proxy Workbench istifadə edə bilərəm?](use-at-work.az.md)). Universitet VPN-inizi həmişəki kimi qoşun.
2. Proxy Workbench-i açın və **Internet → All ways and settings → Choose which sites go through the connection** (İnternet → Bütün üsullar və ayarlar → Bağlantıdan hansı saytların keçəcəyini seçin) bölməsinə keçin.
3. **Browser and most programs** (Brauzer və əksər proqramlar) seçin və **Entire computer** (Bütün kompüter) seçimini sönülü saxlayın. Beləcə Proxy Workbench sistem proksisini istifadə edir və universitet tunelinə toxunmur.
4. **Everything except** (Hər şey, bunlardan başqa) seçin, universitet domenlərinizi hər sətirdə biri olmaqla yazın (portal, poçt, kitabxana) və **Save** (Saxla) düyməsinə basın. Həmin saytlar birbaşa universitet VPN-i ilə işləyir.
5. **Internet** (İnternet) bölməsinə qayıdın və **Connect** (Qoşulun) düyməsinə basın. **Entire computer** (Bütün kompüter) seçimini sınayıb ziddiyyət gördünüzsə, **Connect the browser only** (Yalnız brauzeri qoş) düyməsinə basın. Başqa VPN barədə banner xəbərdarlıq etsə, siyahınızı yoxlamaq üçün **Name the work sites** (İş saytlarını göstərin) düyməsinə basın.

Sayt istisnalarından istifadə edərkən **Always hide my address** (Ünvanımı həmişə gizlət) seçimini sönülü saxlayın: aktiv olanda istisnalar nəzərə alınmır.

Universitet hesablarını, imtahanları və ya daxili resursları heç vaxt tanımadığınız şəxslərin pulsuz serverləri üzərindən göndərməyin ([Bu nə dərəcədə təhlükəsizdir?](is-it-safe.az.md)). Windows və Linux-da **Programs without the VPN** (VPN-siz proqramlar) altında kompüter proqramını da istisna edə bilərsiniz ([VPN vasitəsilə bir proqram](one-program.az.md)); macOS-da yuxarıdakı sayt siyahısından istifadə edin.

## Alınmadısa

- **Kampus portalı yenidən giriş istəyir və ya ünvanı rədd edir.** Bütün universitet alt domenlərini **Everything except** (Hər şey, bunlardan başqa) siyahısına əlavə edin, yadda saxlayın və səhifəni yeniləyin.
- **Universitet VPN-i yerli proksi dəyişikliklərini bloklayır.** Kampusun İT dəstək xidmətinə müraciət edin. İdarə olunan şəbəkə qaydalarını keçməyə çalışmayın.
- **Ziddiyyət davam edir.** [Keep another VPN on while browsing](../vpn/connection-control.md#keep-another-vpn-on-while-browsing) təlimatına əməl edin və ya [Qoşulub, amma heç nə açılmır](connected-but-nothing-opens.az.md) səhifəsini yoxlayın.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) vasitəsilə yazın.
