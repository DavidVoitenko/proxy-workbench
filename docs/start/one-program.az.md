---
layout: guide
lang: az
title: "Bir proqramı VPN-dən keçirmək"
description: "Bir proqramı VPN-dən kənarda saxlayın və ya yalnız bir proqramı ondan keçirin."
entrance: open
order: 9
---

# Bir proqramı VPN-dən keçirmək

[English](one-program.md)

Oyun və ya bank proqramı VPN ilə işləməkdən imtina edir? Onun internetə birbaşa çıxmasına icazə verin. Yaxud əksinə: VPN yalnız bir proqrama lazımdır.

## Kompüterdə bir proqramı VPN-siz istifadə etmək

1. Proxy Workbench-i açın və soldan **Internet** (İnternet) bölməsini seçin. Tətbiq hələ yoxdur? [Yükləyin](https://proxyworkbench.com/download.az.html) və [təhlükəsiz açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **All ways and settings** (Bütün üsullar və ayarlar), sonra **Choose which sites go through the connection** (Hansı saytların bağlantıdan keçəcəyini seçin) düyməsinə basın.
3. **Programs without the VPN** (VPN-siz proqramlar) altında **Choose a program** (Proqram seçin) düyməsinə basıb onun faylını seçin. Dərhal yadda saxlanır.
4. Proqram başqa bir proqramı işə salırsa, məsələn, launcher-dən oyunu, onu da əlavə edin.

Bu proqramlarda saytlar öz ünvanınızı görür. **Always hide my address** (Ünvanımı həmişə gizlət) aktiv olduqda siyahı gözləmədə qalır. macOS 27-li Mac-də düymə yoxdur: bu Mac proqramları bir-birindən ayırmır. Əvəzinə **Everything except** (Bunlardan başqa hər şey) seçib saytları yazın.

## Kompüterdə yalnız bir proqramı VPN-dən keçirmək

1. Həmin yerdə **Only programs that I set up myself** (Yalnız özüm quraşdırdığım proqramlar) seçin və **Save** (Saxla) düyməsinə basın.
2. **Connect** (Qoşulun) düyməsinə basın və **Details** (Ətraflı) bölməsini açın. **Local address** (Yerli ünvan) sətrini kopyalayın.
3. Proqramınızın ayarlarında proxy bölməsini tapıb bu ünvanı yazın.

Brauzer və bütün digər proqramlar əvvəlki kimi internetə çıxır.

## Android telefonda

1. [Workbench VPN](phone-android.az.md) tətbiqində **Daha çox**, sonra **VPN-dən istifadə edən tətbiqlər** bölməsinə toxunun.
2. Kənarda qalmalı olan tətbiqləri söndürün. 50 tətbiqədək yer var.

## İşləmədisə

- **Proqram yenə VPN-dən keçir.** Onu bağlayıb yenidən açın. Linux-da proqramın öz faylını seçin, adətən `/usr/lib` və ya `/opt` qovluğundadır. Snap, Flatpak və AppImage bu üsulla işləmir.
- **Sətirdə “not found” (tapılmadı) yazılıb.** Yeniləmə proqramın yerini dəyişib. Sətri silin və yenidən seçin.
- **Proqramda proxy sahəsi yoxdur.** Onda [**Bütün kompüter**](whole-computer.az.md) rejimini açıb kənarda qalacaq proqramları göstərmək daha asandır.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
