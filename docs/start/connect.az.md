---
layout: guide
lang: az
title: "Bloklanmış saytları bir düymə ilə açın"
description: "Qoşulun düyməsinə basın. Tətbiq pulsuz və hesab açmadan işləyən bir yol axtarır."
entrance: open
order: 1
---

# Bloklanmış saytları bir düymə ilə açın

[English](connect.md)

Bu, kompüteriniz üçün pulsuz VPN-dir. Bir düyməyə basırsınız və tətbiq işləyən bir yol axtarır. Hesab və ayar lazım deyil.

**Lazım olan düymə: Qoşulun**

## Nə etməli

Kompüterdəki proqram hələ Azərbaycan dilində mövcud deyil və ingiliscə göstərilir. Buna görə onun düymələrinin adları burada mötərizədə mənası ilə birlikdə ingiliscə verilir.

1. Proxy Workbench-i açın və soldan **Internet** (İnternet) bölməsini seçin. Tətbiq hələ yoxdur? [Yükləyin](https://proxyworkbench.com/download.az.html) və [təhlükəsiz şəkildə açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **Connect** (Qoşulun) düyməsini basın. İlk dəfə tətbiq pulsuz serverlər barədə soruşur. Onları tanımadığınız şəxslər işlədir və hansı saytları açdığınızı görə bilirlər: saytlar və video üçün uyğundur, parollar və bank üçün yox. **Got it, connect** (Aydındır, qoşul) düyməsini basın, ya da onlarsız işləmək üçün **Only without other people’s servers** (Yalnız başqalarının serverləri olmadan) seçin.
3. Gözləyin, adətən bir dəqiqədən az çəkir.
4. **You are connected** (Qoşuldunuz) və ya **On, without a server** (Serversiz aktivdir) yazısını görəndə əvvəl açılmayan saytı açın.
5. Bitirdiniz? **Disconnect** (Bağlantını kəsin) düyməsini basın.

![Tətbiq qoşulub: böyük dairəvi düymə, ölkə və sürət](../assets/screenshots/open/connected.webp)

> **Bilməli olduğunuz bir məqam.** Tətbiq pulsuz proxy və ya serversiz üsulla qoşulanda internet provayderiniz hansı saytları açdığınızı yenə görür.

## İşləmirsə

- **“Not yet” (Hələ yox).** İnternet işləyir, amma bu şəbəkə tətbiqin tapdığı hər şeyi bağlayıb. **Try again** (Yenidən cəhd edin) düyməsini basın.
- **Kömək etmədi.** Tətbiqi açıq saxlayın və başqa Wi-Fi şəbəkəsinə və ya telefonun paylaşdığı internetə qoşulun. Saat yarım ərzində tətbiq yeni şəbəkəni özü hiss edir və axtarışı yenidən başladır. Heç nə olmur? **Try again** (Yenidən cəhd edin) düyməsini basın.
- **“This network wants a sign-in or a payment first” (Bu şəbəkə əvvəlcə giriş və ya ödəniş tələb edir).** Brauzerdə istənilən saytı açın və bunu edin. Axtarış özü davam edir.
- **Heç nə kömək etmir.** Daha sonra və ya başqa şəbəkədə yenidən cəhd edin: pulsuz serverlər gəlib-gedir. Proxy almısınızsa, [onunla qoşulun](own-proxy.az.md).
- **Bir sayt yenə açılmır.** **All ways and settings** (Bütün yollar və ayarlar), sonra **Find out why a site does not open** (Saytın niyə açılmadığını öyrənin) düymələrini basın və [onun ünvanını yazın](site-does-not-open.az.md).
- **Bir proqram VPN-dən keçmir.** [**Entire computer** (Bütün kompüter)](whole-computer.az.md) seçimini yandırın.
- **Bank işləməkdən imtina edir.** İstifadə edərkən **Disconnect** (Bağlantını kəsin) düyməsini basın və ya [bankın VPN-dən yan keçməsinə icazə verin](whole-computer.az.md#yalnız-bəzi-saytlar).
- **Çökmədən sonra internet kəsildi.** Tətbiqi yenidən başladın. [Bu barədə ətraflı](it-does-not-work.az.md#i̇nternet-tamamilə-kəsilib)

## Burada başqa nə edə bilərsiniz

- **Ölkə seçin.** **Country** (Ölkə) düyməsini basın. Başlanğıcda **The fastest one** (Ən sürətlisi) seçilib. Qoşulu olanda ölkənin adı olan karta basın.
- **Server dayananda heç nə etməyin.** Tətbiq özü növbəti serverə keçir. Öz serverlərinizdən və ya proxy-lərinizdən heç biri cavab vermirsə, tanımadığınız şəxsin serverinə keçməzdən əvvəl sizdən soruşur. Cavab verənə qədər heç bir sayt açılmır.
- **Səhifəni bağlayın.** Bağlantı aktiv qalır. Bağlantını kəsmək üçün Proxy Workbench-i yenidən açın. Mac-də saatın yanındakı menyudan da kəsmək olar.
- **Kompüteri yenidən başladın.** **All ways and settings → Choose which sites go through the connection** (Bütün yollar və ayarlar → Bağlantıdan hansı saytların keçəcəyini seçin) bölməsində **Connect when the computer starts** (Kompüter başlayanda qoşul) seçimini işarələyin; tətbiq özü başlayıb yenidən qoşulur. **Entire computer** (Bütün kompüter) aktivdirsə, **Connect** (Qoşulun) düyməsini özünüz basın: sistem hər dəfə icazə soruşur.
- **Açılmalı olan saytları qeyd edin.** **All ways and settings** (Bütün yollar və ayarlar), sonra **Set which sites must open** (Hansı saytların açılmalı olduğunu təyin edin) və **Which sites must open?** (Hansı saytlar açılmalıdır?) basın. Səkkizə qədər sayt yazıb **Save** (Saxlayın) basın. Tətbiq yalnız onların hamısını açan yolla qoşulur.
- **Ünvanınızı həmişə gizlədin.** <a id="always-hide"></a>Bəzi üsullar saytı serversiz açır və onda sayt sizin öz ünvanınızı görür. **All ways and settings** (Bütün yollar və ayarlar), sonra **Choose which sites go through the connection** (Bağlantıdan hansı saytların keçəcəyini seçin) basın, **Always hide my address** (Ünvanımı həmişə gizlət) seçimini işarələyib **Save** (Saxlayın) basın. Onda tətbiq bu üsulları ötürür. Brauzerdəki zənglər və bəzi proqramlar yenə VPN-dən yan keçə bilər: [**Entire computer** (Bütün kompüter)](whole-computer.az.md) seçimini də yandırın.

<a id="one-command"></a>

## Bir əmrlə quraşdırın

Əvvəlcə Proxy Workbench-dən çıxın. Skripti işə salmazdan əvvəl oxumaq üçün yalnız `|` işarəsindən əvvəlki hissəni icra edin.

**macOS və Linux**

```sh
curl -fsSL https://proxyworkbench.com/install.sh | sh
```

**Windows PowerShell 5.1 və ya daha yeni**

```powershell
irm https://proxyworkbench.com/install.ps1 | iex
```

Skript kompüteriniz üçün ən son buraxılışı seçir və onun SHA-256 dəyərini GitHub ilə müqayisə edir. Bu, naşiri təsdiqləmir. Mac-də `~/Applications` qovluğuna baxın və [ilk açılış xəbərdarlığını oxuyun](../program/download-warnings.md). Linux menyuya giriş və `~/.local/bin/proxy-workbench` faylı əlavə edir. Windows hesabınız üçün quraşdırıcını işə salır.

- **Ön baxış** üçün `| sh` hissəsini `| PW_DRY_RUN=1 sh` ilə əvəz edin. PowerShell-də əvvəlcə `$env:PW_DRY_RUN='1'` əmrini icra edin.
- **Versiya seçmək** üçün eyni qaydada `PW_DRY_RUN` yerinə `PW_VERSION` və `1` yerinə `4.2.0` kimi rəqəm yazın.
- **Məlumatlarınızı saxlayaraq tətbiqi silmək** üçün `| sh` hissəsini `| sh -s -- --uninstall` ilə əvəz edin. Yeni PowerShell pəncərəsində əvvəlcə `$env:PW_UNINSTALL='1'`, sonra yuxarıdakı Windows əmrini icra edin. Ayarı təmizləmək üçün həmin pəncərəni bağlayın. Tətbiq əvvəlcə sistem ayarlarını geri qaytarır. Bu alınmasa, yerində qalır və skript [nə etməli olduğunuzu](remove-the-app.az.md) yazır.

Linux və macOS-da skript uğurlu olduğunu bildirməzdən əvvəl yeni tətbiqi bir dəfə işə salır. Sistem onu işə sala bilməsə, skript səbəbini və nəyin kömək edəcəyini bildirir. Tətbiq [özünü yenilədikdən](../program/auto-update.md) sonra da əmr işləyir. Bu skriptdən və ya buraxılışlarımızdan gəlməyən fayllar yerində qalır.

## Təcrübəlilər üçün

- **Tor.** **All ways and settings** (Bütün yollar və ayarlar), sonra **For experienced people** (Təcrübəlilər üçün) və **Tor** basın. Tətbiq təklif edərsə **Download Tor** (Tor yüklə) basın, sonra **Turn on** (Yandır), ilk səhifəyə qayıdıb **Connect** (Qoşulun) basın. Tor yavaşdır və provayderiniz ondan istifadə etdiyinizi görə bilər, amma hansı saytları açdığınızı görmür.
- **Cloudflare WARP.** Cloudflare şirkəti üzərindən daha bir pulsuz yol. **All ways and settings** (Bütün yollar və ayarlar), sonra **For experienced people** (Təcrübəlilər üçün) və **Cloudflare WARP** basın. **I accept the Cloudflare terms** (Cloudflare şərtlərini qəbul edirəm) seçimini işarələyin və **Get a key** (Açar al) basın. Sonra yenidən **Connect** (Qoşulun) basın.
- **Daha çox.** [Öz serverinizi qoşun](i-have-a-key.az.md) və ya [internetinizi paylaşın](help-relatives.az.md).

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
