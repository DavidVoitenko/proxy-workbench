---
layout: guide
lang: az
title: "Video və yayım xidmətləri"
description: "Video üçün sürətli server seçin, nəyi açdığını yoxlayın və yayım tətbiqlərinin VPN-ləri niyə blokladığını öyrənin."
entrance: open
order: 29
---

# Video və yayım xidmətləri

[English](video-services.md)

Video saytı və ya yayım tətbiqi donur, məzmunun əlçatan olmadığını deyir və ya VPN ya da proxy-ni söndürməyinizi istəyir.

Böyük yayım platformaları regional lisenziyalara görə məlum VPN və məlumat mərkəzi ünvanlarını aktiv şəkildə bloklayır. Məsələn, [Netflix Kömək](https://help.netflix.com/en/node/277) VPN və proxy-lərin niyə proxy xətası yaratdığını izah edir və reklamlı planlarda ya da canlı yayımlarda VPN-in dəstəklənmədiyini qeyd edir. Heç bir VPN bütün video kataloqlarına girişə zəmanət verə bilməz.

## Kompüterdə

1. Proxy Workbench-i açın və soldan **Internet** (İnternet) bölməsini seçin. Tətbiq hələ yoxdur? [Yükləyin](https://proxyworkbench.com/download.az.html) və [təhlükəsiz açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **Country** (Ölkə) düyməsinə basın və lazım olan ölkəni seçin ([Ölkə seçin](choose-country.az.md)).
3. **All ways and settings** (Bütün üsullar və ayarlar) → **Set which sites must open** (Hansı saytların açılmalı olduğunu təyin et) → **Which sites must open?** (Hansı saytlar açılmalıdır?) bölməsini açın, saytın ünvanını yazın (məsələn `youtube.com`), **Save** (Saxla) və **Connect** (Qoşulun) düymələrinə basın.
4. Ötürmə sürətini və server ünvanının proxy kimi işarələnib-işarələnmədiyini yoxlamaq üçün **Speed and cleanliness** (Sürət və təmizlik) düyməsinə basın ([Sürəti və ünvanı yoxlayın](check-connection.az.md)).
5. Brauzer əvəzinə kompüter video tətbiqindən istifadə edirsinizsə, **Entire computer** (Bütün kompüter) seçimini yandırın ([VPN-dən nəyin keçdiyini seçin](whole-computer.az.md)).

## Android telefonda

1. [Workbench VPN](phone-android.az.md)-i açın, **Nə üçün: hər şey** bölməsinə toxunun və tətbiqin daha sürətli, sabit serverlərə üstünlük verməsi üçün **Video** seçin.
2. Lazımdırsa **Ölkələr** bölməsindən ölkə seçin və **Qoşulun** düyməsinə toxunun. Populyar saytları yoxlamaq üçün **Daha çox** → **Açılan saytlar** bölməsinə baxın.

## İşləmirsə

- Xidmət VPN və ya proxy istifadə etdiyinizi deyir. Pulsuz ictimai serverlər tez-tez tanınır. **Another server** / **Başqa server** düyməsini sınayın, [öz proxy-nizdən](own-proxy.az.md) istifadə edin, yaxud yalnız IP ünvanınızı saytla və onun alt domenləri ilə paylaşmağa razısınızsa **Everything except** (Hər şey, bunlardan başqa) seçimindən istifadə edin.
- Video dayanmadan donur. Kompüterdə cari server vasitəsilə [video bağlantısını sınayın](../vpn/network-modes.md). Bu, sürəti və fasilələri ölçür. Müəyyən bir filmə girişinizi yoxlaya bilmir.
- Televizor və ya konsolda izləyirsiniz. Bax: [Televizor, konsol və ya yönləndirici](tv-console-router.az.md).

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
