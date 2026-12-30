---
layout: guide
lang: pl
title: "Domowy internet w podróży"
description: "Zostaw komputer włączony. Zastąp HOST adresem dostępnym z zewnątrz. Podgląd nie otwiera portów. Przy CGNAT może być potrzebny pośrednik."
entrance: open
order: 34.3
---

# Domowy internet w podróży

[English](home-exit.md)

IPv4 przechodzi przez dom. IPv6 może wychodzić bezpośrednio. Ustaw w domu przekazywanie pakietów, NAT i DNS.

`0.0.0.0/0` · DNS `10.66.0.1`

## 1. WireGuard · UDP 51820

Zostaw komputer włączony. Zastąp HOST adresem dostępnym z zewnątrz. Podgląd nie otwiera portów. Przy CGNAT może być potrzebny pośrednik.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset home_exit --endpoint HOST:51820
```

## 2. CODE → WireGuard

Na tym samym komputerze w ciągu dwóch minut zastąp CODE kodem potwierdzenia. Gdy drugie polecenie czeka na dane, wklej jednorazowe zaproszenie.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

Prześlij prywatnie tylko profil klienta na drugie urządzenie. Następny profil zastosuj w domu. Skonfiguruj WireGuard i zaporę po obu stronach. Bezpośrednie połączenie omija VPN.

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

Wyłącz tunel. Zastąp PEER_ID identyfikatorem urządzenia. Po cofnięciu lub wygaśnięciu dostępu zastosuj nowy profil w domu.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

[VPN dla całego domu: konsola, telewizor, iPhone](home-gateway.pl.md) · [Skonfiguruj własny serwer](own-server.pl.md)

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
