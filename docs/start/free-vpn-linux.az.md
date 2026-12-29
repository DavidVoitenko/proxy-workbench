---
layout: guide
lang: az
title: "Qeydiyyatsız Linux üçün pulsuz VPN"
description: "Proxy Workbench-i Linux-da AppImage, bir əmrlə quraşdırma və ya CLI ilə işə salın: ayrı-ayrı proqramlar üçün qaydalar və ekransız server dəstəyi."
entrance: open
order: 64
---

# Qeydiyyatsız Linux üçün pulsuz VPN

[English](free-vpn-linux.md)

Proxy Workbench Linux masaüstü kompüterləri və serverləri üçün hesabsız və reklamsız, pulsuz, açıq mənbəli (AGPL-3.0-only) VPN-dir. Brauzeri, bir proqramı və ya bütün sistemi yönləndirmək üçün AppImage, bir əmrlə quraşdırıcı və ya terminal CLI-dən istifadə edin.

Kompüterdəki proqram hələ Azərbaycan dilində mövcud deyil və ingiliscə göstərilir. Buna görə onun düymələrinin adları burada mötərizədə mənası ilə birlikdə ingiliscə verilir.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.az.html">Proxy Workbench-i yükləyin</a></p>

## Linux-da necə quraşdırmalı və qoşulmalı

1. [Yükləmə səhifəsindən](https://proxyworkbench.com/download.az.html) Linux AppImage faylını endirin və `sha256sum 'FILE'` ilə yoxlayın. Yaxud bir əmrlə quraşdırın: `curl -fsSL https://proxyworkbench.com/install.sh | sh` ([ətraflı](connect.az.md#one-command)).
2. AppImage-dən birbaşa istifadə edirsinizsə, `chmod u+x 'FILE'` əmrini icra edib faylı açın. Tətbiq brauzerinizdə açılır.
3. Soldan **Internet** (İnternet) seçin və **Connect** (Qoşulun) düyməsinə basın.
4. Pulsuz serverlər barədə ilk qeydi oxuyun və **Got it, connect** (Aydındır, qoşul) ya da onlarsız işləmək üçün **Only without other people’s servers** (Yalnız başqalarının serverləri olmadan) seçin.
5. Sistem proksisini nəzərə almayan terminal alətləri və tətbiqlər üçün [**Entire computer** (Bütün kompüter)](whole-computer.az.md) seçimini yandırın və `polkit`/`pkexec` sorğusunu təsdiqləyin.

Pulsuz serverləri tanımadığınız şəxslər işlədir: onlarda parollar, bank əməliyyatları və iş açarlarından istifadə etməyin ([Bu nə qədər təhlükəsizdir?](is-it-safe.az.md)). Pəncərəli WireGuard istəyirsinizsə, baxın: [Linux-da pəncərəli WireGuard](wireguard-linux-window.az.md).

## Ekransız Linux serverdə işləyirmi?

Bəli. 5.12 və ya daha yeni nüvədə `sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5` əmri bütün serveri sizin ünvanınızdan keçirir və SSH portunu əlçatan saxlayır. Tam addımlar və `systemd` ayarı: [Bütün Linux-u bir ünvandan göndərin](linux-whole-system.az.md).

## Yalnız bir Linux proqramını VPN-dən keçirmək olarmı?

Bəli. Masaüstü tətbiqdə **Choose which sites go through the connection → Programs** (Bağlantıdan hansı saytların keçdiyini seçin → Proqramlar) altında **Only these programs through the VPN** (Yalnız bu proqramlar VPN-dən) seçin və **Entire computer** (Bütün kompüter) seçimini yandırın. Terminalda `--device --only-app /path/to/program` parametrini verin ([ətraflı](whole-computer.az.md#yalnız-bəzi-proqramlar)).

## Proxy Workbench-i təmiz necə silməli?

Tətbiq sistem proksi ayarlarınızı bərpa etdikdən sonra məlumatlarınızı saxlayaraq silmək üçün `curl -fsSL https://proxyworkbench.com/install.sh | sh -s -- --uninstall` əmrini icra edin. Əl ilə təmizləmə lazım olarsa, [Tətbiqi silin](remove-the-app.az.md) səhifəsinə baxın.

## İşləmirsə

- **Entire computer (Bütün kompüter) keçidi görünmür.** `polkit` paketini (bəzi distributivlərdə `pkexec`) quraşdırın və tətbiqi yenidən başladın.
- **Başqa VPN (WireGuard, Tailscale) aktivdir.** `--device` onu əvəz etməkdən imtina edir; əvvəlcə onu kəsin və ya yalnız brauzer rejimindən istifadə edin.
- **AppImage açılmır.** `chmod u+x 'FILE'` əmrini və sisteminizdə FUSE dəstəyini yoxlayın ya da terminal CLI-ni sınayın.
- **Pulsuz serverlər tez-tez kəsilir.** Gündəlik serverlər və iş kompüterləri üçün [öz serveriniz](own-server.az.md) daha sabitdir.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
