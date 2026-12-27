---
layout: guide
lang: az
title: "Səfərdə ev interneti"
description: "Kompüteri açıq saxlayın. HOST yerinə kənardan əlçatan ünvan yazın. Ön baxış port açmır. CGNAT üçün vasitəçi lazım ola bilər."
entrance: open
order: 34.3
---

# Səfərdə ev interneti

[English](home-exit.md)

IPv4 evdən keçir, IPv6 birbaşa gedə bilər. Evdə yönləndirmə, NAT və DNS qurun.

`0.0.0.0/0` · DNS `10.66.0.1`

## 1. WireGuard · UDP 51820

Kompüteri açıq saxlayın. HOST yerinə kənardan əlçatan ünvan yazın. Ön baxış port açmır. CGNAT üçün vasitəçi lazım ola bilər.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset home_exit --endpoint HOST:51820
```

## 2. CODE → WireGuard

Eyni kompüterdə iki dəqiqə ərzində CODE yerinə təsdiq kodunu yazın. İkinci əmr gözləyəndə birdəfəlik dəvəti daxil edin.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

Yalnız müştəri profilini digər cihaza məxfi yolla ötürün. Növbəti profili evdə tətbiq edin. Hər iki tərəfdə WireGuard və təhlükəsizlik divarını qurun. Birbaşa əlaqə VPN-dən kənardır.

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

Tuneli dayandırın. PEER_ID yerinə cihazın ID-sini yazın. İcazəni ləğv etdikdə və ya müddət bitdikdə ev profilini yenidən tətbiq edin.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

[Bütün ev üçün VPN: konsol, televizor, iPhone](home-gateway.az.md) · [Öz serverinizi quraşdırın](own-server.az.md)

Nəsə işləmir? Süni intellektdən soruşun və ya [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) vasitəsilə layihəyə yazın.
