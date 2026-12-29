---
layout: guide
lang: az
title: "Qeydiyyatsız Mac üçün pulsuz VPN"
description: "Proxy Workbench-i macOS (Apple Silicon və Intel) kompüterində hesabsız və reklamsız, Safari və bütün Mac rejimi ilə istifadə edin."
entrance: open
order: 62
---

# Qeydiyyatsız Mac üçün pulsuz VPN

[English](free-vpn-mac.md)

Proxy Workbench macOS (Apple Silicon və Intel) üçün hesabsız, reklamsız və qeydiyyatsız, pulsuz, açıq mənbəli VPN-dir. İlkin olaraq macOS sistem proksisini təyin edir ki, Safari və digər brauzerlər dərhal işləsin, bağlantını kəsəndə isə ayarlarınızı geri qaytarır.

Kompüterdəki proqram hələ Azərbaycan dilində mövcud deyil və ingiliscə göstərilir. Buna görə onun düymələrinin adları burada mötərizədə mənası ilə birlikdə ingiliscə verilir.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.az.html">Proxy Workbench-i yükləyin</a></p>

## Mac-də necə qoşulmalı

1. [Yükləmə səhifəsindən](https://proxyworkbench.com/download.az.html) Mac-iniz üçün `.dmg` faylını yükləyin (və ya Terminal ilə quraşdırın: `curl -fsSL https://proxyworkbench.com/install.sh | sh`) və əvvəlcə SHA-256 yoxlama cəmini tutuşdurun.
2. Disk obrazını açın və Proxy Workbench-i **Applications** qovluğuna sürüşdürün.
3. Tətbiqi başladın. macOS tətbiqi yoxlaya bilmədiyini desə, **Done** basın, **System Settings → Privacy & Security → Security** bölməsini açın və **Open Anyway** düyməsinə klikləyin ([ətraflı](../program/download-warnings.md#if-your-system-warns-about-a-download)).
4. Soldan **Internet** (İnternet) seçin və **Connect** (Qoşulun) düyməsinə basın. Sistem proksi ayarlarını dəyişmək üçün soruşsa, macOS administrator parolunuzu təsdiqləyin.
5. **You are connected** (Qoşulmusunuz) və ya **On, without a server** (Serversiz aktivdir) yazısını gözləyin. Tətbiqdən və ya saatın yanındakı menyu zolağı işarəsindən bağlantını kəsin.

Pulsuz serverləri tanımadığınız şəxslər işlədir: onlarla onlayn bank, parollar və iş sənədlərini açmayın ([Bu nə qədər təhlükəsizdir?](is-it-safe.az.md)). Sistem proksisini nəzərə almayan proqramlar üçün [**Entire computer** (Bütün kompüter)](whole-computer.az.md) seçimini yandırın.

## macOS niyə tətbiqi yoxlaya bilmədiyini deyir?

Mac versiyasında hələ ödənişli Apple Developer imzası yoxdur, ona görə Gatekeeper hətta orijinal fayllar üçün də xəbərdarlıq göstərir. Bu mesaj zərərli proqram tapıldığı anlamına gəlmir. **Open Anyway** seçməzdən əvvəl yükləmə səhifəsindəki SHA-256 yoxlama cəmini yoxlayın.

## Safari ilə işləyirmi?

Bəli. İlkin **Browser and most programs** (Brauzer və əksər proqramlar) rejimində Proxy Workbench macOS-un HTTP və HTTPS proksi ayarlarını yeniləyir, ona görə Safari heç bir brauzer genişlənməsi olmadan bağlantıdan istifadə edir ([Mac-də Safari təlimatı](safari-mac.az.md)).

## Mac-də VPN-dən keçəcək ayrı-ayrı tətbiqləri seçə bilərəmmi?

Xeyr. macOS hansı proqramın bağlantı açdığını tətbiqə etibarlı şəkildə bildirmir, ona görə Mac-də proqram siyahısı gizlədilib. Bunun əvəzinə **Choose which sites go through the connection** (Bağlantıdan hansı saytların keçdiyini seçin) bölməsində **Everything except** (Hər şey, bunlardan başqa) və ya **Only sites from my list** (Yalnız siyahımdakı saytlar) seçimlərindən istifadə edin ([ətraflı](whole-computer.az.md#yalnız-bəzi-saytlar)).

## İşləmirsə

- **Safari hələ köhnə ölkəni göstərir.** macOS ayarlarında iCloud Private Relay seçimini dayandırın və ya [**Entire computer** (Bütün kompüter)](whole-computer.az.md) seçimini yandırın ([Safari təlimatı](safari-mac.az.md)).
- **Open Anyway düyməsi görünmür.** macOS cəhdi qeydə alsın deyə əvvəlcə tətbiqi bir dəfə açın; düymə təxminən bir saat görünür.
- **Done düyməsi yoxdur.** Sizdə macOS 14 və ya daha köhnə versiyadır. **Cancel** basın, **Applications** qovluğunda Control düyməsini basılı saxlayıb tətbiqə klikləyin, **Open** və yenə **Open** seçin.
- **Başqa VPN aktivdir.** Əvvəlcə digər VPN-i kəsin və ya baxın: [Qoşulub, amma heç nə açılmır](connected-but-nothing-opens.az.md).
- **Çökmədən sonra internet yoxdur.** Proksi ayarlarını bərpa etmək üçün Proxy Workbench-i yenidən açın və ya [VPN-dən sonra interneti düzəldin](fix-internet.az.md) təlimatına əməl edin.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
