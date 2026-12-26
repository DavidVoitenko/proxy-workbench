---
layout: guide
lang: az
title: "Linux-da pəncərəli WireGuard"
description: "WireGuard və ya AmneziaWG .conf faylınızı Linux-da Proxy Workbench pəncərəsində qoşun."
entrance: expert
order: 37
---

# Linux-da pəncərəli WireGuard

[English](wireguard-linux-window.md)

Linux-da WireGuard `.conf` faylınız var və `wg-quick` əmrini əllə işə salmaq əvəzinə Proxy Workbench pəncərəsindən qoşulmaq istəyirsiniz.

Proxy Workbench artıq Linux-da `.conf` faylından istifadə etməyin iki üsulunu dəstəkləyir: onu **Internet** (İnternet) pəncərəsinə yapışdırmaq (həm WireGuard, həm də AmneziaWG dəstəklənir) və ya NetworkManager-də müvəqqəti profil qeydiyyata almaq.

Kompüterdəki proqram hələ Azərbaycan dilində mövcud deyil və ingiliscə göstərilir. Buna görə onun düymələrinin adları burada mötərizədə mənası ilə birlikdə ingiliscə verilir.

1. Linux-da Proxy Workbench-i açın və solda **Internet** (İnternet) bölməsini seçin. Tətbiq hələ yoxdur? [Yükləyin](https://proxyworkbench.com/download.az.html) və [təhlükəsiz şəkildə açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. `.conf` faylınızı mətn redaktorunda açın və hamısını (həm `[Interface]`, həm də `[Peer]`) kopyalayın. Faylı terminaldan bir dəfə oxumaq istəyirsinizsə, `proxy-workbench unblock add --file tunnel.conf` icra edin və 3-cü addımı ötürün.
3. **I have my own proxy** (Öz proxy-m var) düyməsinə basın, mətni sahəyə yapışdırın və **Check and connect** (Yoxla və qoşul) düyməsinə basın.
4. **You are connected** (Qoşuldunuz) yazısını gözləyin. Brauzerdən kənar tətbiqləri də WireGuard vasitəsilə göndərmək üçün **All ways and settings** (Bütün üsullar və ayarlar) bölməsini açın və **Entire computer** (Bütün kompüter) seçimini yandırın (bax: [VPN-dən nəyin keçdiyini seçin](whole-computer.az.md)).
5. Adi internetinizi geri qaytarmaq istəyəndə **Disconnect** (Bağlantını kəsin) düyməsinə basın.

## Yerli NetworkManager rejimi (açarları yapışdırmadan)

Açarları mətn sahəsinə yapışdırmadan Linux NetworkManager-in tuneli idarə etməsini istəyirsinizsə, Desktop-u `PROXY_WORKBENCH_HOST_VPN=1` ilə başladın (NetworkManager, `nmcli`, JSON dəstəkli `busctl` və PyGObject tələb olunur). Şlüzə LAN girişini söndürün, **Gateway → Temporary WireGuard** (Şlüz → Müvəqqəti WireGuard) bölməsini açın, `.conf` faylınızın tam yolunu yazın (icazələr `0400` və ya `0600`), sonra **Review registration → Register profile** (Qeydiyyatı yoxla → Profili qeydiyyata al) və **Preview connect → Connect VPN** (Qoşulmaya ön baxış → VPN qoş) düymələrinə basın. Tam tələblər: [WireGuard profil təlimatı](../vpn/wireguard-profile.md) (rus dilində).

## Alınmadısa

- **Mətn tanınmır.** Həm `[Interface]` (`PrivateKey`, `Address`), həm də `[Peer]` (`PublicKey`, `Endpoint`) bölmələrini tam kopyaladığınıza əmin olun.
- **Linux-da Entire computer (Bütün kompüter) gizlidir.** `polkit` (`pkexec`) quraşdırın və Proxy Workbench-i yenidən başladın.
- **Temporary WireGuard (Müvəqqəti WireGuard) faylı rədd edir.** `chmod 600 file.conf` icra edin, LAN şlüz girişini söndürün və `PreUp`/`PostUp` əmrlərini və ya AmneziaWG sahələrini silin. AmneziaWG üçün yuxarıdakı **Internet** (İnternet) bölməsinin addımlarından istifadə edin.
- **Açarları məxfi saxlamaq lazımdır.** Heç vaxt `.conf` faylını və ya onun açarlarını söhbətdə və ya açıq hesabatlarda göndərməyin.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) vasitəsilə yazın.
