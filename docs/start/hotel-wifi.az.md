---
layout: guide
lang: az
title: "Otel, kafe və ya hava limanı Wi-Fi-si"
description: "Əvvəlcə Wi-Fi giriş səhifəsini keçin, sonra Proxy Workbench özü qoşulsun."
entrance: open
order: 36
---

# Otel, kafe və ya hava limanı Wi-Fi-si

[English](hotel-wifi.md)

Otel, kafe və ya hava limanı Wi-Fi-si öz səhifəsində daxil olmağınızı istəyir və VPN həmin səhifəni bloklaya və ya qoşularkən dayana bilər.

Kompüterdəki proqram hələ Azərbaycan dilində mövcud deyil və ingiliscə göstərilir. Buna görə onun düymələrinin adları burada mötərizədə mənası ilə birlikdə ingiliscə verilir.

1. Otel və ya kafe Wi-Fi-sinə qoşulun, sonra Proxy Workbench-i açın. Kompüterdə **Internet → Connect** (İnternet → Qoşulun) bölməsinə keçin; Android-də **Qoşulun** düyməsinə toxunun.
2. Tətbiq şəbəkənin əvvəlcə daxil olmağı istədiyini bildirəndə: kompüterdə Wi-Fi giriş səhifəsinin açılması üçün brauzerdə istənilən adi saytı açın. Android-də **Giriş səhifəsi** (və ya **Daxil olun**) düyməsinə toxunun: digər tətbiqləriniz qorunmuş qalarkən VPN-dən yalnız həmin giriş səhifəsi yan keçir.
3. Girişi tamamlayın (otaq nömrəsi, giriş kodu və ya razılıq düyməsi) və giriş səhifəsini bağlayın.
4. Bir neçə saniyə gözləyin. Kompüterdə axtarış özü davam edir (tətbiq 30 dəqiqəyə qədər gözləyir). Android-də axtarış daxil olduqdan sonra özü başlayır.
5. Kompüterdə gələcək səfərlər üçün **All ways and settings → Unfamiliar networks** (Bütün üsullar və ayarlar → Yad şəbəkələr) bölməsini açın, ev Wi-Fi şəbəkənizi **This network is mine** (Bu şəbəkə mənimdir) ilə işarələyin və **Turn the VPN on in networks I have not marked as mine** (Özümünkü kimi işarələmədiyim şəbəkələrdə VPN-i yandır) seçimini işarələyin. Yeni şəbəkədəki ilk saniyələr yenə VPN-siz gedir.

**Always hide my address** (Ünvanımı həmişə gizlət), **Double** (İkili) qoruma və ya Tor aktivdirsə, qoşulanadək internet bağlı qalır. Əvvəlcə **Disconnect** (Bağlantını kəs) düyməsinə basın, Wi-Fi səhifəsində daxil olun, sonra yenidən **Connect** (Qoşulun) düyməsinə basın ([Bağlantı haqqında hər şey](../vpn/connection-control.md)).

İctimai Wi-Fi-də tanımadığınız insanların pulsuz serverləri vasitəsilə heç vaxt şifrə daxil etməyin və bank açmayın ([Nə dərəcədə təhlükəsizdir?](is-it-safe.az.md)).

## Alınmadısa

- **Giriş səhifəsi açılmır.** **Disconnect** (Bağlantını kəs) düyməsinə basın, giriş ekranını açmaq üçün brauzerdə adi bir sayt açın, daxil olmağı bitirin və yenidən **Connect** (Qoşulun) düyməsinə basın.
- **Daxil olduqdan sonra da bağlantı yoxdur.** Bir az gözləyib **Try again** (Yenidən cəhd et) düyməsinə basın və ya otel Wi-Fi-sinin VPN portlarını bloklayıb-bloklamadığını yoxlayın ([Qoşulub, amma heç nə açılmır](connected-but-nothing-opens.az.md)).
- **Tətbiq axtarışı davam etdirməyi təklif etmir.** Daxil olarkən Proxy Workbench-i açıq saxlayın. Yenə də gözləyirsə, **Connect** (Qoşulun) düyməsinə əl ilə basın.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) vasitəsilə yazın.
