---
layout: guide
lang: de
title: "Zugriff auf den Heimcomputer"
description: "Lassen Sie den Rechner eingeschaltet. Ersetzen Sie HOST durch eine von außen erreichbare Adresse. Die Vorschau öffnet keine Ports. Bei CGNAT kann ein Relay nötig sein."
entrance: open
order: 34.4
---

# Zugriff auf den Heimcomputer

[English](home-pc-remote.md)

Moonlight · `--preset moonlight` → `10.66.0.1`

Steam Link · `--preset steam_link` → `10.66.0.1`

TCP · `--preset single --port 3389 --protocol tcp`

## 1. WireGuard · UDP 51820

Lassen Sie den Rechner eingeschaltet. Ersetzen Sie HOST durch eine von außen erreichbare Adresse. Die Vorschau öffnet keine Ports. Bei CGNAT kann ein Relay nötig sein.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset moonlight --endpoint HOST:51820
```

## 2. CODE → WireGuard

Ersetzen Sie CODE auf demselben Rechner innerhalb von zwei Minuten durch den Bestätigungscode. Geben Sie beim zweiten Befehl die einmalige Einladung ein.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

Übertragen Sie nur das Clientprofil vertraulich auf das andere Gerät. Übernehmen Sie das nächste Profil zu Hause. Richten Sie WireGuard und Firewall auf beiden Seiten ein. Die Direktverbindung läuft am VPN vorbei.

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

Stoppen Sie den Tunnel. Ersetzen Sie PEER_ID durch die Gerätekennung. Übernehmen Sie nach Widerruf oder Ablauf das neue Profil zu Hause.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

[Unterwegs über den Heimanschluss surfen](home-exit.de.md) · [Minecraft mit einem Freund spielen](minecraft-with-friend.de.md)

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
