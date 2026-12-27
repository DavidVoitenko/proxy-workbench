---
layout: guide
lang: az
title: "İşləyən pulsuz proxy-lər tapın"
description: "Açıq siyahılardan pulsuz proxy-lər toplayın və yalnız lazım olan saytı açanları saxlayın."
entrance: proxies
order: 20
---

# İşləyən pulsuz proxy-lər tapın

[English](find-free-proxies.md)

Proxy sorğularınızı ötürən başqasının kompüteridir. Sayt sizin ünvanınız yerinə onun ünvanını görür. Açıq siyahılarda minlərlə pulsuz proxy var və çoxu işləmir. Tətbiq kifayət qədər işləyən tapanadək onları yoxlayır.

Tətbiq bir neçə saat əvvəl yoxlanmış siyahı ilə başlayır, o yoxdursa başqa açıq siyahıları götürür. Hər halda hər bir proxy-ni öz cihazınızda yenidən yoxlayır.

> **Sadəcə bloklanmış saytların açılmasını istəyirsiniz?** Onda bunun əvəzinə [bir düyməyə basın](connect.az.md): bu daha asan və sürətlidir.

Bu, kompüterdə və [Android telefonda](#android-telefonda) işləyir.

**Lazım olan düymə: Tap**

## Nə etməli

Kompüterdəki proqram hələ Azərbaycan dilində mövcud deyil və ingiliscə göstərilir. Buna görə onun düymələrinin adları burada mötərizədə mənası ilə birlikdə ingiliscə verilir.

1. Proxy Workbench-i açın və soldan **Check** (Yoxlama) bölməsini seçin. Tətbiq hələ yoxdur? [Yükləyin](https://proxyworkbench.com/download.az.html) və [təhlükəsiz şəkildə açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Proxy-lərin açmalı olduğu saytı yazın və ya sahəni boş saxlayın. Yalnız yoxlamağa icazəniz olan saytları yoxlayın.
3. **Find** (Tap) düyməsini basın. Aşağıdakı sətir sayır: **Found 7 / 20** (Tapıldı 7 / 20). Axtarış üç dəqiqəyədək çəkir.
4. **Copy** (Kopyalayın) düyməsini basın. İşləyən ünvanlar indi mübadilə buferinizdədir, hər sətirdə biri.
5. Ünvanlardan birini və ya proqramınız siyahı qəbul edirsə bütün siyahını onun proxy ayarlarına yapışdırın. Ya da tətbiqin onları özü dəyişməsinə icazə verin: [Proqramım üçün bir ünvan](one-address.az.md).

![Tətbiq işləyən proxy-lər tapdı](../assets/screenshots/open/quick-start-found.webp)

## Android telefonda

1. [Workbench VPN](phone-android.az.md)-də **Daha çox**, sonra **Pulsuz proxy-lər** bölməsinə toxunun.
2. **Proxy tapın** düyməsinə toxunun. İlk nəticələr adətən on saniyəyə gəlir. Axtarış 30 proxy tapılanda, dörd dəqiqədən sonra və ya səhifədən çıxanda dayanır.
3. Müəyyən ölkə ya da yalnız **HTTP** və ya **SOCKS5** lazımdır? Siyahının üstündən seçin.
4. Ünvanını kopyalamaq və ya onunla qoşulmaq üçün proxy-yə toxunun. **Hamısını kopyalayın** bütün siyahını götürür.

**Bilməli olduğunuz bir məqam.** Pulsuz proxy-ləri tanımadığınız şəxslər işlədir: onlarla heç vaxt parol daxil etməyin və bankınızı açmayın.

## İşləmirsə

- **Az və ya heç nə tapılmadı.** **More settings** (Daha çox ayar) açın, **Countries** (Ölkələr) sahəsini boşaldın, **All enabled sources** (Bütün aktiv mənbələr) seçimini işarələyin və **Find** (Tap) düyməsini yenidən basın.
- **Telegram və ya YouTube açılmır.** **More settings** (Daha çox ayar) açın, **What do you need?** (Sizə nə lazımdır?) bölməsində onu seçin və yenidən axtarın.
- **Yavaşdırlar və ya saytlar sizi robot hesab edir.** **Find** (Tap) altındakı **Only fast** (Yalnız sürətli) və ya **Only clean** (Yalnız təmiz) seçimini işarələyin və yenidən axtarın. Onda axtarış daha uzun çəkir.
- **“Service unavailable” (Xidmət əlçatan deyil).** Saytın özü cavab vermir və ya gözləməyinizi istəyir. Ünvanını yoxlayın və sonra cəhd edin.
- **Bir saat əvvəl işləyirdilər, indi işləmirlər.** Pulsuz proxy-lər üçün bu normaldır. İstifadə etməzdən dərhal əvvəl yenidən yoxlayın.
- **Proxy-nin niyə uğursuz olduğunu bilmək istəyirsiniz.** Soldan **Proxies** (Proxy-lər) seçin, **More settings** (Daha çox ayar) açın və **Failed** (Alınmadı) seçin.
- **Axtarış zamanı ev interneti yavaşlayır.** Eyni anda çoxlu bağlantı kiçik yönləndiricini yükləyir. Yönləndirici onları rədd edəndə tətbiq sürəti azaldır. Axtarış bitənə qədər gözləyin.
- **Soldakı adlar fərqlidir.** **Advanced mode** (Təkmil rejim) açıqdır. Bu səhifədə təsvir olunan sadə görünüşə qayıtmaq üçün yuxarıda onu basın.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
