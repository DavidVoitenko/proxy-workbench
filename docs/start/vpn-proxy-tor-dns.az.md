---
layout: guide
lang: az
title: "Nə seçməli: proxy, VPN, Tor yoxsa DNS"
description: "VPN nədir, provayderiniz nəyi görür və hər üsul provayderdən, saytdan və server sahibindən nəyi gizlədir."
entrance: open
order: 4.5
---

# Nə seçməli: proxy, VPN, Tor yoxsa DNS

[English](vpn-proxy-tor-dns.md)

## VPN nədir və provayder nəyi görür

VPN cihazınızdan başqa bir kompüterə, yəni serverə gedən şifrəli yoldur. Saytlar oradan açılır. İnternet provayderiniz serverə qoşulduğunuzu, nə vaxt və nə qədər məlumat ötürüldüyünü görür, amma hansı saytları açdığınızı görmür. Bunu serverin sahibi görür. Deməli, VPN sizi görünməz etmir: etibarınızı provayderdən server sahibinə keçirir.

<!-- who-sees -->

## Kimdən nə gizlədilir

| Üsul | Provayderdən: hansı saytları açdığınız | Saytdan: ünvanınız | Server sahibindən |
| --- | --- | --- | --- |
| Proxy | Adətən gizlədilmir | Gizlədilir, onu istifadə edən proqramda | Ünvanınızı və saytları görür |
| VPN | Gizlədilir | Gizlədilir | Ünvanınızı və saytları görür |
| Tor | Gizlədilir | Gizlədilir | Tək bir sahib hər ikisini görmür |
| Şifrəli DNS | Yalnız sorğular: provayder çox vaxt yenə də saytı təxmin edə bilir | Gizlədilmir | DNS xidməti ünvanınızı və soruşduğunuz adları görür |

**Proxy.** Bir proqram, məsələn brauzer üçün vasitəçidir. Əksər pulsuz proxy-lər şifrələmədən istifadə etmir, ona görə provayderiniz saytları da görür.

**VPN.** Brauzeri və ya bütün kompüteri bir serverdən keçirir. [Bütün kompüter](whole-computer.az.md) əhatə olunmasa, brauzerdəki zənglər və bəzi proqramlar ondan yan keçə bilər.

**Tor.** Bağlantını fərqli insanların bir neçə serverindən keçirir. Yavaşdır. Provayderiniz Tor istifadə etdiyinizi görə bilər və bir çox sayt onun ünvanlarına şübhə ilə yanaşır. Son server saytı görür, amma ünvanınızı görmür. [Tətbiqdə Tor](../vpn/tor-and-warp.md).

**Şifrəli DNS.** Yalnız “bu saytın ünvanı nədir” sualını gizlədir və onun dəyişdirilməsinin qarşısını alır. Sadə bloklara qarşı kömək edir, amma VPN deyil.

Hər üsulda hesabınıza daxil olan kimi sayt sizi tanıyır. `https://` ilə server sahibi saytın adını görür, oxuduğunuzu və yazdığınızı görmür. Pulsuz serverlər tanımadığınız şəxslərə məxsusdur: onlardan bank və parollar üçün istifadə etməyin. Ətraflı: [Nə qədər təhlükəsizdir?](is-it-safe.az.md)

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
