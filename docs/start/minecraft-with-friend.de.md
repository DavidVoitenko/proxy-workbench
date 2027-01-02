---
layout: guide
lang: de
title: "Minecraft mit einem Freund spielen"
description: "Minecraft mit einem Freund spielen: Java, Bedrock, LAN. Lassen Sie den Rechner eingeschaltet. Bei CGNAT kann ein Relay nötig sein."
entrance: open
order: 34.5
---

# Minecraft mit einem Freund spielen

[English](minecraft-with-friend.md)

Für eine LAN-Welt ersetzen Sie 51234 durch den Port, der im Spielchat angezeigt wird. Starten Sie die Welt vor dem Verbinden. Für öffentliche Server siehe [Minecraft](minecraft.de.md).

Java · `--preset minecraft_java` → `10.66.0.1:25565` (TCP)

LAN · `--port 51234` → `10.66.0.1:51234`

Bedrock · `--preset minecraft_bedrock` → `10.66.0.1:19132` (UDP)

## Aus dem Programmfenster

Der kurze Weg führt über **Internet → Alle Wege und Einstellungen → Spiele → Freund zu Minecraft einladen**:

1. Wählen Sie **Minecraft Java** oder **Minecraft Bedrock**. Optional können Sie einen eigenen LAN-Port (zum Beispiel `51234`) und eine von außen erreichbare WireGuard-Adresse (`host:port`) eingeben.
2. Bestätigen Sie den Hinweis und klicken Sie auf **Einladung erstellen**. Das Fenster zeigt die Adresse für das Spiel (`10.66.0.1:port`), Schaltflächen zum Kopieren des `wireguard://`-Links und der Client-Konfiguration sowie einen WireGuard-QR-Code für Ihren Freund (der Link selbst wird nicht auf dem Bildschirm angezeigt, weil er einen privaten Schlüssel enthält). Ihr Freund sieht die Adresse dieses Computers.
3. Behalten Sie die Host-Konfiguration auf diesem Computer. Erlauben Sie in der Firewall zuerst nur den Spielport für den Adressbereich `10.66.0.0/24` und übernehmen Sie danach die Konfiguration in WireGuard. WireGuard selbst schränkt keine Ports ein. Ohne diese Regel sieht Ihr Freund alles, was dieser Computer im Netzwerk freigibt. Senden Sie nur den Link, den QR-Code oder die Client-Konfiguration vertraulich an Ihren Freund.
4. Ob Ihr Freund verbunden ist, sehen Sie in der WireGuard-App. Der Status **Freund verbunden** in der Einladungsliste erscheint nur bei einer Verbindung über den lokalen Zugang der App.
5. Schalten Sie den Tunnel nach dem Spiel in WireGuard aus und klicken Sie auf **Zugang schließen**. Die App widerruft damit alle Minecraft-Einladungen, stoppt aber keinen bereits laufenden Tunnel. Aktive Schutzmodi (Kill-Switch, „Meine Adresse immer verbergen“, zusätzlicher Schutz oder Tor) haben immer Vorrang und sperren Einladungen.

**Der WireGuard-Tunnel läuft unabhängig von der App.** Wenn die Zeit abgelaufen ist oder Sie den Zugang im Fenster geschlossen haben, schalten Sie den Tunnel auch in WireGuard aus oder tragen Sie dort das neue Profil ein: Das alte bleibt wirksam, bis Sie es entfernen. Die übrigen Ports sperrt die Firewall dieses Computers – richten Sie sie daher vor dem Verbinden ein.

## 1. WireGuard · UDP 51820

Lassen Sie den Heimcomputer eingeschaltet (ohne Ruhezustand). Ersetzen Sie HOST durch eine von außen erreichbare WireGuard-Adresse. Hinter CGNAT brauchen Sie eventuell ein vorhandenes Relay (`--relay HOST:PORT` statt `--endpoint`). Die Vorschau prüft Ihre Eingaben, öffnet aber keine Ports und testet keine Erreichbarkeit. Ohne Adresse gilt standardmäßig nur dieser Computer.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset minecraft_java --endpoint HOST:51820
```

## 2. CODE → WireGuard

Ersetzen Sie CODE auf demselben Heimcomputer und mit demselben Datenordner innerhalb von zwei Minuten durch den Bestätigungscode aus der Vorschau. Führen Sie die beiden Befehle nacheinander aus. Fügen Sie die einmalige Einladung ein, sobald der zweite Befehl auf eine Eingabe wartet. Sie läuft standardmäßig nach 15 Minuten ab.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

Senden Sie nur das erzeugte Clientprofil vertraulich an das andere Gerät und importieren Sie es in WireGuard. Behalten Sie das Host-Profil aus dem nächsten Befehl auf dem Heimcomputer. Übernehmen Sie es dort und schränken Sie vor dem Verbinden den Zugriff in der Firewall ein. Die Befehle bereiten nur Dateien vor; WireGuard, Routing und Port-Regeln müssen getrennt eingerichtet werden. Diese Direktverbindung läuft außerhalb des aktuellen VPN. Lassen Sie sie ausgeschaltet, wenn das Ihrem Schutz widerspricht.

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

Schalten Sie den Tunnel aus, lesen Sie die Kennung ab und ersetzen Sie PEER_ID. Übernehmen Sie nach dem Widerruf oder Ablauf das aktualisierte Host-Profil oder entfernen Sie den Eintrag in WireGuard. Eine zuvor importierte Kopie bleibt aktiv, bis Sie sie aktualisieren.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

[Minecraft-Server lehnt VPN oder Proxy ab](minecraft.de.md) · [Unterwegs über den Heimanschluss surfen](home-exit.de.md)

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
