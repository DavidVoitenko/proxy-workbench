---
layout: guide
lang: de
title: "Eigener IKEv2-Server für Apple-Geräte"
description: "Eigener IKEv2-Server für Apple-Geräte · iPhone, iPad, Mac, Apple TV · strongSwan, Debian / Ubuntu, SSH, UDP 500/4500"
entrance: open
order: 14.95
---

# Eigener IKEv2-Server für Apple-Geräte

[English](iphone-own-server.md)

iPhone · iPad · Mac · Apple TV

## 1. Debian / Ubuntu · systemd · SSH · UDP 500/4500

Vergleichen Sie den Fingerabdruck mit dem im Kundenbereich Ihres Hosters. Ersetzen Sie Adresse, Pfad zum SSH-Schlüssel und öffentlichen Serverschlüssel. Prüfen Sie den Plan vor der Installation.

```sh
proxy-workbench unblock server host-key SERVER_IP
```

**1.** `preview`

```sh
proxy-workbench unblock ikev2 preview --host SERVER_IP --identity ~/.ssh/id_ed25519 --host-key "ssh-ed25519 AAAA..."
```

**2.** `install` · strongSwan

```sh
proxy-workbench unblock ikev2 install --host SERVER_IP --identity ~/.ssh/id_ed25519 --host-key "ssh-ed25519 AAAA..." --output iphone.mobileconfig
```

## 2. iPhone / iPad · QR

Scannen Sie den Code im selben WLAN und halten Sie ihn geheim. Verbinden Sie sich in den VPN-Einstellungen. Für rein manuelle Verbindungen ergänzen Sie beim Erstellen des Profils `--no-always`.

```sh
proxy-workbench unblock ikev2 profile iPhone --page
```

Wenn Ihnen Ihr IKEv2-Server eine `.mobileconfig`-Datei gibt, öffnen Sie sie in **Safari** (andere Browser speichern die Datei nur), tippen auf **Erlauben** und öffnen innerhalb von 8 Minuten **Einstellungen → Profil geladen → Installieren** ([Apple](https://support.apple.com/102400)).

- Mac · `proxy-workbench unblock ikev2 add Mac --platform mac --output mac.mobileconfig` → System Settings → General → Device Management
- Apple TV · `proxy-workbench unblock ikev2 add TV --platform appletv --output tv.mobileconfig` → Apple Configurator / MDM

## 3. VPN · iPhone

```sh
proxy-workbench unblock ikev2 status
proxy-workbench unblock ikev2 devices
```

Um dem iPhone den Zugriff zu entziehen, trennen Sie das VPN, löschen Sie das Profil und führen Sie den letzten Befehl aus.

```sh
proxy-workbench unblock ikev2 revoke iPhone
```

[Integriertes iPhone-VPN: was es kann und was nicht](iphone-built-in-vpn.de.md) · [VPN auf dem iPhone mit automatischem Serverwechsel](iphone-auto-switch.de.md)

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
