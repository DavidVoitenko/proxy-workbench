---
layout: guide
lang: az
title: "Proxy Workbench vasitəsilə Spotify"
description: "Kompüterdə Spotify-a yerli proksi ünvanını daxil edin və ya Android-də Spotify-ı qoşun."
entrance: open
order: 25
---

# Proxy Workbench vasitəsilə Spotify

[English](spotify.md)

Şəbəkənizdə Spotify açılmır və ya yalnız Spotify kompüter tətbiqinin Proxy Workbench-dən istifadə etməsini istəyirsiniz.

Kompüterdəki proqram hələ Azərbaycan dilində mövcud deyil və ingiliscə göstərilir. Buna görə onun düymələrinin adları burada mötərizədə mənası ilə birlikdə ingiliscə verilir.

## Kompüterdə

1. Proxy Workbench-i açın və solda **Internet** (İnternet) bölməsini seçin. Tətbiq hələ yoxdur? [Yükləyin](https://proxyworkbench.com/download.az.html) və [təhlükəsiz şəkildə açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **All ways and settings** (Bütün üsullar və ayarlar), sonra **Choose which sites go through the connection** (Hansı saytların bağlantıdan keçəcəyini seçin) düyməsinə basın.
3. **Only programs that I set up myself** (Yalnız özüm quraşdırdığım proqramlar) seçimini edin və **Save** (Yadda saxla) düyməsinə basın (digər tətbiqlərə də lazımdırsa, adi VPN rejimini saxlayın; bax: [Bir proqramı VPN-dən keçirmək](one-program.az.md)).
4. Lazımdırsa **Country** (Ölkə) seçin. **Connect** (Qoşulun) düyməsinə basın. Digər tətbiqlər adi bağlantıda qalır və ünvanınızı göstərə bilər.
5. **Details** (Ətraflı) bölməsini açın və **Local address** (Yerli ünvan) dəyərini (`127.0.0.1` və port nömrəsi) kopyalayın.
6. Spotify kompüter tətbiqində profil menyusu → Settings bölməsini açın, Proxy settings hissəsinə enin, HTTP və ya SOCKS5 seçin, `127.0.0.1` və həmin portu daxil edin, sonra Spotify-ı yenidən başladın.

## Android telefonda

Android-də Spotify-da proksi sahəsi yoxdur. [Workbench VPN](phone-android.az.md)-i açın, **Ölkələr** bölməsindən dəstəklənən ölkə seçin və **Qoşulun** düyməsinə toxunun.

## Spotify qaydaları nə deyir

[Spotify sui-istifadə aşkarlanması](https://support.spotify.com/us/article/abuse-detection/) sənədində qeyd olunur ki, VPN və ya proksilər qoruma xətasına səbəb ola bilər və istifadəçilərdən onları söndürmək xahiş edilir. Hesab ölkəniz qeydiyyatdan keçdiyiniz yerə və ödəniş üsulunuza bağlıdır ([Spotify ölkə və ya region ayarları](https://support.spotify.com/us/article/country-region-settings/)). Pulsuz ictimai serverlər üzərindən Spotify parolunuzu və ya ödəniş kartınızı daxil etməyin ([Nə qədər təhlükəsizdir?](is-it-safe.az.md)).

## Alınmadısa

- Spotify sorğunu emal edə bilmədiyini yazır. **Another server** (Başqa server) düyməsinə basın və ya paylaşılan ünvan işarələnibsə [öz proksinizi](own-proxy.az.md) sınayın.
- Proksi bölməsi yoxdur və ya işləmir. Spotify proksisini yenidən No Proxy və ya Auto-detect edin, sonra Proxy Workbench-də **Everything** (Hər şey) rejiminə qayıdın və **Entire computer** (Bütün kompüter) seçimini yandırın ([VPN-dən nəyin keçəcəyini seçin](whole-computer.az.md)).
- Proxy Workbench-i bağladıqdan sonra Spotify işləmir. Tətbiq açıq olmayanda Spotify proksi ayarlarını yenidən Auto-detect və ya No Proxy edin.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) vasitəsilə yazın.
