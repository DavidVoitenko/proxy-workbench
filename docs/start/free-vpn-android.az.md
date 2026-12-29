---
layout: guide
lang: az
title: "Qeydiyyatsız Android üçün pulsuz VPN"
description: "Workbench VPN tətbiqini Android 10 və daha yeni cihazlara hesabsız, reklamsız və minimal icazələrlə birbaşa APK faylından quraşdırın."
entrance: open
order: 63
---

# Qeydiyyatsız Android üçün pulsuz VPN

[English](free-vpn-android.md)

**Workbench VPN** Android 10 və daha yeni telefonlar və planşetlər üçün pulsuz, açıq mənbəli (GPL-3.0) tətbiqdir. Hesab istəmir, reklam göstərmir, kompüter tələb etmir və bir toxunuşla qoşulmağa imkan verir.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.az.html">Proxy Workbench-i yükləyin</a></p>

## Android-də necə quraşdırmalı və qoşulmalı

1. Telefonda [yükləmə səhifəsini](https://proxyworkbench.com/download.az.html#android) açın və `.apk` faylını yükləyin. `ARM64` demək olar ki, bütün müasir telefonlara uyğundur; köhnə cihazlara və bəzi TV pristavkalarına `ARMv7` lazımdır.
2. Faylı açın. Android soruşanda brauzerinizə tətbiq quraşdırmaq icazəsi verin, sonra **Quraşdır** düyməsinə toxunun.
3. **Workbench VPN** tətbiqini açın, **Başla**, sonra **Qoşulun** düyməsinə toxunun. Pulsuz serverlər haqqında qeydi oxuyun və **Aydındır, qoşul** ya da **Başqalarının serverləri olmadan** seçimini edin.
4. Android-in VPN sorğusunu təsdiqləyin. **Qoşulub** yazısını görəndə lazım olan saytı və ya tətbiqi açın.
5. Bundan sonra Android ayarlarını açın, “naməlum tətbiqlər” axtarın və brauzeriniz üçün quraşdırma icazəsini söndürün.

**Ölkələr**, **Nə üçün** (Video, Zənglər, Oyunlar, Süni intellekt), **Qapalı** və **İkiqat** qoruma, həmçinin **VPN-i paylaş** barədə tam təlimat: [Android telefon təlimatı](phone-android.az.md). Pulsuz serverlər tanımadığınız şəxslərə məxsusdur: onlardan bank əməliyyatları və parollar üçün istifadə etməyin ([Bu nə qədər təhlükəsizdir?](is-it-safe.az.md)).

## Tətbiq niyə Google Play-də deyil, APK şəklindədir?

Tətbiq GitHub Releases bölməsində mağaza hesabı və reklam olmadan, SHA-256 yoxlama cəmləri olan imzalanmış APK kimi yayımlanır. Onu həmişə yalnız layihənin yükləmə səhifəsindən endirin, çatlardan heç vaxt götürməyin. Android təsdiqlənməmiş tətbiqlər üçün tərtibatçı təsdiqi tələb edərsə, [USB kabellə quraşdıra bilərsiniz](phone-android.az.md#by-cable).

## Hansı Android versiyası və icazələr lazımdır?

Android 10 və ya daha yeni versiya lazımdır. Tətbiq yalnız VPN icazəsini, yalnız QR kodu skan edəndə kamera icazəsini və öz yeniləmələrini quraşdırmaq icazəsini istəyir. Kontaktları, məkanı, faylları və ya mesajları heç vaxt istəmir ([icazələrin izahı](android-permissions.az.md)).

## Bank tətbiqini VPN-dən kənarda necə saxlamalı?

**Daha çox → VPN-dən istifadə edən tətbiqlər** bölməsini açın və siyahıda bank tətbiqinizi söndürün. Tətbiqləri ada görə də axtara, Android Auto, SMS/RCS və ya Wi-Fi zənglərini VPN-dən kənarda saxlaya bilərsiniz.

## İşləmirsə

- **Samsung quraşdırmanı bloklayır.** Quraşdırma zamanı **Ayarlar → Təhlükəsizlik və məxfilik** bölməsində **Auto Blocker** seçimini söndürün, sonra yenidən yandırın.
- **“Paketin təhlilində problem var idi.”** **Ayarlar → Telefon haqqında** bölməsini yoxlayın: Android 10 və ya daha yeni versiya lazımdır. Daha köhnə telefonlar kompüterdən paylaşılan VPN-dən istifadə edə bilər ([ətraflı](tv-console-router.az.md)).
- **“Tətbiq uyğun deyil.”** Yükləmə səhifəsindən `ARMv7` APK faylını sınayın (Chromebook və ya emulyator üçün isə `x86-64`).
- **Başqa VPN işləyir.** Android eyni vaxtda yalnız bir VPN-ə icazə verir. Əvvəlcə digər tətbiqi kəsin.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
