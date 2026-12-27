---
layout: guide
lang: pl
title: "Zdalny dostęp do domowego komputera"
description: "Zostaw komputer włączony. Zastąp HOST adresem dostępnym z zewnątrz. Podgląd nie otwiera portów. Przy CGNAT może być potrzebny pośrednik."
entrance: open
order: 34.4
---

# Zdalny dostęp do domowego komputera

[English](home-pc-remote.md)

Moonlight · `--preset moonlight` → `10.66.0.1`

Steam Link · `--preset steam_link` → `10.66.0.1`

TCP · `--preset single --port 3389 --protocol tcp`

## 1. WireGuard · UDP 51820

Zostaw komputer włączony. Zastąp HOST adresem dostępnym z zewnątrz. Podgląd nie otwiera portów. Przy CGNAT może być potrzebny pośrednik.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset moonlight --endpoint HOST:51820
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

[Domowy internet w podróży](home-exit.pl.md) · [Minecraft ze znajomym](minecraft-with-friend.pl.md)

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
