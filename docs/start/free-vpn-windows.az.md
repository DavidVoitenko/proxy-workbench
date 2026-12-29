---
layout: guide
lang: az
title: "Qeydiyyatsız Windows üçün pulsuz VPN"
description: "Proxy Workbench-i Windows 10 və 11 kompüterinə hesabsız və reklamsız quraşdırın, faylı yoxlayın və bir düymə ilə qoşulun."
entrance: open
order: 61
---

# Qeydiyyatsız Windows üçün pulsuz VPN

[English](free-vpn-windows.md)

Proxy Workbench Windows 10 və 11 (64-bit) üçün hesabsız, reklamsız və sənədsiz, pulsuz, açıq mənbəli VPN-dir. **Connect** (Qoşulun) düyməsinə basın və tətbiq brauzer ayarlarınızı asan bərpa olunan halda saxlayaraq işləyən server və ya proksi axtarır.

Kompüterdəki proqram hələ Azərbaycan dilində mövcud deyil və ingiliscə göstərilir. Buna görə onun düymələrinin adları burada mötərizədə mənası ilə birlikdə ingiliscə verilir.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.az.html">Proxy Workbench-i yükləyin</a></p>

## Windows-da necə qoşulmalı

1. [Yükləmə səhifəsindən](https://proxyworkbench.com/download.az.html) Windows quraşdırıcısını (və ya portativ arxivi) endirin və açmazdan əvvəl SHA-256 yoxlama cəmini tutuşdurun. PowerShell-dən də istifadə edə bilərsiniz: `irm https://proxyworkbench.com/install.ps1 | iex` ([bir əmrlə quraşdırma](connect.az.md#one-command)).
2. Faylı işə salın. Windows “Windows protected your PC” göstərsə, **More info** və **Run anyway** seçin ([niyə xəbərdarlıq edir](../program/download-warnings.md#if-your-system-warns-about-a-download)).
3. Proxy Workbench-i açın, soldan **Internet** (İnternet) seçin və **Connect** (Qoşulun) düyməsinə basın.
4. Pulsuz serverlər barədə ilk qeydi oxuyun: onları tanımadığınız şəxslər işlədir və açdığınız saytları görürlər. **Got it, connect** (Aydındır, qoşul) basın ya da onlardan yan keçmək üçün **Only without other people’s servers** (Yalnız başqalarının serverləri olmadan) seçin.
5. **You are connected** (Qoşulmusunuz) və ya **On, without a server** (Serversiz aktivdir) yazısını gözləyin. Brauzerdən kənar tətbiqlər üçün [**Entire computer** (Bütün kompüter)](whole-computer.az.md) seçimini yandırın. Bitirdikdə **Disconnect** (Bağlantını kəsin) düyməsinə basın.

Pulsuz serverlər tanımadığınız şəxslərə məxsusdur: açıq səhifələr və video üçün uyğundur, parollar, bank əməliyyatları və iş sənədləri üçün yox ([Bu nə qədər təhlükəsizdir?](is-it-safe.az.md)). Mənbə kodu AGPL-3.0-only lisenziyası ilə açıqdır.

## Windows SmartScreen niyə quraşdırıcı barədə xəbərdarlıq edir?

Windows versiyasında hələ ödənişli naşir imzası yoxdur, ona görə SmartScreen hətta əsl fayl üçün “Unknown publisher” göstərir. Əvvəlcə yükləmə səhifəsindəki SHA-256 yoxlama cəmini tutuşdurun və Smart App Control və ya antivirus xəbərdarlıqlarını heç vaxt söndürməyin.

## Windows 7-də və ya Smart App Control ilə işləyirmi?

Proxy Workbench Windows 7-də işləmir; köhnə kompüter əvəzinə eyni ev şəbəkəsindəki daha yeni kompüterdən bağlantı götürə bilər ([Windows 7 təlimatı](windows-7.az.md)). Smart App Control imzasız tətbiqləri bloklayır, ona görə onu aktiv saxlayın və başqa kompüterdən ya da [Android telefondan](phone-android.az.md) istifadə edin.

## Yalnız bir Windows proqramını VPN-dən keçirə bilərəmmi?

Bəli. **All ways and settings → Choose which sites go through the connection → Programs** (Bütün üsullar və ayarlar → Bağlantıdan hansı saytların keçdiyini seçin → Proqramlar) bölməsində **Only these programs through the VPN** (Yalnız bu proqramlar VPN-dən) seçin, proqramı əlavə edin və **Whole computer, every program (VPN)** (Bütün kompüter, bütün proqramlar (VPN)) seçimini yandırın ([ətraflı](one-program.az.md)).

## İşləmirsə

- **Antivirus `mihomo-` faylını silir.** Bu, tətbiqlə birlikdə gələn açıq mənbəli şəbəkə köməkçisidir. Antivirusu söndürmək əvəzinə [dəqiq addımlara](../program/download-warnings.md#the-antivirus-removes-only-the-network-component) əməl edin.
- **Yalnız brauzer VPN-dən istifadə edir.** [**Entire computer** (Bütün kompüter)](whole-computer.az.md) seçimini yandırın və Windows icazə pəncərəsini təsdiqləyin.
- **Çökmədən sonra internet yoxdur.** Proxy Workbench proksi ayarlarınızı bərpa etsin deyə onu yenidən açın və ya [VPN-dən sonra interneti düzəldin](fix-internet.az.md) təlimatını oxuyun.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
