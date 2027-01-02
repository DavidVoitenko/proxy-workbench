---
layout: guide
lang: de
title: "Zugriff auf den Heimcomputer"
description: "Fernzugriff auf einzelne Ports Ihres Heimcomputers über WireGuard – direkt im App-Fenster oder im Terminal (Desktop, Dateien, Moonlight, Steam Link)."
entrance: open
order: 34.4
---

# Zugriff auf den Heimcomputer

[English](home-pc-remote.md)

| Vorlage | Erlaubte Ports | Was geschlossen bleibt |
| --- | --- | --- |
| `desktop` | TCP `3389` (oder ein eigener Port, z. B. `5900` für VNC) | Alle anderen Ports, Heimnetz, Internet |
| `files` | TCP `22` (oder ein eigener Port, z. B. `445` für SMB) | Alle anderen Ports, Heimnetz, Internet |
| `single` | Ein Port Ihrer Wahl (`tcp`, `udp` oder `both`) | Alle anderen Ports, Heimnetz, Internet |
| `moonlight` | TCP `47984, 47989, 48010`; UDP `47998, 47999, 48000` | Alle anderen Ports, Heimnetz, Internet |
| `steam_link` | TCP `27036`; UDP `27031, 27036` | Alle anderen Ports, Heimnetz, Internet |

Moonlight · `--preset moonlight` → `10.66.0.1`

Steam Link · `--preset steam_link` → `10.66.0.1`

TCP · `--preset single --port 3389 --protocol tcp`

## Im Fenster verwalten

Öffnen Sie **Internet → Alle Wege und Einstellungen → Heimcomputer aus einer anderen Stadt** (oder suchen Sie auf der Seite **Werkzeuge** nach **Heimcomputer**).

1. **Standardmäßig geschlossen.** Solange Sie keine Vorschau prüfen und den Zugriff nicht aktivieren, legt die App keine Speicherdatei an und öffnet keine Ports.
2. **Wählen Sie aus, was geöffnet werden soll:** Desktop (`RDP · TCP 3389` oder `VNC · TCP 5900`), Dateien (`SFTP / SSH · TCP 22` oder `SMB · TCP 445`), **Moonlight**, **Steam Link** oder ein eigener Port (`TCP`, `UDP` oder beides).
3. **Legen Sie eine Pflicht-Ablaufzeit fest.** Ohne eine Laufzeit zwischen 1 Stunde und 30 Tagen (720 Stunden) lässt sich der Zugriff nicht aktivieren. Danach widerruft die App das Gerät, und Sie entfernen es selbst aus WireGuard (Schritt 7).
4. **Prüfen Sie die Vorschau.** Wählen Sie **Anzeigen, was sich ändert**, prüfen Sie Ports, Laufzeit, NAT-Hinweis und was andere sehen können (Ihr Anbieter sieht die Heimadresse und die direkte Verbindung am aktuellen VPN vorbei, während der Verkehr in WireGuard verschlüsselt bleibt). Wählen Sie danach **Zugriff aktivieren und Code erhalten**.
5. **Verbinden Sie Ihr zweites Gerät.** Senden Sie den Einmalcode privat oder wählen Sie **WireGuard-Profil vorbereiten** und importieren Sie die `.conf`-Datei (oder den QR-Code) in WireGuard auf Ihrem zweiten Gerät. Sie können einen vorhandenen Einmalcode aus dem Terminal auch unter **Vorhandenen Einmalcode aktivieren** einlösen.
6. **Schließen Sie die übrigen Ports und starten Sie den Tunnel zu Hause.** Wählen Sie **Profil für diesen Computer**. Erlauben Sie in der Firewall dieses Computers zuerst nur die gewählten Ports für die Adressen `10.66.0.0/24` und wenden Sie das Profil erst danach in WireGuard an. WireGuard selbst schränkt keine Ports ein. Ohne diese Firewall-Regel sieht das zweite Gerät alles, was dieser Computer im Netz freigibt.
7. **Ausschalten.** **Trennen** widerruft ein Gerät, **Zugriff ausschalten** widerruft alle. Ein laufender WireGuard-Tunnel erfährt davon nichts. Schalten Sie ihn dort aus oder wenden Sie das neue Profil für diesen Computer an. Tun Sie dasselbe, wenn die Zeit abläuft. Die Liste zeigt, welche Geräte auf Aktivierung warten und wessen Zugriff gültig ist. Verbindungen über WireGuard selbst werden dort nicht angezeigt; Sie sehen sie in der WireGuard-App.

Aktive Schutzmodi (Notausschalter, „Meine Adresse immer verbergen“, doppelter Schutz oder Tor) sorgen dafür, dass die App neuen Zugriff ablehnt und ihre eigene Sitzung beendet. Schalten Sie einen Tunnel, den Sie in WireGuard gestartet haben, dort aus. Hinter dem NAT Ihres Anbieters können direkte eingehende Verbindungen scheitern; nutzen Sie in diesem Fall Ihr eigenes erreichbares Relay (`HOST:PORT`).

## Über das Terminal

### 1. WireGuard · UDP 51820

Lassen Sie den Heimcomputer eingeschaltet und wach. Ersetzen Sie HOST durch eine erreichbare WireGuard-Adresse. Hinter CGNAT brauchen Sie möglicherweise ein vorhandenes Relay (`--relay HOST:PORT` statt `--endpoint`). Die Vorschau prüft Ihre Eingaben, ohne Ports zu öffnen oder die Erreichbarkeit zu testen. Ohne Adresse gilt standardmäßig nur dieser lokale Computer.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset moonlight --endpoint HOST:51820
```

### 2. CODE → WireGuard

Ersetzen Sie CODE auf demselben Heimcomputer und mit demselben Datenordner innerhalb von zwei Minuten durch den Bestätigungscode aus der Vorschau. Führen Sie beide Befehle der Reihe nach aus. Fügen Sie die einmalige Einladung ein, wenn der zweite Befehl auf eine Eingabe wartet. Sie läuft standardmäßig nach 15 Minuten ab.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

Senden Sie nur das entstandene Clientprofil vertraulich an das andere Gerät und importieren Sie es in WireGuard. Behalten Sie das Hostprofil aus dem nächsten Befehl auf dem Heimcomputer. Wenden Sie es dort an und beschränken Sie den Zugriff vor dem Verbinden mit Ihrer Firewall. Die Befehle bereiten Dateien vor. WireGuard, Routing und Portbeschränkungen müssen getrennt eingerichtet werden. Diese Direktverbindung läuft am aktuellen VPN vorbei. Lassen Sie sie ausgeschaltet, wenn das Ihrem Schutz widerspricht.

```sh
proxy-workbench peers wg-host
```

### 3. PEER_ID

Schalten Sie den Tunnel aus, schlagen Sie die ID nach und ersetzen Sie PEER_ID. Nach Widerruf oder Ablauf wenden Sie das aktualisierte Hostprofil an oder entfernen Sie das Gerät in WireGuard. Eine zuvor importierte Kopie bleibt bis zur Aktualisierung aktiv.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

[Unterwegs über den Heimanschluss surfen](home-exit.de.md) · [Minecraft mit einem Freund spielen](minecraft-with-friend.de.md)

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
